"""The deadlock watchdog: queued items that can never start (a dependency cancelled, failed for good, missing,
itself stuck, or a circle) are found, given deadlock_minutes to resolve, put to the orchestrator once per dead
dependency, listed under Needs you when it cannot settle them, and no longer counted as progress by idle
planning and goal runs. The scheduler is off: ticks are driven by hand; the orchestrator is a fake script
(tests/fake_orchestrator.py) that answers a blocked dependency with the JSON in AOS_TEST_BLOCKED.
Run: python -m pytest tests/test_deadlock.py -q"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "deadlock")
PY = sys.executable

from aos.engine import Engine  # noqa: E402
from aos.goalrun import GoalRunMixin  # noqa: E402


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def git(*a):
    return subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
open(os.path.join(repo, "a.py"), "w").write("# a\n")
git("init", "-q", "-b", "main")
git("add", "-A")
git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
e.set_paused(True)
e.stop()                     # no scheduler: each test drives the steps itself
time.sleep(0.5)
if not e.cfg.trusted:
    e.trust(e.cfg.trust_info["sha"])
c = e.cfg.data
orch = [PY, "-X", "utf8", os.path.join(HERE, "fake_orchestrator.py")]
c["providers"]["fake"] = {"kind": "agent", "cmd": orch, "plan_cmd": orch, "prompt_via": "stdin", "local": False,
                          "max_concurrent": 99}
for tt in c["task_types"].values():
    tt["tiers"] = {t: {"provider": "fake", "model": "m"} for t in ("cheap", "mid", "top")}
c["orchestrator"] = {"provider": "fake", "model": "m"}
c["auto_approve_plans"] = True
c["base_branch"] = "main"
c["review"]["enabled"] = False
c["routing_log"] = ""
c["autonomy"]["deadlock_minutes"] = 10
e.cfg.update(c)
e.set_paused(False)          # a tick that asks the orchestrator does nothing while paused
planned = []
e.plan = lambda text: planned.append(text)       # planning is only noted: no orchestrator run for it


def item(title, depends_on=(), status="queued", **kw):
    return e.create_item(title, task_type="feature", files=[], depends_on=list(depends_on), status=status, **kw)


def reset():
    """Every item merged and the watchdog's memory cleared: a clean slate for the next test."""
    for r in e.store.query("SELECT id FROM work_items WHERE status NOT IN ('merged','cancelled')"):
        e.store.update("work_items", r["id"], status="cancelled")
    e.store.kv_set("deadlock", "")
    e.store.kv_set("goal_run", "")
    e.store.kv_set("idle_plan", "")
    e.consulting.clear()
    del planned[:]
    os.environ.pop("AOS_TEST_BLOCKED", None)
    e.away = False


def age():
    """Pretend every stuck item has been stuck for an hour."""
    st = json.loads(e.store.kv_get("deadlock") or "{}")
    st["seen"] = {k: time.time() - 3600 for k in st.get("seen", {})}
    e.store.kv_set("deadlock", json.dumps(st))


def tick_and_wait():
    e.deadlock_tick()
    end = time.time() + 60
    while e.consulting and time.time() < end:
        time.sleep(0.2)
    assert not e.consulting, "the consult did not finish"


def incident():
    """A (cancelled, latest attempt #a2) <- B <- C; D waits on a running item."""
    a = item("A base", status="failed")
    a2 = item("A base", status="cancelled", parent_id=a)
    e.store.update("work_items", a, status="retried")
    b = item("B uses A", [a])
    cc = item("C uses B", [b])
    return a, a2, b, cc


# ------------------------------------------------------------------ (a) finding them
def test_incident_chain_is_stuck_with_reasons():
    reset()
    a, a2, b, cc = incident()
    s = e.stuck_items()
    assert set(s) == {b, cc}, s
    assert s[b] == f"waits for #{a}, whose latest attempt #{a2} was cancelled", s[b]
    assert s[cc] == f"waits for #{b}, which can never start", s[cc]
    assert e.stuck_items() == s                                   # cached read gives the same answer


def test_waiting_on_a_question_or_a_running_item_is_not_stuck():
    reset()
    q = item("Asks", status="needs_input")
    r = item("Runs", status="running")
    done = item("Done", status="merged")
    w1, w2, w3 = item("w1", [q]), item("w2", [r]), item("w3", [done])
    assert e.stuck_items() == {}, e.stuck_items()
    e.store.update("work_items", r, status="failed")           # failed with no later attempt: now stuck
    s = e.stuck_items()
    assert set(s) == {w2} and "failed" in s[w2], s
    e.consulting.add(r)                                          # the orchestrator is on it: wait
    assert e.stuck_items() == {}, e.stuck_items()
    e.consulting.clear()
    retry = item("Runs", status="queued", parent_id=r)           # a later attempt takes over
    assert e.stuck_items() == {}, e.stuck_items()


