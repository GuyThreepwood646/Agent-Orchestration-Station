"""The record of a request: after a consult rewrites an item, later attempts carry the new wording, the first
request is kept and each change says who and why. Also: which "corrects" ids are kept, and that a database
from before these columns opens."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import sqlite3
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from aos.store import Store  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "request-record")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
for cmd in (["init", "-q", "-b", "main"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init",
                                           "--allow-empty"]):
    subprocess.run(["git", *cmd], cwd=repo, check=True, capture_output=True)

e = Engine(repo)
e.set_paused(True)
e.stop()
kind = next(iter(e.cfg["task_types"]))

iid = e.create_item("Steps", "Show the steps.", kind, ["a.py"], status="review", pass_mark="Steps go in order.")
item = e.store.get("work_items", iid)
e._apply_consult(item, "unclear_pass_mark", "", "rewrite", "order cannot be checked",
                 {"pass_mark": "A note gives the order.", "description": "Write a note about the order."})
second = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (iid,))[0]
third = e._next_attempt(second, "retry: sent back", "1. Fix it.", None, force=True)
for row in (second, e.store.get("work_items", third)):
    assert row["description"].startswith("Write a note about the order."), row["description"]
    assert row["pass_mark"] == "A note gives the order." and not row["asked"], row
asked = json.loads(e.store.get("work_items", iid)["asked"])
assert (asked["description"], asked["pass_mark"]) == ("Show the steps.", "Steps go in order."), asked
rows = e.store.query("SELECT field, who, why FROM request_changes WHERE root_id=? ORDER BY field", (iid,))
assert [(r["field"], r["who"], r["why"]) for r in rows] == [
    ("description", "orchestrator", "order cannot be checked"),
    ("pass_mark", "orchestrator", "order cannot be checked")], rows

# corrects: only earlier items whose work landed (here on a later attempt); the rest is dropped
e.store.update("work_items", third, status="merged")
open_one = e.create_item("Open", "", kind)
made = e._plan_item({"title": "Fix", "task_type": kind, "corrects": [f"#{iid}", third, open_one, 999, "x"]}, 0, {})
assert e.store.get("work_items", made)["corrects"] == [iid, third]

# a database from before the record
old = os.path.join(WORK, "old.db")
db = sqlite3.connect(old)
db.execute("CREATE TABLE work_items (id INTEGER PRIMARY KEY, title TEXT, description TEXT, task_type TEXT, files TEXT,"
           " depends_on TEXT, priority INTEGER, status TEXT, session_id INTEGER, provider TEXT, model TEXT,"
           " parent_id INTEGER, notes TEXT, created REAL, updated REAL, ready_at REAL)")
db.execute("INSERT INTO work_items (id, title, status) VALUES (1, 'old', 'queued')")
db.commit()
db.close()
row = Store(old).get("work_items", 1)
assert (row["asked"], row["corrects"]) == ("", []), row
print("request record: all checks passed")
