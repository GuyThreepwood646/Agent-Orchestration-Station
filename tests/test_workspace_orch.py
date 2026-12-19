"""One plan for a workspace: items made in each member, dependencies across members, change sets and the
circle check; a repository outside a workspace plans as before. A fake agent.
Run: python tests/test_workspace_orch.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "workspace-orch")


def force(fn, path, _):
    os.chmod(path, 0o700)       # git marks object files read-only on Windows
    fn(path)


if os.path.isdir(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")
DUMP = os.path.join(WORK, "dump")
PLAN = os.path.join(WORK, "plan.json")
GATE = os.path.join(WORK, "gate")

import aos.app as appmod  # noqa: E402
from aos import changesets  # noqa: E402
from aos.workspace import Workspace  # noqa: E402

AGENT = r'''import os, subprocess, sys, time
brief = sys.stdin.read()
kind = "work" if "## Work item #" in brief else "plan" if "## Goal" in brief else "other"
os.makedirs(DUMP, exist_ok=True)
with open(os.path.join(DUMP, "%02d-%s-%d.txt" % (len(os.listdir(DUMP)), kind, os.getpid())), "w",
          encoding="utf-8") as f:
    f.write(brief)
if kind == "plan":
    print(open(PLAN, encoding="utf-8").read())
elif kind == "work":
    while "HOLD-ME" in brief and not os.path.exists(GATE):
        time.sleep(0.2)
    p = subprocess.run([sys.executable, FAKE, "0"], input=brief, text=True, capture_output=True, encoding="utf-8")
    sys.stdout.write(p.stdout)
    sys.exit(p.returncode)
'''
AGENT_PATH = os.path.join(WORK, "agent.py")
with open(AGENT_PATH, "w", encoding="utf-8") as fh:
    fh.write(f"DUMP = {DUMP!r}\nPLAN = {PLAN!r}\nGATE = {GATE!r}\nFAKE = {os.path.join(HERE, 'fake_agent.py')!r}\n"
             + AGENT)


def wait(e, cond, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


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
    cfg["auto_approve_plans"] = True
    cfg["review"] = {"enabled": False, "max_rounds_per_tier": 2}
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = False
    cfg["test_command"] = f'"{sys.executable}" -c "pass"'
    cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
    e.cfg.update(cfg)
    e.auth_blocked = lambda pname: ""


def item(title, files, member=None, external=(), **more):
    w = dict(title=title, description=title, task_type="t", files=files, independent=True,
             independent_reason="stands alone", **more)
    if member:
        w["member"] = member
    if external:
        w["depends_on_external"] = [{"member": m, "item": t} for m, t in external]
    return w


def set_plan(*items):
    with open(PLAN, "w", encoding="utf-8") as f:
        json.dump({"work_items": list(items)}, f)


def rows(e):
    return {r["title"]: r for r in e.store.query("SELECT * FROM work_items")}


def plan(e, host, goal):
    e.plan(goal)
    wait(host, lambda: not host.planning)


def dumps(kind):
    return [open(os.path.join(DUMP, f), encoding="utf-8").read()
            for f in sorted(os.listdir(DUMP)) if f.split("-")[1] == kind]


def unit():
    a, b, c, d = ("x", 1), ("y", 1), ("y", 2), ("x", 2)
    assert changesets.group([(a, b), (c, b)]) == [sorted([a, b, c])]
    assert changesets.group([(a, b), (c, d)]) == [sorted([a, b]), sorted([c, d])]
    contract = {"name": "s", "owner": "x", "used_by": ["y"], "files": ["x:api.py"], "change": "with-users"}
    items = [{"key": a, "member": "x", "files": ["api.py"]}, {"key": b, "member": "y", "files": ["ui.js"]},
             {"key": d, "member": "x", "files": ["other.py"]}]
    assert changesets.contract_links(items, [contract], ["x", "y"]) == [(a, b)]
    assert changesets.contract_links(items, [dict(contract, change="approve")], ["x", "y"]) == []
    assert changesets.contract_links(items, [dict(contract, used_by=["y:web/**"])], ["x", "y"]) == []
    assert changesets.cross_cycle({a: [b], b: [c], c: [a]})
    assert changesets.cross_cycle({a: [d], d: [a], b: [a]}) is None, "a circle inside one member is not this check's"
    print("OK unit: grouping, contract links, cross-member circle")


unit()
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
    ws.contract_set({"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["ui"],
                     "files": ["backend:api.py"]})

    # A circle between members is refused: nothing is created
    set_plan(item("add one", ["api.py"], "backend", [("ui", "add two")]),
             item("add two", ["client.js"], "ui", depends_on=["add three"]),
             item("add three", ["panel.js"], "ui", [("backend", "add one")]))
    plan(back, back, "circle")
    assert rows(back) == {} and rows(ui) == {}, "the circle plan made items"
    assert any("circle between members" in e["message"] for e in back.state()["events"])
    print("OK circle across members refused")

    # One plan, asked from the second member: items in both, linked, in one change set
    set_plan(dict(item("add save", ["api.py"], "backend"), description="add save HOLD-ME"),
             item("add extra", ["extra.py"], "backend"),
             item("add call", ["client.js"], "ui"),
             item("add panel", ["panel.js"], "ui", [("backend", "add save")]))
    plan(ui, back, "saves")
    b, u = rows(back), rows(ui)
    assert set(b) == {"add save", "add extra"} and set(u) == {"add call", "add panel"}, (set(b), set(u))
    save, panel = b["add save"], u["add panel"]
    assert panel["depends_on_external"] == [{"member": "backend", "item": save["id"]}] and panel["depends_on"] == []
    request = dumps("plan")[-1]
    for needle in ("## Member backend:", "## Member ui:", "Contracts between members", "save-api",
                   "depends_on_external"):
        assert needle in request, needle
    cs = save["change_set"]
    assert cs and u["add call"]["change_set"] == cs, "the with-users contract did not join them"
    assert panel["change_set"] == cs, "the external link did not join the same set"
    assert b["add extra"]["change_set"] is None
    assert sorted((x["member"], x["id"]) for x in ws.change_sets()[cs]) == sorted(
        [("backend", save["id"]), ("ui", u["add call"]["id"]), ("ui", panel["id"])])
    print("OK items in both members, one change set through a contract and a link")

    # The dependent waits for the dependency's acceptance, then reads its worktree
    wait(back, lambda: back.store.get("work_items", save["id"])["status"] == "running")
    wait(ui, lambda: "waits for backend" in ui.store.get("work_items", panel["id"])["notes"])
    assert ui.store.get("work_items", panel["id"])["status"] == "queued"
    open(GATE, "w").close()
    wait(ui, lambda: ui.store.get("work_items", panel["id"])["status"] == "ready")
    done = back.store.get("work_items", save["id"])
    assert done["status"] == "ready", "accepted, not merged"
    wt = back.store.get("sessions", done["session_id"])["worktree"]
    # Match the panel item's own header: the backend's brief lists it as "ui: add panel" among its siblings.
    brief = [x for x in dumps("work") if f"## Work item #{panel['id']}: add panel" in x][0]
    assert "Work in other members" in brief and wt in brief and "Files it changed: api.py" in brief, brief[-1500:]
    print("OK dependent starts on acceptance; its brief names the worktree and the changed file")

    # A later attempt keeps the link and the set
    again = ui.create_item("add panel again", task_type="t", files=["panel.js"], parent_id=panel["id"],
                           status="proposed")
    row = ui.store.get("work_items", again)
    assert row["depends_on_external"] == panel["depends_on_external"] and row["change_set"] == cs

    # Outside a workspace nothing changes
    lone = app.open(make_repo("lone", ["a.py"]))
    configure(lone)
    set_plan(item("add solo", ["a.py"]))
    plan(lone, lone, "solo")
    r = rows(lone)["add solo"]
    assert r["change_set"] is None and r["depends_on_external"] == [] and lone.workspace is None
    assert "covers a workspace" not in dumps("plan")[-1] and "## Member" not in dumps("plan")[-1]
    print("OK a repository outside a workspace plans as before")
    print("test_workspace_orch: ok")
finally:
    open(GATE, "w").close()
    app.shutdown()
