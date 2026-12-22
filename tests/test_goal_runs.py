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
from aos import goalrun, providers  # noqa: E402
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
e.goal_check_tick = lambda: None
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
assert f"AOS can run {e.session_capacity()} implementer sessions at once" in b and "keeps every session" in b, b[-2500:]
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
assert "This is wave 2" in b and "Stay inside it" in b and "All of Epic 6" in b and "- story 2" in b, b[-1500:]
r = e.goal_run()
assert r["state"] == "running" and r["wave"] == 2 and r["remaining"] == ["story 3"], r
w2 = wave_items(r)
assert [i["title"] for i in w2] == ["story 2"], w2
# Each item keeps the user's goal, not the wave's wrapping of it.
assert w2[0]["plan_goal"] == w1[0]["plan_goal"] == "Work through Epic 6, stories 1 to 3, in order", w2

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
# The ledger: sessions of the run's own items count (a retry too), a consult about one counts, unrelated work
# started during the run does not, unpriced sessions (and the run's two later planning calls) are counted apart.
mine = wave_items(r)[0]["id"]
retry = e.create_item("retry", "", "t", ["r.py"], status="queued", parent_id=mine)
other = e.create_item("unrelated", "", "t", ["o.py"], status="queued")
assert e.store.get("work_items", retry)["plan_id"] == e.store.get("work_items", mine)["plan_id"] != ""
assert e.store.get("work_items", other)["plan_id"] == ""
now = time.time()
ses = lambda cost, **kw: e.store.insert("sessions", role=kw.pop("role", "implementer"), provider="rec", model="m",
                                        status="done", started=now + 1, cost_usd=cost, tok_out=10, **kw)
ses(1.25, work_item_id=mine)
ses(0.5, work_item_id=retry)
ses(0.25, role="orchestrator", about_item=mine)
ses(None, work_item_id=mine, cost_est=0.125)
ses(9.0, work_item_id=other)
ses(7.0)
merge(wave_items(r))
tick()
r = e.goal_run()
assert r["state"] == "done", r
rows = e.store.query("SELECT * FROM goal_runs")
assert len(rows) == 1 and rows[0]["started"] == r["started"] and rows[0]["state"] == "done", rows
g = rows[0]
hand = e.store.query("SELECT SUM(s.cost_usd) c, COUNT(*) n FROM sessions s JOIN work_items w ON s.work_item_id = w.id "
                     "WHERE w.plan_id IN (%s)" % ",".join("?" * len(r["plans"])), tuple(r["plans"]))[0]
assert abs(g["cost_usd"] - (hand["c"] + 0.25)) < 1e-6 and abs(g["cost_usd"] - 2.0) < 1e-6, (g, hand)
assert g["unpriced"] == 3 and g["sessions"] == 6 and g["waves"] == 3 and abs(g["cost_est"] - 0.125) < 1e-9 and not g["est"], g
assert abs(e.goal_run_spend(r) - g["cost_usd"]) < 1e-6 and g["items_merged"] >= 3 and g["items_planned"] == 3, g
# An old database without the table opens and upgrades; its runs come back from the events, as estimates.
import sqlite3  # noqa: E402
from aos.store import Store  # noqa: E402
old = os.path.join(WORK, "old.db")
st = Store(old)
st.event("orchestrator", "goal run started: wave 1 planned with 4 item(s); left after it: x")
t0 = st.db.execute("SELECT MAX(ts) FROM events").fetchone()[0]
st.insert("sessions", role="implementer", provider="p", model="m", status="done", started=t0 + 1, cost_usd=2.5)
st.db.execute("INSERT INTO events (ts, kind, message) VALUES (?, 'orchestrator', 'goal run done: Epic 1, 2 wave(s)')",
              (t0 + 5,))
