"""Goal runs: a plan that says its goal is not done becomes a run; once its wave is merged AOS plans the next
wave by itself, inside the goal, until a plan says done. Also: the epic follows the run, a run that merges
nothing stops, the wave limit, and stop, carry on and dismiss. The scheduler's own tick is switched off so
each step is driven here; items stay proposed and are marked merged by hand. Fake orchestrator only."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from aos.goalrun import GoalRunMixin  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "goal_runs")
PY = sys.executable


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(e, cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.2)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(os.path.join(repo, ".aos"))
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
CALLS = os.path.join(WORK, "calls")
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS

e = Engine(repo)
e.goal_run_tick = lambda: None          # the scheduler's tick: off, so the test drives every step
tick = lambda: GoalRunMixin.goal_run_tick(e)
epics = []
e.next_epic = lambda name: epics.append(name)
c = e.cfg.data
fake = [PY, "-X", "utf8", os.path.join(HERE, "fake_waves.py")]
c["providers"]["rec"] = {"kind": "agent", "cmd": fake, "plan_cmd": fake, "prompt_via": "stdin", "hooks": "",
                         "local": False, "max_concurrent": 10, "resume_args": ["--resume", "{conv}"]}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": "rec", "model": "m"} for t in ("cheap", "mid", "top")}}}
c["review"]["enabled"] = False
c["orchestrator"] = {"provider": "rec", "model": "orch", "max_turns": 7}
c["batch"]["auto"] = False
c["auto_approve_plans"] = False          # planned items stay proposed: nothing runs
c["routing_log"] = ""
c["chapters"]["mode"], c["chapters"]["epic"] = "epics", "Epic 5"
e.cfg.update(c)


def calls():
    return [json.load(open(os.path.join(CALLS, f), encoding="utf-8"))
            for f in sorted(os.listdir(CALLS), key=lambda f: int(f[5:-5]))]


def plan(goal):
    e.plan(goal)
    wait(e, lambda: not e.planning)


def wave_items(run):
    return e.store.query("SELECT * FROM work_items WHERE id > ? ORDER BY id", (run["floor"],))


def merge(items):
    for it in items:
        e.store.update("work_items", it["id"], status="merged", ended=time.time())


# 1. The first plan asks for "next" and starts a run, naming the epic: the chapter's epic follows it.
plan("Work through Epic 6, stories 1 to 3, in order")
b = calls()[-1]["brief"]
assert '"next": {"done": true' in b and "plan the\n   first wave only" in b, b[-2500:]
r = e.goal_run()
assert r and r["state"] == "running" and r["wave"] == 1 and not r["done"], r
assert r["remaining"] == ["story 2", "story 3"] and r["next_goal"].startswith("Story 2") and r["epic"] == "Epic 6", r
assert epics == ["Epic 6"], epics
w1 = wave_items(r)
assert [i["title"] for i in w1] == ["story 1"] and w1[0]["status"] == "proposed", w1
assert "Goal run: Epic 6: wave 1" in e.write_state_view()
assert e.state()["goal_run"]["wave"] == 1

# 2. While the wave is in flight (proposed counts), nothing new is planned.
n = len(calls())
tick()
assert not e.planning and len(calls()) == n and e.goal_run()["state"] == "running"

# 3. The wave is merged: the next is planned by itself, inside the goal, and the run moves on.
merge(w1)
tick()
wait(e, lambda: not e.planning)
b = calls()[-1]["brief"]
assert "This is wave 2" in b and "Stay inside it" in b and "Work through Epic 6" in b and "- story 2" in b, b[-1500:]
r = e.goal_run()
assert r["state"] == "running" and r["wave"] == 2 and r["remaining"] == ["story 3"], r
w2 = wave_items(r)
assert [i["title"] for i in w2] == ["story 2"], w2

# 4. A send-back's later attempt is part of the wave: the run waits for it.
merge(w2)
late = e.create_item("story 2 again", "", "t", ["s2.py"], status="queued")
tick()
assert not e.planning and e.goal_run()["wave"] == 2
e.store.update("work_items", late, status="merged")

# 5. The last wave says done; once it is merged the run ends, and Needs you says so.
tick()
wait(e, lambda: not e.planning)
r = e.goal_run()
assert r["wave"] == 3 and r["done"] and r["state"] == "running", r
merge(wave_items(r))
tick()
r = e.goal_run()
assert r["state"] == "done", r
ns = [x for x in e.needs_you() if x["kind"] == "goal_run"]
assert len(ns) == 1 and "Goal run done: Epic 6" in ns[0]["text"], ns
n = len(calls())
tick()
assert len(calls()) == n, "a finished run plans nothing more"
e.goal_run_action("dismiss")
assert e.goal_run() is None and not [x for x in e.needs_you() if x["kind"] == "goal_run"]

# 6. A goal that fits one plan starts no run.
e.goal_run_after_plan("fits", {"work_items": [], "next": {"done": True}}, [], 0)
e.goal_run_after_plan("no next", {"work_items": []}, [], 0)
assert e.goal_run() is None

# 7. Waves that merge nothing stop the run; carry on, stop and dismiss.
plan("STALL this goal")
r = e.goal_run()
assert r["state"] == "running" and r["wave"] == 1, r
tick()                                   # wave 1 merged nothing: 1 stall, wave 2 planned
wait(e, lambda: not e.planning)
assert e.goal_run()["wave"] == 2
tick()                                   # wave 2 merged nothing either: stopped
r = e.goal_run()
assert r["state"] == "stopped" and "merged nothing" in r["why"], r
ns = [x for x in e.needs_you() if x["kind"] == "goal_run"]
assert ns and ns[0]["state"] == "stopped" and "Goal run stopped" in ns[0]["text"], ns
try:
    e.goal_run_action("stop")
    raise AssertionError("a stopped run cannot be stopped")
except ValueError:
    pass
e.goal_run_action("resume")
assert e.goal_run()["state"] == "running" and e.goal_run()["stalls"] == 0
try:
    e.goal_run_action("dismiss")
    raise AssertionError("a running run cannot be dismissed")
except ValueError:
    pass
e.goal_run_action("stop")
assert e.goal_run()["why"] == "you stopped it"
e.goal_run_action("dismiss")

# 8. The wave limit, and the switch: off, a run stops planning after its wave.
c = e.cfg.data
c["goal_runs"] = {"enabled": True, "max_waves": 1, "max_stalled_waves": 2, "max_spend_usd": 0}
e.cfg.update(c)
plan("Work through Epic 7")
merge(wave_items(e.goal_run()))
tick()
r = e.goal_run()
assert r["state"] == "stopped" and "limit of 1 waves" in r["why"], r
e.goal_run_action("dismiss")
c = e.cfg.data
c["goal_runs"] = {"enabled": False, "max_waves": 30, "max_stalled_waves": 2, "max_spend_usd": 0}
e.cfg.update(c)
plan("Work through Epic 8")
merge(wave_items(e.goal_run()))
n = len(calls())
tick()
assert len(calls()) == n and e.goal_run()["state"] == "running", "switched off: no next wave"

# 9. Settings are checked.
c = e.cfg.data
c["goal_runs"] = {"enabled": "yes", "max_waves": -4, "max_stalled_waves": "x", "max_spend_usd": 12.5}
e.cfg.update(c)
g = e.cfg.data["goal_runs"]
assert g["enabled"] is True and g["max_waves"] == 30 and g["max_stalled_waves"] == 2 and g["max_spend_usd"] == 12.5, g

e.stopped = True
print("goal runs: ok")
