"""Untracked files in the main checkout in the way of a batch's merge (VGAC writes its output there and
into an item's branch both): the batch waits with a short Needs you entry, "clear" deletes the files the
merge brings unchanged and stashes the rest, and with batch.clear_untracked on batches do it themselves."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "untracked")
PY = sys.executable


def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def wait(cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
sh(repo, "git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
sh(repo, "git", "add", "-A")
sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
c = e.cfg.data
c["providers"]["fake"] = {"kind": "text", "cmd": [PY, os.path.join(HERE, "fake_agent.py"), "0.2"],
                          "prompt_via": "stdin", "local": False, "max_concurrent": 10}
f = {"provider": "fake", "model": "m"}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.1, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {"cheap": f, "mid": f, "top": f}}}
c["orchestrator"] = {"provider": "fake", "model": "m"}
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
e.cfg.update(c)
assert e.cfg["batch"]["clear_untracked"] is False


def ready_item(name):
    iid = e.create_item(f"add {name}", "", "t", [f"sub/{name}.py"])
    wait(lambda: e.store.get("work_items", iid)["status"] == "ready")
    wt = e.store.get("sessions", e.store.get("work_items", iid)["session_id"])["worktree"]
    return iid, open(os.path.join(wt, "sub", f"{name}.py"), "rb").read()


def run():
    bid = e.run_batch()
    wait(lambda: e.store.get("batches", bid)["status"] != "running")
    return e.store.get("batches", bid)


def put(name, data):
    os.makedirs(os.path.join(repo, "sub"), exist_ok=True)
    open(os.path.join(repo, "sub", f"{name}.py"), "wb").write(data)


# 1. One file the merge brings unchanged, one that differs: the batch waits, and says so briefly.
i1, b1 = ready_item("one")
i2, b2 = ready_item("two")
put("one", b1)
put("two", b"# not what the merge brings\n")
b = run()
assert b["status"] == "error", b
assert e.held_untracked == {"target": e.held_untracked["target"], "same": ["sub/one.py"], "differ": ["sub/two.py"]}
assert {e.store.get("work_items", i)["status"] for i in (i1, i2)} == {"ready"}
n = [x for x in e.needs_you() if x["kind"].startswith("batch")]
assert len(n) == 1 and n[0]["kind"] == "batch_untracked" and n[0]["n_same"] == 1 and n[0]["n_differ"] == 1, n
assert len(n[0]["text"]) < 300 and not n[0]["auto"], n[0]["text"]

# 2. While held, auto-batch does not rerun the batch.
e.cfg.data["batch"]["auto"] = True
e.batch_hold = None
e.maybe_auto_batch()
assert len(e.store.query("SELECT id FROM batches")) == 1
e.cfg.data["batch"]["auto"] = False

# 3. Clear: the same file is deleted, the different one stashed; the next batch merges both.
done = e.settle_checkout("clear")
assert "removed 1" in done and "stashed 1" in done, done
assert not os.path.exists(os.path.join(repo, "sub", "one.py")) and not os.path.exists(os.path.join(repo, "sub", "two.py"))
assert "untracked files in the way" in sh(repo, "git", "stash", "list")
assert not e.held_untracked and not [x for x in e.needs_you() if x["kind"].startswith("batch")]
b = run()
assert b["status"] == "done" and sorted(b["merged"]) == sorted([i1, i2]), b
assert open(os.path.join(repo, "sub", "one.py"), "rb").read() == b1

# 4. With clear_untracked on, a batch clears them itself and merges.
i3, b3 = ready_item("three")
put("three", b3)
assert e.set_clear_untracked(True) == ""
assert e.cfg["batch"]["clear_untracked"] is True
b = run()
assert b["status"] == "done" and b["merged"] == [i3], b
assert not e.held_untracked

# 5. Ticking the box while held clears at once.
e.set_clear_untracked(False)
i4, b4 = ready_item("four")
put("four", b4)
assert run()["status"] == "error" and e.held_untracked
assert "removed 1" in e.set_clear_untracked(True)
assert not e.held_untracked and not e.batch_hold
assert run()["merged"] == [i4]

e.stop() if hasattr(e, "stop") else None
print("ok")
