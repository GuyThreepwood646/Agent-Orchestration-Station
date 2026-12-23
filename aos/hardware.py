"""Live CPU, RAM and GPU readings, per-process usage, and Ollama model sizes."""
import os
import re
import shutil
import subprocess
import threading
import time

import psutil

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _run(cmd, timeout=10):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                              creationflags=NO_WINDOW).stdout
    except Exception:
        return ""


class Hardware:
    """Samples the machine every few seconds in a background thread; snapshot() is cheap."""

    def __init__(self, interval=3.0, idle_interval=15.0, busy_for=30.0):
        # interval: the sampling gap while someone asked for a reading lately (dashboard or scheduler).
        # idle_interval: the gap once nobody has asked for `busy_for` seconds. nvidia-smi costs about
        # 70 ms per run, so an idle app should not run it every few seconds.
        self.interval = interval
        self.idle_interval = idle_interval
        self.busy_for = busy_for
        self._asked = 0.0          # last time snapshot() was called
        self._snap = {}
        self._lock = threading.Lock()
        self._ollama_sizes = {}
        self._ollama_checked = 0
        psutil.cpu_percent(None)
        self._sample()
        threading.Thread(target=self._loop, daemon=True, name="hardware").start()

    def _loop(self):
        while True:
            busy = time.time() - self._asked < self.busy_for
            time.sleep(self.interval if busy else self.idle_interval)
            try:
                self._sample()
            except Exception:
                pass

    def _gpus(self):
        if not shutil.which("nvidia-smi"):
            return []
        out = _run(["nvidia-smi", "--query-gpu=index,name,memory.total,memory.used,utilization.gpu",
                    "--format=csv,noheader,nounits"])
        gpus = []
        for line in out.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) == 5:
                idx, name, total, used, util = parts
                gpus.append({"index": int(idx), "name": name, "vram_total_gb": round(float(total) / 1024, 2),
                             "vram_used_gb": round(float(used) / 1024, 2), "util_pct": float(util)})
        return gpus

    def _sample(self):
        vm = psutil.virtual_memory()
        snap = {
            "ts": time.time(),
            "cpu_pct": psutil.cpu_percent(None),
            "cpu_count": psutil.cpu_count(logical=True),
            "ram_total_gb": round(vm.total / 2**30, 2),
            "ram_avail_gb": round(vm.available / 2**30, 2),
            "gpus": self._gpus(),
        }
        with self._lock:
            self._snap = snap

    def snapshot(self):
        # Callers: App.summary (dashboard state poll), Engine.fits (scheduler and tool room checks),
        # Engine.state (dashboard state poll). Each call marks the readings as wanted.
        self._asked = time.time()
        with self._lock:
            return dict(self._snap)

    _procs = {}                 # pid -> psutil.Process, kept so cpu_percent measures since the last call
    _procs_lock = threading.Lock()

    @staticmethod
    def _proc(pid):
        with Hardware._procs_lock:
            p = Hardware._procs.get(pid)
            if p is None or not p.is_running():
                p = Hardware._procs[pid] = psutil.Process(pid)
                p.cpu_percent(None)         # the first call only starts the measurement
            return p

    @staticmethod
    def process_usage(pid):
        """CPU % and RSS of a process and all of its children (the CLI usually spawns helpers).
        CPU is measured since the previous call for the same process, so the first reading is low."""
        try:
            p = Hardware._proc(pid)
            procs = [p] + [Hardware._proc(c.pid) for c in p.children(recursive=True)]
        except psutil.Error:
            return None
        cpu = ram = 0.0
        for q in procs:
            try:
                cpu += q.cpu_percent(None)
                ram += q.memory_info().rss
            except psutil.Error:
                pass
        with Hardware._procs_lock:          # forget processes that have ended
            for k in [k for k, v in Hardware._procs.items() if not v.is_running()]:
                Hardware._procs.pop(k, None)
        return {"cpu_pct": round(cpu, 1), "ram_gb": round(ram / 2**30, 2), "procs": len(procs)}

    @staticmethod
    def created(pid):
        """When the process with this pid was created (psutil's create time), or None when there is none."""
        try:
            return psutil.Process(pid).create_time()
        except psutil.Error:
            return None

    @staticmethod
    def is_same_process(pid, created=None, windows=(), slack=2.0):
        """True only when pid is the process we meant. Windows reuses process ids, so a pid saved before a
        restart may now belong to something else. With `created` (the create time taken when we started it)
        the process must have been created then, within slack seconds. Without it (a row from before the
        column existed) the create time must fall in one of `windows`, [(earliest, latest)] built from times
        the row itself holds. Any doubt is False: the caller leaves the process alone."""
        ct = Hardware.created(pid)
        if ct is None:
            return False
        if created:
            return abs(ct - created) <= slack
        return any(lo <= ct <= hi for lo, hi in windows if lo and hi)

    @staticmethod
    def kill_tree(pid):
        try:
            p = psutil.Process(pid)
            for c in p.children(recursive=True):
                try:
                    c.kill()
                except psutil.Error:
                    pass
            p.kill()
        except psutil.Error:
            pass

    # Services a tool starts for everyone (Unity's licensing client and shader compiler, build and compiler
    # servers, git's file-watch daemon, adb, Ollama): they inherit a session's tag but outlive it on purpose.
    _SHARED_NAMES = {"unity.licensing.client.exe", "unityshadercompiler.exe", "unitypackagemanager.exe",
                     "bee_backend.exe", "vbcscompiler.exe", "msbuild.exe", "adb.exe", "ollama.exe",
                     "ollama app.exe", "ollama_llama_server.exe", "gradle.exe"}
    _SHARED_CMD = ("fsmonitor--daemon", "build-server", "gradledaemon", "kotlin-compile-daemon", "--nodereuse:true")

    @staticmethod
    def session_tag(db_path, sid, started):
        """A name for one session that every process it starts carries in its environment (AOS_SESSION_TAG).
        The environment is inherited by grandchildren and stays after their parent is gone, and it is
        read back from the live process, so a reused pid cannot match. It is built from what the session row
        holds, so an AOS process that adopts the session after a restart computes the same tag."""
        import hashlib
        key = f"{os.path.abspath(db_path or '')}|{sid}|{started or 0:.3f}"
        return hashlib.sha1(key.encode()).hexdigest()[:20]

    @staticmethod
    def _window_pids():
        """Process ids that own a visible top-level window, or None when the windows cannot be listed
        (then nothing is swept). A headless program has no such window."""
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            pids = set()
            cb_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

            def cb(hwnd, _):
                if user32.IsWindowVisible(hwnd):
                    pid = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    pids.add(pid.value)
                return True
            if not user32.EnumWindows(cb_type(cb), 0):
                return None
            return pids
        except Exception:
            return None

    @staticmethod
    def kill_tagged(tag, started=0, keep_pids=(), window_pids=None):
        """End every process whose environment carries this session tag, however far it has drifted from
        the session's process tree, except shared services (see _SHARED_NAMES), keep_pids (AOS itself) and
        anything the user may be looking at: a tagged process with a visible window (a browser, an editor,
        Unity Hub), and every tagged process above or below one. A process older than the session's start
        is left alone. Returns [(pid, name)] of what was stopped; nothing when the windows cannot be listed."""
        if not tag:
            return []
        windows = (window_pids or Hardware._window_pids)()
        if windows is None:
            return []
        me = os.getpid()
        found = {}
        for p in psutil.process_iter():
            try:
                if p.pid in (me, 0) or p.pid in keep_pids:
                    continue
                # Most processes are older than the session: skip them before the costly environment read.
                # Only the time psutil already read when it made the object (_create_time) is used here: asking
                # create_time() for a process we may not open takes a slow system-wide query (7 s cold here).
                born = getattr(p, "_create_time", None)
                if started and born is not None and born < started - 5:
                    continue
                if (p.environ() or {}).get("AOS_SESSION_TAG") != tag:
                    continue
                if started and p.create_time() < started - 5:
                    continue
                name = (p.name() or "").lower()
                cmd = " ".join(p.cmdline()).lower()
                if name in Hardware._SHARED_NAMES or any(k in cmd for k in Hardware._SHARED_CMD):
                    continue
                found[p.pid] = (p, p.ppid())
            except (psutil.Error, OSError):
                continue
        shown = set()
        for pid in found:                       # mark each windowed process and its tagged ancestors
            if pid in windows:
                cur, seen = pid, set()
                while cur in found and cur not in seen:
                    seen.add(cur)
                    shown.add(cur)
                    cur = found[cur][1]
        for pid in found:                       # and its tagged descendants
            cur, seen = pid, set()
            while cur in found and cur not in seen:
                seen.add(cur)
                if cur in windows:
                    shown.add(pid)
                    break
                cur = found[cur][1]
        done = []
        for pid, (p, _) in found.items():
            if pid in shown:
                continue
            try:
                n = p.name()
                p.kill()
                done.append((pid, n))
            except psutil.Error:
                pass
        return done

    def ollama_model_gb(self, model):
        """Model size on disk from `ollama list`, cached for a minute. Used to estimate VRAM."""
        if time.time() - self._ollama_checked > 60:
            self._ollama_checked = time.time()
            sizes = {}
            for line in _run(["ollama", "list"]).splitlines()[1:]:
                m = re.match(r"(\S+)\s+\S+\s+([\d.]+)\s*(GB|MB)", line)
                if m:
                    gb = float(m.group(2)) / (1024 if m.group(3) == "MB" else 1)
                    sizes[m.group(1)] = gb
                    sizes.setdefault(m.group(1).split(":")[0], gb)
            if sizes:
                self._ollama_sizes = sizes
        return self._ollama_sizes.get(model) or self._ollama_sizes.get(model + ":latest")
