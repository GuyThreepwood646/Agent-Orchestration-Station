"""A plan across two repositories, through the real engine with fake agents: the plan is accepted, the dependent
item waits for its dependency to be accepted, and the change set lands in both members together or, when the
integration check fails, is sent back whole with neither moved. Real git repositories.
Run: python tests/test_workspace_e2e.py [lands] [fails]   (no argument: both)"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "workspace-e2e")


def force(fn, path, _):
    os.chmod(path, 0o700)       # git marks object files read-only on Windows
    fn(path)


if os.path.isdir(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")
os.environ["AOS_TEST_PLAN"] = "two-member"

import aos.app as appmod  # noqa: E402
from aos.workspace import Workspace  # noqa: E402

PY = f'"{sys.executable}"'
ORCH = [sys.executable, "-X", "utf8", os.path.join(HERE, "fake_orchestrator.py")]
GATE = os.path.join(WORK, "gate")          # the first item's agent does not finish until this exists
AGENT = os.path.join(WORK, "agent.py")
with open(AGENT, "w", encoding="utf-8") as fh:
    fh.write(f"""import os, subprocess, sys, time
brief = sys.stdin.read()
while ": add fa\\n" in brief and not os.path.exists({GATE!r}):
    time.sleep(0.2)
p = subprocess.run([sys.executable, {os.path.join(HERE, 'fake_agent.py')!r}, "0"], input=brief, text=True,
                   capture_output=True, encoding="utf-8")
sys.stdout.write(p.stdout)
sys.exit(p.returncode)
""")
SEEN = os.path.join(WORK, "seen")          # one line per run of the integration check
FAIL = os.path.join(WORK, "fail")          # the check fails while this exists
CHECK = os.path.join(WORK, "check.py")
with open(CHECK, "w", encoding="utf-8") as fh:
    # It must see both members' changes together: the backend's through its service, the ui's in the cwd.
    fh.write(f"""import os, sys, urllib.request
api = urllib.request.urlopen(sys.argv[1], timeout=10).read().decode()
both = "def fa" in api and "def fb" in open("client.js").read()
open({SEEN!r}, "a").write("both\\n" if both else "partial\\n")
if os.path.exists({FAIL!r}):
    print("INTEGRATION-SAYS-NO")
    sys.exit(1)
sys.exit(0 if both else 2)
""")


def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def make_repo(name, file):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    sh(repo, "git", "init", "-q", "-b", "main")
    with open(os.path.join(repo, file), "w", newline="\n") as f:
        f.write(f"# {file}\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


def configure(e):
    cfg = e.cfg.data
    worker = [sys.executable, "-X", "utf8", AGENT]
    cfg["providers"]["fake"] = {"kind": "text", "cmd": worker, "prompt_via": "stdin", "local": False,
                                "max_concurrent": 10}
    cfg["providers"]["fake-orch"] = {"kind": "agent", "cmd": ORCH, "plan_cmd": ORCH, "prompt_via": "stdin",
                                     "local": False, "max_concurrent": 10}
    fake = {"provider": "fake", "model": "fake"}
    cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                               "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
    cfg["orchestrator"] = dict(cfg["orchestrator"], provider="fake-orch", model="orch")
    cfg["auto_approve_plans"] = True
    cfg["review"] = {"enabled": False, "max_rounds_per_tier": 2}
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = False
    cfg["auto_queue_follow_ups"] = False          # a sent-back item's retry stays proposed
    cfg["test_command"] = f'{PY} -c "pass"'
    cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
    e.cfg.update(cfg)
    e.auth_blocked = lambda pname: ""


def wait(e, cond, timeout=45):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.2)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


def row(e, iid):
    return e.store.get("work_items", iid)


def status(e, iid):
    return row(e, iid)["status"]


def head(repo):
    return sh(repo, "git", "rev-parse", "main").strip()


def on_main(repo, file):
    return sh(repo, "git", "show", f"main:{file}")


def checks():
    if not os.path.exists(SEEN):
        return []
    with open(SEEN) as f:
        return f.read().split()


def batch(e, ws):
    bid = e.run_batch()
    wait(e, lambda: e.store.get("batches", bid)["status"] != "running" and not e.batch_lock.locked())
    wait(e, lambda: not ws.__dict__.get("land_lock") or not ws.__dict__["land_lock"].locked())


def planned(app, tag):
    """A fresh two-member workspace with the fake's plan made: both items accepted. Host: backend."""
    for f in (GATE, SEEN, FAIL):
        if os.path.exists(f):
            os.remove(f)
    api, web = make_repo(f"api-{tag}", "api.py"), make_repo(f"web-{tag}", "client.js")
    for r in (api, web):
        configure(app.open(r))
    folder = os.path.join(WORK, f"ws-{tag}")
    Workspace.create(folder, f"Shop {tag}", [{"path": api, "role": "backend"}, {"path": web, "role": "ui"}])
    ws = app.open_workspace(folder)
    ws.integration = {
        "start": [{"member": "backend", "command": f"{PY} -m http.server {{port}} --bind 127.0.0.1",
                   "ready": "http://127.0.0.1:{port}/"}],
        "test": {"member": "ui", "command": f'{PY} "{CHECK}" http://127.0.0.1:{{backend.port}}/api.py'}}
    ws.save()
    back, ui = app.get(api), app.get(web)
    assert ws.host() is back

    back.plan("one change across both")
    wait(back, lambda: not back.planning)
    a_rows, b_rows = (e.store.query("SELECT * FROM work_items") for e in (back, ui))
    assert [r["title"] for r in a_rows] == ["add fa"] and [r["title"] for r in b_rows] == ["add fb"], (a_rows, b_rows)
    a, b = a_rows[0], b_rows[0]
    assert a["status"] != "proposed" and b["status"] != "proposed", "the plan was not accepted"
    assert b["depends_on_external"] == [{"member": "backend", "item": a["id"]}]
    assert a["change_set"] and a["change_set"] == b["change_set"], (a["change_set"], b["change_set"])
    return ws, back, ui, api, web, a["id"], b["id"], a["change_set"]


