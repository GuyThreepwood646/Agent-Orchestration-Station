"""Dev mode: runs AOS as a worker process and starts it again when its code changes
(`python -m aos --dev`). Changed code runs only after it passes a gate: the changed files compile and
AOS imports. The worker's running agent sessions are handed to the next worker.

Stdlib only, and it must never import aos.app, aos.engine or aos.server: those are the files it
restarts, and a broken edit must not take the supervisor down with them.

Worker exit codes: 3 means "start me again", after the same import check as the gate. Any other code ends
the session, unless the worker died within a few seconds of a reload: then the supervisor starts it again
a few times, with a growing wait, and after that waits for the next change.
"""
import json
import os
import socket
import subprocess
import sys
import time
import webbrowser

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(HERE, "aos")
CONTROL = os.path.join(HERE, ".tmp", "dev")
GATE_IMPORTS = "import aos.app, aos.server, aos.engine, aos.supervisor"
POLL = 1.0            # seconds between checks of the files
QUIET = 3             # a change is gated only after this long with no further change: an agent
#                       editing several files in a row causes one reload, not one per save
GATE_TIMEOUT = 60
RESTART_CODE = 3
FAST_CRASH = 10       # seconds: a worker that dies this soon after a reload is not the end of the session
RETRIES = 3           # starts again after a fast crash, before the supervisor waits for the next change
RETRY_WAIT = 5.0      # seconds before the first retry; doubles each time


def say(msg):
    print(f"AOS dev: {msg}", flush=True)


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    for attempt in range(10):           # the dashboard may be reading status.json at this moment
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.1)


def scan(folder):
    """{"<folder name>/<relative path>": mtime_ns} for every .py file under folder."""
    label = os.path.basename(os.path.normpath(folder))
    out = {}
    for dirpath, dirnames, files in os.walk(folder):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for f in files:
            if not f.endswith(".py"):
                continue
            full = os.path.join(dirpath, f)
            rel = os.path.relpath(full, folder).replace(os.sep, "/")
            try:
                out[f"{label}/{rel}"] = os.stat(full).st_mtime_ns
            except OSError:
                pass                    # deleted while scanning
    return out


def static_rev(folder):
    """Newest mtime under folder/static, as a string: the page reloads when it changes."""
    best = 0
    for dirpath, _, files in os.walk(os.path.join(folder, "static")):
        for f in files:
            try:
                best = max(best, os.stat(os.path.join(dirpath, f)).st_mtime_ns)
            except OSError:
                pass
    return str(best)


class Watch:
    """Reports changes to the .py files under folder. A change is reported only after `quiet`
    seconds with no further change, so a save that writes several files gives one reload."""

    def __init__(self, folder, quiet=QUIET):
        self.folder = folder
        self.quiet = quiet
        self.seen = scan(folder)
        self.pending = set()
        self.last = 0.0

    def poll(self, now):
        """The set of changed paths once the files have been quiet, else None."""
        cur = scan(self.folder)
        diff = {p for p in set(cur) | set(self.seen) if cur.get(p) != self.seen.get(p)}
        self.seen = cur
        if diff:
            self.pending |= diff
            self.last = now
        if self.pending and now - self.last >= self.quiet:
            out, self.pending = self.pending, set()
            return out
        return None


def compile_errors(root, rels):
    """Syntax errors in the changed files. compile() reads the source and runs none of it."""
    out = []
    for rel in rels:
        if not rel.endswith(".py"):
            continue
        try:
            with open(os.path.join(root, rel), "rb") as f:
                compile(f.read(), rel, "exec")
        except (SyntaxError, ValueError) as e:
            out.append(f"{rel}:{getattr(e, 'lineno', '?')}: {getattr(e, 'msg', e)}")
        except OSError:
            pass                        # deleted: the import check below notices if it is still needed
    return "\n".join(out) or None


