"""Nothing that needs you vanishes or is asked twice: an item out of attempts gets a card, a failed review is
run once more and then waits for you (the orchestrator cannot accept it), and Work without me asks the
orchestrator about the same question once.
Run: python tests/test_waits_on_you.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import telegram  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "waits_on_you")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)

# A reviewer that reads its brief and answers with whatever the file next to it holds.
REVIEWER = r'''
import os, sys
sys.stdin.read()
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "verdict.txt")
print(open(p).read() if os.path.exists(p) else "I have no idea.")
'''


def make(name):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    with open(os.path.join(repo, "a.py"), "w") as f:
        f.write("# a\n")
    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"],
                ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"]):
        subprocess.run(["git", *cmd], cwd=repo, check=True, capture_output=True)
    before = set(threading.enumerate())
    e = Engine(repo)
    e.stop()
    for th in set(threading.enumerate()) - before:
        if getattr(th, "_target", None) == e._loop:
            th.join(60)
    e.stopped = False
    rev = os.path.join(repo + "-rev.py")
    with open(rev, "w") as f:
        f.write(REVIEWER)
    c = e.cfg.data
    cmd = [sys.executable, rev]
    c["providers"]["fake"] = {"kind": "agent", "cmd": cmd, "plan_cmd": cmd, "prompt_via": "stdin",
                              "local": False, "max_concurrent": 9}
    f = {"provider": "fake", "model": "m"}
    c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.1, "ram_gb": 0.1, "vram_gb": 0,
                             "tiers": {"cheap": f, "mid": f, "top": f}}}
    c["review"] = {"enabled": True, "provider": "fake", "model": "rev", "max_rounds_per_tier": 3}
    c["batch"]["auto"] = False
    c["routing_log"] = ""
    e.cfg.update(c)
    return e


def item(e, status="queued", **kw):
    now = time.time()
    return e.store.insert("work_items", title="an item", task_type="t", status=status, files=["a.py"],
                          depends_on=[], created=now, updated=now, priority=1, **kw)


def get(e, i):
    return e.store.get("work_items", i)


def card(e, i):
    return next((n for n in e.needs_you() if n.get("item") == i), None)


def test_a_an_item_with_no_later_attempt_gets_a_card():
    e = make("vanish")
    e.cfg.data["autonomy"]["consult_orchestrator"] = False
    for status, situation in (("sent_back", "exhausted"), ("test_failed", "exhausted"),
                              ("conflict", "exhausted"), ("sent_back", "unclear_pass_mark"),
                              ("sent_back", "scope_creep")):
        i = item(e, status)
        assert card(e, i) is None
        e._consult(get(e, i), situation, "every attempt failed")        # consults off: it comes to you
        assert get(e, i)["status"] == "failed", (status, situation, get(e, i)["status"])
        assert get(e, i)["notes"].startswith("Left for you:") or "Left for you:" in get(e, i)["notes"]
        assert card(e, i)["kind"] == "item_failed"
    # Retry works on it.
    new = e.item_action(i, "requeue")
    assert new and get(e, i)["status"] == "retried" and get(e, new)["status"] in ("queued", "proposed")
    # A consult that answers "ask the user" without a question, or fails, ends the same way.
    i = item(e, "sent_back")
    e._apply_consult(get(e, i), "exhausted", "d", "ask_user", "unsure", {})
    assert get(e, i)["status"] == "failed"
    # With a later attempt, nothing changes; split, drop and retry end as before.
    i = item(e, "sent_back")
    item(e, "queued", parent_id=i)
    e._to_user(get(e, i), "exhausted", "d")
    assert get(e, i)["status"] == "sent_back"
    for action, data in (("drop", {}), ("split", {"items": [{"title": "p", "description": "d"}]})):
        i = item(e, "sent_back")
        e._apply_consult(get(e, i), "exhausted", "d", action, "r", data)
        assert get(e, i)["status"] == "cancelled", (action, get(e, i)["status"])
    i = item(e, "test_failed")
    e._apply_consult(get(e, i), "exhausted", "d", "retry", "r", {"description": "again"})
    assert get(e, i)["status"] == "retried"


def in_review(e, claim=False):
    """An item waiting for review, as a finished implementer session leaves it."""
    i = item(e, "review")
    wt = os.path.join(e.cfg.worktree_root, f"w{i}")
    subprocess.run(["git", "worktree", "add", "-q", "-b", f"agent/w{i}", wt, "main"], cwd=e.repo, check=True)
    if not claim:
        with open(os.path.join(wt, "a.py"), "a") as f:
            f.write("x = 1\n")
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "w"], cwd=wt, check=True)
    base = subprocess.run(["git", "rev-parse", "main"], cwd=e.repo, capture_output=True, text=True).stdout.strip()
    s = e.store.insert("sessions", role="implementer", work_item_id=i, provider="fake", model="m", status="done",
                       worktree=wt, branch=f"agent/w{i}", base_commit=base, touched=[] if claim else ["a.py"],
                       summary="ALREADY DONE: a.py has it." if claim else "Done.", started=time.time())
    e.store.update("work_items", i, session_id=s)
    return i


def review(e, i, verdict=None):
    """Run the review of item i to its end; verdict is what the stand-in reviewer prints."""
    p = os.path.join(os.path.dirname(e.repo), "verdict.txt")
    if os.path.exists(p):
        os.remove(p)
    if verdict:
        with open(p, "w") as f:
            f.write(json.dumps(verdict))
    sid = e.store.insert("sessions", role="reviewer", work_item_id=i, provider="fake", model="rev",
                         status="starting", started=time.time())
    e.reviewing.add(i)
    e._review(get(e, i), sid)


def test_b_a_failed_review_is_run_once_more_then_waits():
    e = make("review")
    for claim in (False, True):
        i = in_review(e, claim)
        review(e, i)
        it = get(e, i)
        assert (it["status"], it["review"]) == ("review", ""), (claim, dict(it))
        assert card(e, i) is None, "it is reviewed again by itself first"
        assert e.store.kv_get(f"review_retry:{i}") == "1", "once per item, surviving a restart"
        review(e, i)
        it = get(e, i)
        assert it["status"] == "review" and it["review"].startswith("The review failed:"), (claim, dict(it))
        assert card(e, i)["kind"] == "review_stuck"
        # Running it again by hand does not run it twice by itself.
        e.item_action(i, "rereview")
        review(e, i)
        assert get(e, i)["review"].startswith("The review failed:")
        # A verdict after all is taken as usual.
        e.item_action(i, "rereview")
        review(e, i, {"verdict": "accept", "summary": "fine"})
        assert get(e, i)["status"] == ("no_changes" if claim else "ready"), get(e, i)["status"]
    # A review that cannot even start is a failed one too.
    i = in_review(e, True)
    e._spawn = lambda *a, **k: (_ for _ in ()).throw(OSError("no such program"))
    review(e, i)
    review(e, i)
    assert get(e, i)["status"] == "review" and "no such program" in get(e, i)["review"], dict(get(e, i))
    del e._spawn
    # One you stopped is not run again.
    i = in_review(e)
    real = e._spawn

    def stopped(sid, *a, **k):
        e.killed.add(sid)
        return real(sid, *a, **k)

    e._spawn = stopped
    review(e, i)
    assert get(e, i)["review"] == "Review stopped." and not e.store.kv_get(f"review_retry:{i}")


def away(e):
    """Run Work without me once, catching the consults it asks for instead of running them."""
    asked = []
    e._consult = lambda item, situation, detail: asked.append((item["id"], situation))
    e.away = True
    e.autopilot()
    del e._consult
    return asked


def test_c_work_without_me_cannot_accept_a_failed_review():
    e = make("away_review")
    i = item(e, "review", review="The review failed: boom.")
    assert away(e) == [(i, "review_failed")]
    assert away(e) == [], "asked once"
    e._apply_consult(get(e, i), "review_failed", "d", "accept", "looks fine", {})
    assert get(e, i)["status"] == "review", "nothing but you may accept unseen work"
    e._apply_consult(get(e, i), "review_failed", "d", "ask_user", "", {"question": "Accept it?"})
    assert get(e, i)["status"] == "review" and card(e, i)["kind"] == "review_stuck", dict(get(e, i))
    e._apply_consult(get(e, i), "review_failed", "d", "rereview", "network", {})
    assert (get(e, i)["status"], get(e, i)["review"]) == ("review", "")
    e.store.update("work_items", i, review="The review failed: boom again.")
    assert away(e) == [], "at most once more"
    e._apply_consult(get(e, i), "review_failed", "d", "rereview", "network", {})
    assert get(e, i)["review"] == "The review failed: boom again.", "no endless reviews"
    e.store.update("work_items", i, status="cancelled")
    j = item(e, "review", review="Review stopped.")
    assert away(e) == [] and card(e, j), "a review you stopped stays yours"


def test_d_the_same_question_is_asked_once():
    e = make("away_twice")
    q = item(e, "needs_input", review="Red or blue?")
    r = item(e, "review", review="Sent back again, but nothing changed. Reviewer: no.")
    assert sorted(away(e)) == [(q, "question"), (r, "stuck_review")]
    for i in (q, r):
        e._to_user(get(e, i), "question" if i == q else "stuck_review", "d", "capped")    # writes the item
    assert away(e) == [], "written again is not asked again"
    e.store.update("work_items", q, review="Square or round?")
    assert away(e) == [(q, "question")], "a new question is handled"
    e.store.update("work_items", r, review="Sent back again, but nothing changed. Reviewer: a new reason.")
    assert away(e) == [(r, "stuck_review")]
    # The orchestrator's own question is for you.
    e._apply_consult(get(e, q), "question", "d", "ask_user", "", {"question": "Which do you want?"})
    assert get(e, q)["review"] == "Which do you want?" and away(e) == []


def test_e_telegram_offers_act_and_decline():
    labels = telegram.Telegram._buttons({"kind": "review_stuck"})
    assert [b[1] for b in labels] == ["accept", "send back", "review again"], labels
    e = make("tg")
    i = item(e, "review", review="The review failed: boom.")
    said = telegram.Telegram._act(None, e, {"kind": "review_stuck", "item": i}, "review again", "review again")
    assert get(e, i)["review"] == "" and "again" in said, said


if __name__ == "__main__":
    for name, fn in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
        fn()
        print("OK", name)
    sys.stdout.flush()
    os._exit(0)
