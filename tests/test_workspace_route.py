"""A workspace's one orchestrator: a member's consults and chat run in the host's chapter under its lock, the
deadlock watchdog and goal runs see the other members, splits and lessons land where they belong, and a member
that leaves (or a repository that never joined) works alone. A fake agent.
Run: python tests/test_workspace_route.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "workspace-route")


def force(fn, path, _):
    os.chmod(path, 0o700)       # git marks object files read-only on Windows
    fn(path)


if os.path.isdir(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")
DUMP = os.path.join(WORK, "dump")
REPLY = os.path.join(WORK, "reply.json")

import aos.app as appmod  # noqa: E402
from aos.workspace import Workspace  # noqa: E402

AGENT = r'''import os, sys, time
brief = sys.stdin.read()
os.makedirs(DUMP, exist_ok=True)
start = time.time()
time.sleep(0.7)
with open(os.path.join(DUMP, "%.4f-%d.txt" % (start, os.getpid())), "w", encoding="utf-8") as f:
    f.write("%f %f\n" % (start, time.time()) + brief)
print(open(REPLY, encoding="utf-8").read())
'''
AGENT_PATH = os.path.join(WORK, "agent.py")
with open(AGENT_PATH, "w", encoding="utf-8") as fh:
    fh.write(f"DUMP = {DUMP!r}\nREPLY = {REPLY!r}\n" + AGENT)


def wait(cond, what, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.2)
    raise AssertionError("timed out: " + what)


def make_repo(name, files):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    run = lambda *c: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *c], cwd=repo, check=True,
                                    capture_output=True)
    run("init", "-q", "-b", "main")
    for f in files:
        open(os.path.join(repo, f), "w", newline="\n").write(f"# {f}\n")
    run("add", "-A")
    run("commit", "-qm", "init")
    return repo


def configure(e):
    agent = [sys.executable, "-X", "utf8", AGENT_PATH]
    cfg = e.cfg.data
    cfg["providers"]["fake"] = {"kind": "text", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin",
                                "local": False, "max_concurrent": 10}
    fake = {"provider": "fake", "model": "fake"}
    cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                               "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
    cfg["orchestrator"] = dict(cfg["orchestrator"], provider="fake", model="fake")
    cfg["auto_approve_plans"] = False          # proposed items never start a session
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = True
    cfg["autonomy"]["deadlock_minutes"] = 0
    e.cfg.update(cfg)
    e.auth_blocked = lambda pname: ""


def reply(**data):
    with open(REPLY, "w", encoding="utf-8") as f:
        json.dump(data, f)


def calls():
    out = []
    for f in sorted(os.listdir(DUMP)) if os.path.isdir(DUMP) else []:
        head, text = open(os.path.join(DUMP, f), encoding="utf-8").read().split("\n", 1)
        a, b = head.split()
        out.append((float(a), float(b), text))
    return out


def sessions(e):
    return e.store.query("SELECT * FROM sessions WHERE role='orchestrator' ORDER BY id")


def failed_item(e, title, files):
    iid = e.create_item(title, title, "t", files, status="failed")
    return e.store.get("work_items", iid)


def consult(*pairs):
    for e, it in pairs:
        e._consult(it, "exhausted", "it failed")
    wait(lambda: all(not e.consulting for e, _ in pairs), "consults")


def lessons(folder):
    with open(os.path.join(folder, "records", "LESSONS.md"), encoding="utf-8") as f:
        return f.read()


class Watched:
    """An engine's orch_lock that records who is inside it."""
    def __init__(self):
        self.lock, self.taken = threading.Lock(), 0

    def acquire(self, *a, **k):
        got = self.lock.acquire(*a, **k)
        self.taken += bool(got)
        return got

    def release(self):
        self.lock.release()

    def locked(self):
        return self.lock.locked()

    __enter__ = acquire

    def __exit__(self, *a):
        self.release()