def waits_then_starts(back, ui, a, b):
    wait(back, lambda: status(back, a) == "running")
    wait(ui, lambda: row(ui, b)["session_id"] or "waits for backend" in row(ui, b)["notes"])
    time.sleep(2)                               # more scheduler ticks
    assert status(ui, b) == "queued" and not row(ui, b)["session_id"], "B started before A was accepted"
    open(GATE, "w").close()
    wait(back, lambda: status(back, a) == "ready")
    wait(ui, lambda: status(ui, b) == "ready")
    assert row(ui, b)["session_id"]


def lands(app):
    ws, back, ui, api, web, a, b, cs = planned(app, "lands")
    waits_then_starts(back, ui, a, b)
    print("OK plan accepted; B started only after A was accepted")
    before = head(api), head(web)
    batch(back, ws)
    assert status(back, a) == "held" and (head(api), head(web)) == before and checks() == []
    batch(ui, ws)
    assert (status(back, a), status(ui, b)) == ("merged", "merged"), (status(back, a), status(ui, b))
    assert head(api) != before[0] and head(web) != before[1]
    assert "def fa" in on_main(api, "api.py") and "def fb" in on_main(web, "client.js")
    assert checks() == ["both"], checks()
    print("OK the set landed in both members together; the integration check ran once")


def fails(app):
    ws, back, ui, api, web, a, b, cs = planned(app, "fails")
    waits_then_starts(back, ui, a, b)
    before = head(api), head(web)
    open(FAIL, "w").close()
    batch(back, ws)
    batch(ui, ws)
    assert (head(api), head(web)) == before, "a base moved although the check failed"
    assert checks() == ["both"], checks()
    for e, old in ((back, a), (ui, b)):
        assert status(e, old) == "retried", status(e, old)
        retry = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (old,))
        assert len(retry) == 1 and retry[0]["change_set"] == cs, retry
        assert "INTEGRATION-SAYS-NO" in retry[0]["description"]
    print("OK a failed check sent the whole set back; neither member moved")


app = appmod.App()
try:
    for name in sys.argv[1:] or ["lands", "fails"]:
        began = time.time()
        {"lands": lands, "fails": fails}[name](app)
        print(f"   ({name}: {time.time() - began:.0f} s)")
        for folder in list(app.workspaces):
            app.close_workspace(folder)
    print("test_workspace_e2e: ok")
finally:
    open(GATE, "w").close()
    app.shutdown()
