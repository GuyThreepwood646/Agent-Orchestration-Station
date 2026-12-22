"""The stage runner of the New project wizard (PlannerMixin): one process per message, one conversation per
stage, drafts in <repo>/.aos/plan until the user approves them.

A planner session writes only documents in its home (aos/guard.py, PLAN_ROLES) and runs no commands. What a
turn leaves is in the drafts, the table plan_turns, the register and the stage's entry in the wizard record:
  {status, provider, model, conv, context, last, turns, hashes,
   turn: {sid, row, text}      a turn is running; still there at start-up means AOS stopped during it
   failed: {reason, text}      the message goes back to the text box
   capped, note, approving: {keep, why}}
The record changes only through wizard_update."""
import hashlib
import json
import os
import re
import shutil
import threading
import time
import traceback

from . import git_ops, planform, planstages, providers

PENDING = "wizard:pending"                      # kv: {stage, text, why}, a message waiting for its provider
CARD_LIMIT, COACH_LIMIT, BASICS_LIMIT = 1200, 2500, 2000
MESSAGE_LIMIT, MESSAGE_HEAD = 8000, 1000        # a longer message goes to inputs/, with its start pasted
IDEA_HEAD = 900
FILES_MAX, FILE_LIMIT = 20, 2_000_000
CACHE_SECONDS, CACHE_TOKENS = 3600, 60_000      # past both, a fresh conversation costs less than the old one
ERRORS_SENT = 5
DOC_KINDS = {planstages.PRODUCT: "product", planstages.UX: "experience", planstages.UI_GUIDE: "look",
             planstages.ARCHITECTURE: "architecture", "docs/planning/decisions.md": "decisions"}
PASSING = ("failed", "capped", "note", "approving")      # what the next step of a stage clears


