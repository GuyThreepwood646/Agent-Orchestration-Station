"""Current look: the newest picture of each named screen of the merged game or app, with a short history, for the
dashboard. The pictures go to the browser only; none is put in a brief or a session's context.

They come from two places, both showing merged code only:
- AOS's own pictures of the pages in dev_server.screens, taken after a batch lands (no model is used);
- the pictures a play or look check saved: those sessions work from the base branch, not from unmerged work.

Small copies are kept under .aos/screens, apart from the evidence, which goes with its item. screens.json there is
{"screens": {key: {"name", "hidden", "shots": [oldest .. newest]}}, "error"}.
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urljoin

from . import git_ops, shots
from .tools import playwright_env

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Report types whose sessions picture the running game or app, from the base branch.
CHECK_TYPES = ("playtest", "integration-check", "scene-check", "visual-check", "feature-review")
# Working pictures of a check, not a screen: contact sheets, bursts, marked differences, crops.
NOT_A_SCREEN = re.compile(r"(?:^|[^a-z])(?:sheets?|bursts?|frames?|diff|crops?|zoom|contrast|cmp)(?:[^a-z]|$)", re.I)
MAX_EDGE = 1600
HISTORY = 10            # pictures kept per screen
SCREENS = 60            # screens kept; the one pictured longest ago goes first
SETTLE = 1.5            # seconds a page gets after loading before its picture is taken


class Screens:
    """The pictures under one folder and their index."""

    def __init__(self, folder):
        self.folder = folder
        self.index = os.path.join(folder, "screens.json")
        self.lock = threading.RLock()
        self.rev = 0                       # goes up with every change, so the page knows when to ask again
        self.data = {"screens": {}, "error": ""}
        try:
            with open(self.index, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d.get("screens"), dict):
                self.data = d
        except (OSError, ValueError, AttributeError):
            pass

    def save(self):
        os.makedirs(self.folder, exist_ok=True)
        with open(self.index + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        os.replace(self.index + ".tmp", self.index)
        self.rev += 1

    def _drop(self, shot):
        with contextlib.suppress(OSError):
            os.remove(os.path.join(self.folder, shot["id"] + ".jpg"))

    def add(self, name, path, at, commit, source):
        """Keep a small copy of the picture at path as the screen's newest. The same picture as the last one adds
        no history: the last one is only marked as seen again."""
        from PIL import Image
        with Image.open(path) as img:
            img = img.convert("RGB")
            img.thumbnail((MAX_EDGE, MAX_EDGE * 4))
            digest = hashlib.blake2b(img.tobytes(), digest_size=12).hexdigest()
            key = name.lower()
            with self.lock:
                s = self.data["screens"].setdefault(key, {"name": name, "hidden": False, "shots": []})
                have = s["shots"]
                now = {"at": at, "commit": commit or "", "source": source}
                if have and have[-1]["at"] >= at:
                    return
                if have and have[-1]["hash"] == digest:
                    have[-1].update(now)
                else:
                    id_ = hashlib.blake2b(f"{key}|{at}".encode(), digest_size=10).hexdigest()
                    os.makedirs(self.folder, exist_ok=True)
                    img.save(os.path.join(self.folder, id_ + ".jpg"), "JPEG", quality=85)
                    have.append(dict(now, id=id_, hash=digest))
                for old in have[:-HISTORY]:
                    self._drop(old)
                del have[:-HISTORY]
                al = self.data["screens"]
                while len(al) > SCREENS:
                    for old in al.pop(min(al, key=lambda k: al[k]["shots"][-1]["at"]))["shots"]:
                        self._drop(old)
                self.save()

    def hide(self, name, on):
        with self.lock:
            s = self.data["screens"].get(str(name).lower())
            if not s:
                raise ValueError("no such screen")
            s["hidden"] = bool(on)
            self.save()

    def error(self, text):
        with self.lock:
            if text != self.data.get("error"):
                self.data["error"] = text
                self.save()

    def find(self, id_):
        with self.lock:
            if any(x["id"] == id_ for s in self.data["screens"].values() for x in s["shots"]):
                return {"id": id_, "path": os.path.join(self.folder, id_ + ".jpg")}
        return None


class ScreensMixin:
    """The Engine's part: what goes in, and what the dashboard gets."""

    def _screens_init(self):
        self.screens = Screens(os.path.join(self.cfg.dir, "screens"))
        self.screens_busy = False
        self._since_cache = (None, {})

    # ---- pictures from play and look checks
    def _keep_check_screens(self, sid):
        """After a check's report is in: its pictures become the newest of the screens they are named after. Never
        raises: the session is finished, and nothing here may make AOS finish it again."""
        try:
            self._add_check_screens(sid)
        except Exception as e:                              # noqa: BLE001
            self.log("session", f"current look: s{sid}: {e}"[:300])

    def _add_check_screens(self, sid):
        s = self.store.get("sessions", sid)
        it = self.store.get("work_items", s["work_item_id"]) if s and s["work_item_id"] else None
        if not it or it["status"] != "reported" or it["task_type"] not in CHECK_TYPES:
            return
        for x in self.session_shots(s):
            name = os.path.splitext(x["name"])[0]
            if x["older"] or NOT_A_SCREEN.search(name):
                continue
            try:
                self.screens.add(name, x["path"], x["at"], s["base_commit"], f"{it['task_type']} #{it['id']}")
            except Exception as e:                          # a file no picture library reads
                self.log("session", f"current look: could not keep {x['name']}: {e}"[:300])

    def _backfill_screens(self):
        """Once per project: the pictures checks saved before AOS kept screens."""
        if os.path.exists(self.screens.index):
            return
        for r in self.store.query("SELECT session_id FROM work_items WHERE status='reported' AND session_id IS NOT NULL "
                                  f"AND task_type IN ({','.join('?' * len(CHECK_TYPES))}) ORDER BY id", CHECK_TYPES):
            self._keep_check_screens(r["session_id"])
        with self.screens.lock:
            self.screens.save()

    # ---- AOS's own pictures of a web app
    def _screens_wanted(self):
        dv = self.cfg["dev_server"]
        return bool((dv["command"] or "").strip() and dv["screens"]) and not self.local_mode

    def capture_screens_soon(self, wait=120):
        """Picture the configured pages of the merged app, on a thread of its own. It never affects a batch: a
        failure is only shown on the panel. wait: seconds to wait for the integration worktree to be free."""
        if not self._screens_wanted() or self.stopped or self._draining or self.screens_busy:
            return False
        self.screens_busy = True
        threading.Thread(target=self._capture_screens, args=(wait,), daemon=True).start()
        return True

    def _capture_screens(self, wait):
        try:
            if not self.batch_lock.acquire(timeout=wait):
                return                                      # another batch runs: it pictures them when it lands
            try:
                self.screens.error(self._picture_routes())
            finally:
                self._stop_dev_server(0)
                self.batch_lock.release()
        except Exception as e:                              # noqa: BLE001
            self.screens.error(str(e)[:600])
            self.log("batch", f"current look: {e}"[:300])
        finally:
            self.screens_busy = False

    def _picture_routes(self):
        """Run the merged app in the integration worktree and picture each page. Returns what went wrong, or ""."""
        from .engine import INTEGRATION_BRANCH
        env = {**os.environ, **playwright_env(self.cfg)}
        if not env.get("PLAYWRIGHT_BROWSERS_PATH"):
            return "No browsers folder is chosen: install Playwright from Requirements in Settings."
        head = git_ops.rev(self.repo, self.cfg["base_branch"])
        wt = self._integration_wt(head)
        git_ops.git(wt, "checkout", "-q", "-f", "-B", INTEGRATION_BRANCH, head)
        git_ops.git(wt, "clean", "-q", "-fd")
        prep = self._prepare_worktree(wt, "integration", os.path.join(self.logs, "prep-integration.log"), "integration")
        self._start_dev_server(0, wt, prep, os.path.join(self.logs, "dev-integration.log"))
        env.update(prep["env"], AOS_DASHBOARD_PORT=str(self.dashboard_port()),
                   AOS_BROWSE_LOG=os.path.join(self.logs, "browse.log"))
        base, bad = self._dev_url(prep["info"]["ports"]), []
        routes = list(self.cfg["dev_server"]["screens"])
        os.makedirs(self.screens.folder, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix="tmp-", dir=self.screens.folder)
        try:
            for route in routes:
                if self.stopped:
                    return "Stopped before every page was pictured."
                out = self._shoot(urljoin(base, route), tmp, env)
                saved = shots.SAVED.search(out)
                if saved and os.path.isfile(saved.group(1)):
                    self.screens.add(route, saved.group(1), time.time(), head, "AOS")
                else:
                    bad.append(f"{route}: {out.strip()[-200:] or 'no picture'}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.log("batch", f"current look: pictured {len(routes) - len(bad)} of {len(routes)} page(s) at {head[:10]}")
        return ("Not pictured: " + "; ".join(bad))[:600] if bad else ""

    def _shoot(self, url, cwd, env):
        """browse.py's output for one picture of url, saved under cwd."""
        argv = [sys.executable, "-X", "utf8", os.path.join(os.path.dirname(os.path.abspath(__file__)), "browse.py"),
                "shot", url, "--name", "screen", "--settle", str(SETTLE)]
        try:
            p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=90, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return "the page took too long"
        return p.stdout + p.stderr

    # ---- for the dashboard
    def screens_state(self):
        """What every poll carries: a few numbers. The page asks for the list itself when rev changes."""
        al = self.screens.data["screens"].values()
        return {"n": len(al), "rev": self.screens.rev, "busy": self.screens_busy, "can": self._screens_wanted()}

    def _changes_since(self, commit, head):
        """How many changes landed on the base branch after commit, or None when that cannot be told."""
        if self._since_cache[0] != head:
            self._since_cache = (head, {})
        seen = self._since_cache[1]
        if commit not in seen:
            r = git_ops.git(self.repo, "rev-list", "--count", "--first-parent", f"{commit}..{head}", check=False)
            seen[commit] = int(r.stdout) if r.returncode == 0 and r.stdout.strip().isdigit() else None
        return seen[commit]

    def screens_view(self):
        """Every screen, newest picture first, each with its history (newest first)."""
        head = None if self.local_mode else git_ops.rev(self.repo, self.cfg["base_branch"])
        with self.screens.lock:
            data = json.loads(json.dumps(self.screens.data))
        out = []
        for s in data["screens"].values():
            pics = [{k: x[k] for k in ("id", "at", "commit", "source")} for x in reversed(s["shots"])]
            if not pics:
                continue
            c = pics[0]["commit"]
            out.append({"name": s["name"], "hidden": s["hidden"], "shots": pics,
                        "since": self._changes_since(c, head) if head and c else None})
        out.sort(key=lambda s: -s["shots"][0]["at"])
        return {"screens": out, "error": data.get("error") or ""}

    def screen_data(self, id_, thumb=False):
        """(bytes, content type) of one kept picture, or None."""
        shot = self.screens.find(id_)
        try:
            return shots.data(shot, thumb) if shot else None
        except OSError:
            return None

    def screens_act(self, act, name=""):
        if act == "capture":
            if not self._screens_wanted():
                raise ValueError("Set a dev server command and the screens to picture in Settings first.")
            if self.batch_lock.locked() or self.screens_busy:
                raise ValueError("A batch or another run of pictures is using the integration worktree. Try again after it.")
            if not self.capture_screens_soon(wait=5):
                raise ValueError("AOS is stopping or restarting.")
        elif act in ("hide", "show"):
            self.screens.hide(name, act == "hide")
        else:
            raise ValueError("unknown action")
