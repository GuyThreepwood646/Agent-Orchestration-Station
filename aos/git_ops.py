"""Thin git helpers: worktrees, commits, merges, changed files."""
import json
import os
import shutil
import subprocess
import threading
import time

import psutil

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IDENT = ["-c", "user.name=aos", "-c", "user.email=aos@localhost"]


class GitError(RuntimeError):
    pass


class LocalModeRefused(GitError):
    """A git write against a repository in Local Mode, where AOS never writes to the user's repository."""


# Repositories in Local Mode (normalised paths). git() refuses writes against them, so a code path that
# forgot Local Mode fails loudly instead of committing in the user's checkout.
_LOCAL = set()
_LOCAL_LOCK = threading.Lock()
# Git commands that change the user's refs, index, stash or remote. The ones AOS needs against a
# Local Mode repository (worktree add/remove, apply, diff, status, rev-parse) are not here.
LOCAL_DENY = ("commit", "merge", "stash", "update-ref", "push", "checkout", "switch", "reset", "restore", "rebase",
              "cherry-pick", "revert", "pull", "clean", "add", "rm", "mv", "am")


# `git worktree move` renames the folder and then updates its admin entry; a `git worktree prune` between the
# two sees a missing folder and deletes the entry. Every move and prune therefore runs under this one lock.
# Slow work (walks, cleans, checkouts) stays outside it.
WT_ADMIN_LOCK = threading.RLock()


def prune(repo):
    with WT_ADMIN_LOCK:
        git(repo, "worktree", "prune", check=False)


def _norm(path):
    return os.path.normcase(os.path.abspath(path))


def set_local_mode(repo, on):
    with _LOCAL_LOCK:
        (_LOCAL.add if on else _LOCAL.discard)(_norm(repo))


def in_local_mode(repo):
    return _norm(repo) in _LOCAL


def local_refusal(cwd, args, env=None):
    """The reason a git call is refused in Local Mode, or ''."""
    if not _LOCAL or _norm(cwd) not in _LOCAL or not args:
        return ""
    verb = args[0]
    if verb == "-c" or verb.startswith("-"):
        rest = [a for a in args if not a.startswith("-")]
        verb = rest[0] if rest else ""
    sub = args[1] if len(args) > 1 else ""
    if env and env.get("GIT_INDEX_FILE") and verb in ("add", "commit-tree"):
        return ""                                   # a private temporary index: the repository is untouched
    if verb == "commit-tree":
        return ""                                   # writes one dangling object, moves nothing
    if verb == "stash" and sub == "create":
        return ""
    if verb == "branch" and len(args) > 1 and not any(
            x in ("--list", "--show-current", "-l", "-a", "-r", "-v", "--contains", "--merged") for x in args[1:]):
        return "branch"
    if verb in LOCAL_DENY:
        return verb
    if verb == "worktree" and sub in ("move", "lock", "unlock"):
        return "worktree " + sub
    return ""


def git(cwd, *args, check=True, ident=False, input=None, env=None):
    refused = local_refusal(cwd, args, env)
    if refused:
        raise LocalModeRefused(f"Local Mode: AOS never runs git {refused} in your repository "
                               f"(git {' '.join(args)} in {cwd})")
    cmd = ["git", *(IDENT if ident else []), *args]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", input=input,
                       errors="replace", creationflags=NO_WINDOW,
                       env=({**os.environ, **env} if env else None))
    if check and p.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed in {cwd}:\n{p.stderr.strip() or p.stdout.strip()}")
    return p.stdout.strip() if check else p


def has_identity(cwd):
    return bool(git(cwd, "config", "user.email", check=False).stdout.strip())


# Each session's scratch folder inside its worktree: screenshots, logs and temporary files. Never committed.
SCRATCH_DIR = ".aos-scratch"


