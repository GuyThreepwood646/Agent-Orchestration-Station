"""Metrics the model optimizer reads: the store's new columns and item status history, and the turns and
rate-limit counts parse_usage reads from a Claude run."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import providers  # noqa: E402
from aos import store as store_mod  # noqa: E402
from aos.store import Store  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "metrics-capture")
if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=lambda fn, path, _: (os.chmod(path, 0o700), fn(path)))
os.makedirs(WORK)

# 1. Migration: an old database made with only the original tables gains the new columns, keeps its rows.
old_db = os.path.join(WORK, "old.db")
con = sqlite3.connect(old_db)
# The schema before the new columns: the work_items and sessions tables, nothing after the batches table.
con.executescript(store_mod.SCHEMA.split("CREATE TABLE IF NOT EXISTS batches")[0])
con.execute("INSERT INTO work_items (title, task_type, status, created, updated) VALUES ('old', 'code', 'queued', 1, 1)")
con.commit()
con.close()
st = Store(old_db)
cols_w = {r[1] for r in st.db.execute("PRAGMA table_info(work_items)")}
cols_s = {r[1] for r in st.db.execute("PRAGMA table_info(sessions)")}
for c in ("diff_added", "diff_removed", "diff_files", "merge_sha", "review_kind"):
    assert c in cols_w, c
for c in ("turns", "rate_limits"):
    assert c in cols_s, c
old = st.get("work_items", 1)
assert old["title"] == "old" and old["status"] == "queued", old
print("OK migration adds metric columns")

# 2. item_status: one row on insert, one per real change, none when status is unchanged or not set.
iid = st.insert("work_items", title="new", task_type="code", status="queued", created=time.time(), updated=time.time())
rows = lambda: [(r["status"], r["prev"]) for r in st.query(
    "SELECT status, prev FROM item_status WHERE item_id=? ORDER BY id", (iid,))]
assert rows() == [("queued", None)], rows()
st.update("work_items", iid, status="running")
assert rows() == [("queued", None), ("running", "queued")], rows()
st.update("work_items", iid, status="running")                 # same status again: no row
assert len(rows()) == 2, rows()
st.update("work_items", iid, notes="a note")                   # status not set: no row
assert len(rows()) == 2, rows()
st.update("work_items", iid, status="review")
assert rows()[-1] == ("review", "running"), rows()
assert len(rows()) == 3, rows()
sid = st.insert("sessions", role="implementer", provider="p", model="m", status="running")
st.update("sessions", sid, status="done")                      # sessions do not write item_status
assert len(st.query("SELECT id FROM item_status")) == 3
st.db.close()
print("OK item status history")

# 3. parse_usage: turns from Claude's result event, rate limits from rate_limit_event lines.
claude = "\n".join(json.dumps(o) for o in [
    {"type": "system", "subtype": "init", "model": "m"},
    {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed"}},
    {"type": "assistant", "message": {"content": [{"type": "text", "text": "hi"}]}},
    {"type": "rate_limit_event", "rate_limit_info": {"status": "warning"}},
    {"type": "result", "subtype": "success", "result": "done", "num_turns": 7, "total_cost_usd": 0.02,
     "usage": {"input_tokens": 5, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 10,
               "output_tokens": 50}}])
u = providers.parse_usage(claude)
assert u["turns"] == 7 and u["rate_limits"] == 1, u
assert u["input"] == 5 and u["cost_usd"] == 0.02, u
# No rate limit lines and no num_turns: no turns key, no rate_limits key.
plain = json.dumps({"type": "result", "result": "x", "usage": {"input_tokens": 1, "output_tokens": 1}})
u = providers.parse_usage(plain)
assert "turns" not in u and "rate_limits" not in u, u
# A rate_limit_event without rate_limit_info does not count.
u = providers.parse_usage(json.dumps({"type": "rate_limit_event"}) + "\n" + plain)
assert "rate_limits" not in u, u
assert providers.parse_usage("plain ollama text") is None
print("OK parse_usage turns and rate limits")

shutil.rmtree(WORK, onexc=lambda fn, path, _: (os.chmod(path, 0o700), fn(path)))
print("OK metrics capture")
sys.stdout.flush()
os._exit(0)
