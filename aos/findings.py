"""Findings: problems and ideas that agents report, kept until work acts on them.

A finding is either a whole check report (a report-type item that reported, such as a playtest,
visual-check or code-review) or one line an implementer or reporter ends its report with:

    FINDING: <a defect it saw outside its own item, and where>
    IDEA: <a change that would make the product better to use or play, and where>

An open point that a run did not confirm (aos/openchecks.py) is listed with them as #742.0.

A finding is open until a later work item names its id in its title or description (#742 for a report,
#742.2 for the second tagged line of item 742's report), or the orchestrator dismisses it with a reason.
Every plan request lists the open ones, so a finding no plan has acted on keeps coming back instead of
sitting in a report file nobody reads.
"""
import json
import os
import re
import time

KV = "findings_dismissed"
TAG = re.compile(r"^\W*(FINDING|IDEA)\s*:\s*(.+?)\s*$", re.M | re.I)
# Report types whose report is itself a finding to act on. vgac and research report what they made or
# learned, not problems.
NOT_FINDINGS = {"vgac", "research"}
SECTION_CAP = 2500      # characters for the whole Open findings section in the plan prompt
TEXT_CAP = 160          # characters of text per listed finding
FILE_NAME = "findings.md"   # every open finding in full, in the engine's .aos folder

PLAN_SECTION = """
## Open findings (reported, and no work item has acted on them yet)
Each is a report or a line an agent ended its report with. Plan work for the ones that are defects in what
is built (broken, unreachable, wrong, missing) even when the goal does not name them, unless they conflict
with the goal; plan IDEA lines when they serve the goal or the design brief. Name the finding's id (#742 or
#742.2) in the description of the item that acts on it: that is how AOS knows it is picked up. To drop one,
add "dismissed": [{{"id": "#742.2", "why": "..."}}] to your reply. Ids already dismissed do not come back.
{lines}
"""


def tagged(text):
    """[(kind, text)] for the FINDING: and IDEA: lines of a report, in order."""
    return [(k.upper(), v[:300]) for k, v in TAG.findall(text or "")]


class FindingsMixin:
    def findings_dismissed(self):
        return json.loads(self.store.kv_get(KV) or "{}")

    def dismiss_findings(self, entries):
        """entries: [{"id": "#742.2", "why": "..."}] from a plan reply. Returns how many were new."""
        have = self.findings_dismissed()
        n = 0
        for e in entries or []:
            if not isinstance(e, dict):
                continue
            fid = str(e.get("id") or "").strip().lstrip("#")
            if re.fullmatch(r"\d+(?:\.\d+)?", fid) and fid not in have:
                have[fid] = {"why": str(e.get("why") or "")[:300], "ts": time.time()}
                n += 1
        if n:
            self.store.kv_set(KV, json.dumps(have))
        return n

    def open_findings(self):
        """The findings no later item names and no plan dismissed, newest first:
        [{"id": "742" or "742.2", "kind": "REPORT"|"FINDING"|"IDEA", "item": 742, "text": ...}]."""
        reports = {k for k, v in self.cfg["task_types"].items() if v.get("produces") == "report"}
        cols = "SELECT id, title, task_type, status, review FROM work_items "
        rows = list(self.store.query(cols + "WHERE status IN ('reported','merged') ORDER BY id DESC LIMIT 400"))
        # A window of their own: many items that changed nothing never crowd out the reports and merged items.
        rows += self.store.query(cols + "WHERE status = 'no_changes' ORDER BY id DESC LIMIT 100")
        rows.sort(key=lambda r: r["id"], reverse=True)
        points = self.store.query("SELECT MIN(id) AS n FROM work_items WHERE open_point != '{}'")[0]["n"]
        if not rows and points is None:
            return []
        later = self.store.query("SELECT id, title, description, corrects FROM work_items WHERE id > ? "
                                 "AND status <> 'cancelled'",
                                 (min([r["id"] for r in rows] + ([points] if points else [])),))
        dismissed = self.findings_dismissed()
        named = {}
        for w in later:
            for m in re.finditer(r"#(\d+)(?:\.(\d+))?", f"{w['title']}\n{w['description'] or ''}"):
                named.setdefault(m.group(1), []).append((w["id"], m.group(2)))

        def picked(item_id, sub=None):
            for wid, wsub in named.get(str(item_id), []):
                if wid > item_id and (sub is None or wsub is None or wsub == str(sub)):
                    return True
            return False

        # First: a check a run saw fail is surer than a line a session noted.
        out = self.check_findings(later, dismissed)
        for r in rows:
            text = r["review"] or ""
            if r["status"] in ("merged", "no_changes"):
                s = self.store.query("SELECT summary FROM sessions WHERE work_item_id=? AND role='implementer' "
                                     "ORDER BY id DESC LIMIT 1", (r["id"],))
                text = (s[0]["summary"] if s else "") or ""
            for n, (kind, line) in enumerate(tagged(text), 1):
                fid = f"{r['id']}.{n}"
                if fid not in dismissed and str(r["id"]) not in dismissed and not picked(r["id"], n):
                    out.append({"id": fid, "kind": kind, "item": r["id"], "text": line})
            if r["status"] == "reported" and r["task_type"] in reports and r["task_type"] not in NOT_FINDINGS \
                    and str(r["id"]) not in dismissed and not picked(r["id"]) and not tagged(text):
                first = next((l.strip(" *#-") for l in text.splitlines() if l.strip()), "")[:200]
                out.append({"id": str(r["id"]), "kind": "REPORT", "item": r["id"],
                            "text": f"{r['title'][:100]} ({r['task_type']}): {first}"})
        return out

    def findings_section(self):
        """The plan request's open findings, or '' when there are none.

        Lists the newest first, one line each, until the section would pass SECTION_CAP. The last
        line then says how many are left and where the full list is. Every call also rewrites
        .aos/findings.md with all open findings in full."""
        found = self.open_findings()
        path = os.path.join(self.cfg.dir, FILE_NAME)
        try:
            os.makedirs(self.cfg.dir, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("# Open findings\n\n")
                if not found:
                    fh.write("None open.\n")
                for f in found:
                    fh.write(f"## #{f['id']} {f['kind']}\n{f['text']}\n\n")
        except OSError as e:
            # The plan still goes out with the capped section; only the full list is missing.
            if hasattr(self, "log"):
                self.log("findings", f"could not write {path}: {e}")
        if not found:
            return ""
        budget = SECTION_CAP - len(PLAN_SECTION.format(lines=""))
        lines = []
        for f in found:
            line = f"- #{f['id']} {f['kind']}: {_one_line(f['text'])[:TEXT_CAP]}"
            more = f"- and {len(found) - len(lines) - 1} more in {path}"
            if len("\n".join(lines + [line, more])) > budget:
                break
            lines.append(line)
        while len(lines) < len(found):
            more = f"- and {len(found) - len(lines)} more in {path}"
            if len("\n".join(lines + [more])) <= budget:
                lines.append(more)
                break
            lines.pop()      # the pointer line needs room: drop the last listed finding
        return PLAN_SECTION.format(lines="\n".join(lines))


def _one_line(text):
    """The first non-empty line of a text, with runs of spaces made into one."""
    first = next((l for l in (text or "").splitlines() if l.strip()), "")
    return " ".join(first.split())
