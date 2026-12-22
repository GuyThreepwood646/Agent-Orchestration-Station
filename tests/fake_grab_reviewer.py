"""Stand-in reviewer for test_end_of_session_faults: keeps the review brief it was sent as rev-<item id>.txt in the
folder given as its first argument, and accepts."""
import json
import re
import sys

brief = sys.stdin.read()
iid = re.search(r"## Work item #(\d+)", brief).group(1)
open(sys.argv[1] + "/rev-" + iid + ".txt", "w", encoding="utf-8").write(brief)
print(json.dumps({"verdict": "accept", "summary": "ok", "findings": []}))
