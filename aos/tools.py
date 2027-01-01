"""Headless tools (Unity, Blender) that checks and batch tests can call by name.

A check such as `unity -runTests -testPlatform EditMode` or `blender scenes/rock.blend -P check.py`
starts with a tool name; the app swaps in the installed program and its headless arguments, takes the
tool's lock (Unity: one at a time, machine-wide) and reserves its CPU, RAM and VRAM while it runs, so
the scheduler does not start sessions into a machine that a Unity import is already filling.
"""
import contextlib
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

from . import unity_results, unity_runs

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Process-wide, so every open repo shares them.
_LOCKS = {}
_LOCKS_GUARD = threading.Lock()
_ACTIVE = {}                  # run id -> reservation dict
_ACTIVE_GUARD = threading.Lock()
_NEXT = [0]
_STATUS = {}                  # repo -> (settings key, time, status() result)
# Unity Personal's instance budget (tools.unity.max_instances): the budget check and the reservation of a Unity
# run are one step under this lock, so two runs cannot both take the last instance. _UNITY_WAITING holds the
# runs waiting for one (token -> why), in every open repo: a lane item does not start while one waits.
_UNITY_GATE = threading.Lock()
_UNITY_WAITING = {}
GATE_POLL_S = 5
STATUS_MAX_AGE = 60           # seconds
# Entries under "tools" that are settings, not programs a check can start.
NOT_PROGRAMS = {"playwright"}


ERROR_LINE = re.compile(r"error CS\d+|\bException\b|\bFailed\b|Scripts have compiler errors|\berror:|Error: ", re.I)


# Unity says so when it ends by itself, whatever the outcome. A failed run whose log has none of these was cut
# off from outside (its process was killed): it says nothing about the project.
UNITY_ENDED = re.compile(r"Exiting batchmode|Aborting batchmode|Application will terminate with return code"
                         r"|Test run completed|Batchmode quit successfully|Cleanup mono"
                         r"|Scripts have compiler errors|Native Crash|Crash!!!|Obtained \d+ stack frames", re.I)
UNITY_LOCKED = re.compile(r"another Unity instance is running", re.I)


def unity_fault(code, log):
    """Why a failed Unity run is the machine's fault and not the project's, or ''."""
    if code == 0:
        return ""
    if UNITY_LOCKED.search(log):
        return "another Unity had the project open"
    return "" if UNITY_ENDED.search(log) else "Unity was stopped from outside before it finished"


def summarize_test_results(path):
    """Totals and failed tests from a Unity (NUnit 3) -testResults file."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as e:
        return f"Test results: could not read {path} ({e})"
    a = root.attrib
    lines = [f"Test results: {a.get('passed', '?')} passed, {a.get('failed', '?')} failed, "
             f"{a.get('skipped', '?')} skipped of {a.get('total', '?')}"]
    for case in root.iter("test-case"):
        if case.get("result") == "Failed":
            msg = (case.findtext("failure/message") or "").strip().splitlines()
            lines.append(f"- {case.get('fullname') or case.get('name')}: {msg[0] if msg else ''}"[:300])
    return "\n".join(lines[:40])


def _lock(name):
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(name, threading.Lock())


def playwright_env(cfg):
    """{PLAYWRIGHT_BROWSERS_PATH: the folder chosen in Settings, AOS_PYTHON: the Python AOS installs Playwright
    in}, or {} when none is chosen. Every Playwright run of AOS's own starts with this, so its browsers never land
    in the default folder on C:."""
    path = os.path.expanduser(str(((cfg["tools"] or {}).get("playwright") or {}).get("browsers_path") or "")).strip()
    return {"PLAYWRIGHT_BROWSERS_PATH": path, "AOS_PYTHON": sys.executable} if path else {}


def active_reservations():
    """Running tool calls, shaped like sessions so the scheduler can count them."""
    with _ACTIVE_GUARD:
        return [dict(r) for r in _ACTIVE.values()]


class reservation:
    """Reserve CPU and RAM while a block runs (an install, say), the way a tool run does, so the scheduler
    counts it. It never waits: the caller already holds a place on the machine."""

    def __init__(self, label, cpu, ram, cwd=""):
        self.rec = {"role": "tool", "provider": "tool", "model": label, "res_cpu": float(cpu),
                    "res_ram": float(ram), "res_vram": 0.0, "gpu_index": None, "status": "running", "cwd": cwd}

    def __enter__(self):
        with _ACTIVE_GUARD:
            _NEXT[0] += 1
            self.rid = _NEXT[0]
            _ACTIVE[self.rid] = dict(self.rec, id=f"tool{self.rid}", started=time.time())
        return self

    def __exit__(self, *exc):
        with _ACTIVE_GUARD:
            _ACTIVE.pop(self.rid, None)


def unity_waiting():
    """Batch Unity runs waiting for a Unity Editor instance now, in every open repo."""
    return len(_UNITY_WAITING)


def unity_running():
    """Unity runs AOS's batch checks and shard runs have going now, in every open repo (each is one Editor)."""
    with _ACTIVE_GUARD:
        return sum(1 for a in _ACTIVE.values() if a.get("model") == "unity")


