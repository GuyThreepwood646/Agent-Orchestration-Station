"""End-to-end check with a fake text-mode agent: locks, parallel sessions, worktrees, batch bisect."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine, claims_overlap  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "e2e")


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def wait(engine, cond, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.5)
    raise AssertionError("timed out; events:\n" + "\n".join(e["message"] for e in engine.state()["events"][:20]))


def main():
    assert claims_overlap("src/a.py", "src/*.py")
    assert claims_overlap("src", "src/a.py")
    assert not claims_overlap("src/a.py", "src/b.py")
    assert not claims_overlap("docs/*.md", "src/*.py")

    def force(fn, path, _):
        os.chmod(path, 0o700)   # git marks object files read-only on Windows
        fn(path)
    if os.path.exists(WORK):
        shutil.rmtree(WORK, onexc=force)
    repo = os.path.join(WORK, "repo")
    os.makedirs(repo)
    sh(repo, "git", "init", "-q", "-b", "main")
    for name in ("a", "b", "c", "d"):
        open(os.path.join(repo, f"{name}.py"), "w").write(f"# module {name}\n")
    open(os.path.join(repo, "test_all.py"), "w").write(
        "import unittest\nimport a, b, c, d\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

    e = Engine(repo)
    cfg = e.cfg.data
    cfg["providers"]["fake"] = {"kind": "text", "cmd": [sys.executable, os.path.join(HERE, "fake_agent.py"), "2"],
                                "prompt_via": "stdin", "local": False, "max_concurrent": 10}
    fake = {"provider": "fake", "model": "fake"}
    cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                               "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
    cfg["review"]["enabled"] = False
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = False      # never reach a real orchestrator CLI
    cfg["test_command"] = f'"{sys.executable}" -m unittest -q test_all'
    cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
    cfg["auto_approve_plans"] = True
    e.cfg.update(cfg)

    i1 = e.create_item("add fa", task_type="t", files=["a.py"])
    i2 = e.create_item("add fa2", task_type="t", files=["a.py"])      # same file: must wait for i1 to merge
    i3 = e.create_item("break b", task_type="t", files=["b.py"])
    i4 = e.create_item("add fc", task_type="t", files=["c.py"])
    i5 = e.create_item("add fd", task_type="t", files=["d.py"])

    # Four start, the fifth is held by the lock on a.py. (That starts overlap is in test_start_hardening: on a busy
    # machine these short sessions may not.)
    wait(e, lambda: len([s for s in e.state()["sessions"] if s["worktree"]]) == 4)
    it2 = e.store.get("work_items", i2)
    assert it2["status"] == "queued" and "a.py is held by #%d" % i1 in it2["notes"], it2
    wts = {s["worktree"] for s in e.state()["sessions"]}
    assert len(wts) == 4 and all(os.path.isdir(w) for w in wts)

    wait(e, lambda: all(e.store.get("work_items", i)["status"] == "ready" for i in (i1, i3, i4, i5)))
    assert e.store.get("work_items", i2)["status"] == "queued"    # still held: i1 is not merged yet

    # A batch takes items in the order they finished, which varies; with #3 first it needs one test run more.
    for n, i in enumerate((i1, i3, i4, i5)):
        e.store.update("work_items", i, ready_at=n + 1)
    bid = e.run_batch()
    wait(e, lambda: e.store.get("batches", bid)["status"] != "running")
    b = e.store.get("batches", bid)
    print("batch", b["status"], "merged", b["merged"], "failed", b["failed"], "test runs", b["test_runs"])
    assert b["status"] == "done", open(b["log_path"]).read()
    assert sorted(b["merged"]) == sorted([i1, i4, i5]) and b["failed"] == [i3], b
    assert b["test_runs"] <= 6          # the base alone and one second run included
    log = subprocess.run(["git", "log", "--oneline", "main"], cwd=repo, capture_output=True, text=True).stdout
    assert "Merge #%d" % i1 in log and "Merge #%d" % i3 not in log

    # The broken item got a follow-up as new work; i2 now starts on top of the merged a.py.
    follow = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (i3,))
    assert follow and follow[0]["round"] == 2 and follow[0]["start_from"], follow
    assert follow[0]["tier_reason"] == "retry: tests failed in batch"
    wait(e, lambda: e.store.get("work_items", i2)["status"] == "ready")
    s2 = e.store.get("sessions", e.store.get("work_items", i2)["session_id"])
    assert "def fa()" in open(os.path.join(s2["worktree"], "a.py")).read()   # based on new main
    assert all(e.store.get("sessions", e.store.get("work_items", i)["session_id"])["worktree"] is None for i in (i1, i4, i5))
    print("OK")


if __name__ == "__main__":
    main()
