"""After launch (PlanLifeMixin): the next epic written from what was learned, with the user or while they are away,
changes to the plan with the list of work they leave out of date, drift, and what Stop here and Carry on do.

State is the wizard record's "life" dict:
  writing  the epic id the "epic" stage is being written for, or the word "change"
  start    an epic approved and waiting to be started by the tick
  auto     unattended work in progress: {eid, step: turn|check|commit|start, started, mark, fixes}
  halt     {eid, why}: unattended work stopped and says why; the card offers Plan it or Stop here
  affected {ids, sections, items, merged, running}: what the last approved change left out of date
  impact {eid, edit, replace, keep, ...}: the verdicts of a replan that wait for the user (the impact card)
  away_change: a change of direction AOS is applying without the user (feedback.py)
  ids      every requirement and epic id ever approved: an id is never used again
  away     what was decided while the user was away, to list on return
  amend    {eid, goal, on, ids}: the epic being planned again, whose queued items the reply must give a verdict
  replace  {eid, ts, items}: queued items that plan would replace; they do not start until the user answers
The record changes only through wizard_update."""
import difflib
import json
import os
import re
import time

from . import git_ops, planform, planstages, projectdocs
from .planner import _Wait, _hash, _load, _store
from .status import IN_FLIGHT

PLAN_DOCS = (planstages.PRODUCT, planstages.UX, planstages.UI_GUIDE, planstages.DESIGN_BRIEF, planstages.ART_BIBLE,
             planstages.ARCHITECTURE, planstages.EPICS)
LESSONS_LIMIT = 4000
LANDED = ("merged", "applied")
AFFECTED_V = 2                      # of the "affected" list: 1 also held work already in step with the change
FOUND = re.compile(r"\b(?:R-\d+|E\d+)\b")
VERDICTS = ("keep", "edit", "replace")
AMEND_TEXT = """

## Queued items of this epic: give each one a verdict
{eid} is planned again, and the items below wait to start. They stay: put in "work_items" only work that none of
them covers, and do not repeat or "replaces" them. Add to your reply "queued", one entry for every item below:
  {{"id": 12, "verdict": "keep"}}                      it still fits
  {{"id": 13, "verdict": "edit", "description": "<the whole new brief>", "pass_mark": "<the new one>"}}
  {{"id": 14, "verdict": "replace", "why": "<one line>", "replacement": {{<a whole item as in work_items>}}}}
The user is asked before anything is replaced.

{items}"""
AWAY_TEXT = ("You plan this epic by yourself, as the orchestrator, and the user is not asked. Do not ask: decide each "
             "open choice yourself, say each one in \"decided\" with \"by\": \"assumed\", and write the epic in full "
             "now. ")


def _is_doc(path):
    path = str(path).replace("\\", "/").lower()
    return path.startswith("docs/") or path.endswith((".md", ".rst", ".adoc"))


def _cited(text):
    """The requirement ids a text names, "R-1 to R-4" read as all four."""
    out = set(re.findall(r"\bR-\d+\b", text))
    for a, b in re.findall(r"\bR-(\d+)\s*(?:to|through|\.\.|-|\u2013)\s*R-(\d+)\b", text):
        if 0 < int(b) - int(a) < 200:
            out.update(f"R-{n}" for n in range(int(a), int(b) + 1))
    return out


def _quotes(text, lines):
    """Whether text quotes one of these document lines: something it puts in backticks or quote marks that the line
    holds, or five words of the line in a row (a shorter line: all of it)."""
    flat = lambda t: " " + " ".join(re.findall(r"\w+", t.lower())) + " "  # noqa: E731
    said = flat(text)
    marked = [flat(m) for m in re.findall(r'[`"\u201c]([^`"\u201c\u201d\n]{6,})[`"\u201d]', text)]
    for line in lines:
        have = flat(line)
        words = have.split()
        if any(m.strip() and m in have for m in marked):
            return True
        n = min(5, len(words))
        if n > 1 and any(f" {' '.join(words[i:i + n])} " in said for i in range(len(words) - n + 1)):
            return True
    return False


def _life(w):
    return w.setdefault("life", {})


