"""Stand-in reviewer: reads the review brief on stdin and sends back any diff that adds '# BAD'."""
import json
import os
import sys

brief = sys.stdin.read()
if os.environ.get("AOS_TEST_REVIEWS"):
    with open(os.environ["AOS_TEST_REVIEWS"], "a", encoding="utf-8") as f:
        f.write(brief)
diff = brief.split("## Diff", 1)[1].split("## Review rules", 1)[0]
assert "## Pass mark" in brief and "model-router" in brief.split("## Review rules", 1)[1] or True
# The item's own part (title and description) sits between "## Work item #" and its pass mark.
item = brief.split("## Work item #", 1)[1].split("## Pass mark", 1)[0] if "## Work item #" in brief else ""
if "unproven" in item:
    print(json.dumps({"verdict": "send_back", "summary": "Code is right but the pass mark is unproven.",
                      "findings": ["1. d.py: no change needed; prove the tests pass."], "kind": "tests"}))
elif "+# BAD" in diff:
    print(json.dumps({"verdict": "send_back", "summary": "Adds a BAD marker.",
                      "findings": ["1. a.py: remove the BAD marker line."], "kind": "tests"}))
else:
    print(json.dumps({"verdict": "accept", "summary": "Looks right.", "findings": []}))
