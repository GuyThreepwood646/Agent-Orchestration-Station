"""Stand-in implementer CLI for timeout tests. The first attempt of an item behaves as its title says:
"stale" prints once, then sleeps (its log goes quiet); "growing" prints every half second (its log stays
live); "cancel" prints once, then sleeps. Any retry (its brief has "## Previous attempt") finishes at once:
it writes <title>.py and prints a result. Every attempt prints its session id first, as the CLIs do."""
import json
import os
import re
import sys
import time

brief = sys.stdin.read()
title = re.search(r"## Work item #\d+: (.+?)(?: goes on)?$", brief, re.M).group(1).lower()
retry = "## Previous attempt" in brief
print(json.dumps({"type": "system", "session_id": "conv-" + re.sub(r"\W+", "", title)}), flush=True)
if not retry:
    if title.startswith("growing"):
        for _ in range(120):
            time.sleep(0.5)
            print("still working", flush=True)
    time.sleep(60)
path = os.path.join(os.getcwd(), re.sub(r"\W+", "_", title.strip()) + ".py")
open(path, "w", encoding="utf-8").write("# done\n")
print(json.dumps({"type": "result", "result": "Finished the work.", "session_id": "conv-" + re.sub(r"\W+", "", title)}))
