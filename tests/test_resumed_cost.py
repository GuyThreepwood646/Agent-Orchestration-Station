"""A resumed conversation's Claude CLI reports the conversation's running cost, not the run's own. AOS stores
each run's own share (live, and once for rows saved before), keeps a figure that was not a running total as
it is, and lists vgac sessions as asset builds, apart from the report-only types."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "resumed-cost-test")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
open(os.path.join(repo, "a.py"), "w").write("# a\n")
for a in (["init", "-q", "-b", "main"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "i"]):
    subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)

e = Engine(repo)
now = time.time()


def result(conv, cost):
    return json.dumps({"type": "result", "session_id": conv, "result": "ok", "total_cost_usd": cost,
                       "usage": {"input_tokens": 1, "cache_read_input_tokens": 10, "output_tokens": 2}})


def run(conv, cost, task_item=None):
    sid = e.store.insert("sessions", role="implementer", work_item_id=task_item, provider="claude",
                         model="m", status="done", started=now - 60, ended=now)
    e._record_usage(sid, result(conv, cost))
    e.store.update("sessions", sid, conversation_id=conv)
    return e.store.get("sessions", sid)["cost_usd"]


# 1. Rows saved before the fix held running totals: corrected once (at start, before
# any run is recorded), and only once.
for c in (1.0, 1.5, 2.25):
    e.store.insert("sessions", role="report", provider="claude", model="m", status="done", started=now - 60,
                   ended=now, conversation_id="old", cost_usd=c, tok_out=1)
e.store.kv_set("resumed_costs_fixed", "")       # as on the first start after the upgrade
e._fix_resumed_costs()
old = [r["cost_usd"] for r in e.store.query("SELECT cost_usd FROM sessions WHERE conversation_id='old' ORDER BY id")]
assert [round(x, 5) for x in old] == [1.0, 0.5, 0.75], old
e._fix_resumed_costs()
again = [r["cost_usd"] for r in e.store.query("SELECT cost_usd FROM sessions WHERE conversation_id='old' ORDER BY id")]
assert again == old, again

# 2. Live: the first run keeps its cost; each resume stores only what it added.
assert abs(run("c1", 0.10) - 0.10) < 1e-6
assert abs(run("c1", 0.25) - 0.15) < 1e-6
assert abs(run("c1", 0.30) - 0.05) < 1e-6
# A figure below what came before was not a running total: kept as reported.
assert abs(run("c1", 0.02) - 0.02) < 1e-6
# Another conversation is not touched by c1.
assert abs(run("c2", 0.40) - 0.40) < 1e-6

c1 = [round(r["cost_usd"], 5) for r in e.store.query("SELECT cost_usd FROM sessions WHERE conversation_id='c1' ORDER BY id")]
e._fix_resumed_costs()
assert c1 == [round(r["cost_usd"], 5) for r in e.store.query("SELECT cost_usd FROM sessions WHERE conversation_id='c1' ORDER BY id")]

# 3. Groups: vgac is an asset build, a report type is report-only; neither is called "Reports".
e.cfg.data["task_types"].setdefault("vgac", {"produces": "report", "tiers": {}})
e.cfg.data["task_types"].setdefault("research", {"produces": "report", "tiers": {}})
for tt in ("vgac", "research"):
    iid = e.store.insert("work_items", title=tt, task_type=tt, status="reported", created=now, updated=now)
    e.store.insert("sessions", role="implementer", work_item_id=iid, provider="claude", model="m", status="done",
                   started=now - 60, ended=now, tok_out=5, cost_usd=0.01)
m = e.metrics(24, now=now)
groups = {k["kind"]: k["group"] for k in m["kinds"]}
assert groups["vgac"] == "Asset builds" and groups["research"] == "Report-only types", groups
assert "Reports" not in m["groups"] and len(m["groups"]) == 7, m["groups"]
print("OK")
