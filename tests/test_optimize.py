"""Inferences and optimizations: the analyst runs on its own model (or the orchestrator's), reads the data
file, and its suggestions can be applied to the settings; the reports carry cost per token."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "optimize")
PY = sys.executable


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out")


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
for cmd in (["git", "init", "-q", "-b", "main"], ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit",
                                                  "-q", "--allow-empty", "-m", "init"]):
    subprocess.run(cmd, cwd=repo, check=True, capture_output=True)

e = Engine(repo)
c = json.loads(json.dumps(e.cfg.data))
fake = {"kind": "agent", "cmd": [PY, os.path.join(HERE, "fake_optimizer.py")],
        "plan_cmd": [PY, os.path.join(HERE, "fake_optimizer.py")], "prompt_via": "stdin", "local": False,
        "max_concurrent": 4, "hooks": ""}
c["providers"]["fake-opt"] = fake
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": "fake-opt", "model": f"m-{t}"} for t in ("cheap", "mid", "top")}}}
c["review"]["provider"], c["review"]["model"] = "fake-opt", "rev"
c["autonomy"]["consult_orchestrator"] = False
c["batch"]["auto"] = False
e.cfg.update(c)
e.set_paused(True)                                      # nothing else starts

# 1. The default follows the orchestrator; its own setting wins when "same" is off.
assert e.cfg["optimizer"]["same_as_orchestrator"] is True
assert e.optimizer_cfg()["model"] == e.cfg["orchestrator"]["model"]
c = json.loads(json.dumps(e.cfg.data))
c["optimizer"] = {"same_as_orchestrator": False, "provider": "fake-opt", "model": "m-opt", "hours": 48}
e.cfg.update(c)
assert e.optimizer_cfg() == {"provider": "fake-opt", "model": "m-opt", "effort": None}

# 2. A priced session shows up with its tokens, so the tables can show cost per token.
now = time.time()
iid = e.store.insert("work_items", title="x", task_type="t", status="merged", tier="cheap", provider="fake-opt",
                     model="m-cheap", created=now - 60, updated=now)
e.store.insert("sessions", role="implementer", work_item_id=iid, provider="fake-opt", model="m-cheap",
               status="done", started=now - 50, ended=now - 10, tok_in=1000, tok_out=1000, cost_usd=0.02)
e.store.insert("sessions", role="reviewer", work_item_id=iid, provider="fake-opt", model="rev",
               status="done", started=now - 9, ended=now - 5, tok_in=400, tok_out=100, cost_usd=0.005)
m = e.metrics(24)
row = next(r for r in m["tuning"] if r["task_type"] == "t")
assert row["tokens"] == 2000 and abs(row["cost"] - 0.02) < 1e-9
assert m["reviewers"][0]["tokens"] == 500

# 3. The analyst runs, reads the data and the skill, and its answer is kept.
assert e.optimize() == "started"
try:
    e.optimize()
    raise AssertionError("a second run started while one was running")
except ValueError:
    pass
wait(lambda: not e.optimizing)
o = e.reports()["optimize"]
assert o["status"] == "done", o
assert o["summary"].startswith("Data read: True"), o["summary"]
assert o["hours"] == 48 and o["model"] == "m-opt"
assert [s["applicable"] for s in o["suggestions"]] == [True, True, False]
assert os.path.isfile(os.path.join(repo, ".aos", "optimize", "model-optimizer", "SKILL.md"))
s = e.store.query("SELECT * FROM sessions WHERE role='optimizer'")[-1]
assert s["status"] == "done" and s["model"] == "m-opt"
assert any(k["kind"] == "Optimization analysis" for k in e.metrics(24)["kinds"]) or s["tok_out"] is None

# 4. Applying changes the settings and marks the suggestion; an unusable one is refused.
assert "t starts on mid" in e.apply_suggestion(0)
assert e.cfg["task_types"]["t"]["default_tier"] == "mid"
e.apply_suggestion(1)
assert e.cfg["review"]["model"] == "m-top" and e.cfg["review"]["max_rounds_per_tier"]   # other fields kept
try:
    e.apply_suggestion(2)
    raise AssertionError("applied a suggestion for a task type that does not exist")
except ValueError:
    pass
assert [x["applied"] for x in e.optimize_last()["suggestions"]] == [True, True, False]

# 5. The analyst is read-only to the guard.
from aos import guard  # noqa: E402
assert "optimizer" in guard.READ_ONLY_ROLES

e.stop(kill_sessions=True)
print("OK")
sys.stdout.flush()
os._exit(0)
