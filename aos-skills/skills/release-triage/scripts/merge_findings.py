#!/usr/bin/env python3
"""Merge findings from several markdown audit reports into one CSV ledger.

Usage: python3 merge_findings.py REPORT.md [REPORT.md ...] [-o ledger.csv]
                                 [--severity-map map.json] [--threshold 0.2]
                                 [--hotspot 3] [--same-report] [--summary]

What it does
  * Finds every finding block: a heading of 2-4 '#' whose first word is an ID
    such as QA-07, ART-12, FUN2-03 (``### <ID> <title>``). The block runs to
    the next heading of the same or higher level.
  * Reads lines that start with Severity / Evidence / Effort (bullets and
    **bold** markup allowed; several labels on one line split on "·" or on the
    next **Label:**). A finding with no Severity line inherits the severity of
    the section heading it sits under (e.g. "## P1", "### Major").
  * Normalises severity to S1-S4 (or IDEA for non-defect suggestions) with a
    default word map. Reports use different vocabularies, and the same word
    can mean different things in two reports, so pass --severity-map to map
    per report. The JSON is {"*": {"word": "S2"}, "<filename substring>":
    {"critical": "S2"}}; the most specific (longest) matching key wins.
  * Flags likely duplicates across reports. Strong pairs (dup_with, joined
    transitively into dup_group): one finding names the other's ID; titles
    overlap (IDF-weighted Jaccard >= --threshold); two shared file:line
    mentions; or one shared file:line plus some title overlap. A single shared
    file:line alone goes to "related" (two findings in one busy function). A
    line cited by more than --hotspot findings is ignored as shared context.
    Titles are short and worded differently per auditor, so the script misses
    duplicates too: it is a first pass, never an automatic merge.

Output columns: row, source, id, title, heading_severity, severity_raw,
severity_norm, severity_basis, evidence, effort, locations, id_refs,
dup_group, dup_with, related. Standard library only; Python 3.8+.
"""
import argparse
import csv
import json
import os
import re
import sys

ID_RE = r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+[a-z]?"
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FINDING_RE = re.compile(r"^(" + ID_RE + r")\b[\s:.—–-]*(.*)$")
ID_MENTION_RE = re.compile(r"\b(" + ID_RE + r")\b")
LOC_RE = re.compile(
    r"([A-Za-z0-9_./\\-]*[A-Za-z0-9_-]\.[A-Za-z][A-Za-z0-9]{0,6}):(\d+)(?:\s*[-–]\s*(\d+))?")
LABELS = ("severity", "evidence", "effort")
LABEL_START_RE = re.compile(
    r"^[\s>*+-]*(?:\*\*|__)?\s*(severity|evidence|effort)\s*(?:\*\*|__)?\s*:", re.I)
BOLD_LABEL_RE = re.compile(r"(?:\*\*|__)\s*([A-Za-z][A-Za-z /&-]{0,30}?)\s*:\s*(?:\*\*|__)"
                           r"|(?:\*\*|__)\s*([A-Za-z][A-Za-z /&-]{0,30}?)\s*(?:\*\*|__)\s*:")
PLAIN_LABEL_RE = re.compile(r"(?:^[\s>*+-]*|\u00b7|;|\|)\s*(severity|evidence|effort)\s*:", re.I)

# Default word map. Order matters only for ranking: S1 is the most severe.
DEFAULT_MAP = {
    "s0": "S1", "s1": "S1", "sev1": "S1", "sev0": "S1", "p0": "S1", "blocker": "S1",
    "showstopper": "S1", "ship-blocker": "S1", "shipblocker": "S1", "critical": "S1",
    "urgent": "S1",
    "s2": "S2", "sev2": "S2", "p1": "S2", "major": "S2", "high": "S2",
    "s3": "S3", "sev3": "S3", "p2": "S3", "moderate": "S3", "medium": "S3",
    "normal": "S3",
    "s4": "S4", "s5": "S4", "sev4": "S4", "p3": "S4", "p4": "S4", "minor": "S4",
    "low": "S4", "trivial": "S4", "polish": "S4", "cosmetic": "S4",
    "idea": "IDEA", "opportunity": "IDEA", "direction": "IDEA", "enhancement": "IDEA",
    "suggestion": "IDEA", "feature": "IDEA",
}
RANK = {"S1": 1, "S2": 2, "S3": 3, "S4": 4, "IDEA": 5}
STOP = set("""a an the and or of to in on at for with without from by is are be was were
it its this that these those as not no never any every all one two three can cannot
cant dont doesnt isnt wont shows show when while after before into onto than then
there their they them you your player players game games still only also but so
same other its via per out up down off over under just""".split())


