"""Stand-in Antigravity-style implementer for test_end_of_session_faults. Prints stream-json event lines. By title:
"nofinal": the first call ends with a result that has no response (exit 0); the resumed call (--resume, and the brief
ends with the resend line) writes a file and reports. "denied": the first call ends as a real December log did (a
read_file refused, empty response, denied_actions); the retry reports. "already": reports ALREADY DONE by #672.
"quiet": reports with no file and no claim. Anything else changes a file."""
import json
import os
import re
import sys

out = os.environ["AOS_TEST_CALLS"]
brief = sys.stdin.read()
n = len([f for f in os.listdir(out) if f.startswith("call-")]) + 1
with open(os.path.join(out, f"call-{n}.json"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "brief": brief, "cwd": os.getcwd()}, f)
title = (re.search(r"## Work item #\d+: (.+?)(?: goes on)?$", brief, re.M) or re.search(r"()", "")).group(1).lower()
conv = "conv-" + re.sub(r"\W+", "-", title.strip())
resumed = "--resume" in sys.argv
emit = lambda **kw: print(json.dumps(kw))
emit(event="init", conversation_id=conv, init={"model": "m"})


def finish(response, **more):
    emit(event="result", result=dict({"conversation_id": conv, "status": "SUCCESS", "response": response,
                                       "num_turns": 1, "usage": {"input_tokens": 5, "output_tokens": 5}}, **more))


def change():
    open(os.path.join(os.getcwd(), re.sub(r"\W+", "_", title.strip()) + ".py"), "w").write("# changed\n")


if "nofinal changed" in title:
    change()
    finish("")
elif "nofinal" in title and not resumed:
    finish("")
elif "nofinal" in title:
    change()
    finish("Changed it.\nSTATUS: complete")
elif "denied" in title and not os.path.exists(os.path.join(out, "denied-seen")):
    open(os.path.join(out, "denied-seen"), "w").close()
    emit(event="step_update", step_update={"conversation_id": conv, "step_index": 6, "state": "ERROR",
         "step_type": "tool", "tool_name": "read_file",
         "tool_info": {"name": "read_file", "parameters": {"Path": "F:\\proj\\.aos\\records\\knowledge\\chapter-24.md"}}})
    print('jetski: no output produced - a tool required the "read_file" permission that headless mode cannot '
          'prompt for, so it was auto-denied.')
    finish("", denied_actions=[{"action": "read_file", "display_name": "ReadFile"}])
elif "already" in title:
    finish("ALREADY DONE by #672. The base already holds it (a.py:1).")
elif "quiet" in title:
    finish("Looked, ran what the item asked, nothing to change.")
else:
    change()
    finish("Changed it.\nSTATUS: complete")