app = appmod.App()
try:
    api = make_repo("api", ["api.py", "extra.py"])
    web = make_repo("web", ["client.js", "panel.js"])
    for r in (api, web):
        configure(app.open(r))
    folder = os.path.join(WORK, "ws")
    Workspace.create(folder, "Shop", [{"path": api, "role": "backend"}, {"path": web, "role": "ui"}])
    ws = app.open_workspace(folder)
    back, ui = app.get(api), app.get(web)
    back.orch_lock, ui.orch_lock = Watched(), Watched()

    # P5c's workspace hooks are called when present
    got = []
    ws.contract_docs_after_merge = lambda *a: got.append(a)
    ui.store.kv_set("ws_contract_report:7", "## Contract x\ntext")
    ui._workspace_contract_docs({"id": 7}, {"touched": ["panel.js"]})
    ui._workspace_contract_docs({"id": 8}, {})
    assert got == [("ui", 7, "## Contract x\ntext", ["panel.js"])], got
    del ws.contract_docs_after_merge

    # (a) a member's consult runs in the host's chapter, under the host's lock, and names the member
    # (d) its lessons land in the member's records, the workspace's and another member's
    add = {"file": "LESSONS.md", "op": "append"}
    reply(action="ask_user", reason="r", records=[dict(add, text="UI-ONLY"), dict(add, member="workspace", text="ACROSS"),
                                                  dict(add, member="backend", text="BACK-ONLY")])
    it = failed_item(ui, "panel", ["panel.js"])
    consult((ui, it))
    assert sessions(ui) == [] and len(sessions(back)) == 1, "the consult did not run in the host"
    s = sessions(back)[0]
    assert s["chapter_id"] == back.chapter()["id"] and "ui #" in s["reason"], s["reason"]
    text = calls()[-1][2]
    assert "## Workspace member: ui" in text and web in text and "Records of the workspace" in text
    assert "Your JSON reply may also carry" in text and '"op": "append"' in text, "the records format is missing"
    assert back.orch_lock.taken and not ui.orch_lock.taken
    assert ui.store.query("SELECT session_id FROM consults")[0]["session_id"] is None
    print("OK consult from a member runs in the host's chapter and names it")
    mine, theirs, shared = lessons(ui.cfg.dir), lessons(back.cfg.dir), lessons(folder)
    assert "UI-ONLY" in mine and "ACROSS" not in mine and "BACK-ONLY" not in mine, mine
    assert "BACK-ONLY" in theirs and "UI-ONLY" not in theirs and "ACROSS" not in theirs, theirs
    assert "ACROSS" in shared and "UI-ONLY" not in shared, shared
    print("OK lessons land in the member's and the workspace's records")

    # (b) two members at once: one lock, one at a time
    reply(action="ask_user", reason="r")
    n = len(calls())
    consult((back, failed_item(back, "save", ["api.py"])), (ui, failed_item(ui, "call", ["client.js"])))
    (a0, a1, _), (b0, b1, _) = calls()[n:]
    assert b0 >= a1, "the two consults overlapped"
    assert not ui.orch_lock.taken
    print("OK consults from two members are serialized by the host's lock")

    # chat from a member
    reply(reply="hello from the host")
    n = len(sessions(back))
    ui.talk("how is the panel?")
    wait(lambda: not ui.talking, "talk")
    assert len(sessions(back)) == n + 1 and sessions(ui) == []
    assert "## Workspace member: ui" in calls()[-1][2] and ui._orch_chat()[-1]["text"] == "hello from the host"
    print("OK a member's chat is answered in the host's chapter")

    # a split puts each part in its member, chained across them, and dependents follow
    reply(action="split", reason="two repositories", items=[
        {"title": "endpoint", "member": "backend", "files": ["api.py"]}, {"title": "screen", "files": ["panel.js"]}])
    big = failed_item(ui, "big", ["panel.js"])
    after = ui.create_item("after big", task_type="t", files=["client.js"], depends_on=[big["id"]], status="proposed")
    consult((ui, big))
    ep = back.store.query("SELECT * FROM work_items WHERE title='endpoint'")[0]
    screen = ui.store.query("SELECT * FROM work_items WHERE title='screen'")[0]
    assert screen["depends_on_external"] == [{"member": "backend", "item": ep["id"]}], screen
    assert ep["change_set"] and ep["change_set"] == screen["change_set"]
    assert ui.store.get("work_items", after)["depends_on"] == [screen["id"]]
    print("OK a split lands in the right members")

    # (c) the deadlock watchdog sees a dependency in another member and asks about it
    gone = back.create_item("gone", task_type="t", files=["extra.py"], status="cancelled")
    waiting = ui.create_item("needs gone", task_type="t", files=["client.js"], status="queued",
                             depends_on_external=[{"member": "backend", "item": gone}])
    why = ui.stuck_items().get(waiting, "")
    assert f"backend #{gone}" in why and "cancelled" in why, why
    reply(action="drop_dependency", reason="not needed")
    ui.cfg.data["autonomy"]["deadlock_minutes"] = 0.0001
    ui.deadlock_tick()
    time.sleep(0.1)
    ui.deadlock_tick()
    wait(lambda: not back.consulting and ui.store.get("work_items", waiting)["depends_on_external"] == [],
         "the external deadlock consult")
    assert f"ui #{waiting} needs gone" in calls()[-1][2]
    ui.cfg.data["autonomy"]["deadlock_minutes"] = 0
    ui.store.update("work_items", waiting, status="cancelled")
    print("OK the deadlock consult sees an external dependency")

    # goal runs count every member's items
    for e in (back, ui):
        e.store.db.execute("UPDATE work_items SET status='cancelled' WHERE status IN ('proposed','queued','failed','needs_input')")
        e.store.db.commit()
    top = lambda e: e.store.query("SELECT MAX(id) n FROM work_items")[0]["n"] or 0
    back._save_run({"goal": "g", "epic": "", "wave": 1, "floor": top(back), "floors": {"ui": top(ui)}, "done": True,
                    "state": "running", "started": time.time(), "stalls": 0, "why": ""})
    more = ui.create_item("wave item", task_type="t", files=["panel.js"], status="proposed")
    back.goal_run_tick()
    assert back.goal_run()["state"] == "running", "the run ended with a member's item in flight"
    ui.store.update("work_items", more, status="merged")
    back.goal_run_tick()
    assert back.goal_run()["state"] == "done", back.goal_run()
    print("OK a goal run tracks every member's items")

    # (f) a repository outside a workspace is unchanged
    lone = app.open(make_repo("lone", ["a.py"]))
    configure(lone)
    reply(action="ask_user", reason="r", records=[dict(add, member="workspace", text="LONE")])
    consult((lone, failed_item(lone, "solo", ["a.py"])))
    text = calls()[-1][2]
    assert len(sessions(lone)) == 1 and "Workspace" not in text and "of the workspace" not in text
    assert "LONE" in lessons(lone.cfg.dir) and lone.orch_home() is lone
    print("OK a repository outside a workspace is unchanged")

    # (e) a member that leaves uses its own chapter and lock again
    ui.workspace = None
    n, host_n = len(sessions(ui)), len(sessions(back))
    reply(action="ask_user", reason="r")
    consult((ui, failed_item(ui, "alone", ["panel.js"])))
    assert len(sessions(ui)) == n + 1 and len(sessions(back)) == host_n and ui.orch_lock.taken == 1
    assert "Workspace member" not in calls()[-1][2] and not back.orch_lock.locked()
    print("OK a member that left consults in its own chapter")
    print("test_workspace_route: ok")
finally:
    app.shutdown()