def ensure_repo(repo):
    if git(repo, "rev-parse", "--is-inside-work-tree", check=False).stdout.strip() != "true":
        raise GitError(f"{repo} is not a git repository")
    if git(repo, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode != 0:
        raise GitError(f"{repo} has no commits yet. Make a first commit, then open it again.")
    common = git(repo, "rev-parse", "--git-common-dir")
    common = common if os.path.isabs(common) else os.path.join(repo, common)
    excl = os.path.join(common, "info", "exclude")
    os.makedirs(os.path.dirname(excl), exist_ok=True)
    existing = open(excl, encoding="utf-8").read() if os.path.exists(excl) else ""
    add = [p for p in (".aos/", ".aos-task.md", ".agents/plugins/aos-guard/", SCRATCH_DIR + "/")
           if p not in existing.split()]
    if add:
        with open(excl, "a", encoding="utf-8") as f:
            f.write(("\n" if existing and not existing.endswith("\n") else "") + "\n".join(add) + "\n")


def rev(repo, ref):
    return git(repo, "rev-parse", ref)


def current_branch(repo):
    return git(repo, "rev-parse", "--abbrev-ref", "HEAD")


# Unity folders a lane keeps even when a project forgot to ignore them.
LANE_KEEP = ["-e", "Library", "-e", "Temp", "-e", "Logs", "-e", "UserSettings", "-e", "obj"]


def is_lane(path):
    """A lane is a worktree that stays between items (it keeps ignored files such as a Unity Library)."""
    return bool(path) and os.path.basename(os.path.normpath(path)).startswith("_lane-")


LANE_TRIES = 3       # a lane checkout that meets a file still held for a moment (a Unity process) is tried again
LANE_WAIT_S = 1.0


def lane_checkout(path, branch, base):
    """Check the lane out on branch at base. Only the checkout is retried, LANE_TRIES times in all with LANE_WAIT_S
    between tries; the lane is left as it was found. A Local Mode refusal is raised at once; the last git error
    is raised unchanged."""
    for n in range(1, LANE_TRIES + 1):
        try:
            git(path, "checkout", "-q", "-f", "-B", branch, base)
            return
        except LocalModeRefused:
            raise
        except GitError:
            if n == LANE_TRIES:
                raise
            time.sleep(LANE_WAIT_S)


def add_worktree(repo, path, branch, base):
    if is_lane(path) and os.path.exists(os.path.join(path, ".git")):
        lane_checkout(path, branch, base)
        git(path, "clean", "-q", "-fd", *LANE_KEEP)   # untracked files go; ignored ones and the Library stay
        return
    git(repo, "worktree", "add", "-b", branch, path, base)


def uses_lfs(path):
    """Whether the checkout at path stores files in Git LFS (its .gitattributes names the lfs filter)."""
    try:
        with open(os.path.join(path, ".gitattributes"), encoding="utf-8", errors="replace") as f:
            return "filter=lfs" in f.read()
    except OSError:
        return False


def lfs_placeholders(path):
    """Files in the checkout at path that are still Git LFS pointer files rather than their content. None
    when the checkout uses no LFS or git-lfs is not installed."""
    if not uses_lfs(path):
        return None
    try:
        p = git(path, "lfs", "ls-files", check=False)
    except (GitError, OSError):
        return None
    if p.returncode != 0:
        return None
    out = []
    for line in p.stdout.splitlines():
        parts = line.split(" ", 2)                     # "<oid> <* or -> <path>": - is a pointer file
        if len(parts) == 3 and parts[1] == "-":
            out.append(parts[2])
    return out


def lfs_fill(path):
    """Put the content of Git LFS files into a checkout that holds only their pointer files, from the
    local LFS store (git lfs checkout: no download). A worktree made with LFS smudging off looks like
    a broken game: no models, flat grey ground, missing sounds. Returns (filled, still_pointers)."""
    before = lfs_placeholders(path)
    if not before:
        return 0, []
    git(path, "lfs", "checkout", check=False)
    after = lfs_placeholders(path) or []
    return len(before) - len(after), after


def remove_worktree(repo, path, branch=None, owner=None):
    """Remove a session's worktree and, if branch is given, its branch. owner is the session's own
    branch (default: branch). A lane is shared by the items of its task type, so it is only reset
    while it is still on owner's branch: once another item has it, only the old branch goes."""
    if is_lane(path) and os.path.exists(path):
        owner = owner or branch
        held = git(path, "symbolic-ref", "-q", "--short", "HEAD", check=False).stdout.strip()
        mine = bool(owner) and held == owner
        if mine:
            git(path, "checkout", "-q", "-f", "--detach", check=False)
            git(path, "clean", "-q", "-fd", *LANE_KEEP, check=False)
        if branch and (mine or branch != held):
            git(repo, "branch", "-D", branch, check=False)
        return
    if path and os.path.exists(path):
        git(repo, "worktree", "remove", "--force", path, check=False)
    prune(repo)
    if branch:
        git(repo, "branch", "-D", branch, check=False)


# Parked worktrees: an item's finished folder, cleaned and kept as _pool-<n> so the next item switches it
# instead of making a 4 GB checkout. A folder is handed out only while its marker file exists in its git dir;
# removing the marker is the claim, so two starts (or two processes) never get the same one, and a folder
# that was half parked or half taken has no marker and is never handed out.
POOL_PREFIX = "_pool-"
POOL_MARK = "aos-pool-ready"
KEPT_FILE = "aos-install-kept"      # in the pool folder's git dir: {"sig", "cmd", "paths", ...} of an install kept in it
_POOL_LOCK = threading.Lock()


def _is_pool(path):
    return os.path.basename(os.path.normpath(path)).startswith(POOL_PREFIX)


def _common(path):
    c = git(path, "rev-parse", "--git-common-dir")
    return os.path.normcase(os.path.realpath(c if os.path.isabs(c) else os.path.join(path, c)))


def _gitdir(path):
    return os.path.normpath(git(path, "rev-parse", "--absolute-git-dir"))


def _read_gitdir(path):
    """A linked worktree's git dir, read from the "gitdir:" line of its .git file. No child process: a git
    process whose working directory is a pool folder blocks the rename of that folder on Windows."""
    with open(os.path.join(path, ".git"), encoding="utf-8", errors="replace") as f:
        line = f.readline().strip()
    if not line.startswith("gitdir:"):
        raise ValueError(f"{path}: .git is not a worktree pointer")
    gd = line[len("gitdir:"):].strip()
    return os.path.normpath(gd if os.path.isabs(gd) else os.path.join(path, gd))


def _read_common(gd):
    """The repository's common git dir (normalised), read from the worktree git dir's commondir file."""
    with open(os.path.join(gd, "commondir"), encoding="utf-8", errors="replace") as f:
        c = f.readline().strip()
    return os.path.normcase(os.path.realpath(c if os.path.isabs(c) else os.path.join(gd, c)))


def _sound(pool, gd):
    """A pool folder that a failed move left as it was: still there, and its git dir still points at it."""
    try:
        with open(os.path.join(gd, "gitdir"), encoding="utf-8", errors="replace") as f:
            back = f.readline().strip()
        return (os.path.isfile(os.path.join(pool, ".git")) and os.path.isdir(gd)
                and os.path.normcase(os.path.normpath(back)) == os.path.normcase(os.path.join(pool, ".git")))
    except OSError:
        return False


def pool_dirs(root):
    try:
        return sorted(os.path.join(root, n) for n in os.listdir(root) if n.startswith(POOL_PREFIX)
                      and os.path.isdir(os.path.join(root, n)))
    except OSError:
        return []


def read_kept(path, remove=False):
    """The install record kept with a parked folder (see park_worktree), or {}. remove: delete it (the caller has
    taken it over). Reads files only."""
    try:
        f = os.path.join(_read_gitdir(path), KEPT_FILE)
        with open(f, encoding="utf-8") as fh:
            rec = json.load(fh)
        if remove:
            os.remove(f)
        return rec if isinstance(rec, dict) and isinstance(rec.get("paths"), list) else {}
    except (OSError, ValueError):
        return {}


def _keep_args(paths):
    """git clean arguments that leave the top-level folders in paths alone."""
    return [a for p in paths for a in ("-e", "/" + str(p).strip("/\\"))]


def _tree_stats(path, skip=()):
    """(bytes, has_link): the size of the files outside .git, and whether any junction or symlink is
    there. Nothing is followed. A link means a cache shared with something else: such a folder is
    never parked, because a clean could reach through it. skip: kept install folders, which a clean leaves alone."""
    total, link = 0, False
    for d, dirs, files in os.walk(path, followlinks=False):
        if d == path:
            dirs[:] = [x for x in dirs if x != ".git" and x not in skip]
        for n in list(dirs) + files:
            full = os.path.join(d, n)
            try:
                if os.path.islink(full) or os.path.isjunction(full):
                    link = True
                elif n in files:
                    total += os.lstat(full).st_size
            except OSError:
                link = True
        if link:
            break
    return total, link


def _pristine(path, keep=()):
    """Nothing of the last item is left: no change, ignored file, nested repository, submodule, skip-worktree
    or sparse flag, or operation in progress, and no local exclude in the worktree's own git dir."""
    gd = _gitdir(path)
    for n in ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG",
              "config.worktree"):
        if os.path.exists(os.path.join(gd, n)):
            return False
    for n in ("sparse-checkout", "exclude"):
        f = os.path.join(gd, "info", n)
        if os.path.exists(f) and any(x.strip() and not x.startswith("#") for x in open(f, errors="replace")):
            return False
    if os.path.exists(os.path.join(path, ".gitmodules")) and git(path, "submodule", "status").strip():
        return False
    left = git(path, "--no-optional-locks", "status", "--porcelain", "--ignored", "-uall", "--ignore-submodules=none")
    for line in left.splitlines():
        name = line[3:].strip().strip('"').replace("\\", "/")
        if line[:2] == "!!" and any(name.rstrip("/") == k or name.startswith(k + "/") for k in keep):
            continue                                        # a kept install folder (it is git-ignored)
        return False
    return not any(x[:1] != "H" for x in git(path, "ls-files", "-v").splitlines())


