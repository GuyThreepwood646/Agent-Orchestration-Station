"""Checks when the automatic batch starts: at once when there is nothing to test, at once when a queued item
waits on a ready one, and otherwise only after min_items or max_wait_minutes. Also checks that a Unity
asset's .meta (and a new folder's .meta) counts as held by the item that holds the asset."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine, file_claimed, owns  # noqa: E402

# Claims: an asset holds its own .meta, and a new folder's .meta belongs to the item that claims inside it.
claims = ["Assets/S/Core/Vitals/A.cs", "Assets/S/Tests/*.cs"]
assert file_claimed("Assets/S/Core/Vitals/A.cs.meta", claims) and owns("Assets/S/Core/Vitals/A.cs.meta", claims)
assert file_claimed("Assets/S/Tests/T.cs.meta", claims)
assert not file_claimed("Assets/S/Core/Vitals.meta", claims) and owns("Assets/S/Core/Vitals.meta", claims)
assert owns("Assets/S/Core.meta", claims)
assert not owns("Assets/S/Core/Vitals/B.cs.meta", claims) and not owns("Assets/Other.meta", claims)
assert not owns("Assets/S/Core/Vitals/A.txt", claims)
print("OK .meta files go with the asset and folder they belong to")

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "batch_trigger")


def force(fn, path, _):
    os.chmod(path, 0o700)       # git writes its objects read-only
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
for cmd in (["git", "init", "-q", "-b", "main"], ["git", "commit", "-q", "--allow-empty", "-m", "init"]):
    subprocess.run(cmd, cwd=repo, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})

e = Engine(repo)
calls = []
e.run_batch = lambda: calls.append(1)
e.cfg.data["batch"].update({"auto": True, "min_items": 3, "max_wait_minutes": 30})


def item(status, deps=(), **kw):
    now = time.time()
    return e.store.insert("work_items", title=f"{status} item", task_type="feature", status=status, files=[],
                          depends_on=list(deps), created=now, updated=now, **kw)


def fire():
    calls.clear()
    e.maybe_auto_batch()
    return bool(calls)


a = item("ready", ready_at=time.time())
item("running")

# With a test command, one fresh ready item waits for more while other work is still coming.
e.cfg.data["test_command"] = "python -c pass"
assert not fire(), "batch started with one fresh item and work still running"

# A queued item that waits on the ready one can only start once it merges: merge now.
b = item("queued", deps=[a])
assert fire(), "batch held while a queued item waits on the ready one"
e.store.update("work_items", b, status="cancelled")

# A dependency on an earlier attempt counts too: the ready item is the latest attempt of #root.
root = item("sent_back")
retry = item("ready", parent_id=root, ready_at=time.time())
c = item("queued", deps=[root])
assert fire(), "batch held while a queued item waits on an earlier attempt of a ready one"
for i in (retry, c):
    e.store.update("work_items", i, status="cancelled")
assert not fire()

# Nothing to test: batching saves nothing, so every accepted item merges at once.
e.cfg.data["test_command"] = ""
e.cfg.data["batch_checks"] = []
assert fire(), "batch held with no tests to share"
print("OK the batch starts at once when nothing is tested or a queued item waits on a ready one")
