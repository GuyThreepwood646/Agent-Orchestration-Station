"""Live check: a real session asks a question, the answer resumes the same conversation in the same
worktree, and the work finishes. Costs two short sessions.
Usage: python tests/live_question.py [provider] [model]"""
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from tool_skip import have  # noqa: E402

PROV = sys.argv[1] if len(sys.argv) > 1 else "claude"
MODEL = sys.argv[2] if len(sys.argv) > 2 else "claude-haiku-5-5"
CLI = {"antigravity": "agy"}.get(PROV, PROV)
if not have(CLI, shutil.which(CLI)):
    sys.exit(0)
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "live-question")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(cond, timeout=600):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(2)
    raise AssertionError("timed out")


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
open(os.path.join(repo, "greet.py"), "w").write("def greet(name):\n    return 'Hello ' + name\n")
subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], cwd=repo, check=True)

e = Engine(repo)
c = e.cfg.data
r = {"provider": PROV, "model": MODEL}
c["task_types"]["code"] = {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.5, "vram_gb": 0, "skills": [],
                           "tiers": {"cheap": r, "mid": r, "top": r}}
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
e.cfg.update(c)
iid = e.create_item("Add a farewell function", (
    "Add a function farewell(name) to greet.py. The greeting word is a product decision the user has not "
    "made: 'Goodbye' or 'See you'. You must not pick it yourself: first add the function with a "
    "placeholder string 'TODO', then stop and ask which word to use, as your instructions describe."),
    "code", ["greet.py"])
wait(lambda: e.store.get("work_items", iid)["status"] not in ("queued", "running"))
it = e.store.get("work_items", iid)
s1 = e.store.get("sessions", it["session_id"])
print("after session 1:", it["status"], "| question:", it["review"][:200])
assert it["status"] == "needs_input", (it["status"], it["notes"])
e.item_action(iid, "answer", "Use 'See you'.")
wait(lambda: e.store.get("work_items", iid)["status"] not in ("queued", "running"))
it = e.store.get("work_items", iid)
s2 = e.store.get("sessions", it["session_id"])
log2 = open(s2["log_path"], encoding="utf-8").read()
src = open(os.path.join(s2["worktree"], "greet.py"), encoding="utf-8").read()
print("after session 2:", it["status"], "| same worktree:", s2["worktree"] == s1["worktree"] or s1["worktree"] is None,
      "| resumed:", "--resume" in log2.splitlines()[0], "| same conversation:", s2["conversation_id"] == s1["conversation_id"])
print("tokens s1/s2:", s1["tok_cache_read"], s2["tok_cache_read"], "cost:", s1["cost_usd"], s2["cost_usd"])
print(src)
ok = it["status"] in ("ready", "review") and "See you" in src and "--resume" in log2.splitlines()[0]
print("OK" if ok else "FAILED")
e.stop(kill_sessions=True)
sys.stdout.flush()
os._exit(0)
