"""Reads the model-router skill (planning) and the project's training document at run time.

Only the sections each prompt needs are pasted in, so prompts stay small (skill section 11) and
edits to the skill or the training document take effect on the next plan, brief or review.
"""
import os
import re
import time

from .records import knowledge_files

# Used when the skill is not installed, so AOS still applies the same discipline.
FALLBACK = {
    "route": ("Default every item to the cheapest tier. Choose a higher tier only when the task is complex "
              "enough to need it, and name the specific way the cheaper model would fall short; a label such "
              "as 'debugging' is not a reason. Designs, interfaces and test oracles that later work is judged "
              "by warrant a higher tier."),
    "split": ("Piece size matters more than model choice. One item per small unit: a file, a module, a few "
              "pages of a doc. For coding, name the targeted test or build command that checks the item."),
}

# The reviewer's rules are AOS's own, not the skill's: the skill's are written for an orchestrator that runs
# commands and approves commits, and the reviewer only reads. The order of checks is in REVIEW_BRIEF.
REVIEW_RULES = """\
- Read the changed functions and risky lines in their files, not only the hunks: a clean stat hides wrong logic.
- Treat the report as claims. Check in the code the ones your verdict rests on, above all surprising ones.
- Follow the values: wrong conditions, off-by-one limits, swapped arguments, empty or missing input, state
  left behind by an early return, two sessions or requests at once.
- Leftovers are defects: debug output or flags, skipped or disabled tests, environment bypasses, dead code.
- A test counts when it would fail without the change. One that only restates the code, or takes its
  expected values from the code's own output, proves nothing.
- A new check, gate or setting must be able to fail, and must change what it says it changes.
- A limit, tolerance, audit rule or assertion made easier to pass is a defect unless the item asks for it, because a loosened check hides the defect it was written to catch: send back, kind `bug`, naming file:line.
- For bugfix and debugging: the report either traces the fault from the reading that showed it to the changed line, or says `CAUSE: not proven` and names the reading the next run must show, having changed only logging or tests. A fix with neither is a guess: send back, kind `incomplete`, because guessed fixes of this kind were fixed again a third of the time.
- UI and pictures: open the evidence. The right screen, size and state (empty, loading, error, long text),
  nothing hidden, cut off or overlapping, labels as asked."""


def _expand(path):
    return os.path.abspath(os.path.expanduser(path)) if path else ""


def sections(text, level=2):
    """Heading -> body for every '## ' heading (or '### ' with level=3)."""
    marks = "#" * level + " "
    out, head, buf = {}, None, []
    for line in text.splitlines():
        if line.startswith(marks):
            if head is not None:
                out[head] = "\n".join(buf).strip()
            head, buf = line[len(marks):].strip(), []
        elif head is not None:
            buf.append(line)
    if head is not None:
        out[head] = "\n".join(buf).strip()
    return out


def _pick(secs, *needles):
    parts = []
    for n in needles:
        for h, body in secs.items():
            if n.lower() in h.lower():
                parts.append(f"### {h}\n{body}")
                break
    return "\n\n".join(parts)


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


# Training sections a plan needs in full; the other headings are only named.
PLAN_HEADINGS = re.compile(r"rules|plan|planning|override|never|always", re.I)
# Largest Tried and dropped text sent with a plan, in characters.
TRIED_CAP = 2000
# Most database rows sent in Tried and dropped; they come before the knowledge bullets.
DB_FIRST = 12
# Statuses of an attempt that did not succeed. Any other ("retried" aside) succeeded or is still in progress.
UNSUCCESSFUL = ("cancelled", "failed", "no_changes", "test_failed", "sent_back", "conflict")
# Longest reason shown beside a Tried and dropped item; short, so many items still fit under TRIED_CAP.
REASON_CAP = 80
# One line never takes more than this, so one long review cannot fill the cap.
LINE_CAP = 300
# "Did not pass first time": how far back it looks, its most lines and the longest one.
FIRST_PASS_DAYS, FIRST_PASS_LINES, FIRST_PASS_LINE = 30, 4, 150
RULES_PER_PLAN = 2
FIRST_PASS_HEAD = f"Did not pass first time, last {FIRST_PASS_DAYS} days (plan so these do not recur):"
# A group of RULE_AT items or more asks the orchestrator, which reads the code, for a specific rule.
RULE_AT, RULE_MARK = 3, ", propose a rule"
RULE_ASK = (f'For a line marked "{RULE_MARK[2:]}", put one specific rule in your reply\'s "proposals" if you can '
            "name what prevents it, at most two per plan. First check that no setting does it already and no rule "
            "or waiting proposal says the same.")


def _clip(line):
    return line if len(line) <= LINE_CAP else line[:LINE_CAP - 3] + "..."