st.db.execute("DROP TABLE goal_runs")
st.db.execute("DELETE FROM kv WHERE k='goal_runs_backfilled'")
st.db.commit()
st.db.close()
st = Store(old)
b = st.query("SELECT * FROM goal_runs")
assert len(b) == 1 and b[0]["est"] == 1 and b[0]["state"] == "done" and b[0]["waves"] == 2 and b[0]["cost_usd"] == 2.5 \
    and b[0]["items_planned"] == 4, b
st.db.close()
st = Store(old)
assert len(st.query("SELECT * FROM goal_runs")) == 1, "the backfill runs once"
st.db.close()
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

# 7b. A wave's plan put off for a held provider is not a failed plan and is not planned again; stopping drops it.
plan("Work through Epic 9")
merge(wave_items(e.goal_run()))
e.store.kv_set("holds", json.dumps({"rec": {"kind": "limit", "until": time.time() + 3600, "what": "x"}}))
tick()
tick()
r = e.goal_run()
assert r["state"] == "planning" and not r.get("failures") and e._waiting_plan(), r
e.goal_run_action("stop")
assert e._waiting_plan() is None
e.store.kv_set("holds", "")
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

# 10. A plan given one part of an epic says done for that part but lists the rest of the epic: the rest
# wins. The run covers the whole epic, and AOS writes the next step from what is left.
if e.goal_run() and e.goal_run()["state"] in ("running", "planning"):
    e.goal_run_action("stop")
e.goal_run_action("dismiss")
e.goal_run_after_plan("Continue Epic 9: stories 9.1 and 9.2",
                      {"work_items": [], "next": {"done": True, "epic": "Epic 9", "remaining": ["9-3 through 9-5"],
                                                  "next_goal": ""}}, [1], 0)
r = e.goal_run()
assert r and r["state"] == "running" and not r["done"] and r["remaining"] == ["9-3 through 9-5"], r
assert r["next_goal"].startswith("The next wave of Epic 9") and "9-3 through 9-5" in r["next_goal"], r
assert GoalRunMixin._whole_goal(r).startswith("All of Epic 9, until nothing in it is left"), r
assert any("listed what is left" in x["message"] for x in e.state()["events"][:10])
assert GoalRunMixin._settled_next({"done": True, "remaining": []})["done"] is True
assert GoalRunMixin._settled_next({"done": False, "remaining": [], "next_goal": ""})["next_goal"] == ""
b = open(providers.__file__, encoding="utf-8").read()
assert "never only the part" in b and "name the whole epic as the goal" in b
e.goal_run_action("stop")
e.goal_run_action("dismiss")

# 11. Work without me with an empty queue: after idle_plan_minutes AOS asks for the project's next work;
# after idle_plan_limit such plans queue nothing it stops asking and says so, until work is planned again.
for it in e.store.query("SELECT id FROM work_items WHERE status IN ('queued','proposed')"):
    e.store.update("work_items", it["id"], status="cancelled")
c = e.cfg.data
c["goal_runs"] = {"enabled": True, "max_waves": 30, "max_stalled_waves": 2, "max_spend_usd": 0,
                  "idle_plan_minutes": 5, "idle_plan_limit": 2}
e.cfg.update(c)
asked = []
real_plan, e.plan = e.plan, lambda goal: asked.append(goal)
e.away = False
e.idle_tick()
assert not json.loads(e.store.kv_get(goalrun.IDLE_KV) or "null"), "not away: the idle check does nothing"
e.away = True
e.idle_tick()                                     # first look: the queue is empty from now
assert not asked
e.idle_tick()
assert not asked, "it waits idle_plan_minutes first"
st = json.loads(e.store.kv_get(goalrun.IDLE_KV))
st["since"] = time.time() - 6 * 60
e.store.kv_set(goalrun.IDLE_KV, json.dumps(st))
e.idle_tick()
assert asked == [goalrun.IDLE_GOAL], asked
assert "sprint or story status" in goalrun.IDLE_GOAL
e.goal_run_after_plan(goalrun.IDLE_GOAL, {"work_items": [], "next": {"done": True}}, [], 0)   # found nothing
for _ in range(2):                                # the second try, then the limit
    st = json.loads(e.store.kv_get(goalrun.IDLE_KV))
    st["since"] = time.time() - 6 * 60
    e.store.kv_set(goalrun.IDLE_KV, json.dumps(st))
    e.idle_tick()