def test_a_dependency_found_already_done_lets_dependents_start():
    """Epic 7: #533 failed, its retry said ALREADY DONE (no_changes: another item had merged the same files),
    and #534, which waited on #533, sat queued for ever."""
    reset()
    a = item("Wire scripts", status="retried")
    a2 = item("Wire scripts", status="no_changes", parent_id=a)
    b = item("Closeout", [a])
    assert e.stuck_items() == {}, e.stuck_items()
    from aos.deadlock import DEP_DONE
    merged = {r["id"] for r in e.store.query(f"SELECT id FROM work_items WHERE status IN {DEP_DONE}")}
    assert a2 in merged and e._chain_merged(a, merged)
    wait = e._why_waiting(e.store.get("work_items", b), merged, e._per_provider()) or ""
    assert f"#{a}" not in wait, wait


def test_cycles_and_missing_dependencies_are_stuck():
    reset()
    x = item("X")
    y = item("Y", [x])
    e.store.update("work_items", x, depends_on=[y])
    z = item("Z", [x])
    m = item("M", [99999])
    s = e.stuck_items()
    assert set(s) == {x, y, z, m}, s
    assert "dependency cycle" in s[x] and f"#{y}" in s[x] and "dependency cycle" in s[y], s
    assert s[z] == f"waits for #{x}, which can never start", s[z]
    assert "does not exist" in s[m], s[m]
    assert item("Fine") not in s


# ------------------------------------------------------------------ (b) the tick and the answers
def test_tick_waits_then_consults_once_per_root():
    reset()
    a, a2, b, cc = incident()
    os.environ["AOS_TEST_BLOCKED"] = json.dumps({"action": "ask_user", "reason": "not sure"})
    n = len(e.store.query("SELECT id FROM consults"))
    e.deadlock_tick()
    assert not e.consulting and len(e.store.query("SELECT id FROM consults")) == n, "asked before the delay"
    age()
    tick_and_wait()
    rows = e.store.query("SELECT * FROM consults WHERE situation='blocked_dependency'")
    assert len(rows) == 1 and rows[0]["item_id"] == a2, rows
    assert any(f"deadlock: #{b}, #{cc} can never start" in ev["message"] for ev in e.state()["events"]), \
        [ev["message"] for ev in e.state()["events"][:10]]
    tick_and_wait()
    tick_and_wait()
    assert len(e.store.query("SELECT id FROM consults WHERE situation='blocked_dependency'")) == 1, "asked again"
    assert e.store.get("work_items", a2)["status"] == "cancelled"        # ask_user changed nothing
    assert {x["item"] for x in e.needs_you() if x["kind"] == "blocked_dependency"} == {b, cc}


def test_a_second_dead_item_of_a_consulted_root_gets_a_card():
    """A (retried) <- A2 (cancelled, consulted) <- A3 (failed): the root was consulted already, so A3 gets its
    card without a second consult, and the next tick reaches the unasked group behind it (P waits on Q)."""
    reset()
    a, a2, b, cc = incident()
    os.environ["AOS_TEST_BLOCKED"] = json.dumps({"action": "ask_user", "reason": "not sure"})
    e.deadlock_tick()
    age()
    tick_and_wait()                                                # consulted about A2
    a3 = item("A base", status="failed", parent_id=a2)
    q = item("Q", status="cancelled")
    p = item("P waits on Q", [q])
    e.deadlock_tick()                                              # notes when A3 and P were first seen
    age()
    e.deadlock_tick()                                              # root consulted: A3 is asked, no consult
    assert a3 in e._deadlock_state()["asked"], e._deadlock_state()
    assert {x["item"] for x in e.needs_you() if x["kind"] == "blocked_dependency"} == {b, cc}
    tick_and_wait()                                                # the next tick reaches Q's group
    rows = e.store.query("SELECT * FROM consults WHERE situation='blocked_dependency' AND item_id=?", (q,))
    assert len(rows) == 1, rows


def test_answer_retry_starts_a_new_attempt():
    reset()
    a, a2, b, cc = incident()
    os.environ["AOS_TEST_BLOCKED"] = json.dumps({"action": "retry", "reason": "still needed", "tier": "mid"})
    e.deadlock_tick()
    age()
    tick_and_wait()
    new = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (a2,))
    assert len(new) == 1 and new[0]["status"] == "queued" and new[0]["tier"] == "mid", new
    assert e.stuck_items() == {}, e.stuck_items()                  # B and C wait on a live attempt now


