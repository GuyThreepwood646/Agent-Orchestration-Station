"""Holds every open repository. One Engine per repo; all of them share one hardware monitor and
one budget, so two repos never reserve the same GPU memory or CPU cores."""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

import psutil

from .engine import Engine
from .config import DEFAULTS
from .hardware import Hardware
from .models import ModelCatalog
from .supervisor import write_json

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Set by the dev supervisor (aos/supervisor.py) for the worker it starts. Read once, then removed from
# the environment: agent sessions inherit os.environ and must not see it.
CONTROL_DIR = os.environ.pop("AOS_CONTROL_DIR", "") or None
DRAIN_WAIT = 120           # seconds a reload waits for in-flight work to finish before it goes anyway
# A batch's test run lives in a thread of this worker and cannot be handed over, and a Unity run takes far longer
# than DRAIN_WAIT: a reload waits this long for running batches before it gives up on them.
BATCH_WAIT = 45 * 60

# AOS_SETTINGS lets tests (or a second setup) use their own list of open repos.
SETTINGS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".aos-app.json")


def settings_path():
    """AOS_SETTINGS as it is now, else SETTINGS. Read when used, not at import, so a test that sets
    AOS_SETTINGS after importing aos still keeps its open repos out of the real file."""
    return os.environ.get("AOS_SETTINGS") or SETTINGS