class _Wait(Exception):
    """The approval cannot land now; its text says why."""


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load(root, rel):
    """A document's text with plain line ends, or None."""
    try:
        with open(os.path.join(root, *rel.split("/")), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _store(root, rel, text):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _warn(text):
    return {"level": "warn", "doc": "", "where": "", "text": text}


def _same(a, b):
    return " ".join(a.split()).lower() == " ".join(b.split()).lower()


class PlannerMixin:
    def _planner_init(self):
        self._planner_lock = threading.Lock()   # one turn or approval at a time in this project
        self._planner_now = None                # {stage, sid, partial, stop} while a turn runs

    # ---------------------------------------------------------------- where things are
    @property
    def plan_home(self):
        return os.path.join(self.cfg.dir, "plan")

    def planner_busy(self):
        return self._planner_lock.locked()

    def planner_spend(self):
        return self.wizard_spend()

    def _planner_row(self, w, stage):
        """The stage's row for this project. Raises when the project's path and depth have no such stage."""
        rows = {r["id"]: r for r in self.wizard_stage_rows(w)}
        if stage in rows:
            return rows[stage]
        row = planstages.STAGES.get(stage) if rows else None
        if row and row.get("after_launch"):
            p = w["path"]
            return dict(row, id=stage, writes=row["writes"][p], reads=row["reads"][p], refs=row["refs"][p])
        raise ValueError(f"this plan has no stage {stage!r}" if rows else "answer the Basics questions first")

    def _planner_open(self, w, row):
        """Refuse a change to a stage the project is not at."""
        want = "building" if row.get("after_launch") else "planning"
        if w["state"] != want:
            raise ValueError(f"the project is {w['state']}; this stage is open only while it is {want}")

    def _planner_model(self, row):
        """(provider name, provider, model, effort) for a stage: the user's choice, else the table's default."""
        from .engine import hook_kind
        own = self.cfg["planning"]["stages"].get(row["id"])
        own = own if isinstance(own, dict) else {}
        pname = own.get("provider") or "claude"
        prov = self.cfg["providers"].get(pname)
        if not prov:
            raise ValueError(f"the planning provider '{pname}' is not configured; choose one for this stage in Settings")
        model = own.get("model") or (row["default"] if pname == "claude" else "")
        if not model:
            raise ValueError(f"choose a {pname} model for the stage {row['label']} in Settings")
        if not prov.get("resume_args"):
            raise ValueError(f"{pname} cannot go on with a conversation, which planning needs; choose another provider")
        if prov.get("kind") != "agent" or not hook_kind(prov) or not self.cfg["guard"]["enabled"]:
            raise ValueError("planning needs AOS's guard, which keeps the planner to its own folder: turn the guard "
                             "on, and choose a provider it works with")
        miss = providers.cli_missing(prov)
        if miss:
            raise ValueError(f"{pname} is not installed ('{miss}' is not on PATH)")
        return pname, prov, model, own.get("effort") or row["effort"]

    def _planner_waiting(self):
        return json.loads(self.store.kv_get(PENDING) or "null")

    # ---------------------------------------------------------------- sending
    def planner_send(self, stage, text, files=()):
        """Send the user's message to a stage's coach. Returns the session id, or 0 when the provider cannot
        serve now and the message waits. ValueError when it cannot start."""
        self._need_trust()
        text = str(text or "").strip()
        files = [f for f in files or () if isinstance(f, dict)]
        if not text and not files:
            raise ValueError("type a message first")
        with self._critical():
            self._need_open()
            if not self._planner_lock.acquire(blocking=False):
                raise ValueError("the coach is still working; wait for it, or stop it")
            started = False
            try:
                w = self.wizard_record()
                if not w:
                    raise ValueError("this project was not made with New project")
                row = self._planner_row(w, stage)
                self._planner_may_talk(w, row)
                pname, prov, model, effort = self._planner_model(row)
                planstages.instructions(stage, w["path"], w["depth"], w["topics"])    # raises when it has none yet
                waiting = self._planner_waiting()
                if waiting and waiting["stage"] != stage:
                    raise ValueError(f"a message for {waiting['stage']} is still waiting for its provider")
                text = self._planner_inputs(text, files)
                if waiting and waiting["text"] != text:
                    text = waiting["text"] + "\n\n" + text
                why = self.auth_blocked(pname)
                if why:
                    self._planner_hold(stage, text, why)
                    return 0
                sid = self._planner_begin(w, row, text, pname, prov, model, effort)
                started = True
                return sid
            finally:
                if not started:
                    self._planner_lock.release()

    def _planner_may_talk(self, w, row):
        self._planner_open(w, row)
        status = lambda s: (w["stages"].get(s) or {}).get("status", "todo")  # noqa: E731
        if status(row["id"]) in ("approved", "skipped"):
            raise ValueError(f"{row['label']} is {status(row['id'])}; reopen it first")
        for r in self.wizard_stage_rows(w):
            if r["id"] in row["needs"] and status(r["id"]) not in ("approved", "skipped"):
                raise ValueError(f"approve {r['label']} first")
        limit = self.wizard_limit()
        if limit > 0 and self.wizard_spend() >= limit:
            raise ValueError(f"planning reached its limit of ${limit:g}; raise it from Needs you to go on")

    def _planner_begin(self, w, row, text, pname, prov, model, effort):
        """Write down that the turn runs, then start its thread, which gives the lock back."""
        stage, now = row["id"], time.time()
        st = w["stages"].get(stage) or {}
        conv = st.get("conv") if (st.get("provider"), st.get("model")) == (pname, model) else None
        if conv and now - (st.get("last") or 0) > CACHE_SECONDS and (st.get("context") or 0) > CACHE_TOKENS:
            conv = None
        last = self.store.query("SELECT who, text FROM plan_turns WHERE stage=? ORDER BY id DESC LIMIT 2", (stage,))
        t = {"stage": stage, "row": row, "text": text, "pname": pname, "prov": prov, "model": model, "effort": effort,
             "conv": conv, "last": last[::-1]}
        t["sid"] = self._planner_session(t)
        t["turn"] = self.store.insert("plan_turns", stage=stage, who="you", text=text, session_id=t["sid"], ts=now)

        def begin(w):
            s = w["stages"].setdefault(stage, {})
            for k in PASSING:
                s.pop(k, None)
            s.update(status="open", provider=pname, model=model, conv=conv,
                     turn={"sid": t["sid"], "row": t["turn"], "text": text})
        self.wizard_update(begin)
        self.store.kv_del(PENDING)
        self._planner_now = {"stage": stage, "sid": t["sid"], "partial": "", "stop": False}
        try:
            threading.Thread(target=self._planner_thread, args=(t,), daemon=True, name="planner").start()
        except BaseException:
            self._planner_now = None
            self.store.update("sessions", t["sid"], status="failed", ended=time.time())
            self._planner_failed(t, "AOS could not start the turn.")
            raise
        return t["sid"]

    def _planner_session(self, t):
        return self.store.insert("sessions", role="planner", provider=t["pname"], model=t["model"], status="starting",
                                 worktree=self.plan_home, started=time.time(), conversation_id=t["conv"],
                                 reason=f"planning: {t['stage']}",
                                 effort=t["effort"] if providers.effort_args(t["prov"]) else None)

    def _planner_inputs(self, text, files):
        """Put attached files and an over-long message in the home's inputs/. Returns the message to send."""
        if len(files) > FILES_MAX or any(len(str(f.get("text") or "")) > FILE_LIMIT for f in files):
            raise ValueError(f"at most {FILES_MAX} files of {FILE_LIMIT:,} characters each")

        def put(name, body):
            name = re.sub(r"[^\w.-]+", "-", os.path.basename(str(name or "").replace("\\", "/"))).strip(".-") or "note"
            root, ext = os.path.splitext(name[-80:])
            root, ext, n = "in-" + root, ext or ".md", 1          # the prefix keeps clear of names like CON
            rel = f"inputs/{root}{ext}"
            while os.path.exists(os.path.join(self.plan_home, rel)):
                n += 1
                rel = f"inputs/{root}-{n}{ext}"
            _store(self.plan_home, rel, body)
            return rel

        added = [put(f.get("name"), str(f.get("text") or "")) for f in files]
        if len(text) > MESSAGE_LIMIT:
            rel = put("message.md", text)
            text = text[:MESSAGE_HEAD].rstrip() + f"\n... (cut here; read the whole message in {rel})"
        if added:
            text = (text + "\n\nAttached files: " + ", ".join(added)).strip()
        return text

    def planner_stop(self):
        """Stop the running turn, or take back a message that waits for its provider."""
        now = self._planner_now
        if now:
            now["stop"] = True
            self.kill_session(now["sid"])
            return True
        waiting = self._planner_waiting()
        if waiting:
            self._planner_give_back(waiting, "You stopped it.")
        return bool(waiting)

    def _planner_give_back(self, waiting, reason):
        self.wizard_update(lambda w: w["stages"].setdefault(waiting["stage"], {"status": "open"}).update(
            failed={"reason": reason, "text": waiting["text"]}))
        self.store.kv_del(PENDING)

    # ---------------------------------------------------------------- one turn, on its own thread
    def _planner_thread(self, t):
        try:
            self._planner_turn(t)
        except Exception as e:
            self.log("error", "planner: " + traceback.format_exc(limit=3))
            if self.store.get("sessions", t["sid"])["status"] in ("starting", "running"):
                self.store.update("sessions", t["sid"], status="failed", ended=time.time(), summary=str(e)[:2000])
            if not (self._closed or self._handover):       # else the next start finds the turn and gives it back
                self._planner_failed(t, str(e)[:300] or "The turn failed.")
        finally:
            shutil.rmtree(os.path.join(self.plan_home, "tmp"), ignore_errors=True)
            self._planner_now = None
            self._planner_lock.release()

    def _planner_turn(self, t):
        self._planner_prepare(self.wizard_record(), t["row"])
        while True:
            code, out = self._planner_call(t)
            sid, stage, pname = t["sid"], t["stage"], t["pname"]
            result, conv = providers.parse_output(out.partition("\n\n")[2])      # without the command line on top
            if conv:                     # before the cost is recorded: the next run of it takes this one's off
                self.store.update("sessions", sid, conversation_id=conv)
            end = {"ended": time.time(), "exit_code": code}
            if self._planner_now["stop"] or sid in self.killed:
                late = sid in self.timed_out
                self.timed_out.discard(sid)
                self._record_usage(sid, out)
                self.store.update("sessions", sid, status="killed", **end)
                if self._closed or self._handover:
                    return
                minutes = self.cfg["planning"]["turn_timeout_minutes"]
                self._planner_failed(t, f"It ran past its limit of {minutes:g} minutes." if late else "You stopped it.")
                return
            if self._auth_after(sid, pname, out) or self._fault_after(sid, pname, out, f"planner:{stage}"):
                self.store.update("sessions", sid, exit_code=code)
                self._planner_hold(stage, t["text"], self.auth_blocked(pname) or f"{pname} cannot serve now", t["turn"])
                return
            self._record_usage(sid, out)
            capped = providers.hit_turn_cap(out)
            if not (t["conv"] and code != 0 and not capped and providers.conversation_lost(out)):
                break
            self.store.update("sessions", sid, status="failed", **end,
                              summary="The conversation was not found; asked again in a fresh one.")
            self.log("planner", f"{stage}: its conversation was not found; starting a fresh one")
            t["conv"] = None
            t["sid"] = self._planner_now["sid"] = self._planner_session(t)
            self.wizard_update(lambda w: w["stages"][stage].update(
                conv=None, turn={"sid": t["sid"], "row": t["turn"], "text": t["text"]}))
        if capped:
            said = providers.stream_reply(out)
            result = (said + "\n\n" if said else "") + "I reached the step limit of one turn. The draft so far is kept."
        elif code != 0 or not (result or "").strip() or providers.api_error(out):
            why = (result or "").strip() or next(
                (x.strip() for x in reversed(providers.strip_terminal_codes(out).splitlines())
                 if x.strip() and not x.lstrip().startswith(("{", "$ ", "(cwd"))), "it gave no answer")
            self.store.update("sessions", sid, status="failed", summary=why[:2000], **end)
            self._planner_failed(t, f"The turn failed (exit {code}): {why[:300]}", conv)
            return
        with self._critical():
            self._planner_done(t, result, conv or t["conv"], out, capped)
            self.store.update("sessions", sid, status="done", summary=result[:2000], **end)

    def _planner_call(self, t):
        """Run the CLI once. Returns (exit code, output)."""
        sid, prov, home, pl = t["sid"], t["prov"], self.plan_home, self.cfg["planning"]
        first = self._planner_first(t)
        _store(home, f"stage-{t['stage']}.md", first)            # what the guard names after a summary
        if t["conv"]:
            text = self._planner_errors(t) + t["text"]
        else:
            text = first + self._planner_so_far(t["last"]) + "\n\n## The user's message\n" + t["text"]
        _store(home, f"brief-{sid}.md", text)                    # for a CLI that reads its request from a file
        brief = os.path.join(home, f"brief-{sid}.md")
        web = bool(pl["web"])
        self._guard_session(sid, "planner", home, self._role_card("planner"), more={
            "brief": os.path.join(home, f"stage-{t['stage']}.md"), "web": web,
            "read": [planstages.BUNDLE] + [os.path.join(self.cfg.dir, d)
                                           for d in ("reports", "records", "evidence", "roles")]})
        before = self._checkout_snapshot()
        log_path = os.path.join(self.logs, f"planner-{sid}.log")
        self.store.update("sessions", sid, log_path=log_path)
        tmp = os.path.join(home, "tmp")
        os.makedirs(tmp, exist_ok=True)
        cmd = providers.planner_command(prov, t["model"], brief, conv=t["conv"], effort=t["effort"],
                                        max_turns=pl["max_turns"], web=web)
        cmd = providers.inline_prompt(prov, cmd, text)
        cmd = self._lean(cmd, prov, sid, providers.planner_tools(web), skills_off=True)

        def show(out):
            self._planner_now["partial"] = providers.stream_reply(out).split("```aos")[0].rstrip()

        try:
            if self._planner_now["stop"]:
                return 1, ""
            proc = self._spawn(sid, cmd, home, log_path, text if prov.get("prompt_via") == "stdin" else None, None, prov,
                               extra_env={"TEMP": tmp, "TMP": tmp, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}, prompt=text)
            if self._planner_now["stop"]:        # Stop came before there was a process to stop
                self.kill_session(sid)
            code = self._wait_watching(proc, log_path, show)
            self._sweep_leftovers(sid)
        finally:
            self.procs.pop(sid, None)
            self._guard_cleanup(sid, home)
            os.remove(brief)
        self._check_checkout(before, sid)
        with open(log_path, encoding="utf-8", errors="replace") as f:
            return code, f.read()

    # ---------------------------------------------------------------- what a turn is told
    def _planner_first(self, t):
        """The start of a conversation, what changes least first so the CLI's cache can share it."""
        w, row, cut = self.wizard_record(), t["row"], planstages._cut
        coach = os.path.join(planstages.BUNDLE, "coach.md")
        basics = self._planner_basics(w)
        _store(self.plan_home, "basics.md", basics + "\n")
        reads = [d for d in row["reads"] if d not in row["writes"] and _load(self.plan_home, d) is not None]
        inputs = os.path.join(self.plan_home, "inputs")
        notes = [f"inputs/{n}" for n in sorted(os.listdir(inputs))] if os.path.isdir(inputs) else []
        files = [f"Your working folder is {self.plan_home}. A path below is in it unless it is a full one.",
                 "Write, by editing the draft that is there: " + (", ".join(row["writes"]) or "the document that changes")]
        if reads:
            files.append("Read first: " + ", ".join(reads))
        refs = self._planner_refs(row, w)
        if refs:
            files.append("Guides, to read when their subject comes up; where one differs from this text, this text "
                         "wins: " + ", ".join(refs))
        if notes:
            files.append("The user's notes: " + ", ".join(notes[-FILES_MAX:]) + ". Say first what they settle, as "
                         "\"decided\" entries to confirm, and do not ask that again.")
        return "\n\n".join([
            cut(self._role_card("planner"), CARD_LIMIT, os.path.join(self.cfg.dir, "roles", "planner.md")),
            cut(_load(planstages.BUNDLE, "coach.md").strip(), COACH_LIMIT, coach),
            planstages.instructions(row["id"], w["path"], w["depth"], w["topics"]),
            cut(basics, BASICS_LIMIT, "basics.md"),
            "## Files\n" + "\n".join(f"- {f}" for f in files)])

    def _planner_basics(self, w):
        out = ["## The project", f"Name: {w['name']}"]
        for label, value in (("Kind", w["kind"] or w["path"]), ("Depth", w["depth"]), ("Genre", w["genre"]),
                             ("Unity version", w["unity"]), ("Installed on this machine, so plan for these versions",
                                                           self.wizard_machine(w["path"])), ("Means", w["means"]), ("Why", w["why"])):
            if value:
                out.append(f"{label}: {value}")
        idea = w["idea"].strip()
        out.append("Idea: " + (idea if len(idea) <= IDEA_HEAD else
                               idea[:IDEA_HEAD] + " ... (the whole idea is at the end of basics.md)"))
        rows = [m for m in self.matters() if m["state"] != "dropped"]
        settled = [m for m in rows if m["kind"] == "decision"]
        if settled:
            out += ["", "## Decided so far"] + [f"- {m['topic'] + ': ' if m['topic'] else ''}{m['text']}"
                                                + (" (assumed)" if m["state"] == "assumed" else "") for m in settled]
        still = [m for m in rows if m["kind"] != "decision" and m["state"] == "open"]
        if still:
            out += ["", "## Open matters"] + [f"- {m['kind']}: {m['text']}" for m in still]
        if len(idea) > IDEA_HEAD:
            out += ["", "## The whole idea", idea]
        return "\n".join(out)

    def _planner_refs(self, row, w):
        """The stage's guides as full paths. A genre is free text: the guide it names, else the list of them."""
        out = []
        for ref in row["refs"]:
            if "{genre}" in ref:
                slug = re.sub(r"[^a-z0-9]+", "-", w["genre"].lower()).strip("-")
                ref = ref.format(genre=slug)
                if not os.path.isfile(os.path.join(planstages.BUNDLE, "refs", *ref.split("/"))):
                    ref = "gds/game-types.csv"
            path = os.path.join(planstages.BUNDLE, "refs", *ref.split("/"))
            if os.path.isfile(path):
                out.append(path)
        return out

    @staticmethod
    def _planner_so_far(last):
        """What a fresh conversation is told of the one before it."""
        if not last:
            return ""
        who = {"you": "The user", "coach": "You", "critic": "The critic"}
        return ("\n\n## Where this stage stands\nThis goes on from an earlier conversation. The drafts hold what was "
                "settled: read them, and do not start over. The last exchange:\n"
                + "\n".join(f"\n{who.get(m['who'], m['who'])}: {m['text'][:2000]}" for m in last))

    def _planner_errors(self, t):
        """The code checks' errors still open, for the start of a later turn."""
        if t["text"].startswith("Fix these:"):           # the screen's button lists them already
            return ""
        bad = [c for c in self._planner_checks(self.wizard_record(), t["row"]) if c["level"] == "error"]
        lines = [f"- {c['doc']}{', ' + c['where'] if c['where'] else ''}: {c['text']}\n" for c in bad[:ERRORS_SENT]]
        return "AOS's checks found this in the draft; put it right:\n" + "".join(lines) + "\n" if lines else ""

    # ---------------------------------------------------------------- how a turn ends
    def _planner_done(self, t, result, conv, out, capped):
        reply = planform.parse_reply(result)
        tail = {k: reply[k] for k in ("ask", "decided", "matters", "done", "ok")}
        s = self.store.get("sessions", t["sid"])
        context = providers.last_context(out) or sum(s.get(k) or 0 for k in ("tok_in", "tok_cache_read",
                                                                             "tok_cache_write"))

        def done(w):
            st = w["stages"][t["stage"]]
            st.pop("turn", None)
            st.update(conv=conv, context=context, last=time.time(), turns=(st.get("turns") or 0) + 1)
            if capped:
                st["capped"] = True
            self.store.insert("plan_turns", stage=t["stage"], who="coach", text=reply["message"] or "(no message)",
                              tail=json.dumps(tail), session_id=t["sid"], ts=time.time())
        self.wizard_update(done)
        if not reply["ok"] and not capped:
            self.log("planner", f"{t['stage']}: the reply of s{t['sid']} had no readable block; shown as plain text")
        self._planner_register(t["stage"], reply)

    def _planner_register(self, stage, reply):
        """File what the reply settled. A decision on a topic replaces this stage's earlier one on it."""
        rows = [m for m in self.matters() if m["stage"] == stage and m["state"] != "dropped"]
        for d in reply["decided"]:
            state = "done" if d["by"] == "user" else "assumed"
            old = [m for m in rows if m["kind"] == "decision" and
                   (_same(m["text"], d["text"]) or d["topic"] and _same(m["topic"], d["topic"]))]
            if any(_same(m["text"], d["text"]) and m["state"] == state for m in old):
                continue
            for m in old:
                self.matter_set(m["id"], "dropped")
            self.matter_add("decision", d["text"], topic=d["topic"][:80], by=d["by"], stage=stage, state=state)
        for m in reply["matters"]:
            if not any(_same(r["text"], m["text"]) for r in rows):
                self.matter_add(m["kind"], m["text"], by="coach", due=m["due"][:40], blocking=m["blocking"], stage=stage)

    def _planner_failed(self, t, reason, conv=None):
        """Drafts stay; the message goes back to the text box with the reason."""
        def failed(w):
            st = w["stages"][t["stage"]]
            st.pop("turn", None)
            st["failed"] = {"reason": reason, "text": t["text"]}
            if conv:
                st["conv"] = conv
        self.wizard_update(failed)
        self._planner_unsay(t["turn"])
        self.log("planner", f"{t['stage']}: {reason}")

    def _planner_hold(self, stage, text, why, turn=None):
        """Keep the message until its provider can serve; the tick sends it."""
        self.store.kv_set(PENDING, json.dumps({"stage": stage, "text": text, "why": why}))

        def hold(w):
            st = w["stages"].setdefault(stage, {"status": "open"})
            for k in ("turn", "failed"):
                st.pop(k, None)
        self.wizard_update(hold)
        if turn:
            self._planner_unsay(turn)
        self.log("planner", f"{stage}: the message waits: {why}")

    def _planner_unsay(self, turn):
        """Take back a message that was not answered: it is shown again when it is sent again."""
        with self.store.lock:
            self.store.db.execute("DELETE FROM plan_turns WHERE id=?", (turn,))
            self.store.db.commit()

    def _planner_recover(self):
        """At start-up: a turn AOS stopped in the middle of. Its process is gone (see _recover)."""
        for stage, st in ((self.wizard_record() or {}).get("stages") or {}).items():
            turn = st.get("turn")
            if not turn:
                continue
            if self.store.query("SELECT id FROM plan_turns WHERE session_id=? AND who='coach'", (turn["sid"],)):
                self.wizard_update(lambda w, s=stage: w["stages"][s].pop("turn"))      # answered; only the mark was left
            else:
                self._planner_failed({"stage": stage, "text": turn["text"], "turn": turn["row"]},
                                     "AOS restarted while the coach was answering.")

    # ---------------------------------------------------------------- what waits
    def planner_tick(self):
        """Send the message that waited for its provider, or land an approval that waited for the checkout."""
        if self._draining or self.planner_busy():
            return
        waiting = self._planner_waiting()
        if waiting:
            self._planner_resend(waiting)
            return
        for stage, st in self.wizard_record()["stages"].items():
            if st.get("approving"):
                self._planner_land_again(stage, st["approving"]["keep"])
                return

    def _planner_resend(self, waiting):
        try:
            row = self._planner_row(self.wizard_record(), waiting["stage"])
            if not self.auth_blocked(self._planner_model(row)[0]):
                self.planner_send(waiting["stage"], waiting["text"])
        except ValueError as e:
            if not self.planner_busy():             # busy: the user sent something in this moment
                self._planner_give_back(waiting, str(e))

    def _planner_land_again(self, stage, keep):
        try:
            r = self.planner_approve(stage, keep)
            if r["ok"] or r.get("waiting"):
                return
            why = "you changed a file since" if r.get("conflict") else "the checks found errors"
        except (ValueError, OSError, git_ops.GitError) as e:
            if self.planner_busy():
                return
            why = str(e)

        def stop(w):
            st = w["stages"][stage]
            st.pop("approving", None)
            st["note"] = f"The approval that waited did not go through: {why}. Press Approve again."
        self.wizard_update(stop)

    def _wizard_tick_planning(self, w):
        self.planner_tick()

    # ---------------------------------------------------------------- documents
    def _planner_hashes(self, w):
        """{path: hash} of every document as last approved, whichever stage approved it."""
        return {p: h for st in w["stages"].values() for p, h in (st.get("hashes") or {}).items()}

    def _planner_prepare(self, w, row):
        """Bring the home up to date: approved documents in (a newer draft is left alone), and a template where
        a document this stage writes does not exist yet."""
        home, known, fresh = self.plan_home, self._planner_hashes(w), {}
        os.makedirs(home, exist_ok=True)
        for rel in dict.fromkeys(tuple(row["reads"]) + tuple(row["writes"])):
            mine, draft = _load(self.repo, rel), _load(home, rel)
            if mine is not None and mine != draft and (draft is None or _hash(draft) == known.get(rel)):
                _store(home, rel, mine)
                if rel in known:                    # the user's own edit of an approved document is what holds now
                    _store(os.path.join(home, "approved"), rel, mine)
                    fresh[rel] = _hash(mine)
            elif mine is None and draft is None and rel in row["writes"]:
                text = planstages.template_text(rel, w["path"], w["depth"])
                if text:
                    _store(home, rel, text.replace("<Name>", w["name"] or "The project"))
        if fresh:
            def note(w):
                for st in w["stages"].values():
                    for rel in set(fresh) & set(st.get("hashes") or {}):
                        st["hashes"][rel] = fresh[rel]
            self.wizard_update(note)

    def _planner_docs(self):
        """{path: text} of every planning document: the draft, else the repository's."""
        out = {}
        for rel in planstages.TEMPLATES:
            text = _load(self.plan_home, rel)
            text = _load(self.repo, rel) if text is None else text
            if text is not None:
                out[rel] = text
        return out

    def _planner_approved(self):
        """{path: text} of the documents as last approved."""
        found = {rel: _load(os.path.join(self.plan_home, "approved"), rel) for rel in planstages.TEMPLATES}
        return {rel: text for rel, text in found.items() if text is not None}

    def _planner_checks(self, w, row, docs=None):
        """planform's checks for the stage, without what only says that a section is not written yet."""
        docs = self._planner_docs() if docs is None else docs
        if row["writes"] and not any(d in docs for d in row["writes"]):
            return []
        out = []
        for c in planform.check(docs, w["path"], w["depth"], row["id"], self._planner_approved()):
            parts = planform.progress(docs.get(c["doc"]))["sections"]
            written = [s["name"] for s in parts if not s["open"]]
            if len(written) == len(parts) or c["where"] and any(
                    n == c["where"] or n.startswith(c["where"] + " ") for n in written):
                out.append(c)
        return out

    def planner_view(self, stage):
        """GET /api/plan/stage."""
        w = self.wizard_record()
        if not w:
            raise ValueError("this project was not made with New project")
        row, st = self._planner_row(w, stage), w["stages"].get(stage) or {}
        docs, approved = self._planner_docs(), self._planner_approved()
        turns = [{"who": m["who"], "text": m["text"], "ts": m["ts"],
                  "ask": json.loads(m["tail"]).get("ask") if m["tail"] else None}
                 for m in self.store.query("SELECT * FROM plan_turns WHERE stage=? ORDER BY id", (stage,))]
        checks = self._planner_checks(w, row, docs) if turns else []
        if st.get("note"):
            checks.insert(0, _warn(st["note"]))
        elif st.get("approving"):
            checks.insert(0, _warn(f"Approved, but not committed yet: {st['approving']['why']}. AOS tries again by itself."))
        now, waiting = self._planner_now, self._planner_waiting()
        return {"id": stage, "status": st.get("status", "todo"), "optional": bool(row["optional"]), "turns": turns,
                "live": now["partial"] if now and now["stage"] == stage else None,
                "docs": [{"path": d, "text": docs[d], "approved": approved.get(d),
                          "sections": planform.progress(docs[d])["sections"]} for d in row["writes"] if d in docs],
                "checks": checks, "failed": st.get("failed"), "capped": bool(st.get("capped")),
                "pending": {"text": waiting["text"], "why": waiting["why"]}
                if waiting and waiting["stage"] == stage else None}

    # ---------------------------------------------------------------- approve, skip, reopen
    def planner_approve(self, stage, keep=""):
        """Check the stage's drafts, copy them into the repository and commit them, alone. keep ("draft" or
        "mine") answers which text wins where the user edited a document since it was last approved."""
        self._need_trust()
        if keep not in ("", "draft", "mine"):
            raise ValueError("keep must be draft or mine")
        with self._critical():
            self._need_open()
            if not self._planner_lock.acquire(blocking=False):
                raise ValueError("the coach is still working; wait for it, or stop it")
            try:
                return self._planner_approve(stage, keep)
            finally:
                self._planner_lock.release()

    def _planner_approve(self, stage, keep):
        w = self.wizard_record()
        row = self._planner_row(w, stage)
        if w["state"] not in ("planning", "building"):
            raise ValueError(f"the project is {w['state']}; nothing can be approved now")
        if (self._planner_waiting() or {}).get("stage") == stage:
            raise ValueError("a message for this stage is still waiting for its provider")
        known, home = self._planner_hashes(w), self.plan_home
        done, lost = os.path.join(home, "approved"), os.path.join(home, "replaced", time.strftime("%Y%m%d-%H%M%S"))
        texts = {d: _load(home, d) for d in row["writes"] or (known if stage == "change" else ())}
        texts = {d: t for d, t in texts.items() if t is not None}
        mine = {d: _load(self.repo, d) for d in texts}
        clash = [d for d in texts if mine[d] is not None and mine[d] != texts[d] and _hash(mine[d]) != known.get(d)]
        if clash and not keep:
            return {"ok": False, "problems": [], "warnings": [], "conflict": True}
        final = {**texts, **({d: mine[d] for d in clash} if keep == "mine" else {})}
        found = planform.check({**self._planner_docs(), **final}, w["path"], w["depth"], stage, self._planner_approved())
        warnings = [c for c in found if c["level"] != "error"]
        if len(warnings) < len(found):
            return {"ok": False, "problems": [c for c in found if c["level"] == "error"], "warnings": warnings}
        register = self.matter_files()
        try:
            for d in clash:                          # the text that loses is kept, out of the way
                _store(lost, d, texts[d] if keep == "mine" else mine[d])
            for d in register:
                now = _load(self.repo, d)
                if now not in (None, register[d], _load(done, d)):
                    _store(lost, d, now)
            commit = self._planner_land(row, {**final, **register})
        except _Wait as e:
            why = str(e)
            shutil.rmtree(lost, ignore_errors=True)
            self.wizard_update(lambda w: w["stages"].setdefault(stage, {"status": "open"}).update(
                approving={"keep": keep, "why": why}))
            return {"ok": False, "problems": [], "waiting": why,
                    "warnings": [_warn(f"Not committed yet: {why}. AOS tries again by itself.")]}
        for d, text in {**final, **register}.items():
            _store(done, d, text)
            if d in final:
                _store(home, d, text)

        def approved(w):
            for s in w["stages"].values():           # a document belongs to the stage that approved it last
                for d in final:
                    (s.get("hashes") or {}).pop(d, None)
            st = w["stages"].setdefault(stage, {})
            for k in PASSING:
                st.pop(k, None)
            st.update(status="approved", hashes={**(st.get("hashes") or {}), **{d: _hash(t) for d, t in final.items()}})
        self.wizard_update(approved)
        self._planner_list([*final, *register])
        self.log("planner", f"{row['label']} approved" + (f" and committed as {commit[:8]}" if commit else ""))
        return {"ok": True, "problems": [], "warnings": warnings, "commit": commit}

    def _planner_land(self, row, texts):
        """Copy the documents into the main checkout and commit exactly those paths. Returns the commit, or ""
        in Local Mode. Raises _Wait when the checkout is in use. When it fails, the files are as they were."""
        repo, root = self.repo, os.path.realpath(self.repo)
        for d in texts:
            if not os.path.realpath(os.path.join(root, *d.split("/"))).startswith(root + os.sep):
                raise ValueError(f"{d} leads out of the repository")
        if not self.batch_lock.acquire(blocking=False):
            raise _Wait("a batch is using the main checkout")
        try:
            local = self.local_mode
            if not local:
                base, cur = self.cfg["base_branch"], git_ops.current_branch(repo)
                if cur != base:
                    raise _Wait(f"the main checkout is on {cur}, not {base}")
                if git_ops.merge_in_progress(repo):
                    raise _Wait("a merge is in progress in the main checkout")
                staged = git_ops.git(repo, "diff", "--cached", "--name-only", check=False).stdout.splitlines()
                if staged:
                    raise _Wait(f"the main checkout has staged changes ({', '.join(staged[:3])})")
            old = {}
            try:
                for d, text in texts.items():
                    if _load(repo, d) != text:
                        path = os.path.join(repo, *d.split("/"))
                        old[path] = None
                        if os.path.exists(path):
                            with open(path, "rb") as f:
                                old[path] = f.read()
                        _store(repo, d, text)
                if local:
                    return ""
                git_ops.git(repo, "add", "--", *texts)
                if git_ops.git(repo, "diff", "--cached", "--quiet", check=False).returncode:
                    p = git_ops.git(repo, "commit", "-m", f"Planning: approve {row['label']}", "--", *texts, check=False,
                                    ident=not git_ops.has_identity(repo))
                    if p.returncode:
                        raise ValueError("git commit failed: " + (p.stderr or p.stdout).strip()[:400])
                return git_ops.rev(repo, "HEAD")
            except BaseException:
                if not local:
                    git_ops.git(repo, "reset", "-q", "--", *texts, check=False)
                for path, data in old.items():
                    if data is not None:
                        with open(path, "wb") as f:
                            f.write(data)
                    elif os.path.exists(path):
                        os.remove(path)
                raise
        finally:
            self.batch_lock.release()

    def _planner_list(self, paths):
        """Put approved documents on the project documents list. An entry that is there already is left alone."""
        have = {d["path"].lower() for d in self.project_docs_loaded()[0]}
        for rel in paths:
            if rel in DOC_KINDS and rel.lower() not in have:
                try:
                    self.project_doc_set({"path": rel, "kind": DOC_KINDS[rel], "about": "from the plan"})
                except (ValueError, OSError) as e:
                    self.log("error", f"{rel} could not be listed as a project document: {e}")

    def _planner_change(self, stage, fn):
        """Change a stage's entry while no turn runs. Returns its row."""
        self._need_trust()
        if not self._planner_lock.acquire(blocking=False):
            raise ValueError("the coach is still working; wait for it, or stop it")
        try:
            def change(w):
                row = self._planner_row(w, stage)
                self._planner_open(w, row)
                st = w["stages"].setdefault(stage, {"status": "todo"})
                fn(row, st)
                for k in PASSING:
                    st.pop(k, None)
                return row
            row = self.wizard_update(change)
            if (self._planner_waiting() or {}).get("stage") == stage:
                self.store.kv_del(PENDING)
            return row
        finally:
            self._planner_lock.release()

    def planner_skip(self, stage, reason=""):
        reason = " ".join(str(reason or "").split())[:500] or "no reason given"

        def skip(row, st):
            if not row["optional"]:
                raise ValueError(f"{row['label']} cannot be skipped: later stages and the build need its documents")
            if st["status"] in ("approved", "skipped"):
                raise ValueError(f"{row['label']} is already {st['status']}")
            st.update(status="skipped", reason=reason)
        row = self._planner_change(stage, skip)
        self.matter_add("decision", f"{row['label']} was skipped: {reason}", by="user", stage=stage, state="done")
        self.log("planner", f"{row['label']} skipped: {reason}")

    def planner_reopen(self, stage):
        def reopen(row, st):
            if st["status"] not in ("approved", "skipped"):
                raise ValueError(f"{row['label']} is open already")
            st["status"] = "open"
        row = self._planner_change(stage, reopen)
        self.log("planner", f"{row['label']} reopened")
