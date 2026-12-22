"""Retries that resume the session's own conversation: a send-back on the same tier carries on in the
same conversation and worktree with only the findings sent, a move up a tier and a conversation over
the size limit start fresh, the setting turns it off, and the branch a resumed attempt shares stays.
Also checks the worker rules on errors and questions. Fake agents only."""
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
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "resume-retry")
CALLS = os.path.join(WORK, "calls")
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


def calls():
    out = []
    for f in sorted(os.listdir(CALLS), key=lambda x: int(x[5:-5])):
        out.append(json.load(open(os.path.join(CALLS, f), encoding="utf-8")))
    return out


def chain(e, i):
    out = []
    while i:
        it = e.store.get("work_items", i)
        out.append(it)
        kids = e.store.query("SELECT id FROM work_items WHERE parent_id=?", (i,))
        i = kids[0]["id"] if kids else None
    return out


def session_call(e, item):
    """The recorded CLI call of an item's session (matched by its worktree and brief)."""
    s = e.store.get("sessions", item["session_id"])
    mine = [c for c in calls() if os.path.normcase(c["cwd"]) == os.path.normcase(s["worktree"] or c["cwd"])
            and f"#{item['id']}:" in c["brief"]]
    return mine[-1]


# 0. The worker rules: errors are the session's to work through; a question comes back to it.
rules = providers.IMPLEMENTER_RULES
assert "Errors are yours to work through" in rules and "An error is not such a decision" in rules
assert "A fresh session continues" not in rules and "the answer comes back to you here" in rules
assert "Approaches you tried that did not work" in rules
assert providers.last_context('{"type":"assistant","message":{"usage":{"input_tokens":5,'
                              '"cache_read_input_tokens":100,"cache_creation_input_tokens":20}}}\n') == 125
assert providers.last_context("no usage here") == 0

if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# module a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
c = e.cfg.data
agent = [PY, os.path.join(HERE, "fake_resumer.py")]
for t in ("cheap", "mid", "top"):
    c["providers"][f"fake-{t}"] = {"kind": "agent", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin",
                                   "local": False, "max_concurrent": 10, "resume_args": ["--resume", "{conv}"]}
c["providers"]["fake-review"] = {"kind": "agent", "cmd": [PY, os.path.join(HERE, "fake_reviewer.py")],
                                 "plan_cmd": [PY, os.path.join(HERE, "fake_reviewer.py")],
                                 "prompt_via": "stdin", "local": False, "max_concurrent": 10}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": f"fake-{t}", "model": f"m-{t}"} for t in ("cheap", "mid", "top")}}}
c["review"] = {"enabled": True, "provider": "fake-review", "model": "rev", "max_rounds_per_tier": 2,
               "resume_retries": True, "resume_limit": 120000}
c["providers"]["fake-orch"] = {"kind": "agent", "cmd": [PY, os.path.join(HERE, "fake_orchestrator.py")],
                                "plan_cmd": [PY, os.path.join(HERE, "fake_orchestrator.py")],
                                "prompt_via": "stdin", "local": False, "max_concurrent": 10}
c["orchestrator"] = {"provider": "fake-orch", "model": "m"}      # the consult on "exhausted" asks this, not a real model
c["batch"]["auto"] = False
c["test_command"] = f'"{PY}" -c "pass"'
c["allowed_test_prefixes"] = ["python"]
e.cfg.update(c)

# 1. Sent back on the same tier: the next attempt resumes the conversation in the same worktree, is
#    sent only the findings, and its fix passes review.
fixed = e.create_item("bad then fixed", task_type="t", files=["bad_then_fixed.py"])
wait(e, lambda: len(chain(e, fixed)) == 2 and chain(e, fixed)[1]["status"] == "ready")
first, second = chain(e, fixed)
s1, s2 = (e.store.get("sessions", i["session_id"]) for i in (first, second))
assert s2["worktree"] and s2["branch"] == s1["branch"], (s1["branch"], s2["branch"])
assert s1["worktree"] is None                       # handed on, not removed
c2 = session_call(e, second)
assert "--resume" in c2["argv"] and c2["argv"][c2["argv"].index("--resume") + 1] == s1["conversation_id"], c2["argv"]
assert os.path.normcase(c2["cwd"]) == os.path.normcase(s2["worktree"])
assert "goes on" in c2["brief"] and f"(it was #{first['id']})" in c2["brief"], c2["brief"]
assert "remove the BAD marker" in c2["brief"] and "## Rules" not in c2["brief"] and len(c2["brief"]) < 2500
# start_from is the commit the attempt started from, not the moving branch.
assert len(second["start_from"]) == 40 and second["start_from"] != s2["branch"]
assert "# fixed" in open(os.path.join(s2["worktree"], "bad_then_fixed.py")).read()
assert s2["branch"] in e._branches_in_use()
assert "resumes the conversation" in " ".join(x["message"] for x in e.state()["events"])

