"""Review step, send-backs, tier escalation, targeted checks and the routing log, with fake agents."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import REVIEW_DIFF_CAP, Engine, review_diff  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "review-test")
PY = sys.executable

# The review diff is capped at 8,000 characters. Above the cap the claimed file comes first and the note
# tells the reviewer to read the rest with git diff in the worktree.
assert REVIEW_DIFF_CAP == 8000, REVIEW_DIFF_CAP
hunk = lambda p, n: f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n@@ -1 +1 @@\n" + "+x\n" * n
capped = review_diff(hunk("src/a.py", 1500) + hunk("src/b.py", 1500), ["src/a.py"], base="abc123")
assert "diff --git a/src/a.py" in capped and "- src/b.py" in capped and "git diff abc123..HEAD" in capped, capped[-400:]
assert len(capped) < 8000 + 600, len(capped)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(e, cond, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.5)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
for n in ("a", "b", "c"):
    open(os.path.join(repo, f"{n}.py"), "w").write(f"# module {n}\n")
os.makedirs(os.path.join(repo, ".aos"))
open(os.path.join(repo, ".aos", "TRAINING.md"), "w").write(
    "# Test training\n\n## 7. Briefs\nBACKGROUND-MARKER: run python only.\n\n## 8. Tests\nnone\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
e.trust(e.cfg.trust_info["sha"])          # git tracks .aos/TRAINING.md here, so AOS asks once
c = e.cfg.data
agent = [PY, os.path.join(HERE, "fake_agent.py"), "1"]
for t in ("cheap", "mid", "top"):
    c["providers"][f"fake-{t}"] = {"kind": "text", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin",
                                   "local": False, "max_concurrent": 10}
c["providers"]["fake-review"] = {"kind": "agent", "cmd": [PY, os.path.join(HERE, "fake_reviewer.py")],
                                 "plan_cmd": [PY, os.path.join(HERE, "fake_reviewer.py")],
                                 "prompt_via": "stdin", "local": False, "max_concurrent": 10}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": f"fake-{t}", "model": f"m-{t}"} for t in ("cheap", "mid", "top")}}}
c["review"] = {"enabled": True, "provider": "fake-review", "model": "rev", "max_rounds_per_tier": 2}
c["providers"]["fake-orch"] = {"kind": "agent", "cmd": [PY, os.path.join(HERE, "fake_orchestrator.py")],
                               "plan_cmd": [PY, os.path.join(HERE, "fake_orchestrator.py")],
                               "prompt_via": "stdin", "local": False, "max_concurrent": 10}
c["orchestrator"] = {"provider": "fake-orch", "model": "orch"}
# consults and chat run on the orchestrator (the fake)
c["batch"]["auto"] = False
c["test_command"] = f'"{PY}" -c "pass"'
c["allowed_test_prefixes"] = ["python"]
c["routing_log"] = os.path.join(WORK, "routing.log")
e.cfg.update(c)

good = e.create_item("add fa", task_type="t", files=["a.py"], pass_mark="fa exists")
fixed = e.create_item("bad then fixed fb", task_type="t", files=["b.py"])
always = e.create_item("bad always fc", task_type="t", files=["c.py"])

# 1. A clean item passes review.
wait(e, lambda: e.store.get("work_items", good)["status"] == "ready")
assert "Accepted" in e.store.get("work_items", good)["review"]
brief_log = open(e.store.get("sessions", e.store.get("work_items", good)["session_id"])["log_path"]).read()

# 2. A bad item is sent back; the next attempt is a new item on the same tier, round 2, from its branch.
wait(e, lambda: e.store.query("SELECT id FROM work_items WHERE parent_id=?", (fixed,)))
nxt = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (fixed,))[0]
assert nxt["tier"] == "cheap" and nxt["round"] == 2 and nxt["start_from"], nxt
wait(e, lambda: e.store.get("work_items", nxt["id"])["status"] == "ready")

# 2b. Round 2's review is of what changed since round 1 was reviewed, and shows round 1's findings.
prev_head = e.store.kv_get(f"reviewed_head:{fixed}")
nxt_row = e.store.get("work_items", nxt["id"])
wt2 = e.store.get("sessions", nxt_row["session_id"])["worktree"]
since = e._since_last_review(nxt_row, wt2)
earlier = e._earlier_findings(nxt_row)
assert prev_head and since and since[0] == prev_head, (prev_head, since)
assert f"Attempt #{fixed}" in earlier and e.store.get("work_items", fixed)["review"][:40] in earlier, earlier
# A recorded commit that is not an ancestor of this attempt (another item's branch) gives no since-diff.
other_sha = subprocess.run(["git", "rev-parse", "agent/1-s1-add-fa"], cwd=repo, capture_output=True, text=True).stdout.strip()
e.store.kv_set(f"reviewed_head:{fixed}", other_sha)
assert e._since_last_review(nxt_row, wt2) is None
e.store.kv_set(f"reviewed_head:{fixed}", prev_head)

# 3. Always bad: cheap x2, mid x2, top x2, then left for the user.
def chain(i):
    out = []
    while i:
        it = e.store.get("work_items", i)
        out.append(it)
        kids = e.store.query("SELECT id FROM work_items WHERE parent_id=?", (i,))
        i = kids[0]["id"] if kids else None
    return out

wait(e, lambda: len(chain(always)) == 6 and chain(always)[-1]["status"] == "needs_input", timeout=240)
time.sleep(2)
ch = chain(always)
print("ladder:", [(i["tier"], i["round"]) for i in ch])
assert [(i["tier"], i["round"]) for i in ch] == [("cheap", 1), ("cheap", 2), ("mid", 1), ("mid", 2), ("top", 1), ("top", 2)]
assert ch[2]["tier_reason"] == "escalate after 2 rounds"
# The ladder used up, the orchestrator was consulted and asked the user.
assert len(ch) == 6 and "Drop it or keep trying?" in ch[-1]["review"], ch[-1]
assert any(n["kind"] == "item_question" and n["item"] == ch[-1]["id"] for n in e.needs_you())
esc = e.store.query("SELECT * FROM escalations WHERE root_id=? ORDER BY id", (always,))
assert [(x["from_tier"], x["to_tier"]) for x in esc] == [("cheap", "mid"), ("mid", "top")], esc
assert esc[0]["from_model"] == "m-cheap" and esc[1]["to_model"] == "m-top" and esc[0]["attempts"] == 2
assert e.store.query("SELECT action FROM consults WHERE root_id=?", (always,))[0]["action"] == "ask_user"

# 4. Targeted check failing sends back without a review; a disallowed command is not run.
bad_test = e.create_item("add fx", task_type="t", files=["a2.py"], tests='python -c "raise SystemExit(3)"')
evil = e.create_item("add fy", task_type="t", files=["a3.py"], tests="python -c 1 & del a.py")
other = e.create_item("add fz", task_type="t", files=["a4.py"], tests="cmd /c del a.py")
wait(e, lambda: e.store.query("SELECT id FROM work_items WHERE parent_id=?", (bad_test,)))
assert "targeted check" in e.store.get("work_items", bad_test)["review"]
wait(e, lambda: e.store.get("work_items", evil)["status"] in ("ready", "review"))
s = e.store.get("sessions", e.store.get("work_items", evil)["session_id"])
assert "exit 0" in s["tests_output"], s["tests_output"]       # ran python, with '& del a.py' as plain arguments
assert os.path.exists(os.path.join(s["worktree"], "a.py"))
wait(e, lambda: e.store.get("work_items", other)["status"] in ("ready", "review"))
s = e.store.get("sessions", e.store.get("work_items", other)["session_id"])
assert "not run" in s["tests_output"] and os.path.exists(os.path.join(s["worktree"], "a.py")), s["tests_output"]

# 4b. A failing pre_review_checks command sends the item back through the engine: its findings name the command and
# no reviewer session is started for it. A check that cannot run (a missing program) is a note, never a send-back.
c["pre_review_checks"] = [f'"{PY}" -c "raise SystemExit(3)"']
e.cfg.update(c)
pre_bad = e.create_item("add fp", task_type="t", files=["p.py"])
wait(e, lambda: e.store.get("work_items", pre_bad)["status"] == "sent_back")
c["pre_review_checks"] = []                  # the next attempt runs clean, so the chain stops here
e.cfg.update(c)
assert "raise SystemExit(3)" in e.store.get("work_items", pre_bad)["review"], e.store.get("work_items", pre_bad)["review"]
assert not e.store.query("SELECT id FROM sessions WHERE role='reviewer' AND work_item_id=?", (pre_bad,))
wait(e, lambda: e.store.query("SELECT id FROM work_items WHERE parent_id=?", (pre_bad,)))   # made just after the status
pre_child = e.store.query("SELECT id FROM work_items WHERE parent_id=?", (pre_bad,))[0]["id"]
wait(e, lambda: e.store.get("work_items", pre_child)["status"] == "ready")
e.item_action(pre_child, "cancel")
c["allowed_test_prefixes"] = ["python", "no-such-check-aos"]
c["pre_review_checks"] = ["no-such-check-aos --x"]
e.cfg.update(c)
ps = e.store.get("sessions", e.store.get("work_items", evil)["session_id"])
st, note = e._run_pre_review_checks(e.store.get("work_items", evil), ps)
assert st == "pass" and "could not run" in note, (st, note)
c["pre_review_checks"] = []
c["allowed_test_prefixes"] = ["python"]
e.cfg.update(c)

# 5. Briefs carry the skill-standard fields and the training background; the routing log has rows.
brief = e._implementer_brief(e.store.get("work_items", good), "agent/x", "m-cheap", "cheap", "default",
                             None, {}, c["providers"]["fake-cheap"])
for part in ("BACKGROUND-MARKER", "## Pass mark", "fa exists", "## Keep off", "## Report"):
    assert part in brief, part
assert "m-cheap" not in brief and "cheap tier" not in brief      # no model or tier in the item text
rows = open(c["routing_log"]).read().splitlines()
assert any("| fake-cheap:m-cheap |" in r for r in rows) and any("escalate after 2 rounds" in r for r in rows)
assert any("review before merge" in r for r in rows)
print("routing rows:", len(rows))

# 5b. A reviewer that keeps sending back an attempt that changed nothing stops after one round.
up = e.create_item("unproven fd", task_type="t", files=["d.py"])
wait(e, lambda: e.store.query("SELECT id FROM work_items WHERE parent_id=?", (up,)))
up2 = e.store.query("SELECT id FROM work_items WHERE parent_id=?", (up,))[0]["id"]
# The orchestrator settles it: the objection is only "unproven", so it accepts.
wait(e, lambda: e.store.get("work_items", up2)["status"] == "ready")
assert "Accepted by the orchestrator" in e.store.get("work_items", up2)["review"]
assert not e.store.query("SELECT id FROM work_items WHERE parent_id=?", (up2,))
e.item_action(up2, "cancel")
# A question the orchestrator can answer never reaches you.
ak = e.create_item("ask fe", task_type="t", files=["e.py"])
wait(e, lambda: e.store.get("work_items", ak)["status"] in ("ready", "review") and e.store.get("work_items", ak)["chat"] != "[]")
chat_ = json.loads(e.store.get("work_items", ak)["chat"])
assert [m["who"] for m in chat_] == ["agent", "orchestrator"] and chat_[1]["text"] == "Return 1.", chat_
assert "The orchestrator answered: Return 1." in e.store.get("work_items", ak)["description"]
e.item_action(ak, "cancel")
rep = e.reports()
row = next(r for r in rep["summary"] if r["task_type"] == "t")
assert row["escalated"] >= 1 and row["retried"] >= 2 and len(rep["escalations"]) >= 2 and len(rep["consults"]) >= 2

# 6. A merge clears the branches of the attempts it grew from.
for i in e.store.query("SELECT id FROM work_items WHERE status='ready'"):
    pass
bid = e.run_batch()
wait(e, lambda: e.store.get("batches", bid)["status"] != "running")
assert e.store.get("work_items", nxt["id"])["status"] == "merged"
branches = subprocess.run(["git", "branch", "--list", "agent/*"], cwd=repo, capture_output=True, text=True).stdout
first = e.store.get("sessions", e.store.get("work_items", fixed)["session_id"])["branch"]
assert first not in branches, branches

# 7. Metrics: a session's cost is spread over the hours it ran; groups, kinds, tuning and reviewers fill in.
import time as _t
now = (int(_t.time() // 3600)) * 3600 + 1800              # half past this hour
e.store.insert("sessions", role="implementer", work_item_id=good, provider="fake-cheap", model="m-cheap",
               status="done", started=now - 3600, ended=now, tok_in=1000, tok_cache_read=3000, tok_cache_write=0,
               tok_out=200, cost_usd=2.0)
e.store.insert("sessions", role="orchestrator", provider="fake-orch", model="o", status="done", started=now - 60,
               ended=now - 60, tok_in=10, tok_cache_read=0, tok_cache_write=0, tok_out=10, cost_usd=None)
m = e.metrics(24, now=now)
assert len(m["buckets"]) == 24 and m["groups"][0] == "Planning"
last, prev = m["buckets"][-1], m["buckets"][-2]
assert abs(last["cost"]["Implementers"] - 1.0) < 0.01 and abs(prev["cost"]["Implementers"] - 1.0) < 0.01, (prev, last)
assert m["totals"]["unpriced"] >= 1 and m["totals"]["cost"] >= 2.0
k = next(x for x in m["kinds"] if x["kind"] == "t")
assert k["group"] == "Implementers" and k["sessions"] >= 1 and k["cache_ratio"] is not None
assert any(r["task_type"] == "t" for r in m["tuning"]), m["tuning"]
assert any(r["merged"] for r in m["tuning"]) and all(0 <= (r["success_rate"] or 0) <= 1 for r in m["tuning"])
assert m["reviewers"] and m["reviewers"][0]["reviews"] >= 1, m["reviewers"]
# 8. Chat with the orchestrator at any time: it sees the state, replies, and its suggestions wait for you.
e.talk("What is going on? Please stop starting new work.")
try:
    e.talk("again")
    raise AssertionError("a second message while it is answering should be refused")
except ValueError:
    pass
wait(e, lambda: not e.talking and e.state()["orch_chat"][-1]["who"] == "orchestrator")
last = e.state()["orch_chat"][-1]
assert last["text"] == "Status read. Items listed: True.", last
assert [a["type"] for a in last["actions"]] == ["pause"] and last["actions"][0]["status"] == "pending", last
assert not e.paused                                        # nothing happens until you press it
e.talk_action(last["ts"], 0, True)
assert e.paused and e.state()["orch_chat"][-1]["actions"][0]["status"] == "done"
e.set_paused(False)
try:
    e.talk_action(last["ts"], 0, True)
    raise AssertionError("a suggestion runs once")
except ValueError:
    pass
print("metrics:", [(r["task_type"], r["tier"], r["model"], r["attempts"], r["merged"]) for r in m["tuning"]])
print("OK")
sys.stdout.flush()
os._exit(0)