def import_errors(root, control):
    """Runs `import aos.app ...` in a fresh interpreter in root, with settings and trust files that
    point into the control folder, so the check touches nothing real. None when it imports."""
    gate = os.path.join(control, "gate")
    os.makedirs(gate, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k != "AOS_CONTROL_DIR"}
    env.update(AOS_SETTINGS=os.path.join(gate, "app.json"), AOS_TRUST=os.path.join(gate, "trust.json"),
               TEMP=gate, TMP=gate)
    try:
        p = subprocess.run([sys.executable, "-c", GATE_IMPORTS], cwd=root, env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=GATE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return f"the import check did not finish in {GATE_TIMEOUT} s"
    if p.returncode == 0:
        return None
    return (p.stderr + p.stdout).strip()[-2000:]


def check(root, control, rels):
    """None when the changed files may be loaded, else the error text to show."""
    return compile_errors(root, rels) or import_errors(root, control)


def wait_for_port(port, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def worker_env():
    return dict(os.environ, AOS_CONTROL_DIR=CONTROL)


class Dev:
    def __init__(self, args):
        self.args = args
        self.rq = os.path.join(CONTROL, "reload.request")
        self.status_path = os.path.join(CONTROL, "status.json")
        self.status = {"changed": [], "pending": False, "error": None, "static_rev": static_rev(PKG),
                       "time": time.time()}
        self.watch = Watch(PKG)
        self.worker = None
        self.started = 0.0
        self.after_reload = False
        self.retries = 0
        self.retry_at = None

    def put_status(self, **kw):
        self.status.update(kw, time=time.time())
        write_json(self.status_path, self.status)

    def start_worker(self, after_reload):
        # The new worker loads the tree as it is now, so an old reload request is out of date.
        if os.path.exists(self.rq):
            os.remove(self.rq)
        cmd = [sys.executable, "-m", "aos"]
        if self.args.repo:
            cmd.append(self.args.repo)
        cmd += ["--port", str(self.args.port), "--no-browser"]
        self.worker = subprocess.Popen(cmd, cwd=HERE, env=worker_env())
        self.started = time.time()
        self.after_reload = after_reload
        self.retry_at = None
        self.put_status(pending=False, changed=[])

    def start_checked(self, what):
        """Starts the worker after the gate's import check. False, with the error in status.json, when the
        tree does not import: the supervisor then waits for the next change."""
        err = import_errors(HERE, CONTROL)
        if err:
            say(f"{what} not done: the code does not import (also in .tmp/dev/status.json):")
            print(err, flush=True)
            self.put_status(error=err, pending=False)
            self.retry_at = None
            return False
        self.put_status(error=None)
        self.start_worker(after_reload=True)
        return True

    def gate_and_act(self, changed):
        rels = sorted(changed)
        err = check(HERE, CONTROL, rels)
        if err:
            say("change not loaded (also in .tmp/dev/status.json):")
            print(err, flush=True)
            self.put_status(error=err, pending=False)
            if os.path.exists(self.rq):
                os.remove(self.rq)      # the old request would load the broken tree
            return
        self.put_status(error=None, changed=rels)
        self.retries = 0
        if self.worker is None:
            say(f"loading {', '.join(rels)}")
            self.start_worker(after_reload=True)
            return
        write_json(self.rq, {"time": time.time(), "force": False})
        self.put_status(pending=True)
        say(f"reloading after a change to {', '.join(rels)}")

    def run(self):
        os.makedirs(CONTROL, exist_ok=True)
        if os.path.exists(self.rq):
            os.remove(self.rq)
        self.put_status()
        self.start_worker(after_reload=False)
        url = f"http://127.0.0.1:{self.args.port}"
        if not self.args.no_browser:
            if wait_for_port(self.args.port, 60):
                webbrowser.open(url)
            else:
                say(f"AOS did not start listening on {url}")
        say(f"watching {PKG}; Ctrl+C stops AOS and the sessions it runs")
        while True:
            time.sleep(POLL)
            try:
                rc = self.step()
            except OSError as e:
                say(f"supervisor loop error, carrying on: {e}")
                continue
            if rc is not None:
                return rc

    def step(self):
        """One pass of the loop. The exit code when the session is over, else None."""
        if self.worker is not None and self.worker.poll() is not None:
            rc = self.worker.returncode
            self.worker = None
            if rc == RESTART_CODE:
                self.retries = 0
                say("restarting on the new code")
                self.start_checked("restart")
                return None
            uptime = time.time() - self.started
            if self.after_reload and uptime < FAST_CRASH:
                reason = f"AOS stopped with code {rc} {uptime:.0f} s after a reload"
                self.put_status(error=reason)
                if self.retries < RETRIES:
                    wait = RETRY_WAIT * 2 ** self.retries
                    self.retries += 1
                    self.retry_at = time.time() + wait
                    say(f"{reason}; trying again in {wait:g} s ({self.retries} of {RETRIES})")
                else:
                    say(f"{reason}; waiting for the next change to try again")
            else:
                say(f"AOS stopped with code {rc}")
                return rc
        elif self.worker is None and self.retry_at is not None and time.time() >= self.retry_at:
            self.retry_at = None
            self.start_checked("retry")
        self.check_files()
        return None

    def check_files(self):
        static = static_rev(PKG)
        if static != self.status["static_rev"]:
            self.put_status(static_rev=static)          # the page reloads itself; no restart
        changed = self.watch.poll(time.time())
        if changed is not None:
            self.gate_and_act(changed)

    def finish(self):
        """Ctrl+C: the console sends it to the worker too, which shuts down fully (sessions stop).
        Wait for that; further Ctrl+C is ignored meanwhile."""
        w = self.worker
        self.worker = None
        if w is None:
            return 0
        say("stopping AOS")
        while True:
            try:
                w.wait()
                return 0
            except KeyboardInterrupt:
                continue


def main(args):
    """Entry point for `python -m aos --dev`. Returns the exit code."""
    dev = Dev(args)
    try:
        return dev.run()
    except KeyboardInterrupt:
        return dev.finish()