# 2. Always bad: each tier's second round resumes; a move up a tier starts fresh.
always = e.create_item("bad always", task_type="t", files=["bad_always.py"])
wait(e, lambda: len(chain(e, always)) == 6 and chain(e, always)[-1]["status"] == "needs_input", timeout=240)
ch = chain(e, always)
assert [(i["tier"], i["round"]) for i in ch] == [("cheap", 1), ("cheap", 2), ("mid", 1), ("mid", 2), ("top", 1), ("top", 2)]
resumed = ["--resume" in session_call(e, i)["argv"] for i in ch]
assert resumed == [False, True, False, True, False, True], resumed
# The fresh session after an escalation gets the last report.
assert "The previous session's report" in ch[2]["description"], ch[2]["description"][-600:]

# 3. A conversation over the size limit starts fresh, and says why.
big = e.create_item("bad big", task_type="t", files=["bad_big.py"])
wait(e, lambda: len(chain(e, big)) >= 2 and chain(e, big)[1]["session_id"])
nxt = chain(e, big)[1]
wait(e, lambda: e.store.get("work_items", nxt["id"])["status"] not in ("queued", "running"))
assert not nxt["resume"] and "--resume" not in session_call(e, e.store.get("work_items", nxt["id"]))["argv"]
assert "500,000 tokens" in " ".join(x["message"] for x in e.state()["events"])

# 4. Turned off: a send-back starts fresh.
c = e.cfg.data
c["review"]["resume_retries"] = False
e.cfg.update(c)
off = e.create_item("bad then fixed off", task_type="t", files=["bad_then_fixed_off.py"])
wait(e, lambda: len(chain(e, off)) >= 2 and chain(e, off)[1]["session_id"])
nid = chain(e, off)[1]["id"]
wait(e, lambda: e.store.get("work_items", nid)["status"] not in ("queued", "running"))
nxt = e.store.get("work_items", nid)
assert "--resume" not in session_call(e, nxt)["argv"]

# 5. A plan's goal and other items are in both briefs, also on a later attempt, with what a merged
#    dependency built.
reviews = os.environ["AOS_TEST_REVIEWS"] = os.path.join(WORK, "reviews.txt")
dep = e.create_item("the dependency", task_type="t", files=["dep.py"], status="proposed")
s = e.store.insert("sessions", role="implementer", work_item_id=dep, provider="fake-cheap", model="m", status="done",
                   touched=["dep.py"], summary="STATUS: complete\nAdded parse_row().", started=time.time())
e.store.update("work_items", dep, status="merged", session_id=s)
plan = {"plan_id": "p1", "plan_goal": "Ship the CSV import"}
e.create_item("the sibling", task_type="t", files=["sib.py"], status="proposed", plan_of=plan)
goal = e.create_item("bad goal item", task_type="t", files=["bad_goal_item.py"], depends_on=[dep], plan_of=plan)
wait(e, lambda: len(chain(e, goal)) >= 2 and chain(e, goal)[1]["session_id"])
e.set_paused(True)
wait(e, lambda: e.store.get("work_items", chain(e, goal)[1]["id"])["status"] != "running")
again = session_call(e, chain(e, goal)[1])["brief"]
review = open(reviews, encoding="utf-8").read()
for text, advice in ((again, providers.SIBLINGS_IMPLEMENTER), (review, providers.SIBLINGS_REVIEWER)):
    assert "Ship the CSV import" in text and "the sibling (proposed)" in text and advice in text, text[-2000:]
assert "## Built before you\n### the dependency\nFiles: dep.py\nAdded parse_row()." in again, again[-2000:]

