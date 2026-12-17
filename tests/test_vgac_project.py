"""One VGAC project per game, assets sorted into the game's own art folders, and nothing left unclaimed.

A stand-in VGAC answers the project calls. Two vgac items start together: the first is asked to set the
game's project up (its brief says so, the helper may create one) and the second waits for it. The first
names the project and its folders with VGAC_PROJECT and VGAC_FOLDER lines, and its builds land in
Assets/Game/Art/<folder>/<Name>_<id8>/. AOS pins that project, claims only the folders of the assets the
item named (plus the importer's files), checks them in by itself, and adds an item that wires and tests
them. An asset folder no item made shows as unclaimed. The second item then runs on the pinned project.
The helper refuses another project under the pin, and asks for a folder."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(ROOT, ".tmp", "vgac-project-test")
PY = sys.executable
PID = "cccccccc-0000-4000-8000-0000000000aa"
FOX = "1234abcd-0000-4000-8000-000000000001"
BEAR = "abcdef12-0000-4000-8000-000000000002"
PROJECT = {"id": PID, "name": "Game", "style_lock": {"preset": "painted"}, "platform_target": "pc_mid",
           "unity_project_path": "", "unity_settings": {"folder": "Game/Art", "by_type": False, "by_folder": True,
                                                        "preview_scene": False}}
FOLDERS = [{"id": "f1", "project_id": PID, "name": "Fauna", "asset_count": 0},
           {"id": "f2", "project_id": PID, "name": "Props", "asset_count": 0}]
PUTS = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, code=200):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/health":
            return self._send({"ok": True})
        if self.path == "/api/projects":
            return self._send([PROJECT])
        if self.path == f"/api/projects/{PID}":
            return self._send(PROJECT)
        if self.path == f"/api/projects/{PID}/folders":
            return self._send(FOLDERS)
        self._send({"detail": "no"}, 404)

    def do_PUT(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        PUTS.append((self.path, body))
        if self.path == f"/api/projects/{PID}":
            PROJECT.update(body)
            return self._send(PROJECT)
        self._send({"detail": "no"}, 404)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def git(*a):
    return subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True).stdout


def wait(e, cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}"

if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
PROJECT["unity_project_path"] = repo                # VGAC already has a project linked to this game
os.makedirs(os.path.join(repo, "ProjectSettings"))
os.makedirs(os.path.join(repo, "Assets", "Game", "Art", "Fauna"))
open(os.path.join(repo, "ProjectSettings", "ProjectVersion.txt"), "w").write("m_EditorVersion: 6000.4.3f1\n")
open(os.path.join(repo, "Assets", "Game", "Art", "Fauna", "readme.txt"), "w").write("creatures\n")
git("init", "-q", "-b", "main")
git("add", "-A")
git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
git("config", "user.name", "t")
git("config", "user.email", "t@t")

# The stand-in session: records its brief and environment, then plays VGAC writing into the main checkout.
script = os.path.join(WORK, "fake_vgac.py")
open(script, "w").write(f"""import json, os, sys
brief = sys.stdin.read()
setup = os.environ.get("AOS_VGAC_SETUP")
n = len([f for f in os.listdir({WORK!r}) if f.startswith("brief")])
open(os.path.join({WORK!r}, f"brief{{n}}.txt"), "w", encoding="utf-8").write(brief)
open(os.path.join({WORK!r}, f"env{{n}}.json"), "w").write(json.dumps({{"setup": setup,
    "project": os.environ.get("AOS_VGAC_PROJECT")}}))
art = os.path.join({repo!r}, "Assets", "Game", "Art")
def put(folder, name):
    d = os.path.join(art, folder, name)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, name + ".prefab"), "w").write("prefab\\n")
    open(os.path.join(d, name + ".prefab.meta"), "w").write("guid\\n")
    open(d + ".meta", "w").write("guid\\n")
if setup == "1":
    put("Fauna", "Fox_1234abcd")
    put("Fauna", "Owl_99999999")                      # someone else's: not this item's
    open(os.path.join(art, "Fauna", "game_notes.txt"), "w").write("the game's own\\n")   # never VGAC's
    os.makedirs(os.path.join({repo!r}, "Assets", "VgacScripts"), exist_ok=True)
    open(os.path.join({repo!r}, "Assets", "VgacScripts", "VgacDrive.cs"), "w").write("// drive\\n")
    print("Reused the game's project.\\nVGAC_PROJECT: {PID}\\nVGAC_FOLDER: Fauna = creatures and animals\\n"
          "VGAC_FOLDER: Props = things in the world\\n\\nFox: asset {FOX}, Assets/Game/Art/Fauna/Fox_1234abcd/Fox_1234abcd.prefab")
