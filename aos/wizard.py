"""The New project wizard's state in the engine (WizardMixin): the record, what it holds back while the project
is being planned, its Needs you cards, the register of matters, and the frame its ticks hang on.

The record is kv "wizard" (JSON). The documents are the truth about the project; the record
only says where you are. What follows Start building is in wizlaunch.py. planform and planstages are imported where they are used."""
import json
import os
import threading
import time

from .lookstage import LookMixin
from .planlife import PlanLifeMixin
from .wizlaunch import LaunchMixin

KV = "wizard"
ACTIVE = ("planning", "launching", "building")      # the wizard picks the next epic, not the idle plan
HOLDING = ("planning", "launching")                 # no project yet: nothing starts by itself
# Cards about a codebase that does not exist yet. Work without me acts only on Needs you, so this holds it too.
# effort_unset and chapter_mode are about the build's sessions: they wait for the build too.
HELD_CARDS = frozenset(("packs", "survey_first", "survey_settings", "no_tests", "unity_check", "ui_guide",
                        "requirement", "effort_unset", "chapter_mode"))
MATTER_KINDS = ("assumption", "risk", "task", "decision")
MATTER_STATES = ("open", "done", "assumed", "dropped", "later")
MATTER_FIELDS = ("topic", "by", "owner", "due", "blocking", "state", "stage", "check")
MATTER_KV = "matter_asked:"      # + id: "pending" while the orchestrator settles it, "asked" once it left it to you
MATTER_CONSULT = """## A matter of the project's plan is due
The New project plan keeps a register of open matters: tasks, assumptions and risks. This one is due before {at}.
You orchestrate: settle it yourself. Read the repository and the plan documents (docs/planning/, the records)
to find out whether it is done already or still applies. Ask the user only when you cannot find out and a
wrong guess would be costly or hard to undo (money, legal, deleting their work).

The matter ({kind}{blocking}): {text}

Answer with one of:
- done: it is done already (a task), or the plan documents already say it; name the file in "reason".
- assume: go on with it as an assumption (an assumption, or a risk you accept); say why in "reason".
- drop: it does not apply, or no longer does; say why in "reason".
- later: it is not needed yet; it comes up again at the next epic. Say why in "reason".
- ask_user: you cannot find out; put the question for the user in "question", with your recommendation.

Reply with JSON only: {{"action": "done", "reason": "...", "question": ""}}"""
DEPTHS = ("quick", "standard", "thorough")
TOPICS = ("accounts", "payments", "personal-data", "minors", "regulated", "user-content", "multiplayer",
          "ai-content")
TEXT_MAX = 8000
_HEAD = "Written by AOS from the register. Change matters on the Plan tab, not here.\n"


def _planstages():
    try:
        from . import planstages
        return planstages
    except ImportError:
        return None


def _planform():
    try:
        from . import planform
        return planform
    except ImportError:
        return None


