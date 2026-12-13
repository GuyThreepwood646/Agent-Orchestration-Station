"""Stand-in orchestrator for chat and consults: answers a 1-or-2 question, asks the user when the ladder is used
up, and accepts a stuck review. A plan request gets an empty plan."""
import json
import os
import sys

brief = sys.stdin.read()
if "## Their latest message" in brief:
    # Chat: answer from the state it was given, and suggest pausing when asked to stop.
    asked = brief.split("## Their latest message", 1)[1]
    seen = "#1 [" in brief.split("### Work items", 1)[1]
    acts = [{"type": "pause"}, {"type": "bogus"}] if "stop" in asked.lower() else []
    print(json.dumps({"reply": f"Status read. Items listed: {seen}.", "actions": acts}))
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
