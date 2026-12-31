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
import threading
import time

from .status import DEP_DONE, FINAL_ITEM

KV = "findings_dismissed"
TAG = re.compile(r"^\W*(FINDING|IDEA)\s*:\s*(.+?)\s*$", re.M | re.I)
# Report types whose report is itself a finding to act on. vgac and research report what they made or
# learned, not problems.
NOT_FINDINGS = {"vgac", "research"}
SECTION_CAP = 2500      # characters for the whole Open findings section in the plan prompt
TEXT_CAP = 160          # characters of text per listed finding
OWNER_SOURCE = "owner score"   # the source of the findings made from the owner's notes (goalrun.owner_findings)
OWNER_TEXT_CAP = 300    # characters of text per listed finding of that source: the notes are never cut short
VOICE_SOURCE = "owner playtest voice"   # the findings of a voice playtest's report (aos/playtalk.py); listed like the notes
LANDING_KV = "landing_findings"   # {"seen": {check: [signature]}, "open": [{id, source, text, after, ts}], "n": int}
LANDING_SOURCE = "landing check"  # findings of this source reach the plan only with goal_runs.web_gates
LANDING_CAP = 5                   # findings one check raises at one landing; a line says how many more there were
LANDING_OPEN = 200                # open check findings kept; the oldest go first
_LANDING_LOCK = threading.Lock()
LANDING_FILE = "landing-findings.md"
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


# ---- What came of the findings of report-type items (Reports, computed when Reports asks, never on a poll).
SUB_LINK = re.compile(r"(?<!\w)#(\d+)\.(\d+)(?!\d)")
LANDED_ITEM = ("merged", "applied")
OUTCOME_ORDER = ("landed", "open", "no_change", "stopped", "cancelled")   # the best outcome of the items that name a line


def _chain_outcome(ids, items):
    """How the work on one start ended, from the statuses of the start and its retries: landed (an attempt merged or
    was applied), open (the last attempt is not over), no_change (the last attempt found nothing to change),
    cancelled, or stopped (failed, conflict, test_failed, sent back with no later attempt)."""
    if any(items[i]["status"] in LANDED_ITEM for i in ids):
        return "landed"
    last = items[max(ids)]["status"]
    if last == "no_changes":
        return "no_change"
    if last == "cancelled":
        return "cancelled"
    return "stopped" if last in FINAL_ITEM else "open"


