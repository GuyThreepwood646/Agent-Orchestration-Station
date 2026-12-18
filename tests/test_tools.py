"""Headless tools and report items: real Blender (skipped when not installed), a stand-in Unity (lock and reservation), report flow."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import tools as toolmod  # noqa: E402
from aos.engine import Engine  # noqa: E402
from tool_skip import have  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "tools-test")
PY = sys.executable


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(e, cond, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.5)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(os.path.join(repo, "ProjectSettings"))
open(os.path.join(repo, "ProjectSettings", "ProjectVersion.txt"), "w").write("m_EditorVersion: 6000.4.3f1\n")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
open(os.path.join(repo, "good_check.py"), "w").write("import bpy\nprint('blender', bpy.app.version_string)\n")
open(os.path.join(repo, "bad_check.py"), "w").write("raise RuntimeError('planted failure')\n")
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

# A stand-in Unity: sleeps 3 s, prints its arguments, exits 0.
fake_unity = os.path.join(WORK, "fake_unity.bat")
open(fake_unity, "w").write("@echo off\r\necho fake unity %*\r\nping -n 4 127.0.0.1 >nul\r\nexit /b 0\r\n")

e = Engine(repo)
c = e.cfg.data
agent = [PY, os.path.join(HERE, "fake_agent.py"), "1"]
reporter = [PY, "-c", "import sys; sys.stdin.read(); print('Verdict: meets the pass mark. 1. a.py:1 \"# a\"')"]
c["providers"]["fake"] = {"kind": "text", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin", "local": False,
                          "max_concurrent": 10}
c["providers"]["fake-report"] = {"kind": "agent", "cmd": reporter, "plan_cmd": reporter, "prompt_via": "stdin",
                                 "local": False, "max_concurrent": 10}
f = {"provider": "fake", "model": "m"}
r = {"provider": "fake-report", "model": "r"}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "tiers": {"cheap": f, "mid": f, "top": f}},
                   "code-review": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "produces": "report",
                                   "tiers": {"cheap": r, "mid": r, "top": r}}}
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
c["tools"]["unity"]["exe"] = fake_unity
c["tools"]["unity"]["cpu"] = 1
c["tools"]["unity"]["ram_gb"] = 1
c["tools"]["unity"]["vram_gb"] = 0
c["tools"]["blender"]["vram_gb"] = 0
c["autonomy"]["consult_orchestrator"] = False      # never reach a real orchestrator CLI
e.cfg.update(c)

st = e.tools.status()
print("tools:", {k: (v["exe"], v.get("project")) for k, v in st.items()})
assert st["unity"]["project"] == ""

# 1. Real headless Blender as a targeted check: a good script passes, a failing one sends the item back.
#    Needs Blender: without it this part skips (SKIP line) and the Unity parts below still run.
if have("blender", e.tools.exe("blender")):
    assert st["blender"]["exe"]
    good = e.create_item("add fg", task_type="t", files=["g.py"], tests="blender -P good_check.py")
    bad = e.create_item("add fb", task_type="t", files=["b.py"], tests="blender -P bad_check.py")
    wait(e, lambda: e.store.get("work_items", good)["status"] == "ready", 180)
    out = e.store.get("sessions", e.store.get("work_items", good)["session_id"])["tests_output"]
    assert "exit 0" in out and "blender 3." in out, out[-500:]
    wait(e, lambda: e.store.query("SELECT id FROM work_items WHERE parent_id=?", (bad,)), 180)
    assert "planted failure" in e.store.get("work_items", bad)["review"]

# 2. Unity is batch-only by default: an item check naming it is not run.
u = e.create_item("add fu", task_type="t", files=["u.py"], tests="unity -executeMethod Foo.Bar")
wait(e, lambda: e.store.get("work_items", u)["status"] == "ready")
assert "only in the batch" in e.store.get("sessions", e.store.get("work_items", u)["session_id"])["tests_output"]

# 3. Unity runs are exclusive and reserve resources while they run.
results, seen_busy = [], []
def call():
    results.append(e.tools.run("unity", ["unity", "-executeMethod", "X.Y"], repo, 60, e.fits))
t0 = time.time()
threads = [threading.Thread(target=call) for _ in range(2)]
[t.start() for t in threads]
while any(t.is_alive() for t in threads):
    seen_busy.append(len([x for x in toolmod.active_reservations() if x["model"] == "unity"]))
    time.sleep(0.2)
took = time.time() - t0
print("two unity runs took", round(took, 1), "s; max concurrent", max(seen_busy))
assert max(seen_busy) == 1 and took >= 5.5, (took, seen_busy)
assert all(code == 0 for code, _ in results) and "-batchmode" in results[0][1] and "-quit" in results[0][1]

# 4. Batch checks run tools in the integration worktree.
e.cfg.data["batch_checks"] = ["unity -executeMethod Build.Check"]
e.cfg.save()
bid = e.run_batch()
wait(e, lambda: e.store.get("batches", bid)["status"] != "running", 120)
blog = open(e.store.get("batches", bid)["log_path"]).read()
assert "fake unity" in blog and "_integration" in blog and e.store.get("batches", bid)["merged"], blog[-800:]

# 5. A report item reads and reports: no merge, no worktree left, its dependants may start.
rep = e.create_item("review a", task_type="code-review", files=["a.py"])
after = e.create_item("add fz", task_type="t", files=["z.py"], depends_on=[rep])
wait(e, lambda: e.store.get("work_items", rep)["status"] == "reported")
item = e.store.get("work_items", rep)
assert "a.py:1" in item["review"]
assert e.store.get("sessions", item["session_id"])["worktree"] is None
wait(e, lambda: e.store.get("work_items", after)["status"] in ("running", "ready"))
print("OK")
sys.stdout.flush()
os._exit(0)