class PlanLifeMixin:
    # ---------------------------------------------------------------- reading
    def _life_next(self, w):
        """The first epic of epics.md that was never started (a start that failed leaves it "todo"), or None."""
        return next((e for e in self.wizard_epics() if (w["epics"].get(e["id"]) or {}).get("state") in (None, "todo")), None)

    def _life_going(self, w):
        return next((i for i, e in w["epics"].items() if e.get("state") in ("planning", "building", "stuck")), "")

    def _life_last(self, w):
        """The epic started last (with its id), or None."""
        rows = [dict(e, id=i) for i, e in w["epics"].items() if e.get("started") and e.get("state") not in (None, "todo")]
        return max(rows, key=lambda e: e["started"]) if rows else None

    def _life_finished(self, w):
        """The last epic that ended, or ""."""
        done = [i for i, e in w["epics"].items() if e.get("state") == "done"]
        return done[-1] if done else ""

    def _life_build_note(self):
        """Where the built game is, as a sentence for the epic card, when the Unity lane has a Builds folder; else nothing."""
        try:
            rel = self.tools.unity_project() or ""
            paths = [os.path.join(f, rel, "Builds") for f in self.lane_folders("unity-editor")]
        except Exception:                               # noqa: BLE001  (no Unity project, no lane)
            return ""
        built = [p for p in paths if os.path.isdir(p)]
        if not built:
            return ""
        return f". The built game is in {max(built, key=os.path.getmtime)}"   # the newest, with several lanes

    def _life_blocking(self, eid):
        return [m for m in self.matters() if m["blocking"] and m["state"] == "open" and m["due"] in ("design", "launch", eid)]

    def _epic_report(self, eid, w=None):
        """(path of the goal check's report, its verdict, the ids of the epic's requirements not shown as met)."""
        w = w or self.wizard_record()
        e = w["epics"].get(eid) or {}
        rows = self.store.query("SELECT * FROM work_items WHERE title LIKE 'Check the goal:%' AND created>=? "
                                "ORDER BY id DESC LIMIT 1", (e.get("started") or 0,))
        epic = next((x for x in self.wizard_epics() if x["id"] == eid), None)
        ids = list(epic["requirements"]) if epic else []
        if not rows:
            return "", "there was no goal check", ids
        item = rows[0]
        text = item["review"] or ""
        said = re.findall(r"^\W*GOAL\s*:\s*\**\s*(not met|met)\W*$", text, re.M | re.I)
        verdict = said[-1].lower() if said else "no answer"
        short = set(re.findall(r"R-\d+", re.sub(r"(?im)^\W*GOAL\s*:.*$", "", text))) if verdict != "met" else set()
        return self._report_path(item), verdict, [i for i in ids if i in short] if short else (ids if verdict != "met" else [])

    # ---------------------------------------------------------------- the epic stage
    def life_epic_action(self, eid, action, lessons=""):
        """The Plan tab's and the cards' buttons that wizard_epic does not do itself."""
        handler = {"plan": lambda: self.wizard_epic_plan(eid, lessons), "discard": lambda: self.life_discard(eid),
                   **{c: (lambda c=c: self.life_impact(c)) for c in ("keep_all", "apply_edits", "apply_all")},
                   "check": self.life_check, "retry": self.life_retry_plan, "leave": lambda: self.life_leave(eid), "epic_for": self.life_epic_for,
                   "replace": lambda: self.life_replace(True), "keep_old": lambda: self.life_replace(False),
                   "take": lambda: self.life_drift(eid, "take"), "restore": lambda: self.life_drift(eid, "restore")}.get(action)
        if not handler:
            raise ValueError("action must be start, stop, plan, discard, keep_all, apply_edits, apply_all, check, leave, epic_for, take or restore")
        return handler()

    def life_set(self, stage, mid, state):
        """matter_set for a stage's reply, noting what it was so that putting the draft aside can restore it."""
        if stage in ("epic", "change"):
            was = (self.store.get("plan_matters", mid) or {}).get("state")
            self.wizard_update(lambda w: _life(w).setdefault("journal", {}).setdefault(stage, {"set": {}, "added": []})
                               ["set"].setdefault(str(mid), was))
        self.matter_set(mid, state)

    def life_added(self, stage, mid):
        if stage in ("epic", "change"):
            self.wizard_update(lambda w: _life(w).setdefault("journal", {}).setdefault(stage, {"set": {}, "added": []})
                               ["added"].append(mid))
        return mid

    def _life_undo(self, stage):
        """What an unapproved draft did to the register is undone: matters it dropped come back, ones it made go."""
        j = (_life(self.wizard_record()).get("journal") or {}).get(stage)
        for mid, was in ((j or {}).get("set") or {}).items():
            if was and self.store.get("plan_matters", int(mid)):
                self.matter_set(int(mid), was)
        for mid in (j or {}).get("added") or []:
            if self.store.get("plan_matters", mid):
                self.matter_set(mid, "dropped")
        self.wizard_update(lambda w: (_life(w).get("journal") or {}).pop(stage, None))

    def _life_reset(self, stage, drafts=True):
        """A new conversation for the stage, its old turns put aside, and the drafts back to what was approved."""
        self._life_undo(stage)
        def reset(w):
            old = w["stages"].get(stage) or {}
            w["stages"][stage] = {"status": "todo", "hashes": old.get("hashes") or {}}
        self.wizard_update(reset)
        n = int(time.time())
        with self.store.lock:
            self.store.db.execute("UPDATE plan_turns SET stage=? WHERE stage=?", (f"{stage}:{n}", stage))
            self.store.db.commit()
        if drafts:
            for rel in PLAN_DOCS + ("docs/planning/decisions.md",):
                mine = _load(self.repo, rel)
                if mine is not None and _load(self.plan_home, rel) != mine:
                    _store(self.plan_home, rel, mine)

    def wizard_epic_plan(self, eid, lessons="", away=False):
        """Plan it: one `epic` turn with the lessons, the goal check's report and the requirement ids. Returns the
        session id (0 when its provider cannot serve now and the message waits)."""
        self._need_trust()
        w = self.wizard_record()
        if w["state"] != "building":
            raise ValueError(f"the project is {w['state']}; epics are planned once it is being built")
        epic = next((e for e in self.wizard_epics() if e["id"] == eid), None)
        if not epic:
            raise ValueError(f"there is no epic {eid} in {planstages.EPICS}")
        if (w["epics"].get(eid) or {}).get("state") not in (None, "todo") or not epic["thin"]:
            raise ValueError(f"{eid} is written in full already; start it instead")
        if self._life_going(w):
            raise ValueError(f"{self._life_going(w)} is still being built")
        if self._life_blocking(eid):
            raise ValueError("settle the blocking matters first: " + "; ".join(m["text"][:80] for m in self._life_blocking(eid)[:3]))
        lessons = " ".join(str(lessons or "").split())[:LESSONS_LIMIT]
        prev = self._life_finished(w)
        report, verdict, missing = self._epic_report(prev, w) if prev else ("", "", [])
        lines = [f"Write {eid} {epic['name']} in full. It is the next epic; {prev or 'the one before it'} has ended."]
        if lessons:
            lines.append("What the user learned from the build: " + lessons)
        if prev and self.life_unseen(prev):
            lines.append(f"The visual check of {prev} did not see the page, so treat its requirements as not proved.")
        if prev:
            lines.append(f"The goal check of {prev} said: {verdict}. Its report is {report or 'not available'}. "
                         f"Requirements of {prev} not shown as met: {', '.join(missing) or 'none'}.")
        text = (AWAY_TEXT if away else "") + "\n".join(lines)
        self._life_reset("epic")
        mark = max([m["id"] for m in self.matters()] or [0])
        if lessons:
            self.life_added("epic", self.matter_add("decision", "Learned: " + lessons, by="user", state="done", stage="epic",
                                                    topic=f"lessons {prev}"))

        def note(w):
            life = _life(w)
            life.update(writing=eid, halt=None, start="", held="")
            if away:
                life["auto"] = {"eid": eid, "step": "turn", "started": time.time(), "mark": mark, "fixes": 0, "text": text}
        self.wizard_update(note)
        try:
            sid = self.planner_send("epic", text)
        except ValueError:
            self._life_undo("epic")
            self.wizard_update(lambda w: _life(w).update(writing="", auto=None))
            raise
        self.log("wizard", f"{eid} is being written" + (" while the user is away" if away else ""))
        return {"ok": True, "sid": sid}

    def life_discard(self, stage):
        """Put aside a draft of the epic or change stage that was not approved."""
        if stage not in ("epic", "change"):
            raise ValueError("only the next epic or a change can be put aside")
        if self.planner_busy():
            raise ValueError("the coach is still working; wait for it, or stop it")
        self._life_reset(stage)
        self.wizard_update(lambda w: _life(w).update(held=_life(w).get("writing") if stage == "epic" else _life(w).get("held"),
                                                     writing="", auto=None, start=""))   # held: not written again unasked
        self.log("wizard", f"the draft of {stage} was put aside")
        return {"ok": True}

    # ---------------------------------------------------------------- the change stage
    def wizard_change(self, text):
        """POST /api/plan/change: one `change` conversation over every file. Returns the session id."""
        self._need_trust()
        w = self.wizard_record()
        if not w or w["state"] != "building":
            raise ValueError("the plan is changed here once the project is being built; before that, use the stage screens")
        text = str(text or "").strip()
        if not text:
            raise ValueError("say what should change")
        if (w["stages"].get("change") or {}).get("status") == "open" and _life(w).get("writing") == "change":
            sid = self.planner_send("change", text)       # the conversation goes on
            return sid
        self._life_reset("change")
        self.wizard_update(lambda w: _life(w).update(writing="change", affected=None, away_change=None))
        try:
            return self.planner_send("change", text)
        except ValueError:
            self.wizard_update(lambda w: _life(w).update(writing=""))
            raise

    # ---------------------------------------------------------------- checks at approval
    def life_problems(self, stage, final):
        """Errors the epic and change stages add to the code checks: the product document stays as it was in an
        epic; an id used before is never used again."""
        if stage not in ("epic", "change"):
            return []
        out, w = [], self.wizard_record()
        if stage == "epic":
            for rel in PLAN_DOCS:
                if rel != planstages.EPICS and _load(self.plan_home, rel) not in (None, _load(self.repo, rel)):
                    out.append({"level": "error", "doc": rel, "where": "", "text": "an epic does not change this document; "
                                "say what must change and use Change the plan"})
        eid = _life(w).get("writing")
        if stage == "epic" and eid:
            text = {**self._planner_docs(), **final}.get(planstages.EPICS) or ""
            if not self._life_pick(w, text, eid):
                mine = next((e for e in planform.epics(text) if e["id"] == eid), None)
                out.append({"level": "error", "doc": planstages.EPICS, "where": eid,
                            "text": f"{eid} is still an outline: write it in full (Outcome, In, Out, Requirements, Read, Done when)"
                            if mine else f"{eid} is gone and no epic of the file is written in full that was not started"})
        held = {rel: _load(self.repo, rel) for rel in (planstages.PRODUCT, planstages.EPICS)}     # as approved
        was = self._ids_in({**{k: v for k, v in held.items() if v is not None}, **self._planner_approved()})
        used = set(_life(w).get("ids") or []) | was
        now = {rel: t for rel, t in {**self._planner_docs(), **final}.items()}
        for rid in sorted((self._ids_in(now) & used) - was):
            out.append({"level": "error", "doc": planstages.PRODUCT if rid.startswith("R") else planstages.EPICS,
                        "where": rid, "text": f"{rid} was used before and is gone; ids are never reused: give it a new id"})
        return out

    def _life_pick(self, w, text, eid):
        """The epic to start once the epic stage is approved: the one named if it is written in full; if the turn
        dropped, split or renumbered it, the first full epic of the file not yet started; else None."""
        found = planform.epics(text)
        mine = next((e for e in found if e["id"] == eid), None)
        if mine:
            return None if mine["thin"] else eid
        fresh = [e for e in found if not e["thin"] and (w["epics"].get(e["id"]) or {}).get("state") in (None, "todo")]
        return fresh[0]["id"] if fresh else None

    @staticmethod
    def _ids_in(docs):
        out = set()
        for rel, text in docs.items():
            if rel == planstages.PRODUCT:
                out |= {r["id"] for r in planform.requirements(text)}
            elif rel == planstages.EPICS:
                out |= {e["id"] for e in planform.epics(text)}
        return out

    def life_approved(self, stage, final, before):
        """After a stage was approved: remember its ids; list what a change left out of date; start an epic."""
        ids = self._ids_in({**self._planner_approved(), **final})

        def note(w):
            life = _life(w)
            life["ids"] = sorted(set(life.get("ids") or []) | ids)
            if stage == "epic" and life.get("writing"):
                life.update(start=self._life_pick(w, final.get(planstages.EPICS) or "", life["writing"]) or "", writing="")
            if stage == "change":
                life["writing"] = ""
            (life.get("journal") or {}).pop(stage, None)
        self.wizard_update(note)
        if stage == "change":
            old, new = before.get(planstages.PRODUCT), final.get(planstages.PRODUCT)
            also = {rel: (before.get(rel) or "", final[rel]) for rel in (planstages.UX, planstages.ARCHITECTURE) if final.get(rel)}
            affected = self.life_affected(old, new, also) if old and new else None
            self._life_mark(affected)

    def _life_mark(self, affected):
        """Keep the list of a new change and work out what it does to the queue (the impact card)."""
        def note(w):
            life = _life(w)
            fb = life.pop("change_fb", None)
            life["affected"] = affected and dict(affected, fb=affected.get("fb") or fb)
            if affected:
                life["impact"] = None                  # a newer change: its own verdicts replace the old ones
        self.wizard_update(note)
        self._life_impact()

    # ---------------------------------------------------------------- what a change leaves out of date
    def life_affected(self, old, new, also=None):
        """Compare requirement lines. Returns None when nothing that matters changed, else the queued or proposed
        items the change reaches, and the running and merged ones. It reaches an item that writes the id of a requirement
        that differs, or that was given a section (of a subject whose requirement changed its words or went, or one the
        same change rewrote in another document, also: {path: (old, new)}) and quotes a changed line of it. An item
        given such a section that cites no requirement, or quotes no line of the other document, may rest on any of it
        and is listed to be safe ("safe"). A requirement that was only added or moved leaves the others of its subject as
        they were. Left out: work that life_current finds in step with the new text. Each item says why it is listed
        ("why")."""
        a, b = ({r["id"]: r for r in planform.requirements(t)} for t in (old, new))
        changed = sorted(i for i in set(a) | set(b) if (a.get(i) or {}).get("text") != (b.get(i) or {}).get("text")
                         or (a.get(i) or {}).get("pass") != (b.get(i) or {}).get("pass")
                         or (a.get(i) or {}).get("section") != (b.get(i) or {}).get("section"))
        if not changed:
            return None
        said = lambda r: (r["text"], r["pass"])  # noqa: E731
        sections = {}                                 # subject -> the ids in it that are not what they were
        for i in changed:
            if i in a and (i not in b or said(a[i]) != said(b[i])):
                for r in (a[i], b.get(i)):
                    if r and r["section"]:
                        sections.setdefault(projectdocs._key(r["section"]), set()).add(i)
        for text in (old, new):                       # the parts of a subject split with level 3 headings
            inside = set()
            for level, name, _, _ in projectdocs.headings(text):
                inside = sections.get(projectdocs._key(name), set()) if level <= 2 else inside
                if inside:
                    sections.setdefault(projectdocs._key(name), set()).update(inside)
        def names(item, also=also):
            """(why the change reaches the item, whether it is only listed to be safe), or ("", False)."""
            text = f"{item['description']}\n{item['pass_mark']}"
            cites = _cited(text)
            cited = sorted(cites & set(changed), key=lambda i: int(i[2:]))
            if cited:
                return "it names " + ", ".join(cited), False
            unsure = ""
            for ref in self.item_docs(item):
                path, name = projectdocs.split_ref(ref)
                if path == planstages.PRODUCT and name and projectdocs._key(name) in sections:
                    if not cites:                     # one that cites others has said what it rests on
                        unsure = unsure or (f'it was given the section "{name}", where '
                                            f'{", ".join(sorted(sections[projectdocs._key(name)]))} changed; '
                                            "it cites no requirement, so it is listed to be safe")
                elif name and path in (also or {}):
                    was, now = ([x.strip() for x in projectdocs.section(t, name)[1].split("\n")
                                 if x.strip() and not x.lstrip().startswith("#")] for t in also[path])
                    if was == now:
                        continue
                    kept, new_lines = [], []
                    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, was, now, autojunk=False).get_opcodes():
                        if tag == "equal":
                            kept += was[i1:i2]
                        else:
                            new_lines += was[i1:i2] + now[j1:j2]
                    rewritten = f'it was given the section "{name}" of {path.rsplit("/", 1)[-1]}, which was rewritten'
                    if _quotes(text, new_lines):
                        return rewritten + " where it quotes it", False
                    if not _quotes(text, kept):
                        unsure = unsure or rewritten + "; it quotes no line of it, so it is listed to be safe"
            return unsure, bool(unsure)

        rows = self.store.query("SELECT * FROM work_items WHERE archived=0")
        why = {r["id"]: names(r, None if r["status"] in LANDED else also)      # landed: not for a rewritten screen or design text
               for r in rows if r["status"] in LANDED or r["status"] in IN_FLIGHT}
        rows = [r for r in rows if why.get(r["id"], ("",))[0]]
        current = self.life_current(rows, changed, new)
        rows = [r for r in rows if r["id"] not in current]
        queued = [r for r in rows if r["status"] in ("queued", "proposed")]
        running = [r for r in rows if r["status"] not in ("queued", "proposed") + LANDED]
        merged = [r for r in rows if r["status"] in LANDED]
        brief = lambda r: {"id": r["id"], "title": r["title"][:100], "status": r["status"], "plan": r["plan_id"],  # noqa: E731
                           "why": why[r["id"]][0], "safe": why[r["id"]][1]}
        return {"ids": changed, "sections": sorted({r["section"] for i in changed for r in (a.get(i), b.get(i)) if r}),
                "items": [brief(r) for r in queued], "running": [brief(r) for r in running],
                "merged": [brief(r) for r in merged], "ts": time.time(), "v": AFFECTED_V,
                "said": [{"id": i, "old": (a.get(i) or {}).get("text", ""), "new": (b.get(i) or {}).get("text", "")}
                         for i in changed]}

    def life_current(self, rows, ids, new):
        """The ids of the items in step with the new product text although it reaches them: planned by a session that
        began after that text was in the main checkout, or landed work that changed only documents or wrote the change."""
        out, landed = set(), self._life_text_landed(ids, new)
        if landed:
            out |= {r["id"] for r in rows if (self._life_planned_at(r) or 0) > landed}
        done = {r["id"]: r for r in rows if r["status"] in LANDED and r["id"] not in out}
        if not done:
            return out
        now = {r["id"]: r for r in planform.requirements(new)}
        chain = {a["id"]: i for i, r in done.items() for a in self._chain(self._root(r)["id"])}
        files = {}
        # An item's own commits carry its number in front; its merge_sha is the head of the whole batch.
        log = git_ops.git(self.repo, "log", "--no-merges", "-E", "--format=%x01%H %s", "--name-only",
                          "--grep", "^#(" + "|".join(map(str, sorted(chain))) + ") ", check=False).stdout
        for part in log.split("\x01")[1:]:
            head, _, names = part.partition("\n")
            sha, _, subject = head.partition(" ")
            m = re.match(r"#(\d+) ", subject)
            i = chain.get(int(m[1])) if m else None
            if i is None:
                continue
            paths = [n for n in names.splitlines() if n.strip()]
            files.setdefault(i, []).extend(paths)
            if planstages.PRODUCT in paths:
                was, wrote = ({r["id"]: r for r in planform.requirements(
                    git_ops.git(self.repo, "show", f"{at}:{planstages.PRODUCT}", check=False).stdout)} for at in (sha + "^", sha))
                if any(wrote.get(x) == now.get(x) != was.get(x) for x in ids):
                    out.add(i)
        for i, r in done.items():                     # no commits (Local Mode): what the item was cleared to change
            changed = files.get(i) or list(r["files"] or [])
            if changed and all(_is_doc(f) for f in changed):
                out.add(i)
        return out

    def _life_text_landed(self, ids, new):
        """When the main checkout, which is what a plan session reads, first had the new text of these requirements and
        kept it: from its own log of moves, as a commit's date is earlier than its landing. None when that cannot be
        told, or the text is not committed yet."""
        want = {r["id"]: r for r in planform.requirements(new)}
        moves = git_ops.git(self.repo, "log", "-g", "-300", "--date=unix", "--format=%H %gd", "HEAD", check=False).stdout
        at, seen = None, {}
        for line in moves.splitlines():               # newest first
            m = re.match(r"(\w+) .*@\{(\d+)\}$", line)
            if not m:
                break
            blob = git_ops.git(self.repo, "rev-parse", "--verify", "-q", f"{m[1]}:{planstages.PRODUCT}", check=False).stdout.strip()
            if blob not in seen:
                text = git_ops.git(self.repo, "cat-file", "blob", blob, check=False).stdout if blob else ""
                have = {r["id"]: r for r in planform.requirements(text)}
                seen[blob] = all(have.get(i) == want.get(i) for i in ids)
            if not seen[blob]:
                return at
            at = int(m[2])
        return at                                     # there as far back as the log goes: by then at the latest

    def _life_planned_at(self, item):
        """When the plan session that made the item began, or None (made by hand, or split from another by a consult)."""
        item = self._root(item)
        rows = self.orch_home().store.query(
            "SELECT started FROM sessions WHERE role='orchestrator' AND reason LIKE 'plan:%' AND started<=? "
            "AND (ended IS NULL OR ended>=?) ORDER BY started DESC LIMIT 1", (item["created"], item["created"] - 30))
        return rows[0]["started"] if rows else None

    def _life_recheck(self, aff):
        """A list made before life_current existed, checked once."""
        rows = [r for r in (self.store.get("work_items", i["id"]) for k in ("items", "merged") for i in aff.get(k) or []) if r]
        current = self.life_current(rows, aff["ids"], _load(self.repo, planstages.PRODUCT) or "")
        keep = {k: [i for i in aff.get(k) or [] if i["id"] not in current] for k in ("items", "merged")}
        self.wizard_update(lambda w: _life(w).update(affected=dict(aff, v=AFFECTED_V, **keep)))

    def _life_waiting(self, aff):
        """The listed items that still wait to start, as they are now: one that started, was replaced or was cancelled
        since is no longer this card's business."""
        out = []
        for i in aff.get("items") or []:
            row = self.store.get("work_items", i["id"])
            if row and row["status"] in ("queued", "proposed") and not row["archived"]:
                out.append(dict(i, status=row["status"]))
        return out

    def _life_plannable(self, w, waiting):
        """The epic whose queued items AOS plans again next, or "". One at a time, the one being built first: AOS
        makes one plan at a time, and an item of no epic would be planned again by nobody."""
        full = {e["id"] for e in self.wizard_epics() if not e["thin"]}
        found = [x for x in (self._life_epic_of(w, i.get("plan")) for i in waiting) if x in full]
        if not found:
            return ""
        return self._life_going(w) if self._life_going(w) in found else found[0]

    @staticmethod
    def _life_epic_of(w, plan):
        return next((x for x, e in w["epics"].items() if plan and plan in (e.get("plans") or [])), "")

    # ---------------------------------------------------------------- the impact card: what a change does to the queue
    def _life_impact(self):
        """After an approved change: plan the reached epic again and hold the verdicts for the user (replan_apply),
        so nothing queued is edited or replaced before they answer. Safe to call twice."""
        w = self.wizard_record()
        life = _life(w) if w else {}
        if w is None or w["state"] != "building" or self.planning or self._planning_waits() or life.get("away_change"):
            return
        pending, amend = life.get("impact"), life.get("amend")
        if pending:
            if not self._still_queued([i["id"] for i in pending["edit"] + pending["replace"]]):
                self.wizard_update(lambda w: _life(w).update(impact=None))     # none of them waits any more
            return
        if amend:
            if (amend.get("edits") or {}).get("ask") and not self.orch_home().orchestrator_questions():
                self.wizard_update(lambda w: _life(w).update(amend=None, replan={
                    "eid": amend["eid"], "why": "the plan session gave no result", "edits": amend["edits"]}))
            return
        aff = life.get("affected")
        if not aff or life.get("replan") or self.paused:
            return
        eid = self._life_plannable(w, [i for i in self._life_waiting(aff)
                                       if self._life_epic_of(w, i.get("plan")) not in (aff.get("worked") or [])])
        if not eid:
            return
        self.wizard_update(lambda w: _life(w).update(affected=dict(aff, worked=(aff.get("worked") or []) + [eid])))
        self._life_replan(eid, edits={"fb": aff.get("fb"), "ask": True})

    def life_impact(self, choice):
        """The impact card's three buttons: keep_all, apply_edits, apply_all (edits and replacements)."""
        self._need_trust()
        pending = _life(self.wizard_record()).get("impact")
        if not pending:
            raise ValueError("there is nothing to answer")
        self.wizard_update(lambda w: _life(w).update(impact=None))        # first: a second press finds nothing
        edited, swapped = [], []
        for i in pending["edit"] if choice != "keep_all" else []:
            if self._still_queued([i["id"]]):
                self.item_action(i["id"], "edit", json.dumps(i["set"]))
                self.write_brief_file(i["id"])
                edited.append(i["id"])
        if choice == "apply_all":
            swapped = self._life_swap(pending["eid"], pending["replace"])
        said = ", ".join(x for x in (edited and "edited " + ", ".join(f"#{i}" for i in edited),
                                     swapped and "replaced " + ", ".join(f"#{i}" for i in swapped)) if x)
        said = f"{pending['eid']}: {said or 'every queued item kept'}"
        self.feedback_landed(pending.get("fb"), said, more=True)
        self.log("wizard", f"the change and the queue: {said}")
        self._life_impact()                                  # another epic the change reaches
        return {"ok": True}

    def _life_impact_card(self, pending, card):
        rows = {r["id"]: r for r in self._still_queued(pending["keep"]
                                                       + [i["id"] for i in pending["edit"] + pending["replace"]])}
        part = lambda i, **kw: dict(kw, id=i, title=rows[i]["title"][:100], status=rows[i]["status"])  # noqa: E731
        keep = [part(i) for i in pending["keep"] if i in rows]
        edit = [part(i["id"], why=i["why"], set=i["set"]) for i in pending["edit"] if i["id"] in rows]
        swap = [part(i["id"], why=i["why"], new=str(i["spec"].get("title"))[:100])
                for i in pending["replace"] if i["id"] in rows]
        if not edit and not swap:
            return None
        out = card("wizard_affected", f"wi{int(pending['ts'])}", pending["ts"],
                   f"The change touched {', '.join(pending['ids'])}. The new plan of {pending['eid']} keeps {len(keep)}, "
                   f"edits {len(edit)} and replaces {len(swap)} of its queued items. Those under Edit and Replace do "
                   "not start until you answer.", ("apply_edits", "Apply edits"), ("keep_all", "Keep all queued"),
                   who="The plan changed: check the queued work", epic=pending["eid"], items=[], merged=pending["merged"], running=pending["running"],
                   said=pending["said"], impact={"keep": keep, "edit": edit, "replace": swap})
        out["acts"] = [{"id": "keep_all", "label": "Keep all queued"}, {"id": "apply_edits", "label": "Apply edits"},
                       {"id": "apply_all", "label": "Apply edits and replacements"}]
        return out

    def life_check(self):
        """Ask the orchestrator, in its chat, whether the listed items are out of date. Nothing is cancelled."""
        self._need_trust()
        aff = _life(self.wizard_record()).get("affected")
        waiting = self._life_waiting(aff) if aff else []
        if not waiting:
            raise ValueError("there is nothing to check")
        if self.orch_home().orchestrator_questions():
            raise ValueError("answer the orchestrator's open questions first")      # the message would be taken as the answer
        self.talk("The plan changed, and AOS listed the queued items below as perhaps out of date. Read each one's brief "
                  f"and the changed requirements ({', '.join(aff['ids'])}) in {planstages.PRODUCT}. Say for each item "
                  "whether it still fits, and what in its brief would have to change if not. Only report: do not "
                  "cancel, retry or plan anything, and suggest no action.\n"
                  + "\n".join(f"- #{i['id']} {i['title']}: listed because {i.get('why') or 'it reads a changed section'}"
                              for i in waiting))
        self.wizard_update(lambda w: _life(w).update(affected=dict(aff, asked=[i["id"] for i in waiting])))
        return {"ok": True}

    def _life_affected_card(self, w, aff, card):
        """The card of a change that left work out of date, or None when none of that work waits any more."""
        items, merged = self._life_waiting(aff), aff.get("merged") or []
        if not items and not merged:
            return None
        nums = lambda ids: ", ".join(f"#{i}" for i in ids)  # noqa: E731
        some = lambda n, one, many: f"{n} {one if n == 1 else many}"  # noqa: E731
        eid = self._life_plannable(w, items)
        text, acts = [f"The change touched {', '.join(aff['ids'])}."], []
        if items:
            text.append(some(len(items), "queued item rests", "queued items rest") + " on that.")
        if eid and eid not in (aff.get("worked") or []):
            text.append(f"AOS plans {eid} again to work out what to keep, edit or replace.")
        elif items and not eid:
            text.append("None of them belongs to an epic, so nothing would plan them again.")
        if merged:
            text.append(some(len(merged), "merged item was", "merged items were") + " built to the old text.")
            acts.append(("epic_for", "Plan an epic for the merged work"))
        safe = [i["id"] for i in items + merged if i.get("safe")]
        if safe:
            text.append(f"{nums(safe)} {'cites' if len(safe) == 1 else 'cite'} nothing that says whether "
                        f"{'it rests' if len(safe) == 1 else 'they rest'} on the change: listed to be safe.")
        if aff.get("running"):
            text.append("Running items are not stopped.")
        if [i for i in items if i["id"] not in (aff.get("asked") or [])]:
            acts.append(("check", "Ask the orchestrator to check them"))
        elif items:
            text.append("The orchestrator was asked to check them: its answer is in the chat.")
        leave = ("leave", "Leave them")
        out = card("wizard_affected", f"wa{int(aff['ts'])}", aff["ts"], " ".join(text), (acts or [leave])[0], leave,
                   items=items, merged=merged, epic=eid)
        out["acts"] = [{"id": i, "label": label} for i, label in acts + [leave]]
        return out

    def _life_replan(self, eid, edits=None):
        """Plan the epic again from the documents as they are now, and make a running goal run and its goal check
        follow the new goal text. False, with a card to try again, when the plan cannot be made now."""
        epic = next((e for e in self.wizard_epics() if e["id"] == eid), None)
        if not epic or epic["thin"]:
            self.wizard_update(lambda w: _life(w).update(replan=None))
            return False
        w = self.wizard_record()
        old, goal = (w["epics"].get(eid) or {}).get("goal") or "", planform.epic_goal(epic)
        self._epic_set(eid, goal=goal)                    # wizard_planned adds the new plan to the epic's own
        self._life_follow(eid, old, goal)
        card = _life(w).get("replan") or {}
        edits = edits or (card.get("edits") if card.get("eid") == eid else None)    # a retry stays edits only
        self.wizard_update(lambda w: _life(w).update(amend={"eid": eid, "goal": goal, "edits": edits}))  # before the plan thread runs
        try:
            self.plan(goal)
        except ValueError as e:
            self.wizard_update(lambda w: _life(w).update(replan={"eid": eid, "why": str(e)[:300], "edits": edits},
                                                         amend=None))
            self.log("wizard", f"{eid} could not be planned again now: {e}")
            return False
        self.wizard_update(lambda w: _life(w).update(replan=None))
        return True

    # ---------------------------------------------------------------- planning an epic again amends its queue
    def _amend(self):
        return _life(self.wizard_record() or {"life": {}}).get("amend")

    def _still_queued(self, ids):
        rows = [self.store.get("work_items", i) for i in ids]
        return [r for r in rows if r and r["status"] in ("queued", "proposed") and not r["archived"]]

    def replan_part(self, goal, followup=None):
        """For the plan prompt: the queued items of the epic being planned again, "" for any other plan."""
        amend = self._amend()
        if not amend:
            return ""
        ids = []
        if amend["goal"] in (goal, (followup or {}).get("goal")) and not self.workspace_role():
            plans = (self.wizard_record()["epics"].get(amend["eid"]) or {}).get("plans") or []
            ids = [r["id"] for r in self.store.query(
                "SELECT id, plan_id FROM work_items WHERE archived=0 AND status IN ('queued','proposed') ORDER BY id")
                if r["plan_id"] in plans]
        mine = amend["goal"] in (goal, (followup or {}).get("goal"))
        self.wizard_update(lambda w: _life(w).update(amend=dict(amend, on=bool(ids), ids=ids, mine=mine)))
        if not ids:
            return ""
        items = "\n\n".join(f"### #{r['id']} {r['title']}\n{r['description']}\nPass mark: {r['pass_mark']}"
                            for r in self._still_queued(ids))
        return AMEND_TEXT.format(eid=amend["eid"], items=items)

    def replan_problems(self, data):
        """What the reply's "queued" list lacks, for the plan's contract check. [] when no verdicts are asked for."""
        amend = self._amend()
        if not amend or not amend.get("on") or data.get("questions") and "queued" not in data:
            return []
        entries = data.get("queued") if isinstance(data.get("queued"), list) else []
        given = {}
        for q in entries:
            if isinstance(q, dict):
                given.setdefault(str(q.get("id", "")).strip("# "), []).append(q)
        out = []
        for r in self._still_queued(amend["ids"]):
            got = given.get(str(r["id"]), [])
            if len(got) != 1 or got[0].get("verdict") not in VERDICTS:
                out.append(f'"queued" must have exactly one entry for #{r["id"]}, with "verdict" keep, edit or replace')
            elif got[0]["verdict"] == "edit" and not (got[0].get("description") or got[0].get("pass_mark")):
                out.append(f'#{r["id"]}: "edit" needs the new "description" or "pass_mark"')
            elif got[0]["verdict"] == "replace" and not (isinstance(got[0].get("replacement"), dict)
                                                         and got[0]["replacement"].get("title")):
                out.append(f'#{r["id"]}: "replace" needs "replacement", a whole item with its title')
        return out

    def replan_apply(self, data, sid, plan_id, plan_goal):
        """Before a plan's items are made: apply the verdicts on the queued items, and return the reply without any
        "replaces" that names one of them. ValueError, with nothing changed, when the verdicts are not all there."""
        amend = self._amend()
        if not amend or data.get("questions") and "queued" not in data:
            return data
        edits = amend.get("edits") if amend.get("mine") else None
        if edits:
            data = self._edits_only(data, amend["eid"], edits)
        if not amend.get("on"):
            return data
        eid, problems = amend["eid"], self.replan_problems(data)
        if problems:
            why = "the reply gave no usable verdict on the queued items, which stay as they are"
            self.wizard_update(lambda w: _life(w).update(amend=None,
                                                         replan={"eid": eid, "why": why, "edits": edits}))
            raise ValueError(f"{why}: " + " ".join(problems)[:600])
        rows = {str(r["id"]): r for r in self._still_queued(amend["ids"])}
        ask = bool(edits and edits.get("ask"))       # the impact card: nothing changes until the user answers
        aff = _life(self.wizard_record()).get("affected") or {}
        reached = {i["id"] for i in aff.get("items") or []}
        swap, edited, proposed = [], [], []
        for q in data.get("queued") or []:
            row = rows.get(str(q.get("id", "")).strip("# ")) if isinstance(q, dict) else None
            if not row or ask and row["id"] not in reached:
                continue                              # it started or went while the plan was made, or is not reached
            if q["verdict"] == "edit" and ask:
                proposed.append({"id": row["id"], "why": " ".join(str(q.get("why") or "").split())[:200],
                                 "set": {k: q[k] for k in ("description", "pass_mark") if q.get(k)}})
            elif q["verdict"] == "edit":
                self.item_action(row["id"], "edit", json.dumps({k: q[k] for k in ("description", "pass_mark") if q.get(k)}))
                self.write_brief_file(row["id"])
                edited.append(row["id"])
            elif q["verdict"] == "replace":
                swap.append({"id": row["id"], "why": " ".join(str(q.get("why") or "").split())[:200],
                             "spec": q["replacement"], "sid": sid, "plan_id": plan_id, "plan_goal": plan_goal})
        ids = set(amend["ids"])

        def note(w):
            life = _life(w)
            if ask:
                if proposed or swap:
                    changed = {i["id"] for i in proposed + swap}
                    life["impact"] = {"eid": eid, "ts": time.time(), "fb": edits.get("fb"), "edit": proposed,
                                      "replace": swap, "keep": sorted(r["id"] for r in rows.values() if r["id"] not in changed),
                                      **{k: aff.get(k) or [] for k in ("ids", "said", "running", "merged")}}
            else:
                old = [i for i in (life.get("replace") or {}).get("items") or [] if i["id"] not in ids]
                life["replace"] = {"eid": eid, "ts": time.time(), "items": old + swap} if old or swap else None
            life["amend"] = None
            if life.get("affected"):                  # the planner has judged these
                life["affected"]["items"] = [i for i in life["affected"].get("items") or [] if i["id"] not in ids]
        self.wizard_update(note)
        self.log("wizard", f"{eid} planned again: of {len(rows)} queued items {len(edited)} edited, "
                           f"{len(swap)} waiting for your yes to be replaced, the others kept" if not ask else
                           f"{eid} planned again: {len(proposed)} edits and {len(swap)} replacements wait for your answer")

        if ask and not (proposed or swap):
            self.feedback_landed(edits.get("fb"), f"{eid}: every queued item kept", more=True)
        elif edits and not ask:
            self.feedback_landed(edits.get("fb"), f"{eid}: edited " + (", ".join(f"#{i}" for i in edited) or "nothing")
                                 + (", to replace on your yes " + ", ".join(f"#{s['id']}" for s in swap) if swap else ""),
                                 more=True)

        def drop(item):
            old = item.get("replaces") if isinstance(item, dict) else None
            if not isinstance(old, list):
                return item
            return dict(item, replaces=[x for x in old if str(x).strip("# ") not in {str(i) for i in ids}])
        work = [drop(i) for i in data.get("work_items") or []]
        if not work:                                  # nothing new: the epic and its goal check still take this plan
            self.wizard_planned(plan_goal, plan_id, True, epic=eid)
        return dict(data, work_items=work)

    def _edits_only(self, data, eid, edits):
        """The reply of an epic planned again for a change nobody approved by hand: it cancels nothing, its new items
        wait for the user's yes, and it starts no goal run."""
        run, e = self.goal_run(), self.wizard_record()["epics"].get(eid) or {}
        mine = run and run.get("state") in ("running", "planning") and self._run_is_epic(run, eid, e)
        work = [dict(i, replaces=[]) if isinstance(i, dict) else i for i in data.get("work_items") or []]
        return dict(data, work_items=work, next=data.get("next") if mine else None, _edits=edits)

    def replan_hold(self, item):
        """Why a queued item does not start: a change reaches it and the user has not answered what becomes of it,
        else "". Work the change does not reach keeps running."""
        w = self.wizard_record()
        if not w or w["state"] != "building":
            return ""
        life, iid = _life(w), item["id"]
        for pending in (life.get("impact"), life.get("replace")):
            if pending and any(i["id"] == iid for k in ("edit", "replace", "items") for i in pending.get(k) or []):
                return f"the new plan of {pending['eid']} would change or replace it: answer that card in Needs you"
        aff, amend = life.get("affected"), life.get("amend")
        hit = aff and not life.get("away_change") and next((i for i in aff.get("items") or [] if i["id"] == iid), None)
        eid = self._life_epic_of(w, item.get("plan_id")) if hit else ""
        if eid and (amend and amend["eid"] == eid and (amend.get("edits") or {}).get("ask")
                    or eid not in (aff.get("worked") or []) and not life.get("replan")):
            return "the plan changed, and AOS is working out whether it still fits"
        return ""

    def life_replace(self, yes):
        """The card's two buttons: replace the listed items with the new plan's, or keep the old ones."""
        pending = _life(self.wizard_record()).get("replace")
        if not pending:
            raise ValueError("there is nothing to replace")
        self.wizard_update(lambda w: _life(w).update(replace=None))      # first: a second press finds nothing
        if yes:
            self._life_swap(pending["eid"], pending["items"])
        return {"ok": True}

    def _life_swap(self, eid, listed):
        """Make each listed item's replacement and cancel the old one. The ids replaced."""
        done = []
        for i in listed:
            if not self._still_queued([i["id"]]):
                continue
            new = self._plan_item(dict(i["spec"], depends_on=[]), i["sid"], {})
            self.store.update("work_items", new, plan_id=i["plan_id"], plan_goal=i["plan_goal"],
                              status="queued" if self.cfg["auto_approve_plans"] else "proposed")
            self.write_brief_file(new)
            self.wizard_planned(i["plan_goal"], i["plan_id"], [new], epic=eid)
            self._apply_replaces({i["id"]: [new]})    # cancels the old one; what waited on it waits for the new one
            done.append(i["id"])
        return done

    def _life_replace_card(self, pending, card):
        rows = {r["id"]: r for r in self._still_queued([i["id"] for i in pending["items"]])}
        if not rows:
            return None
        items = [{"id": i["id"], "title": rows[i["id"]]["title"][:100], "status": rows[i["id"]]["status"],
                  "why": f"{i['why'] or 'no longer fits'}; new item: {str(i['spec'].get('title'))[:100]}"}
                 for i in pending["items"] if i["id"] in rows]
        return card("wizard_affected", f"wp{int(pending['ts'])}", pending["ts"],
                    f"The new plan of {pending['eid']} would replace the queued items below. They do not start until "
                    "you answer.", ("replace", "Replace them"), ("keep_old", "Keep the old ones"),
                    items=items, merged=[], epic=pending["eid"])

    def _life_follow(self, eid, old, new):
        """A goal run of the epic, and the goal check waiting for it, judge the new text, not the old."""
        if not old or old == new:
            return
        run = self.goal_run()
        if run and run.get("goal") == old and run.get("state") in ("running", "planning"):
            run["goal"] = new
            self._save_run(run)
        with self._check_lock:
            plans = set((self.wizard_record()["epics"].get(eid) or {}).get("plans") or [])
            recs = self._checks()
            for rec in recs.values():
                if plans & set(rec.get("plans") or []) and old in (rec.get("goal") or ""):
                    rec["goal"] = rec["goal"].replace(old, new)
            self._save_checks(recs)

    def _life_settle_affected(self, w):
        """What the orchestrator does by itself with a change that left work out of date: put merged work built to
        the old text in the next epic's plan, have the queued items checked in its chat, and plan again an epic
        that could not be planned. It never cancels queued work: that is the card's button, pressed by the user.
        Each step is tried a few times at most; what is left stays on the card."""
        if self.planning or self.planner_busy() or self._planning_waits():
            return
        life = _life(w)
        rp = life.get("replan")
        if rp:
            key = f"life_auto:replan:{rp['eid']}"
            tries = int(self.store.kv_get(key) or 0)
            if tries < 3:
                self.store.kv_set(key, str(tries + 1))
                try:
                    self.life_retry_plan()
                    self.log("wizard", f"{rp['eid']} is planned again by itself from the changed plan")
                except ValueError as e:
                    self.log("wizard", f"{rp['eid']} could not be planned again yet: {e}"[:300])
            return
        aff = life.get("affected")
        if not aff:
            return
        key = f"life_auto:affected:{int(aff.get('ts') or 0)}"
        tries = int(self.store.kv_get(key) or 0)
        if tries >= 4:
            return
        self.store.kv_set(key, str(tries + 1))
        items, merged = self._life_waiting(aff), aff.get("merged") or []
        try:
            if merged:
                self.life_epic_for()
                self.log("wizard", "work merged to the old plan text goes in the next epic's plan")
            elif [i for i in items if i["id"] not in (aff.get("asked") or [])] and not self._life_plannable(w, items):
                if not self.orch_home().orchestrator_questions() and not getattr(self, "talking", False):
                    self.life_check()
                    self.log("wizard", "the orchestrator was asked to check the queued items the change touched")
            elif not items:
                self.life_leave()                 # none of them waits any more. While one does, the card stands
        except ValueError as e:
            self.log("wizard", f"the change that left work out of date: {e}"[:300])

    def life_retry_plan(self):
        r = _life(self.wizard_record()).get("replan")
        if not r:
            raise ValueError("there is nothing to plan again")
        if not self._life_replan(r["eid"]):
            raise ValueError("it cannot be planned now: " + (_life(self.wizard_record()).get("replan") or {}).get("why", ""))
        return {"ok": True}

    def life_leave(self, card="affected"):
        """Leave them: the list is dismissed and the items stay as they are. "replan" dismisses the other card, of an
        epic that could not be planned again; each leaves the other one standing."""
        self.wizard_update(lambda w: _life(w).update({"replan" if card == "replan" else "affected": None}))
        return {"ok": True}

    def life_epic_for(self):
        """Merged work built to the old text: a matter due at the next epic, so that its plan covers it."""
        w = self.wizard_record()
        aff = _life(w).get("affected")
        if not aff or not aff.get("merged"):
            raise ValueError("there is no merged work to plan for")
        nxt = self._life_next(w)
        self.matter_add("task", "Rebuild to the changed requirements " + ", ".join(aff["ids"]) + " work already merged: "
                        + ", ".join(f"#{m['id']} {m['title'][:40]}" for m in aff["merged"][:6])
                        + ". Give it an epic or put it in the next one.", by="aos", owner="aos",
                        due=nxt["id"] if nxt else "release", stage="change")
        self.wizard_update(lambda w: _life(w).update(affected=dict(aff, merged=[])))
        return {"ok": True}

    # ---------------------------------------------------------------- drift
    def life_drifted(self, w):
        """[path]: approved documents whose text in the repository is not the approved one. Empty while any approval
        or turn could be changing both."""
        if w["state"] != "building" or self.planner_busy():
            return []
        if not self._planner_lock.acquire(blocking=False):
            return []
        try:
            return [d for d, h in self._planner_hashes(w).items()
                    if _load(self.repo, d) is not None and _hash(_load(self.repo, d)) != h]
        finally:
            self._planner_lock.release()

    def _life_built(self, w, path):
        """Whether a look document (the build adds its shared parts there) differs from the approved text only by the
        commits of merged items: planned and reviewed work, so no question for the user. None: an item is merging,
        its commit is here a moment before its status, so ask again."""
        if path not in planstages.LIVING:
            return False
        return self._life_by_items(w, path)

    def _life_by_items(self, w, path):
        """True when everything that changed a document since its approved text was committed by merged items
        (a "#<id> " subject). False when that cannot be told: not committed, a commit of no item or of an item
        unknown here, or the approved text is not in the last 50 commits. None: an item is merging."""
        if git_ops.git(self.repo, "status", "--porcelain", "--", path, check=False).stdout.strip():
            return False
        known = self._planner_hashes(w).get(path)
        for line in git_ops.git(self.repo, "log", "-50", "--no-merges", "--format=%H %s", "--", path, check=False).stdout.splitlines():
            at, _, subject = line.partition(" ")
            shown = git_ops.git(self.repo, "show", f"{at}:{path}", check=False)
            if shown.returncode == 0 and _hash(shown.stdout.replace("\r\n", "\n")) == known:
                return True
            item = re.match(r"#(\d+) ", subject)
            status = (self.store.get("work_items", int(item[1])) or {}).get("status") if item else ""
            if status not in ("merged", "applied"):
                return None if status == "merging" else False
        return False

    def _life_approved_text(self, path):
        """The text last approved: the copy AOS keeps, else the last approval's commit, else HEAD."""
        text = _load(os.path.join(self.plan_home, "approved"), path)
        if text is None:
            at = git_ops.git(self.repo, "log", "-1", "--format=%H", "--grep=^Planning: approve", "--", path,
                             check=False).stdout.strip() or "HEAD"
            shown = git_ops.git(self.repo, "show", f"{at}:{path}", check=False)
            text = shown.stdout.replace("\r\n", "\n") if shown.returncode == 0 else None
        return text

    def _life_put(self, label, path, text):
        """Write and commit one document, or say why not now."""
        if not self._planner_lock.acquire(blocking=False):
            raise ValueError("the coach is still working; wait for it, or stop it")
        try:
            self._planner_land({"label": f"{label} {path.rsplit('/', 1)[-1]}"}, {path: text})
        except _Wait as e:
            raise ValueError(f"not now: {e}")
        finally:
            self._planner_lock.release()

    def _life_changed_line(self, path):
        """The first line that differs from the approved text, for the drift card."""
        old, new = (self._life_approved_text(path) or "").splitlines(), (_load(self.repo, path) or "").splitlines()
        added, gone = [n for n in new if n.strip() and n not in old], [n for n in old if n.strip() and n not in new]
        line = (added or gone or [""])[0].strip()
        return f". {'It now says' if added else 'Gone'}: {line[:160]}" if line else ""

    def _life_unfit(self, w, path):
        """What the checks find wrong with the repository's text of a document, for the drift card; "" when nothing.
        It never stops Take the change in: the text is in the repository already, and the user decides."""
        docs = {rel: _load(self.repo, rel) for rel in PLAN_DOCS}
        bad = [c for c in planform.check({k: v for k, v in docs.items() if v is not None}, w["path"], w["depth"], "change")
               if c["level"] == "error" and c["doc"] == path]
        if not bad:
            return ""
        more = f" (and {len(bad) - 2} more)" if len(bad) > 2 else ""
        return (" The plan checks find: " + "; ".join(f"{c['where']} {c['text']}".strip()[:120] for c in bad[:2]) + more
                + ". You can still take it in; the next change to the plan has to put that right.")

    def life_drift(self, path, action, built=False, own=False):
        """Take the change in (the repository's text becomes the approved one) or put the approved one back.
        built: merged work added to a look document. own: merged items edited another plan document, so the text
        is taken in and no affected list is made."""
        self._need_trust()
        w = self.wizard_record()
        if path not in self.life_drifted(w):
            raise ValueError(f"{path} has not changed since it was approved")
        home = self.plan_home
        if action == "take":
            text = _load(self.repo, path)
            old = self._life_approved_text(path)
            # Committed, so that work started from now on sees it. A change that is committed already needs no
            # turn in the main checkout, so a running batch does not refuse it.
            if git_ops.git(self.repo, "status", "--porcelain", "--", path, check=False).stdout.strip():
                self._life_put("take in", path, text)
            if path == planstages.PRODUCT and old and not own:
                self._life_mark(self.life_affected(old, text))
            _store(os.path.join(home, "approved"), path, text)
            _store(home, path, text)

            def known(w):
                for st in w["stages"].values():
                    if path in (st.get("hashes") or {}):
                        st["hashes"][path] = _hash(text)
            self.wizard_update(known)
        else:
            text = self._life_approved_text(path)
            if text is None:
                raise ValueError("the approved text of this document cannot be found; take the change in instead")
            self._life_put("restore", path, text)
            _store(home, path, text)
        self.log("wizard", f"{path}: " + ("what the build added was taken in" if built or own else
                                          "the change made outside the plan was taken in" if action == "take"
                                          else "the approved text was put back"))
        return {"ok": True}

    # ---------------------------------------------------------------- Needs you
    def life_needs(self, w, card):
        """Cards of after the launch. Each has an act and a decline that both work."""
        out, life = [], _life(w)
        if w["state"] != "building":
            return out
        halt = life.get("halt")
        for path in self.life_drifted(w):
            if path in planstages.LIVING and self._life_by_hand.get(path) != _hash(_load(self.repo, path) or ""):
                continue                     # the tick has yet to look whether the build made this change
            out.append(card("wizard_drift", "wd" + path, w["created"], f"{path} was changed outside the plan{self._life_changed_line(path)}"
                            + self._life_unfit(w, path),
                            ("take", "Take the change in"), ("restore", "Put the approved one back"), path=path))
        aff = life.get("affected")
        affected = self._life_affected_card(w, aff, card) if aff else None
        if affected:
            out.append(affected)
        pending = life.get("impact")
        impact = self._life_impact_card(pending, card) if pending else None
        if impact:
            out.append(impact)
        pending = life.get("replace")
        swap = self._life_replace_card(pending, card) if pending else None
        if swap:
            out.append(swap)
        rp = life.get("replan")
        if rp:
            out.append(card("wizard_affected", "wr" + rp["eid"], w["created"],
                            f"{rp['eid']} could not be planned again: {rp['why']}", ("retry", "Try again"), ("leave", "Leave it"),
                            items=[], merged=[], replan=True))
        writing = life.get("writing")
        st = (w["stages"].get(writing if writing == "change" else "epic") or {}) if writing else {}
        if writing and st.get("status") == "open" and not self.planner_busy() and not (life.get("auto")) \
                and not (writing == "change" and life.get("away_change")):
            what = "A change to the plan" if writing == "change" else writing
            text = f"{what} is written: read it and approve it"
            if halt and writing != "change":
                text = f"Planning {halt['eid']}{' while you were away' if halt.get('away', True) else ''} stopped: {halt['why'][:300]} Its draft is kept."
            out.append(card("wizard_draft", f"wdr{writing}", st.get("last") or w["created"], text, ("open", "Open it"),
                            ("discard", "Put it aside"), stage="change" if writing == "change" else "epic"))
        last = self._life_last(w)
        nxt = self._life_next(w) if last and last.get("state") == "done" else None
        if nxt and not (writing or life.get("auto") or life.get("start") or self._life_going(w)):
            text = f"{last['id']} is finished. Next: {nxt['id']} {nxt['name']}" + self._life_build_note()
            if halt:
                text = f"Planning {halt['eid']}{' while you were away' if halt.get('away', True) else ''} stopped: {halt['why'][:300]}"
            act = ("start", "Start it") if not nxt["thin"] else ("plan", "Plan it")
            out.append(card("wizard_epic", f"we{nxt['id']}", last.get("ended") or w["created"], text, act,
                            ("stop", "Stop here"), epic=nxt["id"], written=not nxt["thin"]))
        elif not nxt and last and last.get("state") == "done" and not self._life_going(w) and not self._life_next(w):
            for m in self.matters():     # the last epic has ended: what waited for the release or an epic is asked again
                if (m["due"] == "release" or m["due"] in w["epics"]) and m["state"] in ("open", "later"):
                    out.append(card("wizard_matter", f"wm{m['id']}", m["ts"], f"Before the release: {m['text'][:300]}",
                                    ("done", "Done") if m["kind"] == "task" else ("assume", "Go on with the assumption"),
                                    ("drop", "Does not apply"), matter=m["id"], matter_kind=m["kind"]))
        return out

    # ---------------------------------------------------------------- Stop here, Carry on
    def life_stop_here(self):
        """The decline of the epic card: no more epics, and the project goes on as an ordinary one."""
        self._need_trust()

        def stop(w):
            if w["state"] != "building":
                raise ValueError(f"the project is {w['state']}")
            w["was"], w["state"] = w["state"], "complete"
        self.wizard_update(stop)
        self.log("wizard", "no more epics are planned; the project goes on as an ordinary one")
        return {"ok": True}

    # ---------------------------------------------------------------- the tick
    def _life_unattended(self):
        """Whether the next epic is written, approved and started without the user: always with planning.auto_epics
        (the default), else while Work without me is on (planning.away_epics)."""
        p = self.cfg["planning"]
        return bool(p.get("auto_epics", True) or (self.away and p.get("away_epics", True)))

    def life_tick(self, w):
        """From the building tick, every 10 s. Starts an approved epic; with Work without me, plans and starts the
        next one. Safe to run twice."""
        if w["state"] != "building" or self._draining or self.planner_busy():
            return
        for path in self.life_drifted(w):
            now = _hash(_load(self.repo, path) or "")
            if self._life_by_hand.get(path) == now:
                continue                     # looked at before: a card asks
            built = self._life_built(w, path)
            if built:
                self.life_drift(path, "take", built=True)
            elif built is False and self._life_unattended() and not git_ops.git(
                    self.repo, "status", "--porcelain", "--", path, check=False).stdout.strip():
                # Committed in the repository: the newer word on the plan, taken in by itself. Only an edit
                # still being made (not committed) asks the user.
                # A build's own edit of the plan is not a change of plan: it makes no list of work out of date.
                # When the commits cannot tell (mixed or unknown), the list is made as for any change; unattended
                # settling cancels nothing by itself.
                own = self._life_by_items(w, path)
                if own is None:
                    continue
                try:
                    self.life_drift(path, "take", own=own)
                except ValueError as e:
                    self._life_by_hand[path] = now
                    self.log("wizard", f"{path}: the committed change could not be taken in by itself: {e}"[:300])
            elif built is False:
                self._life_by_hand[path] = now
        life = _life(w)
        if life.get("affected") and life["affected"].get("v") != AFFECTED_V:
            self._life_recheck(life["affected"])
        self._life_impact()
        w, life = self.wizard_record(), _life(self.wizard_record())
        if life.get("away_change"):
            self._life_away_change(w, life)
            return
        if self._life_unattended() and (life.get("affected") or life.get("replan")):
            self._life_settle_affected(w)
            w, life = self.wizard_record(), _life(self.wizard_record())
        eid = life.get("start")
        if eid:
            self._life_start(eid)
            return
        auto = life.get("auto")
        if auto and not self._life_unattended():
            # The user is back (or turned it off): the running turn finishes, and its draft waits for their approval.
            if auto["step"] != "turn" or self._life_coached(auto) or (w["stages"].get("epic") or {}).get("failed"):
                self.wizard_update(lambda w: _life(w).update(auto=None, writing=auto["eid"]))
                return
        if auto:
            self._life_auto(w, life)
        elif self._life_unattended() and not life.get("halt"):
            self._life_begin(w)

    def _life_away_change(self, w, life):
        """A change of direction given while the user is away: check and approve the change stage, then plan each
        epic whose queued items it reaches again, edits only. Nothing is cancelled."""
        now = life["away_change"]
        st = w["stages"].get("change") or {}

        def over(why):
            self.wizard_update(lambda w: _life(w).update(away_change=None))
            self.feedback_landed(now.get("fb"), why, more=True)
            self.log("wizard", f"the change of direction: {why}"[:300])

        def step(**kw):
            self.wizard_update(lambda w: _life(w)["away_change"].update(**kw))

        if now["step"] == "turn":
            if st.get("status") == "approved":
                return step(step="apply")
            if not self.away:
                return over("you are back: the change waits for your approval")
            if self._planner_waiting():
                return
            if st.get("failed") or st.get("status") != "open" or not self.store.query(
                    "SELECT id FROM plan_turns WHERE stage='change' AND who='coach' AND ts>=?", (now["started"],)):
                return over("the change was not written")
            errors = [c for c in planform.check(self._planner_docs(), w["path"], w["depth"], "change",
                                                self._planner_approved()) if c["level"] == "error"]
            errors += self.life_problems("change", {})
            if errors:
                if now["fixes"]:
                    return over("the change did not pass the checks: it waits for you")
                step(fixes=1, started=time.time())
                self.planner_send("change", "Fix these:\n"
                                  + "\n".join(f"- {c['doc']}, {c['where']}: {c['text']}" for c in errors[:8]))
                return
            try:
                r = self.planner_approve("change")
            except ValueError as e:
                return over(f"not approved: {e}")
            if not r.get("ok") and not r.get("waiting"):
                over("approval was refused: it waits for you")
            return
        if life.get("replan"):
            return over("an epic could not be planned again: its card says why")
        if self.planning or self._planning_waits():
            return
        aff = life.get("affected")
        done = {p for x in now["tried"] for p in (w["epics"].get(x) or {}).get("plans") or []}
        waiting = [i for i in (self._life_waiting(aff) if aff else []) if i.get("plan") not in done]
        eid = self._life_plannable(w, waiting)
        if not eid:
            return over("change applied, every queued item kept")
        step(tried=now["tried"] + [eid])
        self._life_replan(eid, edits={"fb": now.get("fb")})

    def _life_coached(self, auto):
        return bool(self.store.query("SELECT id FROM plan_turns WHERE stage='epic' AND who='coach' AND ts>=?",
                                     (auto["started"],)))

    def _life_start(self, eid):
        """Start an approved epic. Waiting (a blocking matter, another plan) keeps it approved; any other refusal
        halts, so that nothing plans it again by itself."""
        w = self.wizard_record()
        if (w["epics"].get(eid) or {}).get("state") not in (None, "todo"):
            self.wizard_update(lambda w: _life(w).update(start=""))
            return
        if self._life_blocking(eid) or self._planning_waits():
            return
        try:
            self.wizard_epic_start(eid)
        except ValueError as e:
            if "still being built" in str(e):
                return
            self.wizard_update(lambda w: _life(w).update(start=""))
            return self._life_halt(eid, f"it was approved but did not start: {e}", away=False)
        self.wizard_update(lambda w: _life(w).update(start=""))

    def _life_halt(self, eid, why, away=True):
        """Unattended work on an epic stops, and does not begin again by itself. A paid draft stays to be opened."""
        draft = bool((self.wizard_record()["stages"].get("epic") or {}).get("turns")) and eid != "change"

        def halt(w):
            life = _life(w)
            life.update(halt={"eid": eid, "why": why, "away": away}, auto=None)
            if not draft:
                life["writing"] = ""
        self.wizard_update(halt)
        self.log("wizard", f"unattended planning of {eid} stopped: {why}")

    def _life_begin(self, w):
        """Start unattended work on the next epic when nothing stands in its way."""
        life = _life(w)
        last = self._life_last(w)
        if (self._life_going(w) or not last or last.get("state") not in ("done", "waits") or life.get("writing") or life.get("start")
                or self._planning_waits()):
            return                                    # a stopped epic is not followed by planning on its own
        nxt = self._life_next(w)
        if not nxt or self._life_blocking(nxt["id"]) or life.get("held") == nxt["id"]:
            return
        limit = self.wizard_limit()
        if limit > 0 and self.wizard_spend() >= limit:
            return                                    # the Needs you card for the limit says so
        accepted = any(self.store.kv_get(f"goal_accepted:{p}") for p in last.get("plans") or [])
        if self.away:                                 # Work without me: these are noted, and the next epic goes on
            accepted = True
        if self.life_unseen(last["id"]) and not accepted:
            return self._life_halt(nxt["id"], f"the visual check of {last['id']} saw no page, so the goal check's \"met\" "
                                   "rests on the code alone")
        if self.fun_needs_people() and not self.away:
            return self._life_halt(nxt["id"], f"the last playtests of {last['id']} brought no real gain in fun, so a "
                                   "person has to play it first")
        if not nxt["thin"]:
            self.wizard_update(lambda w: _life(w).update(start=nxt["id"]))
            return
        try:
            self.wizard_epic_plan(nxt["id"], "", away=True)
        except ValueError as e:
            self._life_halt(nxt["id"], str(e))

    def _life_send(self, eid, text):
        """planner_send for the unattended steps: a refusal halts with its reason instead of repeating every tick."""
        try:
            self.planner_send("epic", text)
            return True
        except ValueError as e:
            self._life_halt(eid, str(e))
            return False

    def _life_auto(self, w, life):
        auto = life["auto"]
        eid, step = auto["eid"], auto["step"]
        st = w["stages"].get("epic") or {}
        limit = self.wizard_limit()
        if step == "turn":
            if self._planner_waiting():
                return
            if st.get("failed"):
                return self._life_halt(eid, st["failed"]["reason"])
            if self._life_coached(auto):
                self.wizard_update(lambda w: _life(w)["auto"].update(step="check"))
            elif not self.store.query("SELECT id FROM plan_turns WHERE stage='epic' AND who='you' AND ts>=?", (auto["started"],)):
                self._life_send(eid, auto.get("text") or AWAY_TEXT + f"Write {eid} in full.")   # AOS stopped before it went
            else:
                self._life_halt(eid, "the turn ended without an answer")
            return
        if step == "check":
            self._life_assumed(auto["mark"])
            docs = self._planner_docs()
            errors = [c for c in planform.check(docs, w["path"], w["depth"], "epic", self._planner_approved())
                      if c["level"] == "error"] + self.life_problems("epic", {})
            if errors:
                if auto["fixes"] >= 1 or (limit > 0 and self.wizard_spend() >= limit):
                    return self._life_halt(eid, "the checks found: " + "; ".join(f"{c['where']} {c['text']}"[:100] for c in errors[:3]))
                fix = "Fix these:\n" + "\n".join(f"- {c['doc']}, {c['where']}: {c['text']}" for c in errors[:8])
                self.wizard_update(lambda w: _life(w)["auto"].update(step="turn", fixes=1, started=time.time(), text=fix))
                self._life_send(eid, fix)
                return
            self.wizard_update(lambda w: _life(w)["auto"].update(step="commit"))
            return
        if step == "commit":
            if st.get("status") != "approved":
                try:
                    r = self.planner_approve("epic")
                except ValueError as e:
                    return self._life_halt(eid, str(e))
                if r.get("waiting") or r.get("ok"):
                    return                              # a waiting approval is landed by the planner's own tick
                return self._life_halt(eid, "approval was refused: " + "; ".join(str(c["text"])[:100] for c in r.get("problems", [])[:3]))
            self.wizard_update(lambda w: _life(w).update(auto=None))      # life_approved has set the epic to start
            self.log("wizard", f"{eid} was written and approved by the orchestrator" + (" while the user was away" if self.away else ""))

    def _life_assumed(self, mark):
        """What was decided while away is `assumed`, whatever the reply said; listed on return."""
        said = []
        for m in self.matters():
            if m["id"] > mark and m["kind"] == "decision" and m["stage"] == "epic" and not m["text"].startswith("Learned:"):
                if m["state"] == "done":
                    self.matter_set(m["id"], "assumed")
                if m["state"] in ("done", "assumed"):
                    said.append(m["text"][:200])
        if said:
            self.wizard_update(lambda w: _life(w).update(away=(_life(w).get("away") or []) + said))

    # ---------------------------------------------------------------- the plan view
    def life_view(self):
        w = self.wizard_record()
        life = dict((w or {}).get("life") or {})
        life.pop("ids", None)
        life["unattended"] = self._life_unattended()
        return life

    # ---------------------------------------------------------------- a visual check that saw nothing
    def life_unseen(self, eid):
        """True when the latest visual check of the epic's plans could not see the page (goalrun.visual_unseen): the
        goal check's "met" then rests on the code alone."""
        w = self.wizard_record() or {"epics": {}}
        plans = (w["epics"].get(eid) or {}).get("plans") or []
        return bool(plans) and self.visual_unseen(plans)
