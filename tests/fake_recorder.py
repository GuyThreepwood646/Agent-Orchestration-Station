"""Stand-in agent CLI that records every call (its arguments and the brief on stdin) as call-<n>.json in
the folder named by AOS_TEST_CALLS, then answers by the kind of brief:
  plan       a goal with "ask first" asks a question; each plan has session id p<n>
  consult    asks the user, keeping the conversation it resumed (c<n> when fresh)
  close      a chapter summary, a note and a lesson; curate: one archive file; read-back: names #999
  records    any reply to a request listing accepted work folds one fact per item into the knowledge
             file it names; "propose me" proposes a rule
  trim       the rules over their budget first, then, told so, one line; a rules review: two proposals
  chat       a reply, with session id t<n> so the next message can resume it; a resumed "cap me"
             stops at the turn cap; resuming the conversation "gone" fails as not found; "slow stream"
             writes its reply in pieces a second apart
  implement  appends a line to each claimed file
  report     a one-finding report
  review     accepts
With the file named by AOS_TEST_APIFAIL present, a close-out and a read-back fail as an API error.
Plans and chats print a Claude Code style result line with a session id."""
import json
import os
import re
import sys

out = os.environ["AOS_TEST_CALLS"]
brief = sys.stdin.read()
n = len([f for f in os.listdir(out) if f.startswith("call-")]) + 1
with open(os.path.join(out, f"call-{n}.json"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "brief": brief, "cwd": os.getcwd()}, f)


# Records: a request that lists accepted work to fold in gets one fact per item in the knowledge file it
# names; "propose me" in the request proposes a rule.
extra = {}
m = re.search(r"add to (\S+?records[\\/](knowledge[\\/]\S+?\.md))", brief)
if "## Accepted work to fold" in brief and m:
    ids = re.findall(r"^- #(\d+) ", brief.split("## Accepted work to fold", 1)[1], re.M)
    extra["records"] = [{"file": m.group(2).replace("\\", "/"), "op": "append",
                         "text": "".join(f"- item {i} is done (evidence: #{i})\n" for i in ids)}]
if "propose me" in brief:
    extra["proposals"] = [{"text": "- Always run the linter.", "why": "it caught two faults"}]


def result(obj, conv):
    if isinstance(obj, dict):
        obj = {**extra, **obj}
    print(json.dumps({"type": "result", "result": json.dumps(obj), "session_id": conv}))


resume = sys.argv[sys.argv.index("--resume") + 1] if "--resume" in sys.argv else ""
if resume == "gone":
    print(f"No conversation found with session ID: {resume}")
    sys.exit(1)
if os.path.exists(os.environ.get("AOS_TEST_APIFAIL", "-")) and (
        "## This chapter ends" in brief or "You take over as the orchestrator" in brief):
    # An API outage as Claude Code reports it: an error result after its retries, with no tokens.
    print(json.dumps({"type": "result", "subtype": "success", "is_error": True, "terminal_reason": "api_error",
                      "result": "API Error: unable to reach the API", "session_id": resume,
                      "usage": {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0,
                                "cache_read_input_tokens": 0}}))
    sys.exit(1)
if "## This chapter ends" in brief:
    result({"summary": "Chapter summary.", "notes": ["Watch the flaky test."],
            "records": extra.get("records", []) + [{"file": "LESSONS.md", "op": "append",
                                                   "text": "- 2026-12-11: lesson (review 2027-01-11)"}]}, resume)
elif "## Fold one change into the project's rules" in brief:
    result({"rules": "# Rules\n\n- All in one line." if "Your last version had" in brief else "x" * 9000,
            "note": "merged everything"}, resume or f"m{n}")
elif "## Check the project's rules against AOS" in brief:
    result({"summary": "One rule is covered.", "proposals": [
        {"old": "- Rule 1: keep it small.", "text": "", "why": "AOS covers this: the implementer rules"},
        {"old": "- Rule 2: keep it small.", "text": "- Rule 2: small.", "why": "Duplicate: of rule 3"}]}, resume or f"v{n}")
elif "## Curate the project records" in brief:
    result({"records": [{"file": "archive/old.md", "op": "write", "text": "# Old\nclosed"}], "summary": "tidied"},
           resume or f"k{n}")
elif "You take over as the orchestrator" in brief:
    result({"rules_at_risk": ["no emoji"], "state": "Quiet. #999 is next.", "first_actions": ["a", "b", "c"],
            "items": [999]}, f"r{n}")
elif "## Their latest message" in brief:
    if "slow stream" in brief.split("## Their latest message", 1)[1]:
        # The reply arrives in pieces, as Claude Code's partial messages, a second apart.
        import time
        ev = lambda e: print(json.dumps({"type": "stream_event", "event": e, "session_id": f"t{n}"}), flush=True)
        ev({"type": "message_start"})
        for piece in ['{"reply": "First ', 'half, ', 'then the rest.", "actions": []}']:
            ev({"type": "content_block_delta", "delta": {"type": "text_delta", "text": piece}})
            time.sleep(1)
        result({"reply": "First half, then the rest.", "actions": []}, f"t{n}")
    elif resume and "cap me" in brief.split("## Their latest message", 1)[1]:
        print(json.dumps({"type": "result", "subtype": "error_max_turns", "is_error": True, "session_id": resume}))
    else:
        result({"reply": f"Reply {n}.", "actions": []}, f"t{n}")
elif "## Situation" in brief:
    result({"action": "ask_user", "reason": "the user decides"}, resume or f"c{n}")
elif "## Your questions are answered" in brief:
    result({"work_items": [{"title": "second part", "description": "d", "task_type": "t", "files": ["b.py"]}],
            "questions": []}, resume)
elif "## Goal" in brief:
    first = "ask first" in brief
    far = "far away" in brief.rsplit("## Goal", 1)[1]
    result({"work_items": [{"title": "far part" if far else "first part", "description": "d",
                            "task_type": "r" if far else "t", "files": ["zz/q.py"] if far else ["a.py"]}],
            "questions": ["A or B?"] if first else []}, f"p{n}")
elif "## Where to look" in brief:
    print("Meets the pass mark.\n1. a.py:1 \"# module a\"")
elif "## Diff" in brief:
    print(json.dumps({"verdict": "accept", "summary": "Fine.", "findings": []}))
else:
    files = re.findall(r"^- (\S+)$", brief.split("## Files you are cleared to change", 1)[1].split("## Keep off", 1)[0], re.M)
    for p in files:
        with open(p, "a", encoding="utf-8") as f:
            f.write("# changed\n")
    print("Done.")
