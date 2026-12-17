"""Pushing and syncing the base branch (the `remote` setting): a bare repository in .tmp is the remote.
Fake text-mode agents, as in test_flow.py. Nothing here touches a real remote.
Run: python tests/test_push_sync.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import config, git_ops, gitsync  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "pushsync")
ID = ["-c", "user.name=t", "-c", "user.email=t@t"]


def sh(cwd, *cmd):
    return subprocess.run(["git", *ID, *cmd] if cmd[0] != "git" else cmd, cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def wait(engine, cond, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(e["message"] for e in engine.state()["events"][:20]))


def force(fn, path, _):
    os.chmod(path, 0o700)       # git marks object files read-only on Windows
    fn(path)


class Scene:
    """A repository, its bare remote and a second clone (another person) in their own folder."""

    def __init__(self, name, push="off", sync="off", local=False):
        root = os.path.join(WORK, name)
        if os.path.exists(root):
            shutil.rmtree(root, onexc=force)
        self.root, self.repo = root, os.path.join(root, "repo")
        self.bare, self.other = os.path.join(root, "remote.git"), os.path.join(root, "other")
        os.makedirs(self.repo)
        sh(root, "git", "init", "-q", "--bare", "-b", "main", self.bare)
        sh(self.repo, "git", "init", "-q", "-b", "main")
        for n in ("a", "b", "z"):
            open(os.path.join(self.repo, f"{n}.py"), "w", newline="\n").write(f"# module {n}\n")
        sh(self.repo, "add", "-A")
        sh(self.repo, "commit", "-qm", "init")
        sh(self.repo, "remote", "add", "origin", self.bare)
        sh(self.repo, "push", "-q", "origin", "main")
        sh(root, "git", "clone", "-q", self.bare, self.other)
        e = self.e = Engine(self.repo)
        cfg = e.cfg.data
        cfg["providers"]["fake"] = {"kind": "text", "cmd": [sys.executable, os.path.join(HERE, "fake_agent.py"), "1"],
                                    "prompt_via": "stdin", "local": False, "max_concurrent": 10}
        fake = {"provider": "fake", "model": "fake"}
        cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                                   "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
        cfg["review"]["enabled"] = False
        cfg["routing_log"] = ""
        cfg["autonomy"]["consult_orchestrator"] = False
        cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
        cfg["auto_approve_plans"] = True
        cfg["local_mode"] = local
        cfg["remote"] = {"name": "origin", "push": push, "sync": sync}
        e.cfg.update(cfg)

    def remote_head(self):
        return sh(self.bare, "rev-parse", "main")

    def local_head(self):
        return sh(self.repo, "rev-parse", "main")

    def tracking(self):
        return sh(self.repo, "rev-parse", "refs/remotes/origin/main")

    def other_commits(self, name="z.py", text="# from another clone\n"):
        """Someone else adds a commit to the remote's main (this repository does not know yet)."""
        open(os.path.join(self.other, name), "a", newline="\n").write(text)
        sh(self.other, "add", "-A")
        sh(self.other, "commit", "-qm", "other: " + name)
        sh(self.other, "push", "-q", "origin", "main")
        return self.remote_head()

    def ready_item(self, title="add fa", files=("a.py",)):
        i = self.e.create_item(title, task_type="t", files=list(files))
        wait(self.e, lambda: self.e.store.get("work_items", i)["status"] == "ready")
        return i

    def batch(self):
        bid = self.e.run_batch()
        wait(self.e, lambda: self.e.store.get("batches", bid)["status"] != "running")
        return bid, self.e.store.get("batches", bid)

    def cards(self, *kinds):
        return [n for n in self.e.needs_you() if n["kind"] in kinds]


def case_a_push_off():
    s = Scene("a_off")
    before = s.remote_head()
    s.ready_item()
    bid, b = s.batch()
    assert b["status"] == "done", open(b["log_path"]).read()
    assert s.local_head() != before, "the batch should have landed locally"
    time.sleep(1.5)
    assert s.remote_head() == before, "push is off: the remote must not change"
    assert not s.cards("remote_push", "remote_failed", "remote_sync_hold")
    st = s.e.state()["remote"]
    assert (st["push"], st["sync"], st["ahead"], st["behind"], st["last_push"], st["error"]) == \
        ("off", "off", 0, 0, None, ""), st
    try:
        s.e.push_now()
        raise AssertionError("push_now must refuse while push is off")
    except ValueError as err:
        assert "off" in str(err), err
    print("OK (a) push off: remote unchanged")


