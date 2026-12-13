"""An orchestrator reply that cannot be read as JSON is asked for again once, in the same conversation, and the
plan goes on from the second reply; a reply with an unescaped quote is repaired without asking again; a reply
that stays unreadable fails with a message that says why. Fake orchestrator only."""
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

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "reply_resend")
PY = sys.executable


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(os.path.join(repo, ".aos"))
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
CALLS = os.path.join(WORK, "calls")
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS

e = Engine(repo)
c = e.cfg.data
fake = [PY, "-X", "utf8", os.path.join(HERE, "fake_badjson.py")]
c["providers"]["rec"] = {"kind": "agent", "cmd": fake, "plan_cmd": fake, "prompt_via": "stdin", "hooks": "",
                         "local": False, "max_concurrent": 10, "resume_args": ["--resume", "{conv}"]}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": "rec", "model": "m"} for t in ("cheap", "mid", "top")}}}
c["review"]["enabled"] = False
c["orchestrator"] = {"provider": "rec", "model": "orch", "max_turns": 7}
c["batch"]["auto"] = False
c["auto_approve_plans"] = False
c["routing_log"] = ""
e.cfg.update(c)


def calls():
    return [json.load(open(os.path.join(CALLS, f), encoding="utf-8"))
            for f in sorted(os.listdir(CALLS), key=lambda f: int(f[5:-5]))]


def plan(goal):
    n = len(calls())
    e.plan(goal)
    end = time.time() + 60
    while e.planning and time.time() < end:
        time.sleep(0.2)
    assert not e.planning
    return calls()[n:]


def events(n=12):
    return [x["message"] for x in e.state()["events"][:n]]


# 1. A reply cut short: asked again once in the same conversation, and the plan goes on from the answer.
got = plan("BROKEN reply first")
assert len(got) == 2, [g["brief"][:80] for g in got]
assert "could not be read as JSON" in got[1]["brief"] and "--resume" in got[1]["argv"], got[1]["argv"]
assert "conv-1" in got[1]["argv"] and "## Goal" not in got[1]["brief"], "the resend carries only the request"
items = e.store.query("SELECT title FROM work_items")
assert [i["title"] for i in items] == ["story 1"], items
assert any("asking for the same reply again" in m for m in events()), events()
first = e.store.query("SELECT summary, status FROM sessions WHERE role='orchestrator' ORDER BY id")[-2]
assert first["status"] == "done" and first["summary"].startswith("Unreadable reply"), first

# 2. An unescaped quote is repaired: one call, no resend.
got = plan("QUOTES in the reply")
assert len(got) == 1, len(got)
assert e.store.query("SELECT COUNT(*) n FROM work_items WHERE title='story 1'")[0]["n"] == 2

# 3. Still unreadable after asking again: the plan fails once (no third call), and the message says why.
got = plan("ALWAYS broken")
assert len(got) == 2, len(got)
err = [m for m in events() if "ended without a plan" in m]
assert err and "JSON object" in err[0] and "guard" not in err[0], events(30)

e.stopped = True
print("reply resend: ok")