def _scrub(path, ref, keep=()):
    git(path, "checkout", "-q", "-f", "--detach", ref)
    git(path, "reset", "-q", "--hard", ref)
    git(path, "clean", "-q", "-ffdx", *_keep_args(keep))
    if uses_lfs(path):
        git(path, "lfs", "checkout", check=False)


def park_worktree(repo, path, root, limit, kept=None):
    """Keep the finished item worktree at path as a clean pool folder. Returns "" when parked, else the reason it
    was not (the caller removes the folder as before): any failure, a folder not made by this repository, a
    full pool, a link inside it, or less than 3 copies of room on the disk.
    kept: {"sig", "cmd", "paths", ...}, given when the install there is current: the top-level folders in paths
    (node_modules, .venv) survive the scrub and the record is written to the pool folder's git dir, for the next
    start to compare its lock-file signature with."""
    path = os.path.normpath(path)
    keep = [p for p in (kept or {}).get("paths", []) if os.path.isdir(os.path.join(path, p))
            and not os.path.islink(os.path.join(path, p)) and not os.path.isjunction(os.path.join(path, p))]
    try:
        if in_local_mode(repo):
            return "Local Mode"
        if is_lane(path) or _is_pool(path) or not os.path.isdir(path) or not os.path.exists(os.path.join(path, ".git")):
            return "not an ordinary item worktree"
        if limit < 1:
            return "the pool is off (no session limit)"
        if _common(path) != _common(repo):
            return "folder belongs to another repository"
        if len(pool_dirs(root)) >= limit:
            return "the pool is full"
        size, link = _tree_stats(path, keep)
        if link:
            return "a junction or symlink inside it"
        if shutil.disk_usage(root).free < 3 * max(size, 1 << 28):
            return "less than 3 copies of room on the disk"
        try:
            os.remove(os.path.join(_gitdir(path), KEPT_FILE))     # a record of an earlier stay is not this one's
        except OSError:
            pass
        _scrub(path, "HEAD", keep)
        if not _pristine(path, keep):
            return "not clean after the scrub"
        if keep:
            with open(os.path.join(_gitdir(path), KEPT_FILE), "w", encoding="utf-8") as f:
                json.dump(dict(kept, paths=keep), f)
        with _POOL_LOCK:
            have = pool_dirs(root)
            if len(have) >= limit:
                return "the pool is full"
            used = {int(os.path.basename(d)[len(POOL_PREFIX):]) for d in have
                    if os.path.basename(d)[len(POOL_PREFIX):].isdigit()}
            dest = os.path.join(root, POOL_PREFIX + str(next(i for i in range(len(used) + 2) if i not in used)))
            if os.path.exists(dest):
                return "pool name taken"
            with WT_ADMIN_LOCK:
                git(repo, "worktree", "move", path, dest)
            with open(os.path.join(_gitdir(dest), POOL_MARK), "w") as f:
                f.write("ready")
        return ""
    except (GitError, OSError, ValueError, StopIteration) as e:
        return f"{type(e).__name__}: {str(e).strip()[:200]}"


