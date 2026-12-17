"""Stand-in agent for tests/test_contracts_wiring.py. Reads the brief on stdin, saves a copy in the folder named by
AOS_TEST_DUMP (so the test can read what each role was told), then acts by role:
  plan request       replies with the JSON in AOS_PLAN1; when asked again about contract rules, with AOS_PLAN2
                     if that file exists (else the same plan again: a stubborn orchestrator)
  review brief       accepts
  anything else      does the work like tests/fake_agent.py; a title with 'docsection' also ends the report with
                     a '## Contract save-api' section; a title with 'drift' writes spec/rules.md outside its claim
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
brief = sys.stdin.read()
resend = "breaks the project's contract rules" in brief
if "## Review rules" in brief:
    kind = "review"
elif resend or "Reply with ONLY the JSON object" in brief:
    kind = "plan"
else:
    kind = "work"
dump = os.environ["AOS_TEST_DUMP"]
os.makedirs(dump, exist_ok=True)
with open(os.path.join(dump, f"{len(os.listdir(dump)):02d}-{kind}-{os.getpid()}.txt"), "w", encoding="utf-8") as f:
    f.write(brief)

if kind == "plan":
    path = os.environ["AOS_PLAN1"]
    if resend and os.path.exists(os.environ["AOS_PLAN2"]):
        path = os.environ["AOS_PLAN2"]
    print(json.dumps({"type": "result", "result": open(path, encoding="utf-8").read(), "session_id": "conv-1"}))
elif kind == "review":
    print(json.dumps({"verdict": "accept", "summary": "Looks right.", "findings": []}))
else:
    title = re.search(r"## Work item #\d+: (.+)", brief).group(1)
    if "drift" in title:
        print("=== FILE: spec/rules.md ===\n# rules\nDrifted.\n=== END FILE ===\nDone: " + title)
        sys.exit(0)
    p = subprocess.run([sys.executable, os.path.join(HERE, "fake_agent.py"), "0"], input=brief, text=True,
                       capture_output=True, encoding="utf-8")
    sys.stdout.write(p.stdout)
    if "docsection" in title:
        # A report over 5000 characters with the Contract section in the middle and more text after it.
        sys.stdout.write("\n\n## Notes\n" + "Long notes before the contract section. " * 80)
        sys.stdout.write("\n\n## Contract save-api\nSAVE-API-NEW-DOC: saves now take a slot number.\n")
        sys.stdout.write("\n\n## Afterword\n" + "Long text after the contract section. " * 80 + "\n")
    sys.exit(p.returncode)
