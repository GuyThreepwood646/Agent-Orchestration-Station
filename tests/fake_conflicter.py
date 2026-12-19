"""Stand-in implementer for test_conflict_keeps_work. Records each call (argv, cwd) as call-<n>.json in
AOS_TEST_CALLS. "alpha" changes line 1 of a.py to A and adds alpha_only.py; "beta" changes it to B and adds b.py.
A beta that is told about a merge conflict asks a question first (the merge is open), then, once it has the
answer, writes the file with both changes."""
import json
import os
import re
import sys

out = os.environ["AOS_TEST_CALLS"]
brief = sys.stdin.read()
n = len([f for f in os.listdir(out) if f.startswith("call-")]) + 1
with open(os.path.join(out, f"call-{n}.json"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "cwd": os.getcwd(), "brief": brief}, f)
resume = sys.argv[sys.argv.index("--resume") + 1] if "--resume" in sys.argv else ""
title = re.search(r"## Work item #\d+: (\w+)", brief).group(1)
say = "Changed a.py."


def put(name, text):
    with open(name, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


if title == "alpha":
    put("a.py", "A\nmid\nbottom\n")
    put("alpha_only.py", "x\n")
elif not resume:
    put("a.py", "B\nmid\nbottom\n")
    put("b.py", "y\n")
elif "Your question and the answer" not in brief:
    assert "<<<<<<<" in open("a.py", encoding="utf-8").read(), "the merge is not open in this worktree"
    say = "QUESTION: keep both lines?"
else:
    put("a.py", "A and B\nmid\nbottom\n")
print(json.dumps({"type": "result", "result": say, "session_id": resume or f"w{n}",
                  "usage": {"input_tokens": 10, "cache_read_input_tokens": 100, "output_tokens": 5}}))
