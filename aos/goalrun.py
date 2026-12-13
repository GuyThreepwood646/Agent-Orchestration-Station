"""Goal runs: a goal too big for one plan (an epic with many stories, a list to work through) is planned in
waves. Every plan says in "next" what is left of its goal; when it says the goal is not done, AOS keeps the
goal as a run and, once the wave's work has settled (merged, reported or cancelled, nothing in flight or
waiting on you), asks the orchestrator for the next wave by itself. The run ends when a plan says nothing is
left, or stops at a limit (waves, spend, waves that merged nothing, plans that kept failing) or when you stop
it; each end is a Needs you entry (and so a Telegram message). Its state is one kv row, "goal_run"."""
import json
import time

KV = "goal_run"
RETRY_AFTER = 300          # seconds before a continuation plan that could not start or failed is tried again
MAX_PLAN_FAILURES = 3

CONTINUE_GOAL = """Continue a goal that is planned in waves. This is wave {wave}.

The whole goal. Stay inside it: plan only work it asks for, nothing beyond it{epic}.
{goal}

Earlier waves are done: their items are merged or reported (see what changed). Check in the repository
what they actually delivered before you plan on top of it.

What was left before this wave, as you said last time:
{remaining}

This wave, as you said last time:
{next_goal}

Plan this wave. In "next", say what is left of the whole goal after it: done true once nothing is."""


