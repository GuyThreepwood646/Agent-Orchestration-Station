"""Stand-in orchestrator whose replies can be broken JSON. Records each brief as call-<n>.json in AOS_TEST_CALLS.
A goal with BROKEN gets a reply cut short (no repair can read it) the first time, and the plan when asked again
in the same conversation. A goal with ALWAYS gets a cut-short reply every time. A goal with QUOTES gets a plan
with an unescaped quote in a string, which AOS repairs without asking again."""
import json
import os
import sys

out = os.environ["AOS_TEST_CALLS"]
brief = sys.stdin.read()
n = len([f for f in os.listdir(out) if f.startswith("call-")]) + 1
with open(os.path.join(out, f"call-{n}.json"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "brief": brief}, f)


def result(text):
    print(json.dumps({"type": "result", "result": text, "session_id": "conv-1"}))


plan = {"work_items": [{"title": "story 1", "description": "d", "task_type": "t", "files": ["s1.py"],
                        "independent": True, "independent_reason": "alone",
                        "pass_mark": "1. the change is made. 2. the tests pass."}], "questions": []}
cut = json.dumps(plan)[:-40]          # a reply that stops part way: nothing can mend it
prev = json.load(open(os.path.join(out, f"call-{n - 1}.json"), encoding="utf-8"))["brief"] if n > 1 else ""
if "could not be read as JSON" in brief:
    result(cut if "ALWAYS" in prev else json.dumps(plan))      # the resend carries no goal: go by the last call
elif "ALWAYS" in brief or "BROKEN" in brief:
    result(cut)
elif "QUOTES" in brief:
    result(json.dumps(plan).replace('"d"', '"uses "OK" here"'))
else:
    result(json.dumps({"work_items": []}))
