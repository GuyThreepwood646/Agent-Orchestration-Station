"""A change set lands together: members hold their part, the integration check runs across them, then every base
moves; a failure sends the whole set back; a member that cannot move holds the rest; Local Mode can revert.
Real git repositories, a fake agent. Run: python tests/test_set_landing.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "set-landing")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.isdir(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")

import aos.app as appmod  # noqa: E402
from aos import server, setlanding  # noqa: E402
from aos.workspace import Workspace  # noqa: E402

FAIL = os.path.join(WORK, "fail")          # the integration test fails while this exists
EDIT = os.path.join(WORK, "edit")          # the integration test plays the user: edits the named file
SEEN = os.path.join(WORK, "seen")
CHECK = os.path.join(WORK, "check.py")
with open(CHECK, "w", newline="\n") as fh:
    fh.write(f"""import os, sys, urllib.request
urllib.request.urlopen(sys.argv[1], timeout=10).read()          # the backend service is up
open({SEEN!r}, "a").write(os.path.basename(os.getcwd()) + "\\n")
if os.path.exists({EDIT!r}):
    target = open({EDIT!r}).read()
    os.remove({EDIT!r})
    open(target, "w", newline="\\n").write("# the user's own edit\\n")
if os.path.exists({FAIL!r}):
    print("INTEGRATION-SAYS-NO")
    sys.exit(1)
