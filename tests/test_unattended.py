"""Work that goes on with nobody at the screen: an item left running by a finish that was cut short is finished
(or tried again), chat suggestions the settings allow are carried out without a click, a ready item whose files
hold queued work merges at once, and the plan's contract warning can be satisfied, acted on and dismissed.
Run: python tests/test_unattended.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import contracts  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "unattended")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):              # the worktrees of an earlier run lie beside the repos
    shutil.rmtree(WORK, onexc=force)


def wait(cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.2)
    raise AssertionError("timed out")


def make(name):
    """An engine whose scheduler is off: each test drives the steps itself."""
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    with open(os.path.join(repo, "a.py"), "w") as f:
        f.write("# a\n")
    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"],
                ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"]):
        subprocess.run(["git", *cmd], cwd=repo, check=True, capture_output=True)
    before = set(threading.enumerate())
    e = Engine(repo)
    e.stop()
    for th in set(threading.enumerate()) - before:
        if getattr(th, "_target", None) == e._loop:
            th.join(60)                    # the scheduler's last round: it must not see stopped go off again
            assert not th.is_alive()
    e.stopped = False
    c = e.cfg.data
    c["providers"]["fake"] = {"kind": "text", "cmd": [sys.executable, os.path.join(HERE, "fake_agent.py"), "0.1"],
                              "prompt_via": "stdin", "local": False, "max_concurrent": 9}
    f = {"provider": "fake", "model": "m"}
    c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.1, "ram_gb": 0.1, "vram_gb": 0,
                             "tiers": {"cheap": f, "mid": f, "top": f}}}
    c["review"]["enabled"] = False
    c["routing_log"] = ""
    c["test_command"] = "python -c pass"
    c["batch"].update({"auto": True, "min_items": 3, "max_wait_minutes": 30})
    e.cfg.update(c)
    return e


def row(e, status, files=(), deps=(), **kw):
    now = time.time()
    return e.store.insert("work_items", title=kw.pop("title", f"{status} item"), task_type="t", status=status,
                          files=list(files), depends_on=list(deps), created=now, updated=now, **kw)


def status(e, i):
    return e.store.get("work_items", i)["status"]


def test_a_cut_short_finish_is_completed():
    e = make("orphan")
    i = e.create_item("add fa", "", "t", ["a.py"])
    # Asked again until it starts: a busy computer can leave no room for the session at first.
    wait(lambda: (status(e, i) == "queued" and e.schedule()) or status(e, i) == "ready", 90)
    # As a restart left it: the session is recorded as done, the item never moved on.
    e.store.update("work_items", i, status="running", ready_at=None)
    e.orphan_tick()
    assert status(e, i) == "running", "a finish may still be in its last steps: not at once"
    e._orphan_seen[i] -= 500
    e.orphan_tick()
    wait(lambda: status(e, i) == "ready")
    wait(lambda: not e._finishing)
    # The second time the same finish is not trusted: the item is tried again from that work.
    e.store.update("work_items", i, status="running")
    e.orphan_tick(after=0)
    kid = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (i,))
    assert kid and status(e, i) != "running" and kid[0]["start_from"], kid
    # At startup it is found at once.
    e.store.update("work_items", kid[0]["id"], status="running", session_id=None)
    e._recover()
    assert status(e, kid[0]["id"]) != "running"


def test_b_a_working_or_finishing_session_is_left_alone():
    e = make("live")
    i = row(e, "running")
    s = e.store.insert("sessions", role="implementer", work_item_id=i, provider="fake", model="m", status="running", started=time.time())
    e.store.update("work_items", i, session_id=s)
    e.orphan_tick(after=0)
    e.store.update("sessions", s, status="done")
    e._finishing.add(s)
    e.orphan_tick(after=0)
    assert status(e, i) == "running"


def say(e, *actions, ts=None, who="orchestrator"):
    acts, _ = e._talk_actions(list(actions))
    m = {"who": who, "text": "x", "ts": ts or time.time()}
    e._save_orch_chat(e._orch_chat() + [dict(m, actions=acts) if acts else m])


def states(e):
    return [a["status"] for m in e._orch_chat() for a in m.get("actions", [])]


def test_c_chat_suggestions():
    e = make("chat")
    ran, planned = [], []
    e.run_batch = lambda: ran.append(1) or 7
    e.plan = planned.append
    row(e, "ready", ready_at=time.time())
    row(e, "running")
    # Automatic batches on: a merge needs no click, a plan does.
    say(e, {"type": "merge"}, {"type": "plan", "goal": "g"})
    e.chat_actions_tick()
    assert ran == [1] and not planned and states(e) == ["done", "pending"]
    # Away: the plan too, but never a cancel or a pause.
    e.away = True
    say(e, {"type": "cancel", "item": 1}, {"type": "pause"})
    e.chat_actions_tick()
    assert planned == ["g"] and states(e) == ["done", "done", "pending", "pending"] and not e.paused
    # Not while paused, not an old one, and not one you have answered since.
    e._save_orch_chat([])
    say(e, {"type": "plan", "goal": "old"}, ts=time.time() - 7200)
    e.chat_actions_tick()
    e._save_orch_chat([])
    say(e, {"type": "plan", "goal": "answered"})
    say(e, who="you")
    e.chat_actions_tick()
    e._save_orch_chat([])
    say(e, {"type": "plan", "goal": "later"})
    e.paused = True
    e.chat_actions_tick()
    assert planned == ["g"]
    # One that cannot run now is tried again.
    e.paused = False

    def busy(goal):
        raise ValueError("the orchestrator is already planning")
    e.plan = busy
    e.chat_actions_tick()
    assert states(e) == ["pending"]
    e.plan = planned.append
    e.chat_actions_tick()
    assert planned == ["g", "later"] and states(e) == ["done"]
    # Automatic batches off and not away: everything waits for the click.
    e.away = False
    e.cfg.data["batch"]["auto"] = False
    e._save_orch_chat([])
    say(e, {"type": "merge"})
    e.chat_actions_tick()
    assert ran == [1] and states(e) == ["pending"]


def test_d_a_merge_that_frees_files_does_not_wait():
    e = make("locks")
    ran = []
    e.run_batch = lambda: ran.append(1)
    row(e, "ready", ["x.py"], ready_at=time.time())
    busy = row(e, "running", ["y.py"])
    e.maybe_auto_batch()
    assert not ran
    both = row(e, "queued", ["x.py", "y.py"])
    e.maybe_auto_batch()
    assert not ran, "the running item holds it too: merging would not free it"
    row(e, "queued", ["x.py"], deps=[busy])
    e.maybe_auto_batch()
    assert not ran, "it waits on running work as well"
    e.store.update("work_items", both, files=["x.py"])
    e.maybe_auto_batch()
    assert ran


def test_e_contract_warning():
    c = {"name": "seed-arg", "kind": "env", "owner": "tests", "used_by": ["tests"], "change": "with-users",
         "files": ["Game/Tests/Evidence.cs"], "doc": "d.md", "evidence": ""}
    own = [{"id": 1, "files": ["Game/Tests/Evidence.cs"]}]
    assert contracts.plan_check([c], own) == [], "a module name is matched by its folder"
    ui = dict(c, used_by=["ui"])
    assert len(contracts.plan_check([ui], own)) == 1
    assert contracts.plan_check([ui], own + [{"id": 2, "files": ["Game/UI/Card.cs"]}]) == []
    assert len(contracts.plan_check([dict(c, used_by=["web/**"])], own)) == 1

    e = make("contracts")
    e.contracts_list = lambda: [ui]
    plan = {"work_items": [{"title": "kit", "files": ["Game/Tests/Evidence.cs"]}, {"title": "other", "files": ["b"]}]}
    assert len(e.contracts_plan_check(plan)) == 1
    assert e.contracts_plan_check(dict(plan, contract_notes={"seed-arg": "the argument works as before"})) == []
    kit, other = row(e, "queued", title="kit"), row(e, "queued", title="other")
    e.contracts_plan_done(plan, [kit, other], 1)
    w = e.contracts_status()["plan_warning"]
    assert w["items"] == [kit] and "Contract warning" not in (e.store.get("work_items", other)["notes"] or "")
    e.store.update("work_items", kit, status="merged")
    assert e.contracts_status()["plan_warning"] is None, "gone once its item is merged"
    e.store.update("work_items", kit, status="queued")
    asked = []
    e.plan = asked.append
    e.contracts_plan_warning("plan")
    assert len(asked) == 1 and f"#{kit}" in asked[0] and e.contracts_status()["plan_warning"] is None
    e.contracts_plan_done(plan, [kit, other], 1)
    e.contracts_plan_warning("dismiss")
    assert len(asked) == 1 and not json.loads(e.store.kv_get("contracts:plan_warning") or "null")


if __name__ == "__main__":
    for name, fn in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
        fn()
        print("OK", name)
    sys.stdout.flush()
    os._exit(0)
