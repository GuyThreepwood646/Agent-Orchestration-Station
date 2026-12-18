"""A session started while AOS restarts gets its prompt, a log that holds no result is not a success, a session
whose prompt never arrived is retried as an infrastructure fault, and a start that fails after its session row
was made gives back the row, worktree, branch and dev server.
Run: python tests/test_start_hardening.py"""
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
from aos import engine, providers  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "start_hardening")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)

HEADER = "$ claude -p --model m\n(cwd x)\n\n"
NO_PROMPT = "Error: Input must be provided either through stdin or as a prompt argument when using --print\n"


def wait(cond, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.1)
    raise AssertionError("timed out")


def make(name):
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
            th.join(60)
    assert not e._closed, "an idle stop outside a restart leaves the engine usable"
    e.stopped = False
    c = e.cfg.data
    c["providers"]["fake"] = {"kind": "text", "cmd": [sys.executable, os.path.join(HERE, "fake_agent.py"), "0.1"],
                              "prompt_via": "stdin", "local": False, "max_concurrent": 9}
    f = {"provider": "fake", "model": "m"}
    c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.1, "ram_gb": 0.1, "vram_gb": 0,
                             "tiers": {"cheap": f, "mid": f, "top": f}}}
    c["review"]["enabled"] = False
    c["routing_log"] = ""
    e.cfg.update(c)
    return e


def item(e, **kw):
    now = time.time()
    return e.store.insert("work_items", title="an item", task_type="t", status="queued", files=["a.py"],
                          depends_on=[], created=now, updated=now, **kw)


NEED = {"cpu": 0.1, "ram": 0.1, "vram": 0}


def test_a_exit_judgement():
    json_prov = {"cmd": ["claude", "-p", "--output-format", "stream-json"]}
    assert providers.reports_json(json_prov)
    assert providers.reports_json({"cmd": ["codex", "exec", "--json"]})
    assert providers.reports_json({"cmd": ["agy", "--output-format", "json"]})
    assert not providers.reports_json({"cmd": ["ollama", "run", "m"]})
    plain = HEADER + "some words\n"
    cut = HEADER + '{"type":"system","session_id":"c1"}\n'
    done = HEADER + '{"type":"result","result":"ok","is_error":false}\n'
    assert Engine._judge_exit(plain, False) == 0, "a plain-text CLI that printed something finished"
    assert Engine._judge_exit(plain, True) == 1, "a JSON CLI whose log holds no result did not finish"
    assert Engine._judge_exit(HEADER + NO_PROMPT, True) == 1
    assert Engine._judge_exit(cut, True) == 1
    assert Engine._judge_exit(done, True) == 0
    assert Engine._judge_exit(HEADER, False) == 1


def test_b_prompt_never_arrived():
    assert providers.prompt_never_arrived(HEADER + NO_PROMPT)
    assert not providers.prompt_never_arrived(HEADER + '{"type":"result","result":"Error: Input must be provided '
                                              'either through stdin or as a prompt argument"}\n')
    assert not providers.prompt_never_arrived(HEADER + "Some report about a different error\n")
    assert not providers.prompt_never_arrived(HEADER)


BIG = "x" * 5_000_000           # too big for the pipe: delivery takes as long as the child takes to read it
SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]


def test_c_prompt_delivery_is_work_in_flight():
    e = make("feed")
    log = os.path.join(WORK, "feed.log")
    code = "import sys,time; time.sleep(2); sys.stdin.read()"
    proc = e._spawn(900, [sys.executable, "-c", code], WORK, log, BIG, None, {})
    e.procs.pop(900)
    assert not e.drained(), "delivery counts as work in flight"
    wait(e.drained)
    proc.wait()
    # A CLI that dies without reading must not hold it for ever.
    proc = e._spawn(901, SLEEP, WORK, log, BIG, None, {})
    e.procs.pop(901)
    assert not e.drained()
    proc.kill()
    wait(e.drained)
    assert not e._feeds
    # Nor one that lives and never reads: it is waited for STOP_WAIT seconds.
    keep, engine.STOP_WAIT = engine.STOP_WAIT, 1
    try:
        proc = e._spawn(903, SLEEP, WORK, log, BIG, None, {})
        e.procs.pop(903)
        assert not e.drained()
        wait(e.drained, 10)
    finally:
        engine.STOP_WAIT = keep
        proc.kill()
    wait(lambda: not e._feeds)


