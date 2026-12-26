"""Open points: what a session barred from Unity could not run, carried to a run that can.

An item's NOT RUN HERE text is kept on its row (work_items.open_point) and is open once the item has
landed. Sessions of a type that runs Unity get the open ones in their brief and answer each with a CHECK
line. "confirmed" closes a point; "not confirmed", or no look by two runs, closes it and lists it for the
planner as a finding. Nothing here starts a session.

In a Unity project a merged `ui` item gets a point of its own when its session made none: its pass mark names
the screens and states to look at (checks_ui_merged). So does any item with conditions left to a later Unity run
(settled_by "later", aos/canmeet.py) whose session named none.
"""
import re

from . import providers
from .canmeet import conditions
from .status import MERGED

SHOWN = 10              # open points in one brief
LOOKS = 2               # runs that did not look before the planner hears of it
ANSWER_RE = (r"(?im)^\W*CHECK[ \t]*#(\d+)[ \t*_`]*:[ \t*_`]*(confirmed|not confirmed|not looked at)\b"
             r"[ \t*_`:;,.\-\u2013\u2014]*(.*?)[ \t*_`\r]*$")

BRIEF = """## Checks earlier items could not run
You can run them. Answer each with its own line in your report, and change nothing for them:
`CHECK #<id>: confirmed | not confirmed | not looked at - <the value you read>`
{lines}"""

_LANDED = "status IN (%s)" % ",".join(f"'{s}'" for s in MERGED)


class OpenChecksMixin:
    def checks_note(self, item, what):
        """Keep what this attempt could not run. Later attempts inherit it (_next_attempt)."""
        self.store.update("work_items", item["id"], open_point={"what": " ".join(what.split())})

    def checks_ui_merged(self, item):
        """A merged `ui` item in a Unity project, whose session made no NOT RUN HERE point, is owed a look at
        the screens and states its pass mark names, and one of any type the conditions it left to a later Unity run.
        Called where an item lands; it never fails a merge."""
        try:
            row = self.store.get("work_items", item["id"])
            left = [n for n, s in enumerate(row["settled_by"], 1) if s["by"] == "later"] \
                if row and not self._checks_here(row) else []
            if (not row or row["task_type"] != "ui" and not left or row["open_point"] or self.tools.unity_project() is None
                    or "game-unity" not in self.packs_active()):
                return
            if left:
                marks = conditions(row["pass_mark"])
                marks = [marks[n - 1] for n in left] if len(marks) == len(row["settled_by"]) else marks
                what = "; ".join(" ".join(m.split())[:300] for m in marks)[:900]
                self.checks_note(row, what if row["task_type"] != "ui" else f"look, as a player sees it: {what}")
                return
            mark = " ".join((row["pass_mark"] or row["title"] or "").split())[:300]
            self.checks_note(row, f"look at the screens and states this ui item's pass mark names, as a player "
                                  f"sees them: {mark}")
        except Exception as ex:
            self.log("item", f"#{item['id']}: no look point made: {ex}")

    def _checks_here(self, item):
        """Whether this item's sessions can settle open points."""
        return (self.tools.unity_project() is not None
                and self._runs_unity(self.cfg["task_types"].get(item["task_type"]) or {}))

    def _superseded_by(self):
        """{item id: newest landed item that corrects it}."""
        out = {}
        for w in self.store.query(f"SELECT id, corrects FROM work_items WHERE {_LANDED} AND corrects != '[]' "
                                  "ORDER BY id"):
            out.update({n: w["id"] for n in w["corrects"]})
        return out

    def _open_points(self):
        """The landed items with an open point, newest first. A reverted item is no longer landed; one a
        later landed item corrects is superseded."""
        gone = self._superseded_by()
        rows = self.store.query(f"SELECT id, parent_id, open_point FROM work_items WHERE {_LANDED} "
                                "AND open_point != '{}' ORDER BY id DESC")
        return [r for r in rows if not r["open_point"].get("state")
                and not any(gone.get(n, 0) > n for n in (r["id"], self._root(r)["id"]))]

    def checks_brief(self, item):
        """The brief's list of open points, "" when there are none or this type cannot run them. Notes
        that this item was given them, so that saying nothing counts as not looked at."""
        if not self._checks_here(item):
            return ""
        with self.store.lock:
            found = self._open_points()
            if not found:
                return ""
            root = self._root(item)["id"]
            for r in found[:SHOWN]:
                point = r["open_point"]
                if root not in point.get("given", []):
                    self.store.update("work_items", r["id"],
                                      open_point=dict(point, given=point.get("given", []) + [root]))
        lines = [f"- #{r['id']}: {r['open_point']['what']}" for r in found[:SHOWN]]
        if len(found) > SHOWN:
            lines.append(f"({len(found) - SHOWN} more open, left out)")
        return BRIEF.format(lines="\n".join(lines))

    def checks_take(self, item, report):
        """Settle points from a finished run's report. A send-back keeps its root, so a chain is one run."""
        if not self._checks_here(item):
            return
        said = {int(n): (a.lower(), value[:300])
                for n, a, value in re.findall(ANSWER_RE, providers.FILE_BLOCK.sub("", report or ""))}
        root = self._root(item)["id"]
        with self.store.lock:
            for r in self.store.query("SELECT id, open_point FROM work_items WHERE open_point != '{}'"):
                point, (answer, value) = r["open_point"], said.get(r["id"], ("", ""))
                state = point.get("state", "")
                # A failure one run saw outranks another's "confirmed".
                if state and not (state == "confirmed" and answer == "not confirmed"):
                    continue
                if answer == "confirmed":
                    point = dict(point, state="confirmed")
                elif answer == "not confirmed":
                    point = dict(point, state="not confirmed", value=value, by=item["id"])
                elif root in point.get("given", []) and root not in point.get("looked", []):
                    point = dict(point, looked=point.get("looked", []) + [root])
                    if len(point["looked"]) >= LOOKS:
                        point.update(state="not checked", value=value, by=item["id"])
                else:
                    continue
                if point.get("by") == item["id"]:
                    # Only work made from here on can have picked the finding up.
                    point["after"] = self.store.query("SELECT MAX(id) AS n FROM work_items")[0]["n"]
                self.store.update("work_items", r["id"], open_point=point)

    def check_findings(self, later, dismissed):
        """The points that reached the planner and that no later work has picked up, newest first. later:
        the work items that could name them."""
        out = []
        rows = self.store.query(f"SELECT id, parent_id, open_point FROM work_items WHERE {_LANDED} "
                                "AND open_point != '{}' ORDER BY id DESC")
        for r in rows:
            point, fid = r["open_point"], f"{r['id']}.0"
            if point.get("state") not in ("not confirmed", "not checked") or fid in dismissed \
                    or str(r["id"]) in dismissed:
                continue
            ids = {r["id"], self._root(r)["id"]}
            named = re.compile(rf"#{r['id']}(?!\.[1-9])(?!\d)")
            if any(w["id"] > point["after"] and (ids & set(w["corrects"])
                                                 or named.search(f"{w['title']}\n{w['description'] or ''}"))
                   for w in later):
                continue
            seen = (f"#{point['by']} read: {point['value'] or '(no value given)'}" if point["state"] == "not confirmed"
                    else f"no run looked, {LOOKS} tried")
            out.append({"id": fid, "kind": point["state"].upper(), "item": r["id"],
                        "text": f"{seen}; to check: {point['what']}"})
        return out
