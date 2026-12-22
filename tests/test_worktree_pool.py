"""Parked worktrees (git_ops.park_worktree / take_parked): a reused folder equals a fresh checkout after the last
item left an ignored file, a nested repository, a read-only file and an open merge; two takers never share a
folder; a broken pool folder falls back to a full checkout."""
import isolate  # noqa: F401
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import git_ops  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "wtpool")


def force(fn, path, _):
    os.chmod(path, stat.S_IWRITE)
    fn(path)


def sh(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


def listing(wt):
    out = {}
    for d, dirs, files in os.walk(wt):
        if ".git" in dirs:
            dirs.remove(".git")
        for n in files:
            if n == ".git" and d == wt:
                continue    # the pointer file names its own git dir
            p = os.path.join(d, n)
            out[os.path.relpath(p, wt)] = hashlib.sha1(open(p, "rb").read()).hexdigest()
    return out


shutil.rmtree(WORK, ignore_errors=True, onerror=force)
if os.path.exists(WORK):
    subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", WORK], capture_output=True)
repo, root = os.path.join(WORK, "repo"), os.path.join(WORK, "wts")
os.makedirs(repo)
os.makedirs(root)
sh(repo, "init", "-q", "-b", "main")
for k, v in (("user.name", "t"), ("user.email", "t@t")):
    sh(repo, "config", k, v)
open(os.path.join(repo, ".gitignore"), "w").write("*.cache\n")
open(os.path.join(repo, "a.txt"), "w").write("one\n")
sh(repo, "add", "-A")
sh(repo, "commit", "-qm", "base")
sh(repo, "checkout", "-qb", "other")
open(os.path.join(repo, "a.txt"), "w").write("two\n")
sh(repo, "commit", "-qam", "other")
sh(repo, "checkout", "-q", "main")
git_ops.ensure_repo(repo)

# the last item: a change, an ignored file, a nested repository, a read-only file, an open merge
w1 = os.path.join(root, "s1-item1")
git_ops.add_worktree(repo, w1, "agent/1", "main")
open(os.path.join(w1, "x.cache"), "w").write("junk")
nested = os.path.join(w1, "nest")
os.makedirs(nested)
sh(nested, "init", "-q")
open(os.path.join(w1, "ro.txt"), "w").write("ro")
os.chmod(os.path.join(w1, "ro.txt"), stat.S_IREAD)
subprocess.run(["git", "merge", "--no-commit", "--no-ff", "other"], cwd=w1, capture_output=True)   # conflicts
why = git_ops.release_worktree(repo, w1, root, 2, "agent/1")
assert not why, why
assert not os.path.exists(w1) and len(git_ops.pool_dirs(root)) == 1

# a reused folder is what a fresh checkout gives
w2 = os.path.join(root, "s2-item2")
assert git_ops.take_parked(repo, root, w2, "agent/2", "main") == (True, "")
fresh = os.path.join(root, "fresh")
git_ops.add_worktree(repo, fresh, "agent/fresh", "main")
assert sh(w2, "status", "--porcelain", "--ignored") == "" and sh(w2, "branch", "--show-current").strip() == "agent/2"
assert listing(w2) == listing(fresh), (listing(w2), listing(fresh))
assert not git_ops.pool_dirs(root)

# two starts at once never share a folder
for n in (3, 4):
    git_ops.add_worktree(repo, os.path.join(root, f"s{n}-item{n}"), f"agent/{n}", "main")
    why = git_ops.park_worktree(repo, os.path.join(root, f"s{n}-item{n}"), root, 2)
    assert not why, why
got = []
whys = []
def take(n):
    ok, why = git_ops.take_parked(repo, root, os.path.join(root, f"s{n}-item{n}"), f"agent/{n}", "main")
    got.append(ok)
    whys.append(why)
ts = [threading.Thread(target=take, args=(n,)) for n in (5, 6, 7)]
# a prune on another thread while the folders move must not cost anyone a folder
ts.append(threading.Thread(target=lambda: [git_ops.prune(repo) for _ in range(20)]))
[t.start() for t in ts]
[t.join() for t in ts]
assert sorted(got) == [False, True, True], (got, whys)
assert len({os.path.realpath(os.path.join(root, f"s{n}-item{n}")) for n in (5, 6, 7) if os.path.isdir(
    os.path.join(root, f"s{n}-item{n}"))}) == 2

# two starts in the same second both reuse a parked folder (a git probe inside a pool folder used to block the
# other start's move); each leaves its seconds per step
kept_infos = []
for rnd in range(int(os.environ.get("AOS_POOL_ROUNDS", "4"))):
    for n in (20, 21):
        git_ops.add_worktree(repo, os.path.join(root, f"s{n}-item{n}"), f"agent/{n}-{rnd}", "main")
        assert not git_ops.park_worktree(repo, os.path.join(root, f"s{n}-item{n}"), root, 2)
    res, infos, gate = {}, {}, threading.Barrier(2)
    # a git call whose directory is a pool folder leaves a child process there for a while, as a slow probe
    # does on a loaded machine: on Windows that child blocks the move of the folder
    sleepers, real_git0 = [], git_ops.git
    def probing_git(cwd, *a, **k):
        if os.path.basename(os.path.normpath(str(cwd))).startswith("_pool-"):
            sleepers.append(subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"], cwd=cwd))
        return real_git0(cwd, *a, **k)
    git_ops.git = probing_git
    def both(n):
        infos[n] = {}
        gate.wait()
        res[n] = git_ops.take_parked(repo, root, os.path.join(root, f"s{n}-item{n}"), f"agent/{n}-r{rnd}", "main",
                                     info=infos[n])
    ts = [threading.Thread(target=both, args=(n,)) for n in (22, 23)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    git_ops.git = real_git0
    [p.kill() for p in sleepers]
    [p.wait() for p in sleepers]
    assert res == {22: (True, ""), 23: (True, "")}, (rnd, res)
    for n in (22, 23):
        kept_infos.append(infos[n])
        git_ops.remove_worktree(repo, os.path.join(root, f"s{n}-item{n}"), f"agent/{n}-r{rnd}")
    assert not git_ops.pool_dirs(root)

assert all(i["pool"].startswith("_pool-") and all(
    k in i for k in ("move_s", "switch_s", "clean_s", "lfs_s", "pristine_s")) for i in kept_infos), kept_infos

# a move that fails leaves a sound pool folder in the pool, ready for the next start; the whole error is kept
git_ops.add_worktree(repo, os.path.join(root, "s24-item24"), "agent/24", "main")
assert not git_ops.park_worktree(repo, os.path.join(root, "s24-item24"), root, 2)
real_git = git_ops.git
def refuse_move(cwd, *a, **k):
    if a[:2] == ("worktree", "move"):
        raise git_ops.GitError("git worktree move failed:\n" + "x" * 400)
    return real_git(cwd, *a, **k)
git_ops.git = refuse_move
try:
    info = {}
    ok, why = git_ops.take_parked(repo, root, os.path.join(root, "s25-item25"), "agent/25", "main", info=info)
finally:
    git_ops.git = real_git
assert not ok and "x" * 400 in why and len(git_ops.pool_dirs(root)) == 1 and "move_s" in info, (ok, why, info)
assert git_ops.take_parked(repo, root, os.path.join(root, "s25-item25"), "agent/25", "main") == (True, "")
git_ops.remove_worktree(repo, os.path.join(root, "s25-item25"), "agent/25")

# a broken pool folder: no checkout from it, the caller falls back to a full one
git_ops.add_worktree(repo, os.path.join(root, "s8-item8"), "agent/8", "main")
assert not git_ops.park_worktree(repo, os.path.join(root, "s8-item8"), root, 2)
pool = git_ops.pool_dirs(root)[0]
shutil.rmtree(os.path.join(pool, ".git"), onerror=force) if os.path.isdir(os.path.join(pool, ".git")) else os.remove(
    os.path.join(pool, ".git"))
w9 = os.path.join(root, "s9-item9")
assert git_ops.take_parked(repo, root, w9, "agent/9", "main")[0] is False and not os.path.exists(w9)
assert git_ops.sweep_pool(repo, root, 0) == 1       # the unreadable folder is swept
git_ops.add_worktree(repo, w9, "agent/9", "main")
assert os.path.exists(os.path.join(w9, "a.txt"))
# one broken folder does not end the search: the next parked folder is used
for n in (10, 11):
    git_ops.add_worktree(repo, os.path.join(root, f"s{n}-item{n}"), f"agent/{n}", "main")
    why = git_ops.park_worktree(repo, os.path.join(root, f"s{n}-item{n}"), root, 2)
    assert not why, why
os.remove(os.path.join(git_ops.pool_dirs(root)[0], ".git"))
assert git_ops.take_parked(repo, root, os.path.join(root, "s12-item12"), "agent/12", "main") == (True, "")
assert git_ops.sweep_pool(repo, root, 0) == 1

# a failure after the switch removes the branch this call made, so the full checkout can use the name
git_ops.add_worktree(repo, os.path.join(root, "s15-item15"), "agent/15", "main")
assert not git_ops.park_worktree(repo, os.path.join(root, "s15-item15"), root, 2)
real = git_ops._pristine
git_ops._pristine = lambda p: False
try:
    assert git_ops.take_parked(repo, root, os.path.join(root, "s16-item16"), "agent/16", "main")[0] is False
finally:
    git_ops._pristine = real
git_ops.add_worktree(repo, os.path.join(root, "s16-item16"), "agent/16", "main")
git_ops.sweep_pool(repo, root, 0)

# a branch that already exists is refused, not reset, and is not deleted
git_ops.add_worktree(repo, os.path.join(root, "s13-item13"), "agent/13", "main")
assert not git_ops.park_worktree(repo, os.path.join(root, "s13-item13"), root, 2)
sh(repo, "branch", "agent/dup", "other")
assert git_ops.take_parked(repo, root, os.path.join(root, "s14-item14"), "agent/dup", "main")[0] is False
assert sh(repo, "rev-parse", "agent/dup").strip() == sh(repo, "rev-parse", "other").strip()

# a lane checkout that meets a file still held succeeds on a later try; one that always fails raises after three
# tries with the last git error unchanged; a Local Mode refusal is raised at once (the wait is cut short here)
lane = os.path.join(root, "_lane-test")
sh(repo, "worktree", "add", "-q", "--detach", lane, "main")
real_git2 = git_ops.git
def held_checkouts(n_fail, refusal=False):
    calls = []
    def g(cwd, *a, **k):
        if a[:4] == ("checkout", "-q", "-f", "-B"):
            calls.append(a)
            if len(calls) <= n_fail:
                if refusal:
                    raise git_ops.LocalModeRefused("Local Mode: refused")
                raise git_ops.GitError(f"git checkout failed: file held, try {len(calls)}")
        return real_git2(cwd, *a, **k)
    return g, calls
git_ops.LANE_WAIT_S = 0.01
try:
    git_ops.git, calls = held_checkouts(2)
    git_ops.add_worktree(repo, lane, "agent/lane-a", "main")
    assert len(calls) == 3 and sh(lane, "branch", "--show-current").strip() == "agent/lane-a", calls
    git_ops.git, calls = held_checkouts(99)
    try:
        git_ops.add_worktree(repo, lane, "agent/lane-b", "main")
        raise AssertionError("a lane that always fails did not raise")
    except git_ops.GitError as e:
        assert len(calls) == 3 and str(e) == "git checkout failed: file held, try 3", (len(calls), str(e))
    git_ops.git, calls = held_checkouts(99, refusal=True)
    try:
        git_ops.add_worktree(repo, lane, "agent/lane-c", "main")
        raise AssertionError("a Local Mode refusal did not raise")
    except git_ops.LocalModeRefused:
        assert len(calls) == 1, calls
finally:
    git_ops.git, git_ops.LANE_WAIT_S = real_git2, 1.0
shutil.rmtree(WORK, ignore_errors=True, onerror=force)
print("ok")