def take_parked(repo, root, path, branch, base, info=None):
    """Make the worktree for a new item at path from a pool folder: claim one, move it, create branch at base
    (refused if it exists, as worktree add -b is), clean again. Returns (True, "") when path is ready. Otherwise
    (False, reason) with nothing left at path: a broken pool folder is removed and the next one tried; the caller
    makes a full checkout. A branch is never deleted here.
    The probe, the claim and the move run under WT_ADMIN_LOCK and read the pool folder's files directly, so no
    git process has a pool folder as its working directory while another start moves it. A move that fails
    leaves a folder that is still sound in the pool (its marker is put back); a failure after the switch
    removes the folder, as before. info, if given, is filled with how the start went: pool (the folder used
    or tried), move_s, switch_s, clean_s, lfs_s, pristine_s (seconds per step), and why on a failure."""
    info = info if info is not None else {}
    path = os.path.normpath(path)
    if in_local_mode(repo):
        return False, "Local Mode"
    if os.path.exists(path):
        return False, "the folder already exists"
    mine = _common(repo)
    why = "no parked folder"
    for pool in pool_dirs(root):
        where, made, kept = pool, False, False
        moved = None
        with WT_ADMIN_LOCK:
            try:
                gd = _read_gitdir(pool)
                if _read_common(gd) != mine:
                    continue                                  # another repository's folder
                os.remove(os.path.join(gd, POOL_MARK))        # the claim: only one caller gets past this
            except (OSError, ValueError):
                continue
            info["pool"] = os.path.basename(pool)
            try:
                with open(os.path.join(gd, KEPT_FILE), encoding="utf-8") as fh:
                    keep = [p for p in json.load(fh).get("paths", []) if isinstance(p, str)]
            except (OSError, ValueError, AttributeError):
                keep = []
            t = time.perf_counter()
            try:
                git(repo, "worktree", "move", pool, path)
                moved = True
            except (GitError, OSError) as e:
                moved, why = False, f"{os.path.basename(pool)}: {str(e).strip()}"
                if os.path.exists(path):
                    where = path                              # git renamed it but did not finish
                elif _sound(pool, gd):
                    try:
                        with open(os.path.join(gd, POOL_MARK), "w") as f:
                            f.write("ready")
                        kept = True
                    except OSError:
                        pass
            info["move_s"] = round(time.perf_counter() - t, 2)
        if moved:
            where = path
        elif kept:
            why += " (the folder is sound and stays in the pool)"
            info["why"] = why
            continue
        try:
            if not moved:
                raise GitError(why)
            t = time.perf_counter()
            git(path, "checkout", "-q", "-f", "-b", branch, base)
            made = True                                   # this call made the branch: it removes it on failure
            info["switch_s"] = round(time.perf_counter() - t, 2)
            t = time.perf_counter()
            git(path, "clean", "-q", "-ffdx", *_keep_args(keep))
            if keep:
                info["kept"] = keep
            info["clean_s"] = round(time.perf_counter() - t, 2)
            t = time.perf_counter()
            if uses_lfs(path):
                git(path, "lfs", "checkout", check=False)
            info["lfs_s"] = round(time.perf_counter() - t, 2)
            t = time.perf_counter()
            if not _pristine(path, keep):
                raise GitError("not clean after the switch")
            info["pristine_s"] = round(time.perf_counter() - t, 2)
            return True, ""
        except (GitError, OSError) as e:
            if moved:
                why = f"{os.path.basename(pool)}: {str(e).strip()}"
            info["why"] = why
            remove_worktree(repo, where, branch if made else None)
            shutil.rmtree(where, ignore_errors=True)
            prune(repo)
            if made:
                git(repo, "branch", "-D", branch, check=False)
            if os.path.exists(where):
                return False, why + " (could not remove it)"
    if why == "no parked folder":
        info.setdefault("why", why)
    return False, why


