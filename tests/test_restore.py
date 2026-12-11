"""Checks the coordinator's file restores: tool-generated files (guard.revert_generated) put back before a
session's work is committed, RESTORE: lines in an agent's report, and the orchestrator's "restore" answer
for an item waiting in its worktree."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import git_ops  # noqa: E402
from aos.engine import Engine, _restore_requests  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "restore")


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def read(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as f:
        return f.read()


# 1. RESTORE: lines.
assert _restore_requests("Done.\nRESTORE: `.vscode/settings.json`.\n- RESTORE: a.txt, b/c.txt") == \
    [".vscode/settings.json", "a.txt", "b/c.txt"]
assert _restore_requests("Nothing to restore here.") == []

if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
sh(repo, "git", "init", "-q", "-b", "main")
write(repo, ".vscode/settings.json", '{"dotnet.defaultSolution": "Game.slnx"}\n')
write(repo, "a.py", "# a\n")
write(repo, "keep.txt", "keep\n")
sh(repo, "git", "add", "-A")
sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
e.set_paused(True)
c = e.cfg.data
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {"cheap": {"provider": "x", "model": "m"}}}}
c["routing_log"] = ""
e.cfg.update(c)
assert ".vscode/settings.json" in e.cfg["guard"]["revert_generated"]

wt = os.path.join(WORK, "wt")
sh(repo, "git", "worktree", "add", "-q", "-b", "aos/s1", wt, "main")
base = git_ops.rev(repo, "main")
iid = e.create_item("flora", "", "t", ["a.py"], status="proposed")
sid = e.store.insert("sessions", role="implementer", work_item_id=iid, provider="x", model="m", status="done",
                     worktree=wt, branch="aos/s1", base_commit=base)
e.store.update("work_items", iid, session_id=sid)

# 2. Before commit: the generated file goes back, the agent's RESTORE: request goes back, a new file
#    the agent asked to drop is removed, and its real work stays.
write(wt, ".vscode/settings.json", '{"dotnet.defaultSolution": "_lane.slnx"}\n')
write(wt, "a.py", "# a\ndef f():\n    return 1\n")
write(wt, "keep.txt", "changed by a tool\n")
write(wt, "junk.txt", "stray\n")
item, s = e.store.get("work_items", iid), e.store.get("sessions", sid)
done = e._restore_for(item, wt, s, "Did it.\nRESTORE: keep.txt, junk.txt")
assert sorted(done) == [".vscode/settings.json", "junk.txt", "keep.txt"], done
assert "Game.slnx" in read(wt, ".vscode/settings.json")
assert read(wt, "keep.txt") == "keep\n" and not os.path.exists(os.path.join(wt, "junk.txt"))
assert "return 1" in read(wt, "a.py")
git_ops.commit_all(wt, "work")
assert git_ops.changed_since(wt, base) == ["a.py"], git_ops.changed_since(wt, base)

# 3. An item that claims the generated file keeps its change.
e.store.update("work_items", iid, files=json.dumps(["a.py", ".vscode/**"]))
write(wt, ".vscode/settings.json", '{"wanted": true}\n')
assert e._restore_for(e.store.get("work_items", iid), wt, s, "") == []
git_ops.git(wt, "checkout", "--", ".vscode/settings.json")
e.store.update("work_items", iid, files=json.dumps(["a.py"]))

# 4. Paths outside the worktree, or under .git, are never touched.
assert git_ops.restore_paths(wt, base, ["../repo/a.py", "/etc/x", ".git/config"]) == []

# 5. The orchestrator's "restore" answer for an item waiting on a question: an earlier commit on the
#    branch changed the generated file; the coordinator restores it, commits, and sends it to review.
write(wt, ".vscode/settings.json", '{"dotnet.defaultSolution": "_lane.slnx"}\n')
git_ops.commit_all(wt, "earlier attempt, swept in by a tool")
e.store.update("work_items", iid, status="needs_input", review="Please restore .vscode/settings.json")
e._apply_consult(e.store.get("work_items", iid), "question", "q", "restore", "tool churn",
                 {"files": [".vscode/settings.json"]})
item = e.store.get("work_items", iid)
assert item["status"] == ("review" if e.cfg["review"]["enabled"] else "ready"), item["status"]
assert "Restored .vscode/settings.json" in item["notes"], item["notes"]
assert git_ops.changed_since(wt, base) == ["a.py"], git_ops.changed_since(wt, base)
assert not git_ops.status_files(wt), git_ops.status_files(wt)

# 6. A restore that cannot do anything leaves the item with you, not silently moved on.
e.store.update("work_items", iid, status="needs_input", review="q")
try:
    e.restore_item_files(e.store.get("work_items", iid), ["../outside.txt"], "x")
    raise AssertionError("restored a path outside the worktree")
except ValueError:
    pass
assert e.store.get("work_items", iid)["status"] == "needs_input"

e.stop()
print("test_restore: all checks passed")
