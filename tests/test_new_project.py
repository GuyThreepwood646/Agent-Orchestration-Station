"""New project (aos/newproject.py, aos/wizard.py, aos/wizardapi.py): a project is made from an idea or refused,
nothing starts by itself while it is planned, a cloned repository cannot raise planning's spending, and
/static/ serves only its fixed names."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "np")
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")
import aos.app as appmod  # noqa: E402
from aos import config, newproject, server  # noqa: E402


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)


def git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True).stdout.strip()


with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
app = appmod.App()
httpd = server.bind(app, port)
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def call(path, body=None, token=True):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                 None if body is None else json.dumps(body).encode(),
                                 {"X-AOS-Token": server.TOKEN} if token else {})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


# ---- create and refuse
idea = "I want to plan my family's dinners and get a shopping list"
assert newproject.suggest_name(idea) == "Family Dinners Shopping", newproject.suggest_name(idea)
for bad in ("", ".x", "x.", "x ", "CON", "a/b", "n" * 51):
    assert not newproject.check_target(WORK, bad)["ok"], bad
full = os.path.join(WORK, "Full")
os.makedirs(full)
open(os.path.join(full, "mine.txt"), "w").write("keep")
t = newproject.check_target(WORK, "Full")
assert not t["ok"] and t["existing"], t
ident = {"name": "t", "email": "t@t"}
code, out = call("/api/newproject/create", {"parent": WORK, "name": "Full", "idea": idea, "ident": ident})
assert code == 400 and os.listdir(full) == ["mine.txt"], (code, out, os.listdir(full))
code, out = call("/api/newproject/create", {"parent": WORK, "name": "Dinners", "idea": idea, "ident": ident})
assert code == 200, out
repo = json.loads(out)["path"]
assert git(repo, "rev-list", "--count", "HEAD") == "1" and git(repo, "status", "--porcelain") == ""
assert git(repo, "branch", "--show-current") == "main"
eng = app.open(repo)
eng.paused = False
assert eng.cfg.trusted and eng.wizard_record()["idea"] == idea
assert eng.needs_you() == [], eng.needs_you()

# ---- hold-back, with Work without me on, and its end
app.set_away(True)
eng.cfg.data["goal_runs"]["idle_plan_minutes"] = 1
from aos.goalrun import IDLE_KV  # noqa: E402
eng.store.kv_set(IDLE_KV, json.dumps({"since": 1, "tries": 0, "pending": "", "stopped": 0}))
planned = []
eng.plan = lambda goal, *a, **k: planned.append(goal)
eng.autopilot()
eng.idle_tick()
eng.wizard_tick()
assert not planned and not eng.store.query("SELECT * FROM work_items") \
    and not eng.store.query("SELECT * FROM sessions"), planned
code, out = call(f"/api/plan?repo={repo}")
assert code == 200 and json.loads(out)["wizard"]["state"] == "planning", out
assert eng.state()["wizard"]["state"] == "planning"
# The register, through its route; a launch matter is in the file code writes.
code, out = call(f"/api/plan/matter?repo={repo}", {"action": "add", "kind": "risk", "text": "No backup", "due": "launch"})
assert code == 200, out
assert "No backup (due launch)" in eng.matter_files()["docs/planning/open-matters.md"]
assert call(f"/api/plan/matter?repo={repo}", {"action": "assume", "id": json.loads(out)["id"]})[0] == 200
assert "No backup" in eng.matter_files()["docs/planning/decisions.md"]
assert call(f"/api/plan/change?repo={repo}", {"text": "x"})[0] == 501

# ---- only a depth whose stages are all written is offered, judged by the files
from aos import planstages  # noqa: E402

basics = {"path": "app", "depth": "standard", "kind": "web app"}
assert eng.wizard_plan_view()["depths"] == {"app": ["quick"], "game": ["quick"]}
assert eng.wizard_plan_view()["later"] == {"epic": False, "change": False}
assert call(f"/api/plan/basics?repo={repo}", dict(basics, depth="quick"))[0] == 200
for what, body in (("basics", basics), ("state", {"action": "raise_depth", "value": "standard"})):
    status, out = call(f"/api/plan/{what}?repo={repo}", body)
    assert status == 400 and b"not available yet" in out, (what, status, out)
real, planstages.BUNDLE = planstages.BUNDLE, os.path.join(WORK, "bundle")
os.makedirs(os.path.join(planstages.BUNDLE, "stages"))
for row in planstages.stage_rows("app", "standard"):
    assert "standard" not in planstages.ready_depths("app"), row["id"]
    open(os.path.join(planstages.BUNDLE, "stages", row["id"] + ".md"), "w").close()
assert "standard" in eng.wizard_plan_view()["depths"]["app"]
eng.wizard_depth_check("app", "standard")
planstages.BUNDLE = real

# ---- a virus scanner holding the settings file for a moment does not lose the save
replace, held = os.replace, []


def held_once(a, b):
    held.append(b)
    if len(held) == 1:
        raise PermissionError(5, "Access is denied", b)
    replace(a, b)


os.replace = held_once
app._save()
os.replace = replace
assert len(held) == 2, held
assert call(f"/api/plan/state?repo={repo}", {"action": "abandon"})[0] == 200
kinds = {c["kind"] for c in eng.needs_you()}
assert "survey_first" in kinds and not eng.wizard_owns_next(), kinds      # an ordinary project again

# ---- two threads changing the record lose nothing
def bump(key):
    for _ in range(50):
        def add(w):
            n = w.get(key, 0)
            time.sleep(0.001)          # room for the other thread to save in between
            w[key] = n + 1
        eng.wizard_update(add)


threads = [threading.Thread(target=bump, args=(k,)) for k in ("left", "right")]
for th in threads:
    th.start()
for th in threads:
    th.join()
assert (eng.wizard_record()["left"], eng.wizard_record()["right"]) == (50, 50), eng.wizard_record()

# ---- an ordinary project is not touched
plain = newproject.create(WORK, "Plain", "x", ident)
other = app.open(plain)
assert other.wizard_view() is None and not other.wizard_owns_next() and "survey_first" in {
    c["kind"] for c in other.needs_you()}

# ---- a cloned repository cannot raise its own planning spend
cloned = newproject.create(WORK, "Cloned", "x", ident)
os.makedirs(os.path.join(cloned, ".aos"))
with open(os.path.join(cloned, ".aos", "config.json"), "w") as f:
    json.dump({"planning": {"max_spend_usd": 5000, "stages": {"product": {"model": "x"}}}}, f)
c = config.Config(cloned)
assert not c.trusted and c["planning"]["max_spend_usd"] == 20 and c["planning"]["stages"] == {}, c["planning"]

# ---- /static/ serves its fixed names only
had = os.path.join(server.STATIC, "wizard.js")
made = not os.path.exists(had)
if made:
    open(had, "w").write("// test\n")
try:
    assert call("/static/wizard.js", token=False)[0] == 200
    for name in ("index.html", "../server.py", "..%2Fserver.py", "other.js", ""):
        assert call("/static/" + name, token=False)[0] == 404, name
finally:
    if made:
        os.remove(had)

httpd.shutdown()
app.shutdown()
print("ok")