else:
    put("Fauna", "Bear_abcdef12")
    print("Bear: asset {BEAR}, Assets/Game/Art/Fauna/Bear_abcdef12/Bear_abcdef12.prefab")
""")
cmd = [PY, script]

e = Engine(repo)
c = e.cfg.data
v = {"provider": "fake-vgac", "model": "v"}
c["providers"]["fake-vgac"] = {"kind": "agent", "cmd": cmd, "plan_cmd": cmd, "prompt_via": "stdin", "local": False,
                               "max_concurrent": 10}
u = {"provider": "fake-vgac", "model": "u"}
c["task_types"] = {"vgac": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "produces": "report",
                            "max_running": 2, "needs_service": {"name": "VGAC", "url": url + "/api/health"},
                            "tiers": {"cheap": v, "mid": v, "top": v}},
                   "unity-editor": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                                    "tiers": {"cheap": u, "mid": u, "top": u}}}
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
c["autonomy"]["consult_orchestrator"] = False
e.cfg.update(c)
e._last_vgac_poll = time.time() + 10 ** 6          # this test sweeps by hand

# 1. Two vgac items: the first sets the project up, the second waits for it.
a = e.create_item("make some animals", task_type="vgac")
b = e.create_item("make more animals", task_type="vgac")
wait(e, lambda: "reported" in (e.store.get("work_items", a)["status"], e.store.get("work_items", b)["status"]))
# Whichever started first set the project up (it plays the fox); the other plays the bear.
fox, bear = (a, b) if e.store.get("work_items", a)["status"] == "reported" else (b, a)
brief0 = open(os.path.join(WORK, "brief0.txt"), encoding="utf-8").read()
assert "Set up this game's VGAC project first" in brief0, brief0[-2000:]
assert PID in brief0 and "Assets/Game/Art/: Fauna" in brief0, brief0[-2000:]
assert json.load(open(os.path.join(WORK, "env0.json"))) == {"setup": "1", "project": ""}
assert not os.path.exists(os.path.join(WORK, "brief1.txt")) or json.load(open(os.path.join(WORK, "env1.json")))["setup"] == "0", \
    "the second item started before the project was set up"

# 2. AOS pins the project, with the folders' notes, and links it to the game.
p = e.vgac_project()
assert p["id"] == PID and p["set_by"] == f"#{fox}", p
assert p["folders"] == {"Fauna": "creatures and animals", "Props": "things in the world"}, p["folders"]
assert e._vgac_dir() == "Assets/Game/Art", e._vgac_dir()
# Unlinked in VGAC: AOS links it to this game again before the next item. Linked elsewhere: items wait.
PROJECT["unity_project_path"] = ""
e._vgac_refresh_project(force=True)
assert e._vgac_project_wait({"id": 999}) == "", PUTS
assert PUTS and PUTS[-1][0] == f"/api/projects/{PID}" and os.path.normpath(PUTS[-1][1]["unity_project_path"]) == os.path.normpath(repo), PUTS
PROJECT["unity_project_path"] = "D:/Other/Game"
e._vgac_refresh_project(force=True)
assert "not to this game" in e._vgac_project_wait({"id": 999})
PROJECT["unity_project_path"] = repo
e._vgac_refresh_project(force=True)
# A landing folder git ignores holds vgac items: nothing made there could be checked in.
open(os.path.join(repo, ".gitignore"), "w").write("/Assets/Game/Art/\n")
assert "which git ignores" in e._vgac_project_wait({"id": 999})
os.remove(os.path.join(repo, ".gitignore"))
assert e._vgac_project_wait({"id": 999}) == ""

# 3. It claims the fox's folder and the importer's script, not the owl, and checks them in by itself.
it = e.store.get("work_items", fox)
want = ["Assets/Game/Art/Fauna/Fox_1234abcd.meta", "Assets/Game/Art/Fauna/Fox_1234abcd/Fox_1234abcd.prefab",
        "Assets/Game/Art/Fauna/Fox_1234abcd/Fox_1234abcd.prefab.meta", "Assets/VgacScripts/VgacDrive.cs"]
assert it["vgac_files"] == want, it["vgac_files"]
# The check-in and the follow-up item come right after the report, on the session's thread.
wait(e, lambda: e.store.query("SELECT id FROM work_items WHERE task_type='unity-editor'"))
# The check-in runs on its own thread beside the follow-up item: wait for it rather than race it.
wait(e, lambda: all(w in git("ls-files", "Assets").split() for w in want))
tracked = git("ls-files", "Assets").split()
assert all(w in tracked for w in want), tracked
assert not any("Owl" in t for t in tracked), tracked
assert "VGAC assets from #" in git("log", "-1", "--format=%s")
assert e.vgac_pending(it) == []

# 4. A wire-and-test item follows it, waiting on it, for the user to approve.
fu = [i for i in e.store.query("SELECT * FROM work_items WHERE task_type='unity-editor'")]
assert len(fu) == 1 and fu[0]["depends_on"] == [fox] and fu[0]["status"] == "proposed", fu
assert "Assets/Game/Art/Fauna/Fox_1234abcd" in fu[0]["description"], fu[0]["description"]
e._vgac_followup(e.store.get("work_items", fox))
assert len(e.store.query("SELECT id FROM work_items WHERE task_type='unity-editor'")) == 1, "a second follow-up"

# 5. The second item runs on the pinned project; afterwards the owl shows as unclaimed.
wait(e, lambda: e.store.get("work_items", bear)["status"] == "reported")
assert json.load(open(os.path.join(WORK, "env1.json"))) == {"setup": "0", "project": PID}
brief1 = open(os.path.join(WORK, "brief1.txt"), encoding="utf-8").read()
assert "This game's VGAC project (set by AOS; use only this one)" in brief1, brief1[-1500:]
assert "Fauna: creatures and animals -> Assets/Game/Art/Fauna/<Name>_<id8>/" in brief1, brief1[-1500:]
assert e.store.get("work_items", bear)["vgac_files"][0].startswith("Assets/Game/Art/Fauna/Bear_abcdef12"), \
    e.store.get("work_items", bear)["vgac_files"]
e._unclaimed_cache = None
loose = e.vgac_unclaimed()
assert loose and all("Owl_99999999" in x for x in loose), loose      # not the game's own notes file
assert any(n["kind"] == "vgac_unclaimed" for n in e.needs_you()), "no unclaimed notice"
# Stash them: they leave the main checkout (nothing deleted) and the notice goes. The bear's own
# check-in runs in the background and holds the main checkout briefly, so wait for it first.
_stashed = []
def _try_stash():
    try:
        _stashed.append(e.stash_vgac_unclaimed())
        return True
    except ValueError as x:
        if "a batch is merging" not in str(x):
            raise
        return False
wait(e, _try_stash)
assert "stashed" in _stashed[0], _stashed
assert not any(os.path.exists(os.path.join(e.repo, x)) for x in loose), loose
assert not e.vgac_unclaimed() and not any(n["kind"] == "vgac_unclaimed" for n in e.needs_you())
assert "unclaimed VGAC" in git("stash", "list")
git("stash", "pop")
e._unclaimed_cache = None
assert e.vgac_unclaimed() == loose

# 6. The helper under the pin: no other project, no new projects, and a folder is required.
helper = os.path.join(ROOT, "aos-skills", "skills", "vgac-unity-assets", "scripts", "vgac.py")
env = dict(os.environ, VGAC_URL=url, AOS_VGAC_PROJECT=PID, AOS_VGAC_SETUP="0")
def run(*a):
    return subprocess.run([PY, "-X", "utf8", helper, *a], env=env, capture_output=True, text=True)
r = run("project-create", "--name", "x", "--look", "painted")
assert r.returncode != 0 and "refused" in r.stderr + r.stdout, r
r = run("make", "--project", "dddddddd-0000-4000-8000-000000000000", "--name", "x", "--category", "prop_rigid", "--dry-run")
assert r.returncode != 0 and PID in r.stderr + r.stdout, r
r = run("make", "--name", "x", "--category", "prop_rigid", "--dry-run")
assert r.returncode != 0 and "give --folder" in r.stderr + r.stdout, r

e.stop() if hasattr(e, "stop") else None
srv.shutdown()
print("OK one VGAC project per game, sorted folders, claimed and checked in, wired after")
