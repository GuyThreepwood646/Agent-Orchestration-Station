"""Stand-in for a text-mode CLI (like `ollama run`): reads the brief on stdin, replies with FILE blocks.

The brief's title decides what it writes:
  "add <name>"   appends a function <name> returning 1 to its claimed file
  "break"        writes a syntax error, so the batch tests fail
"""
import re
import sys
import time

brief = sys.stdin.read()
title = re.search(r"## Work item #\d+: (.+)", brief).group(1)
files = re.findall(r"^- (\S+)$", brief.split("## Files you are cleared to change")[1].split("Rules:")[0], re.M)
cur = re.search(r"=== FILE: (\S+) ===\n(.*?)\n=== END FILE ===", brief.split("## Current contents")[1], re.S)
body = cur.group(2) if cur else ""
time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 1)
fixing = "## Previous attempt" in brief
if title.startswith("crash") and not fixing:
    sys.exit(3)                                    # the CLI fails without writing anything
if fixing and "always" not in title:
    body = body.replace("\n# BAD\n", "\n")     # the previous attempt is in the worktree: repair it
if title.startswith("unproven") and fixing:
    pass                                           # nothing to fix: hands back the same files
elif title.startswith("bad") and not (fixing and "always" not in title):
    body += "\n# BAD\n"
elif title.startswith("break") and not fixing:
    body += "\ndef broken(:\n"
else:
    name = title.split()[-1]
    body += f"\n\ndef {name}():\n    return 1\n"
ask = title.startswith("ask") and " answered: " not in brief
if title.startswith("needperm") and "You may now run" not in brief:
    import json as _j
    print(_j.dumps({"type": "result", "permission_denials": [
        {"tool_name": "Bash", "tool_input": {"command": "terraform plan -out x"}}]}))
    print("I could not run terraform.")
    sys.exit(0)
reply = (f"=== FILE: {files[0]} ===\n{body}\n=== END FILE ===\nDone: {title}"
         + ("\nQUESTION: Should it return 1 or 2? Options: 1 (recommended), 2." if ask else ""))
if title.startswith("turns"):
    # a Claude-style result event: the reply text plus the turn count and usage
    import json as _j
    print(_j.dumps({"type": "result", "result": reply, "num_turns": 7,
                    "usage": {"input_tokens": 3, "output_tokens": 4}}))
else:
    print(reply)
