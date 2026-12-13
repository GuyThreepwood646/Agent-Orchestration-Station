"""Capture wiring: a merged item records its change size and merge commit, a sent-back item its review
kind, and a Claude result event's turn count lands on the implementer session. Fake agents only."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import git_ops  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "capture-test")
PY = sys.executable


def force(fn, path, _):
    os.chmod(path, 0o700)   # git marks object files read-only on Windows
    fn(path)


def wait(e, cond, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.5)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:20]))


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def main():
    if os.path.exists(WORK):
        shutil.rmtree(WORK, onexc=force)
    repo = os.path.join(WORK, "repo")
    os.makedirs(repo)
    sh(repo, "git", "init", "-q", "-b", "main")
    for name in ("a", "b", "c"):
        open(os.path.join(repo, f"{name}.py"), "w").write(f"# module {name}\n")
    open(os.path.join(repo, "test_all.py"), "w").write(
        "import unittest\nimport a, b, c\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

    e = Engine(repo)
    cfg = e.cfg.data
    cfg["providers"]["fake"] = {"kind": "text", "cmd": [PY, os.path.join(HERE, "fake_agent.py"), "1"],
                                "prompt_via": "stdin", "local": False, "max_concurrent": 10}
    cfg["providers"]["fake-review"] = {"kind": "agent", "cmd": [PY, os.path.join(HERE, "fake_reviewer.py")],
                                       "plan_cmd": [PY, os.path.join(HERE, "fake_reviewer.py")],
                                       "prompt_via": "stdin", "local": False, "max_concurrent": 10}
    fake = {"provider": "fake", "model": "fake"}
    cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                               "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
    cfg["review"] = {"enabled": True, "provider": "fake-review", "model": "rev", "max_rounds_per_tier": 2}
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = False
    cfg["test_command"] = f'"{PY}" -m unittest -q test_all'
    cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
    cfg["auto_approve_plans"] = True
    e.cfg.update(cfg)

    merged = e.create_item("add fa", task_type="t", files=["a.py"])
    bounced = e.create_item("bad fb", task_type="t", files=["b.py"])     # reviewer sends back once, then accepts
    counted = e.create_item("turns add fc", task_type="t", files=["c.py"])

    wait(e, lambda: e.store.get("work_items", merged)["status"] == "ready")
    wait(e, lambda: e.store.get("work_items", counted)["status"] == "ready")
    wait(e, lambda: e.store.query("SELECT id FROM work_items WHERE parent_id=?", (bounced,)))
    child = e.store.query("SELECT id FROM work_items WHERE parent_id=?", (bounced,))[0]["id"]
    wait(e, lambda: e.store.get("work_items", child)["status"] == "ready")

    # Sent back: the review kind the fake reviewer gave is on the item that was sent back.
    sent = e.store.get("work_items", bounced)
    assert sent["status"] == "sent_back" and sent["review_kind"] == "tests", dict(sent)
    assert e.store.get("work_items", merged)["review_kind"] is None      # accepted: no kind

    # Turns: the implementer session's Claude result event carried num_turns 7.
    sess = e.store.get("sessions", e.store.get("work_items", counted)["session_id"])
    assert sess["turns"] == 7, dict(sess)
    assert sess["rate_limits"] == 0, dict(sess)                             # usage parsed, no rate limit seen

    bid = e.run_batch()
    wait(e, lambda: e.store.get("batches", bid)["status"] != "running")
    b = e.store.get("batches", bid)
    assert b["status"] == "done", open(b["log_path"]).read()
    assert merged in b["merged"], b

    row = e.store.get("work_items", merged)
    base_head = git_ops.rev(repo, e.cfg["base_branch"])
    assert row["diff_files"] >= 1 and row["diff_added"] > 0, dict(row)
    assert row["diff_removed"] == 0 and row["review_kind"] is None, dict(row)
    assert len(row["merge_sha"] or "") == 40 and row["merge_sha"] == base_head, (row["merge_sha"], base_head)
    print("merged:", row["diff_files"], "files", row["diff_added"], "added", row["diff_removed"], "removed")
    print("OK")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