def release_worktree(repo, path, root, limit, branch=None, owner=None, kept=None):
    """remove_worktree, except that the folder of an ordinary item is first tried as a pool folder. The branch
    is deleted either way (the folder is detached before that). Returns "" when parked, else why not.
    kept: see park_worktree."""
    why = park_worktree(repo, path, root, limit, kept) if path else "no folder"
    if not why:
        if branch:
            git(repo, "branch", "-D", branch, check=False)
        return ""
    remove_worktree(repo, path, branch, owner)
    return why


def sweep_pool(repo, root, older_than=600):
    """Remove pool folders that are not ready (half parked or half taken) and were last touched more than
    older_than seconds ago; a folder being parked right now is younger than that. Spare folders whose maker
    is gone are removed too (sweep_spares)."""
    n = sweep_spares(repo, root)
    for d in pool_dirs(root):
        try:
            with WT_ADMIN_LOCK:                     # files only, no child process: see take_parked
                if os.path.exists(os.path.join(_read_gitdir(d), POOL_MARK)) or time.time() - os.path.getmtime(d) < older_than:
                    continue
        except (OSError, ValueError):
            pass
        remove_worktree(repo, d)
        shutil.rmtree(d, ignore_errors=True)
        n += 1
    return n


# Spare folders: a ready pool folder made in the background from a fresh checkout, so a start seldom waits for a
# full copy. It is built as _spare-<n>, a name that pool_dirs, take_parked and the pool limit never see, and is
# moved to a _pool-<n> name and marked ready only when complete. _spare-<n>.lock beside it holds the maker's
# pid and that of its git child; while either lives, sweep_spares leaves the folder alone however old it is.
SPARE_PREFIX = "_spare-"


def ready_count(repo, root):
    """This repository's pool folders that carry the ready marker. Reads files only (and one rev-parse in repo)."""
    mine, n = _common(repo), 0
    for d in pool_dirs(root):
        try:
            gd = _read_gitdir(d)
            n += os.path.exists(os.path.join(gd, POOL_MARK)) and _read_common(gd) == mine
        except (OSError, ValueError):
            pass
    return n


def _proc_id(pid):
    try:
        return {"pid": pid, "created": psutil.Process(pid).create_time()}
    except (psutil.Error, TypeError, ValueError):
        return {"pid": pid, "created": 0}