def test_c2_stop_waits_for_delivery_then_starts_nothing():
    e = make("stopfeed")
    log = os.path.join(WORK, "stopfeed.log")
    code = "import sys,time; time.sleep(2); sys.stdin.read()"
    proc = e._spawn(900, [sys.executable, "-c", code], WORK, log, BIG, None, {})
    e.stop()
    assert not e._feeds, "stop() returns once the prompt is delivered"
    proc.wait()
    try:
        e._spawn(902, [sys.executable, "-c", "pass"], WORK, log, "x", None, {})
        raise AssertionError("a process that nobody would feed was started")
    except RuntimeError:
        pass
    assert not e._feeds


def test_c3_stop_waits_for_a_start_that_has_no_process_yet():
    e = make("stopstart")
    done = []
    inside = threading.Event()

    def starting():
        with e._critical():
            inside.set()
            time.sleep(1)
            done.append(True)

    threading.Thread(target=starting, daemon=True).start()
    inside.wait(10)
    e.stop()
    assert done and e._closed


def test_c4_an_adopted_json_session_with_no_result_is_not_a_success():
    e = make("adopted")
    e.cfg.data["providers"]["fake"]["cmd"] = ["fake", "--output-format", "stream-json"]
    log = os.path.join(WORK, "adopted.log")
    with open(log, "w") as f:
        f.write(HEADER + "some words\n")
    sid = e.store.insert("sessions", role="implementer", provider="fake", model="m", status="running",
                         log_path=log, started=time.time())
    got = []
    e._finish_guarded = lambda s, code: got.append(code)
    e._wait_session(sid, engine._Adopted(999999, False))
    assert got == [1], got


def test_d_a_session_that_never_got_its_prompt_is_retried_without_a_round():
    e = make("noprompt")
    i = item(e)
    log = os.path.join(WORK, "noprompt.log")
    with open(log, "w") as f:
        f.write(HEADER + NO_PROMPT)
    now = time.time()
    sid = e.store.insert("sessions", role="implementer", work_item_id=i, provider="fake", model="m", status="running",
                         log_path=log, started=now)
    e.store.update("work_items", i, status="running", session_id=sid)
    e._finish_session(sid, 1)
    kids = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (i,))
    assert kids and kids[0]["tier_reason"].startswith("infra retry"), [k["tier_reason"] for k in kids]
    assert e.store.get("sessions", sid)["status"] == "failed"
    assert kids[0]["tier"] == "cheap" and kids[0]["round"] == 1


def _start_failing(e, i, res=None):
    e._open_scratch = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    row = e.store.get("work_items", i)
    try:
        e.start_session(row, ("fake", "m", "cheap"), NEED, None)
    except RuntimeError as err:
        assert "boom" in str(err), "the original error is the one raised"
        return
    raise AssertionError("the start should have failed")


def test_d2_a_resumed_conversation_survives_a_lost_prompt():
    e = make("noprompt_resume")
    wt, base = _earlier(e)
    asked = "do it\n\n## Your question and the answer\nYou asked: which?\nThe user answered: blue"
    i = item(e, description=asked)
    log = os.path.join(WORK, "noprompt_resume.log")
    with open(log, "w") as f:
        f.write(HEADER + NO_PROMPT)
    sid = e.store.insert("sessions", role="implementer", work_item_id=i, provider="fake", model="m", status="running",
                         log_path=log, started=time.time(), worktree=wt, branch="agent/earlier", base_commit=base,
                         conversation_id="c1")
    e.store.update("work_items", i, status="running", session_id=sid)
    e._finish_session(sid, 1)
    kid = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (i,))[0]
    res = json.loads(kid["resume"])
    assert (res["conv"], res["worktree"], res["branch"]) == ("c1", wt, "agent/earlier"), res
    assert os.path.isdir(wt), "the worktree it resumes is kept"
    assert kid["description"] == asked, "the conversation is still sent the answer"


