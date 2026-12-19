"""Stand-in for the vision model look.py calls: reads the prompt on stdin, answers like `claude -p --output-format json`.

The image path in the prompt must exist (look.py shrinks it first). Checks that mention "covered" fail.
"""
import json
import os
import re
import sys

prompt = sys.stdin.read()
image = re.search(r"Read the image file at (.+?) and look", prompt).group(1)
assert os.path.isfile(image), image
refs = re.findall(r"^Reference image \d+: (.+)$", prompt, re.M)
assert all(os.path.isfile(r) for r in refs) and len(set(refs)) == len(refs), refs
rows = re.findall(r"^(\d+)\. (.+)$", prompt.split("Rubric:")[-1], re.M) if "Rubric:" in prompt else []
checks = re.findall(r"^(\d+)\. (.+)$", prompt.split("Checks:")[-1], re.M) if "Checks:" in prompt else []
if checks:
    lines = [f"{n}. {'FAIL' if 'covered' in c else 'PASS'} - seen" for n, c in checks] + ["Other: none"]
elif rows:
    # A row named "weak" scores 3, one named "mute" gets no answer, one named "huge" scores past the scale.
    lines = [f"{n}. {3 if 'weak' in r else 40 if 'huge' in r else 8} - seen with {len(refs)} refs"
             for n, r in rows if "mute" not in r]
else:
    lines = ["It is a red square."]
print(json.dumps({"type": "result", "is_error": False, "result": "\n".join(lines), "total_cost_usd": 0.0012,
                  "usage": {"input_tokens": 900, "output_tokens": 40}}))
