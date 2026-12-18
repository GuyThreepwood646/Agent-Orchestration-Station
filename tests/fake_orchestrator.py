"""Stand-in orchestrator for chat and consults: answers a 1-or-2 question, asks the user when the ladder is used
up, and accepts a stuck review. A plan request gets an empty plan; with AOS_TEST_PLAN=two-member, a workspace plan
request gets one item in each of its first two members, the second depending on the first."""
import json
import os
import re
import sys

brief = sys.stdin.read()
if "## Their latest message" in brief:
    # Chat: answer from the state it was given, and suggest pausing when asked to stop.
    asked = brief.split("## Their latest message", 1)[1]
    seen = "#1 [" in brief.split("### Work items", 1)[1]
    acts = [{"type": "pause"}, {"type": "bogus"}] if "stop" in asked.lower() else []
    print(json.dumps({"reply": f"Status read. Items listed: {seen}.", "actions": acts}))
elif ("## Situation" not in brief and os.environ.get("AOS_TEST_PLAN") == "two-member"
      and len(roles := re.findall(r"^## Member (.+?): ", brief, re.M)) >= 2):
    # One change across two repositories: the second member's item builds on the first's (api.py, client.js).
    a, b = roles[:2]
    item = {"task_type": "t", "independent": True, "independent_reason": "stands alone"}
    print(json.dumps({"work_items": [
        dict(item, title="add fa", description="add fa", member=a, files=["api.py"]),
        dict(item, title="add fb", description="add fb", member=b, files=["client.js"],
             depends_on_external=[{"member": a, "item": "add fa"}])]}))
elif "## Situation" not in brief:
    print(json.dumps({"work_items": []}))
elif "can never start" in brief and os.environ.get("AOS_TEST_BLOCKED"):
    # A dead dependency: answer with the JSON the test put in AOS_TEST_BLOCKED.
    print(os.environ["AOS_TEST_BLOCKED"])
elif "stopped to ask a question" in brief and "1 or 2" in brief:
    print(json.dumps({"action": "answer", "reason": "The code returns 1 elsewhere.", "answer": "Return 1."}))
elif "tier ladder is used up" in brief:
    print(json.dumps({"action": "ask_user", "reason": "Every tier failed the same way.",
                      "question": "Drop it or keep trying?"}))
elif "changed nothing" in brief:
    print(json.dumps({"action": "accept", "reason": "The objection is only that it is unproven."}))
else:
    print(json.dumps({"action": "ask_user", "reason": "Not sure.", "question": "What should happen?"}))
