"""Real headless Unity through AOS's batch: a passing Editor method merges, a planted failure does not.
Needs .tmp/unity-real (a committed Unity project in proj/ with Assets/Editor/Check.cs). Takes a few minutes."""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from tool_skip import have  # noqa: E402

repo = os.path.join(os.path.dirname(HERE), ".tmp", "unity-real")
if not os.path.isdir(repo):
    print(f"SKIP: {repo} is not set up (the Unity project this check needs)")
    sys.exit(0)
PY = sys.executable
e = Engine(repo)
if not have("Unity", e.tools.exe("unity")):
    sys.exit(0)
c = e.cfg.data
agent = [PY, os.path.join(HERE, "fake_agent.py"), "1"]
c["providers"]["fake"] = {"kind": "text", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin", "local": False,
                          "max_concurrent": 10}
f = {"provider": "fake", "model": "m"}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "tiers": {"cheap": f, "mid": f, "top": f}}}
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
c["tools"]["unity"]["exe"] = ""          # let it find the editor matching the project
e.cfg.update(c)
print("tools:", e.tools.status())


def batch(check):
    e.cfg.data["batch_checks"] = [check]
    e.cfg.save()
    iid = e.create_item(f"add f{int(time.time()) % 1000}", task_type="t", files=["a.py"])
    while e.store.get("work_items", iid)["status"] != "ready":
        time.sleep(1)
    t0 = time.time()
    bid = e.run_batch()
    while e.store.get("batches", bid)["status"] == "running":
        time.sleep(2)
    b = e.store.get("batches", bid)
    log = open(b["log_path"], encoding="utf-8").read()
    print(f"{check}: merged {b['merged']} failed {b['failed']} in {time.time() - t0:.0f}s")
    return b, log


b, log = batch("unity -executeMethod Check.Pass")
assert b["merged"] and "AOS-CHECK-PASS" in log, log[-1500:]
b, log = batch("unity -executeMethod Check.Fail")
assert b["failed"] and "AOS-CHECK-FAIL" in log and "exit 3" in log, log[-1500:]
print("OK")
sys.stdout.flush()
os._exit(0)
