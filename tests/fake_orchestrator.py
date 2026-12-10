"""Stand-in orchestrator for consults: answers a 1-or-2 question, asks the user when the ladder is used
up, and accepts a stuck review. A plan request gets an empty plan."""
import json
import sys

brief = sys.stdin.read()
if "## Situation" not in brief:
    print(json.dumps({"work_items": []}))
elif "stopped to ask a question" in brief and "1 or 2" in brief:
    print(json.dumps({"action": "answer", "reason": "The code returns 1 elsewhere.", "answer": "Return 1."}))
elif "tier ladder is used up" in brief:
    print(json.dumps({"action": "ask_user", "reason": "Every tier failed the same way.",
                      "question": "Drop it or keep trying?"}))
elif "changed nothing" in brief:
    print(json.dumps({"action": "accept", "reason": "The objection is only that it is unproven."}))
else:
    print(json.dumps({"action": "ask_user", "reason": "Not sure.", "question": "What should happen?"}))
