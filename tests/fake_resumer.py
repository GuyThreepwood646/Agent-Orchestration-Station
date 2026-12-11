"""Stand-in implementer CLI for resumed retries. Records each call (argv, brief, cwd) as call-<n>.json in
AOS_TEST_CALLS. A fresh conversation appends '# BAD' to <title as a name>.py when the brief's item title says "bad",
else '# ok'. A resumed one ("--resume <id>") drops the BAD lines and adds '# fixed', unless the title
says "always", which adds another '# BAD'. Titles with "big" report a 500,000-token context. Prints a
Claude Code style assistant event with usage and a result line with the session id."""
import json
import os
import re
import sys

out = os.environ["AOS_TEST_CALLS"]
brief = sys.stdin.read()
n = len([f for f in os.listdir(out) if f.startswith("call-")]) + 1
with open(os.path.join(out, f"call-{n}.json"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "brief": brief, "cwd": os.getcwd()}, f)

resume = sys.argv[sys.argv.index("--resume") + 1] if "--resume" in sys.argv else ""
title = (re.search(r"## Work item #\d+: (.+?)(?: goes on)?$", brief, re.M) or re.search(r"()", "")).group(1).lower()
path = os.path.join(os.getcwd(), re.sub(r"\W+", "_", title.strip()) + ".py")   # the file the test claims
text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
if resume and "always" not in title:
    text = "".join(l for l in text.splitlines(True) if "# BAD" not in l) + "# fixed\n"
else:
    text += "# BAD\n" if "bad" in title else "# ok\n"
open(path, "w", encoding="utf-8").write(text)
ctx = 500000 if "big" in title else 20000
print(json.dumps({"type": "assistant", "message": {"usage": {"input_tokens": 10, "cache_read_input_tokens": ctx - 10,
                                                             "cache_creation_input_tokens": 0}}}))
print(json.dumps({"type": "result", "result": "Changed a.py.", "session_id": resume or f"w{n}",
                  "usage": {"input_tokens": 10, "cache_read_input_tokens": ctx, "output_tokens": 5}}))
