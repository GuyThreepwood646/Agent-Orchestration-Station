"""A landed change set is pushed together: one card or one automatic push across the members, a failure part
way through is kept and retried, a partly moved set is not pushed, and everything else pushes as before.
Local bare repositories in .tmp are the remotes. Run: python tests/test_set_push.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "set-push")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.isdir(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")

import aos.app as appmod  # noqa: E402
from aos import setlanding  # noqa: E402
from aos.workspace import Workspace  # noqa: E402


def sh(cwd, *cmd):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *cmd], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def wait(e, cond, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


class Member:
    def __init__(self, app, tag, name, file, push):
        self.repo = os.path.join(WORK, tag, name)
        self.bare = self.repo + ".git"
        os.makedirs(self.repo)
        sh(WORK, "init", "-q", "--bare", "-b", "main", self.bare)
        sh(self.repo, "init", "-q", "-b", "main")
        for f in (file, "extra_" + file):
            open(os.path.join(self.repo, f), "w", newline="\n").write(f"# {f}\n")
        sh(self.repo, "add", "-A")
        sh(self.repo, "commit", "-qm", "init")
        sh(self.repo, "remote", "add", "origin", self.bare)
        sh(self.repo, "push", "-q", "origin", "main")
        app.open(self.repo)
        e = self.e = app.get(self.repo)
        cfg = e.cfg.data
        cfg["providers"]["fake"] = {"kind": "text", "cmd": [sys.executable, os.path.join(HERE, "fake_agent.py"), "0"],
                                    "prompt_via": "stdin", "local": False, "max_concurrent": 10}
        fake = {"provider": "fake", "model": "fake"}
        cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                                   "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
        cfg["review"] = {"enabled": False, "max_rounds_per_tier": 3}
        cfg["routing_log"] = ""
        cfg["autonomy"]["consult_orchestrator"] = False
        cfg["test_command"] = ""
        cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
        cfg["remote"] = {"name": "origin", "push": push, "sync": "off"}
        e.cfg.update(cfg)
        e.auth_blocked = lambda pname: ""
        self.file = file

    def add(self, name, cs=None, file=None):
        e = self.e
        iid = e.create_item(name, task_type="t", files=[file or self.file], status="proposed")
        if cs:
            e.store.update("work_items", iid, change_set=cs)
        e.store.update("work_items", iid, status="queued")
        wait(e, lambda: self.status(iid) == "ready")
        return iid

    def status(self, iid):
        return self.e.store.get("work_items", iid)["status"]

    def batch(self, ws):
        e = self.e
        bid = e.run_batch()
        wait(e, lambda: e.store.get("batches", bid)["status"] != "running" and not e.batch_lock.locked())
        wait(e, lambda: not ws.__dict__.get("land_lock") or not ws.__dict__["land_lock"].locked())
        time.sleep(1)                                 # the push after the lock is released

    def head(self):
        return sh(self.repo, "rev-parse", "main")

    def up(self):
        return sh(self.bare, "rev-parse", "main")

    def cards(self):
        return [n for n in self.e.needs_you() if n["kind"].startswith("remote_")]


def workspace(app, tag, push_api, push_web):
    api = Member(app, tag, "api", "api.py", push_api)
    web = Member(app, tag, "web", "client.js", push_web)
    folder = os.path.join(WORK, tag, "ws")
    Workspace.create(folder, "Shop" + tag, [{"path": api.repo, "role": "backend"}, {"path": web.repo, "role": "ui"}])
    return app.open_workspace(folder), api, web


def landing(app, ws, kind):
    return [c for c in ws.needs(app) if c["kind"] == kind]


def land(ws, api, web, cs, name):
    a = api.add(f"add f{name}a", cs)
    b = web.add(f"add f{name}b", cs)
    api.batch(ws)
    web.batch(ws)
    return a, b


def case_ask(app):
    ws, api, web = workspace(app, "ask", "ask", "ask")
    before = api.up(), web.up()
    a, b = land(ws, api, web, "cs-1", "c")
    assert api.status(a) == web.status(b) == "merged"
    assert (api.up(), web.up()) == before, "ask mode pushed by itself"
    cards = landing(app, ws, "ws_push")
    assert len(cards) == 1, cards
    c = cards[0]
    assert c["roles"] == ["backend", "ui"] and c["state"] == "ask", c
    assert [x["id"] for x in c["acts"]] == ["push", "dismiss"]
    assert not api.cards() and not web.cards(), "a member card beside the set's card"
    setlanding.act(ws, "cs-1", "push")
    assert api.up() == api.head() and web.up() == web.head()
    assert not landing(app, ws, "ws_push") and not api.cards() and not web.cards()

    land(ws, api, web, "cs-2", "d")
    before = api.up(), web.up()
    setlanding.act(ws, "cs-2", "dismiss")
    assert (api.up(), web.up()) == before and not landing(app, ws, "ws_push")
    assert not api.cards() and not web.cards(), "Not now left a member card"
    print("OK ask: one card, one push to both remotes; Not now drops it")


def case_auto_failure(app):
    ws, api, web = workspace(app, "auto", "auto", "auto")
    land(ws, api, web, "cs-1", "e")
    assert api.up() == api.head() and web.up() == web.head(), "auto did not push the set"
    assert not landing(app, ws, "ws_push")

    gone = web.bare + ".away"
    os.rename(web.bare, gone)
    land(ws, api, web, "cs-2", "f")
    assert api.up() == api.head()
    rec = setlanding._records(ws)["cs-2"]["push"]
    assert rec["pushed"] == {"backend": api.head()} and rec["failed"] == "ui", rec
    c, = landing(app, ws, "ws_push")
    assert c["state"] == "failed" and c["roles"] == ["ui"] and "Pushed: backend" in c["text"], c
    assert [x["label"] for x in c["acts"]] == ["Retry push", "Not now"]
    assert not web.cards(), "a member card beside the set's card"
    os.rename(gone, web.bare)
    assert web.up() != web.head()
    setlanding.act(ws, "cs-2", "retry")
    assert web.up() == web.head() and not landing(app, ws, "ws_push") and not setlanding._records(ws)
    print("OK auto: pushed together; a failed second push is recorded, carded and retried")


def case_partial(app):
    ws, api, web = workspace(app, "part", "auto", "auto")
    a = api.add("add fg", "cs-1")
    b = web.add("add fh", "cs-1", "new.js")
    api.batch(ws)
    blocker = os.path.join(web.repo, "new.js")
    open(blocker, "w", newline="\n").write("mine\n")
    before = api.up()
    web.batch(ws)
    assert api.status(a) == "merged" and web.status(b) == "held" and api.head() != before
    try:
        api.e.push_now()
        raise AssertionError("pushed a partly landed set")
    except ValueError as err:
        assert "partly landed" in str(err), err
    plain = api.add("add fi", file="extra_api.py")
    api.batch(ws)
    assert api.status(plain) == "merged" and api.up() == before, "the set commits went up with a plain item"
    c, = api.cards()
    assert c["kind"] == "remote_push" and "partly landed" in c["held"] and "held" in c["text"], c
    os.remove(blocker)
    setlanding.act(ws, "cs-1", "retry")
    assert web.status(b) == "merged"
    assert api.up() == api.head() and web.up() == web.head() and not api.cards()
    print("OK partly landed: the member's push is held, and goes with the set once it is complete")


def case_off_and_plain(app):
    ws, api, web = workspace(app, "off", "auto", "off")
    before = web.up()
    land(ws, api, web, "cs-1", "j")
    assert api.up() == api.head() and web.up() == before and not landing(app, ws, "ws_push")
    assert any("push is off: ui" in x["message"] for x in api.e.state()["events"])
    plain = api.add("add fk", file="extra_api.py")
    api.batch(ws)
    assert api.status(plain) == "merged" and api.up() == api.head()
    print("OK push off is skipped and named; an item in no set pushes as before")


app = appmod.App()
try:
    case_ask(app)
    case_auto_failure(app)
    case_partial(app)
    case_off_and_plain(app)
    print("test_set_push: ok")
finally:
    app.shutdown()
