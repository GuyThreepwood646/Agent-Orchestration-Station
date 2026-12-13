"""A session stopped by its time limit is a failed attempt that retries (resuming where possible), never a
cancelled item. A session whose log keeps growing gets one extension at its limit, then is stopped as a
timeout. A real Stop (item cancel) still gives cancelled with no retry. Fake agents only."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import engine as engine_mod  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "timeout-retry")
PY = sys.executable


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(e, cond, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


def chain(e, i):
    out = []
    while i:
        it = e.store.get("work_items", i)
        out.append(it)
        kids = e.store.query("SELECT id FROM work_items WHERE parent_id=?", (i,))
        i = kids[0]["id"] if kids else None
    return out


def events(e):
    return [x["message"] for x in e.state()["events"]]


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# module a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
c = e.cfg.data
agent = [PY, os.path.join(HERE, "fake_slow.py")]
c["providers"]["fake-slow"] = {"kind": "agent", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin",
                               "local": False, "max_concurrent": 10, "resume_args": ["--resume", "{conv}"]}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": "fake-slow", "model": "m"} for t in ("cheap", "mid", "top")}}}
c["review"]["enabled"] = False
c["batch"]["auto"] = False
c["test_command"] = f'"{PY}" -c "pass"'
c["allowed_test_prefixes"] = ["python"]
c["limits"]["session_timeout_minutes"] = 0.05          # 3 seconds
c["limits"]["timeout_extend_pct"] = 50
e.cfg.update(c)
# Test-only: a log counts as live if written within 1 second, and the least extra time is 6 seconds.
engine_mod.TIMEOUT_ACTIVE_SECONDS = 1
engine_mod.TIMEOUT_EXTEND_FLOOR_MIN = 0.1

# (a) A stale log at the limit: the session is stopped as a timeout, the item is retried with a queued
#     child, and the item is never cancelled.
stale = e.create_item("stale one", task_type="t", files=["stale_one.py"])
wait(e, lambda: len(chain(e, stale)) == 2 and chain(e, stale)[1]["status"] in ("queued", "running", "done", "ready", "review", "merged"))
first, child = chain(e, stale)
assert first["status"] == "retried", first["status"]
assert child["parent_id"] == first["id"] and child["status"] != "cancelled", child["status"]
s1 = e.store.get("sessions", first["session_id"])
assert s1["status"] == "failed", s1["status"]
assert s1["summary"].startswith("Timed out after 0.05 minutes"), s1["summary"]
assert s1["conversation_id"] == "conv-staleone", s1["conversation_id"]
assert "timed out after 0.05 minutes; retrying" in " ".join(events(e))
wait(e, lambda: e.store.get("work_items", child["id"])["status"] not in ("queued", "running"))
assert "ran out of time" in e.store.get("work_items", child["id"])["description"]
assert e.store.get("work_items", child["id"])["status"] != "cancelled"
assert "cancelled" not in [x["status"] for x in chain(e, stale)]

# (b) A log that keeps growing: one extension event, then stopped as a timeout after the extended deadline.
grow = e.create_item("growing one", task_type="t", files=["growing_one.py"])
wait(e, lambda: len(chain(e, grow)) == 2 and chain(e, grow)[1]["status"] not in ("queued", "running"), timeout=120)
g1 = chain(e, grow)[0]
assert g1["status"] == "retried", g1["status"]
ext = [m for m in events(e) if "is still working at its 0.05-minute limit" in m]
assert len(ext) == 1, ext
assert ext[0].endswith("giving it 0.1 more minutes"), ext
assert e.store.get("sessions", g1["session_id"])["status"] == "failed"
assert "timed out after 0.05 minutes; retrying" in " ".join(events(e))
assert "cancelled" not in [x["status"] for x in chain(e, grow)]

# (c) A real Stop (item cancel) of a running item still gives cancelled, with no retry.
c = e.cfg.data
c["limits"]["session_timeout_minutes"] = 60
e.cfg.update(c)
stop = e.create_item("cancel me", task_type="t", files=["cancel_me.py"])
wait(e, lambda: e.store.get("work_items", stop) and e.store.get("work_items", stop)["status"] == "running"
     and e.store.get("work_items", stop)["session_id"])
sid = e.store.get("work_items", stop)["session_id"]
e.item_action(stop, "cancel")
wait(e, lambda: e.store.get("sessions", sid)["status"] == "killed")
time.sleep(1)
assert e.store.get("work_items", stop)["status"] == "cancelled"
assert len(chain(e, stop)) == 1 and not e.store.query("SELECT id FROM work_items WHERE parent_id=?", (stop,))

e.stop() if hasattr(e, "stop") else None
print("test_timeout_retry: all passed")
