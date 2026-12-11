"""Holds every open repository. One Engine per repo; all of them share one hardware monitor and
one budget, so two repos never reserve the same GPU memory or CPU cores."""
import json
import os
import shutil
import socket
import subprocess
import threading
import time

from .engine import Engine
from .config import DEFAULTS
from .hardware import Hardware
from .models import ModelCatalog

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# AOS_SETTINGS lets tests (or a second setup) use their own list of open repos.
SETTINGS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".aos-app.json")


def settings_path():
    """AOS_SETTINGS as it is now, else SETTINGS. Read when used, not at import, so a test that sets
    AOS_SETTINGS after importing aos still keeps its open repos out of the real file."""
    return os.environ.get("AOS_SETTINGS") or SETTINGS


def _key(path):
    return os.path.normcase(os.path.abspath(path))


# shutil.which walks every PATH folder; the dashboard asks on every poll. A program's location rarely
# changes within a minute, so the answer is kept for a minute.
_WHICH = {}                # program -> (time, path or None)
_WHICH_MAX_AGE = 60


def _which(program):
    hit = _WHICH.get(program)
    if hit and time.time() - hit[0] < _WHICH_MAX_AGE:
        return hit[1]
    found = shutil.which(program)
    _WHICH[program] = (time.time(), found)
    return found


class App:
    def __init__(self):
        self.hw = Hardware()
        self.services = Services()
        from .voice import Voice
        self.voice = Voice()
        self.models = ModelCatalog(service_running=self.services.running)
        # Warm the model lists so the Settings dropdowns are ready when first opened.
        threading.Thread(target=self.models.get, args=(DEFAULTS["providers"],), daemon=True).start()
        self.engines = {}          # normalized path -> Engine
        self.lock = threading.Lock()
        self._save_lock = threading.Lock()
        self.settings = {"open": [], "recent": []}
        from . import migrate
        self.settings_file = settings_path()
        migrate.app_settings(self.settings_file)
        if os.path.exists(self.settings_file):
            try:
                with open(self.settings_file, encoding="utf-8") as f:
                    self.settings.update(json.load(f))
            except ValueError:
                pass

    def _save(self):
        with self._save_lock:
            path = getattr(self, "settings_file", None) or settings_path()
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=2)
            os.replace(tmp, path)

    def start_phone(self):
        """Start the Telegram bridge (idle until a bot token is saved in Settings)."""
        from .telegram import Telegram
        self.telegram = Telegram(self)

    def reopen_last(self):
        """Open the repos that were open when the app last stopped. Returns any that failed."""
        failed = []
        for p in list(self.settings["open"]):
            try:
                self.open(p)
            except Exception as e:
                failed.append(f"{p}: {e}")
                if "already open" not in str(e):
                    self.settings["open"].remove(p)
        self._save()
        return failed

    def _peers_of(self, key):
        def peers():
            out = []
            for k, eng in list(self.engines.items()):
                if k != key:
                    for s in eng.live_sessions():
                        s["repo"] = eng.repo
                        out.append(s)
            return out
        return peers

    def open(self, path):
        path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
        if not os.path.isdir(path):
            raise ValueError(f"{path} is not a folder")
        key = _key(path)
        with self.lock:
            if key not in self.engines:
                self.engines[key] = Engine(path, hw=self.hw, peers=self._peers_of(key), services=self.services)
            eng = self.engines[key]
            eng.recheck_config()           # opened again: a change to its config since asks for trust again
            for lst in ("open", "recent"):
                self.settings[lst] = [p for p in self.settings[lst] if _key(p) != key]
            self.settings["open"].append(eng.repo)
            self.settings["recent"] = [eng.repo] + self.settings["recent"][:14]
            self._save()
        return eng

    def close(self, path):
        key = _key(path)
        with self.lock:
            eng = self.engines.get(key)
            if not eng:
                return
            if eng.busy():
                raise ValueError("this repo still has running sessions, a batch or a plan; stop them first")
            eng.stop()
            del self.engines[key]
            self.settings["open"] = [p for p in self.settings["open"] if _key(p) != key]
            self._save()

    def shutdown(self):
        """Stop every repo's sessions and the services AOS started, so nothing is left running."""
        for eng in list(self.engines.values()):
            try:
                eng.stop(kill_sessions=True)
            except Exception:
                pass
        self.services.stop_all_ours()
        self.voice.stop()
        if getattr(self, "telegram", None):
            self.telegram.stop()

    def get(self, path):
        eng = self.engines.get(_key(path or ""))
        if not eng:
            raise ValueError("that repository is not open")
        return eng

    def summary(self):
        repos = []
        for eng in list(self.engines.values()):
            items = eng.store.query("SELECT status, COUNT(*) n FROM work_items GROUP BY status")
            counts = {r["status"]: r["n"] for r in items}
            repos.append({"path": eng.repo, "name": os.path.basename(eng.repo),
                          "running": len(eng.live_sessions()), "ready": counts.get("ready", 0),
                          "queued": counts.get("queued", 0), "proposed": counts.get("proposed", 0)})
        open_keys = {_key(r["path"]) for r in repos}
        return {"repos": repos, "recent": [p for p in self.settings["recent"] if _key(p) not in open_keys],
                "hardware": self.hw.snapshot(), "services": self.services.status()}