def _dropped_ids(store, limit):
    """The ids, newest first, of the chains (attempts linked by parent_id) that were given up, each by its last
    attempt. A chain is left out when any attempt in it succeeded or is still in progress, and when a plan
    replaced it (the "Replaced by" mark Engine._apply_replaces leaves): that work moved to other items. Two
    queries of small columns, so it stays cheap with thousands of items."""
    rows = sorted(store.query("SELECT id, parent_id, status, substr(notes, 1, 13) mark FROM work_items"),
                  key=lambda r: r["id"])
    # The kv mark is kept because a stopped session rewrites its item's notes when it ends.
    replaced = {r["k"] for r in store.query("SELECT k FROM kv WHERE k LIKE 'replaced:%'")}
    root, last, kept = {}, {}, set()
    for r in rows:                      # oldest first: a parent is always older than its retry
        top = root[r["id"]] = root.get(r["parent_id"], r["id"])
        last[top] = r
        if (r["status"] not in UNSUCCESSFUL + ("retried",) or r["mark"] == "Replaced by #"
                or f"replaced:{r['id']}" in replaced):
            kept.add(top)
    ids = [r["id"] for top, r in last.items() if top not in kept and r["status"] in UNSUCCESSFUL]
    return sorted(ids, reverse=True)[:limit]


def _reason(row):
    """Why an attempt did not succeed, in one short line: its review, or else its notes."""
    text = " ".join(str(row["review"] or row["notes"] or "").split())
    return text if len(text) <= REASON_CAP else text[:REASON_CAP - 3] + "..."


def cut_section(text, limit, path=""):
    """The text cut to at most `limit` characters, at a line boundary, with a pointer line at the end.
    The pointer names the file that holds the rest when there is one. Text within the limit is kept whole."""
    if len(text) <= limit:
        return text
    where = f"; the rest is in {path}" if path else ""
    note = f"\n... cut at {limit} characters{where}"
    head = text[:max(0, limit - len(note))]
    cut = head.rfind("\n")
    return (head[:cut] if cut > 0 else head) + note


