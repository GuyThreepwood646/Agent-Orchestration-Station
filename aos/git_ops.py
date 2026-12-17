"""Thin git helpers: worktrees, commits, merges, changed files."""
import os
import subprocess

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IDENT = ["-c", "user.name=aos", "-c", "user.email=aos@localhost"]


class GitError(RuntimeError):
    pass


def git(cwd, *args, check=True, ident=False, input=None):
    cmd = ["git", *(IDENT if ident else []), *args]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", input=input,
                       errors="replace", creationflags=NO_WINDOW)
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


def add_worktree(repo, path, branch, base):
    if is_lane(path) and os.path.exists(os.path.join(path, ".git")):
        git(path, "checkout", "-q", "-f", "-B", branch, base)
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
    git(repo, "worktree", "prune", check=False)
    if branch:
        git(repo, "branch", "-D", branch, check=False)


def status_files(wt):
    """Files changed but not yet committed in a worktree (live view of what an agent is touching)."""
    out = git(wt, "status", "--porcelain", "-uall", check=False).stdout
    files = []
    for line in out.splitlines():
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        path = path.strip().strip('"')
        if path and path != ".aos-task.md":
            files.append(path)
    return files


def commit_all(wt, message):
    git(wt, "add", "-A")
    git(wt, "reset", "-q", "--", ".aos-task.md", check=False)
    if git(wt, "diff", "--cached", "--quiet", check=False).returncode == 0:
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