def test_answer_drop_dependency_unblocks_dependents():
    reset()
    a, a2, b, cc = incident()
    os.environ["AOS_TEST_BLOCKED"] = json.dumps({"action": "drop_dependency", "reason": "done elsewhere"})
    e.deadlock_tick()
    age()
    tick_and_wait()
    assert e.store.get("work_items", b)["depends_on"] == [], e.store.get("work_items", b)
    assert e.store.get("work_items", cc)["depends_on"] == [b]
    assert e.stuck_items() == {}, e.stuck_items()
    assert e.store.get("work_items", b)["status"] == "queued"


def test_answer_drop_cancels_dependents():
    reset()
    a, a2, b, cc = incident()
    os.environ["AOS_TEST_BLOCKED"] = json.dumps({"action": "drop", "reason": "not worth it"})
    e.deadlock_tick()
    age()
    tick_and_wait()
    for x in (b, cc):
        it = e.store.get("work_items", x)
        assert it["status"] == "cancelled" and f"#{a2}" in it["notes"], it
    assert e.stuck_items() == {}


def test_answer_split_repoints_dependents():
    reset()
    a, a2, b, cc = incident()
    parts = [{"title": f"Part {n}", "description": "d", "files": [f"{n}.py"]} for n in "pq"]
    os.environ["AOS_TEST_BLOCKED"] = json.dumps({"action": "split", "reason": "too big", "items": parts})
    e.deadlock_tick()
    age()
    tick_and_wait()
    made = [r["id"] for r in e.store.query("SELECT id FROM work_items WHERE title LIKE 'Part %' ORDER BY id")]
    assert len(made) == 2, made
    assert e.store.get("work_items", b)["depends_on"] == [made[-1]], e.store.get("work_items", b)
    assert e.stuck_items() == {}, e.stuck_items()


def test_an_unusable_answer_goes_to_the_user():
    reset()
    a, a2, b, cc = incident()
    os.environ["AOS_TEST_BLOCKED"] = json.dumps({"action": "teleport", "reason": "?"})
    e.deadlock_tick()
    age()
    tick_and_wait()
    assert e.store.get("work_items", a2)["status"] == "cancelled"
    assert {x["item"] for x in e.needs_you() if x["kind"] == "blocked_dependency"} == {b, cc}


# ------------------------------------------------------------------ (c) Needs you
def test_needs_you_lists_stuck_items_when_no_consult_runs():
    reset()
    a, a2, b, cc = incident()
    assert not [x for x in e.needs_you() if x["kind"] == "blocked_dependency"], "listed before the orchestrator asked"
    c = e.cfg.data
    c["autonomy"]["deadlock_minutes"] = 0                          # watchdog off: the safety net still lists them
    e.cfg.update(c)
    try:
        got = {x["item"]: x for x in e.needs_you() if x["kind"] == "blocked_dependency"}
        assert set(got) == {b, cc}, got
        assert got[b]["text"].startswith(f"#{b} B uses A can never start: waits for #{a}, whose latest attempt "
                                         f"#{a2} was cancelled."), got[b]["text"]
        assert "Retry the dependency, edit or cancel this item." in got[b]["text"]
        assert got[b]["key"] != got[cc]["key"]
        e.consulting.add(a2)                                       # a consult is running: hidden meanwhile
        assert not [x for x in e.needs_you() if x["kind"] == "blocked_dependency"]
    finally:
        e.consulting.clear()
        c["autonomy"]["deadlock_minutes"] = 10
        e.cfg.update(c)
    m = item("Lost", [99999])                                     # nothing to ask about: listed at once
    assert [x for x in e.needs_you() if x["kind"] == "blocked_dependency" and x["item"] == m]


# ------------------------------------------------------------------ (d) not progress
def test_idle_plan_runs_when_the_only_queued_items_are_stuck():
    reset()
    incident()
    e.away = True
    e.store.kv_set("idle_plan", json.dumps({"since": time.time() - 3600, "tries": 0, "pending": "", "stopped": 0}))
    GoalRunMixin.idle_tick(e)
    assert len(planned) == 1, planned
    reset()
    a = item("Live", status="running")
    item("Waits for live", [a])
    e.away = True
    e.store.kv_set("idle_plan", json.dumps({"since": time.time() - 3600, "tries": 0, "pending": "", "stopped": 0}))
    GoalRunMixin.idle_tick(e)
    assert not planned, "a running item is progress"


