"""Upkeep of RULES.md: the size a proposal would leave, trim and approve (seen before it is written), the
review offered once when AOS's guidance changes, and the phone's replies to both. Fake agents only."""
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
from aos.telegram import Telegram  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "rulekeep")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.1)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo, CALLS = os.path.join(WORK, "repo"), os.path.join(WORK, "calls")
os.makedirs(repo)
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS
subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init"],
               cwd=repo, check=True)
e = Engine(repo)
c = e.cfg.data
fake = [sys.executable, "-X", "utf8", os.path.join(HERE, "fake_recorder.py")]
c["providers"]["rec"] = {"kind": "agent", "cmd": fake, "plan_cmd": fake, "prompt_via": "stdin", "hooks": "",
                         "local": False, "max_concurrent": 10, "resume_args": ["--resume", "{conv}"]}
c["orchestrator"] = {"provider": "rec", "model": "orch"}
c["routing_log"] = ""
c["records"]["budgets"]["rules"] = 8000
e.cfg.update(c)
e.paused = True
rec = e.records
RULES = "# Rules\n\n" + "".join(f"- Rule {i}: keep it small.\n" for i in range(300))
rec.apply([{"file": "RULES.md", "op": "write", "text": RULES}], rules_too=True)


def calls():
    return [json.load(open(os.path.join(CALLS, f), encoding="utf-8"))["brief"]
            for f in sorted(os.listdir(CALLS), key=lambda f: int(f[5:-5]))]


def cards(kind):
    return [n for n in e.needs_you() if n["kind"] == kind]


def reply(n, word):
    """A phone reply to the message a card was sent as."""
    return Telegram._act(None, e, Telegram._msg_meta(None, e, n), word, word)


# 1. A proposal shows the size after it. One that repeats a rule or a waiting proposal is left out; one that
# removes a rule leaves no empty line.
big = "- New rule. " + "word " * 160
props = [{"text": big, "why": "w"}, {"text": big + " "}, {"text": "- Rule 7: keep it small."},
         {"old": "- Rule 9: keep it small.", "text": "", "why": "gone"}, {"old": "not there", "text": "x"}]
e._take_records({"proposals": props}, "talk", [])
over, gone, lost = e.proposals_view()
assert over["over"] and over["size"] == len(rec.rules_after(over)) > 8000 and "over its budget" in over["size_text"], over
assert not gone["over"] and "Rule 8: keep it small.\n- Rule 10" in rec.rules_after(gone)
assert not lost["applies"] and "Approve" not in [b[0] for b in Telegram._buttons(cards("records_proposal")[2])]
assert "- records_proposal: " in e.write_state_view() and "adds: - New rule." in rec.read("STATE.md")

# 2. Trim and approve: a version over the budget is asked for again; the result is shown, not written.
n = cards("records_proposal")[0]
assert [b[1] for b in Telegram._buttons(n)] == ["approve", "trim", "reject"]
assert "before it is written" in reply(n, "trim")
wait(lambda: e.proposals_view()[0]["trim"])
assert len(calls()) == 2 and "Your last version had 9001" in calls()[1] and "New rule." in calls()[0]
assert rec.read("RULES.md") == RULES, "nothing is written before the user has seen it"
n2 = cards("records_proposal")[0]
assert n2["key"] != n["key"] and "+- All in one line." in n2["p"]["trim"]["diff"] and not n2["p"]["trimming"]
said = Telegram._format_rule(n2["p"])
assert "merged everything" in said and "of 8,000" in said and len(said) < 4000, said
# The rules changed since: the trimmed version would undo that, so it is refused.
rec.apply([{"file": "RULES.md", "op": "append", "text": "- Mine."}], rules_too=True)
assert "has changed since" in reply(n2, "write") and "- Mine." in rec.read("RULES.md")
e.trim_proposal(over["id"])
wait(lambda: e.proposals_view()[0]["trim"])
assert "not waiting any more" in reply(n2, "write"), "an old message must not write a version it did not show"
assert reply(cards("records_proposal")[0], "write").startswith("Written")
assert rec.read("RULES.md") == "# Rules\n\n- All in one line.\n"
for p in e.records_proposals():
    e.decide_proposal(p["id"], False)
e._take_records({"proposals": [{"text": "- Another."}]}, "talk", [])
assert e.records_proposals()[0]["id"] > lost["id"], "an id is never used again"
assert reply(cards("records_proposal")[0], "reject") == "Rejected." and not e.records_proposals()

# 3. The review: offered once per change of the guidance, only with rules worth it; declining ends it.
e.rules_review_tick()
assert not cards("rules_review"), "a few lines of rules are not worth a review"
rec.apply([{"file": "RULES.md", "op": "write", "text": RULES}], rules_too=True)
e.rules_review_tick()
assert not cards("rules_review"), "the guidance has not changed since"
e.store.kv_set("rules_guidance_seen", "1.0")
e.rules_review_tick()
assert reply(cards("rules_review")[0], "not now") and not cards("rules_review")
e.rules_review_tick()
assert not cards("rules_review")
e.store.kv_set("rules_guidance_seen", "1.0")
e.rules_review_tick()
assert "reviewing" in reply(cards("rules_review")[0], "review")
wait(lambda: not e.rules_review_offer() and not e._rules_reviewing)
assert [p["text"] for p in e.records_proposals()] == ["", "- Rule 2: small."] and rec.read("RULES.md") == RULES
assert "2 proposal(s)" in e._orch_chat()[-1]["text"], e._orch_chat()[-1]
guide = open(os.path.join(repo, ".aos", "guidance.md"), encoding="utf-8").read()
assert "guidance.md" in calls()[-1] and "revert_generated" in guide and "NOT RUN HERE" in guide and "replaces:" in guide

print("OK rulekeep")
sys.stdout.flush()
os._exit(0)