assert len(asked) == 2, asked
st = json.loads(e.store.kv_get(goalrun.IDLE_KV))
assert st["stopped"] and st["tries"] == 2, st
ns = [x for x in e.needs_you() if x["kind"] == "idle_stopped"]
assert ns and "Nothing is left to do" in ns[0]["text"], ns
e.idle_tick()
assert len(asked) == 2, "stopped: no more idle plans"
# Work in the queue is not idle; a plan that queues work starts the count over.
busy = e.create_item("busy", "", "t", ["busy.py"], status="queued")
e.idle_reset()
e.idle_tick()
assert len(asked) == 2 and not json.loads(e.store.kv_get(goalrun.IDLE_KV))["since"], "queued work is not idle"
e.store.update("work_items", busy, status="merged")
e.goal_run_after_plan("something new", {"work_items": [], "next": {"done": True}}, [busy], 0)
assert json.loads(e.store.kv_get(goalrun.IDLE_KV))["tries"] == 0
e.idle_reset()
e.idle_tick()
assert len(asked) == 3, "Look for work again asks at once"
# A live goal run is not idle either: its own tick plans the next wave.
e.goal_run_after_plan("Work through Epic 10", {"work_items": [], "next": {"done": False, "epic": "Epic 10",
                      "remaining": ["10-2"], "next_goal": "Story 10-2"}}, [1], 0)
e.idle_reset()
e.idle_tick()
assert len(asked) == 3, "a goal run in progress is not idle"
e.away = False

# 12. A wave whose rest waits on its own chain leaves session slots idle: after STARVED_SECONDS the next wave
# is planned beside it, telling the orchestrator so. At most two waves run side by side.
e.goal_run_action("stop")
e.goal_run_action("dismiss")
for it in e.store.query("SELECT id FROM work_items WHERE status NOT IN ('merged','cancelled','reported')"):
    e.store.update("work_items", it["id"], status="cancelled")
top = e.store.query("SELECT MAX(id) m FROM work_items")[0]["m"]
x = e.create_item("story 11.1", "", "t", ["x.py"], status="needs_input")
y = e.create_item("story 11.1 wired", "", "t", ["y.py"], status="queued")
e.store.update("work_items", y, depends_on=[x])
e.goal_run_after_plan("Work through Epic 11", {"work_items": [], "next": {"done": False, "epic": "Epic 11",
                      "remaining": ["11-2", "11-3"], "next_goal": "Stories 11-2 and 11-3"}}, [x, y], top)
assert e.session_capacity() >= 1
asked.clear()
tick()                                            # starved from now: wait first
assert not asked and e.goal_run()["starved_since"], e.goal_run()
r = e.goal_run()
r["starved_since"] = time.time() - goalrun.STARVED_SECONDS - 1
e._save_run(r)
rv = e.create_item("in review", "", "t", ["r.py"], status="review")
tick()
assert not asked and not e.goal_run().get("starved_since"), "an item in review frees its dependents soon"
e.store.update("work_items", rv, status="merged")
tick()
r = e.goal_run()
r["starved_since"] = time.time() - goalrun.STARVED_SECONDS - 1
e._save_run(r)
tick()
assert len(asked) == 1 and "still in flight" in asked[0] and "beside it" in asked[0] and "Epic 11" in asked[0], asked
r = e.goal_run()
assert r["state"] == "planning" and r["prev_floor"] == top, r
z = e.create_item("story 11.2", "", "t", ["z.py"], status="needs_input")
e.goal_run_after_plan(asked[0], {"work_items": [], "next": {"done": False, "epic": "Epic 11", "remaining": ["11-3"],
                                                           "next_goal": "Story 11-3"}}, [z], y)
