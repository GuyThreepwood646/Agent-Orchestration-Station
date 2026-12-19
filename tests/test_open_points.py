"""Open points: what a session barred from Unity could not run lands with its item, reaches the next session
that runs Unity, and a "not confirmed" answer reaches the planner. Fake implementer and reviewer.
Run: python tests/test_open_points.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "open_points")
PY = sys.executable

# The first attempt at "door" cannot run Unity and is sent back for another gap; the next one says nothing of
# it. "look" answers the point it was given.
IMPL = r'''
import re, sys, time
brief = sys.stdin.read()
name = re.search(r"## Work item #\d+: (\w+)", brief).group(1)
report = "STATUS: complete"
if name == "door" and "## Previous attempt" not in brief:
    report = ("STATUS: partial - the run\n\nNOT RUN HERE: the door opens - no Unity; settled by Editor.log: "
              "'opened'\nOTHER GAPS: the docs")
point = re.search(r"(?m)^- #(\d+): the door opens", brief)
if name == "look" and point:
    report += "\nCHECK #%s: not confirmed - log says 'stuck'" % point.group(1)
print("=== FILE: %s.py ===\nv = %d\n=== END FILE ===\n%s\nDone." % (name, time.time_ns(), report))
'''
REVIEWER = 'print(\'{"verdict": "accept", "summary": "Fine.", "findings": []}\')'


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(cond, what):
    end = time.time() + 60
    while time.time() < end:
        if cond():
            return
        time.sleep(0.2)
    raise AssertionError("timed out: " + what + "; " + str([x["message"] for x in e.state()["events"][:10]]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo, AD = os.path.join(WORK, "repo"), os.path.join(WORK, "scratch")
os.makedirs(repo)
os.makedirs(AD)
for name, body in (("impl.py", IMPL), ("reviewer.py", REVIEWER)):
    open(os.path.join(AD, name), "w", encoding="utf-8").write(body)
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# module a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
e.trust(e.cfg.trust_info["sha"])
e.tools.unity_project = lambda: "6000.4"
c = e.cfg.data
impl, rev = [PY, os.path.join(AD, "impl.py")], [PY, os.path.join(AD, "reviewer.py")]
c["providers"]["fake-impl"] = {"kind": "text", "cmd": impl, "plan_cmd": impl, "prompt_via": "stdin",
                               "local": False, "max_concurrent": 4}
c["providers"]["fake-review"] = {"kind": "agent", "cmd": rev, "plan_cmd": rev, "prompt_via": "stdin",
                                 "local": False, "max_concurrent": 4}
t = {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
     "tiers": {x: {"provider": "fake-impl", "model": f"m-{x}"} for x in ("cheap", "mid", "top")}}
c["task_types"] = {"t": t, "ue": dict(t, brief='run "{unity_cmd}"')}
c["review"] = {"enabled": True, "provider": "fake-review", "model": "rev", "max_rounds_per_tier": 2}
c["batch"]["auto"] = False
e.cfg.update(c)


def add(title, kind):
    return e.create_item(title, task_type=kind, files=[title + ".py"], pass_mark="done, with docs")


def last():
    return e.store.query("SELECT * FROM work_items ORDER BY id DESC LIMIT 1")[0]


door = add("door", "t")
wait(lambda: last()["id"] != door and last()["status"] == "ready", "the second attempt is ready")
landed = last()["id"]
assert not e._open_points()                                   # not landed yet: nothing is owed
e.store.update("work_items", landed, status="merged")
assert [r["id"] for r in e._open_points()] == [landed]        # inherited from the attempt that named it
assert not e.checks_brief(e.store.get("work_items", door))    # a type that cannot run it gets nothing

look = add("look", "ue")
wait(lambda: e.store.get("work_items", look)["status"] == "ready", "the run item is ready")
point = e.store.get("work_items", landed)["open_point"]
assert point["state"] == "not confirmed" and not e._open_points(), point
plan = e._plan_body("next wave", "")
assert f"- #{landed}.0 NOT CONFIRMED: #{look} read: log says 'stuck'" in plan, plan[-1500:]
# A fix that names it in corrects picks it up.
fix = add("fix", "t")
e.store.update("work_items", fix, corrects=[landed])
assert not e.check_findings(e.store.query("SELECT * FROM work_items WHERE id > ?", (look,)), {})

# What ten open points add to a brief.
e.store.update("work_items", fix, corrects=[])
for _ in range(10):
    n = add("door", "t")
    e.store.update("work_items", n, status="merged", open_point={"what": "x" * 100})
print("brief with 10 points of 100 characters:", len(e.checks_brief(e.store.get("work_items", look))))
e.stop()
print("ok")
