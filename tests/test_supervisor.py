"""Dev mode: the supervisor's gate and change detection, App's reload path, and the handover of services."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)
import aos.supervisor as sup  # noqa: E402

# The supervisor must run without AOS's own modules: they are the code it restarts.
assert "aos.app" not in sys.modules, "aos.supervisor imported aos.app"
import aos.app as appmod  # noqa: E402

WORK = os.path.join(REPO, ".tmp", "supervisor-test")
shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)


def wait_for(pred, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.1)
    return False


def copy_aos(name):
    """A throwaway copy of the aos package, so a planted error never touches the real tree."""
    root = os.path.join(WORK, name)
    shutil.copytree(os.path.join(REPO, "aos"), os.path.join(root, "aos"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    return root


class FakeEngine:
    repo = "fake-repo"

    def __init__(self, drained=False):
        self.draining = False
        self.is_drained = drained
        self.stops = []

    def begin_drain(self):
        self.draining = True

    def drained(self):
        return self.is_drained

    def stop(self, kill_sessions=True):
        self.stops.append(kill_sessions)


# ---- the gate
control = os.path.join(WORK, "control")
good = copy_aos("gate-good")
assert sup.check(good, control, ["aos/engine.py"]) is None, "the real aos package fails its gate"

broken = copy_aos("gate-syntax")
engine_copy = os.path.join(broken, "aos", "engine.py")
with open(engine_copy, "a", encoding="utf-8") as f:
    f.write("\ndef planted(:\n    pass\n")
err = sup.check(broken, control, ["aos/engine.py"])
assert err and "engine.py" in err and ":" in err, err
print("syntax gate: refused with", err.splitlines()[0])

crashing = copy_aos("gate-import")
with open(os.path.join(crashing, "aos", "engine.py"), "a", encoding="utf-8") as f:
    f.write("\nraise RuntimeError('planted import failure')\n")
err = sup.import_errors(crashing, control)
assert err and "planted import failure" in err, err
print("import gate: refused with", err.splitlines()[-1])

# ---- change detection and debounce (explicit times, so no waiting)
wdir = os.path.join(WORK, "watch", "aos")
os.makedirs(wdir)


def put(name, when, body="x = 1\n"):
    p = os.path.join(wdir, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(body)
    os.utime(p, (when, when))


put("a.py", 1_000_000_000)
w = sup.Watch(wdir, quiet=0.5)
assert w.poll(0.0) is None
put("b.py", 1_000_000_001)                      # a new file
assert w.poll(1.0) is None                      # changed, but not quiet yet
put("a.py", 1_000_000_002, "x = 2\n")
assert w.poll(1.3) is None                      # another change restarts the quiet period
with open(os.path.join(wdir, "notes.txt"), "w", encoding="utf-8") as f:
    f.write("not code")                         # only .py files count
assert w.poll(1.7) is None                      # 0.4 s quiet: still waiting
got = w.poll(1.9)
assert got == {"aos/a.py", "aos/b.py"}, got
assert w.poll(5.0) is None                      # reported once
print("debounce: one report for two files, after 0.5 s quiet")

# ---- App's reload path
app = appmod.App()
assert app.supervised is False and app.dev_status() is None
try:
    app.begin_reload()
    raise AssertionError("begin_reload worked without the supervisor")
except ValueError as e:
    assert "dev supervisor" in str(e), e

ctl = os.path.join(WORK, "reload-control")
os.makedirs(ctl)
appmod.CONTROL_DIR = ctl                        # as if the supervisor had started this worker
calls = []
app.request_stop = lambda: calls.append(time.time())
eng = FakeEngine()
app.engines = {"x": eng}
app.begin_reload()
assert app.reload_state == "draining" and eng.draining
app.begin_reload()                              # idempotent
time.sleep(1.5)
assert not calls and app.reload_state == "draining", "reloaded while work was in flight"
eng.is_drained = True
assert wait_for(lambda: calls, 5), "request_stop was not called after drained"
assert app.reload_state == "restarting"
st = app.dev_status()
assert st["reload_state"] == "restarting" and isinstance(st, dict)
print("reload: waited for drained(), then request_stop")

app.shutdown(handover=True)
assert eng.stops == [False], eng.stops          # sessions are left running
assert os.path.exists(os.path.join(ctl, "services.json"))
print("handover shutdown: engines stopped with kill_sessions=False")

# A reload that never drains goes ahead after DRAIN_WAIT.
appmod.DRAIN_WAIT = 1
app2 = appmod.App()
calls2 = []
app2.request_stop = lambda: calls2.append(1)
app2.engines = {"y": FakeEngine(drained=False)}
app2.begin_reload()
assert wait_for(lambda: calls2, 6), "reload waited forever"
appmod.DRAIN_WAIT = 120
print("drain timeout: reload went ahead after 1 s")

# force skips the wait.
app3 = appmod.App()
calls3 = []
app3.request_stop = lambda: calls3.append(1)
app3.engines = {"z": FakeEngine(drained=False)}
app3.begin_reload(force=False)
time.sleep(0.6)
assert not calls3
app3.begin_reload(force=True)
assert wait_for(lambda: calls3, 4), "force did not reload"
print("force: reload went ahead at once")
appmod.CONTROL_DIR = None

# ---- services handed over to the next worker
hdir = os.path.join(WORK, "handover")
os.makedirs(hdir)
path = os.path.join(hdir, "services.json")
# A real process this test starts and kills itself.
proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
try:
    old = appmod.Services()
    old.procs["ollama"] = proc
    records = old.handover_records()
    assert records["ollama"]["pid"] == proc.pid, records
    appmod.write_handover(path, records)
    assert proc.poll() is None, "handover stopped a service"

    handed = appmod.read_handover(path)
    assert not os.path.exists(path), "services.json was not deleted after reading"
    new = appmod.Services(handed)
    assert "ollama" in new.adopted, "the next worker did not adopt the service"
    assert new.status()["ollama"]["started_here"] is True
    assert appmod.Services({"ollama": {"pid": proc.pid, "create_time": 1.0}}).adopted == {}, \
        "adopted a process with another start time"
    assert new.stop("ollama") == "stopped"
    proc.wait(timeout=15)
    print("handover: written, then adopted by pid and start time, then stopped")
finally:
    if proc.poll() is None:
        proc.kill()

# ---- the worker never sees the control folder after import
env = dict(os.environ, AOS_CONTROL_DIR=ctl)
code = ("import os, sys; sys.path.insert(0, sys.argv[1]); import aos.app as a; "
        "print(repr(os.environ.get('AOS_CONTROL_DIR')), a.CONTROL_DIR)")
out = subprocess.run([sys.executable, "-c", code, REPO], env=env, capture_output=True, text=True,
                     cwd=REPO, timeout=120)
assert out.stdout.strip() == f"None {ctl}", (out.stdout, out.stderr[-800:])
assert sup.worker_env()["AOS_CONTROL_DIR"] == sup.CONTROL
print("worker env: AOS_CONTROL_DIR removed from the environment after import")

# ---- dev restart: the tree is checked first, and a fast crash is retried
import argparse  # noqa: E402


def scratch_tree(name, app_body, main_body):
    root = os.path.join(WORK, name)
    pkg = os.path.join(root, "aos")
    os.makedirs(pkg)
    for f, body in (("__init__.py", ""), ("app.py", app_body), ("server.py", ""), ("engine.py", ""),
                    ("supervisor.py", ""), ("__main__.py", main_body)):
        with open(os.path.join(pkg, f), "w", encoding="utf-8") as fh:
            fh.write(body)
    return root


def scratch_dev(root):
    sup.HERE, sup.PKG, sup.CONTROL = root, os.path.join(root, "aos"), os.path.join(root, ".tmp", "dev")
    os.makedirs(sup.CONTROL, exist_ok=True)
    return sup.Dev(argparse.Namespace(repo=None, port=0, no_browser=True))


real_paths = (sup.HERE, sup.PKG, sup.CONTROL, sup.RETRY_WAIT)
logmain = ("import os, sys, time\nlog = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'starts.log')\n"
           "open(log, 'a').write('x')\nn = len(open(log).read())\n")
try:
    # A restart request on a tree that does not import starts no worker.
    root = scratch_tree("badtree", "raise ImportError('planted')\n", logmain + "sys.exit(0)\n")
    d = scratch_dev(root)
    d.retries = 2                               # left over from an earlier crash
    d.worker = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(3)"])
    assert wait_for(lambda: d.worker.poll() is not None, 10)
    d.step()
    assert d.worker is None, "a worker was started on a tree that does not import"
    assert d.retries == 0, "a restart request did not reset the retry count"
    assert not os.path.exists(os.path.join(root, "starts.log")), "the worker ran"
    err = json.load(open(d.status_path, encoding="utf-8"))["error"]
    assert err and "planted" in err, err
    print("restart gate: a tree that fails import starts no worker; the error is in status.json")

    # A worker that crashes fast twice and then runs ends up running.
    sup.RETRY_WAIT = 0.05
    root = scratch_tree("crashtree", "", logmain + "sys.exit(1) if n <= 2 else time.sleep(60)\n")
    d = scratch_dev(root)
    d.start_worker(after_reload=True)
    try:
        end = time.time() + 60
        while time.time() < end:
            d.step()
            if d.worker is not None and d.worker.poll() is None and d.retries == 2:
                break
            time.sleep(0.1)
        assert d.worker is not None and d.worker.poll() is None and d.retries == 2, d.retries
        log = os.path.join(root, "starts.log")
        assert wait_for(lambda: os.path.exists(log) and len(open(log).read()) == 3, 20)
        time.sleep(1)
        assert d.worker.poll() is None, "the third worker did not stay up"
        print("fast crash: two crashes retried, third start runs")
    finally:
        if d.worker is not None and d.worker.poll() is None:
            d.worker.kill()
finally:
    sup.HERE, sup.PKG, sup.CONTROL, sup.RETRY_WAIT = real_paths

print("OK")
sys.stdout.flush()
os._exit(0)