""")
PY = f'"{sys.executable}"'


def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def make_repo(name, files):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    sh(repo, "git", "init", "-q", "-b", "main")
    for f in files:
        open(os.path.join(repo, f), "w", newline="\n").write(f"# {f}\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


def configure(e, local=False):
    cfg = e.cfg.data
    cmd = [sys.executable, os.path.join(HERE, "fake_agent.py"), "0"]
    cfg["providers"]["fake"] = {"kind": "text", "cmd": cmd, "prompt_via": "stdin", "local": False,
                                "max_concurrent": 10}
    fake = {"provider": "fake", "model": "fake"}
    cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                               "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
    cfg["review"] = {"enabled": False, "max_rounds_per_tier": 3}
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = False
    cfg["auto_queue_follow_ups"] = False          # a sent-back item's retry stays proposed
    cfg["test_command"] = f'{PY} -c "import glob; [compile(open(f).read(), f, \'exec\') for f in glob.glob(\'*.py\')]"'
    cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
    cfg["local_mode"] = local
    e.cfg.update(cfg)
    e.auth_blocked = lambda pname: ""


def wait(e, cond, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


def row(e, iid):
    return e.store.get("work_items", iid)


def status(e, iid):
    return row(e, iid)["status"]


def add(e, name, file, cs=None, ready=True, deps=()):
    iid = e.create_item(name, task_type="t", files=[file], depends_on=list(deps), status="proposed")
    if cs:
        e.store.update("work_items", iid, change_set=cs)
    e.store.update("work_items", iid, status="queued")
    if ready:
        wait(e, lambda: status(e, iid) == "ready")
    return iid


def batch(e, ws):
    bid = e.run_batch()
    wait(e, lambda: e.store.get("batches", bid)["status"] != "running" and not e.batch_lock.locked())
    wait(e, lambda: not ws.__dict__.get("land_lock") or not ws.__dict__["land_lock"].locked())
    return bid


def head(repo):
    return sh(repo, "git", "rev-parse", "main").strip()


def tree_has(repo, file, text):
    p = subprocess.run(["git", "show", f"main:{file}"], cwd=repo, capture_output=True, text=True)
    return text in p.stdout


def workspace(app, tag, local):
    api = make_repo(f"api{tag}", ["api.py", "extra.py", "more.py"])
    web = make_repo(f"web{tag}", ["client.js", "panel.js"])
    for r in (api, web):
        configure(app.open(r), local)
    folder = os.path.join(WORK, f"ws{tag}")
    Workspace.create(folder, f"Shop{tag}", [{"path": api, "role": "backend"}, {"path": web, "role": "ui"}])
    ws = app.open_workspace(folder)
    ws.local_mode = local
    ws.integration = {
        "start": [{"member": "backend", "command": f"{PY} -m http.server {{port}} --bind 127.0.0.1",
                   "ready": "http://127.0.0.1:{port}/"}],
        "test": {"member": "ui", "command": f'{PY} "{CHECK}" http://127.0.0.1:{{backend.port}}/'}}
    ws.save()
    return ws, app.get(api), app.get(web), api, web


app = appmod.App()
httpd = server.ExclusiveServer(("127.0.0.1", 0), server.make_handler(app, 0))
port = httpd.server_address[1]
httpd.RequestHandlerClass = server.make_handler(app, port)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

reached = []                               # (set, action) the route handed to setlanding
real_act = setlanding.act


def spy(ws, cs, what):
    reached.append((cs, what))
    return real_act(ws, cs, what)


setlanding.act = spy


def press(ws, cs, what):
    """POST /api/workspaces/landing as the card's button does: (status, body)."""
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/workspaces/landing", method="POST",
                                 data=json.dumps({"folder": ws.folder, "set": cs, "act": what}).encode(),
                                 headers={"X-AOS-Token": server.TOKEN, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


try:
    ws, back, ui, api, web = workspace(app, "", False)
    assert ws.trusted and ws.commands

    # (a) (f) a member's part waits; its other items land; both move only once the check passed
    a = add(back, "add fa", "api.py", "cs-1")
    plain = add(back, "add fp", "extra.py")
    b = add(ui, "add fb", "client.js", "cs-1")
    start_web = head(web)
    batch(back, ws)
    assert status(back, plain) == "merged" and tree_has(api, "extra.py", "def fp"), "the plain item did not land"
    assert status(back, a) == "held" and not tree_has(api, "api.py", "def fa"), "a set item landed alone"
    assert not os.path.exists(SEEN)
    assert head(web) == start_web and status(ui, b) == "ready"
    batch(ui, ws)
    assert status(back, a) == "merged" and status(ui, b) == "merged", (status(back, a), status(ui, b))
    assert tree_has(api, "api.py", "def fa") and tree_has(web, "client.js", "def fb")
    assert open(SEEN).read().split() == ["_integration"]
    print("OK held until both passed; the integration check ran; both bases moved; the plain item as before")

    # a same-repository dependency inside a set starts from the held change
    first = add(back, "add g1", "api.py", "cs-dep")
    batch_other = add(ui, "add g3", "panel.js", "cs-dep", ready=False)
    wait(ui, lambda: status(ui, batch_other) == "ready")
    batch(back, ws)
    assert status(back, first) == "held"
    second = add(back, "add g2", "api.py", "cs-dep", deps=[first])
    batch(back, ws)
    assert status(back, first) == status(back, second) == "held"
    batch(ui, ws)
    assert status(back, second) == "merged" and tree_has(api, "api.py", "def g1") and tree_has(api, "api.py", "def g2")
    print("OK a dependency in the same set and repository does not deadlock")

    # (b) a failing check sends the whole set back with its log; neither base moves
    a2 = add(back, "add fc", "api.py", "cs-2")
    b2 = add(ui, "add fd", "client.js", "cs-2")
    before = head(api), head(web)
    open(FAIL, "w").close()
    batch(back, ws)
    batch(ui, ws)
    os.remove(FAIL)
    assert (head(api), head(web)) == before, "a base moved although the check failed"
    for e, old in ((back, a2), (ui, b2)):
        assert status(e, old) == "retried", status(e, old)
        retry = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (old,))[0]
        assert "INTEGRATION-SAYS-NO" in retry["description"] and retry["change_set"] == "cs-2"
    print("OK a failed check sends both back with the log")

    # (c) bisecting a failed batch keeps a set's items together
    good_one = add(back, "add fe", "api.py", "cs-3")
    broken = add(back, "break it", "more.py", "cs-3")
    plain2 = add(back, "add fq", "extra.py")
    batch(back, ws)
    assert status(back, plain2) == "merged"
    assert status(back, good_one) == status(back, broken) == "retried", "the set was split"
    print("OK bisecting keeps the set together")

    # (d) the second member cannot move: the first stays moved, the second is held, a card with act and decline
    a4 = add(back, "add fh", "api.py", "cs-4")
    b4 = add(ui, "add fi", "new.js", "cs-4")
    batch(back, ws)
    blocker = os.path.join(web, "new.js")
    open(blocker, "w", newline="\n").write("mine\n")
    before_web = head(web)
    batch(ui, ws)
    moved_api = head(api)
    assert status(back, a4) == "merged" and tree_has(api, "api.py", "def fh")
    assert status(ui, b4) == "held" and head(web) == before_web
    card = next(c for c in ws.needs(app) if c["kind"] == "ws_landing")
    assert [x["id"] for x in card["acts"]] == ["retry", "hold"] and "partly landed" in card["text"]
    assert card["files"] == ["new.js"] and ui.held_untracked is None
    for cs, what, why in (("cs-nope", "retry", "not waiting"), ("cs-4", "explode", "unknown action")):
        code, body = press(ws, cs, what)
        assert code == 400 and why in body["error"], (code, body)
    assert status(ui, b4) == "held" and head(web) == before_web
    assert press(ws, "cs-4", "hold")[0] == 200
    assert not [c for c in ws.needs(app) if c["kind"] == "ws_landing"]
    os.remove(blocker)
    assert press(ws, "cs-4", "retry")[0] == 200
    assert status(ui, b4) == "merged" and tree_has(web, "new.js", "def fi") and head(api) == moved_api
    assert not [c for c in ws.needs(app) if c["kind"] == "ws_landing"]
    print("OK partial landing: held with Retry and Hold, then retried; the moved branch untouched")
    for r in (api, web):
        app.get(r).batch_hold = None
    app.close_workspace(ws.folder)

    # (e) Local Mode: both patches applied on a pass; a second that does not apply can be reverted with the first
    ws, back, ui, api, web = workspace(app, "L", True)
    heads = head(api), head(web)
    read = lambda repo, f: open(os.path.join(repo, f)).read()
    a = add(back, "add la", "api.py", "cs-5")
    b = add(ui, "add lb", "client.js", "cs-5")
    batch(back, ws)
    assert status(back, a) == "held" and "def la" not in read(api, "api.py")
    batch(ui, ws)
    assert status(back, a) == status(ui, b) == "applied", (status(back, a), status(ui, b))
    assert "def la" in read(api, "api.py") and "def lb" in read(web, "client.js")

    a = add(back, "add lc", "extra.py", "cs-6")
    b = add(ui, "add ld", "panel.js", "cs-6")
    batch(back, ws)
    with open(EDIT, "w") as fh:
        fh.write(os.path.join(web, "panel.js"))
    batch(ui, ws)
    assert "def lc" in read(api, "extra.py") and status(back, a) == "applied"
    assert status(ui, b) == "held" and read(web, "panel.js") == "# the user's own edit\n"
    card = next(c for c in ws.needs(app) if c["kind"] == "ws_landing")
    assert [x["id"] for x in card["acts"]] == ["retry", "revert_all", "hold"], card["acts"]
    assert press(ws, "cs-6", "revert_all")[0] == 200
    assert reached[-3:] == [("cs-4", "hold"), ("cs-4", "retry"), ("cs-6", "revert_all")], reached
    assert read(api, "extra.py") == "# extra.py\n" and "def la" in read(api, "api.py")
    assert status(back, a) == status(ui, b) == "review"
    assert read(web, "panel.js") == "# the user's own edit\n" and (head(api), head(web)) == heads
    assert not [c for c in ws.needs(app) if c["kind"] == "ws_landing"]
    print("OK Local Mode: applied together; Revert all restores the first checkout")
    print("test_set_landing: ok")
finally:
    httpd.shutdown()
    app.shutdown()
