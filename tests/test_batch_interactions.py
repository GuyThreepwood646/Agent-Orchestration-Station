"""A failed batch is recorded as why: one item failed alone (single_culprit), or every item passes alone and
they fail together (interaction), with whether the involved items claim a file in common. Runs the real
batch code on a throwaway repo; recording changes nothing about which items merge or fail."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "batch_interactions")
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@t"}
# The check: lib.py must keep every function the callers use, and no file named bad.txt may exist.
CHECK = ("import os, sys\nsys.path.insert(0, '.')\nassert not os.path.exists('bad.txt'), 'bad.txt'\n"
         "import lib\nif os.path.exists('caller.py'):\n    import caller\n    caller.run()\n")


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env=ENV)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def setup(name):
    root = os.path.join(WORK, name)
    if os.path.exists(root):
        shutil.rmtree(root, onexc=force)
    repo = os.path.join(root, "repo")
    os.makedirs(repo)
    git(repo, "init", "-q", "-b", "main")
    open(os.path.join(repo, "lib.py"), "w").write("def old():\n    return 1\n")
    open(os.path.join(repo, "check.py"), "w").write(CHECK)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    e = Engine(repo)
    e.cfg.data["test_command"] = f'"{sys.executable}" check.py'
    e.cfg.data["batch"]["probe_interactions"] = True
    e._next_attempt = lambda *a, **k: None          # the follow-up attempt is not what is measured here
    return e, repo


def branch(repo, name, files):
    git(repo, "checkout", "-q", "-b", name, "main")
    for path, text in files.items():
        open(os.path.join(repo, path), "w").write(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", name)
    git(repo, "checkout", "-q", "main")


def make_item(e, title, br, claims, task_type="feature"):
    now = time.time()
    sid = e.store.insert("sessions", role="implementer", provider="fake", model="fake", status="done", branch=br, started=now)
    return e.store.insert("work_items", title=title, task_type=task_type, status="merging", files=claims,
                          depends_on=[], created=now, updated=now, session_id=sid)


def run(e, ids):
    items = [e.store.get("work_items", i) for i in ids]
    bid = e.store.insert("batches", status="running", items=ids, started=time.time())
    e.batch_lock.acquire()
    e._batch(bid, items)
    b = e.store.get("batches", bid)
    assert b["status"] == "done", open(b["log_path"]).read()
    return b, e.store.query("SELECT * FROM batch_failures WHERE batch_id=?", (bid,))


def main():
    # 1. One item breaks the tests by itself; the other two are fine.
    e, repo = setup("single")
    branch(repo, "a", {"a.py": "x = 1\n"})
    branch(repo, "b", {"bad.txt": "boom\n"})
    branch(repo, "c", {"c.py": "x = 3\n"})
    ids = [make_item(e, "a", "a", ["a.py"]), make_item(e, "b", "b", ["bad.txt"], "bugfix"),
           make_item(e, "c", "c", ["c.py"])]
    b, rows = run(e, ids)
    assert b["failed"] == [ids[1]] and sorted(b["merged"]) == [ids[0], ids[2]], b
    assert len(rows) == 1 and rows[0]["outcome"] == "single_culprit", rows
    assert rows[0]["items"] == [ids[1]] and rows[0]["task_types"] == ["bugfix"] and not rows[0]["shared_file"], rows
    print("OK a lone failing item is a single_culprit")

    # 2. One item renames lib.old(), another adds a caller of it: each passes alone, together they fail.
    #    They claim different files, so no file lock could have kept them apart.
    e, repo = setup("pair")
    branch(repo, "ren", {"lib.py": "def new():\n    return 1\n"})
    branch(repo, "use", {"caller.py": "import lib\n\ndef run():\n    return lib.old()\n"})
    ids = [make_item(e, "rename", "ren", ["lib.py"], "refactor"), make_item(e, "caller", "use", ["caller.py"])]
    b, rows = run(e, ids)
    assert len(rows) == 1 and rows[0]["outcome"] == "interaction", rows
    assert sorted(rows[0]["items"]) == sorted(ids) and not rows[0]["shared_file"], rows
    assert sorted(rows[0]["task_types"]) == ["feature", "refactor"], rows
    # Handling is as before: the first merges alone, the second is the one blamed.
    assert b["merged"] == [ids[0]] and b["failed"] == [ids[1]], b
    d = e._batch_failure_counts(0)
    assert d["by_outcome"]["interaction"] == 1 and d["interaction_no_shared_file_share"] == 1.0, d
    assert e.optimize_data(24)["batch_failures"]["total"] == 1
    print("OK two items that pass alone and fail together are an interaction, with no shared file")


if __name__ == "__main__":
    main()