class WizardMixin(LookMixin, PlanLifeMixin, LaunchMixin):
    # ---------------------------------------------------------------- record
    def wizard_record(self):
        """The wizard's record, or None for an ordinary project."""
        raw = self.store.kv_get(KV)
        return json.loads(raw) if raw else None

    def wizard_save(self, w):
        self.store.kv_set(KV, json.dumps(w))

    def wizard_update(self, fn):
        """Read the record, call fn(record), save it and return what fn returned, all under one lock, so two
        threads cannot drop each other's change. Every change to a record goes through here. fn must not wait
        for another thread; when it raises, nothing is saved."""
        with self.store.lock:
            w = self.wizard_record()
            if not w:
                raise ValueError("this project was not made with New project")
            out = fn(w)
            self.wizard_save(w)
            return out

    def wizard_start(self, data):
        """Begin planning a project just created. data: {name, idea}."""
        self._need_trust()
        with self.store.lock:
            if self.wizard_record():
                raise ValueError("this project already has a wizard record")
            w = {"v": 1, "state": "planning", "name": str(data.get("name") or ""),
                 "idea": str(data.get("idea") or "")[:TEXT_MAX], "path": "", "kind": "", "depth": "", "means": "",
                 "why": "", "genre": "", "feeling": "", "session": "", "unity": "", "topics": {}, "stages": {}, "stages_extra": [], "epics": {},
                 "launch": {"step": "", "item": None, "survey": "", "error": ""}, "created": time.time()}
            self.wizard_save(w)
        self.log("wizard", f"planning started for {w['name'] or 'a new project'}")
        return w

    def wizard_stage_rows(self, w):
        ps = _planstages()
        if not ps or not w or not w.get("path"):
            return []
        if w.get("art_only"):                      # the Look stage alone, on no game plan
            row = ps.STAGES["look"]
            return [dict(row, id="look", needs=(), writes=(ps.ART_BIBLE,), reads=(), refs=())]
        rows = ps.stage_rows(w["path"], w.get("depth") or "standard")
        if w["path"] == "game" and w.get("depth") == "quick":     # the Look short form: the owner's to take or leave
            row = ps.STAGES["look"]
            rows = rows + [dict(row, id="look", needs=(), writes=(ps.ART_BIBLE,), reads=(ps.PRODUCT,), refs=(),
                                extra=True)]
        # Readiness is a critic's reading and the fixes to it; without the critic there is nothing in it.
        return rows if self.cfg["planning"].get("critic", True) else [r for r in rows if r["id"] != "ready"]

    def wizard_depth_check(self, path, depth):
        """Refuse a depth whose stages are not all written yet: planning would stop at the first of them."""
        ready = _planstages().ready_depths(path)
        if depth in DEPTHS and depth not in ready:
            raise ValueError(f"{depth.capitalize()} planning is not available yet for this kind of project"
                             + (f". Available: {', '.join(ready)}" if ready else ""))

    def wizard_basics(self, b):
        """Save the Basics screen. A change to what the stage texts are built from reopens approved stages."""
        self._need_trust()
        return self.wizard_update(lambda w: self._wizard_basics(w, b))

    def _wizard_basics(self, w, b):
        new = {}
        if b.get("path") not in ("app", "game"):
            raise ValueError("path must be app or game")
        if b.get("depth") not in DEPTHS:
            raise ValueError("depth must be quick, standard or thorough")
        new["path"], new["depth"] = b["path"], b["depth"]
        self.wizard_depth_check(new["path"], new["depth"])
        for k in ("kind", "means", "why", "genre", "feeling", "session", "unity"):
            if k in b:
                new[k] = str(b[k] or "")[:TEXT_MAX]
        if "topics" in b:
            t = b["topics"]
            if not isinstance(t, dict) or any(k not in TOPICS or v not in ("yes", "no", "unsure")
                                              for k, v in t.items()):
                raise ValueError("topics must answer yes, no or unsure to the known questions")
            new["topics"] = dict(t)
        started = any(s.get("status") != "todo" for s in w["stages"].values())
        if "art_only" in b:
            if started and bool(b["art_only"]) != bool(w.get("art_only")):
                raise ValueError("art only is chosen before planning starts")
            if b["art_only"] and new["path"] != "game":
                raise ValueError("art only is for a game")
            new["art_only"] = bool(b["art_only"])
        if started and w["depth"] and DEPTHS.index(new["depth"]) < DEPTHS.index(w["depth"]):
            raise ValueError("the depth cannot be lowered once planning has started")
        if started and w["depth"] and new["depth"] != w["depth"]:
            if new["path"] != w["path"]:
                raise ValueError("change the kind and the depth one at a time")
            self._wizard_deeper(w, new["depth"])
        reopened = []
        if any(k in new and new[k] != w.get(k, "") for k in ("path", "kind", "genre", "feeling", "session", "topics")):
            for sid, s in w["stages"].items():
                if s.get("status") == "approved":
                    s["status"] = "open"
                    reopened.append(sid)
        w.update(new)
        return {"ok": True, "reopened": reopened}

    def wizard_raise_depth(self, value):
        """Go on from a shorter plan with a deeper one: its stages are added, and its documents are their drafts."""
        self._need_trust()

        def change(w):
            if value not in DEPTHS or not w["depth"] or DEPTHS.index(value) <= DEPTHS.index(w["depth"]):
                raise ValueError(f"the depth is {w['depth'] or 'not chosen yet'}; it can only be raised")
            self._wizard_deeper(w, value)
            w["depth"] = value
        self.wizard_update(change)
        self.log("wizard", f"planning: depth raised to {value}")
        return {"ok": True}

    def _wizard_deeper(self, w, depth):
        """Fit the stages of the record to a greater depth."""
        ps, stages = _planstages(), w["stages"]
        if w["state"] not in ("planning", "building"):
            raise ValueError("the depth can be raised only while planning or once the project is being built")
        if self.planner_busy():
            raise ValueError("the coach is still working; wait for it, or stop it")
        if self._planner_waiting():
            raise ValueError("a message is still waiting for its provider; stop it first")
        quick = stages.pop("quick", None)
        if quick:
            w["raised"] = "quick"
            left = dict(quick.get("hashes") or {})
            for r in ps.stage_rows(w["path"], depth):        # each document goes to the first stage that goes on with it
                mine = {d: left.pop(d) for d in list(left) if d in r["writes"]}
                if mine:
                    stages.setdefault(r["id"], {"status": "todo"}).setdefault("hashes", {}).update(mine)
            stages.setdefault("explore", {"status": "skipped", "reason": "the Quick plan settled the idea"})
        for r in ps.stage_rows(w["path"], depth):
            st = stages.get(r["id"]) or {}
            if r["writes"] and depth in r["critic"] and st.get("status") == "approved" and not st.get("critic") \
                    and self.cfg["planning"].get("critic", True):
                st.update(status="open", critic="due", note="Send any message and a critic reads this before you approve "
                          "it again, or press Approve to keep it as it is.")
        if w["state"] == "building":                   # the added stages are open to work on beside the build
            w["late"] = [r["id"] for r in ps.stage_rows(w["path"], depth)
                         if (stages.get(r["id"]) or {}).get("status", "todo") not in ("approved", "skipped")]

    def wizard_state_action(self, action, value=None):
        """abandon, resume, raise_limit or set_limit (0 or empty: no limit)."""
        self._need_trust()
        if action not in ("abandon", "resume", "raise_limit", "set_limit"):
            raise ValueError(f"unknown action {action}")

        def change(w):
            if action == "abandon":
                if w["state"] == "abandoned":
                    raise ValueError("planning is already abandoned")
                w["was"], w["state"] = (w.get("was") if w["state"] == "complete" and w.get("was") else w["state"]), "abandoned"
            elif action == "resume":
                if w["state"] not in ("abandoned", "complete"):
                    raise ValueError("planning was not abandoned")
                w["state"] = w.pop("was", "planning")
            elif action == "set_limit":
                try:
                    new = 0.0 if value in (None, "") else float(value)
                except (TypeError, ValueError):
                    new = -1.0
                if not 0 <= new <= 1_000_000:
                    raise ValueError("the spend limit must be a number from 0 to 1,000,000 (0 or empty: no limit)")
                data = json.loads(json.dumps(self.cfg.data))
                data["planning"]["max_spend_usd"] = new
                self.cfg.update(data)
            else:
                limit = self.wizard_limit()
                new = float(value) if value is not None else limit * 1.5
                if not new > limit:
                    raise ValueError(f"the new limit must be above ${limit:g}")
                data = json.loads(json.dumps(self.cfg.data))
                data["planning"]["max_spend_usd"] = new
                self.cfg.update(data)

        self.wizard_update(change)
        stop = getattr(self, "planner_stop", None)
        if action == "abandon" and stop:
            stop()                       # outside the lock: it may wait for a thread that needs the record
        self.log("wizard", f"planning: {action.replace('_', ' ')}")
        return {"ok": True}

    # ---------------------------------------------------------------- reading
    def wizard_spend(self):
        r = self.store.query("SELECT COALESCE(SUM(cost_usd),0) AS n FROM sessions WHERE role='planner'")
        return float(r[0]["n"])

    def wizard_limit(self):
        return float(self.cfg["planning"]["max_spend_usd"])

    def wizard_stage(self, w):
        """The first stage not approved or skipped, or ""."""
        # A stage that may be left ("extra") is not where the plan stands until it is started.
        ids = [r["id"] for r in self.wizard_stage_rows(w)
               if not r.get("extra") or (w["stages"].get(r["id"]) or {}).get("status", "todo") != "todo"] \
            or list(w["stages"])
        for sid in ids:
            if (w["stages"].get(sid) or {}).get("status", "todo") not in ("approved", "skipped"):
                return sid
        return ""

    def _wizard_next_epic(self, w):
        for eid, e in w["epics"].items():
            if e.get("state") not in ("done", "waits"):
                return eid
        return ""

    def wizard_view(self):
        """What the state poll carries: {state, stage, busy, epic}, or None. Kept small on purpose."""
        w = self.wizard_record()
        if not w:
            return None
        busy = getattr(self, "planner_busy", None)
        return {"state": w["state"], "stage": self.wizard_stage(w), "busy": bool(busy and busy()),
                "epic": self._wizard_next_epic(w)}

    def wizard_docs(self, rows):
        """{relative path: text} of the planning documents: the draft where there is one, else the repository's."""
        paths = [p for r in rows for p in r["writes"]]
        out = {}
        for rel in dict.fromkeys(paths):
            for root in (os.path.join(self.cfg.dir, "plan"), self.repo):
                try:
                    with open(os.path.join(root, rel), encoding="utf-8") as f:
                        out[rel] = f.read()
                    break
                except OSError:
                    continue
        return out

    def wizard_plan_view(self):
        """GET /api/plan."""
        w = self.wizard_record()
        rows = self.wizard_stage_rows(w)
        docs = self.wizard_docs(rows)
        pf = _planform()
        spent = {r["reason"]: r["n"] for r in self.store.query(
            "SELECT reason, COALESCE(SUM(cost_usd),0) AS n FROM sessions WHERE role='planner' GROUP BY reason")}
        stages = [{"id": r["id"], "label": r["label"],
                   "status": (w["stages"].get(r["id"]) or {}).get("status", "todo"),
                   "open": sum(pf.progress(docs[p])["open"] for p in r["writes"] if p in docs) if pf else 0,
                   "spend": float(spent.get(f"planning: {r['id']}") or 0), "optional": bool(r["optional"]),
                   "extra": bool(r.get("extra"))} for r in rows]
        record = (w or {}).get("epics") or {}
        text = docs.get("docs/planning/epics.md")
        epics = [dict(e, **record.get(e["id"], {})) for e in pf.epics(text)] if pf and text else \
            [dict(e, id=eid) for eid, e in record.items()]
        checks = pf.check(docs, w["path"], w.get("depth") or "standard") if pf and docs else []
        ps = _planstages()
        return {"wizard": w, "depths": {p: ps.ready_depths(p) for p in ps.PATHS},
                "later": {s: bool(w and w.get("path")) and ps.later_ready(s, w["path"]) for s in ("epic", "change")},
                "stages": stages, "epics": epics, "matters": self.matters(),
                "spend": self.wizard_spend(), "limit": self.wizard_limit(), "checks": checks, "life": self.life_view(),
                "preview": self.wizard_preview(w) if w and w.get("path") and w["state"] == "planning" else None}

    # ---------------------------------------------------------------- hold-back
    def wizard_owns_next(self):
        w = self.wizard_record()
        return bool(w) and w["state"] in ACTIVE

    def wizard_needs_filter(self, cards):
        w = self.wizard_record()
        if not w or w["state"] not in HOLDING:
            return cards
        return [c for c in cards if c["kind"] not in HELD_CARDS]

    def wizard_needs(self):
        """The wizard's Needs you cards. Each has an act and a decline."""
        w = self.wizard_record()
        if not w or w["state"] not in ACTIVE or not self.cfg.trusted:
            return []

        def card(kind, key, ts, text, act, decline, **more):
            return dict({"who": "new project", "key": key, "kind": kind, "ts": ts, "text": text,
                         "act": act[0], "decline": decline[0],
                         "acts": [{"id": i, "label": label} for i, label in (act, decline)]}, **more)

        out = []
        limit = self.wizard_limit()
        if limit > 0 and self.wizard_spend() >= limit:
            out.append(card("wizard_spend", f"ws{limit:g}", w["created"], f"Planning reached its limit of ${limit:g}",
                            ("raise_limit", "Raise by half"), ("abandon", "Stop planning"), limit=limit))
        error = (w.get("launch") or {}).get("error")
        if error:
            out.append(card("wizard_launch", "wl" + str(w["launch"].get("step")), w["created"],
                            f"A launch step failed: {str(error)[:300]}", ("retry", "Try again"),
                            ("by_hand", "Do it by hand")))
        eid, due = self._due_matters(w)
        for m in due:
            asked = self.store.kv_get(MATTER_KV + str(m["id"]))
            if asked != "asked":
                continue                 # the orchestrator settles it first, and comes to you only if it cannot
            q = self.store.kv_get(f"matter_q:{m['id']}")
            out.append(card("wizard_matter", f"wm{m['id']}", m["ts"],
                            f"A matter is due before {eid} can start: {m['text'][:300]}"
                            + (f" The orchestrator could not settle it and asks: {q[:600]}" if q else ""),
                            ("done", "Done") if m["kind"] == "task" else ("assume", "Go on with the assumption"),
                            ("drop", "Does not apply"), matter=m["id"], matter_kind=m["kind"]))
            out[-1]["acts"].insert(1, {"id": "later", "label": "Remind me at the next epic"})
        return out + self.life_needs(w, card)

    def _due_matters(self, w):
        """(epic id, [matter]): the open matters due before the next epic can start, or "" and []."""
        eid = self._wizard_next_epic(w) if w["state"] == "building" else ""
        if (w["epics"].get(eid) or {}).get("state") in ("planning", "building", "stuck", "waits"):
            eid = ""                     # it has started: what was due before it is no longer a question
        if not eid and w["state"] == "building" and not self._life_going(w) and self._life_last(w):
            nxt = self._life_next(w)     # the epic after the last one: matters due at it hold it, with a card
            eid = nxt["id"] if nxt else ""
        if not eid:
            return "", []
        due = {eid} | {i for i, e in w["epics"].items() if e.get("state") == "done"}     # left open when that one started
        return eid, [m for m in self.matters() if m["due"] in due and m["state"] in ("open", "later")]

    # ---------------------------------------------------------------- the orchestrator settles matters
    def matters_tick(self):
        """From the building tick: the orchestrator settles each matter due before the next epic, one at a time,
        in its own conversation. Only a matter it cannot settle comes to you as a card, with its question."""
        w = self.wizard_record()
        if not w or w["state"] != "building" or not self.cfg.trusted or self.paused or self._draining:
            return
        if self.__dict__.get("_matter_busy"):
            return
        eid, due = self._due_matters(w)
        todo = [m for m in due if self.store.kv_get(MATTER_KV + str(m["id"])) != "asked"]   # pending: AOS stopped mid-way
        if not todo:
            return
        m = todo[0]
        self.store.kv_set(MATTER_KV + str(m["id"]), "pending")
        self._matter_busy = True
        threading.Thread(target=self._matter_consult, args=(m, eid), daemon=True, name="matter-consult").start()

    def _matter_consult(self, m, eid):
        from . import providers
        from .engine import RESEND_REPLY, _SignedOut
        key = MATTER_KV + str(m["id"])
        try:
            data, sid = {}, None
            with self.orch_session() as home:
                home.orch_busy = f"a matter due before {eid}"
                try:
                    text = MATTER_CONSULT.format(at=eid, kind=m["kind"], text=m["text"][:2000],
                                                 blocking=", it holds the epic" if m["blocking"] else "")
                    self.log("orchestrator", f"settling a matter due before {eid}: {m['text'][:120]}")
                    r = home._orch_call("consult", lambda resumed, seen: (text, None),
                                        f"matter {m['id']} due before {eid}",
                                        max_turns=home.cfg["orchestrator"].get("max_turns", 15), log_name="consult",
                                        about=self, resend_text=RESEND_REPLY)
                    sid = r["sid"]
                    if r["killed"]:
                        raise RuntimeError("the consult was stopped")
                    data = providers.extract_json(r["result"] or "") or providers.extract_json(r["out"]) or {}
                    home.store.update("sessions", sid, status="done" if r["code"] == 0 else "failed", ended=time.time(),
                                      exit_code=r["code"], summary=f"{data.get('action', '')}: {data.get('reason', '')}"[:3000])
                finally:
                    home.orch_busy = ""
            self._matter_apply(m, eid, data)
        except _SignedOut:
            self.store.kv_set(key, "")           # asked again once it is signed in
        except Exception as e:                   # noqa: BLE001
            self.log("error", f"the matter due before {eid}: {e}"[:300])
            self.store.kv_set(key, "asked")      # it comes to you
        finally:
            self._matter_busy = False

    def _matter_apply(self, m, eid, data):
        action, reason = str(data.get("action", "")).strip(), " ".join(str(data.get("reason", "")).split())[:300]
        key = MATTER_KV + str(m["id"])
        if not self.store.get("plan_matters", m["id"]):
            return
        if action in ("done", "assume", "drop"):
            self.matter_set(m["id"], {"done": "done", "assume": "assumed", "drop": "dropped"}[action])
            said = {"done": "is done", "assume": "goes on as an assumption", "drop": "does not apply"}[action]
        elif action == "later":
            said = f"waits until {self.matter_later(m['id'])}"
            self.store.kv_set(key, "")           # asked again when it is due again
        else:
            q = " ".join(str(data.get("question", "")).split())[:1200]
            if q:
                self.store.kv_set(f"matter_q:{m['id']}", q)
            self.store.kv_set(key, "asked")
            self.log("orchestrator", f"the matter due before {eid} is left to you: {q or reason or 'no answer'}"[:400])
            return
        if action != "later":
            self.store.kv_set(key, "asked")
        self.log("orchestrator", f"matter settled: \"{m['text'][:100]}\" {said}" + (f" ({reason})" if reason else ""))

    # ---------------------------------------------------------------- ticks
    def wizard_tick(self):
        """From the scheduler loop, every 10 s. The work of a state is its _wizard_tick_<state> method, added by
        the packages that have any; each must be safe to run twice."""
        from . import pictures
        pictures.tick(self)                     # waiting or interrupted picture jobs, wizard or not
        self.vgac_lock_tick()                   # a locked look not yet in VGAC, wizard or not
        w = self.wizard_record()
        if not w or w["state"] not in ACTIVE:
            return
        step = getattr(self, "_wizard_tick_" + w["state"], None)
        if step:
            step(w)

    # ---------------------------------------------------------------- register
    def matter_add(self, kind, text, **fields):
        """Add a matter (assumption, risk, task or decision); returns its id."""
        if kind not in MATTER_KINDS:
            raise ValueError("a matter is an assumption, risk, task or decision")
        text = " ".join(str(text or "").split())[:2000]
        if not text:
            raise ValueError("a matter needs its text")
        bad = set(fields) - set(MATTER_FIELDS)
        if bad or fields.get("state", "open") not in MATTER_STATES:
            raise ValueError("unknown matter field or state")
        row = dict({"topic": "", "by": "user", "owner": "you", "due": "", "blocking": 0, "state": "open",
                    "stage": "", "check": ""}, **fields)
        row["blocking"] = 1 if row["blocking"] else 0
        row['"check"'] = row.pop("check")          # a word SQL keeps for itself
        return self.store.insert("plan_matters", kind=kind, text=text, ts=time.time(), **row)

    def matter_set(self, id, state):
        if state not in MATTER_STATES:
            raise ValueError(f"unknown matter state {state}")
        if not self.store.get("plan_matters", id):
            raise ValueError(f"there is no matter {id}")
        self.store.update("plan_matters", id, state=state)

    def matters(self, due=None):
        """All matters, oldest first; with due, those of that due point."""
        if due is None:
            return self.store.query("SELECT * FROM plan_matters ORDER BY id")
        return self.store.query("SELECT * FROM plan_matters WHERE due=? ORDER BY id", (due,))

    def matter_files(self):
        """The two documents code writes from the register: {relative path: text}."""
        rows = self.matters()

        def lines(keep):
            return "".join(f"- {m['text']}" + (f" (due {m['due']})" if m["due"] and m["state"] != "assumed" else "")
                           + "\n" for m in rows if keep(m)) or "- None.\n"

        return {
            "docs/planning/decisions.md":
                f"# Decisions\n\n{_HEAD}\n## Decided\n\n"
                + lines(lambda m: m["kind"] == "decision" and m["state"] not in ("dropped", "assumed"))
                + "\n## Assumed\n\n" + lines(lambda m: m["state"] == "assumed"),
            "docs/planning/open-matters.md":
                f"# Open matters\n\n{_HEAD}\n## Open\n\n"
                + lines(lambda m: m["kind"] != "decision" and m["state"] == "open")
                + "\n## Later\n\n" + lines(lambda m: m["state"] == "later"),
        }