def report_outcomes(store, cfg, since=0, dismissed=None):
    """One row per report task type and model: what became of the FINDING and IDEA lines of its reports.

    Only a link that names the line itself counts: a later work item (not the report, not an attempt at it) whose title
    or description holds "#<report>.<line>" (an item of a report type is not counted: it only quotes the line). A line nothing names that way is "not known" (a plain "#742" may only
    mention the report, and the planner may have acted without naming it), never counted as dropped. Reports without
    any tagged line carry no line id, so they are counted but left out of the findings and the cost. Per line the
    best outcome of the starts that name it: landed (merged or applied), open, no_change (ALREADY DONE), stopped
    (failed, conflict, test_failed, sent back), cancelled. A line the planner dismissed by its id is dismissed.
    cost_per_confirmed is the priced cost of the reports that have lines over their landed lines, None without one."""
    every = {k for k, v in (cfg.get("task_types") or {}).items() if v.get("produces") == "report"}
    types = every - NOT_FINDINGS
    if not types:
        return []
    marks = ",".join("?" * len(types))
    reps = store.query(f"SELECT id, task_type, provider, model, review FROM work_items WHERE status = 'reported' "
                       f"AND created >= ? AND task_type IN ({marks})", (since, *sorted(types)))
    if not reps:
        return []
    items = {r["id"]: r for r in store.query("SELECT id, parent_id, status FROM work_items")}
    kids = {}
    for r in items.values():
        if r["parent_id"] is not None:
            kids.setdefault(r["parent_id"], []).append(r["id"])

    def root(i):
        seen = set()
        while items[i]["parent_id"] in items and i not in seen:
            seen.add(i)
            i = items[i]["parent_id"]
        return i

    def chain(i):
        ids, todo = [i], [i]
        while todo:
            for c in kids.get(todo.pop(), []):
                ids.append(c)
                todo.append(c)
        return ids

    low = min(r["id"] for r in reps)
    named = {}
    for w in store.query("SELECT id, title, description, task_type FROM work_items WHERE id > ?", (low,)):
        if w["task_type"] in every:      # a report that quotes the line is not work on it: it ends as "reported"
            continue
        for m in SUB_LINK.finditer(f"{w['title']}\n{w['description'] or ''}"):
            if int(m.group(1)) < w["id"]:
                named.setdefault((int(m.group(1)), int(m.group(2))), set()).add(root(w["id"]))
    if dismissed is None:
        dismissed = json.loads(store.kv_get(KV) or "{}")
    cost = {}
    for r in store.query(f"SELECT work_item_id, SUM(cost_usd) c, COUNT(*) n, SUM(cost_usd IS NULL) u FROM sessions "
                         f"WHERE work_item_id IN (SELECT id FROM work_items WHERE status = 'reported' AND created >= ? "
                         f"AND task_type IN ({marks})) GROUP BY work_item_id", (since, *sorted(types))):
        cost[r["work_item_id"]] = r
    rows = {}
    for r in reps:
        g = rows.setdefault((r["task_type"], r["model"]), {
            "task_type": r["task_type"], "provider": r["provider"], "model": r["model"], "reports": 0,
            "with_lines": 0, "findings": 0, "planned": 0, "landed": 0, "open": 0, "no_change": 0, "stopped": 0,
            "cancelled": 0, "dismissed": 0, "not_known": 0, "cost": 0.0, "sessions": 0, "unpriced": 0})
        g["reports"] += 1
        lines = tagged(r["review"])
        if not lines:
            continue
        g["with_lines"] += 1
        c = cost.get(r["id"])
        if c:
            g["cost"] += c["c"] or 0.0
            g["sessions"] += c["n"]
            g["unpriced"] += c["u"] or 0
        for n in range(1, len(lines) + 1):
            g["findings"] += 1
            starts = named.get((r["id"], n))
            if starts:
                g["planned"] += 1
                best = min((_chain_outcome(chain(s), items) for s in starts), key=OUTCOME_ORDER.index)
                g[best] += 1
            elif str(r["id"]) in dismissed or f"{r['id']}.{n}" in dismissed:
                g["dismissed"] += 1
            else:
                g["not_known"] += 1
    out = []
    for g in rows.values():
        g["cost"] = round(g["cost"], 4)
        g["cost_per_confirmed"] = round(g["cost"] / g["landed"], 4) if g["landed"] and g["unpriced"] < g["sessions"] else None
        out.append(g)
    return sorted(out, key=lambda g: (str(g["task_type"]), str(g["model"])))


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

    # ---- findings from code-run checks (landing checks, the tree scan): no work item, ids "#0.<n>"
    def raise_landing(self, check, items, source=LANDING_SOURCE, cap=LANDING_CAP):
        """items: [(signature, text)], what a check found just now. Only those whose signature the last run of
        the same check did not have become findings (at most `cap`, then one line says how many more there
        were). Returns the texts raised. A signature is kept only while a check keeps finding it, so a
        problem that comes back is raised again."""
        with _LANDING_LOCK:
            st = json.loads(self.store.kv_get(LANDING_KV) or "{}")
            st.setdefault("seen", {})
            st.setdefault("open", [])
            old = set(st["seen"].get(check) or [])
            st["seen"][check] = [sig for sig, _ in items][:500]
            new = [t for sig, t in items if sig not in old]
            if not new:
                self.store.kv_set(LANDING_KV, json.dumps(st))
                return []
            texts = [f"{check}: {t}"[:300] for t in new[:cap]]
            if len(new) > cap:
                texts.append(f"{check}: {len(new) - cap} more not listed")
            after = self.store.query("SELECT MAX(id) n FROM work_items")[0]["n"] or 0
            for t in texts:
                st["n"] = int(st.get("n") or 0) + 1
                st["open"].append({"id": f"0.{st['n']}", "source": source, "text": t, "after": after,
                                   "ts": time.time()})
            st["open"] = st["open"][-LANDING_OPEN:]
            self.store.kv_set(LANDING_KV, json.dumps(st))
        self._write_landing_file()
        return texts

    def _write_landing_file(self):
        """Every open finding of the code-run checks, in .aos/landing-findings.md, whether or not a plan sees them."""
        try:
            os.makedirs(self.cfg.dir, exist_ok=True)
            with open(os.path.join(self.cfg.dir, LANDING_FILE), "w", encoding="utf-8") as fh:
                fh.write("# Findings of the checks run after landings and at goal end\n\n")
                for f in self.landing_open():
                    fh.write(f"## #{f['id']} ({f['source']})\n{f['text']}\n\n")
        except OSError as e:
            if hasattr(self, "log"):
                self.log("findings", f"could not write {LANDING_FILE}: {e}")

    def landing_open(self):
        """The open findings of code-run checks, newest first, as open_findings lists them. One is closed by
        a dismissal or by a later work item that names it (#0.3)."""
        mine = json.loads(self.store.kv_get(LANDING_KV) or "{}").get("open") or []
        if not mine:
            return []
        dismissed = self.findings_dismissed()
        later = self.store.query("SELECT id, title, description FROM work_items WHERE id > ? AND status <> 'cancelled'",
                                 (min(f["after"] for f in mine),))
        out = []
        for f in reversed(mine):
            named = re.compile(rf"#{re.escape(f['id'])}(?!\d)")
            if f["id"] in dismissed or any(w["id"] > f["after"] and named.search(f"{w['title']}\n{w['description'] or ''}")
                                           for w in later):
                continue
            out.append({"id": f["id"], "kind": "FINDING", "item": 0, "source": f["source"], "text": f["text"]})
        return out

    def open_findings(self, everything=False):
        """The findings no later item names and no plan dismissed, newest first:
        [{"id": "742" or "742.2", "kind": "REPORT"|"FINDING"|"IDEA", "item": 742, "text": ...}]. The findings of
        code-run checks come first (ids "0.n"). Those of the landing checks are left out unless
        goal_runs.web_gates is on or everything is true (they are in .aos/landing-findings.md meanwhile)."""
        land = self.landing_open()
        if not everything and not (self.cfg.data.get("goal_runs") or {}).get("web_gates"):
            land = [f for f in land if f["source"] != LANDING_SOURCE]
        reports = {k for k, v in self.cfg["task_types"].items() if v.get("produces") == "report"}
        cols = "SELECT id, title, task_type, status, review FROM work_items "
        rows = list(self.store.query(cols + "WHERE status IN ('reported','merged') ORDER BY id DESC LIMIT 400"))
        # A window of their own: many items that changed nothing never crowd out the reports and merged items.
        rows += self.store.query(cols + "WHERE status = 'no_changes' ORDER BY id DESC LIMIT 100")
        rows.sort(key=lambda r: r["id"], reverse=True)
        points = self.store.query("SELECT MIN(id) AS n FROM work_items WHERE open_point != '{}'")[0]["n"]
        if not rows and points is None:
            return land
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
        out = land + self.not_delivered(dismissed) + self.check_findings(later, dismissed)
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

    def not_delivered(self, dismissed):
        """Items that ended without all of their work because it could not be done, as findings, until an item made after
        one ended names it, it is tried again, or a plan dismisses it."""
        out = []
        for r in self.store.query(f"SELECT id, title, ended, undelivered FROM work_items WHERE status IN {DEP_DONE} "
                                  "AND undelivered<>'' ORDER BY id DESC LIMIT 100"):
            newer = self.store.query("SELECT title, description, parent_id FROM work_items WHERE id > ? AND status<>'cancelled' "
                                     "AND (parent_id=? OR created > ?)", (r["id"], r["id"], r["ended"] or 0))
            if str(r["id"]) not in dismissed and not any(
                    w["parent_id"] == r["id"] or re.search(rf"#{r['id']}\b", f"{w['title']}\n{w['description'] or ''}")
                    for w in newer):
                out.append({"id": str(r["id"]), "kind": "NOT DELIVERED", "item": r["id"],
                            "text": f"{r['title'][:80]}: {' '.join(r['undelivered'].split())}"})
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
            cap = OWNER_TEXT_CAP if f.get("source") in (OWNER_SOURCE, VOICE_SOURCE) else TEXT_CAP
            line = f"- #{f['id']} {f['kind']}: {_one_line(f['text'])[:cap]}"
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
