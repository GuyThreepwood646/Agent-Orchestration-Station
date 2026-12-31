"""The owner's feedback from the chat (FeedbackMixin, mixed into Engine). The orchestrator's reply names each
message's kind and target; AOS checks that they fit, drops the buttons of one that does not, and records every
message once in the feedback table, with where it landed. Also the landing actions: a note on a queued brief, a
matter for later, an addition planned as one wave of its epic, a reorder, a send-back and a change of direction.
With Work without me on these go ahead by themselves; new work of more than ADD_LIMIT items, what a change of
direction adds, and every cancel or replacement still wait for the user. Standard library only. See
docs/plan-feedback-intake.md."""
import json
import os
import re
import time

from . import judgements
from .modelwork import OWNER_KIND

KINDS = ("fix", "adjust", "add", "later", "direction", "answer", "none")
# Item states a kind may be about.
_STATES = {"fix": (("running", "review", "reported"), "running, in review or reported"),
           "adjust": (("queued", "proposed"), "queued or proposed")}
# The buttons that start work on what was said; pause, resume, cancel, merge and approve_all always stay. A kind
# that does not fit its target offers none of them, a fitting one only its own.
_WORK = ("plan", "retry", "answer", "note", "later", "reorder", "change", "send_back")
_ALLOWED = {"fix": ("retry", "answer", "send_back"), "adjust": ("note", "reorder"), "add": ("plan",),
            "later": ("later",), "direction": ("change",)}
ADD_LIMIT = 6                   # an addition of more items than this asks first
MD_RECORDS = 100                # .aos/feedback.md keeps this many, newest first
BRIEF_RECORDS, BRIEF_CHARS = 10, 1500   # what a fresh chapter of the orchestrator is told of them
HELD_KV = "held_items"          # proposed items only the user's own yes queues
ADD_KV = "add_plans"            # the plans that are additions: goal text -> the epic AOS gave it


def parse(raw):
    """The reply's "feedback" field as {kind, items, epic, summary, judgements}; kind none without a usable one.
    judgements are still as the reply gave them: judgements.checked() tests each against the message."""
    raw = raw if isinstance(raw, dict) else {}
    kind = str(raw.get("kind") or "").strip().lower()
    items = raw.get("items") if isinstance(raw.get("items"), list) else []
    ids = [int(m.group(1)) for m in (re.fullmatch(r"\s*#?(\d{1,12})\s*", str(x)) for x in items) if m]
    return {"kind": kind if kind in KINDS else "none", "items": ids,
            "epic": str(raw.get("epic") or "").strip()[:40], "summary": " ".join(str(raw.get("summary") or "").split())[:200],
            "judgements": raw.get("judgements") if isinstance(raw.get("judgements"), list) else []}