class Policy:
    def __init__(self, cfg):
        self.cfg = cfg

    @property
    def skill_dir(self):
        """The model-router skill in use. "aos:<name>", and the old default ~/.claude/skills/model-router
        that configs made before skills were bundled still hold, mean the copy in aos-skills/."""
        from .skills import BUNDLED
        v = (self.cfg["skill_dir"] or "").strip()
        if v.startswith("aos:"):
            return os.path.join(BUNDLED, v[4:])
        if v.replace("\\", "/").rstrip("/") == "~/.claude/skills/model-router":
            return os.path.join(BUNDLED, "model-router")
        return _expand(v)

    def skill_found(self):
        return os.path.isfile(os.path.join(self.skill_dir, "SKILL.md"))

    def _skill(self, rel):
        return _read(os.path.join(self.skill_dir, rel))

    def plan_rules(self):
        """Routing and splitting rules for the orchestrator's plan prompt."""
        secs = sections(self._skill("SKILL.md"))
        text = _pick(secs, "Pick the route", "Split into small pieces")
        if not text:
            return FALLBACK["route"] + "\n\n" + FALLBACK["split"]
        # The skill's tables name Claude Code agent calls; in AOS the tiers stand in for them.
        return (text + "\n\nIn this application the model tiers are named cheap, mid and top for each task type; "
                "cheap stands for the skill's Haiku default. Ignore the 'Agent call' column: the app starts "
                "the sessions.")

    def review_rules(self):
        return REVIEW_RULES

    # ------------------------------------------------------------------ training document
    def training_path(self):
        p = os.path.expanduser(self.cfg["training_doc"] or "")
        if not p:
            # The records' RULES.md (aos/records.py), where the training document moves; before that, or
            # when git tracks .aos, .aos/TRAINING.md.
            rules = os.path.join(self.cfg.dir, "records", "RULES.md")
            return rules if os.path.isfile(rules) else os.path.join(self.cfg.dir, "TRAINING.md")
        return p if os.path.isabs(p) else os.path.join(self.cfg.repo, p)   # relative paths are from the repo

    def training(self, limit=6000):
        """The training document's sections a plan needs (rules, planning, overrides, never and always),
        up to limit characters. The other headings are named, with the path, so the plan can read them."""
        path = self.training_path()
        text = _read(path)
        if not text.strip():
            return ""
        secs = sections(text)
        if not secs:
            return cut_section(text, limit, path)
        # The text above the first heading goes first and counts toward the limit.
        lines = text.splitlines()
        first = next((i for i, l in enumerate(lines) if l.startswith("## ")), len(lines))
        pre = cut_section("\n".join(lines[:first]).strip(), limit // 3)   # a long preamble leaves room for the sections
        keep = {h: b for h, b in secs.items() if PLAN_HEADINGS.search(h)}
        parts = ([pre] if pre else []) + [f"## {h}\n{b}" for h, b in keep.items()]
        others = [h for h in secs if h not in keep]
        tail = (f"Other sections (read {path} when the goal concerns them): " + ", ".join(others)) if others else ""
        # The list of other headings takes at most a third of the limit (a document with very many headings
        # names the first ones and says where the rest are); the kept sections take the rest, with the tail
        # line after them, so the whole text never goes over the limit.
        if tail:
            tail = cut_section(tail, limit // 3)
        room = max(0, limit - (len(tail) + 2 if tail else 0))
        body = cut_section("\n\n".join(parts), room, path)
        out = body + ("\n\n" if body and tail else "") + tail
        return out if len(out) <= limit else cut_section(body, limit, path)

    def brief_background(self, limit=4000):
        """The training document's Briefs section: pasted, not paraphrased, into every brief."""
        secs = sections(_read(self.training_path()))
        body = next((b for h, b in secs.items() if re.search(r"\bbriefs?\b", h, re.I)), "")
        return body[:limit]

    def not_first_pass(self, store):
        """First attempts of the last FIRST_PASS_DAYS that were sent back, failed the batch tests or
        conflicted, grouped by (task type, send-back kind), most often first. Infrastructure failures teach
        a plan nothing, so they are not counted."""
        rows = store.query(
            "SELECT id, title, task_type, status, notes, review, review_kind FROM work_items WHERE parent_id IS NULL "
            "AND COALESCE(ended, updated, created) >= ? ORDER BY id DESC",
            (time.time() - FIRST_PASS_DAYS * 86400,))
        groups = {}
        for r in rows:
            # A retried item keeps its old status at the start of its notes.
            was = str(r["notes"] or "").split(":")[0] if r["status"] == "retried" else r["status"]
            kind = r["review_kind"] or {"sent_back": "other", "test_failed": "batch tests",
                                        "conflict": "merge conflict"}.get(was)
            if not kind:
                continue
            g = groups.setdefault((r["task_type"], kind), {"type": r["task_type"], "kind": kind, "count": 0,
                                                           "example": ""})
            g["count"] += 1
            if not g["example"]:
                # A batch or merge failure leaves the accepting review in the row: no reason to show.
                why = "" if kind in ("batch tests", "merge conflict") else _reason(r)
                g["example"] = f"#{r['id']} {' '.join(str(r['title']).split())[:40]}" + (f": {why}" if why else "")
        return sorted(groups.values(), key=lambda g: -g["count"])

    def first_pass(self, store):
        """(lines, asked): the plan's "did not pass first time" lines and, for those that ask for a rule, the
        (kv key, count) to mark once a plan has carried them. A group asks again only when it has doubled."""
        records = (getattr(self.cfg, "data", self.cfg).get("records") or {}).get("enabled", True)
        lines, asked = [], []
        for g in self.not_first_pass(store)[:FIRST_PASS_LINES]:
            line = f"- {g['type']}, {g['kind']}: {g['count']} (e.g. {g['example']})"[:FIRST_PASS_LINE]
            if records and g["count"] >= RULE_AT and len(asked) < RULES_PER_PLAN:
                key = f"rule_proposed:{g['type']}:{g['kind']}"
                if g["count"] >= 2 * int(store.kv_get(key) or 0):
                    line += RULE_MARK
                    asked.append((key, g["count"]))
            lines.append(line)
        return lines, asked

    def tried_and_dropped(self, store, limit=30):
        """The Tried and dropped lines for the plan, at most TRIED_CAP characters. First the chains of
        attempts in the database that were given up (newest first, each by its last attempt, with the reason
        and the path of its brief), then the bullets of the knowledge files' Tried and dropped sections
        (newest file first)."""
        kdir = os.path.join(self.cfg.dir, "records", "knowledge")
        # Database rows first, so the recent dropped items always get through; they may not be folded into
        # the knowledge files yet.
        ids = _dropped_ids(store, min(limit, DB_FIRST))
        rows = store.query(f"SELECT id, title, status, notes, review FROM work_items WHERE id IN "
                           f"({','.join('?' * len(ids))}) ORDER BY id DESC", tuple(ids)) if ids else []
        lines = []
        for r in rows:
            title = str(r["title"] or "").replace("\n", " ")[:80]
            why = _reason(r)
            lines.append(_clip(f"- #{r['id']} {title} [{r['status']}]{': ' + why if why else ''} "
                               f"(brief: .aos/briefs/{r['id']}.md)"))
        for path in knowledge_files(os.path.join(self.cfg.dir, "records")):
            secs = sections(_read(path))
            body = next((b for h, b in secs.items() if h.lower() == "tried and dropped"), "")
            lines += [_clip(l.strip()) for l in body.splitlines() if l.strip().startswith("- ")]
        # No line here starts "- #": a later plan of the same conversation takes only those, the new ones.
        missed, asked = self.first_pass(store)
        if missed:
            head = [FIRST_PASS_HEAD] + ([RULE_ASK] if asked else [])
            lines = head + missed + (["Dropped:"] + lines if lines else [])
        if sum(len(l) + 1 for l in lines) <= TRIED_CAP:
            return "\n".join(lines)
        tail = f"Older items: {kdir}, and older items in .aos/briefs"
        kept, size = [], 0
        for l in lines:
            if size + len(l) + 1 + len(tail) + 1 > TRIED_CAP:
                break
            kept.append(l)
            size += len(l) + 1
        return "\n".join(kept + [tail])
