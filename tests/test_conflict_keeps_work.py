"""A merge conflict keeps the item's work: AOS merges the base into the kept branch, the merge is finished
with both parents, and the change reviewed holds only the item's own work. Redos after a conflict are
limited by batch.conflict_rounds. Run: python tests/test_conflict_keeps_work.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import git_ops  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "conflict_keeps_work")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
ID = ["-c", "user.name=t", "-c", "user.email=t@t"]


def git(cwd, *a):
    return subprocess.run(["git", *ID, *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def write(cwd, name, text):
    with open(os.path.join(cwd, name), "w", newline="\n") as f:
        f.write(text)


git(repo, "init", "-q", "-b", "main")
write(repo, "a.py", "one\ntwo\nthree\n")
write(repo, "z.py", "z\n")
git(repo, "add", "-A")
git(repo, "commit", "-qm", "init")
e = Engine(repo)
e.stop()
e.stopped = False
e.cfg.data["batch"]["auto"] = False

write(repo, "a.py", "ONE theirs\ntwo\nthree\n")
write(repo, "c.py", "c\n")
git(repo, "add", "-A")
git(repo, "commit", "-qm", "#2 other title")

# While a merge is open, git (not a stored value) says where the item's own change starts.
git_ops.add_worktree(repo, os.path.join(WORK, "wt1"), "agent/1-mine", "main~1")
wt1 = os.path.join(WORK, "wt1")
write(wt1, "a.py", "ONE mine\ntwo\nthree\n")
git_ops.commit_all(wt1, "#1 mine")
item = e.create_item("mine", "do it", "feature", ["a.py"], status="proposed")
item = e.store.get("work_items", item)
e._merge_base_for_attempt(item, 7, wt1)
assert "<<<<<<<" in open(os.path.join(wt1, "a.py")).read() and git_ops.merge_in_progress(wt1)
assert "a.py: #2 other title" in e.store.get("work_items", item["id"])["description"]
assert e._restore_ref(wt1, {"id": 99, "base_commit": "x"}) == git(repo, "rev-parse", "main")

# A resolution that equals the branch's own side still becomes the merge commit.
git_ops.add_worktree(repo, os.path.join(WORK, "wt2"), "agent/3-same", "main~1")
wt2 = os.path.join(WORK, "wt2")
write(wt2, "a.py", "ONE same\ntwo\nthree\n")
write(wt2, "c.py", "c\n")       # the same file the base has: the merge changes nothing else
git_ops.commit_all(wt2, "#3 same")
files, _ = git_ops.merge_in(wt2, "main")
assert files == ["a.py"]
git(wt2, "checkout", "--ours", "a.py")
assert git_ops.commit_all(wt2, "#3 same") and not git_ops.merge_in_progress(wt2)

# The limit: one redo, then the item stays "conflict" and the orchestrator is asked.
e.cfg.data["batch"]["conflict_rounds"] = 1
asked, redone = [], []
e._consult = lambda it, situation, detail: asked.append(situation)
e._next_attempt = lambda it, why, extra, start, **kw: redone.append(start)
sess = {"id": 9, "worktree": None, "branch": "agent/1-mine"}
e._redo_after_conflict(item, sess, 1)
assert redone == ["agent/1-mine"] and not asked
e._redo_after_conflict(item, sess, 2)
assert len(redone) == 1 and asked == ["exhausted"]
assert e.store.get("work_items", item["id"])["status"] == "conflict"
# End to end with a fake agent: two items change the same line, the batch merges one and the other
# conflicts; the same conversation resumes in the same worktree with the merge open, asks a question,
# is answered, resolves it, and merges. Both changes are on main; the item's reviewed files are its own.
import time  # noqa: E402

def wait(cond, what, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out: " + what + f"\n{consulted}\n" + "\n".join(x["message"] for x in e2.state()["events"][:25]))

repo2, CALLS = os.path.join(WORK, "repo2"), os.path.join(WORK, "calls")
os.makedirs(repo2)
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS
git(repo2, "init", "-q", "-b", "main")
write(repo2, "a.py", "top\nmid\nbottom\n")
git(repo2, "add", "-A")
git(repo2, "commit", "-qm", "init")
e2 = Engine(repo2)
consulted = []
e2._consult = lambda it, situation, detail: consulted.append((it["id"], situation, detail[:300]))
c = e2.cfg.data
agent = [sys.executable, os.path.join(HERE, "fake_conflicter.py")]
c["providers"]["fake"] = {"kind": "agent", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin", "local": False,
                          "max_concurrent": 10, "resume_args": ["--resume", "{conv}"]}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": "fake", "model": "m"} for t in ("cheap", "mid", "top")}}}
c["review"] = {"enabled": False}
c["batch"]["auto"] = False
c["enforce_file_locks"] = False
c["test_command"] = f'"{sys.executable}" -c "pass"'
c["allowed_test_prefixes"] = ["python"]
e2.cfg.update(c)
get = lambda i: e2.store.get("work_items", i)
alpha = e2.create_item("alpha", task_type="t", files=["a.py", "alpha_only.py"])
beta = e2.create_item("beta", task_type="t", files=["a.py", "b.py"])
wait(lambda: get(alpha)["status"] == "ready" and get(beta)["status"] == "ready", "both ready")


def run_batch(ids):
    for i in ids:
        e2.store.update("work_items", i, status="merging")
    bid = e2.store.insert("batches", status="running", items=ids, started=time.time())
    e2.batch_lock.acquire()
    e2._batch(bid, [get(i) for i in ids])


run_batch([alpha, beta])
assert get(alpha)["status"] == "merged" and get(beta)["status"] == "retried"
kid = e2.store.query("SELECT id FROM work_items WHERE parent_id=?", (beta,))[0]["id"]
wait(lambda: get(kid)["status"] == "needs_input", "the resumed session asks while the merge is open")
e2.answer_item(get(kid), "Keep both.")
wait(lambda: get(kid)["status"] == "ready", "answered, resolved")
calls = [json.load(open(os.path.join(CALLS, f))) for f in sorted(os.listdir(CALLS), key=lambda x: int(x[5:-5]))]
beta_calls = [x for x in calls if re.search(r"## Work item #\d+: beta", x["brief"])]
assert len(beta_calls) == 3 and len({os.path.normcase(x["cwd"]) for x in beta_calls}) == 1, beta_calls
assert all("--resume" in x["argv"] for x in beta_calls[1:])
final = e2.store.get("sessions", get(kid)["session_id"])
assert sorted(final["touched"]) == ["a.py", "b.py"], final["touched"]            # not alpha_only.py
run_batch([kid])
assert get(kid)["status"] == "merged"
assert git(repo2, "show", "main:a.py") == "A and B\nmid\nbottom" and git(repo2, "ls-files").split() == \
    ["a.py", "alpha_only.py", "b.py"]

e2.stop()
print("ok")