def slug_tokens(text):
    words = re.findall(r"[a-z0-9]+", text.lower().replace("'", ""))
    out = set()
    for w in words:
        if w in STOP or len(w) < 3:
            continue
        for suf in ("ing", "ed", "es", "s"):
            if len(w) > len(suf) + 3 and w.endswith(suf):
                w = w[: -len(suf)]
                break
        out.add(w)
    return out


def load_map(path):
    maps = {"*": {}}
    if path:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for key, table in data.items():
            maps[key] = {k.lower(): v.upper() for k, v in table.items()}
    return maps


def normalise(raw, source, maps):
    """Return (norm, basis, note) for a raw severity string."""
    if not raw:
        return "", "", ""
    words = re.findall(r"[A-Za-z0-9-]+", raw.lower())
    keys = sorted((k for k in maps if k != "*" and k in os.path.basename(source)),
                  key=len, reverse=True)
    tables = [(k, maps[k]) for k in keys] + [("*", maps["*"]), ("default", DEFAULT_MAP)]
    hits = []
    for w in words:
        for name, table in tables:
            if w in table:
                # single letters only count when they are the whole value
                if len(w) == 1 and len(words) > 1:
                    break
                hits.append((table[w].upper(), name, w))
                break
    if not hits:
        return "", "unmapped", ""
    best = min(hits, key=lambda h: RANK.get(h[0], 9))
    distinct = sorted({h[0] for h in hits}, key=lambda s: RANK.get(s, 9))
    note = "mixed: " + "/".join(distinct) if len(distinct) > 1 else ""
    basis = "map[%s]:%s" % (best[1], best[2])
    return best[0], basis, note


def split_labels(line):
    """Pull Severity/Evidence/Effort values out of one line."""
    found = {}
    marks = []
    for m in BOLD_LABEL_RE.finditer(line):
        marks.append((m.start(), m.end(), (m.group(1) or m.group(2)).strip().lower()))
    if not marks:
        for m in PLAIN_LABEL_RE.finditer(line):
            marks.append((m.start(), m.end(), m.group(1).lower()))
    for i, (_, end, label) in enumerate(marks):
        stop = marks[i + 1][0] if i + 1 < len(marks) else len(line)
        value = line[end:stop].split("\u00b7")[0]
        value = re.sub(r"[\s·;|.]+$", "", value).strip().strip("*_ ").strip()
        if label in LABELS and value and label not in found:
            found[label] = value
    return found