def case_b_auto():
    s = Scene("b_auto", push="auto")
    s.ready_item()
    bid, b = s.batch()
    assert b["status"] == "done", open(b["log_path"]).read()
    wait(s.e, lambda: s.remote_head() == s.local_head())
    assert s.remote_head() == s.local_head()
    st = s.e.remote_status()
    assert st["ahead"] == 0 and st["last_push"], st
    assert not s.cards("remote_push", "remote_failed")
    # Only the base branch went up: item branches and tags never do
    assert sh(s.bare, "branch", "--list").replace("*", "").split() == ["main"], sh(s.bare, "branch", "--list")
    assert sh(s.bare, "tag", "--list") == ""
    print("OK (b) auto: the remote base equals the local base")


def case_c_ask():
    s = Scene("c_ask", push="ask")
    before = s.remote_head()
    s.ready_item()
    bid, b = s.batch()
    assert b["status"] == "done", open(b["log_path"]).read()
    wait(s.e, lambda: s.cards("remote_push"))
    card = s.cards("remote_push")[0]
    assert card["text"] == "Push 2 commits to origin/main", card["text"]          # the item's commit and the merge
    assert [a["label"] for a in card["acts"]] == ["Push", "Not now"] and card["act"] and card["decline"], card
    time.sleep(1.0)
    assert s.remote_head() == before, "ask: nothing is pushed until the user says so"
    out = s.e.push_now()
    assert out["ok"] and out["pushed"] == 2, out
    assert s.remote_head() == s.local_head()
    assert not s.cards("remote_push")
    try:
        s.e.push_now()
        raise AssertionError("nothing left to push")
    except ValueError as err:
        assert "nothing to push" in str(err), err
    print("OK (c) ask: a card, nothing pushed until push_now()")


def case_c2_ask_not_now():
    s = Scene("c2_ask", push="ask")
    s.ready_item()
    s.batch()
    wait(s.e, lambda: s.cards("remote_push"))
    s.e.remote_dismiss()
    assert not s.cards("remote_push"), "Not now hides the card for this head"
    print("OK (c2) ask: Not now hides the card")


def case_d_rejected():
    s = Scene("d_rejected", push="auto")
    s.ready_item()
    theirs = s.other_commits()                          # the remote moved; this repository has not fetched
    bid, b = s.batch()
    assert b["status"] == "done", open(b["log_path"]).read()
    wait(s.e, lambda: s.cards("remote_failed"))
    card = s.cards("remote_failed")[0]
    assert card["fail"] == "rejected" and "never forces" in card["text"], card
    assert [a["label"] for a in card["acts"]] == ["Retry", "Dismiss"] and card["act"] and card["decline"], card
    assert s.remote_head() == theirs, "a rejected push must leave the remote as it was (never force)"
    assert s.local_head() != theirs
    # Retry is the user's call, and is rejected the same way; nothing retries by itself
    out = s.e.push_now()
    assert out["ok"] is False and out["kind"] == "rejected", out
    assert s.remote_head() == theirs
    s.e.remote_dismiss()
    assert not s.cards("remote_failed")
    print("OK (d) rejected push: card shown, remote unchanged")


def case_e_sync():
    s = Scene("e_sync", sync="before-batch")
    s.ready_item()
    theirs = s.other_commits()
    assert s.local_head() != theirs
    bid, b = s.batch()
    assert b["status"] == "done", open(b["log_path"]).read()
    assert git_ops.is_ancestor(s.repo, theirs, "main"), "the local base was fast-forwarded to the remote's first"
    assert "# from another clone" in open(os.path.join(s.repo, "z.py")).read()
    assert "def fa()" in open(os.path.join(s.repo, "a.py")).read(), "and the item landed on top"
    parents = sh(s.repo, "log", "--first-parent", "--format=%H", "main").split()
    assert theirs in parents, "the remote's commit sits under the item's merge on the first-parent line"
    assert s.remote_head() == theirs, "sync alone never pushes"
    print("OK (e) sync: fast-forwarded, then the item landed on top")


