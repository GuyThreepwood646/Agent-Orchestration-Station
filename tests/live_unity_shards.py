"""Real headless Unity, split across copies of the project: every test runs exactly once, a failing
test fails the batch and is named, and shards run at the same time.
Needs .tmp/unity-shard: a committed Unity project in proj/ with EditMode tests (19 cases, see README)."""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from tool_skip import have  # noqa: E402

repo = os.path.join(os.path.dirname(HERE), ".tmp", "unity-shard")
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
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {"cheap": f, "mid": f, "top": f}}}
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
c["tools"]["unity"]["exe"] = ""
c["batch_checks"] = ["unity -runTests -testPlatform EditMode -testResults results.xml"]
e.cfg.update(c)


def batch(shards, label, file="a.py"):
    e.cfg.data["tools"]["unity"]["shards"] = shards
    e.cfg.save()
    iid = e.create_item(f"{label} {int(time.time()) % 10000}", task_type="t", files=[file])
    while e.store.get("work_items", iid)["status"] != "ready":
        time.sleep(1)
    t0 = time.time()
    bid = e.run_batch()
    peak = 0
    while e.store.get("batches", bid)["status"] == "running":
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Unity.exe", "/NH"], capture_output=True, text=True).stdout
        peak = max(peak, sum(1 for l in out.splitlines() if l.lower().startswith("unity.exe")))
        time.sleep(2)
    b = e.store.get("batches", bid)
    log = open(b["log_path"], encoding="utf-8").read()
    summary = [l for l in log.splitlines() if l.startswith("Tests (") or l.startswith("Test results") or
               l.startswith("split into") or l.startswith("- ShardDemo")]
    print(f"{label}: shards {shards}, merged {b['merged']} failed {b['failed']} in {time.time() - t0:.0f}s, "
          f"peak Unity processes {peak}")
    for l in summary:
        print("   ", l)
    return b, log


b, log = batch(3, "first (imports 3 copies)")
assert b["merged"] and "19 passed, 0 failed" in log, log[-3000:]
b, log = batch(3, "warm")
assert b["merged"] and "19 passed, 0 failed" in log

# Plant a failing test on main: the split run must fail and name it.
p = os.path.join(repo, "proj", "Assets", "Tests", "Editor", "CharlieTests.cs")
text = open(p, encoding="utf-8").read()
assert "Assert.AreEqual(2, 1 + 1)" in text
open(p, "w", encoding="utf-8").write(text.replace("Assert.AreEqual(2, 1 + 1)", "Assert.AreEqual(3, 1 + 1)"))
subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "plant"], cwd=repo, check=True)
b, log = batch(3, "planted failure")
assert b["failed"] and "ShardDemo.CharlieTests.One" in log and "1 failed" in log, log[-3000:]
subprocess.run(["git", "revert", "--no-edit", "HEAD"], cwd=repo, check=True, capture_output=True,
               env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
b, log = batch(1, "one copy, for comparison", file="b.py")   # #a.py is held by the fix attempt
assert b["merged"]
print("OK")
sys.stdout.flush()
os._exit(0)