r = e.goal_run()
assert r["wave"] == 2 and r["state"] == "running" and r["floor"] == y and r["prev_floor"] == top, r
w = e.create_item("story 11.2 wired", "", "t", ["w.py"], status="queued")
e.store.update("work_items", w, depends_on=[z])
r["starved_since"] = time.time() - goalrun.STARVED_SECONDS - 1
e._save_run(r)
tick()
assert len(asked) == 1, "wave 1 is still in flight beside wave 2: no third wave"
for i in (x, y, z, w):
    e.store.update("work_items", i, status="merged")
tick()                                            # both settled: the next wave as usual
assert len(asked) == 2 and "Earlier waves are done" in asked[1], asked
e.plan = real_plan

# 12b. Free slots count per provider: the queued work waits for "rec", whose 2 slots are taken, while "oth" has
# 3 free. The old total (2 + 3 against 2 running) called that starved; a free slot on "rec" itself is.
for it in e.store.query("SELECT id FROM work_items WHERE status NOT IN ('merged','cancelled','reported')"):
    e.store.update("work_items", it["id"], status="cancelled")
c = e.cfg.data
c["providers"]["rec"]["max_concurrent"] = 2
c["providers"]["oth"] = dict(c["providers"]["rec"], max_concurrent=3)
c["task_types"]["o"] = dict(c["task_types"]["t"], tiers={t: {"provider": "oth", "model": "m"} for t in ("cheap", "mid", "top")})
e.cfg.update(c)
sx = e.create_item("slots 1", "", "t", ["sx.py"], status="needs_input")
sy = e.create_item("slots 1 wired", "", "t", ["sy.py"], status="queued")
e.store.update("work_items", sy, depends_on=[sx])
e._save_run = lambda r: None
starved = lambda: GoalRunMixin._wave_starved(e, {"starved_since": time.time() - goalrun.STARVED_SECONDS - 1},
                                               [("", e, 0, 0)], "('queued')")
e._per_provider = lambda: {"rec": 2}
assert not starved(), "no slot free on the provider the queued work goes to"
e._per_provider = lambda: {"rec": 1, "oth": 0}
assert starved(), "a free slot on its own provider"
del e._save_run, e._per_provider

# 13. The starting request goes to goal-run.md. From wave 2 on, a run with an epic names that file instead of
# pasting the request; a run without an epic pastes it, cut at 1,500 characters with the file's path.
if e.goal_run() and e.goal_run()["state"] in ("running", "planning"):
    e.goal_run_action("stop")
if e.goal_run():
    e.goal_run_action("dismiss")
START = "Work through Epic 12, part two of the list"
top = e.store.query("SELECT MAX(id) m FROM work_items")[0]["m"] or 0
e.goal_run_after_plan(START, {"work_items": [], "next": {"done": False, "epic": "Epic 12", "remaining": ["12-2"],
                      "next_goal": "Story 12-2"}}, [], top)
path = os.path.join(e.cfg.dir, "goal-run.md")
assert os.path.isfile(path), path
text = open(path, encoding="utf-8").read()
assert START in text and "Epic 12" in text and time.strftime("%Y-%m-%d") in text, text
tick()
wait(e, lambda: not e.planning)
b = calls()[-1]["brief"]
assert "This is wave 2" in b and "Epic 12" in b and "goal-run.md" in b, b[-1500:]
assert START not in b, "from wave 2 on, the starting request is not pasted when there is an epic"
e.goal_run_action("stop") if e.goal_run()["state"] in ("running", "planning") else None
e.goal_run_action("dismiss")