def _unity_version(project):
    try:
        text = open(os.path.join(project, "ProjectSettings", "ProjectVersion.txt"), encoding="utf-8").read()
        m = re.search(r"m_EditorVersion:\s*(\S+)", text)
        return m.group(1) if m else None
    except OSError:
        return None


def find_unity_project(root, depth=3):
    """The folder holding ProjectSettings/ProjectVersion.txt, relative to root ("" for the root)."""
    for d in range(depth + 1):
        pattern = os.path.join(root, *(["*"] * d), "ProjectSettings", "ProjectVersion.txt")
        hits = [h for h in glob.glob(pattern) if ".worktrees" not in h and "Library" not in h]
        if hits:
            proj = os.path.dirname(os.path.dirname(hits[0]))
            rel = os.path.relpath(proj, root)
            return "" if rel == "." else rel
    return None


def _unity_editor_roots(editors_dir=""):
    """The editors folder set in AOS (tools.unity.editors_dir) first, then the custom install folder set
    in Unity Hub, if any, then Hub's default folder."""
    roots = [r"C:\Program Files\Unity\Hub\Editor"]
    cfg = os.path.join(os.environ.get("APPDATA", ""), "UnityHub", "secondaryInstallPath.json")
    try:
        extra = json.load(open(cfg, encoding="utf-8"))
        if isinstance(extra, str) and extra.strip():
            roots.insert(0, extra.strip())
    except (OSError, ValueError):
        pass
    own = os.path.expanduser(str(editors_dir or "")).strip()
    if own:
        roots.insert(0, own)
    return roots


def detect(name, repo=None, editors_dir=""):
    """Best guess at the program path for a tool, or None. editors_dir: tools.unity.editors_dir."""
    if name == "unity":
        editors = sorted(e for root in _unity_editor_roots(editors_dir)
                         for e in glob.glob(os.path.join(root, "*", "Editor", "Unity.exe")))
        if repo:
            rel = find_unity_project(repo)
            ver = _unity_version(os.path.join(repo, rel)) if rel is not None else None
            match = [e for e in editors if ver and os.sep + ver + os.sep in e]
            if match:
                return match[0]
        return editors[-1] if editors else shutil.which("Unity")
    if name == "blender":
        found = sorted(glob.glob(r"C:\Program Files\Blender Foundation\*\blender.exe"))
        return found[-1] if found else shutil.which("blender")
    return None