def _alive(rec):
    try:
        return bool(rec.get("pid")) and abs(psutil.Process(rec["pid"]).create_time() - rec["created"]) < 1
    except (psutil.Error, TypeError, ValueError, KeyError, AttributeError):
        return False


def _spare_live(lock):
    """Whether the maker of a spare folder (or its git child) still runs. A lock file still being written is live."""
    try:
        with open(lock, encoding="utf-8") as f:
            rec = json.load(f)
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        try:
            return time.time() - os.path.getmtime(lock) < 60
        except OSError:
            return False
    return isinstance(rec, dict) and any(_alive(rec.get(k) or {}) for k in ("maker", "git"))


def _drop_spare(repo, path):
    """Remove a spare folder and its worktree entry, also one git left locked ("initializing") when it was cut."""
    git(repo, "worktree", "remove", "-f", "-f", path, check=False)
    shutil.rmtree(path, ignore_errors=True)
    git(repo, "worktree", "unlock", path, check=False)
    prune(repo)


def sweep_spares(repo, root):
    """Remove spare folders (and their lock files) whose maker and git child are both gone: an AOS that died or
    restarted while making one. Returns how many folders went."""
    try:
        names = os.listdir(root)
    except OSError:
        return 0
    n = 0
    for name in names:
        if not name.startswith(SPARE_PREFIX) or name.endswith(".lock"):
            continue
        path = os.path.join(root, name)
        if _spare_live(path + ".lock"):
            continue
        _drop_spare(repo, path)
        if not os.path.exists(path):
            try:
                os.remove(path + ".lock")
            except OSError:
                pass
        n += 1
    for name in names:                                   # a lock file whose folder never came
        base = os.path.join(root, name[:-len(".lock")])
        if name.startswith(SPARE_PREFIX) and name.endswith(".lock") and not os.path.exists(base) \
                and not _spare_live(base + ".lock"):
            try:
                os.remove(base + ".lock")
            except OSError:
                pass
    return n


def _spare_copy(repo, path, ref, on_proc=None):
    """The full checkout, detached. on_proc(p) gets the git process at once, so a shutdown can kill it."""
    p = subprocess.Popen(["git", "worktree", "add", "-q", "--detach", path, ref], cwd=repo, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    if on_proc:
        on_proc(p)
    out, err = p.communicate()
    if p.returncode:
        raise GitError(f"git worktree add failed in {repo}:\n{err.strip() or out.strip()}")


def _tracked_size(repo, ref):
    total = 0
    for line in git(repo, "ls-tree", "-r", "-l", ref).splitlines():
        size = line.split("\t", 1)[0].split()[-1]
        total += int(size) if size.isdigit() else 0
    return total


def make_spare(repo, root, limit, ref="HEAD", on_proc=None):
    """Add one ready pool folder made from a full checkout of ref. Returns (name, "") when one was added, else
    ("", why) with nothing left behind: no folder, no worktree entry, no branch (the checkout is detached).
    Refused as park_worktree is: Local Mode, no session limit, a full pool, less than 3 copies of room on the disk.
    No lock is held during the copy; the move into the pool and the marker, written last, run under
    _POOL_LOCK and WT_ADMIN_LOCK. on_proc: see _spare_copy."""
    if in_local_mode(repo):
        return "", "Local Mode"
    if limit < 1:
        return "", "the pool is off (no session limit)"
    if len(pool_dirs(root)) >= limit:
        return "", "the pool is full"
    path = lock = None
    try:
        sweep_spares(repo, root)
        if shutil.disk_usage(root).free < 3 * max(_tracked_size(repo, ref), 1 << 28):
            return "", "less than 3 copies of room on the disk"
        for i in range(1000):                            # the claim: the lock file is made only if it is not there
            cand = os.path.join(root, SPARE_PREFIX + str(i))
            if os.path.exists(cand):
                continue
            try:
                fd = os.open(cand + ".lock", os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                continue
            path, lock = cand, cand + ".lock"
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"maker": _proc_id(os.getpid())}, f)
            break
        if not path:
            return "", "no free spare folder name"

        def started(p):
            with open(lock, "w", encoding="utf-8") as f:
                json.dump({"maker": _proc_id(os.getpid()), "git": _proc_id(p.pid)}, f)
            if on_proc:
                on_proc(p)
        _spare_copy(repo, path, ref, started)
        if _common(path) != _common(repo):
            raise GitError("the new folder belongs to another repository")
        if uses_lfs(path):
            git(path, "lfs", "checkout", check=False)
            if lfs_placeholders(path):
                raise GitError("Git LFS files are missing from the checkout")
        if git(path, "symbolic-ref", "-q", "HEAD", check=False).returncode == 0:
            raise GitError("the checkout is on a branch, not detached")
        if not _pristine(path):
            raise GitError("not clean after the checkout")
        size, link = _tree_stats(path)
        if link:
            raise GitError("a junction or symlink inside it")
        if shutil.disk_usage(root).free < 3 * max(size, 1 << 28):
            raise GitError("less than 3 copies of room on the disk")
        with _POOL_LOCK:
            have = pool_dirs(root)
            if len(have) >= limit:
                raise GitError("the pool filled while it was made")
            used = {int(os.path.basename(d)[len(POOL_PREFIX):]) for d in have
                    if os.path.basename(d)[len(POOL_PREFIX):].isdigit()}
            dest = os.path.join(root, POOL_PREFIX + str(next(i for i in range(len(used) + 2) if i not in used)))
            if os.path.exists(dest):
                raise GitError("pool name taken")
            with WT_ADMIN_LOCK:
                git(repo, "worktree", "move", path, dest)
                path = dest                              # a failure from here removes it under its new name
                with open(os.path.join(_read_gitdir(dest), POOL_MARK), "w") as f:
                    f.write("ready")
        path = None
        return os.path.basename(dest), ""
    except (GitError, OSError, ValueError, StopIteration) as e:
        return "", f"{type(e).__name__}: {str(e).strip()[:300]}"
    finally:
        if path:
            _drop_spare(repo, path)
        if lock and (not path or not os.path.exists(path)):
            try:
                os.remove(lock)
            except OSError:
                pass


