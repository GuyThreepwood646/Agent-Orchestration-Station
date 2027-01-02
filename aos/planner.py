"""The stage runner of the New project wizard (PlannerMixin): one process per message, one conversation per
stage, drafts in <repo>/.aos/plan until the user approves them.

A planner session writes only documents in its home (aos/guard.py, PLAN_ROLES) and runs no commands. What a
turn leaves is in the drafts, the table plan_turns, the register and the stage's entry in the wizard record:
  {status, provider, model, conv, context, last, turns, hashes,
   turn: {sid, row, text}      a turn is running; still there at start-up means AOS stopped during it
   failed: {reason, text}      the message goes back to the text box
   critic: {text, findings, told}   what the critic found; told: the coach has it. "due": it reads at the next message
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

from . import git_ops, planchecks, planform, planstages, providers

PENDING = "wizard:pending"                      # kv: {stage, text, why}, a message waiting for its provider
CARD_LIMIT, COACH_LIMIT, BASICS_LIMIT = 1200, 2500, 2000
MESSAGE_LIMIT, MESSAGE_HEAD = 8000, 1000        # a longer message goes to inputs/, with its start pasted
IDEA_HEAD = 900
FILES_MAX, FILE_LIMIT = 20, 2_000_000
CACHE_SECONDS, CACHE_TOKENS = 3600, 60_000      # past both, a fresh conversation costs less than the old one
ERRORS_SENT = 5
CRITIC_ASK = {"question": "Which of these should be fixed? Approve goes on with them as they are.",
              "options": ["Fix them all"], "recommend": 0, "why": "Or name the ones to fix, by number"}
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
        self._life_by_hand = {}                 # {path: hash} of a changed document the tick found not to be the build's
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
        if w.get("art_only") and w["state"] == "complete":
            return                                        # a locked look may be reopened
        late = row["id"] in (w.get("late") or ())          # a stage added by raising the depth after the launch
        want = "building" if row.get("after_launch") or late else "planning"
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
        t["critic"] = self._planner_critic_due(w, row, asked=True)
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
        self._planner_run(t)
        if t.get("unread"):
            self._planner_reask(t)
        if not t["critic"] and self.store.get("sessions", t["sid"])["status"] == "done":
            self._planner_critic(t)

    def _planner_reask(self, t):
        """The reply's block could not be read: ask for it once more, in the same conversation and the same go. This
        turn's own reply is never asked about again."""
        limit = self.wizard_limit()
        if self._planner_now["stop"] or self._closed or self._handover or self._draining \
                or limit > 0 and self.wizard_spend() >= limit:
            return
        why, said, conv = t["unread"]
        text = (f"AOS could not read the aos block of your last reply: it is not valid JSON ({why[:200]}). Send the "
                "same block again, corrected. Change nothing else.")
        if not conv:                                    # a CLI that keeps no conversation has not seen its own reply
            text += "\n\nYour reply was:\n" + said[-6000:]
        t = dict(t, reask=True, auto=True, unread=None, conv=conv, text=text, sent=t["text"], turn=None, last=[])
        self._planner_now["partial"] = "Asking the coach to send its reply again."
        t["sid"] = self._planner_now["sid"] = self._planner_session(t)
        try:
            self._planner_run(t)
        except Exception as e:                 # the first reply stands: its message is not given back
            self.log("error", "planner: " + traceback.format_exc(limit=3))
            if self.store.get("sessions", t["sid"])["status"] in ("starting", "running"):
                self.store.update("sessions", t["sid"], status="failed", ended=time.time(), summary=str(e)[:2000])
            self._planner_failed(t, str(e)[:300] or "it failed")

    def _planner_critic_due(self, w, row, asked=False):
        """Whether a critic reads this stage's documents now: once a stage. asked: at the user's message, which is
        how Readiness starts and how a stage approved before the depth was raised gets its critic."""
        seen = (w["stages"].get(row["id"]) or {}).get("critic")
        if not self.cfg["planning"].get("critic", True) or w["depth"] not in row["critic"] or isinstance(seen, dict):
            return False
        return (seen == "due" or not row["writes"]) == asked

    def _planner_critic(self, t):
        """After a coach's turn that left the stage's documents finished: the critic, in the same go. When it cannot
        run, the stage goes on without it and says so."""
        w, row = self.wizard_record(), t["row"]
        if not self._planner_critic_due(w, row):
            return
        docs = self._planner_docs()
        if any(d not in docs or planform.progress(docs[d])["open"] for d in row["writes"]) \
                or any(c["level"] == "error" for c in self._planner_checks(w, row, docs)):
            return
        limit = self.wizard_limit()
        if self._planner_now["stop"] or self._closed or self._handover or limit > 0 and self.wizard_spend() >= limit:
            return
        t = dict(t, critic=True, auto=True, conv=None, text="", turn=None)
        try:
            t["pname"], t["prov"], t["model"], t["effort"] = self._planner_model(dict(planstages.STAGES["ready"], id="ready"))
            why = self.auth_blocked(t["pname"])
            if why:
                raise ValueError(why)
        except ValueError as e:
            self._planner_failed(t, str(e))
            return
        self._planner_now["partial"] = "The critic is reading the draft."
        t["sid"] = self._planner_now["sid"] = self._planner_session(t)
        try:
            self._planner_run(t)
        except Exception as e:                 # the coach's turn stands: its message is not given back
            self.log("error", "planner: " + traceback.format_exc(limit=3))
            if self.store.get("sessions", t["sid"])["status"] in ("starting", "running"):
                self.store.update("sessions", t["sid"], status="failed", ended=time.time(), summary=str(e)[:2000])
            self._planner_failed(t, str(e)[:300] or "it failed")

    def _planner_run(self, t):
        """One request to the CLI, coach or critic, and what it left."""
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
                why = self.auth_blocked(pname) or f"{pname} cannot serve now"
                if t.get("auto"):
                    self._planner_failed(t, why)
                else:
                    self._planner_hold(stage, t["text"], why, t["turn"])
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
        if capped and not t["critic"]:
            said = providers.stream_reply(out)
            result = (said + "\n\n" if said else "") + "I reached the step limit of one turn. The draft so far is kept."
        elif capped or code != 0 or not (result or "").strip() or providers.api_error(out):
            why = (result or "").strip() or next(
                (x.strip() for x in reversed(providers.strip_terminal_codes(out).splitlines())
                 if x.strip() and not x.lstrip().startswith(("{", "$ ", "(cwd"))), "it gave no answer")
            self.store.update("sessions", sid, status="failed", summary=why[:2000], **end)
            self._planner_failed(t, f"The turn failed (exit {code}): {why[:300]}", None if t["critic"] else conv)
            return
        with self._critical():
            if t.get("look"):
                self.look_criticised(t, result)
            elif t["critic"]:
                self._planner_criticised(t, result)
            else:
                self._planner_done(t, result, conv or t["conv"], out, capped)
            self.store.update("sessions", sid, status="done", summary=result[:2000], **end)

    def _planner_call(self, t):
        """Run the CLI once. Returns (exit code, output)."""
        sid, prov, home, pl = t["sid"], t["prov"], self.plan_home, self.cfg["planning"]
        critic = t["critic"]
        look = t.get("look")                                 # the critic of one direction of the look
        first = (self.look_critic_first(t) if look else self._planner_critic_first(t)) if critic \
            else self._planner_first(t)
        kept = f"{'critic' if critic else 'stage'}-{t['stage']}{'-' + look if look else ''}.md"
        _store(home, kept, first)                                # what the guard names after a summary
        found = "" if critic else self._planner_findings(t["stage"])
        note = self.look_note(self.wizard_record()) if t["stage"] == "look" and not critic else ""
        if critic:
            text = first
        elif t["conv"]:
            kept = self._planner_kept(t["stage"])
            text = self._planner_errors(t) + (kept + "\n\n" if kept else "") + note + found + t["text"]
        else:
            last = [m for m in t["last"] if not (found and m["who"] == "critic")]
            text = first + self._planner_so_far(last) + "\n\n## The user's message\n" + note + found + t["text"]
        _store(home, f"brief-{sid}.md", text)                    # for a CLI that reads its request from a file
        brief = os.path.join(home, f"brief-{sid}.md")
        web = bool(pl["web"]) and not critic
        self._guard_session(sid, "planner", home, self._role_card("planner"), more={
            "brief": os.path.join(home, kept), "web": web, "read_only": critic,
            "read": [planstages.BUNDLE] + [os.path.join(self.cfg.dir, d)
                                           for d in ("reports", "records", "evidence", "roles")]})
        before = self._checkout_snapshot()
        log_path = os.path.join(self.logs, f"planner-{sid}.log")
        self.store.update("sessions", sid, log_path=log_path)
        tmp = os.path.join(home, "tmp")
        os.makedirs(tmp, exist_ok=True)
        cmd = providers.planner_command(prov, t["model"], brief, conv=t["conv"], effort=t["effort"],
                                        max_turns=pl["max_turns"], web=web, read_only=critic)
        cmd = providers.inline_prompt(prov, cmd, text)
        cmd = self._lean(cmd, prov, sid, providers.planner_tools(web, critic), skills_off=True)

        def show(out):
            said = providers.stream_reply(out).split("```aos")[0].rstrip()
            self._planner_now["partial"] = said or self._planner_now["partial"]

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
        raised = w.get("raised") == "quick"
        reads = [d for d in dict.fromkeys(tuple(row["reads"]) + ((planstages.PRODUCT,) if raised else ()))
                 if d not in row["writes"] and _load(self.plan_home, d) is not None]
        inputs = os.path.join(self.plan_home, "inputs")
        notes = [f"inputs/{n}" for n in sorted(os.listdir(inputs))] if os.path.isdir(inputs) else []
        writes = tuple(row["writes"])
        if row["id"] == "look" and self._look_on(w):
            writes = tuple(d for d in writes if d != planstages.ART_BIBLE)     # AOS builds it from the style record
        files = [f"Your working folder is {self.plan_home}. A path below is in it unless it is a full one.",
                 "Write, by editing the draft that is there: " + (", ".join(writes) or (
                     "no document; the look goes in your reply" if row["id"] == "look" else "the document that changes"))]
        if reads:
            files.append("Read first: " + ", ".join(reads))
        if raised:
            files.append("This project had a Quick plan, and its short documents are the drafts. Keep what they settle, "
                         "and their requirement and epic ids. Ask only about what is missing or too thin for this stage.")
        refs = self._planner_refs(row, w)
        if refs:
            files.append("Guides, to read when their subject comes up; where one differs from this text, this text "
                         "wins: " + ", ".join(refs))
        if notes:
            files.append("The user's notes: " + ", ".join(notes[-FILES_MAX:]) + ". Say first what they settle, as "
                         "\"decided\" entries to confirm, and do not ask that again.")
        return "\n\n".join(filter(None, [
            cut(self._role_card("planner"), CARD_LIMIT, os.path.join(self.cfg.dir, "roles", "planner.md")),
            cut(_load(planstages.BUNDLE, "coach.md").strip(), COACH_LIMIT, coach),
            planstages.instructions(row["id"], w["path"], w["depth"], w["topics"]),
            cut(basics, BASICS_LIMIT, "basics.md"),
            self._planner_kept(),
            "## Files\n" + "\n".join(f"- {f}" for f in files)]))

    def _planner_critic_first(self, t):
        """The whole request of a critic, which has not seen the conversation."""
        w, row = self.wizard_record(), t["row"]
        basics = self._planner_basics(w)
        _store(self.plan_home, "basics.md", basics + "\n")
        docs = [d for d in dict.fromkeys(tuple(row["reads"]) + tuple(row["writes"]))
                if _load(self.plan_home, d) is not None]
        says = t["text"].strip()
        return "\n\n".join(filter(None, [
            planstages.critic_text(),
            planstages._cut(basics, BASICS_LIMIT, "basics.md"),
            self._planner_kept(),
            "## Files\n" + f"- Your working folder is {self.plan_home}. Read, all of them: " + ", ".join(docs),
            f"## The user's message\n{says}" if says and says != "Start." else ""]))

    def _planner_findings(self, stage):
        """The critic's findings, for the first message to the coach after them."""
        found = self.wizard_record()["stages"][stage].get("critic")
        if not isinstance(found, dict) or found["told"]:
            return ""
        return ("A critic who has not seen this conversation read the documents and found this. Put right in the drafts "
                "what the user chooses below; where a finding is wrong, say why and change nothing for it.\n"
                f"{found['text']}\n\nThe user's answer: ")

    def _planner_basics(self, w):
        out = ["## The project", f"Name: {w['name']}"]
        for label, value in (("Kind", w["kind"] or w["path"]), ("Depth", w["depth"]), ("Genre", w["genre"]),
                             ("Main feeling", w.get("feeling")), ("Session length", w.get("session")),
                             ("Unity version", w["unity"]), ("Installed on this machine, so plan for these versions",
                                                           self.wizard_machine(w["path"])), ("Means", w["means"]), ("Why", w["why"])):
            if value:
                out.append(f"{label}: {value}")
        idea = w["idea"].strip()
        out.append("Idea: " + (idea if len(idea) <= IDEA_HEAD else
                               idea[:IDEA_HEAD] + " ... (the whole idea is at the end of basics.md)"))
        rows = [m for m in self.matters() if m["state"] != "dropped"]
        still = sorted((m for m in rows if m["kind"] != "decision" and m["state"] == "open"),
                       key=lambda m: (not m["blocking"], m["kind"] == "task"))
        if still:                                   # before the decisions, which the documents hold already
            out += ["", "## Open matters"] + [f"- {m['id']} {m['kind']}{', blocking' if m['blocking'] else ''}"
                                              f"{', due ' + m['due'] if m['due'] else ''}: {m['text']}" for m in still]
        did = [m for m in rows if m["kind"] == "task" and m["state"] == "done"]
        if did:
            out += ["", "## Tasks done, never ask for them again"] + [f"- {m['text']}" for m in did]
        settled = [m for m in rows if m["kind"] == "decision"]
        if settled:
            out += ["", "## Decided so far"] + [f"- {m['id']} {m['topic'] + ': ' if m['topic'] else ''}{m['text']}"
                                                + (" (assumed)" if m["state"] == "assumed" else "") for m in settled]
        if len(idea) > IDEA_HEAD:
            out += ["", "## The whole idea", idea]
        return "\n".join(out)

    def _planner_kept(self, resumed=""):
        """What the user typed in "Tell the coach" on the Overview or Launch page. The basics are told only when a
        conversation starts, and cut when long, so this goes beside them; resumed: the stage of a conversation that
        goes on, which is told what came since the last message its coach answered."""
        since = 0
        if resumed:
            since = self.store.query("SELECT MAX(y.ts) AS ts FROM plan_turns y JOIN plan_turns c ON c.session_id="
                                     "y.session_id AND c.who='coach' WHERE y.stage=? AND y.who='you'",
                                     (resumed,))[0]["ts"] or 0
        kept = [f"- {m['text']}" for m in self.matters() if m["kind"] == "decision" and m["by"] == "user"
                and not m["stage"] and m["state"] != "dropped" and m["ts"] > since]
        return "\n".join(["## The user told you to keep in mind", *kept]) if kept else ""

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
        w = self.wizard_record()
        found = self._planner_checks(w, t["row"])
        if t["row"].get("id") == "look" and self._look_on(w):
            found = [c for c in found if c["doc"] != planstages.ART_BIBLE]
        bad = [c for c in found if c["level"] == "error"]
        if not t["row"].get("after_launch"):                 # the stage that writes the document hears of long sections too, last
            bad += [c for c in found if c["level"] != "error" and c["where"] and "aim for" in c["text"]]
        lines = [f"- {c['doc']}{', ' + c['where'] if c['where'] else ''}: {c['text']}\n" for c in bad[:ERRORS_SENT]]
        return "AOS's checks found this in the draft; put it right:\n" + "".join(lines) + "\n" if lines else ""

    # ---------------------------------------------------------------- how a turn ends
    def _planner_done(self, t, result, conv, out, capped):
        reply = planform.parse_reply(result)
        tail = {k: reply[k] for k in ("ask", "decided", "matters", "settled", "done", "ok")}
        s = self.store.get("sessions", t["sid"])
        context = providers.last_context(out) or sum(s.get(k) or 0 for k in ("tok_in", "tok_cache_read",
                                                                             "tok_cache_write"))

        def done(w):
            st = w["stages"][t["stage"]]
            st.pop("turn", None)
            st.update(conv=conv, context=context, last=time.time(), turns=(st.get("turns") or 0) + 1)
            if isinstance(st.get("critic"), dict):
                st["critic"]["told"] = True
            if capped:
                st["capped"] = True
            if t["stage"] == "look" and self._look_on(w):
                sent = t.get("sent", t["text"])         # a re-ask answers the message before it
                self.look_take(w, reply.get("look"), sent)
                self.look_short(w, reply.get("look"), sent)
            self.store.insert("plan_turns", stage=t["stage"], who="coach", text=reply["message"] or "(no message)",
                              tail=json.dumps(tail), session_id=t["sid"], ts=time.time())
        self.wizard_update(done)
        if not reply["ok"] and not capped:
            self.log("planner", f"{t['stage']}: the reply of s{t['sid']} had no readable block; shown as plain text")
            if reply.get("error") and not t.get("reask"):
                t["unread"] = (reply["error"], result, conv)
        self._planner_register(t["stage"], reply)
        if t["stage"] == "look":
            self.look_draw()

    def _planner_criticised(self, t, result):
        """Show the critic's findings, with a question. The coach gets them with the user's answer."""
        said = planform.parse_findings(result)
        lines = [f"{n}. **{f['doc'].rsplit('/', 1)[-1]}{', ' + f['where'] if f['where'] else ''}**: {f['problem']}"
                 + (f" Fix: {f['fix']}" if f["fix"] else "") for n, f in enumerate(said["findings"], 1)]
        none = said["ok"] and not lines
        text = "\n".join([said["message"], ""] + lines).strip() if lines else said["message"]
        if none:
            text = (text + "\n\nIt found nothing to fix.").strip()

        def done(w):
            st = w["stages"][t["stage"]]
            st.pop("turn", None)
            st["critic"] = {"text": text, "findings": said["findings"], "told": none}
            self.store.insert("plan_turns", stage=t["stage"], who="critic", text=text, session_id=t["sid"], ts=time.time(),
                              tail=json.dumps({"ask": None if none else CRITIC_ASK}))
        self.wizard_update(done)
        self.log("planner", f"{t['stage']}: the critic found {len(lines)} things" if said["ok"]
                 else f"{t['stage']}: the critic's reply had no readable block; shown as plain text")

    def _planner_register(self, stage, reply):
        """File what the reply settled. A decision replaces the earlier ones on its topic, or those it names in
        "replaces", whichever stage made them; the register keeps them as dropped."""
        rows = [m for m in self.matters() if m["state"] != "dropped"]
        for d in reply["decided"]:
            state = "done" if d["by"] == "user" else "assumed"
            old = [m for m in rows if m["kind"] == "decision" and (
                _same(m["text"], d["text"]) or m["id"] in d.get("replaces", ())
                or d["topic"] and m["stage"] in (stage, "quick") and _same(m["topic"], d["topic"]))]
            if any(_same(m["text"], d["text"]) and m["state"] == state for m in old):
                continue
            for m in old:                           # across stages only the same words or "replaces" replace
                self.life_set(stage, m["id"], "dropped")
            rows = [m for m in rows if m not in old]
            self.life_added(stage, self.matter_add("decision", d["text"], topic=d["topic"][:80], by=d["by"], stage=stage,
                                                   state=state))
        for m in self.matters():                    # a task is the user's to tick
            if m["id"] in reply["settled"] and m["state"] == "open" and m["kind"] in ("risk", "assumption"):
                self.life_set(stage, m["id"], "done")
        own = [r for r in rows if r["stage"] in (stage, "quick")]
        for m in reply["matters"]:
            old = [r for r in self.matters() if r["id"] in m["replaces"] and r["state"] == "open" and r["kind"] != "decision"]
            for r in old:                           # said again in other words, or due later; what blocks goes on blocking
                self.life_set(stage, r["id"], "dropped")
            gone = {r["id"] for r in old}
            if not any(_same(r["text"], m["text"]) for r in own if r["id"] not in gone):
                self.life_added(stage, self.matter_add(
                    m["kind"], m["text"], by="coach", due=m["due"][:40], stage=stage,
                    blocking=m["blocking"] or any(r["blocking"] for r in old), check=m["check"] if m["kind"] == "task" else ""))

    def _planner_failed(self, t, reason, conv=None):
        """Drafts stay; the message goes back to the text box with the reason. A critic that ran by itself leaves a
        note instead."""
        if t.get("look"):
            self.look_critic_failed(t, reason)
            return
        if t.get("reask"):
            self.wizard_update(lambda w: w["stages"][t["stage"]].pop("turn", None))
            self.log("planner", f"{t['stage']}: its reply could not be asked for again: {reason}")
            return
        if t.get("auto"):
            self.wizard_update(lambda w: w["stages"][t["stage"]].update(
                note=f"The critic did not read this: {reason} It tries again after your next message, or press Approve."))
            self.log("planner", f"{t['stage']}: no critic: {reason}")
            return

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
        self.look_tick()
        for m in self.matters():
            if m["check"] and m["state"] == "open" and planchecks.met(m["check"], self.repo):
                self.matter_set(m["id"], "done")
                self.log("planner", f"setup task done, AOS checked it: {m['text'][:120]}")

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
                text = planstages.template_text(rel, w["path"], w["depth"], row["id"])
                if text:
                    _store(home, rel, text.replace("<Name>", w["name"] or "The project"))
            if rel in row["writes"] and row["id"] != "explore":
                draft = _load(home, rel)
                full = draft and planstages.add_missing(draft, rel, w["path"], w["depth"])
                if full != draft:
                    _store(home, rel, full)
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

    def _planner_changed(self, w):
        """The approved documents whose draft is a newer one: what Readiness puts right, and approves."""
        return [d for d, h in self._planner_hashes(w).items()
                if (_load(self.plan_home, d) is not None and _hash(_load(self.plan_home, d)) != h)]

    def _planner_checks(self, w, row, docs=None):
        """planform's checks for the stage, without what only says that a section is not written yet."""
        docs = self._planner_docs() if docs is None else docs
        if row["writes"] and not any(d in docs for d in row["writes"]):
            return []
        out = []
        for c in planform.check(docs, w["path"], w["depth"], row["id"], self._planner_approved()):
            if w.get("art_only") and c["doc"] not in row["writes"]:
                continue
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
                "board": stage == "look" and self._look_on(w),
                "look": self.look_progress(w) if stage == "look" and self._look_on(w) else None,
                "live": now["partial"] if now and now["stage"] == stage else None,
                "docs": [{"path": d, "text": docs[d], "approved": approved.get(d),
                          "sections": planform.progress(docs[d])["sections"]}
                         for d in row["writes"] or (self._planner_changed(w) if stage == "ready" else ()) if d in docs],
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
        if w["state"] not in ("planning", "building") and not (w.get("art_only") and w["state"] == "complete"):
            raise ValueError(f"the project is {w['state']}; nothing can be approved now")
        if (self._planner_waiting() or {}).get("stage") == stage:
            raise ValueError("a message for this stage is still waiting for its provider")
        known, home = self._planner_hashes(w), self.plan_home
        more = self.look_lock(w) if stage == "look" and self.look_used(w) else {}      # builds into the home
        done, lost = os.path.join(home, "approved"), os.path.join(home, "replaced", time.strftime("%Y%m%d-%H%M%S"))
        texts = {d: _load(home, d) for d in row["writes"] or
                 (known if stage == "change" else self._planner_changed(w) if stage == "ready" else ())}
        texts = {d: t for d, t in texts.items() if t is not None}
        mine = {d: _load(self.repo, d) for d in texts}
        clash = [d for d in texts if mine[d] is not None and mine[d] != texts[d] and _hash(mine[d]) != known.get(d)]
        if clash and not keep:
            return {"ok": False, "problems": [], "warnings": [], "conflict": True}
        final = {**texts, **({d: mine[d] for d in clash} if keep == "mine" else {})}
        found = planform.check({**self._planner_docs(), **final}, w["path"], w["depth"], stage, self._planner_approved())
        found += self.life_problems(stage, final)
        if w.get("art_only"):                     # there is no game plan: only what the stage writes is checked
            found = [c for c in found if c["doc"] in final]
        warnings = [c for c in found if c["level"] != "error"]
        if len(warnings) < len(found):
            return {"ok": False, "problems": [c for c in found if c["level"] == "error"], "warnings": warnings}
        before = self._planner_approved()
        accepted = self._planner_accept(stage, w["stages"].get(stage) or {})
        register = self.matter_files()
        try:
            for d in clash:                          # the text that loses is kept, out of the way
                _store(lost, d, texts[d] if keep == "mine" else mine[d])
            for d in register:
                now = _load(self.repo, d)
                if now not in (None, register[d], _load(done, d)):
                    _store(lost, d, now)
            commit = self._planner_land(row, {**final, **register, **more})
        except BaseException as e:
            for i in accepted:                       # not approved after all: the findings can still be fixed
                self.matter_set(i, "dropped")
            if not isinstance(e, _Wait):
                raise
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
            if w.get("art_only"):
                w["state"] = "complete"
        self.wizard_update(approved)
        self.life_approved(stage, final, before)
        self._planner_list([*final, *register])
        self.log("planner", f"{row['label']} approved" + (f" and committed as {commit[:8]}" if commit else ""))
        return {"ok": True, "problems": [], "warnings": warnings, "commit": commit}

    def _planner_accept(self, stage, st):
        """The critic's findings the user approves without an answer to them: kept in the register as accepted.
        Returns the ids of the new ones."""
        found = st.get("critic")
        have, new = {m["text"] for m in self.matters() if m["state"] != "dropped"}, []
        for f in found["findings"] if isinstance(found, dict) and not found["told"] else ():
            text = " ".join(f"Accepted as it is ({f['doc']} {f['where']}): {f['problem']}".split())[:2000]
            if text not in have:
                new.append(self.matter_add("risk", text, by="critic", stage=stage, state="assumed"))
        return new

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
                    path = os.path.join(repo, *d.split("/"))
                    now = _load(repo, d) if isinstance(text, str) else None
                    if isinstance(text, bytes) and os.path.isfile(path):          # a picture
                        with open(path, "rb") as f:
                            now = f.read()
                    if now != text:
                        old[path] = None
                        if os.path.exists(path):
                            with open(path, "rb") as f:
                                old[path] = f.read()
                        if isinstance(text, str):
                            _store(repo, d, text)
                        else:
                            os.makedirs(os.path.dirname(path), exist_ok=True)
                            with open(path, "wb") as f:
                                f.write(text)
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