class FeedbackMixin:
    def _feedback_mismatch(self, got):
        """Why the kind does not fit its target, or ""."""
        kind = got["kind"]
        if kind in _STATES:
            states, said = _STATES[kind]
            if not got["items"]:
                return "it names no item"
            for iid in got["items"]:
                status = (self.store.get("work_items", iid) or {}).get("status")
                if status not in states:
                    return f"#{iid} is {status or 'not an item'}, not {said}"
        return ""

    def _add_epic(self, got):
        """Where an addition lands when its reply names no epic of the plan, and a chat note saying so; ("", "")
        when it names one. A plan button is never dropped for this: the running goal run takes it (as "Fun before
        E4" is no epic of the plan but is the run new work joins), else it stays a plain plan."""
        known = [e["id"] for e in self.wizard_epics()]
        if not known or got["epic"].upper() in (k.upper() for k in known):
            return "", ""
        said = f"named {got['epic']}, which is not an epic of the plan" if got["epic"] else "named no epic"
        run = self.goal_run()
        if run and run.get("state") in ("running", "planning") and not run.get("single") and run.get("epic"):
            return run["epic"], f"(The reply {said}, so AOS adds this plan to the running goal run, {run['epic']}.)"
        return None, f"(The reply {said} and no goal run is going, so AOS keeps this as a plain plan.)"

    def feedback_take(self, message, source, raw, actions, chat_ts):
        """Record one owner message as the reply read it. (kind, the actions to offer, a chat note or "", the
        record's id)."""
        got = parse(raw)
        why = self._feedback_mismatch(got)
        plain, filed = False, ""
        if got["kind"] == "add":
            epic, filed = self._add_epic(got)
            if epic:
                got["epic"] = epic[:120]
            plain = epic is None
        allowed = () if why else _ALLOWED.get(got["kind"], ("plan", "retry", "answer"))
        dropped = [a for a in actions if a["type"] in _WORK and a["type"] not in allowed]
        labels = "; ".join(f"'{a['label'][:80]}'" for a in dropped)
        # The reply's own words were written before this check and may still point at the buttons dropped here.
        note = (f"(AOS dropped {labels}, so there is no button for {'them' if len(dropped) > 1 else 'it'}, whatever "
                f"the reply above says: this was read as {got['kind']}, but {why}. Ask again to get one.)"
                if dropped and why else "")
        if filed and any(a["type"] == "plan" for a in actions):
            note = "\n\n".join(x for x in (note, filed) if x)
        reason = why or f"this was read as {got['kind']}"
        fb = self.store.insert(
            "feedback", ts=time.time(), chat_ts=chat_ts, source=source, message=message, kind=got["kind"],
            items=got["items"], epic=got["epic"], summary=got["summary"],
            dropped=(f"Dropped the {' and '.join(a['label'][:80] for a in dropped)} button"
                     f"{'s' if len(dropped) > 1 else ''}: {reason}") if dropped else "")
        kept = []
        for a in (a for a in actions if a not in dropped):
            a = dict(a, id=len(kept), fb=fb)
            # What an action is about comes from the checked feedback, never from the button's own words.
            if a["type"] == "send_back":
                continue                        # AOS offers its own, below
            if a["type"] in ("note", "later", "reorder", "change"):
                a.update(items=got["items"], epic=got["epic"], text=str(a.get("text") or message).strip())
                a["label"] = self._action_label(a)
            elif a["type"] == "plan" and got["kind"] == "add" and not plain:
                a.update(add=True, epic=got["epic"])
            kept.append(a)
        if got["kind"] == "fix" and not why:        # done work that is wrong goes back with the user's own words
            done = [i for i in got["items"] if self.store.get("work_items", i)["status"] in ("review", "reported")]
            if done:
                a = {"type": "send_back", "items": done, "text": message, "id": len(kept), "fb": fb,
                     "status": "pending"}
                kept.append(dict(a, label=self._action_label(a)))
        self.write_feedback_md()
        self._keep_judgements(message, source, got)
        return got["kind"], kept, note, fb

    def _keep_judgements(self, message, source, got):
        """What the owner rejected or praised, in their words, with what they were answering: the item named, else
        the last thing AOS said to them."""
        entries = judgements.checked(message, got["judgements"])
        if not entries:
            return
        iid = got["items"][0] if got["items"] else None
        it = (self.store.get("work_items", iid) or {}) if iid else {}
        context = (f"#{iid} {it['title']}" if it else
                   next((m["text"] for m in reversed(self._orch_chat()) if m.get("who") == "orchestrator"), ""))
        try:
            judgements.record(self.repo, entries, context, source, iid if it else None)
        except (OSError, ValueError) as e:              # the chat reply must not be lost with it
            self.log("error", f"your judgement could not be kept: {e}")

    def feedback_landed(self, fb, text, more=False):
        row = self.store.get("feedback", fb) if fb else None
        if row:
            had = f"{row['landed']}; " if more and row["landed"] else ""
            self.store.update("feedback", fb, landed=(had + text)[:300])
            self.write_feedback_md()

    def feedback_line(self, fb, pending=False):
        """The line a chat or Telegram reply ends with: where that message's feedback went, "" when nowhere."""
        row = self.store.get("feedback", fb) if fb else None
        if not row:
            return ""
        went = row["landed"] or row["dropped"] or ("waiting for your press" if pending else "")
        return f"Feedback: {went}" if went else ""

    def _feedback_entries(self, limit):
        flat = lambda t, n: " ".join(str(t or "").split())[:n]  # noqa: E731
        return [f"- {time.strftime('%Y-%m-%d %H:%M', time.localtime(r['ts']))} | {r['kind']} | "
                f"{flat(r['summary'] or r['message'], 120)} | {flat(r['landed'] or r['dropped'] or 'not landed', 160)}"
                for r in self.store.query("SELECT * FROM feedback ORDER BY ts DESC, id DESC LIMIT ?", (limit,))]

    def write_feedback_md(self):
        path = os.path.join(self.repo, ".aos", "feedback.md")
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write("# The owner's feedback, newest first\n\n" + "\n".join(self._feedback_entries(MD_RECORDS)) + "\n")
        except OSError as e:                          # the table is the record; a locked file loses nothing
            self.log("error", f"feedback.md could not be written: {e}")

    def feedback_brief(self):
        """The newest records for a fresh chapter's brief, capped; "" when there are none."""
        lines = self._feedback_entries(BRIEF_RECORDS)
        while lines and len("\n".join(lines)) > BRIEF_CHARS:
            lines.pop()
        return ("\n\n## The owner's feedback (all in .aos/feedback.md)\n" + "\n".join(lines)) if lines else ""

    # ------------------------------------------------------------------ what waits for the user's own yes
    def held_items(self):
        return set(json.loads(self.store.kv_get(HELD_KV) or "[]"))

    def hold_items(self, ids):
        self.store.kv_set(HELD_KV, json.dumps(sorted(self.held_items() | set(ids))[-500:]))
        self.log("item", "waiting for your yes: " + ", ".join(f"#{i}" for i in ids))

    def feedback_send_back(self, a):
        """Work in review or reported goes back with the user's words as the note."""
        done = []
        for iid in a.get("items") or []:
            it = self.store.get("work_items", iid) or {}
            if it.get("status") == "review":
                self.item_action(iid, "send_back", a["text"])
            elif it.get("status") == "reported":
                self.keep_round(it, a["text"])
                self.store.update("work_items", iid, status="sent_back", review=a["text"][:4000],
                                  notes="Sent back by you.")
                self._next_attempt(self.store.get("work_items", iid), "sent back by you", a["text"],
                                   it["start_from"], force=True, kind=OWNER_KIND, findings=a["text"])
            else:
                continue
            done.append(f"#{iid}")
        if not done:
            raise ValueError("none of those items is in review or reported")
        self.feedback_landed(a.get("fb"), "sent back " + ", ".join(done))
        return "sent back " + ", ".join(done)

    def feedback_reorder(self, a):
        """The listed queued items of one epic run in the order listed: each depends on the one before, any
        dependency among them the other way goes, those on other items stay."""
        ids = list(dict.fromkeys(a.get("items") or []))
        rows = [self.store.get("work_items", i) for i in ids]
        if len(ids) < 2 or any(not r or r["status"] not in ("queued", "proposed") for r in rows):
            raise ValueError("a new order needs two or more items that still wait to start")
        epics = (self.wizard_record() or {}).get("epics") or {}
        if len({next((x for x, e in epics.items() if r["plan_id"] in (e.get("plans") or [])), "") for r in rows}) > 1:
            raise ValueError("those items are not all of one epic")
        now = lambda d: (self._latest_attempt(d) or {"id": d})["id"]  # noqa: E731
        graph = {r["id"]: [now(d) for d in r["depends_on"]] for r in self.store.query(
            "SELECT id, depends_on FROM work_items WHERE status NOT IN ('merged','applied','cancelled')")}
        new = {}
        for n, r in enumerate(rows):
            new[r["id"]] = [d for d in r["depends_on"] if now(d) not in ids] + ids[n - 1:n]
            graph[r["id"]] = [now(d) for d in new[r["id"]]]
        for start in ids:
            todo, seen = list(graph[start]), set()
            while todo:
                x = todo.pop()
                if x == start:
                    raise ValueError("that order would make items wait for each other in a circle")
                if x not in seen:
                    seen.add(x)
                    todo += graph.get(x, [])
        for r, priority in zip(rows, sorted(r["priority"] for r in rows)):
            self.store.update("work_items", r["id"], depends_on=new[r["id"]], priority=priority)
            self.write_brief_file(r["id"])
        said = "order " + " then ".join(f"#{i}" for i in ids)
        self.feedback_landed(a.get("fb"), said)
        return said

    def feedback_change(self, a, auto=False):
        """Open the change stage with the user's words. Without a click, AOS also approves it and applies it to the
        queued items by editing them (planlife)."""
        w = self.wizard_record()
        if auto and w and (w["stages"].get("change") or {}).get("status") == "open" \
                and (w.get("life") or {}).get("writing") == "change":
            raise ValueError("a change of yours is open: finish it first")
        started = time.time()
        self.wizard_change(a["text"])
        self.wizard_update(lambda w: w.setdefault("life", {}).update(change_fb=a.get("fb")))
        if auto:
            self.wizard_update(lambda w: w.setdefault("life", {}).update(
                away_change={"step": "turn", "started": started, "fixes": 0, "fb": a.get("fb"), "tried": []}))
        self.feedback_landed(a.get("fb"), "change stage opened")
        return "change stage opened"

    # ------------------------------------------------------------------ landing actions
    def feedback_note(self, a):
        """Add the owner's note to the queued or proposed items' briefs; nothing else changes."""
        done = []
        for iid in a.get("items") or []:
            it = self.store.get("work_items", iid)
            if it and it["status"] in ("queued", "proposed"):
                self.item_action(iid, "edit", json.dumps(
                    {"description": f"{it['description']}\n\n### Owner's note\n{a['text']}"}))
                done.append(f"#{iid}")
        if not done:
            raise ValueError("none of those items still waits to start")
        self.feedback_landed(a.get("fb"), "note on " + ", ".join(done))
        return "note added to " + ", ".join(done)

    def feedback_later(self, a):
        """One matter due at the epic named, else at release."""
        eid = next((e["id"] for e in self.wizard_epics() if e["id"].upper() == str(a.get("epic") or "").upper()), "")
        mid = self.matter_add("task", a["text"], by="user", owner="aos", due=eid or "release")
        self.feedback_landed(a.get("fb"), f"matter {mid}, due {eid or 'release'}")
        return f"kept for {eid or 'release'}"

    # ------------------------------------------------------------------ an addition to an epic
    def _add_marks(self):
        return json.loads(self.store.kv_get(ADD_KV) or "[]")

    def add_mark(self, goal, a):
        """The plan of goal is an addition: AOS, not the goal's words, says which epic and that it is one wave."""
        home = self.orch_home()
        home.drop_add_mark(goal)
        home.store.kv_set(ADD_KV, json.dumps((home._add_marks() + [
            {"goal": goal, "epic": a.get("epic") or "", "fb": a.get("fb"), "repo": self.repo}])[-20:]))

    def drop_add_mark(self, goal):
        self.store.kv_set(ADD_KV, json.dumps([m for m in self._add_marks() if m["goal"] != goal]))

    def add_mark_of(self, goal, followup=None):
        asked = (followup or {}).get("goal") or goal
        return next((m for m in self._add_marks() if m["goal"] == asked), None)

    def add_part(self, goal, followup=None):
        """For the plan prompt of an addition, "" for any other plan."""
        mark = self.add_mark_of(goal, followup)
        if not mark:
            return ""
        epic = f" to epic {mark['epic']}" if mark["epic"] else ""
        return (f"\n\nThis is an addition{epic}: put only the new work in \"work_items\", as one wave with no further "
                "waves, and replace none of the items already there.")

    def add_landed(self, mark, made, eid):
        ids = ", ".join(f"#{i}" for i in made) or "no new items"
        if set(made) & self.held_items():
            ids += " waiting for your yes"
        if mark.get("fb") and mark.get("repo") == self.repo:          # a member's record is in its own store
            self.feedback_landed(mark["fb"], ids + (f" in {eid}" if eid else ""))

    def feedback_list(self):
        """GET /api/feedback: every record, newest first, with the items it names (title and status)."""
        out = []
        for r in self.store.query("SELECT * FROM feedback ORDER BY ts DESC, id DESC"):
            items = []
            for iid in r["items"]:
                it = self.store.get("work_items", iid) or {}
                items.append({"id": iid, "title": it.get("title", ""), "status": it.get("status", "")})
            out.append({"id": r["id"], "ts": r["ts"], "chat_ts": r["chat_ts"], "source": r["source"],
                        "message": r["message"], "kind": r["kind"], "items": items, "epic": r["epic"],
                        "summary": r["summary"], "dropped": r["dropped"], "landed": r["landed"]})
        return {"records": out}
