"""A session that changed no file and reports "ALREADY DONE:" is judged by the reviewer before the item becomes
no_changes: accept -> no_changes, send_back -> the next attempt with the findings. With no reviewer to run,
or a report without the marker, the old behaviour stays. Fake implementer and reviewer, no network.
Run: python tests/test_already_done_review.py  (with .venv\\Scripts first on PATH)"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import trackers  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "already-done-review")
PY = sys.executable

# Stand-in implementer: replies ALREADY DONE: (no file) unless the title starts with "plain"; a retry
# (the brief has a "Previous attempt" section) writes a file, so the second round has a change to review.
IMPL = r'''
import re, sys
brief = sys.stdin.read()
title = re.search(r"## Work item #\d+: (.+)", brief).group(1)
if "## Previous attempt" in brief:
    print("=== FILE: a.py ===\n# module a\ndef fixed():\n    return 1\n=== END FILE ===\nDone: fixed")
elif title.startswith("plain"):
    print("I looked at it and found nothing to change.")
else:
    print("ALREADY DONE: a.py:1 has it.\nLeft undone: the second half of the ticket.\nFINDING: b.py is slow (b.py)")
'''

# Stand-in reviewer: keeps the brief it was given; "gated" titles wait for a gate file; sends back an
# ALREADY DONE report unless the title says "pass".
REVIEWER = r'''
import os, re, sys, time
brief = sys.stdin.read()
iid = re.search(r"## Work item #(\d+): (.+)", brief)
open(os.path.join(os.environ["AD_DIR"], "brief-%s.txt" % iid.group(1)), "w", encoding="utf-8").write(brief)
title = iid.group(2)
while "gated" in title and not os.path.exists(os.path.join(os.environ["AD_DIR"], "gate")):
    time.sleep(0.2)
report = brief.split("## The implementer's report", 1)[1]
if "ALREADY DONE:" in report and "pass" not in title:
    print('{"verdict": "send_back", "kind": "bug", "summary": "Half the ticket is left undone.", '
          '"findings": ["1. a.py: the second half of the ticket is not done; do it."]}')
else:
    print('{"verdict": "accept", "summary": "Claim holds.", "findings": []}')
'''


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(cond, what, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out: " + what + "; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:20]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
AD = os.path.join(WORK, "scratch")
os.makedirs(AD)
os.environ["AD_DIR"] = AD
for name, body in (("impl.py", IMPL), ("reviewer.py", REVIEWER)):
    open(os.path.join(AD, name), "w", encoding="utf-8").write(body)
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
for n in ("a", "b"):
    open(os.path.join(repo, f"{n}.py"), "w").write(f"# module {n}\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
e.trust(e.cfg.trust_info["sha"])
c = e.cfg.data
impl = [PY, os.path.join(AD, "impl.py")]
rev = [PY, os.path.join(AD, "reviewer.py")]
c["providers"]["fake-impl"] = {"kind": "text", "cmd": impl, "plan_cmd": impl, "prompt_via": "stdin",
                               "local": False, "max_concurrent": 10}
c["providers"]["fake-review"] = {"kind": "agent", "cmd": rev, "plan_cmd": rev, "prompt_via": "stdin",
                                 "local": False, "max_concurrent": 10}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": "fake-impl", "model": f"m-{t}"} for t in ("cheap", "mid", "top")}}}
c["review"] = {"enabled": True, "provider": "fake-review", "model": "rev", "max_rounds_per_tier": 2}
c["batch"]["auto"] = False
e.cfg.update(c)


def item(title, **kw):
    return e.create_item(title, task_type="t", files=kw.pop("files", ["a.py"]),
                         pass_mark="a.py does the whole ticket", **kw)


def get(i):
    return e.store.get("work_items", i)


def brief_of(i):
    path = os.path.join(AD, f"brief-{i}.txt")
    wait(lambda: os.path.exists(path), f"reviewer brief of #{i}")
    return open(path, encoding="utf-8").read()


def events():
    return [x["message"] for x in e.state()["events"]]


# 1. The claim goes to the reviewer; until it answers, the item is not no_changes. Accept -> no_changes.
gated = item("gated pass claim")
tdir = os.path.join(e.cfg.dir, "tickets")
os.makedirs(tdir, exist_ok=True)
tpath = trackers.ticket_path(e.cfg.dir, "RFT-500")
open(tpath, "w", encoding="utf-8").write("# RFT-500\nDo both halves.\n")
e.store.kv_set(f"tickets:{gated}", json.dumps([{"key": "RFT-500"}]))
wait(lambda: get(gated)["status"] == "review", "claim waiting for review")
assert get(gated)["status"] != "no_changes"
wait(lambda: os.path.exists(os.path.join(AD, f"brief-{gated}.txt")), "reviewer started")
assert get(gated)["status"] == "review", get(gated)["status"]
open(os.path.join(AD, "gate"), "w").write("go")
wait(lambda: get(gated)["status"] == "no_changes", "accepted claim becomes no_changes")
assert get(gated)["notes"].startswith("Already done: ") and "ALREADY DONE: a.py:1" in get(gated)["notes"], get(gated)["notes"]

# 2. The brief: report, pass mark, ticket path, claim check instruction, no diff section.
b = brief_of(gated)
assert "ALREADY DONE: a.py:1 has it." in b and "Left undone: the second half of the ticket." in b, b[-1500:]
assert "a.py does the whole ticket" in b and tpath in b, b[-1500:]
assert "left undone" in b.split("## The implementer's report")[0] and "## Diff" not in b
print("reviewer brief:", len(b), "chars")

# 3. FINDING lines of the implementer still open after the pass.
f = [x for x in e.open_findings() if x["item"] == gated]
assert [(x["kind"], x["text"]) for x in f] == [("FINDING", "b.py is slow (b.py)")], f

# 4. A rejected claim goes back like any send-back: the next attempt, round 2, with the findings.
bad = item("claim two halves")
wait(lambda: e.store.query("SELECT id FROM work_items WHERE parent_id=?", (bad,)), "send-back creates the next attempt")
nxt = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (bad,))[0]
assert get(bad)["status"] in ("sent_back", "retried"), get(bad)["status"]
assert nxt["round"] == 2 and nxt["tier"] == "cheap", dict(nxt)
assert "the second half of the ticket is not done" in nxt["description"], nxt["description"]
assert "second half of the ticket is not done" in (get(bad)["review"] or ""), get(bad)["review"]
wait(lambda: get(nxt["id"])["status"] in ("ready", "review"), "the retry finishes")

# 5. No reviewer (review off): today's behaviour, with a log line saying why.
c["review"]["enabled"] = False
e.cfg.update(c)
solo = item("no reviewer claim", files=["b.py"])
wait(lambda: get(solo)["status"] == "no_changes", "no_changes without a reviewer")
assert any(f"#{solo}" in m and "no review" in m for m in events()), events()[:10]
c["review"]["enabled"] = True
e.cfg.update(c)

# 6. A no-change report without the marker still fails as before.
plain = item("plain no marker", files=["c.py"])
wait(lambda: get(plain)["status"] in ("failed", "retried") or e.store.query(
    "SELECT id FROM work_items WHERE parent_id=?", (plain,)), "a report without the marker fails")
assert get(plain)["status"] != "no_changes" and "without changing any file" in (get(plain)["notes"] or ""), get(plain)["notes"]
assert not os.path.exists(os.path.join(AD, f"brief-{plain}.txt"))

# 7. The implementer's worktree is gone when the reviewer starts: the review still runs, in the checkout,
# and the claim is judged (not silently accepted); the reviewer's session records no worktree.
real_schedule = e.schedule_reviews
e.schedule_reviews = lambda: None              # hold reviews while the worktree is removed
gone = item("pass worktree gone", files=["d.py"])
wait(lambda: get(gone)["status"] == "review", "gone: claim waiting for review")
wt = e.store.get("sessions", get(gone)["session_id"])["worktree"]
run("git", "worktree", "remove", "--force", wt)
assert not os.path.isdir(wt)
e.schedule_reviews = real_schedule
wait(lambda: get(gone)["status"] == "no_changes", "gone: accepted claim becomes no_changes")
assert (get(gone)["review"] or "").startswith("Accepted:"), get(gone)["review"]
assert not any(f"#{gone}" in m and "review failed" in m for m in events()), events()[:10]
# 8. The user's own Accept on a claim in review settles it as no_changes (a batch must not merge an item with
# no diff); send_back and rereview work for a claim too.
e.schedule_reviews = lambda: None              # the item stays in review: the user acts first
mine = item("claim accepted by the user", files=["e.py"])
wait(lambda: get(mine)["status"] == "review", "user accept: claim waiting for review")
e.item_action(mine, "accept")
assert get(mine)["status"] == "no_changes", get(mine)["status"]
assert any(f"#{mine}" in m and "accepted by you" in m for m in events()), events()[:10]
again = item("claim sent back by the user", files=["f.py"])
wait(lambda: get(again)["status"] == "review", "user send_back: claim waiting for review")
e.item_action(again, "send_back", "1. do the other half")
assert get(again)["status"] == "sent_back", get(again)["status"]
nxt = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (again,))
assert nxt and "do the other half" in nxt[0]["description"], nxt
redo = item("claim rereviewed", files=["g.py"])
wait(lambda: get(redo)["status"] == "review", "rereview: claim waiting for review")
e.store.update("work_items", redo, review="Sent back once")
e.item_action(redo, "rereview")
assert get(redo)["status"] == "review" and get(redo)["review"] == "", dict(get(redo))
e.schedule_reviews = real_schedule

# 9. The worktree is gone and the reviewer cannot start (the guard raises): the checkout is not left with the
# brief file, the review is released, and after one more try the claim waits for the user (never settled unjudged).
real_guard = e._guard_session


def boom(sid, role, *a, **k):
    if role == "reviewer":
        raise RuntimeError("guard broke")
    return real_guard(sid, role, *a, **k)


e._guard_session = boom
e.schedule_reviews = lambda: None
guarded = item("pass guard raises", files=["h.py"])
wait(lambda: get(guarded)["status"] == "review", "guard: claim waiting for review")
wt = e.store.get("sessions", get(guarded)["session_id"])["worktree"]
run("git", "worktree", "remove", "--force", wt)
e.schedule_reviews = real_schedule
wait(lambda: (get(guarded)["review"] or "").startswith("The review failed:"), "guard: the claim waits for you")
assert get(guarded)["status"] == "review", get(guarded)["status"]
wait(lambda: guarded not in e.reviewing, "guard: the review is released")
assert not os.path.exists(os.path.join(repo, ".aos-task.md")), "the brief file was left in the checkout"
e._guard_session = real_guard

# 10. A review that fails before its own try block (no implementer session) still releases the item.
orphan = e.create_item("orphan review", task_type="t", files=["z.py"], status="proposed")
e.reviewing.add(orphan)
try:
    e._review(get(orphan), 0)
except Exception:
    pass
assert orphan not in e.reviewing, "the review was left marked as running"
print("ok: already-done claims are reviewed")