def case_f_diverged():
    s = Scene("f_diverged", sync="before-batch")
    i = s.ready_item()
    open(os.path.join(s.repo, "b.py"), "a", newline="\n").write("# local commit\n")
    sh(s.repo, "add", "-A")
    sh(s.repo, "commit", "-qm", "local work")
    theirs = s.other_commits()
    local = s.local_head()
    bid, b = s.batch()
    assert b["status"] == "error", b
    assert s.local_head() == local and s.remote_head() == theirs, "a held batch changes nothing"
    assert s.e.store.get("work_items", i)["status"] == "ready"
    cards = s.cards("remote_sync_hold")
    assert len(cards) == 1 and not s.cards("batch_held"), s.e.needs_you()
    assert [a["label"] for a in cards[0]["acts"]] == ["Check again", "Turn sync off"], cards[0]
    assert cards[0]["act"] and cards[0]["decline"]
    assert s.e.remote_hold(), "auto batches wait while the hold stands"
    assert s.e.remote_check()["state"] == "diverged"
    s.e.remote_sync_off()
    assert not s.cards("remote_sync_hold") and s.e.cfg["remote"]["sync"] == "off"
    print("OK (f) diverged: the batch holds with its card and changes nothing")


def case_g_local_mode():
    s = Scene("g_local", push="auto", sync="before-batch", local=True)
    s.ready_item()
    theirs = s.other_commits()
    known = s.tracking()
    local = s.local_head()
    bid, b = s.batch()
    assert b["status"] == "done", open(b["log_path"]).read()
    time.sleep(1.5)
    assert s.remote_head() == theirs, "Local Mode never pushes"
    assert s.tracking() == known, "and never fetches"
    assert s.local_head() == local, "and moves no branch"
    st = s.e.state()["remote"]
    assert st["push"] == "off" and st["sync"] == "off", st
    assert not s.cards("remote_push", "remote_failed", "remote_sync_hold")
    try:
        s.e.push_now()
        raise AssertionError("push_now must refuse in Local Mode")
    except ValueError as err:
        assert "Local Mode" in str(err), err
    for fn in (lambda: gitsync.push(s.repo, "origin", "main"), lambda: gitsync.fetch(s.repo, "origin", "main")):
        try:
            fn()
            raise AssertionError("gitsync must refuse in Local Mode")
        except git_ops.LocalModeRefused:
            pass
    try:
        git_ops.git(s.repo, "push", "origin", "main")
        raise AssertionError("git_ops.git must refuse push in Local Mode")
    except git_ops.LocalModeRefused:
        pass
    print("OK (g) Local Mode: nothing fetched or pushed")


def case_h_units():
    # A push is exactly one fast-forward of the named branch: no force flag, no other ref, no tags
    seen = []
    real = gitsync._run
    gitsync._run = lambda repo, args, timeout=gitsync.TIMEOUT: (seen.append(args), (0, "", ""))[1]
    try:
        s = Scene("h_units")
        gitsync.push(s.repo, "origin", "main")
    finally:
        gitsync._run = real
    args = next(a for a in seen if a[0] == "push")
    assert args[-2:] == ["origin", "refs/heads/main:refs/heads/main"], args
    assert not [a for a in args if a.startswith(("--force", "-f", "--delete", "--mirror", "--all", "--tags", "--prune", "+", ":"))], args
    for bad_remote, bad_branch in [("--force", "main"), ("https://example.com/x.git", "main"), ("origin", "+main"),
                                   ("origin", "-d"), ("origin", ":main"), ("origin", "a b"), ("", "main")]:
        try:
            gitsync.push(s.repo, bad_remote, bad_branch)
            raise AssertionError(f"should refuse {bad_remote!r} {bad_branch!r}")
        except ValueError:
            pass
    for text, kind in [("! [rejected]        main -> main (fetch first)", "rejected"),
                       ("error: failed to push some refs ... non-fast-forward", "rejected"),
                       ("fatal: could not read Username for 'https://x': terminal prompts disabled", "auth"),
                       ("remote: Permission denied (publickey).", "auth"),
                       ("fatal: unable to access 'https://x/': Could not resolve host: x", "unreachable"),
                       ("timed out after 60 s", "unreachable"), ("remote: pre-receive hook declined", "other")]:
        assert gitsync.classify(text) == kind, (text, gitsync.classify(text))
    # remote is trusted config: a cloned repository's own value is replaced by the defaults
    gated = config.gate({**config.DEFAULTS, "remote": {"name": "origin", "push": "auto", "sync": "before-batch"}})
    assert gated["remote"] == {"name": "origin", "push": "off", "sync": "off"}, gated["remote"]
    assert config.DEFAULTS["remote"] == {"name": "origin", "push": "off", "sync": "off"}
    print("OK (h) push arguments, names, failure classes, trusted config")


def main():
    os.makedirs(WORK, exist_ok=True)
    for case in (case_a_push_off, case_b_auto, case_c_ask, case_c2_ask_not_now, case_d_rejected, case_e_sync,
                 case_f_diverged, case_g_local_mode, case_h_units):
        case()
    print("OK")


if __name__ == "__main__":
    main()