SHORT = "Fix the footer colour on one page."
LONG = "Fix the footer colour on every page of the site. " * 40      # about 1,900 characters
for goal in (SHORT, LONG):
    top = e.store.query("SELECT MAX(id) m FROM work_items")[0]["m"] or 0
    e.goal_run_after_plan(goal, {"work_items": [], "next": {"done": False, "remaining": ["the header"],
                          "next_goal": "The header"}}, [], top)
    assert e.goal_run()["epic"] == "", e.goal_run()
    assert open(path, encoding="utf-8").read().count(goal) == 1, "goal-run.md holds the whole request"
    tick()
    wait(e, lambda: not e.planning)
    b = calls()[-1]["brief"]
    assert "This is wave 2" in b and goal[:1500] in b, b[-1500:]
    if goal is LONG:
        assert goal not in b and "goal-run.md" in b, "a long request without an epic is cut, with the path"
    e.goal_run_action("stop") if e.goal_run()["state"] in ("running", "planning") else None
    e.goal_run_action("dismiss")

# The goal check: a single plan of 3 is checked once (2 is not); not met plans one more wave; met ends the run.
e.schedule = lambda: None                # the check's item is answered by hand
c["task_types"]["feature-review"] = dict(c["task_types"]["t"], produces="report")
e.cfg.update(c)
check = lambda: GoalRunMixin.goal_check_tick(e)
checks = lambda: e.store.query("SELECT * FROM work_items WHERE task_type='feature-review' ORDER BY id")


def single(pid, n, goal):
    ids = [e.create_item(f"{pid} {k}", task_type="t", status="merged", plan_of={"plan_id": pid, "plan_goal": goal})
           for k in range(n)]
    e._watch_plan(goal, None, pid, ids)
    check()


def answer(verdict):
    e.store.update("work_items", checks()[-1]["id"], status="reported", review=f"the footer is missing\n{verdict}")
    check()


def next_check():
    """Drive the run the check started until its next check is out."""
    n = len(checks())
    check()                                  # a waiting wave takes the run slot
    for _ in range(8):
        merge(e.store.query("SELECT * FROM work_items WHERE status='proposed'"))
        tick()
        wait(e, lambda: not e.planning)
        if len(checks()) > n:
            return
    raise AssertionError((e.goal_run(), e._checks()))


single("p2", 2, "Two things")
assert not checks() and not e._checks(), "a plan of 2 is not checked"
single("p3", 3, "Three things")
check()
assert len(checks()) == 1, "checked once"
answer("GOAL: not met")
next_check()
assert any("footer is missing" in x["brief"] for x in calls()), "the wave is planned from the findings"
answer("GOAL: met")
tick()
assert e.goal_run()["state"] == "done" and not e._checks() and len(checks()) == 2, (e.goal_run(), e._checks())

# Not met twice over: the card, and both of its buttons act.
single("q3", 3, "Other things")
answer("GOAL: not met")
for _ in range(2):
    next_check()
    answer("GOAL: not met")


def card():
    return [x for x in e.needs_you() if x["kind"] == "goal_unmet"]


assert card() and e.goal_run()["state"] == "unmet" and len(checks()) == 5, (e.goal_run(), e._checks())
tick()
check()
assert card() and len(checks()) == 5, "nothing more until you answer"
e.goal_run_action("another", card()[0]["check"])
next_check()
answer("GOAL: not met")
assert card(), e._checks()
e.goal_run_action("accept", card()[0]["check"])
assert not card() and not e._checks() and not e.goal_run(), (e._checks(), e.goal_run())

# A game project: wave 1 settles, its checks queue behind a busy lane for more than STARVED_SECONDS. No early
# plan while they are out; once they report, wave 1 is judged once and the next plan reads the verdicts. Wave
# 2's checks are its own; one failed and one cancelled do not hold the run, and a loop broken twice stops it.
for it in e.store.query("SELECT id FROM work_items WHERE status NOT IN ('merged','cancelled','reported')"):
    e.store.update("work_items", it["id"], status="cancelled")
for t in goalrun.GATE_TYPES:
    c["task_types"][t] = dict(c["task_types"]["t"], produces="report")
