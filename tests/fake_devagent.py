"""Stand-in for an agent CLI that looks for the app it was told is running: records whether the dev server
answers at its port, the environment AOS gave it and whether its brief carries the browser section, then
changes its claimed file. A title starting "slow" waits a minute (so the test can cancel it), "crash" fails."""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

brief = sys.stdin.read()
title = re.search(r"## Work item #\d+: (.+)", brief).group(1)
port = os.environ.get("PORT")
status = None
if port:
    try:
        status = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3).status
    except urllib.error.HTTPError as e:
        status = e.code
    except OSError:
        status = None
rec = {"title": title, "cwd": os.getcwd(), "pid": os.getpid(), "port": port, "status": status,
       "dashboard": os.environ.get("AOS_DASHBOARD_PORT"), "browse_log": os.environ.get("AOS_BROWSE_LOG"),
       "pw": os.environ.get("PLAYWRIGHT_BROWSERS_PATH"),
       "brief_browse": "375x812" in brief, "brief_missing": "are not installed for AOS" in brief,
       "brief_running": "already running at" in brief}
with open(os.path.join(os.environ["AOS_TEST_CALLS"], f"call-{os.getpid()}.json"), "w", encoding="utf-8") as f:
    json.dump(rec, f)
if title.startswith("slow"):
    time.sleep(60)
if title.startswith("crash"):
    sys.exit(3)
files = re.findall(r"^- (\S+)$", brief.split("## Files you are cleared to change")[1].split("Rules:")[0], re.M)
with open(files[0], "a") as f:
    f.write("\ndef added():\n    return 1\n")
print("Done: " + title)
