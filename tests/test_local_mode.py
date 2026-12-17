"""Local Mode: AOS never commits, merges, stashes or pushes in the user's repository; accepted work lands as
unstaged changes in the checkout. Fake text-mode agents, as in test_flow.py."""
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

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "localmode")


def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def wait(engine, cond, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.4)
    raise AssertionError("timed out; events:\n" + "\n".join(e["message"] for e in engine.state()["events"][:20]))


def fingerprint(repo):
    return {"log": sh(repo, "git", "log", "--oneline"), "head": sh(repo, "git", "rev-parse", "HEAD"),
            "branch": sh(repo, "git", "branch", "--list"), "stash": sh(repo, "git", "stash", "list"),
            "cached": sh(repo, "git", "diff", "--cached", "--name-only"),
            "refs": sh(repo, "git", "for-each-ref")}


def run_batch(e):
    bid = e.run_batch()
    wait(e, lambda: e.store.get("batches", bid)["status"] != "running")
    return bid, e.store.get("batches", bid)


def main():
    def force(fn, path, _):
        os.chmod(path, 0o700)
        fn(path)
    if os.path.exists(WORK):
        shutil.rmtree(WORK, onexc=force)
    repo = os.path.join(WORK, "repo")
    os.makedirs(repo)
    sh(repo, "git", "init", "-q", "-b", "main")
    for name in ("a", "b", "c"):
        open(os.path.join(repo, f"{name}.py"), "w", newline="\n").write(f"# module {name}\n")
    marker = os.path.join(WORK, "edit_now")
    # The test command also plays the user: when the marker exists it edits a.py in the checkout while the
    # batch's tests run, so the final apply finds a file that changed under it.
    open(os.path.join(repo, "check.py"), "w", newline="\n").write(
        "import os, sys\n"
        f"marker = {marker!r}\n"
        "if os.path.exists(marker):\n"
        "    os.remove(marker)\n"
        f"    open(os.path.join({repo!r}, 'a.py'), 'a', newline='\\n').write('# edited by the user\\n')\n"
        "import a, b, c\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

    e = Engine(repo)
    cfg = e.cfg.data
    cfg["providers"]["fake"] = {"kind": "text", "cmd": [sys.executable, os.path.join(HERE, "fake_agent.py"), "1"],
                                "prompt_via": "stdin", "local": False, "max_concurrent": 10}
    fake = {"provider": "fake", "model": "fake"}
    cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                               "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
    cfg["review"]["enabled"] = False
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = False
    cfg["test_command"] = f'"{sys.executable}" check.py'
    cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
    cfg["auto_approve_plans"] = True
    cfg["local_mode"] = True
    e.cfg.update(cfg)
    assert e.local_mode and e.state()["local_mode"] is True

    # (a) two items through a batch: history, branches and stash untouched; both changes unstaged.
    before = fingerprint(repo)
    i1 = e.create_item("add fa", task_type="t", files=["a.py"])
    i2 = e.create_item("add fb", task_type="t", files=["b.py"])
    wait(e, lambda: all(e.store.get("work_items", i)["status"] == "ready" for i in (i1, i2)))
    s1 = e.store.get("sessions", e.store.get("work_items", i1)["session_id"])
    assert s1["branch"] is None and os.path.isfile(e.patch_path(i1)), "item worktrees are detached, results are patches"
    assert "def fa()" in e.diff(i1), "diff(iid) reads the patch"
    bid, b = run_batch(e)
    assert b["status"] == "done", open(b["log_path"]).read()
    assert sorted(b["merged"]) == sorted([i1, i2]), b
    assert fingerprint(repo) == before, "nothing was committed, branched, staged or stashed"
    diff = sh(repo, "git", "diff", "--name-only").split()
    assert sorted(diff) == ["a.py", "b.py"], diff
    assert "def fa()" in open(os.path.join(repo, "a.py")).read() and "def fb()" in open(os.path.join(repo, "b.py")).read()
    for i in (i1, i2):
        assert e.store.get("work_items", i)["status"] == "applied"
    la = e.local_applied()
    assert la[0]["status"] == "applied" and {i["id"] for i in la[0]["items"]} == {i1, i2}, la
    assert la[0]["items"][0]["message"].startswith("add f") and la[0]["items"][0]["files"], la
    assert "local_applied" in e.state()
    assert not os.path.exists(os.path.join(e.cfg.worktree_root, "_integration", "x"))
    print("a ok")

    # (d) a second item started after the first was applied sees its change.
    i3 = e.create_item("add fc", task_type="t", files=["a.py"])
    wait(e, lambda: e.store.get("work_items", i3)["status"] == "ready")
    s3 = e.store.get("sessions", e.store.get("work_items", i3)["session_id"])
    assert "def fa()" in open(os.path.join(s3["worktree"], "a.py")).read(), "the worktree starts from your checkout"
    print("d ok")

    # (b) the user changes a.py while the batch runs: the batch holds and the checkout is left as it is.
    mid = fingerprint(repo)
    open(marker, "w").write("1")
    a_before = open(os.path.join(repo, "a.py"), newline="").read()
    bid2, b2 = run_batch(e)
    assert b2["status"] == "held", (b2["status"], open(b2["log_path"]).read())
    edited = open(os.path.join(repo, "a.py"), newline="").read()
    assert edited == a_before + "# edited by the user\n", "the checkout is exactly as the user left it"
    assert "def fc()" not in edited
    now = fingerprint(repo)
    assert now == mid, {k: (mid[k], now[k]) for k in now if now[k] != mid[k]}
    assert e.store.get("work_items", i3)["status"] == "held"
    held = [x for x in e.local_applied() if x["status"] == "held"]
    assert held and "a.py" in held[0]["held_files"], e.local_applied()
    card = [n for n in e.needs_you() if n["kind"] == "local_held"]
    assert card and [a["label"] for a in card[0]["acts"]] == ["Retry", "Drop"], card
    try:
        e.local_retry(bid2)
        raise AssertionError("retry must refuse while the edit is in the way")
    except ValueError as err:
        assert "a.py" in str(err)
    assert open(os.path.join(repo, "a.py"), newline="").read() == edited
    with open(os.path.join(repo, "a.py"), "w", newline="") as f:      # the user clears the way
        f.write(a_before)
    e.local_retry(bid2)
    assert "def fc()" in open(os.path.join(repo, "a.py")).read()
    assert e.store.get("work_items", i3)["status"] == "applied"
    assert fingerprint(repo) == mid
    assert not [n for n in e.needs_you() if n["kind"] == "local_held"]
    print("b ok")

    # (c) revert restores the checkout; it refuses when the files changed since.
    e.local_revert(bid2)
    assert open(os.path.join(repo, "a.py"), newline="").read() == a_before
    assert next(x for x in e.local_applied() if x["batch"] == bid2)["status"] == "reverted"
    assert e.store.get("work_items", i3)["status"] == "review"
    with open(os.path.join(repo, "a.py"), "w", newline="") as f:      # the user rewrote what batch 1 added
        f.write(a_before.replace("return 1", "return 99"))
    try:
        e.local_revert(bid)
        raise AssertionError("revert must refuse after a.py changed")
    except ValueError as err:
        assert "cannot be reverted" in str(err)
    with open(os.path.join(repo, "a.py"), "w", newline="") as f:
        f.write(a_before)
    bid_files = sh(repo, "git", "diff", "--name-only").split()
    assert sorted(bid_files) == ["a.py", "b.py"]
    print("c ok")

    # (f) a reverted item, accepted again, goes through the next batch from its patch alone.
    mid_f = fingerprint(repo)
    e.item_action(i3, "accept")
    assert e.store.get("work_items", i3)["status"] == "ready"
    assert not e.store.get("sessions", e.store.get("work_items", i3)["session_id"])["worktree"]
    bid3, b3 = run_batch(e)
    assert b3["status"] == "done", open(b3["log_path"]).read()
    assert "def fc()" in open(os.path.join(repo, "a.py")).read()
    assert e.store.get("work_items", i3)["status"] == "applied"
    assert fingerprint(repo) == mid_f
    print("f ok")

    # Turning Local Mode off keeps showing the batches and holds; retry, drop, revert and done still work.
    off = dict(e.cfg.data)
    off["local_mode"] = False
    e.cfg.update(off)
    st = e.state()
    assert st["local_mode"] is False and st["local_applied"], "applied batches show with the setting off"
    on = dict(e.cfg.data)
    on["local_mode"] = True
    e.cfg.update(on)
    assert e.local_mode

    # done: applied items are marked done and AOS's patches go.
    n = e.local_done()
    assert n == 3 and e.store.get("work_items", i1)["status"] == "merged" and not os.path.exists(e.patch_path(i1))
    assert fingerprint(repo)["head"] == before["head"]

    # (e) the guard refuses a planted write against the repository.
    for args in (("commit", "-m", "x", "--allow-empty"), ("stash", "push"), ("merge", "main"),
                 ("update-ref", "refs/heads/x", "HEAD"), ("push", "origin"), ("checkout", "-b", "x"),
                 ("reset", "--hard")):
        try:
            git_ops.git(repo, *args)
            raise AssertionError(f"git {args[0]} was not refused")
        except git_ops.LocalModeRefused:
            pass
    assert git_ops.git(repo, "status", "--short") is not None and git_ops.snapshot(repo)
    print("e ok")
    print("OK")


if __name__ == "__main__":
    main()