class Tools:
    def __init__(self, cfg, log):
        self.cfg = cfg
        self.log = log
        # Set by the engine: () -> "" when a Unity run may start under tools.unity.max_instances, else why not.
        self.unity_gate = None
        self.waiting = {}          # token -> why, this repo's Unity runs waiting for an instance (batch status)

    def _gate_wait(self, token, why, say):
        """Note a Unity run waiting for an instance: in the batch log when the reason changes, and in the status."""
        if self.waiting.get(token) != why and say:
            say(f"waiting for a Unity instance: {why}")
        self.waiting[token] = _UNITY_WAITING[token] = why

    def _gate_done(self, token):
        self.waiting.pop(token, None)
        _UNITY_WAITING.pop(token, None)

    def wait_unity_room(self, timeout_s, say=None):
        """Wait until a Unity run may start under the instance budget, at most timeout_s. "" when it may, else
        why not (the caller gives up as on a busy tool). Reserves nothing: each run is checked again as it starts."""
        if not self.unity_gate:
            return ""
        token, deadline = object(), time.time() + timeout_s
        try:
            while True:
                with _UNITY_GATE:
                    why = self.unity_gate()
                if not why:
                    return ""
                self._gate_wait(token, why, say)
                if time.time() > deadline:
                    return why
                time.sleep(GATE_POLL_S)
        finally:
            self._gate_done(token)

    def spec(self, name):
        return (self.cfg["tools"] or {}).get(name)

    def names(self):
        return [n for n, t in (self.cfg["tools"] or {}).items() if t.get("enabled", True)]

    def exe(self, name):
        t = self.spec(name) or {}
        path = os.path.expanduser(t.get("exe") or "") or detect(name, self.cfg.repo, t.get("editors_dir") or "")
        return path if path and os.path.exists(path) else None

    def status(self):
        """Installed paths and Unity project for Settings and the state poll. The disk search (Unity Hub,
        Blender folders, project globs) is cached for a minute, like skills.discover. The cache key is the
        repo and the tools settings, so a changed exe path or project path shows at once."""
        key = json.dumps(self.cfg["tools"] or {}, sort_keys=True)
        hit = _STATUS.get(self.cfg.repo)
        if hit and hit[0] == key and time.time() - hit[1] < STATUS_MAX_AGE:
            return hit[2]
        out = {}
        for name, t in (self.cfg["tools"] or {}).items():
            if name in NOT_PROGRAMS:
                continue
            out[name] = {"enabled": t.get("enabled", True), "exe": self.exe(name),
                         "exclusive": t.get("exclusive", False), "where": t.get("where", "anywhere")}
        if "unity" in out:
            out["unity"]["project"] = self.unity_project()
        _STATUS[self.cfg.repo] = (key, time.time(), out)
        return out

    def unity_project(self):
        t = self.spec("unity") or {}
        rel = t.get("project_path")
        if rel is None or rel == "":
            rel = find_unity_project(self.cfg.repo)
        return rel

    def tool_of(self, argv):
        """The tool a command starts with, if any."""
        if argv and argv[0].lower() in self.names():
            return argv[0].lower()
        return None

    def build(self, name, argv, cwd):
        """Expand `unity ...` / `blender ...` into a full headless command line for this worktree."""
        t = self.spec(name)
        exe = self.exe(name)
        if not exe:
            raise FileNotFoundError(f"{name} is not installed, or its path is not set in Settings")
        rest = argv[1:]
        if name == "unity":
            rel = self.unity_project()
            if rel is None:
                raise FileNotFoundError("no Unity project (ProjectSettings/ProjectVersion.txt) found in the repo")
            project = os.path.normpath(os.path.join(cwd, rel))
            head = ["-batchmode", "-nographics", "-projectPath", project, "-logFile", "-"]
            if "-runTests" not in rest and "-quit" not in rest:
                rest = rest + ["-quit"]     # -runTests quits by itself; everything else must be told to
            return unity_runs.add_accel([exe, *head, *rest], t.get("accelerator") or ""), project
        if name == "blender":
            # Without --python-exit-code, a failing -P script still exits 0 and the check would pass.
            return [exe, "-b", "--python-exit-code", "1", *rest], cwd
        return [exe, *(t.get("args") or []), *rest], cwd

    def seed_library(self, project):
        """Copy the main checkout's Unity Library into a worktree once, so it does not reimport everything."""
        t = self.spec("unity") or {}
        if not t.get("seed_library"):
            return
        dst = os.path.join(project, "Library")
        rel = self.unity_project() or ""
        src = os.path.join(self.cfg.repo, rel, "Library")
        if os.path.isdir(dst) or not os.path.isdir(src):
            return
        self.log("tools", f"copying Unity Library into {project} (once)")
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("*.lock", "ShaderCache", "Bee"),
                        dirs_exist_ok=True)

    def _digest(self, name, argv, full, run_cwd):
        """What a reader needs: test results, then error lines from anywhere in the log (Unity prints
        compile errors early, then minutes of shutdown noise), then the tail. The full log is saved."""
        parts = []
        if name == "unity" and "-testResults" in argv:
            i = argv.index("-testResults")
            if i + 1 < len(argv):
                xml_path = argv[i + 1] if os.path.isabs(argv[i + 1]) else os.path.join(run_cwd, argv[i + 1])
                parts.append(summarize_test_results(xml_path))
        errors = list(dict.fromkeys(l.strip() for l in full.splitlines() if ERROR_LINE.search(l)))
        if errors:
            parts.append("Error lines:\n" + "\n".join(errors[:60]))
        logs = os.path.join(self.cfg.dir, "logs")
        try:
            os.makedirs(logs, exist_ok=True)
            saved = os.path.join(logs, f"{name}-{time.strftime('%Y%m%d-%H%M%S')}-{threading.get_ident()}.log")
            with open(saved, "w", encoding="utf-8") as f:
                f.write(full)
            parts.append(f"Full log: {saved}")
        except OSError:
            pass
        parts.append("End of output:\n" + full[-3000:])
        return "\n\n".join(p for p in parts if p)

    def run(self, name, argv, cwd, timeout_s, fits, tag=None, say=None, budget=False):
        """Run a tool call under its lock and reservation. Returns (exit code, output tail). A tag goes into the
        run's environment as AOS_SESSION_TAG, so a run its caller lost (an app restart) can be found and ended.
        budget: a batch's Unity run, which also waits for a Unity Editor instance (unity_gate), at most timeout_s,
        saying why through say; past that it returns -1 "no room to run unity: ...", which a batch treats as a
        busy tool. Not for an item's own checks: its lane item already counts as an instance, so it would wait
        on itself."""
        t = self.spec(name)
        cmd, run_cwd = self.build(name, argv, cwd)
        # Exclusive means one run at a time per project folder (Unity locks its folder), so copies
        # of a project in different folders can run side by side.
        lock = _lock(f"{name}:{os.path.normcase(run_cwd)}") if t.get("exclusive") else None
        need = {"cpu": float(t.get("cpu", 1)), "ram": float(t.get("ram_gb", 1)), "vram": float(t.get("vram_gb", 0))}
        deadline = time.time() + timeout_s
        if lock and not lock.acquire(timeout=timeout_s):
            return -1, f"{name} stayed busy with another check for {timeout_s // 60} minutes"
        rid, token, gated = None, object(), budget and name == "unity" and self.unity_gate
        try:
            while True:                      # wait for room on the machine, like a session would
                ok, gpu, why = fits(dict(need))
                if ok:
                    with _UNITY_GATE if gated else contextlib.nullcontext():
                        why = self.unity_gate() if gated else ""
                        if not why:          # the budget check and the reservation as one step
                            with _ACTIVE_GUARD:
                                _NEXT[0] += 1
                                rid = _NEXT[0]
                                _ACTIVE[rid] = {"id": f"tool{rid}", "role": "tool", "provider": "tool", "model": name,
                                                "res_cpu": need["cpu"], "res_ram": need["ram"], "res_vram": need["vram"],
                                                "gpu_index": gpu, "status": "running", "started": time.time(),
                                                "cwd": run_cwd}
                            break
                    self._gate_wait(token, why, say)
                if time.time() > deadline:
                    return -1, f"no room to run {name}: {why}"
                time.sleep(GATE_POLL_S)
            if token in self.waiting:        # waited for a Unity instance: the run gets its whole time limit
                self._gate_done(token)
                deadline = time.time() + timeout_s
            if name == "unity":
                self.seed_library(run_cwd)
            env = dict(os.environ)
            if tag:
                env["AOS_SESSION_TAG"] = tag
            if gpu is not None:
                env["CUDA_VISIBLE_DEVICES"] = str(gpu)
            self.log("tools", f"{name}: {' '.join(cmd[1:])[:200]}")
            results = unity_results.result_places(argv, run_cwd) if name == "unity" else {}
            results = [results["project"]] if results else []      # Unity takes a relative path from the project
            for again in (True, False):
                why = unity_results.drop_results(results)
                if why:
                    return -1, f"no fresh test results: {why}"
                started = time.time()
                p = subprocess.run(cmd, cwd=run_cwd if os.path.isdir(run_cwd) else cwd, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", creationflags=NO_WINDOW, env=env,
                                   timeout=max(30, deadline - time.time()))
                full = p.stdout + p.stderr
                if name == "unity":
                    unity_runs.record(os.path.join(self.cfg.dir, "logs"), started, time.time(),
                                      "batch" if tag else "check", p.returncode)
                fault = unity_fault(p.returncode, full) if name == "unity" else ""
                digest = self._digest(name, argv, full, run_cwd)
                if not fault:
                    why = unity_results.stale_results(results, started) if results and p.returncode == 0 else ""
                    if why:
                        saved = re.search(r"^Full log: .*$", digest, re.M)
                        return -1, f"no fresh test results: {why}" + (f". {saved.group(0)}" if saved else "")
                    return p.returncode, digest
                self.log("tools", f"unity: {fault} (exit {p.returncode})" + ("; running it once more" if again else ""))
            saved = re.search(r"^Full log: .*$", digest, re.M)
            return -1, f"{fault}, twice in a row" + (f". {saved.group(0)}" if saved else "")
        except subprocess.TimeoutExpired:
            return -1, f"{name} timed out"
        finally:
            self._gate_done(token)
            if rid is not None:
                with _ACTIVE_GUARD:
                    _ACTIVE.pop(rid, None)
            if lock:
                lock.release()