def status_files(wt):
    """Files changed but not yet committed in a worktree (live view of what an agent is touching)."""
    out = git(wt, "--no-optional-locks", "status", "--porcelain", "-uall", check=False).stdout
    files = []
    for line in out.splitlines():
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        path = path.strip().strip('"')
        if path and path != ".aos-task.md":
            files.append(path)
    return files


def merge_in_progress(wt):
    return git(wt, "rev-parse", "-q", "--verify", "MERGE_HEAD", check=False).returncode == 0


def merge_head(wt):
    """The commit an open merge brings in, else "". While the merge is open it is where the branch's own change starts."""
    return rev(wt, "MERGE_HEAD") if merge_in_progress(wt) else ""


def merge_in(wt, ref):
    """Merge ref into the branch checked out in wt, leaving the conflict markers in the files when it
    conflicts (the merge then stays open for commit_all to finish, so the commit has both parents).
    Returns (files left conflicted, the commit merged in); the files are None when the merge could not
    start for another reason (it is then aborted)."""
    tip = rev(wt, ref)
    r = git(wt, "merge", "--no-edit", "-m", f"Merge {ref} into the branch", tip, check=False,
            ident=not has_identity(wt))
    if r.returncode == 0:
        return [], tip
    files = [l.strip() for l in git(wt, "diff", "--name-only", "--diff-filter=U", check=False).stdout.splitlines()
             if l.strip()]
    if not files:
        git(wt, "merge", "--abort", check=False)
        return None, tip
    return files, tip


def commit_all(wt, message):
    git(wt, "add", "-A")
    git(wt, "reset", "-q", "--", ".aos-task.md", check=False)
    # An open merge is committed even when the resolution equals the branch's own side: it still has to
    # become the merge commit, or the base would be merged in again.
    if git(wt, "diff", "--cached", "--quiet", check=False).returncode == 0 and not merge_in_progress(wt):
        return False
    git(wt, "commit", "-q", "-m", message, ident=not has_identity(wt))
    return True


def dirty_since(wt, ref):
    """Files that differ from `ref` in the worktree: committed or not, plus untracked ones."""
    out = git(wt, "diff", "--name-only", ref, check=False).stdout.splitlines()
    out += git(wt, "ls-files", "--others", "--exclude-standard", check=False).stdout.splitlines()
    return sorted({l.strip() for l in out if l.strip()})


def restore_paths(wt, ref, paths):
    """Put each path back as it is at `ref` (deleting it if `ref` has no such file). Only plain relative
    paths inside the worktree. Returns the paths restored. The caller commits."""
    done = []
    root = os.path.normcase(os.path.abspath(wt))
    for p in paths:
        p = p.strip().strip("`\"'").replace("\\", "/")
        full = os.path.normcase(os.path.abspath(os.path.join(wt, p)))
        if not p or os.path.isabs(p) or not full.startswith(root + os.sep) or p.split("/")[0] == ".git":
            continue
        if git(wt, "cat-file", "-e", f"{ref}:{p}", check=False).returncode == 0:
            ok = git(wt, "checkout", ref, "--", p, check=False).returncode == 0
        else:
            git(wt, "rm", "-q", "--cached", "--ignore-unmatch", "--", p, check=False)
            ok = True
            if os.path.isfile(full):
                os.remove(full)
        if ok:
            done.append(p)
    return done