class Services:
    """Local services a provider needs (Ollama). Never started automatically. AOS stops only a
    service it started itself; one started elsewhere is reported, never killed."""

    def __init__(self):
        self.procs = {}            # name -> Popen we started
        self.cache = {}            # name -> (time, running)

    @staticmethod
    def _spec(name):
        return DEFAULTS["providers"].get(name, {}).get("service")

    def running(self, name, max_age=5):
        spec = self._spec(name)
        if not spec:
            return True
        hit = self.cache.get(name)
        if hit and time.time() - hit[0] < max_age:
            return hit[1]
        host, port = "127.0.0.1", spec.get("check_port")
        env = os.environ.get(spec.get("host_env", ""), "")
        if env:
            hp = env.split("://")[-1].rstrip("/")
            host, _, p = hp.rpartition(":") if ":" in hp else (hp, "", "")
            host = host if host not in ("", "0.0.0.0") else "127.0.0.1"
            port = int(p) if p.isdigit() else port
        try:
            with socket.create_connection((host, port), timeout=0.3):
                ok = True
        except OSError:
            ok = False
        self.cache[name] = (time.time(), ok)
        return ok

    def status(self):
        out = {}
        for name, prov in DEFAULTS["providers"].items():
            if prov.get("service"):
                ours = name in self.procs and self.procs[name].poll() is None
                out[name] = {"running": self.running(name), "started_here": ours,
                             "installed": bool(_which(prov["service"]["start"][0]))}
        return out

    def start(self, name):
        spec = self._spec(name)
        if not spec:
            raise ValueError(f"{name} has no service to start")
        if self.running(name, max_age=0):
            return "already running"
        exe = shutil.which(spec["start"][0])
        if not exe:
            raise ValueError(f"'{spec['start'][0]}' is not installed or not on PATH")
        self.procs[name] = subprocess.Popen([exe, *spec["start"][1:]], stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        for _ in range(20):
            time.sleep(0.5)
            if self.running(name, max_age=0):
                return "started"
        return "starting"

    def stop(self, name):
        p = self.procs.get(name)
        if not p or p.poll() is not None:
            if self.running(name, max_age=0):
                raise ValueError(f"{name} is running but was not started by AOS; stop it where it was started")
            return "not running"
        Hardware.kill_tree(p.pid)         # its model runners are child processes; this unloads them
        self.procs.pop(name, None)
        self.cache.pop(name, None)
        return "stopped"

    def stop_all_ours(self):
        for name in list(self.procs):
            try:
                self.stop(name)
            except Exception:
                pass


_PICKER = """
import sys, tkinter
from tkinter import filedialog
root = tkinter.Tk(); root.withdraw(); root.attributes("-topmost", True)
print(filedialog.askdirectory(title="Choose a git repository for AOS", initialdir=sys.argv[1], mustexist=True))
"""


def browse_folder(initial=None):
    """Native folder picker on this desktop. Tk runs in its own short-lived process: it must own its
    main thread, and the server's request threads are not that."""
    import sys
    start = initial if initial and os.path.isdir(initial) else os.path.expanduser("~")
    p = subprocess.run([sys.executable, "-c", _PICKER, start], capture_output=True, text=True, timeout=600)
    path = p.stdout.strip()
    return os.path.abspath(path) if path else None
