"""Stand-in for a text-mode agent that records what its worktree looked like: its folder, the environment
AOS gave it, whether a copied file arrived, and whether the brief names its ports. Then adds a function to
its claimed file, like fake_agent does."""
import json
import os
import re
import sys
import time

brief = sys.stdin.read()
calls = os.environ["AOS_TEST_CALLS"]
title = re.search(r"## Work item #\d+: (.+)", brief).group(1)
env = {k: os.environ.get(k) for k in ("PORT", "AOS_PORT", "AOS_PORT_1", "WT_DB", "WT_ITEM", "WT_P", "WT_REPO",
                                      "npm_config_cache", "TEMP")}
rec = {"title": title, "cwd": os.getcwd(), "env": env, "brief_ports": "Your own local port" in brief,
       "dotenv": open(".env.local").read() if os.path.exists(".env.local") else None,
       "dev_json": os.path.exists(os.path.join("config", "dev.json"))}
with open(os.path.join(calls, f"call-{os.getpid()}.json"), "w", encoding="utf-8") as f:
    json.dump(rec, f)
files = re.findall(r"^- (\S+)$", brief.split("## Files you are cleared to change")[1].split("Rules:")[0], re.M)
cur = re.search(r"=== FILE: (\S+) ===\n(.*?)\n=== END FILE ===", brief.split("## Current contents")[1], re.S)
time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 1)
print(f"=== FILE: {files[0]} ===\n{cur.group(2)}\n\ndef {title.split()[-1]}():\n    return 1\n=== END FILE ===\nDone")