def changed_since(wt, base):
    out = git(wt, "diff", "--name-only", f"{base}..HEAD", check=False).stdout
    return [l.strip() for l in out.splitlines() if l.strip()]


def is_ancestor(repo, a, b):
    return git(repo, "merge-base", "--is-ancestor", a, b, check=False).returncode == 0


# ---------------------------------------------------------------- Local Mode: snapshots and patches
def git_bytes(cwd, *args, input=None, env=None, check=True):
    """Like git() but with bytes in and out and nothing stripped: patches must survive byte for byte."""
    refused = local_refusal(cwd, args, env)
    if refused:
        raise LocalModeRefused(f"Local Mode: AOS never runs git {refused} in your repository "
                               f"(git {' '.join(args)} in {cwd})")
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, input=input, creationflags=NO_WINDOW,
                       env=({**os.environ, **env} if env else None))
    if check and p.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed in {cwd}:\n"
                       f"{(p.stderr or p.stdout).decode('utf-8', 'replace').strip()}")
    return p


def snapshot(repo):
    """A commit object holding the checkout as it is now: HEAD plus every uncommitted change, untracked
    files (not ignored ones) included. HEAD itself when the tree is clean. Built in a private temporary
    index, so the checkout's index, refs, stash list and files are not touched (this is not git stash push,
    and it leaves no ref: the object is dangling until something, such as a worktree, points at it)."""
    head = rev(repo, "HEAD")
    common = git(repo, "rev-parse", "--git-common-dir")
    gitdir = common if os.path.isabs(common) else os.path.join(repo, common)
    tmp = os.path.join(gitdir, f"aos-snapshot-index-{os.getpid()}-{threading.get_ident()}")
    real = git(repo, "rev-parse", "--git-path", "index")
    real = real if os.path.isabs(real) else os.path.join(repo, real)
    try:
        if os.path.exists(real):
            shutil.copyfile(real, tmp)                 # the same stat cache: only changed files are re-read
        env = {"GIT_INDEX_FILE": tmp}
        git(repo, "add", "-A", "--", ".", ":(exclude).aos-task.md", env=env)
        tree = git(repo, "write-tree", env=env)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    if tree == git(repo, "rev-parse", "HEAD^{tree}"):
        return head
    return git(repo, "commit-tree", tree, "-p", head, "-m", "aos snapshot of the checkout", ident=True)


def add_detached_worktree(repo, path, ref):
    """A worktree at ref with no branch. A lane (kept between items) is reset in place."""
    if is_lane(path) and os.path.exists(os.path.join(path, ".git")):
        git(path, "checkout", "-q", "-f", "--detach", ref)
        git(path, "clean", "-q", "-fd", *LANE_KEEP)
        return
    git(repo, "worktree", "add", "--detach", path, ref)


def diff_patch(wt, base):
    """The worktree's whole change from `base` as one patch (text, binary files included). New files are
    made visible to diff with git add -N, which touches only this worktree's own index."""
    git(wt, "add", "-N", "-A", "--", ".", ":(exclude).aos-task.md", check=False)
    p = git_bytes(wt, "diff", "--binary", "--no-color", "--no-ext-diff", base, "--", ".", ":(exclude).aos-task.md")
    return p.stdout.decode("utf-8", "surrogateescape")


def patch_files(patch):
    """The paths a patch touches, in order."""
    out = []
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            a = line[len("diff --git "):]
            path = a.rsplit(" b/", 1)[-1].strip().strip('"')
            if path not in out:
                out.append(path)
    return out


def _patch_input(patch):
    return patch.encode("utf-8", "surrogateescape") if isinstance(patch, str) else patch


def check_patch(cwd, patch, reverse=False):
    """(ok, message): whether the patch applies cleanly to the files in cwd, changing nothing."""
    if not patch.strip():
        return True, ""
    args = ["apply", "--check", "--whitespace=nowarn"] + (["-R"] if reverse else []) + ["-"]
    p = git_bytes(cwd, *args, input=_patch_input(patch), check=False)
    return p.returncode == 0, (p.stderr or p.stdout).decode("utf-8", "replace").strip()


def apply_patch(cwd, patch, check=False, reverse=False):
    """Apply the patch to the files in cwd without staging anything (no --index). check=True only tests it.
    Raises GitError when it does not apply (git apply is all or nothing)."""
    if not patch.strip():
        return
    args = ["apply", "--whitespace=nowarn"] + (["--check"] if check else []) + (["-R"] if reverse else []) + ["-"]
    git_bytes(cwd, *args, input=_patch_input(patch))