e.cfg.update(c)
e.packs_active = lambda: ["software", "game-unity"]
e.plan_types = lambda status=None: {t: {"in": True} for t in c["task_types"]}
e._why_waiting = lambda it, merged, per: "the unity lane is in use"
asked.clear()
e.plan = lambda goal: asked.append(goal)
top = e.store.query("SELECT MAX(id) m FROM work_items")[0]["m"]
f1 = e.create_item("story 14.1", "", "t", ["g1.py"], status="merged")
e.goal_run_after_plan("Work through Epic 14", {"work_items": [], "next": {"done": False, "epic": "Epic 14",
                      "remaining": ["14-2", "14-3"], "next_goal": "Story 14-2"}}, [f1], top)
checked = lambda: [x["message"] for x in e.state()["events"] if " checked" in x["message"] and "Epic" not in x["message"]]
seen = len(checked())


def gate_of(after):
    rows = e.store.query("SELECT id, task_type FROM work_items WHERE id > ? AND task_type IN "
                         "('integration-check','playtest','triage') ORDER BY id", (after,))
    for r in rows:
        e.store.update("work_items", r["id"], status="queued")
    return {r["task_type"]: r["id"] for r in rows}


tick()
gate = gate_of(f1)
assert list(gate) == ["integration-check", "playtest", "triage"] and not asked, (gate, e.goal_run())
for _ in range(2):
    r = e.goal_run()
    r["starved_since"] = time.time() - goalrun.STARVED_SECONDS - 1
    e._save_run(r)
    tick()
assert not asked, "no early plan while the wave's checks are out"
e.store.update("work_items", gate["integration-check"], status="reported", review="ROUTES: 1/1\nORPHANS: 0")
e.store.update("work_items", gate["playtest"], status="reported", review="LOOP: broken\nFUN: 4")
e.store.update("work_items", gate["triage"], status="reported", review="fix list")
tick()
assert len(checked()) - seen == 1 and "wave 1 checked" in checked()[0], checked()
assert len(asked) == 1 and "checked the game after wave 1" in asked[0] and "LOOP: broken" in asked[0], asked
f2 = e.create_item("story 14.2", "", "t", ["g2.py"], status="merged")
e.goal_run_after_plan(asked[0], {"work_items": [], "next": {"done": False, "epic": "Epic 14", "remaining": ["14-3"],
                                                           "next_goal": "Story 14-3"}}, [f2], gate["triage"])
tick()
gate2 = gate_of(f2)
assert list(gate2) == ["integration-check", "playtest", "triage"], "wave 2 gets checks of its own"
e.store.update("work_items", gate2["playtest"], status="reported", review="LOOP: broken\nFUN: 3")
e.store.update("work_items", gate2["triage"], status="cancelled")
e.store.update("work_items", gate2["integration-check"], status="failed")
tick()
assert len(checked()) - seen == 2 and "wave 2 checked" in checked()[0], checked()
r = e.goal_run()
assert r["state"] == "stopped" and "broken after wave 1 and again after wave 2" in r["why"], r
assert len(asked) == 1, asked
e.goal_run_action("dismiss")
# A wave that planned all three checks itself: they are judged in the tick that plans the next wave.
asked.clear()
top = e.store.query("SELECT MAX(id) m FROM work_items")[0]["m"]
own = [e.create_item("story 15.1", "", "t", ["g3.py"], status="merged")]
own += [e.create_item(f"wave check {t}", "", t, status="queued") for t in goalrun.GATE_TYPES]
for i, t in zip(own[1:], goalrun.GATE_TYPES):
    e.store.update("work_items", i, status="reported", review="LOOP: broken\nFUN: 2" if t == "playtest" else "done")
e.goal_run_after_plan("Work through Epic 15", {"work_items": [], "next": {"done": False, "epic": "Epic 15",
                      "remaining": ["15-2"], "next_goal": "Story 15-2"}}, own, top)
seen = len(checked())
tick()
assert len(checked()) - seen == 1 and "wave 1 checked" in checked()[0], checked()
assert len(asked) == 1 and "checked the game after wave 1" in asked[0] and "LOOP: broken" in asked[0], asked
e.goal_run_action("stop")
e.goal_run_action("dismiss")
e.plan = real_plan

e.stopped = True
print("goal runs: ok")