def library_folder():
    """aos-library, beside the settings file (the AOS folder): what AOS keeps across projects, such as the
    rules kept for other projects (aos/rulekeep.py). Follows AOS_SETTINGS, so a test keeps it out of the real folder."""
    return os.path.join(os.path.dirname(os.path.abspath(settings_path())), "aos-library")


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
        self.request_stop = None   # set by __main__: shuts the HTTP server down (called from a thread)
        self.reload_state = ""     # "", "waiting" (for a batch), "draining" or "restarting" (dev reload)
        self._force = False
        self._reload_lock = threading.Lock()
        # Services the previous worker handed over (dev mode); the voice server is always stopped.
        handed = read_handover(handover_path()) if self.supervised else {}
        self.services = Services(handed)
        from .voice import Voice
        self.voice = Voice()
        self.models = ModelCatalog(service_running=self.services.running)
        # Warm the model lists so the Settings dropdowns are ready when first opened.
        threading.Thread(target=self.models.get, args=(DEFAULTS["providers"],), daemon=True).start()
        self.engines = {}          # normalized path -> Engine
        self.lock = threading.Lock()
        self._save_lock = threading.Lock()
        self.settings = {"open": [], "recent": [], "away": False, "workspaces_open": [], "workspaces_recent": []}
        self.workspaces = {}       # normalized folder -> Workspace
        self._ws_opened = {}       # normalized folder -> member keys that workspace opened itself
        self._joining = {}         # member key -> the Workspace now opening it
        from . import migrate
        self.settings_file = settings_path()
        migrate.app_settings(self.settings_file)
        if os.path.exists(self.settings_file):
            try:
                with open(self.settings_file, encoding="utf-8") as f:
                    self.settings.update(json.load(f))
            except ValueError:
                pass
        for k in ("machines", "machines_adopted"):     # kept on disk only (aos/machines.py load_app, App._save)
            self.settings.pop(k, None)
        if "jira" in self.settings:        # the Jira section keeps three strings (aos/trackers/jira.py)
            from .trackers.jira import normalize_app
            self.settings["jira"] = normalize_app(self.settings["jira"])

    def _save(self):
        from . import machines
        with self._save_lock, machines.APP_LOCK:
            path = getattr(self, "settings_file", None) or settings_path()
            # The machine list (and which projects' older rows were merged into it) is written by aos/machines.py
            # straight to the file; what is on disk is kept, never this copy.
            data = {k: v for k, v in self.settings.items() if k not in (machines.APP_KEY, machines.ADOPTED_KEY)}
            disk = machines._read_settings(path)
            for k in (machines.APP_KEY, machines.ADOPTED_KEY):
                if k in disk:
                    data[k] = disk[k]
            write_json(path, data)                   # tries again while a virus scanner holds the file

    def start_phone(self):
        """Start the Telegram bridge (idle until a bot token is saved in Settings)."""
        from .telegram import Telegram
        self.telegram = Telegram(self)

    def start_phone_dash(self, port):
        """The dashboard on the owner's phone over Meshnet (off until it is turned on in Settings)."""
        from .phonedash import PhoneDash
        self.phone_dash = PhoneDash(self, port)

    def reopen_last(self):
        """Open the repos that were open when the app last stopped. Returns any that failed."""
        failed = []
        for f in list(self.settings.get("workspaces_open", [])):
            try:
                self.open_workspace(f)
            except Exception as e:
                failed.append(f"{f}: {e}")
                if "already open" not in str(e):
                    self.settings["workspaces_open"] = [x for x in self.settings["workspaces_open"] if _key(x) != _key(f)]
        for p in list(self.settings["open"]):
            try:
                self.open(p)
            except Exception as e:
                failed.append(f"{p}: {e}")
                if "already open" not in str(e):
                    self.settings["open"].remove(p)
        self._save()
        return failed

    def workspace(self, folder):
        ws = self.workspaces.get(_key(folder or ""))
        if not ws:
            raise ValueError("that workspace is not open")
        return ws

    def _workspace_of(self, key):
        """The open, trusted workspace (or the one opening) that holds this repository as a working member."""
        if key in self._joining:
            return self._joining[key]
        for ws in self.workspaces.values():
            if ws.trusted and any(_key(m["path"]) == key for m in ws.working):
                return ws
        return None

    def open_workspace(self, folder):
        """Load a workspace and open its working members (only when its file is trusted). A member that
        another open workspace holds is refused before anything opens."""
        from .workspace import Workspace
        ws = Workspace(folder)
        fkey = _key(ws.folder)
        if fkey in self.workspaces:
            raise ValueError("this workspace is already open")
        mine = [_key(m["path"]) for m in ws.working]
        for ok, other in self.workspaces.items():
            held = {_key(m["path"]) for m in other.working} & set(mine)
            if held:
                raise ValueError(f"{sorted(held)[0]} already belongs to the open workspace {other.name}")
        opened = []
        if ws.trusted:
            # Known before its engines start, so no item starts without the workspace's approval holds.
            self._joining.update({k: ws for k in mine})
            for m in ws.working:
                k = _key(m["path"])
                was_open = k in self.engines
                try:
                    eng = self.open(m["path"])
                    eng.workspace = ws
                    if ws.local_mode and not eng.cfg["local_mode"] and eng.cfg.trusted:
                        eng.cfg.update(dict(eng.cfg.data, local_mode=True))
                except Exception:
                    for k2 in mine:
                        self._joining.pop(k2, None)
                        if k2 in self.engines:
                            self.engines[k2].workspace = None
                    for k2 in opened:        # leave nothing half open
                        try:
                            self.close(k2)
                        except Exception:
                            pass
                    raise
                if not was_open:
                    opened.append(k)
        with self.lock:
            self.workspaces[fkey] = ws
            self._ws_opened[fkey] = opened
            for k in mine:
                self._joining.pop(k, None)
            for lst in ("workspaces_open", "workspaces_recent"):
                self.settings[lst] = [p for p in self.settings.get(lst, []) if _key(p) != fkey]
            self.settings["workspaces_open"].append(ws.folder)
            self.settings["workspaces_recent"] = [ws.folder] + self.settings["workspaces_recent"][:14]
            self._save()
        return ws

    def close_workspace(self, folder):
        fkey = _key(folder)
        with self.lock:
            if fkey not in self.workspaces:
                return
            mine = [k for k in self._ws_opened.get(fkey, []) if k in self.engines]
            if any(self.engines[k].busy() for k in mine):
                raise ValueError("a member of this workspace still has running sessions, a batch or a plan; stop them first")
        for k in mine:
            self.close(self.engines[k].repo)
        with self.lock:
            ws = self.workspaces.pop(fkey)
            for m in ws.working:
                eng = self.engines.get(_key(m["path"]))
                if eng:
                    eng.workspace = None
            self._ws_opened.pop(fkey, None)
            self.settings["workspaces_open"] = [p for p in self.settings["workspaces_open"] if _key(p) != fkey]
            self._save()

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
                if getattr(self, "reload_state", "") in ("draining", "restarting"):
                    self.engines[key].begin_drain()     # opened during a reload: it starts no work either
            eng = self.engines[key]
            eng.workspace = self._workspace_of(key)
            eng.away = bool(self.settings.get("away"))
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

    def shutdown(self, handover=False):
        """Stop every repo's sessions and the services AOS started, so nothing is left running.
        handover=True (a dev reload): sessions and services keep running for the next worker to take
        over; the services are written to services.json for it."""
        if getattr(self, "phone_dash", None):
            self.phone_dash.stop()          # first, so the phone starts nothing while the rest stops
        for eng in list(self.engines.values()):
            try:
                eng.stop(kill_sessions=not handover)
            except Exception:
                pass
        if handover:
            write_handover(handover_path(), self.services.handover_records())
        else:
            self.services.stop_all_ours()
        self.voice.stop()       # its server exits with this process (voice/server.py --parent), so it is stopped
        if getattr(self, "telegram", None):
            self.telegram.stop()

    # ---- dev mode (see aos/supervisor.py)
    @property
    def supervised(self):
        return CONTROL_DIR is not None

    def start_dev(self):
        """Dev mode: watch for the supervisor's reload.request and reload when it appears."""
        if not self.supervised:
            return
        path = os.path.join(CONTROL_DIR, "reload.request")

        def watch():
            while True:
                time.sleep(0.5)
                if not os.path.exists(path):
                    continue
                force = False
                try:
                    with open(path, encoding="utf-8") as f:
                        force = bool(json.load(f).get("force"))
                except (OSError, ValueError, AttributeError):
                    pass
                try:
                    os.remove(path)            # the worker acts on it once
                except OSError:
                    pass
                try:
                    self.begin_reload(force=force)
                except ValueError:
                    pass

        threading.Thread(target=watch, daemon=True, name="dev-reload-watch").start()

    def begin_reload(self, force=False):
        """Restart this worker so the supervisor starts it again on the new code. Agent sessions keep
        running and the next worker takes them over. Nothing new starts while in-flight work finishes
        (Engine.drained). A running batch is waited for first, while other work goes on (see _finish_reload).
        Calling it again while a reload runs only adds force."""
        if not self.supervised:
            raise ValueError("AOS is not running under the dev supervisor")
        with self._reload_lock:
            if self.reload_state:
                self._force = self._force or force
                return
            with self.lock:
                self.reload_state = "waiting"
                self._force = force
        threading.Thread(target=self._finish_reload, daemon=True, name="dev-reload").start()

    def _finish_reload(self, tick=0.5):
        """Wait for running batches (other work goes on meanwhile), then drain: nothing new starts and in-flight
        work gets DRAIN_WAIT to reach a safe point, or longer for a batch that began before the drain did; then
        restart. Force skips the waiting. A batch cut off anyway is aborted by the next worker (Engine._recover)."""
        start = time.time()

        def engines():
            with self.lock:
                return list(self.engines.values())

        def batching():
            return time.time() < start + BATCH_WAIT and any(_batch_running(e) for e in engines())
        if batching() and not self._force:
            print("AOS dev: reload waits for the running batch to finish", file=sys.stderr, flush=True)
        while not self._force and batching():
            time.sleep(tick)
        self.reload_state = "draining"
        for eng in engines():
            try:
                eng.begin_drain()
            except Exception as e:
                print(f"AOS dev: could not drain {eng.repo}: {e}", file=sys.stderr, flush=True)
        print("AOS dev: reloading; letting running work reach a safe point", file=sys.stderr, flush=True)
        deadline = time.time() + DRAIN_WAIT
        while not self._force:
            if all(_drained(eng) for eng in engines()):
                break
            if time.time() > deadline and not batching():
                print("AOS dev: work did not finish in time; reloading anyway", file=sys.stderr, flush=True)
                break
            time.sleep(tick)
        self.reload_state = "restarting"
        if self.request_stop:
            self.request_stop()

    def dev_status(self):
        """None unless supervised; else the supervisor's status.json plus reload_state."""
        if not self.supervised:
            return None
        try:
            with open(os.path.join(CONTROL_DIR, "status.json"), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        d["reload_state"] = self.reload_state
        return d

    def get(self, path):
        eng = self.engines.get(_key(path or ""))
        if not eng:
            raise ValueError("that repository is not open")
        return eng

    def set_away(self, on):
        """Work without me, for every open repository: the orchestrator stands in for you (Engine.autopilot)."""
        on = bool(on)
        with self.lock:
            self.settings["away"] = on
            self._save()
            for eng in self.engines.values():
                eng.away = on
                eng.log("away", "Work without me is on: the orchestrator stands in for you" if on
                        else "Work without me is off: decisions wait for you again")
        return on

    def summary(self):
        repos = []
        for eng in list(self.engines.values()):
            items = eng.store.query("SELECT status, COUNT(*) n FROM work_items GROUP BY status")
            counts = {r["status"]: r["n"] for r in items}
            repos.append({"path": eng.repo, "name": os.path.basename(eng.repo),
                          "running": len(eng.live_sessions()), "ready": counts.get("ready", 0),
                          "queued": counts.get("queued", 0), "proposed": counts.get("proposed", 0)})
        open_keys = {_key(r["path"]) for r in repos}
        wss = [{"name": w.name, "folder": w.folder, "trusted": w.trusted, "local_mode": w.local_mode,
                "members": len(w.members)} for w in list(self.workspaces.values())]
        return {"repos": repos, "workspaces": wss,
                "workspaces_recent": [p for p in self.settings.get("workspaces_recent", []) if _key(p) not in self.workspaces],
                "recent": [p for p in self.settings["recent"] if _key(p) not in open_keys],
                "hardware": self.hw.snapshot(), "services": self.services.status(),
                "away": bool(self.settings.get("away"))}


def _batch_running(eng):
    try:
        return eng.batch_lock.locked()
    except Exception:
        return False


def _drained(eng):
    try:
        return eng.drained()
    except Exception as e:
        print(f"AOS dev: drain check failed for {eng.repo}: {e}", file=sys.stderr, flush=True)
        return True


def handover_path():
    """services.json in the dev control folder, or None when AOS is not supervised."""
    return os.path.join(CONTROL_DIR, "services.json") if CONTROL_DIR else None


def read_handover(path):
    """What the previous worker left running, read once: the file is deleted. Entries are checked
    against the live process when they are adopted, since a pid can be reused."""
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    try:
        os.remove(path)
    except OSError:
        pass
    return data if isinstance(data, dict) else {}


def write_handover(path, records):
    if not path:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)
    os.replace(tmp, path)


