"""Moves data left by agentdeck (this app's old name) to the new names, once, on first start.

Per project: the .agentdeck folder becomes .aos, the absolute log paths stored in its state database
are updated, paths in its config.json are updated, and a batch worktree still on the old integration
branch moves to the new one. For the app: .agentdeck-app.json becomes .aos-app.json."""
import os
import sqlite3
import subprocess

OLD_DIR, NEW_DIR = ".agentdeck", ".aos"
OLD_BRANCH, NEW_BRANCH = "agentdeck/integration", "aos/integration"


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def repo_data(repo):
    """Returns a line saying what moved, or "" when there was nothing to move."""
    old, new = os.path.join(repo, OLD_DIR), os.path.join(repo, NEW_DIR)
    if not os.path.isdir(old) or os.path.exists(new):
        return ""
    try:
        os.rename(old, new)
    except OSError as e:
        raise RuntimeError(f"could not rename {old} to {new} (is a file in it open?): {e}") from e
    db_path = os.path.join(new, "state.db")
    if os.path.exists(db_path):
        db = sqlite3.connect(db_path)
        try:
            for table in ("sessions", "batches"):
                db.execute(f"UPDATE {table} SET log_path = REPLACE(log_path, ?, ?) WHERE log_path LIKE ?",
                           (old, new, old + "%"))
            db.commit()
        finally:
            db.close()
    cfg = os.path.join(new, "config.json")
    if os.path.exists(cfg):
        with open(cfg, encoding="utf-8") as f:
            text = f.read()
        fixed = text.replace("/.agentdeck/", "/.aos/").replace("\\\\.agentdeck\\\\", "\\\\.aos\\\\") \
                    .replace('".agentdeck/', '".aos/').replace("agentdeck-guard", "aos-guard")
        if fixed != text:
            with open(cfg, "w", encoding="utf-8") as f:
                f.write(fixed)
    # A batch worktree left on the old integration branch moves to the new one; then the old branch goes.
    listing = _git(repo, "worktree", "list", "--porcelain").stdout
    wt = None
    for line in listing.splitlines():
        if line.startswith("worktree "):
            wt = line[9:]
        elif line == f"branch refs/heads/{OLD_BRANCH}" and wt:
            _git(wt, "checkout", "-q", "-B", NEW_BRANCH)
    _git(repo, "branch", "-D", OLD_BRANCH)
    return f"moved {old} to {new}"


def app_settings(path):
    old = os.path.join(os.path.dirname(path), ".agentdeck-app.json")
    if os.path.exists(old) and not os.path.exists(path):
        os.rename(old, path)
