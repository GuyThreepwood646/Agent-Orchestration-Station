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
checks = re.findall(r"^(\d+)\. (.+)$", prompt.split("Checks:")[-1], re.M) if "Checks:" in prompt else []
if checks:
    lines = [f"{n}. {'FAIL' if 'covered' in c else 'PASS'} - seen" for n, c in checks] + ["Other: none"]
else:
    lines = ["It is a red square."]
print(json.dumps({"type": "result", "is_error": False, "result": "\n".join(lines), "total_cost_usd": 0.0012,
                  "usage": {"input_tokens": 900, "output_tokens": 40}}))
