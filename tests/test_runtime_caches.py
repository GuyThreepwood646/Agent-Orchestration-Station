"""Checks the runtime caches and the SQLite settings: WAL, indexes, the which cache, the tools status
cache, and that an old-format database still opens. Run: python tests/test_runtime_caches.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import sqlite3
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
TMP = os.path.join(os.path.dirname(HERE), ".tmp")
os.makedirs(TMP, exist_ok=True)

import aos.app as appmod  # noqa: E402
from aos import tools  # noqa: E402
from aos.store import Store  # noqa: E402

WORK = tempfile.mkdtemp(dir=TMP, prefix="runtime-caches-")

# 1. A fresh store is in WAL mode and has the indexes.
db_path = os.path.join(WORK, "fresh.db")
st = Store(db_path)
mode = st.db.execute("PRAGMA journal_mode").fetchone()[0]
assert mode.lower() == "wal", mode
sync = st.db.execute("PRAGMA synchronous").fetchone()[0]
assert sync == 1, sync                        # 1 is NORMAL
names = {r[0] for r in st.db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
for want in ("idx_sessions_status", "idx_sessions_work_item", "idx_work_items_archived_status",
             "idx_look_calls_work_item", "idx_look_calls_session"):
    assert want in names, (want, sorted(names))
st.event("test", "written in WAL")
st.db.close()

# Opening again is harmless (IF NOT EXISTS, migrations already applied).
st2 = Store(db_path)
assert st2.query("SELECT COUNT(*) n FROM events")[0]["n"] == 1
st2.db.close()

# 2. An old-format database (made before the archived columns and the indexes) upgrades on open.
old_path = os.path.join(WORK, "old.db")
con = sqlite3.connect(old_path)
con.executescript("""
CREATE TABLE work_items (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '', task_type TEXT NOT NULL, status TEXT NOT NULL,
  created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, work_item_id INTEGER,
  provider TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL);
INSERT INTO work_items (title, task_type, status, created, updated) VALUES ('old', 'feature', 'merged', 1, 2);
""")
con.commit()
con.close()
old = Store(old_path)
row = old.query("SELECT title, archived, ended FROM work_items")[0]
assert row["title"] == "old" and row["archived"] == 0 and row["ended"] == 2, row
assert old.db.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
old_names = {r[0] for r in old.db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
assert "idx_work_items_archived_status" in old_names
old.db.close()

# 3. The which cache answers from memory for a minute, then looks again.
calls = []
real_which = appmod.shutil.which
appmod.shutil.which = lambda p: (calls.append(p), "C:/bin/" + p)[1]
try:
    appmod._WHICH.clear()
    assert appmod._which("ollama") == "C:/bin/ollama"
    assert appmod._which("ollama") == "C:/bin/ollama"
    assert calls == ["ollama"], calls
    # Make the cached entry look two minutes old: the next call must search again.
    appmod._WHICH["ollama"] = (appmod.time.time() - 120, "C:/old/ollama")
    assert appmod._which("ollama") == "C:/bin/ollama"
    assert calls == ["ollama", "ollama"], calls
finally:
    appmod.shutil.which = real_which
    appmod._WHICH.clear()


# 4. Tools.status is reused while the settings are unchanged, and redone when they change.
class Cfg(dict):
    """The parts of Config that Tools reads: tools settings, repo and dir."""
    def __init__(self, repo, tools_cfg):
        super().__init__(tools=tools_cfg)
        self.repo = repo
        self.dir = os.path.join(repo, ".aos")


repo = os.path.join(WORK, "repo")
os.makedirs(repo)
exe = os.path.join(WORK, "blender.exe")
open(exe, "w").close()
other = os.path.join(WORK, "blender2.exe")
open(other, "w").close()

cfg = Cfg(repo, {"blender": {"exe": exe, "enabled": True}})
tl = tools.Tools(cfg, log=lambda *a: None)
tools._STATUS.clear()
first = tl.status()
assert first["blender"]["exe"] == exe, first
assert tl.status() is first                   # reused, no disk search
cfg["tools"] = {"blender": {"exe": other, "enabled": True}}
second = tl.status()
assert second is not first and second["blender"]["exe"] == other, second
tools._STATUS.clear()

# A minute later the cache is redone too.
third = tl.status()
tools._STATUS[repo] = (tools._STATUS[repo][0], tools._STATUS[repo][1] - 120, third)
assert tl.status() is not third
tools._STATUS.clear()

shutil.rmtree(WORK, ignore_errors=True)
print("OK test_runtime_caches")