def _run(floor):
    return {"goal": "g", "epic": "", "wave": 1, "floor": floor, "state": "running", "pending": "",
            "started": time.time(), "stalls": 0, "failures": 0, "retry_at": 0, "why": "", "done": False,
            "remaining": ["more"], "next_goal": "the rest"}


def test_goal_run_plans_next_wave_when_the_remainder_is_stuck():
    reset()
    floor = max([r["id"] for r in e.store.query("SELECT id FROM work_items")] or [0])
    a, a2, b, cc = incident()
    e._save_run(_run(floor))
    GoalRunMixin.goal_run_tick(e)
    assert len(planned) == 1 and "wave 2" in planned[0].lower(), planned
    r = e.goal_run()
    assert r["stalls"] == 1, r                                     # the wave merged nothing: it counts as a stall


def test_goal_run_waits_while_a_running_item_holds_the_wave():
    reset()
    floor = max([r["id"] for r in e.store.query("SELECT id FROM work_items")] or [0])
    a = item("Running", status="running")
    stuck_dep = item("Dead", status="cancelled")
    w = item("Wait dead", [stuck_dep])
    run = _run(floor)
    e._save_run(run)
    GoalRunMixin.goal_run_tick(e)
    assert not planned, "a running item is in flight"


def test_a_done_goal_run_with_stuck_work_stops_instead():
    """The last wave says done, but some of its work can never start: the run waits for the watchdog, then
    stops naming that work, instead of ending as done (Epic 7's closeout was left behind that way)."""
    reset()
    floor = max([r["id"] for r in e.store.query("SELECT id FROM work_items")] or [0])
    a, a2, b, cc = incident()
    run = dict(_run(floor), done=True, remaining=[], next_goal="")
    e._save_run(run)
    e.away = True
    GoalRunMixin.goal_run_tick(e)
    assert e.goal_run()["state"] == "running", "ended before the watchdog had its say"
    os.environ["AOS_TEST_BLOCKED"] = json.dumps({"action": "ask_user", "reason": "not sure"})
    e.deadlock_tick()
    age()
    tick_and_wait()                                                # asked; the orchestrator left it to you
    GoalRunMixin.goal_run_tick(e)
    r = e.goal_run()
    assert r["state"] == "stopped" and f"#{b} B uses A can never start" in r["why"], r
    ns = [x for x in e.needs_you() if x["kind"] == "goal_run"]
    assert ns and "Goal run stopped" in ns[0]["text"], ns


def test_a_done_goal_run_stops_when_the_watchdog_never_asks():
    reset()
    floor = max([r["id"] for r in e.store.query("SELECT id FROM work_items")] or [0])
    a, a2, b, cc = incident()
    e._save_run(dict(_run(floor), done=True, remaining=[], next_goal=""))
    e.deadlock_tick()                                              # notes when they were first seen
    GoalRunMixin.goal_run_tick(e)
    assert e.goal_run()["state"] == "running"
    age()                                                          # an hour on: past deadlock_minutes and the grace
    GoalRunMixin.goal_run_tick(e)
    assert e.goal_run()["state"] == "stopped", e.goal_run()


def test_a_done_goal_run_without_stuck_work_ends_done():
    reset()
    floor = max([r["id"] for r in e.store.query("SELECT id FROM work_items")] or [0])
    item("Merged", status="merged")
    e._save_run(dict(_run(floor), done=True, remaining=[], next_goal=""))
    GoalRunMixin.goal_run_tick(e)
    assert e.goal_run()["state"] == "done", e.goal_run()


# ------------------------------------------------------------------ (e) no change without stuck items
def test_goal_runs_unchanged_without_stuck_items():
    reset()
    floor = max([r["id"] for r in e.store.query("SELECT id FROM work_items")] or [0])
    a = item("Running", status="running")
    b = item("After", [a])
    e._save_run(_run(floor))
    assert e.stuck_items() == {}
    GoalRunMixin.goal_run_tick(e)
    assert not planned, "the wave is in flight"
    e.store.update("work_items", a, status="merged")
    e.store.update("work_items", b, status="merged")
    GoalRunMixin.goal_run_tick(e)
    assert len(planned) == 1, planned
    n = len(e.store.query("SELECT id FROM consults"))
    e.deadlock_tick()
    assert len(e.store.query("SELECT id FROM consults")) == n, "nothing stuck: no orchestrator call"


if __name__ == "__main__":
    import traceback
    failed = 0
    for name, fn in [(k, v) for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]:
        try:
            fn()
            print("PASS", name)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    print(f"{failed} failed" if failed else "all passed")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1 if failed else 0)
