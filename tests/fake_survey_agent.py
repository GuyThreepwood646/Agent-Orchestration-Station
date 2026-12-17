"""Stand-in agent for tests/test_survey_wiring.py. Reads the brief on stdin, saves a copy of it in the folder named by
AOS_TEST_DUMP (so the test can read what each role was told), then acts by role:
  survey brief   replies with a PROJECT.md (good), or with chatter (bad), as the file named by AOS_SURVEY_MODE says
  review brief   accepts
  anything else  does the work like tests/fake_agent.py
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
brief = sys.stdin.read()
if "Survey the repository" in brief:
    kind = "survey"
elif "## Review rules" in brief:
    kind = "review"
else:
    kind = "work"
dump = os.environ["AOS_TEST_DUMP"]
os.makedirs(dump, exist_ok=True)
with open(os.path.join(dump, f"{len(os.listdir(dump)):02d}-{kind}-{os.getpid()}.txt"), "w", encoding="utf-8") as f:
    f.write(brief)

GOOD = """# Project survey
Surveyed: 2026-12-17 at commit 1a2b3c4d5e

## Layout
- `a.py`, `b.py`: small modules at the top level.

## Build, run and test
- Test: `python -m unittest -q` (defined in `README.md:1`).

## Conventions
- CONVENTION-MARKER: functions are named fa, fb and return an int (`a.py:1`).

## Guidance files
| Path | Summary | Read by |
|---|---|---|
| `docs/GUIDE.md` | GUIDE-MARKER how to add a function | t |
| `docs/UI.md` | UI-MARKER screen rules | ui |

## Suggested settings
```json
{"test_command": "python -m unittest -q suggested", "packs": ["software"], "copy_files": [".env.local"]}
```

## Candidate contracts
```json
[{"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["ui"], "files": ["a.py:1"], "evidence": "b.py:2 calls it", "change": "with-users"}]
```
"""

if kind == "survey":
    mode = open(os.environ["AOS_SURVEY_MODE"], encoding="utf-8").read().strip()
    text = GOOD if mode == "good" else "I looked at the repository. It is small and tidy."
    if mode == "bad-once":                      # the next survey brief gets a good reply
        open(os.environ["AOS_SURVEY_MODE"], "w", encoding="utf-8").write("good")
    print(json.dumps({"type": "result", "result": text}))
elif kind == "review":
    print(json.dumps({"verdict": "accept", "summary": "Looks right.", "findings": []}))
else:
    p = subprocess.run([sys.executable, os.path.join(HERE, "fake_agent.py"), "0"], input=brief, text=True,
                       capture_output=True, encoding="utf-8")
    sys.stdout.write(p.stdout)
    sys.exit(p.returncode)
