"""Stand-in implementer CLI for NEEDS_FILE. Records each call (argv, brief, cwd) as call-<n>.json in
AOS_TEST_CALLS. Always writes '# ok' to <title as a name>.py. When the brief says "The coordinator added <files>
to the files you may change", it writes '# grant' to each of them and reports "Done." Otherwise, when the
brief has a line "FAKE_ASK: <path> [, <path>...]", it ends its report with one NEEDS_FILE line per path (the
reason follows " - "). A brief that says "Refused, do not change" gets a plain "Done" report."""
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
own = os.path.join(os.getcwd(), re.sub(r"\W+", "_", title.strip()) + ".py")
with open(own, "a", encoding="utf-8") as f:
    f.write("# ok\n")

report = "Done."
granted = re.search(r"The coordinator added (.+?) to the files you may change", brief)
if granted:
    for p in re.split(r",\s*", granted.group(1)):
        path = os.path.join(os.getcwd(), p)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write("# grant\n")
elif "Refused, do not change" not in brief:
    ask = re.search(r"^FAKE_ASK: (.+)$", brief, re.M)
    if ask:
        report = "Changed my file; I also need more.\n" + "\n".join(
            f"NEEDS_FILE: {p.strip()} - the change reaches it" for p in ask.group(1).split(",") if p.strip())
print(json.dumps({"type": "result", "result": report, "session_id": resume or f"w{n}",
                  "usage": {"input_tokens": 10, "cache_read_input_tokens": 100, "output_tokens": 5}}))
