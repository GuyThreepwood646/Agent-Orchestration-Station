"""Work without me: an app-wide switch under which the orchestrator stands in for the user. Proposed
items are queued, a failed item gets one more try, open plan questions are decided by the orchestrator,
batches run (and clear untracked files in their way) even with automatic batches off, consults get the
away note and a higher cap, and what only the user may decide stays in Needs you."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import aos.app as appmod  # noqa: E402
from aos import providers  # noqa: E402
from aos.engine import AWAY_PLAN_ANSWER  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "away")
PY = sys.executable


def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def wait(cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
if os.path.exists(os.environ["AOS_SETTINGS"]):
    os.remove(os.environ["AOS_SETTINGS"])
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
sh(repo, "git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
sh(repo, "git", "add", "-A")
sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

app = appmod.App()
e = app.open(repo)
assert e.away is False and app.summary()["away"] is False
c = e.cfg.data
c["providers"]["fake"] = {"kind": "text", "cmd": [PY, os.path.join(HERE, "fake_agent.py"), "0.2"],
                          "prompt_via": "stdin", "local": False, "max_concurrent": 10}
f = {"provider": "fake", "model": "m"}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.1, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {"cheap": f, "mid": f, "top": f}}}
c["orchestrator"] = {"provider": "fake", "model": "m"}
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
e.cfg.update(c)
e.set_paused(True)                    # the test drives each step itself

# 1. The switch is app-wide, saved, and reaches every open engine (and ones opened later).
assert app.set_away(True) is True and e.away and app.summary()["away"]
assert appmod.App().settings["away"] is True
app.set_away(False)
assert not e.away

# 2. Nothing is done for you while the switch is off.
p1 = e.create_item("add p1", "", "t", ["p1.py"], status="proposed")
e.set_paused(False)
e.autopilot()
assert e.store.get("work_items", p1)["status"] == "proposed", (e.store.get("work_items", p1)["status"], e.away, app.settings)

# 3. On: proposed items are queued.
app.set_away(True)
e.set_paused(True)
e.autopilot()
assert e.store.get("work_items", p1)["status"] == "proposed", "paused, yet it acted"
e.set_paused(False)
e.autopilot()
assert e.store.get("work_items", p1)["status"] != "proposed"
wait(lambda: e.store.get("work_items", p1)["status"] == "ready")
e.set_paused(True)

# 4. A failed item gets one more try, and only one.
f1 = e.create_item("add f1", "", "t", ["f1.py"], status="proposed")
e.store.update("work_items", f1, status="failed", notes="boom")
e.set_paused(False)
e.autopilot()
kids = e.store.query("SELECT id FROM work_items WHERE parent_id=?", (f1,))
assert e.store.get("work_items", f1)["status"] != "failed" or kids, "not retried"
retry = kids[0]["id"] if kids else f1
e.set_paused(True)
for it in e.store.query("SELECT id FROM work_items WHERE status IN ('queued','running','ready') AND id != ?", (p1,)):
    e.item_action(it["id"], "cancel")
e.store.update("work_items", retry, status="failed", notes="boom again")
e.set_paused(False)
e.autopilot()
assert e.store.get("work_items", retry)["status"] == "failed", "retried twice"
assert [n for n in e.needs_you() if n["kind"] == "item_failed"], "the second failure should wait for you"
e.set_paused(True)

# 5. Open plan questions: the orchestrator is told to decide them itself.
told = []
e.answer_orchestrator = lambda text: told.append(text) or e.store.kv_set("orch_questions", "")
e.store.kv_set("orch_questions", json.dumps({"sid": 99, "ts": time.time(), "goal": "g", "questions": ["A or B?"]}))
e.set_paused(False)
e.autopilot()
assert told == [AWAY_PLAN_ANSWER], told
e.set_paused(True)

# 6. Consults carry the away note and a higher cap.
assert "The user is away" in providers.CONSULT_AWAY
started = []
import threading  # noqa: E402
real = threading.Thread
threading.Thread = lambda target=None, args=(), daemon=None: type("T", (), {"start": lambda s: started.append(args)})()
try:
    q = e.create_item("ask q", "", "t", ["q.py"], status="proposed")
    for _ in range(int(e.cfg["autonomy"].get("consults_per_item", 2))):
        e.store.insert("consults", ts=time.time(), root_id=q, item_id=q, session_id=None, title="ask q",
                       task_type="t", situation="question", action="ask_user", reason="", detail="{}")
    e._consult(e.store.get("work_items", q), "question", "which?")
    assert started, "the cap was not raised while away"
    e.consulting.discard(q)
    app.set_away(False)
    started.clear()
    e._consult(e.store.get("work_items", q), "question", "which?")
    assert not started, "the cap was raised while not away"
    app.set_away(True)
finally:
    threading.Thread = real

# 7. A batch runs with automatic batches off, and clears untracked files in its way.
wt = e.store.get("sessions", e.store.get("work_items", p1)["session_id"])["worktree"]
shutil.copy(os.path.join(wt, "p1.py"), os.path.join(repo, "p1.py"))
e.set_paused(False)
e.maybe_auto_batch()
wait(lambda: e.store.query("SELECT id FROM batches") and not e.batch_lock.locked())
b = e.store.query("SELECT * FROM batches ORDER BY id DESC LIMIT 1")[0]
assert b["status"] == "done" and json.loads(b["merged"]) if isinstance(b["merged"], str) else b["merged"], b
assert e.store.get("work_items", p1)["status"] == "merged"
assert any("away" == ev["kind"] for ev in e.store.query("SELECT * FROM events")) if e.store.query(
    "SELECT name FROM sqlite_master WHERE name='events'") else True

app.set_away(False)
for eng in list(app.engines.values()):
    eng.set_paused(True)
print("ok")
