"""Session records: plan limit use, effort, estimated cost and Antigravity output tokens. The rate_limit_event
lines are real Claude Code lines; the result lines and the Antigravity result are written in the shape the
CLIs print (no real Antigravity log was at hand)."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import sqlite3
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import providers  # noqa: E402
from aos import store as store_mod  # noqa: E402
from aos.config import DEFAULTS  # noqa: E402
from aos.engine import Engine  # noqa: E402
from aos.store import Store  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "session-records")
if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=lambda fn, path, _: (os.chmod(path, 0o700), fn(path)))
os.makedirs(WORK)


def limit(five, seven, status="allowed", seven_status="allowed"):
    return json.dumps({"type": "rate_limit_event", "rate_limit_info": {
        "status": status, "rateLimitType": "seven_day", "utilization": seven,
        "unifiedWindows": {"five_hour": {"utilization": five, "status": "allowed"},
                           "seven_day": {"utilization": seven, "status": seven_status}}}})


# Real rate_limit_event lines from Claude Code session logs (ids, timestamps and account scopes removed).
REAL_WARN = "{\"type\":\"rate_limit_event\",\"rate_limit_info\":{\"status\":\"allowed_warning\",\"resetsAt\":1797924600,\"rateLimitType\":\"five_hour\",\"utilization\":0.99,\"overageStatus\":\"rejected\",\"overageDisabledReason\":\"out_of_credits\",\"isUsingOverage\":false,\"surpassedThreshold\":0.9,\"unifiedWindows\":{\"five_hour\":{\"utilization\":0.99,\"resetsAt\":1797924600,\"status\":\"allowed_warning\",\"surpassedThreshold\":0.9},\"seven_day\":{\"utilization\":0.17,\"resetsAt\":1798041600,\"status\":\"allowed\"}},\"overageEnabled\":true}}"
REAL_REJ = "{\"type\":\"rate_limit_event\",\"rate_limit_info\":{\"status\":\"rejected\",\"resetsAt\":1797924600,\"rateLimitType\":\"five_hour\",\"overageStatus\":\"rejected\",\"overageDisabledReason\":\"out_of_credits\",\"isUsingOverage\":false,\"unifiedWindows\":{\"five_hour\":{\"utilization\":1,\"resetsAt\":1797924600,\"status\":\"rejected\",\"surpassedThreshold\":1},\"seven_day\":{\"utilization\":0.17,\"resetsAt\":1798041600,\"status\":\"allowed\"}}}}"
REAL_OK = "{\"type\":\"rate_limit_event\",\"rate_limit_info\":{\"status\":\"allowed\",\"resetsAt\":1797942600,\"rateLimitType\":\"five_hour\",\"overageStatus\":\"rejected\",\"overageDisabledReason\":\"out_of_credits\",\"isUsingOverage\":false,\"unifiedWindows\":{\"five_hour\":{\"utilization\":0.38,\"resetsAt\":1797942600,\"status\":\"allowed\"},\"seven_day\":{\"utilization\":0.21,\"resetsAt\":1798041600,\"status\":\"allowed\"}}}}"

RESULT = ('{"type":"result","result":"ok","usage":{"input_tokens":5,"cache_read_input_tokens":10,'
          '"cache_creation_input_tokens":2,"output_tokens":7},"total_cost_usd":0.5}')

# 0. Real lines: a warning, then a rejection (five-hour window), and an ordinary allowed one.
u = providers.parse_usage("\n".join([REAL_OK, REAL_WARN, REAL_REJ, RESULT]))
assert (u["util_5h_first"], u["util_5h_last"], u["util_7d_first"], u["util_7d_last"]) == (0.38, 1, 0.21, 0.17), u
assert u["limit_worst"] == "rejected" and u["rate_limits"] == 2, u
assert providers.parse_usage("\n".join([REAL_OK, RESULT]))["limit_worst"] == "allowed"
print("OK real lines parsed")

# 1. Utilisation: first and last of both windows, and the worst status.
u = providers.parse_usage("\n".join([limit(0.0, 0.94, "allowed_warning", "allowed_warning"), limit(0.04, 0.94),
                                     limit(0.31, 0.99, "rejected", "rejected"), RESULT]))
assert (u["util_5h_first"], u["util_5h_last"], u["util_7d_first"], u["util_7d_last"]) == (0.0, 0.31, 0.94, 0.99), u
assert u["limit_worst"] == "rejected" and u["rate_limits"] == 2, u
assert "util_5h_first" not in providers.parse_usage(RESULT)          # a log without events carries none
print("OK utilisation parsed")

# 2. Antigravity: output is the log's output_tokens, thinking is not added again; no cost from the CLI.
AG = ('{"event":"result","result":{"status":"SUCCESS","usage":{"input_tokens":900,"output_tokens":100,'
      '"thinking_tokens":60,"cache_read_tokens":300}}}')
assert providers.parse_usage(AG)["output"] == 100
print("OK antigravity output tokens")

# 3. Effort: what the command asked for; else the default by name where documented; else "default".
cl, cx, ag = (DEFAULTS["providers"][n] for n in ("claude", "chatgpt", "antigravity"))
assert providers.effort_record(cl, providers.build_command(cl, "m", "b.md", effort="high")) == "high"
assert providers.effort_record(cx, providers.build_command(cx, "m", "b.md", effort="low")) == "low"
assert providers.effort_record(cx, providers.build_command(cx, "m", "b.md")) == "medium (default)"
assert providers.effort_record(cl, providers.build_command(cl, "m", "b.md")) == "default"
assert providers.effort_record(ag, providers.build_command(ag, "m", "b.md")) == "default"
print("OK effort stored")

# 4. An old database opens and gains the columns; an Antigravity session gets cost_est and no cost_usd.
old = os.path.join(WORK, "old.db")
con = sqlite3.connect(old)
con.executescript(store_mod.SCHEMA.split("CREATE TABLE IF NOT EXISTS batches")[0])
con.execute("INSERT INTO sessions (role, provider, model, status, started) VALUES ('implementer','x','m','done',1)")
con.commit()
con.close()
st = Store(old)
cols = {r["name"] for r in st.query("PRAGMA table_info(sessions)")}
assert {"util_5h_first", "util_5h_last", "util_7d_first", "util_7d_last", "limit_worst", "cost_est"} <= cols
assert st.query("SELECT COUNT(*) n FROM sessions")[0]["n"] == 1
st.db.close()

repo = os.path.join(WORK, "repo")
os.makedirs(os.path.join(repo, ".aos"))
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
e = Engine(repo)


def session(provider, model, text):
    log = os.path.join(WORK, f"{provider}.log")
    open(log, "w").write(text)
    sid = e.store.insert("sessions", role="implementer", provider=provider, model=model, status="done",
                         started=1, log_path=log)
    e._record_usage(sid)
    return e.store.get("sessions", sid)


s = session("antigravity", "gemini-4-neon-high", AG)
assert s["cost_usd"] is None and s["tok_out"] == 100
assert abs(s["cost_est"] - (900 * 3.0 + 300 * 0.15 + 100 * 15.0) / 1e6) < 1e-5, s["cost_est"]
s = session("claude", "claude-opus-5-6", "\n".join([limit(0.1, 0.5), limit(0.2, 0.6), RESULT]))
assert s["cost_usd"] == 0.5 and s["cost_est"] is None and s["util_5h_last"] == 0.2 and s["util_7d_first"] == 0.5
# The user's own prices setting wins: a price without "est" is a real cost.
e.cfg.data["providers"]["antigravity"]["prices"] = {"gemini-4-neon": {"input": 1.0, "output": 1.0}}
s = session("antigravity", "gemini-4-neon-high", AG)
assert s["cost_est"] is None and abs(s["cost_usd"] - (900 + 100) / 1e6) < 1e-5, s
print("OK cost_est kept apart from cost_usd")
assert e._price_of("antigravity", None) == (None, False) and e._price_of("nowhere", "") == (None, False)
from aos.engine import _effort_set  # noqa: E402
assert _effort_set("default") is None and _effort_set("") is None and _effort_set("high") == "high"
print("OK empty model and default effort")
