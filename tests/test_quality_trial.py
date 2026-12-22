"""Quality trial: unit checks, then one engine run. A "no" is stored and changes nothing else; a broken field is
ignored; the trial stops at its limit; only a type with a list gets the questions in its review brief."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import config as C  # noqa: E402
from aos import policy, providers  # noqa: E402
from aos import quality_trial as qt  # noqa: E402
from aos.engine import Engine  # noqa: E402
from aos.store import Store  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "quality-trial")
PY = sys.executable

# Unit checks on the store and the answer parser.
os.makedirs(WORK, exist_ok=True)
path = os.path.join(WORK, "state.db")
if os.path.exists(path):
    os.remove(path)
st = Store(path)
item = st.insert("work_items", title="fix the bar", task_type="bugfix", status="review", created=0.0, updated=0.0)

# A "no" is stored with the list's version, and the verdict and status are untouched.
data = {"verdict": "accept", "summary": "ok", "findings": [],
        "quality": {"F3": "no: Audit.cs:12", "C4": "yes", "U3": "bogus"}}
qt.record(st, item, "bugfix", data)
row = st.get("work_items", item)
stored = json.loads(row["quality"])
assert stored == {"v": qt.VERSION, "answers": {"F3": "no: Audit.cs:12"}}, stored
assert row["status"] == "review" and row["review"] == "", dict(row)

# A broken field (not an object, or only unknown answers) is ignored and stores nothing.
other = st.insert("work_items", title="fix two", task_type="debugging", status="review", created=0.0, updated=0.0)
qt.record(st, other, "debugging", {"verdict": "send_back", "quality": "no"})
assert st.get("work_items", other)["quality"] == ""

# Types without a list, and a switched-off or finished trial, send no questions.
assert not qt.active(st, "feature", True)
# The limit and traced-cause rules are review rules for every reviewer now; no trial question repeats them.
assert {cid for lst in qt.LISTS.values() for cid, _ in lst} == {"U3", "U4", "F3"}, qt.LISTS
prompt = providers.REVIEW_BRIEF.format(rules=policy.REVIEW_RULES)
assert "A limit, tolerance, audit rule or assertion made easier to pass is a defect" in prompt, prompt
assert "For bugfix and debugging: the report either traces the fault" in prompt and "CAUSE: not proven" in prompt
assert "apart from check 4 and the fix rule in the review rules" in prompt
assert not qt.active(st, "bugfix", False)
st.kv_set("quality_trial:bugfix", str(qt.LIMIT))
assert not qt.active(st, "bugfix", True)
assert qt.active(st, "debugging", True)
assert len(qt.brief("ui")) < 950 and len(qt.brief("bugfix")) < 950

# Engine run: a bugfix item whose reviewer answers "no" to one question lands as ready with the answer stored;
# a type without a list gets no questions in its review brief and stores nothing.
IMPL = r'''
import os, re, sys, time
brief = sys.stdin.read()
name = re.search(r"## Work item #\d+: (\w+)", brief).group(1)
with open(os.path.join(os.environ["QT_DIR"], name + ".impl"), "w", encoding="utf-8") as f:
    f.write(brief)
print("=== FILE: %s.py ===\nv = %d\n=== END FILE ===\nSTATUS: complete\nDone." % (name, time.time_ns()))
'''
REVIEWER = r'''
import json, os, re, sys
brief = sys.stdin.read()
name = re.search(r"## Work item #\d+: (\w+)", brief).group(1)
with open(os.path.join(os.environ["QT_DIR"], name + ".brief"), "w", encoding="utf-8") as f:
    f.write(brief)
print(json.dumps({"verdict": "accept", "summary": "Fine.", "findings": [],
                  "quality": {"F3": "no: a.py:3", "C4": "yes"}}))
'''


def force(fn, p, _):
    os.chmod(p, 0o700)
    fn(p)


def wait(cond, what):
    end = time.time() + 60
    while time.time() < end:
        if cond():
            return
        time.sleep(0.2)
    raise AssertionError("timed out: " + what + "; " + str([x["message"] for x in e.state()["events"][:10]]))


ENG = os.path.join(WORK, "engine")
repo, AD = os.path.join(ENG, "repo"), os.path.join(WORK, "scratch")
if os.path.exists(ENG):
    shutil.rmtree(ENG, onexc=force)
os.makedirs(repo)
os.makedirs(AD, exist_ok=True)
os.environ["QT_DIR"] = AD
for name, body in (("impl.py", IMPL), ("reviewer.py", REVIEWER)):
    open(os.path.join(AD, name), "w", encoding="utf-8").write(body)
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# module a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
e.trust(e.cfg.trust_info["sha"])
c = e.cfg.data
impl, rev = [PY, os.path.join(AD, "impl.py")], [PY, os.path.join(AD, "reviewer.py")]
c["providers"]["fake-impl"] = {"kind": "text", "cmd": impl, "plan_cmd": impl, "prompt_via": "stdin",
                               "local": False, "max_concurrent": 4}
c["providers"]["fake-review"] = {"kind": "agent", "cmd": rev, "plan_cmd": rev, "prompt_via": "stdin",
                                 "local": False, "max_concurrent": 4}
t = {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
     "tiers": {x: {"provider": "fake-impl", "model": f"m-{x}"} for x in ("cheap", "mid", "top")}}
c["task_types"] = {"bugfix": t, "feature": dict(t), "debugging": dict(t, brief=C.DEBUGGING_BRIEF)}
c["review"] = {"enabled": True, "provider": "fake-review", "model": "rev", "max_rounds_per_tier": 2}
c["batch"]["auto"] = False
e.cfg.update(c)

fix = e.create_item("fix", task_type="bugfix", files=["fix.py"], pass_mark="done, with docs")
feat = e.create_item("feature", task_type="feature", files=["feature.py"], pass_mark="done, with docs")
dbg = e.create_item("debug", task_type="debugging", files=["debug.py"], pass_mark="cause named, with docs")
wait(lambda: e.store.get("work_items", fix)["status"] == "ready"
     and e.store.get("work_items", feat)["status"] == "ready"
     and e.store.get("work_items", dbg)["status"] == "ready", "all three items are ready")
fix_row, feat_row = e.store.get("work_items", fix), e.store.get("work_items", feat)
assert fix_row["status"] == "ready" and json.loads(fix_row["quality"])["answers"] == {"F3": "no: a.py:3"}, dict(fix_row)
assert feat_row["quality"] == "", dict(feat_row)
fix_brief = open(os.path.join(AD, "fix.brief"), encoding="utf-8").read()
feat_brief = open(os.path.join(AD, "feature.brief"), encoding="utf-8").read()
assert "## Quality questions (trial)" in fix_brief and "- F3: " in fix_brief
assert "## Quality questions" not in feat_brief
# A debugging session's prompt carries the debugging brief, and its review asks the fix questions.
dbg_impl = open(os.path.join(AD, "debug.impl"), encoding="utf-8").read()
assert "## How debugging work runs here" in dbg_impl and "CAUSE: not proven" in dbg_impl
assert "- F3: " in open(os.path.join(AD, "debug.brief"), encoding="utf-8").read()
e.stop()
print("ok")
