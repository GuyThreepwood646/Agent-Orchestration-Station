"""A batch check that records whether the dev server answers at $PORT while the checks run."""
import json
import os
import urllib.error
import urllib.request

port = os.environ.get("PORT")
status = None
if port:
    try:
        status = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3).status
    except urllib.error.HTTPError as e:
        status = e.code
    except OSError:
        status = None
with open(os.environ["FAKE_CHECK_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"port": port, "status": status, "cwd": os.getcwd()}) + "\n")