def _earlier(e):
    """A worktree an earlier session left, as an answered question resumes it."""
    wt = os.path.join(e.cfg.worktree_root, "earlier")
    subprocess.run(["git", "worktree", "add", "-q", "-b", "agent/earlier", wt, "main"], cwd=e.repo, check=True)
    base = subprocess.run(["git", "rev-parse", "main"], cwd=e.repo, capture_output=True, text=True).stdout.strip()
    return wt, base


def test_e_a_failed_start_gives_everything_back():
    e = make("failstart")
    i = item(e)
    _start_failing(e, i)
    s = e.store.query("SELECT * FROM sessions WHERE work_item_id=?", (i,))[0]
    assert s["status"] == "failed" and s["ended"], "the row no longer holds a slot"
    assert not e.live_sessions()
    assert e.store.get("work_items", i)["session_id"] == s["id"]
    assert not os.path.isdir(os.path.join(e.cfg.worktree_root, f"s{s['id']}-item{i}")), "the worktree is removed"
    branches = subprocess.run(["git", "branch", "--list", "agent/*"], cwd=e.repo, capture_output=True, text=True).stdout
    assert not branches.strip(), "the branch is removed: " + branches


def test_f_a_resumed_worktree_is_left_and_the_retry_resumes():
    e = make("failresume")
    wt, base = _earlier(e)
    res = {"provider": "fake", "model": "m", "conv": "c1", "worktree": wt, "branch": "agent/earlier",
           "base_commit": base}
    asked = "do it\n\n## Your question and the answer\nYou asked: which?\nThe user answered: blue"
    i = item(e, resume=json.dumps(res), description=asked)
    _start_failing(e, i)
    assert os.path.isdir(wt), "an earlier worktree is not ours to remove"
    assert e.store.get("work_items", i)["resume"] == json.dumps(res), "the answered item keeps its way back"
    e._failed(e.store.get("work_items", i), "could not start: boom", "infra")
    kid = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (i,))[0]
    assert json.loads(kid["resume"]) == dict(res, item=i), "the infrastructure retry resumes the conversation"
    assert kid["description"] == asked, "the conversation is still sent the answer"


def test_g_a_start_removes_only_what_it_made():
    e = make("notmine")
    i = item(e)
    nxt = 1 + (e.store.query("SELECT MAX(id) m FROM sessions")[0]["m"] or 0)
    branch = f"agent/{i}-s{nxt}-an-item"
    subprocess.run(["git", "branch", branch, "main"], cwd=e.repo, check=True)
    try:
        e.start_session(e.store.get("work_items", i), ("fake", "m", "cheap"), NEED, None)
        raise AssertionError("the branch is taken: the start should fail")
    except Exception as err:
        assert "already exists" in str(err), err
    left = subprocess.run(["git", "branch", "--list", branch], cwd=e.repo, capture_output=True, text=True).stdout
    assert left.strip(), "a branch that was there before is not removed"
    # Nor another's worktree that already sits where this start's would go.
    j = item(e)
    nxt = 1 + e.store.query("SELECT MAX(id) m FROM sessions")[0]["m"]
    wt = os.path.join(e.cfg.worktree_root, f"s{nxt}-item{j}")
    subprocess.run(["git", "worktree", "add", "-q", "-b", "agent/other", wt, "main"], cwd=e.repo, check=True)
    try:
        e.start_session(e.store.get("work_items", j), ("fake", "m", "cheap"), NEED, None)
        raise AssertionError("the folder is taken: the start should fail")
    except Exception as err:
        assert "already exists" in str(err), err
    assert os.path.isfile(os.path.join(wt, "a.py")), "a worktree that was there before is not removed"


def test_h_a_failure_after_the_process_started_stops_it():
    e = make("latefail")
    i = item(e)
    e.cfg.data["providers"]["fake"]["cmd"] = SLEEP
    started = []
    real = e._spawn

    def spawn(*a, **k):
        started.append(real(*a, **k))
        raise RuntimeError("late")

    e._spawn = spawn
    try:
        e.start_session(e.store.get("work_items", i), ("fake", "m", "cheap"), NEED, None)
        raise AssertionError("the start should have failed")
    except RuntimeError as err:
        assert "late" in str(err)
    started[0].wait(20)
    assert not e.procs


if __name__ == "__main__":
    for name, fn in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
        fn()
        print("OK", name)
    sys.stdout.flush()
    os._exit(0)
