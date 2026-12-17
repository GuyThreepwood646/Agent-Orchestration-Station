"""Workspace: create and reload, validation, trust, App opening members, combined state, Local Mode."""
import isolate  # noqa: F401  (first)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "workspace-test")
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")
import aos.app as appmod  # noqa: E402
from aos.workspace import Workspace  # noqa: E402


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def make_repo(name):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
    run("git", "init", "-q", "-b", "trunk")
    open(os.path.join(repo, "a.py"), "w").write("# x\n")
    run("git", "add", "-A")
    run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


def raises(fn, *a, **k):
    try:
        fn(*a, **k)
    except ValueError as e:
        return str(e)
    raise AssertionError("expected ValueError")


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
os.makedirs(WORK)
api, web, sdk, other = (make_repo(n) for n in ("api", "web", "sdk", "other"))
plain = os.path.join(WORK, "plain")
os.makedirs(plain)

# create and reload
folder = os.path.join(WORK, "ws1")
members = [{"path": api, "role": "backend", "about": "REST"}, {"path": web, "role": "ui"},
           {"path": sdk, "role": "integration", "reference": True}]
ws = Workspace.create(folder, "Savegame", members)
for n in ("workspace.json", "state.db", "records", "logs"):
    assert os.path.exists(os.path.join(folder, n)), n
raw = json.load(open(os.path.join(folder, "workspace.json")))
assert raw["name"] == "Savegame" and raw["local_mode"] is False and raw["integration"] == {}
assert set(raw["members"][0]) == {"path", "role", "about", "reference"}
ws = Workspace(folder)
assert ws.name == "Savegame" and len(ws.members) == 3 and [m["role"] for m in ws.working] == ["backend", "ui"]
assert [m["role"] for m in ws.references] == ["integration"] and ws.trusted

# validation
assert "git repository" in raises(Workspace.create, os.path.join(WORK, "bad1"), "x", [{"path": plain}])
assert "absolute" in raises(Workspace.create, os.path.join(WORK, "bad2"), "x", [{"path": "rel/dir"}])
assert "twice" in raises(Workspace.create, os.path.join(WORK, "bad3"), "x", [{"path": api}, {"path": api + os.sep}])
assert "no workspace.json" in raises(Workspace, plain)

# trust: an outside edit untrusts; commands are unusable until trusted again
raw["integration"] = {"test": {"member": "ui", "command": "echo hi"}}
open(os.path.join(folder, "workspace.json"), "w").write(json.dumps(raw))
ws = Workspace(folder)
assert not ws.trusted and ws.commands == {} and len(ws.members) == 3
assert "not trusted" in raises(ws.set_members, members)
ws.trust()
assert ws.trusted and ws.commands["test"]["command"] == "echo hi"
ws.set_members(members[:2])
assert ws.trusted and len(Workspace(folder).members) == 2
ws.set_members(members)

# App: untrusted opens no members
open(os.path.join(folder, "workspace.json"), "a").write(" ")
app = appmod.App()
w = app.open_workspace(folder)
assert not w.trusted and not app.engines
app.close_workspace(folder)
Workspace(folder).trust()

# trusted: working members open, reference does not
w = app.open_workspace(folder)
assert set(app.engines) == {appmod._key(api), appmod._key(web)}, list(app.engines)
assert app.workspace(folder) is w and app.summary()["workspaces"][0]["members"] == 3
assert appmod._key(folder) in [appmod._key(p) for p in app.settings["workspaces_open"]]
assert "already" in raises(app.open_workspace, folder)

# a member in two workspaces is refused
f2 = os.path.join(WORK, "ws2")
Workspace.create(f2, "Other", [{"path": web, "role": "ui"}, {"path": other, "role": "x"}])
assert "belongs to the open workspace" in raises(app.open_workspace, f2)
assert appmod._key(other) not in app.engines

# combined state
eng_api, eng_web = app.engines[appmod._key(api)], app.engines[appmod._key(web)]
eng_api.store.insert("work_items", title="api item", status="proposed", task_type="feature", created=1.0, updated=1.0, files=["a.py"])
eng_web.store.insert("work_items", title="web item", status="proposed", task_type="feature", created=1.0, updated=1.0, files=["b.js"])
st = w.state(app)
assert st["name"] == "Savegame" and st["trusted"] and st["local_mode"] is False
byp = {m["path"]: m for m in st["members"]}
assert byp[api]["open"] and not byp[sdk]["open"] and byp[api]["busy"] is False
assert {i["member"] for i in st["items"]} == {api, web}, st["items"]
it = next(i for i in st["items"] if i["title"] == "api item")
assert set(it) == {"id", "title", "status", "task_type", "files", "member"} and it["files"] == ["a.py"], it
real = eng_web.needs_you
eng_web.needs_you = lambda: [{"key": "k1", "kind": "demo", "text": "t"}]
st = w.state(app)
assert [n for n in st["needs_you"] if n["key"] == "k1"][0]["member"] == web
eng_web.needs_you = real

# Local Mode across members
assert not eng_api.cfg["local_mode"]
w.set_local_mode(True, app)
assert eng_api.cfg["local_mode"] and eng_web.cfg["local_mode"] and Workspace(folder).local_mode and w.trusted
w.set_local_mode(False, app)
assert not eng_api.cfg["local_mode"] and not eng_web.cfg["local_mode"]

# reopen_last reopens the workspace; members are owned by it again
app.shutdown()
app2 = appmod.App()
assert app2.reopen_last() == [], "reopen failed"
assert len(app2.workspaces) == 1 and len(app2.engines) == 2
assert app2._ws_opened[appmod._key(folder)]

# close: refused while busy, closes owned members otherwise
eng = app2.engines[appmod._key(api)]
eng.batch_lock.acquire()
raises(app2.close_workspace, folder)
assert len(app2.engines) == 2
eng.batch_lock.release()
for _ in range(50):             # the engine's own loop may hold the lock for a moment
    try:
        app2.close_workspace(folder)
        break
    except ValueError:
        time.sleep(0.2)
assert not app2.engines and not app2.workspaces and not app2.settings["workspaces_open"]
assert app2.summary()["workspaces_recent"]

# a repository opened the old way is unchanged
app2.open(api)
assert not app2.workspaces and len(app2.engines) == 1
print("OK")
sys.stdout.flush()
os._exit(0)