class GoalRunMixin:
    def goal_run(self):
        return json.loads(self.store.kv_get(KV) or "null")

    def _save_run(self, run):
        run["ts"] = time.time()
        self.store.kv_set(KV, json.dumps(run))

    def goal_runs_cfg(self):
        g = dict(self.cfg.data.get("goal_runs") or {})
        g.setdefault("enabled", True)
        g.setdefault("max_waves", 30)
        g.setdefault("max_stalled_waves", 2)
        g.setdefault("max_spend_usd", 0)
        return g

    # ------------------------------------------------------------------ after each plan
    def goal_run_after_plan(self, goal, data, made, floor, followup=None):
        """Called by _plan with the parsed reply, the items made and the newest item id before the plan.
        Starts a run when a plan says its goal is not done, moves a running one on, or ends it."""
        nxt = data.get("next") if isinstance(data.get("next"), dict) else None
        run = self.goal_run()
        live = run and run.get("state") in ("running", "planning")
        cont = live and run.get("state") == "planning" and run.get("pending") == goal
        if followup and live and not cont and (followup.get("goal") or goal) in (run.get("goal"), run.get("wave_goal")):
            cont = True             # the answers to a wave's questions: the same wave, planned in two goes
        if cont:
            if run.get("state") == "planning":
                run["wave"] = int(run.get("wave", 1)) + 1
                run["floor"] = floor
                run["wave_goal"] = goal
            run["state"], run["pending"], run["failures"] = "running", "", 0
            if nxt is None:
                run["done"] = True
                run["why"] = "the plan did not say what is left, so this wave is the last"
                self.log("orchestrator", f"goal run: wave {run['wave']} planned, but the plan did not say what "
                                         "is left; the run ends once this wave is merged")
            else:
                self._take_next(run, nxt)
                self.log("orchestrator", f"goal run: wave {run['wave']} planned with {len(made)} item(s); "
                         + ("this is the last wave" if run["done"] else f"left after it: {self._left(run)}"))
            self._save_run(run)
            return
        if not nxt or nxt.get("done") is not False or not str(nxt.get("next_goal") or "").strip():
            return                  # the goal fits in this plan; a run in progress (if any) goes on after it
        if live:
            self.log("orchestrator", f"goal run for \"{run['goal'][:80]}\" replaced by a new goal planned in waves")
        run = {"goal": goal, "epic": str(nxt.get("epic") or "").strip()[:120], "wave": 1, "floor": floor,
               "state": "running", "pending": "", "started": time.time(), "stalls": 0, "failures": 0,
               "retry_at": 0, "why": "", "done": False}
        self._take_next(run, nxt)
        self._save_run(run)
        self.log("orchestrator", f"goal run started: wave 1 planned with {len(made)} item(s); left after it: "
                                 f"{self._left(run)}. AOS plans the next wave once this one is merged")
        self._follow_epic(run["epic"])

    def goal_run_continues(self, goal):
        """True when goal is the run's own continuation plan, under way now."""
        run = self.goal_run()
        return bool(run and run.get("state") == "planning" and run.get("pending") == goal)

    @staticmethod
    def _take_next(run, nxt):
        run["done"] = nxt.get("done") is not False
        run["remaining"] = [str(r).strip()[:200] for r in (nxt.get("remaining") or []) if str(r).strip()][:60]
        run["next_goal"] = str(nxt.get("next_goal") or "").strip()[:4000]
        if not run["done"] and not run["next_goal"]:
            run["done"] = True
            run["why"] = "the plan said the goal is not done but gave no next step"
        if nxt.get("epic") and not run.get("epic"):
            run["epic"] = str(nxt["epic"]).strip()[:120]

    @staticmethod
    def _left(run):
        rem = run.get("remaining") or []
        return (", ".join(rem[:8]) + (f" and {len(rem) - 8} more" if len(rem) > 8 else "")) if rem else \
            (run.get("next_goal") or "")[:160]

    def _follow_epic(self, epic):
        """In "epics" mode, a run for another epic than the one named moves the chapter on to it."""
        if not epic or self.chapter_mode() != "epics":
            return
        if self.chapter_cfg()["epic"].strip().casefold() != epic.casefold():
            self.log("orchestrator", f"goal run: the plan is for {epic}, not {self.chapter_cfg()['epic'] or 'the epic named'}; "
                                     "a fresh orchestrator takes over for it")
            self.next_epic(epic)

    # ------------------------------------------------------------------ the scheduler's check
    def goal_run_tick(self):
        """From the scheduler loop: once the current wave has settled, plan the next one (or end the run)."""
        run = self.goal_run()
        if not run or run.get("state") not in ("running", "planning") or not self.cfg.trusted:
            return
        if self.paused or self._draining or self.planning or self.readback_pending() \
                or self.store.kv_get("plan_after_readback") or self.orchestrator_questions():
            return
        if run["state"] == "planning":
            # The continuation plan ended without reaching goal_run_after_plan: it failed or was stopped.
            run["failures"] = int(run.get("failures", 0)) + 1
            run["state"], run["pending"], run["retry_at"] = "running", "", time.time() + RETRY_AFTER
            if run["failures"] >= MAX_PLAN_FAILURES:
                return self._end_run(run, "stopped", f"the plan for wave {run['wave'] + 1} failed {run['failures']} times")
            self.log("orchestrator", f"goal run: the plan for wave {run['wave'] + 1} did not finish; "
                                     f"trying again in {RETRY_AFTER // 60} minutes")
            self._save_run(run)
            return
        if time.time() < float(run.get("retry_at") or 0):
            return
        if self.batch_lock.locked():
            return
        floor = int(run.get("floor") or 0)
        from .engine import IN_FLIGHT
        busy = self.store.query(f"SELECT COUNT(*) n FROM work_items WHERE id > ? AND archived=0 AND status IN {IN_FLIGHT}",
                                (floor,))[0]["n"]
        if busy:
            return
        got = self.store.query("SELECT COUNT(*) n FROM work_items WHERE id > ? AND status IN ('merged','reported')",
                               (floor,))[0]["n"]
        if run.get("counted_wave") != run["wave"]:
            run["counted_wave"] = run["wave"]
            run["stalls"] = 0 if got else int(run.get("stalls", 0)) + 1
        if run.get("done"):
            return self._end_run(run, "done", run.get("why") or "")
        g = self.goal_runs_cfg()
        if not g["enabled"]:
            return
        if run["stalls"] >= int(g["max_stalled_waves"]):
            return self._end_run(run, "stopped", f"{run['stalls']} wave(s) in a row merged nothing")
        if run["wave"] >= int(g["max_waves"]):
            return self._end_run(run, "stopped", f"it reached the limit of {g['max_waves']} waves")
        spent = self.goal_run_spend(run)
        if float(g["max_spend_usd"] or 0) > 0 and spent >= float(g["max_spend_usd"]):
            return self._end_run(run, "stopped", f"it spent ${spent:.2f}, at or over the limit of ${float(g['max_spend_usd']):.2f}")
        text = CONTINUE_GOAL.format(wave=run["wave"] + 1, goal=run["goal"],
                                    epic=f" (the epic {run['epic']})" if run.get("epic") else "",
                                    remaining="\n".join(f"- {r}" for r in run.get("remaining") or []) or "(not listed)",
                                    next_goal=run.get("next_goal") or "(not given)")
        run["state"], run["pending"] = "planning", text
        self._save_run(run)
        try:
            self.plan(text)
        except ValueError as e:
            run = self.goal_run() or run
            run["state"], run["pending"], run["retry_at"] = "running", "", time.time() + RETRY_AFTER
            run["failures"] = int(run.get("failures", 0)) + 1
            if run["failures"] >= MAX_PLAN_FAILURES:
                return self._end_run(run, "stopped", f"the plan for wave {run['wave'] + 1} could not start: {e}")
            self.log("orchestrator", f"goal run: the plan for wave {run['wave'] + 1} could not start ({e}); "
                                     f"trying again in {RETRY_AFTER // 60} minutes")
            self._save_run(run)
            return
        self.log("orchestrator", f"goal run: wave {run['wave']} is merged; planning wave {run['wave'] + 1}: "
                                 f"{(run.get('next_goal') or '')[:120]}")

    def goal_run_spend(self, run):
        r = self.store.query("SELECT COALESCE(SUM(cost_usd), 0) s FROM sessions WHERE started >= ?",
                             (float(run.get("started") or 0),))
        return float(r[0]["s"] or 0)

    def _end_run(self, run, state, why):
        run["state"], run["why"], run["ended"], run["pending"] = state, why, time.time(), ""
        self._save_run(run)
        name = run.get("epic") or run["goal"].splitlines()[0][:80]
        if state == "done":
            self.log("orchestrator", f"goal run done: {name}, {run['wave']} wave(s)" + (f" ({why})" if why else ""))
        else:
            self.log("orchestrator", f"goal run stopped: {name}, after {run['wave']} wave(s): {why}")

    # ------------------------------------------------------------------ you
    def goal_run_action(self, action):
        """stop: end the run where it is. resume: carry a stopped run on (limits count again from now).
        dismiss: clear a finished or stopped run's Needs you entry."""
        run = self.goal_run()
        if not run:
            raise ValueError("no goal run")
        if action == "stop":
            if run["state"] not in ("running", "planning"):
                raise ValueError("the goal run is not running")
            self._end_run(run, "stopped", "you stopped it")
        elif action == "resume":
            if run["state"] != "stopped":
                raise ValueError("only a stopped goal run can carry on")
            run.update(state="running", stalls=0, failures=0, retry_at=0, why="", started=time.time(),
                       counted_wave=run["wave"])
            run["done"] = run.get("done") and not run.get("next_goal")
            self._save_run(run)
            self.log("orchestrator", f"goal run resumed after wave {run['wave']}")
        elif action == "dismiss":
            if run["state"] in ("running", "planning"):
                raise ValueError("stop the goal run first")
            self.store.kv_set(KV, "")
        else:
            raise ValueError(f"unknown goal run action '{action}'")
        return self.goal_run_view()

    def goal_run_needs(self):
        run = self.goal_run()
        if not run or run.get("state") not in ("done", "stopped"):
            return []
        name = run.get("epic") or run["goal"].splitlines()[0][:120]
        if run["state"] == "done":
            text = (f"Goal run done: {name}. {run['wave']} wave(s) planned and merged; the orchestrator says "
                    "nothing is left." + (f" ({run['why']})" if run.get("why") else ""))
        else:
            text = (f"Goal run stopped: {name}, after {run['wave']} wave(s): {run['why']}. Left: "
                    f"{self._left(run) or 'not listed'}. Carry on, or plan what to do next.")
        return [{"who": "orchestrator: goal run", "key": f"gr{int(run.get('ended') or 0)}", "kind": "goal_run",
                 "state": run["state"], "ts": run.get("ended") or 0, "text": text}]

    def goal_run_view(self):
        """For the dashboard: the run's progress in one line, or None."""
        run = self.goal_run()
        if not run:
            return None
        return {"state": run["state"], "wave": run["wave"], "epic": run.get("epic") or "",
                "goal": run["goal"][:300], "remaining": run.get("remaining") or [], "next_goal": run.get("next_goal") or "",
                "done": bool(run.get("done")), "why": run.get("why") or "", "spent": round(self.goal_run_spend(run), 2)}

    def goal_run_line(self):
        """One line for STATE.md and the top bar's tooltip."""
        v = self.goal_run_view()
        if not v:
            return ""
        name = v["epic"] or v["goal"].splitlines()[0][:80]
        left = len(v["remaining"])
        if v["state"] == "planning":
            now = f"planning wave {v['wave'] + 1}"
        elif v["state"] == "running":
            now = "last wave in flight" if v["done"] else f"wave {v['wave']} in flight, then the next is planned"
        else:
            now = v["state"] + (f": {v['why']}" if v["why"] else "")
        return f"{name}: wave {v['wave']}, {left} step(s) left, {now}; ${v['spent']:.2f} spent"