def process_record(pid):
    """What a later worker needs to find this process again and tell it is the same one."""
    try:
        return {"pid": pid, "create_time": psutil.Process(pid).create_time()}
    except psutil.Error:
        return None


class Services:
    """Local services a provider needs (Ollama). Never started automatically. AOS stops only a
    service it started itself; one started elsewhere is reported, never killed. In dev mode a service
    started by the previous worker is adopted (by pid) and counts as started here."""

    def __init__(self, handed=None):
        self.procs = {}            # name -> Popen we started
        self.adopted = {}          # name -> psutil.Process started by the previous worker
        self.cache = {}            # name -> (time, running)
        for name, rec in (handed or {}).items():
            if name == "voice" or not isinstance(rec, dict):
                continue
            try:
                p = psutil.Process(int(rec["pid"]))
                if abs(p.create_time() - float(rec["create_time"])) < 1.0:
                    self.adopted[name] = p
            except (psutil.Error, KeyError, TypeError, ValueError):
                pass

    def _adopted_alive(self, name):
        p = self.adopted.get(name)
        return p is not None and p.is_running()

    def handover_records(self):
        """Services AOS started, for the next worker to adopt. Nothing is stopped here."""
        out = {}
        for name, p in self.procs.items():
            rec = process_record(p.pid) if p.poll() is None else None
            if rec:
                out[name] = rec
        for name, p in self.adopted.items():
            rec = process_record(p.pid) if p.is_running() else None
            if rec:
                out[name] = rec
        return out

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
                ours = (name in self.procs and self.procs[name].poll() is None) or self._adopted_alive(name)
                out[name] = {"running": self.running(name), "started_here": ours,
                             "installed": bool(_which(prov["service"]["start"][0]))}
        return out

    @staticmethod
    def start_env(name, gpu=""):
        """The environment a service starts with. gpu: the card UUID Ollama is pinned to (the ollama_gpu
        setting); it alone is then visible to `ollama serve`, so its models load only there."""
        env = dict(os.environ)
        if name == "ollama" and str(gpu or "").strip():
            env["CUDA_VISIBLE_DEVICES"] = str(gpu).strip()
        return env

    def start(self, name, gpu=""):
        spec = self._spec(name)
        if not spec:
            raise ValueError(f"{name} has no service to start")
        if self.running(name, max_age=0):
            return "already running"
        exe = shutil.which(spec["start"][0])
        if not exe:
            raise ValueError(f"'{spec['start'][0]}' is not installed or not on PATH")
        self.procs[name] = subprocess.Popen([exe, *spec["start"][1:]], stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL, creationflags=NO_WINDOW,
                                            env=self.start_env(name, gpu))
        for _ in range(20):
            time.sleep(0.5)
            if self.running(name, max_age=0):
                return "started"
        return "starting"

    def stop(self, name):
        p = self.procs.get(name)
        if p and p.poll() is None:
            pid = p.pid
        elif self._adopted_alive(name):
            pid = self.adopted[name].pid
        else:
            self.adopted.pop(name, None)
            if self.running(name, max_age=0):
                raise ValueError(f"{name} is running but was not started by AOS; stop it where it was started")
            return "not running"
        Hardware.kill_tree(pid)           # its model runners are child processes; this unloads them
        self.procs.pop(name, None)
        self.adopted.pop(name, None)
        self.cache.pop(name, None)
        return "stopped"

    def stop_all_ours(self):
        for name in list(self.procs) + list(self.adopted):
            try:
                self.stop(name)
            except Exception:
                pass


_PICKER = """
import sys, tkinter
from tkinter import filedialog
root = tkinter.Tk(); root.withdraw(); root.attributes("-topmost", True)
if sys.argv[3] == "file":
    print(filedialog.askopenfilename(title=sys.argv[2], initialdir=sys.argv[1]))
else:
    print(filedialog.askdirectory(title=sys.argv[2], initialdir=sys.argv[1], mustexist=True))
"""


def _pick(kind, initial, title):
    """Native picker on this desktop. Tk runs in its own short-lived process: it must own its main thread,
    and the server's request threads are not that."""
    import sys
    start = os.path.expanduser("~")
    if initial:
        initial = os.path.expanduser(str(initial))
        start = initial if os.path.isdir(initial) else (os.path.dirname(initial) if os.path.isdir(os.path.dirname(initial)) else start)
    p = subprocess.run([sys.executable, "-c", _PICKER, start, title, kind], capture_output=True, text=True, timeout=600)
    path = p.stdout.strip()
    return os.path.abspath(path) if path else None


def browse_folder(initial=None, title="Choose a git repository for AOS"):
    return _pick("folder", initial, title)


def browse_file(initial=None, title="Choose the program"):
    return _pick("file", initial, title)