# 6. Your Retry carries on from the failed attempt's branch and findings; Start clean does not.
e.set_paused(True)
run("git", "branch", "agent/earlier")


def retried(action):
    i = e.create_item(f"by you {action}", task_type="t", files=["a.py"])
    s = e.store.insert("sessions", role="implementer", work_item_id=i, provider="fake-cheap", model="m",
                       status="failed", branch="agent/earlier", started=time.time())
    e.store.update("work_items", i, status="failed", session_id=s, notes="the parser still fails")
    return e.store.get("work_items", e.item_action(i, action))


kept, clean = retried("requeue"), retried("start_clean")
assert kept["start_from"] == "agent/earlier" and "the parser still fails" in kept["description"], kept
assert not clean["start_from"] and "the parser still fails" not in clean["description"], clean

# 7. A group of three asks the plan for a rule; once a plan carried it, it is not asked again.
for n in range(3):
    i = e.create_item(f"untested {n}", task_type="t", files=["a.py"], status="proposed")
    e.store.update("work_items", i, status="retried", review_kind="docs", ended=time.time())
asked = [x for x in e.policy.first_pass(e.store)[1] if x[0] == "rule_proposed:t:docs"]
assert asked == [("rule_proposed:t:docs", 3)], asked
e.store.kv_set(*map(str, asked[0]))
assert "rule_proposed:t:docs" not in dict(e.policy.first_pass(e.store)[1])

# 8. A lane's worktree is shared and switched between items: its retry never resumes, and says why.
c = e.cfg.data
c["review"]["resume_retries"] = True
e.cfg.update(c)
lane = os.path.join(WORK, "_lane-1")
os.makedirs(lane)
li = e.create_item("lane item", task_type="t", files=["a.py"], status="proposed")
ls = e.store.insert("sessions", role="implementer", work_item_id=li, provider="fake-cheap", model="m", status="failed",
                    branch="agent/lane", worktree=lane, conversation_id="conv-lane", touched=["a.py"],
                    started=time.time())
rec, why = e._resume_retry(e.store.get("work_items", li), e.store.get("sessions", ls))
assert rec is None and "a lane's worktree does not keep the branch" in why, (rec, why)
other = e.store.insert("sessions", role="implementer", work_item_id=li, provider="fake-cheap", model="m", status="failed",
                       branch="agent/plain", worktree=os.path.join(WORK, "plain"), conversation_id="conv-p",
                       touched=["a.py"], started=time.time())
os.makedirs(os.path.join(WORK, "plain"))
assert e._resume_retry(e.store.get("work_items", li), e.store.get("sessions", other))[0], "a plain worktree still resumes"

# 9. A guard break is the agent's ("attempt") unless a lane is on another branch, which is AOS's ("infra").
head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
kinds = []
e._failed = lambda item, why, kind, *a, **k: kinds.append(kind)


def guard_kind(name, on, rewrite=False):
    wt = os.path.join(WORK, name)
    run("git", "worktree", "add", "-q", "-b", f"agent/{name}", wt, head)
    if rewrite:                                  # history without the start commit
        subprocess.run(["git", "checkout", "-q", "--orphan", f"agent/{name}-o"], cwd=wt, check=True, capture_output=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"], cwd=wt,
                       check=True, capture_output=True)
    elif on:
        subprocess.run(["git", "checkout", "-q", "-b", f"{on}-{name}"], cwd=wt, check=True, capture_output=True)
    gi = e.create_item(name, task_type="t", files=["a.py"], status="proposed")
    log = os.path.join(WORK, name + ".log")
    open(log, "w").write("")
    r = e.store.insert("sessions", role="implementer", work_item_id=gi, provider="fake-cheap", model="m",
                       status="running", branch=f"agent/{name}" if not rewrite else f"agent/{name}-o", worktree=wt,
                       base_commit=head, log_path=log, started=time.time())
    kinds.clear()
    e._finish_session(r, 0)
    return list(kinds)


assert guard_kind("_lane-g1", "other") == ["infra"]
assert guard_kind("_lane-g2", None, rewrite=True) == ["attempt"]
assert guard_kind("plain-g3", "other") == ["attempt"]

e.stop() if hasattr(e, "stop") else None
print("test_resume_retry: all passed")
