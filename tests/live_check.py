"""Real-CLI smoke test: one Claude item, one Antigravity item, one orchestrator plan. Costs a few cents."""
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from tool_skip import have  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "live")
if not all([have("claude", shutil.which("claude")), have("agy", shutil.which("agy"))]):
    sys.exit(0)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "greet.py"), "w").write('def greet(name):\n    return "hi " + name\n')
open(os.path.join(repo, "mathx.py"), "w").write("def add(a, b):\n    return a + b\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
c = e.cfg.data
c["task_types"] = {
    "feature": {"provider": "claude", "model": "claude-haiku-5-5", "cpu": 1, "ram_gb": 1, "vram_gb": 0, "about": "code"},
    "tests": {"provider": "antigravity", "model": "gemini-4-neon-low", "cpu": 1, "ram_gb": 1, "vram_gb": 0, "about": "tests"},
}
c["orchestrator"] = {"provider": "claude", "model": "claude-haiku-5-5"}
c["batch"]["auto"] = False
c["test_command"] = f'"{sys.executable}" -c "import greet, mathx; assert greet.greet(\'x\')"'
e.cfg.update(c)

a = e.create_item("Add a farewell function", "Add farewell(name) to greet.py returning 'bye ' + name.", "feature", ["greet.py"])
b = e.create_item("Add a mul function", "Add mul(a, b) to mathx.py returning a * b.", "tests", ["mathx.py"])
e.plan("Add a subtract function sub(a, b) to mathx.py.")

end = time.time() + 600
while time.time() < end:
    st = {i: e.store.get("work_items", i)["status"] for i in (a, b)}
    if all(s not in ("queued", "running") for s in st.values()) and not e.planning:
        break
    time.sleep(3)
print("items:", st)
for s in e.store.query("SELECT id, role, provider, model, status, exit_code, touched, summary FROM sessions"):
    print(f"s{s['id']} {s['role']} {s['provider']}/{s['model']} {s['status']} exit={s['exit_code']} touched={s['touched']}")
    print("   ", (s["summary"] or "")[-300:].replace("\n", " "))
print("planned:", [(i["id"], i["status"], i["title"], i["files"]) for i in e.store.query("SELECT * FROM work_items WHERE id>?", (b,))])
if any(e.store.get("work_items", i)["status"] == "ready" for i in (a, b)):
    bid = e.run_batch()
    while e.store.get("batches", bid)["status"] == "running":
        time.sleep(1)
    print("batch:", e.store.get("batches", bid))
    print(subprocess.run(["git", "log", "--oneline", "main"], cwd=repo, capture_output=True, text=True).stdout)
for ev in reversed(e.store.query("SELECT * FROM events ORDER BY id DESC LIMIT 30")):
    print("event:", ev["kind"], ev["message"][:200])
