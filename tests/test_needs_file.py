"""NEEDS_FILE: an implementer that needs a file outside its claim ends its report with a NEEDS_FILE line and
AOS widens the claim and resumes it. A free file is granted at once; a held one waits for the holder to merge or
be cancelled; protected and outside paths are refused; past guard.max_file_grants (or when the holder is stuck on a
question) the orchestrator is consulted. Fake agents only."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import providers  # noqa: E402
from aos.engine import Engine, _needs_files  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "needs-file")
CALLS = os.path.join(WORK, "calls")
PY = sys.executable
PROTECT = [".git", ".aos", ".claude/settings.json", ".claude/hooks"]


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


def status(e, i):
    return e.store.get("work_items", i)["status"]


def calls_of(item_id):
    out = []
    for f in sorted(os.listdir(CALLS), key=lambda x: int(x[5:-5])):
        c = json.load(open(os.path.join(CALLS, f), encoding="utf-8"))
        if f"#{item_id}:" in c["brief"] or f"#{item_id} " in c["brief"]:
            out.append(c)
    return out


# 0. The rule and the parser.
rules = providers.IMPLEMENTER_RULES
assert "NEEDS_FILE:" in rules and "keep the\n   change minimal" not in rules
assert "NEEDS_GPU: <GB of VRAM>" in rules                                   # rule 5 is unchanged
asked, refused = _needs_files(
    "x\nNEEDS_FILE: src/a.py - the caller\n**NEEDS_FILE:** `lib/b.py`\nNEEDS_FILE: ../up.py - no\nNEEDS_FILE: /etc/passwd\n"
    "NEEDS_FILE: C:/win.py\nNEEDS_FILE: .claude/settings.json - hook\nNEEDS_FILE: src/*.py\nNEEDS_FILE: src/a.py\n",
    PROTECT, WORK)
assert asked == [("src/a.py", "the caller"), ("lib/b.py", "")], asked
assert [p for p, _ in refused] == ["../up.py", "/etc/passwd", "C:/win.py", ".claude/settings.json", "src/*.py"], refused
assert _needs_files("no lines here", PROTECT) == ([], [])

if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
for name in ("shared.py", "held.py", "held2.py", "stuck.py", "g1.py", "g2.py"):
    open(os.path.join(repo, name), "w").write("# module\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
c = e.cfg.data
agent = [PY, os.path.join(HERE, "fake_needsfile.py")]
c["providers"]["fake"] = {"kind": "agent", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin", "local": False,
                          "max_concurrent": 10, "resume_args": ["--resume", "{conv}"]}
fk = {"provider": "fake", "model": "m"}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {"cheap": fk, "mid": fk, "top": fk}}}
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
c["test_command"] = f'"{PY}" -c "pass"'
c["allowed_test_prefixes"] = ["python"]
c["autonomy"]["consult_orchestrator"] = False
c["auto_approve_plans"] = True
e.cfg.update(c)
consulted = []
e._consult = lambda item, situation, detail: consulted.append((item["id"], situation, detail))   # no orchestrator CLI


def item(title, ask, files, **kw):
    return e.create_item(title, f"FAKE_ASK: {ask}" if ask else "", "t", files, **kw)


# 1. A free file is granted and the same conversation resumes with it.
a = item("alpha", "shared.py", ["alpha.py"])
wait(e, lambda: status(e, a) == "ready")
it = e.store.get("work_items", a)
assert it["files"] == ["alpha.py", "shared.py"], it["files"]
cs = calls_of(a)
assert len(cs) == 2 and "--resume" in cs[1]["argv"] and "The coordinator added shared.py" in cs[1]["brief"], cs
assert "file grant 1 of 5" in cs[1]["brief"]
wt = e.store.get("sessions", it["session_id"])["worktree"]
assert "# grant" in open(os.path.join(wt, "shared.py")).read()
assert not e.store.get("sessions", it["session_id"])["violations"], "the granted file is inside the claim"
assert any(m["who"] == "coordinator" and "shared.py" in m["text"] for m in json.loads(it["chat"]))
assert "shared.py" in it["notes"] or it["status"] == "ready"
assert e._file_state(it)["granted"] == ["shared.py"]
assert any("claim widened by shared.py" in x["message"] for x in e.state()["events"])
assert not consulted

# 2. A file another item holds: the item waits (claims kept, nobody asked) and resumes once the holder merges.
h = item("holder", "", ["held.py"])
wait(e, lambda: status(e, h) == "ready")
w = item("waiter", "held.py", ["waiter.py"])
wait(e, lambda: status(e, w) == "needs_input")
it = e.store.get("work_items", w)
assert it["files"] == ["waiter.py"] and f"#{h}" in it["notes"] and "held.py" in it["notes"], it["notes"]
assert len(calls_of(w)) == 1
assert not [n for n in e.needs_you() if n.get("item") == w], "a held file is not a question for the user"
assert not consulted
bid = e.run_batch()
wait(e, lambda: e.store.get("batches", bid)["status"] != "running")
assert h in e.store.get("batches", bid)["merged"]
wait(e, lambda: status(e, w) == "ready", timeout=180)                     # the 10 s tick resumes it
it = e.store.get("work_items", w)
assert it["files"] == ["waiter.py", "held.py"], it["files"]
cs = calls_of(w)
assert len(cs) == 2 and "The coordinator added held.py" in cs[1]["brief"], cs
assert e._file_state(it)["granted"] == ["held.py"]

# 2b. A holder that is cancelled frees the file as well.
h2 = item("holder two", "", ["held2.py"])
wait(e, lambda: status(e, h2) == "ready")
w2 = item("waiter two", "held2.py", ["waiter2.py"])
wait(e, lambda: status(e, w2) == "needs_input")
e.item_action(h2, "cancel")
wait(e, lambda: status(e, w2) == "ready", timeout=180)
assert "held2.py" in e.store.get("work_items", w2)["files"]

# 3. Protected and outside paths are refused: the claim stays, the session is told, nobody is consulted.
r = item("refuse me", ".claude/settings.json, ../outside.py, /etc/hosts", ["refuse_me.py"])
wait(e, lambda: status(e, r) == "ready")
it = e.store.get("work_items", r)
assert it["files"] == ["refuse_me.py"], it["files"]
cs = calls_of(r)
assert len(cs) == 2 and "Refused, do not change" in cs[1]["brief"] and "The coordinator added" not in cs[1]["brief"], cs
assert ".claude/settings.json" in cs[1]["brief"] and "../outside.py" in cs[1]["brief"]
assert not consulted
assert e._file_state(it)["granted"] == [] and len(e._file_state(it)["refused"]) == 3

# 4. Past guard.max_file_grants the orchestrator is consulted instead of widening again.
c = e.cfg.data
c["guard"]["max_file_grants"] = 1
e.cfg.update(c)
g = item("grants cap", "g1.py, g2.py", ["grants_cap.py"])
wait(e, lambda: status(e, g) == "needs_input")
it = e.store.get("work_items", g)
assert it["files"] == ["grants_cap.py"] and len(calls_of(g)) == 1, it["files"]
assert consulted and consulted[-1][0] == g and "limit 1" in consulted[-1][2], consulted
c = e.cfg.data
c["guard"]["max_file_grants"] = 5
e.cfg.update(c)

# 5. A holder that is itself waiting on a question may never merge: the orchestrator is consulted.
consulted.clear()
sk = item("stuck holder", "", ["stuck.py"])
wait(e, lambda: status(e, sk) == "ready")
e.store.update("work_items", sk, status="needs_input", review="a question")
sw = item("stuck waiter", "stuck.py", ["stuck_waiter.py"])
wait(e, lambda: consulted and status(e, sw) == "needs_input")
assert consulted[0][0] == sw and f"#{sk}" in consulted[0][2], consulted
assert len(calls_of(sw)) == 1 and e.store.get("work_items", sw)["files"] == ["stuck_waiter.py"]

# 6. An item that never writes NEEDS_FILE is untouched: one session, files as claimed, no state kept.
n = item("plain", "", ["plain.py"])
wait(e, lambda: status(e, n) == "ready")
assert e.store.get("work_items", n)["files"] == ["plain.py"] and len(calls_of(n)) == 1
assert e._file_state(e.store.get("work_items", n)) == {"granted": [], "refused": []}

e.stop() if hasattr(e, "stop") else None
print("test_needs_file: all passed")
