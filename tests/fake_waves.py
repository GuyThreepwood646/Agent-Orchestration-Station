"""Stand-in orchestrator for goal runs. Records each brief as call-<n>.json in AOS_TEST_CALLS, then plans by
the goal: one story per wave, three waves ("This is wave <n>" in a continuation), each saying what is left
until the third says done. A goal with STALL plans nothing and says it is never done. Anything else that is
not a plan gets an empty answer."""
import json
import os
import re
import sys

out = os.environ["AOS_TEST_CALLS"]
brief = sys.stdin.read()
n = len([f for f in os.listdir(out) if f.startswith("call-")]) + 1
with open(os.path.join(out, f"call-{n}.json"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "brief": brief}, f)


def result(obj):
    print(json.dumps({"type": "result", "result": json.dumps(obj), "session_id": f"w{n}"}))


if "## Goal" not in brief:
    result({"reply": "ok", "actions": []})
    sys.exit(0)
goal = brief.rsplit("## Goal", 1)[1]
m = re.search(r"This is wave (\d+)", goal)
wave = int(m.group(1)) if m else 1
if "STALL" in goal:
    result({"work_items": [], "questions": [],
            "next": {"done": False, "remaining": ["everything"], "next_goal": "STALL again"}})
    sys.exit(0)
items = [{"title": f"story {wave}", "description": "d", "task_type": "t", "files": [f"s{wave}.py"],
          "independent": True, "independent_reason": "one story alone",
          "pass_mark": "1. the story is made. 2. the tests pass."}]
nxt = {"done": True, "epic": "Epic 6", "remaining": [], "next_goal": ""} if wave >= 3 else \
    {"done": False, "epic": "Epic 6", "remaining": [f"story {k}" for k in range(wave + 1, 4)],
     "next_goal": f"Story {wave + 1}, as in epics.md"}
result({"work_items": items, "questions": [], "next": nxt})
