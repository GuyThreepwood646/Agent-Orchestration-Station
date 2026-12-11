"""Stand-in for npm ci: records where it ran and which cache and temp variables it saw, and fails while the
file named by FAKE_INSTALL_FAIL exists."""
import json
import os
import sys

with open(os.environ["FAKE_INSTALL_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"cwd": os.getcwd(), "args": sys.argv[1:],
                        **{k: os.environ.get(k) for k in ("npm_config_cache", "YARN_CACHE_FOLDER", "npm_config_store_dir",
                                                          "PIP_CACHE_DIR", "TEMP", "TMP", "PORT")}}) + "\n")
flag = os.environ.get("FAKE_INSTALL_FAIL")
if flag and os.path.exists(flag):
    print("FAKE INSTALL BROKE: registry unreachable")
    sys.exit(7)
print("installed")
