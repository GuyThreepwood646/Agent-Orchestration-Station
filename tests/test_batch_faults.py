"""A batch blames an item only for what is the item's: each failing item gets its own run's output, a base that
fails alone, a timeout or a busy tool is not blamed on anyone, a failure is run once more, and a moved base or
files in the way set no timed hold. Real batch code on a throwaway repo, with a check script that counts runs.
Run: python tests/test_batch_faults.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import telegram  # noqa: E402
from aos.engine import Engine, _excerpt  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "batch_faults")
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@t"}
# The check names every file it runs with and counts its runs. Marker files in the tree say what it does:
# red.txt (in the base or an item) fails; bad_X.txt fails, naming X; hang.txt sleeps past the time limit;
# flaky.txt fails only the first time; move.txt commits to the main checkout while the batch runs.
CHECK = r'''
import glob, os, subprocess, sys, time
top = os.environ["BF_DIR"]
def times(name):
    p = os.path.join(top, name)
    n = int(open(p).read()) if os.path.exists(p) else 0
    open(p, "w").write(str(n + 1))
    return n
times("runs")
if os.path.exists("hang.txt"):
    time.sleep(8)
if os.path.exists("move.txt") and not times("moved"):
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "meanwhile"], cwd=os.path.join(top, "repo"), check=True)
if os.path.exists("flaky.txt") and not times("flaked"):
    sys.exit("flaky once")
if os.path.exists("red.txt"):
    sys.exit("the base is red")
bad = glob.glob("bad_*.txt")
if bad:
    sys.exit("broken by " + " ".join(sorted(bad)))
print("fine")
'''


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=ENV).stdout


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)


def make(name, **base_files):
    root = os.path.join(WORK, name)
    repo = os.path.join(root, "repo")
    os.makedirs(repo)
    os.environ["BF_DIR"] = root
    git(repo, "init", "-q", "-b", "main")
    open(os.path.join(root, "check.py"), "w").write(CHECK)
    open(os.path.join(repo, "a.py"), "w").write("# a\n")
    for f, text in base_files.items():
        open(os.path.join(repo, f + ".txt"), "w").write(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    before = set(threading.enumerate())
    e = Engine(repo)
    e.stop()
    for th in set(threading.enumerate()) - before:
        if getattr(th, "_target", None) == e._loop:
            th.join(60)
    e.stopped = False
    e.cfg.data["test_command"] = f'"{sys.executable}" "{os.path.join(root, "check.py")}"'
    e.cfg.data["routing_log"] = ""
    e._next = []
    e._next_attempt = lambda item, why, extra, *a, **k: e._next.append((item["id"], extra))
    return e, repo, root


def item(e, repo, name, ready=True):
    """An accepted item whose branch adds <name>.txt."""
    git(repo, "checkout", "-q", "-b", name, "main")
    open(os.path.join(repo, name + ".txt"), "w").write(name + "\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", name)
    git(repo, "checkout", "-q", "main")
    now = time.time()
    sid = e.store.insert("sessions", role="implementer", provider="fake", model="m", status="done", branch=name,
                         started=now)
    return e.store.insert("work_items", title=name, task_type="feature", status="ready" if ready else "merging",
                          files=[name + ".txt"], depends_on=[], created=now, updated=now, ready_at=now, session_id=sid)


def batch(e, ids):
    for i in ids:
        e.store.update("work_items", i, status="merging")
    items = [e.store.get("work_items", i) for i in ids]
    bid = e.store.insert("batches", status="running", items=ids, started=time.time())
    e.batch_lock.acquire()
    e._batch(bid, items)
    return e.store.get("batches", bid)


def count(root):
    p = os.path.join(root, "runs")
    return int(open(p).read()) if os.path.exists(p) else 0


def status(e, ids):
    return [e.store.get("work_items", i)["status"] for i in ids]


def test_a_each_failing_item_gets_its_own_output():
    e, repo, root = make("own")
    ids = [item(e, repo, "bad_one"), item(e, repo, "good"), item(e, repo, "bad_two")]
    b = batch(e, ids)
    assert b["status"] == "done" and b["merged"] == [ids[1]] and sorted(b["failed"]) == [ids[0], ids[2]], b
    said = dict(e._next)
    assert "broken by bad_one.txt" in said[ids[0]] and "bad_two" not in said[ids[0]], said[ids[0]]
    assert "broken by bad_two.txt" in said[ids[2]] and "bad_one" not in said[ids[2]], said[ids[2]]
    assert b["test_runs"] == 7 and count(root) == 8, (b["test_runs"], count(root))    # one uncounted probe
    long = _excerpt("HEAD" + "x" * 9000 + "TAIL")
    assert len(long) <= 4000 and long.startswith("HEAD") and long.endswith("TAIL")


def test_b_a_red_base_blames_nobody():
    e, repo, root = make("red", red="x\n")
    ids = [item(e, repo, "one"), item(e, repo, "two")]
    b = batch(e, ids)
    assert b["status"] == "error" and status(e, ids) == ["ready", "ready"] and not e._next, (b, status(e, ids))
    assert count(root) == 4, "the batch, the base alone, then each item alone once"
    card = next(n for n in e.needs_you() if n["kind"] == "batch_held")
    assert "fails its own tests" in card["text"] and "the base is red" in card["text"] and not card["dirty"], card
    # The retry asks the base again (its failure may have been the machine's); the card is the same one.
    batch(e, ids)
    assert count(root) == 6, "no item is tried alone again on the same base"
    assert not e.store.query("SELECT id FROM work_items WHERE title LIKE 'Repair%'"), "you are here: yours to decide"
    assert next(n for n in e.needs_you() if n["kind"] == "batch_held")["key"] == card["key"]
    # Put away, it stays away while the reason stays.
    said = telegram.Telegram._act(None, e, {"kind": "batch_held"}, "not now", "not now")
    assert not [n for n in e.needs_you() if n["kind"] == "batch_held"] and e.batch_hold, said
    assert [b[1] for b in telegram.Telegram._buttons(card)] == ["run", "not now"]
    # "Run a batch now" tests the base again.
    bid = e.run_batch_now()
    end = time.time() + 60
    while e.batch_lock.locked() and time.time() < end:
        time.sleep(0.2)
    assert e.store.get("batches", bid)["status"] == "error" and count(root) == 8, count(root)
    assert [n for n in e.needs_you() if n["kind"] == "batch_held"]


def test_c_a_failure_is_run_once_more():
    e, repo, root = make("flaky")
    ids = [item(e, repo, "flaky")]
    b = batch(e, ids)
    assert b["status"] == "done" and b["merged"] == ids and not e._next, b
    assert count(root) == 3 == b["test_runs"], "the batch, the base alone, the item again"
    assert "not repeatable" in open(b["log_path"]).read()
    # An item that fails twice is blamed, and nothing else runs a combination again.
    e, repo, root = make("twice")
    ids = [item(e, repo, "bad_x"), item(e, repo, "y")]
    b = batch(e, ids)
    assert b["failed"] == [ids[0]] and b["merged"] == [ids[1]], b
    # both, base, bad_x, bad_x again, y
    assert count(root) == 5, count(root)
    # The last split is the whole batch again: known to fail, so only the second run is made.
    e, repo, root = make("last")
    ids = [item(e, repo, "y"), item(e, repo, "bad_x")]
    b = batch(e, ids)
    assert b["failed"] == [ids[1]] and b["merged"] == [ids[0]], b
    assert count(root) == 5, count(root)          # both, base, y, both again, and the probe of bad_x


def test_d_a_timeout_or_a_busy_tool_is_not_the_items_unless_it_keeps_on():
    e, repo, root = make("hang")
    e.cfg.data["test_timeout_minutes"] = 0.05
    ids = [item(e, repo, "hang")]
    b = batch(e, ids)
    assert b["failed"] == ids and "timed out" in dict(e._next)[ids[0]], b
    assert count(root) == 3
    # The base itself times out: nobody's.
    e, repo, root = make("slowbase", hang="x\n")
    e.cfg.data["test_timeout_minutes"] = 0.05
    ids = [item(e, repo, "one")]
    b = batch(e, ids)
    assert b["status"] == "error" and status(e, ids) == ["ready"] and not e._next, b
    assert "could not run" in e.batch_hold[1] and not e._base_checks, e.batch_hold
    # A tool that stays busy holds the batch without a search.
    e, repo, root = make("busy")
    calls = []
    e.tools.tool_of = lambda argv: "unity"
    e.tools.spec = lambda name: {}
    e.tools.run = lambda *a: (calls.append(1) or (-1, "unity stayed busy with another check for 15 minutes"))
    ids = [item(e, repo, "one"), item(e, repo, "two")]
    b = batch(e, ids)
    assert b["status"] == "error" and status(e, ids) == ["ready", "ready"] and len(calls) == 1, (b, calls)
    b = batch(e, ids[:1])
    assert b["status"] == "error" and status(e, ids[:1]) == ["ready"] and len(calls) == 3, (b, calls)
    assert "stayed busy" in e.batch_hold[1]


def test_e_a_moved_base_or_files_in_the_way_set_no_timed_hold():
    e, repo, root = make("moved")
    ids = [item(e, repo, "move")]
    b = batch(e, ids)
    assert b["status"] == "error" and status(e, ids) == ["ready"] and e.batch_hold is None, (b, e.batch_hold)
    assert "move.txt" not in git(repo, "ls-files"), "never landed on an untested base"
    assert batch(e, ids)["merged"] == ids and count(root) == 2, "tested again on the new base"
    e, repo, root = make("untracked")
    ids = [item(e, repo, "one")]
    open(os.path.join(repo, "one.txt"), "w").write("mine\n")
    b = batch(e, ids)
    assert b["status"] == "error" and e.held_untracked and e.batch_hold is None, (b, e.batch_hold)


def test_f_a_base_that_failed_once_by_accident_does_not_block():
    e, repo, root = make("accident", red="x\n")
    ids = [item(e, repo, "bad_one"), item(e, repo, "good")]
    assert batch(e, ids)["status"] == "error"
    check = os.path.join(root, "check.py")
    text = open(check).read()
    open(check, "w").write(text.replace("red.txt", "never.txt"))      # same commit, and now it passes
    b = batch(e, ids)
    assert b["merged"] == [ids[1]] and b["failed"] == [ids[0]] and not e._base_red and not e._hold_streak, b


def test_g_away_a_failing_base_gets_one_repair_that_lands_alone():
    e, repo, root = make("repair", red="x\n")
    e.away = True
    repairs = lambda: e.store.query("SELECT * FROM work_items WHERE title LIKE 'Repair%'")
    ids = [item(e, repo, "one")]
    waits = []
    for n in range(5):
        batch(e, ids)
        waits.append(round((e.batch_hold[0] - time.time()) / 60))
        assert len(repairs()) == (0 if n == 0 else 1), (n, repairs())
    assert waits == [10, 20, 40, 60, 60], waits
    fix = repairs()[0]
    assert "the base is red" in fix["description"] and fix["task_type"] == "bugfix", fix
    assert e.maybe_auto_batch() is None, "held"
    # The repair is accepted: it does not wait for the hold, and goes without the others.
    git(repo, "checkout", "-q", "-b", "fix", "main")
    git(repo, "rm", "-q", "red.txt")
    git(repo, "commit", "-qm", "fix")
    git(repo, "checkout", "-q", "main")
    sid = e.store.insert("sessions", role="implementer", provider="fake", model="m", status="done", branch="fix",
                         started=time.time())
    e.store.update("work_items", fix["id"], status="ready", ready_at=time.time() + 1, session_id=sid)
    e.cfg.trusted or e.cfg.trust()
    bid = e.maybe_auto_batch()
    end = time.time() + 60
    while e.batch_lock.locked() and time.time() < end:
        time.sleep(0.2)
    assert bid and e.store.get("batches", bid)["merged"] == [fix["id"]], (bid, e.batch_hold)
    assert status(e, ids) == ["ready"] and batch(e, ids)["merged"] == ids


def test_k_a_red_base_still_lets_an_item_that_passes_alone_land():
    e, repo, root = make("rescue", red="x\n")
    broken = item(e, repo, "bad_x")
    git(repo, "checkout", "-q", "-b", "fix", "main")
    git(repo, "rm", "-q", "red.txt")
    git(repo, "commit", "-qm", "fix")
    git(repo, "checkout", "-q", "main")
    sid = e.store.insert("sessions", role="implementer", provider="fake", model="m", status="done", branch="fix",
                         started=time.time())
    now = time.time()
    fix = e.store.insert("work_items", title="fix", task_type="feature", status="ready", files=[], depends_on=[],
                         created=now, updated=now, ready_at=now, session_id=sid)
    e.away = True
    b = batch(e, [broken, fix])
    assert not e._base_red and not e.store.query("SELECT id FROM work_items WHERE title LIKE 'Repair%'"), "repaired"
    assert b["status"] == "done" and b["merged"] == [fix] and status(e, [broken]) == ["ready"] and not e._next, b
    assert not git(repo, "ls-files", "red.txt").strip() and not e.batch_hold


def test_b_a_conflict_with_work_that_did_not_land_is_not_redone():
    e, repo, root = make("dropped")
    for name, text in (("bad_x", "x\n"), ("y", "y\n")):         # both rewrite a.py; bad_x fails its tests
        git(repo, "checkout", "-q", "-b", name, "main")
        open(os.path.join(repo, "a.py"), "w").write(text)
        open(os.path.join(repo, name + ".txt"), "w").write(name)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", name)
        git(repo, "checkout", "-q", "main")
    ids = []
    for name in ("bad_x", "y"):
        now = time.time()
        sid = e.store.insert("sessions", role="implementer", provider="fake", model="m", status="done", branch=name,
                             started=now)
        ids.append(e.store.insert("work_items", title=name, task_type="feature", status="ready", files=[],
                                  depends_on=[], created=now, updated=now, ready_at=now, session_id=sid))
    b = batch(e, ids)
    assert [i for i, _ in e._next] == [ids[0]], (b, e._next)
    assert status(e, [ids[1]]) == ["ready"] and not e.store.kv_get(f"conflict_rounds:{ids[1]}")


def test_h_a_repair_that_does_not_work_is_blamed_not_held():
    e, repo, root = make("badfix", red="x\n")
    ids = [item(e, repo, "try")]
    e.store.kv_set(f"base_fix:{ids[0]}", "x")
    b = batch(e, ids)
    assert b["status"] == "done" and b["failed"] == ids and "the base is red" in dict(e._next)[ids[0]], b


def test_i_a_unity_run_killed_from_outside_is_the_machines():
    e, repo, root = make("cut")
    said = os.path.join(root, "unity.py")
    runs = os.path.join(root, "unity_runs")
    open(said, "w").write("import os, sys\n"
                          f"p = {runs!r}\n"
                          "n = int(open(p).read()) if os.path.exists(p) else 0\n"
                          "open(p, 'w').write(str(n + 1))\n"
                          "lines = open(sys.argv[1]).read().split('|')\n"
                          "text = lines[min(n, len(lines) - 1)]\n"
                          "print(text); sys.exit(0 if 'successfully' in text else 1)\n")
    script = os.path.join(root, "script")
    e.tools.build = lambda name, argv, cwd: ([sys.executable, said, script], cwd)
    e.tools.seed_library = lambda project: None

    def go(text):
        open(script, "w").write(text)
        open(runs, "w").write("0")
        code, out = e.tools.run("unity", ["unity", "-quit"], repo, 60, lambda need: (True, None, ""))
        return code, out, int(open(runs).read())
    code, out, n = go("Initialized.|Exiting batchmode successfully now!")
    assert code == 0 and n == 2, (code, out, n)
    code, out, n = go("it timed out somewhere")
    assert code == -1 and n == 2 and "stopped from outside" in out and "timed out" not in out, (code, out, n)
    code, out, n = go("error CS0246\nAborting batchmode due to failure: Scripts have compiler errors.")
    assert code == 1 and n == 1 and "CS0246" in out, (code, out, n)
    code, out, n = go("Aborting batchmode due to fatal error: It looks like another Unity instance is running")
    assert code == -1 and n == 2 and "another Unity" in out, (code, out, n)


def test_j_stop_ends_only_this_lanes_unity():
    from aos import unity_cmd
    logs = os.path.join(WORK, "stop")
    os.makedirs(logs)
    mine, other = os.path.join(logs, "mine"), os.path.join(logs, "other")
    nap = [sys.executable, "-c", "import time; time.sleep(120)", "-projectPath"]
    a, b = subprocess.Popen(nap + [mine]), subprocess.Popen(nap + [other])
    try:
        open(unity_cmd.pid_file(mine, logs), "w").write(str(b.pid))       # a reused id: not this lane's process
        unity_cmd.stop(mine, logs)
        assert b.poll() is None, "stopped another project's Unity"
        open(unity_cmd.pid_file(mine, logs), "w").write(str(a.pid))
        unity_cmd.stop(mine, logs)
        a.wait(30)
        assert b.poll() is None and not os.path.exists(unity_cmd.pid_file(mine, logs))
    finally:
        for p in (a, b):
            if p.poll() is None:
                p.kill()


if __name__ == "__main__":
    for name, fn in [(n, f) for n, f in globals().items() if n.startswith("test_") and n.startswith(os.environ.get("BF_ONLY", ""))]:
        fn()
        print("OK", name)
    sys.stdout.flush()
    os._exit(0)