def parse_report(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    findings = []
    section = []  # stack of (level, severity word) from non-finding headings
    current = None
    in_code = False

    def close():
        if current is not None:
            findings.append(current)

    for line in lines:
        if line.strip().startswith("```"):
            in_code = not in_code
        if in_code:
            if current is not None:
                current["body"].append(line)
            continue
        h = HEADING_RE.match(line)
        if h:
            level, text = len(h.group(1)), h.group(2).strip()
            clean = re.sub(r"[*_`]", "", text).strip()
            fm = FINDING_RE.match(clean)
            if current is not None and level <= current["level"]:
                close()
                current = None
            if fm and 2 <= level <= 4:
                if current is not None:
                    close()
                sec = section[-1][1] if section else ""
                current = {"source": path, "id": fm.group(1), "title": fm.group(2).strip(),
                           "level": level, "heading_severity": sec, "body": []}
                continue
            section = [s for s in section if s[0] < level]
            first = re.findall(r"[A-Za-z0-9-]+", clean.lower())
            if first and first[0] in DEFAULT_MAP and len(first[0]) > 1:
                section.append((level, clean))
            continue
        if current is not None:
            current["body"].append(line)
    close()
    return findings


def enrich(f, maps):
    fields = {}
    for line in f["body"]:
        if LABEL_START_RE.match(line) or re.search(r"(?:\*\*|__)\s*(severity|effort|evidence)", line, re.I):
            for k, v in split_labels(line).items():
                fields.setdefault(k, v)
    raw = fields.get("severity", "")
    basis_src = "line"
    if not raw and f["heading_severity"]:
        raw, basis_src = f["heading_severity"], "heading"
    norm, basis, note = normalise(raw, f["source"], maps)
    if basis and basis != "unmapped":
        basis = basis_src + " " + basis
    text = f["title"] + "\n" + "\n".join(f["body"])
    locs = set()
    for m in LOC_RE.finditer(text):
        name = os.path.basename(m.group(1).replace("\\", "/"))
        a = int(m.group(2))
        b = int(m.group(3)) if m.group(3) else a
        if b < a:
            b = a
        locs.add((name, a, b))
    refs = sorted({i for i in ID_MENTION_RE.findall(text) if i != f["id"]})
    f.update({
        "severity_raw": raw, "severity_norm": norm,
        "severity_basis": (basis + ("; " + note if note else "")).strip(),
        "evidence": fields.get("evidence", ""), "effort": fields.get("effort", ""),
        "locs": locs, "id_refs": refs, "tokens": slug_tokens(f["title"]),
    })
    return f


def expand(locs, cap=400):
    """{file: set(lines)} for a finding's file:line mentions."""
    out = {}
    for name, a, b in locs:
        lines = range(a, b + 1) if b - a <= cap else (a, b)
        out.setdefault(name, set()).update(lines)
    return out


def find_dups(rows, threshold, same_report, hotspot):
    """Pairwise duplicate candidates plus transitive groups.

    Signals: a shared file:line that few findings cite (a line cited by more
    than `hotspot` findings is shared context such as a god class, not
    evidence of the same bug); an explicit mention of the other finding's ID;
    title overlap as IDF-weighted Jaccard, so words every title shares (the
    game's mode names) count for little.
    """
    import math
    lines = [expand(r["locs"]) for r in rows]
    cites = {}
    for i, per_file in enumerate(lines):
        for name, ls in per_file.items():
            for ln in ls:
                cites.setdefault((name, ln), set()).add(i)
    hot = {k for k, v in cites.items() if len(v) > hotspot}
    df = {}
    for r in rows:
        for t in r["tokens"]:
            df[t] = df.get(t, 0) + 1
    idf = {t: math.log((1 + len(rows)) / (1 + n)) + 1 for t, n in df.items()}

    parent = list(range(len(rows)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    reasons = {i: [] for i in range(len(rows))}
    related = {i: [] for i in range(len(rows))}
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            if a["source"] == b["source"] and not same_report:
                continue
            shared = []
            for name in set(lines[i]) & set(lines[j]):
                common = sorted(ln for ln in lines[i][name] & lines[j][name]
                                if (name, ln) not in hot)
                if common:
                    shared.append("%s:%d" % (name, common[0]))
            idref = b["id"] in a["id_refs"] or a["id"] in b["id_refs"]
            score = 0.0
            inter = a["tokens"] & b["tokens"]
            if inter:
                union = a["tokens"] | b["tokens"]
                score = sum(idf[t] for t in inter) / sum(idf[t] for t in union)
            why = []
            if shared:
                why.append("loc " + ",".join(sorted(shared)[:3]))
            if idref:
                why.append("id-ref")
            if score >= 0.1:
                why.append("title %.2f" % score)
            # Strong: named by ID, similar titles, two shared lines, or a
            # shared line plus some title overlap. One shared line alone is
            # usually two findings touching the same busy function.
            strong = (idref or score >= threshold or len(shared) >= 2
                      or (shared and score >= 0.1))
            if strong:
                reasons[i].append("%s(%s)" % (b["id"], "; ".join(why)))
                reasons[j].append("%s(%s)" % (a["id"], "; ".join(why)))
                parent[root(i)] = root(j)
            elif shared:
                related[i].append("%s(%s)" % (b["id"], why[0]))
                related[j].append("%s(%s)" % (a["id"], why[0]))
    groups, labels = {}, {}
    for i in range(len(rows)):
        if reasons[i]:
            groups.setdefault(root(i), []).append(i)
    for n, members in enumerate(sorted(groups.values(), key=lambda m: m[0]), 1):
        for i in members:
            labels[i] = "G%02d" % n
    return labels, reasons, related


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("reports", nargs="*", help="markdown audit reports")
    ap.add_argument("-o", "--out", help="CSV path (default: stdout)")
    ap.add_argument("--severity-map", help="JSON word->S1..S4/IDEA map, per report")
    ap.add_argument("--threshold", type=float, default=0.2,
                    help="weighted title overlap needed to flag a duplicate (default 0.2)")
    ap.add_argument("--hotspot", type=int, default=3,
                    help="ignore a file:line cited by more than N findings (default 3)")
    ap.add_argument("--same-report", action="store_true",
                    help="also flag duplicates inside one report")
    ap.add_argument("--summary", action="store_true", help="print counts to stderr")
    args = ap.parse_args(argv)
    if not args.reports:
        ap.print_help()
        return 0
    maps = load_map(args.severity_map)
    rows = []
    for path in args.reports:
        found = parse_report(path)
        if not found:
            print("warning: no '### <ID> <title>' findings in %s" % path, file=sys.stderr)
        rows.extend(enrich(f, maps) for f in found)
    labels, reasons, related = find_dups(rows, args.threshold, args.same_report, args.hotspot)
    cols = ["row", "source", "id", "title", "heading_severity", "severity_raw",
            "severity_norm", "severity_basis", "evidence", "effort", "locations",
            "id_refs", "dup_group", "dup_with", "related"]
    out = open(args.out, "w", newline="", encoding="utf-8") if args.out else sys.stdout
    w = csv.writer(out)
    w.writerow(cols)
    for i, r in enumerate(rows):
        w.writerow([i + 1, os.path.basename(r["source"]), r["id"], r["title"],
                    r["heading_severity"], r["severity_raw"], r["severity_norm"],
                    r["severity_basis"], r["evidence"], r["effort"],
                    ";".join("%s:%d%s" % (n, a, "-%d" % b if b != a else "")
                             for n, a, b in sorted(r["locs"])),
                    ";".join(r["id_refs"]), labels.get(i, ""), " ".join(reasons[i]),
                    " ".join(related[i])])
    if args.out:
        out.close()
    if args.summary:
        per_src, per_sev = {}, {}
        for r in rows:
            per_src[os.path.basename(r["source"])] = per_src.get(os.path.basename(r["source"]), 0) + 1
            per_sev[r["severity_norm"] or "unmapped"] = per_sev.get(r["severity_norm"] or "unmapped", 0) + 1
        print("findings: %d" % len(rows), file=sys.stderr)
        for k, v in sorted(per_src.items()):
            print("  %-50s %d" % (k, v), file=sys.stderr)
        print("severity: " + ", ".join("%s=%d" % kv for kv in sorted(per_sev.items())), file=sys.stderr)
        sizes = {}
        for g in labels.values():
            sizes[g] = sizes.get(g, 0) + 1
        print("duplicate groups: %d (rows flagged: %d)" % (len(sizes), len(labels)),
              file=sys.stderr)
        big = sorted(g for g, n in sizes.items() if n > 4)
        if big:
            print("large groups (probably chained, check pairs): " + ", ".join(
                "%s=%d" % (g, sizes[g]) for g in big), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
