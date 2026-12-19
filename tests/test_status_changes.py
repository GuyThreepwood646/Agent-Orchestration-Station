"""Store.update saves every status change, and logs one that aos/status.py does not expect, once per (from, to)
pair. An expected change is not logged. Inserts are not checked."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.store import Store  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "status-changes")
if os.path.exists(WORK):
    shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)
st = Store(os.path.join(WORK, "state.db"))
for iid in (1, 2, 3):
    st.insert("work_items", id=iid, title=f"i{iid}", task_type="t", status="queued", created=1.0, updated=1.0)
st.update("work_items", 1, status="merged")      # queued -> merged: not expected, so logged
st.update("work_items", 2, status="merged")      # the same pair again: saved, not logged again
st.update("work_items", 3, status="proposed")
st.update("work_items", 3, status="queued")      # proposed -> queued: expected, not logged
assert [st.get("work_items", i)["status"] for i in (1, 2, 3)] == ["merged", "merged", "queued"]
logged = [r["message"] for r in st.query("SELECT message FROM events WHERE kind='status'")]
assert len(logged) == 1 and "from queued to merged" in logged[0], logged
print("ok: one unexpected pair logged once, expected change silent")
