"""Make the folder and repository of a new project (the New project wizard). No model call."""
import os
import re
import shutil
import sys

from . import git_ops

NAME_MAX = 50
PATH_MAX = 120          # Unity and node_modules add long paths below the project
LOW_GB = 10
_NAME = re.compile(r"[A-Za-z0-9 _-]+")
_RESERVED = {"con", "prn", "aux", "nul"} | {f"{p}{n}" for p in ("com", "lpt") for n in range(1, 10)}
_STOP = frozenset("""a an and app application are as at be build but by can could for from game get have help i
if in into is it its like make me my need of on or our plan program project simple so some that the their them
then there this to tool use want we web website where which who with would you your""".split())

# One set for every kind: the kind is chosen on the Basics screen, after the first commit.
GITIGNORE = """# dependencies and builds
node_modules/
dist/
build/
coverage/
__pycache__/
.venv/

# local settings and noise
.env
.env.*
!.env.example
*.log
.DS_Store
Thumbs.db
"""


def drives():
    """[{path, free_gb, system}] of the drives a project can go on."""
    import psutil
    system = os.path.normcase((os.environ.get("SystemDrive", "C:") + os.sep) if sys.platform == "win32" else "/")
    out = []
    for p in psutil.disk_partitions(all=False):
        try:
            free = shutil.disk_usage(p.mountpoint).free
        except OSError:
            continue                     # an empty card reader or optical drive
        out.append({"path": p.mountpoint, "free_gb": round(free / 1e9, 1),
                    "system": os.path.normcase(p.mountpoint) == system})
    return out


def suggest_name(idea):
    """A folder name from the idea's own words: the first three that say something."""
    words = []
    for w in re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", idea or ""):
        w = w.split("'")[0]
        if len(w) > 1 and w.lower() not in _STOP and w.lower() not in (x.lower() for x in words):
            words.append(w)
        if len(words) == 3:
            break
    name = " ".join(w[0].upper() + w[1:] for w in words)[:NAME_MAX].strip()
    return name if name and name.lower() not in _RESERVED else "New Project"


def _name_fault(name):
    if not name:
        return "Give the project a name"
    if name.startswith("."):
        return "The name cannot start with a dot (Unity warns about such a folder)"
    if name != name.strip() or name.endswith("."):
        return "The name cannot start or end with a space, or end with a dot"
    if len(name) > NAME_MAX:
        return f"The name can be at most {NAME_MAX} characters"
    if not _NAME.fullmatch(name):
        return "Use only letters, digits, spaces, - and _ in the name"
    if name.lower() in _RESERVED:
        return f"{name} is a name Windows keeps for itself"
    return ""


def check_target(parent, name):
    """{path, ok, why, existing}: whether a new project can go at parent/name. why is the reason when not ok,
    else a warning or "". existing: the folder is there and holds files, so it can be opened instead."""
    parent = os.path.expanduser(str(parent or "").strip().strip('"'))
    name = str(name or "")
    out = {"path": "", "ok": False, "why": "", "existing": False}
    if not parent or not os.path.isabs(parent):
        out["why"] = "Choose the folder to put the project in (a full path)"
        return out
    parent = os.path.abspath(parent)
    out["why"] = _name_fault(name)
    if out["why"]:
        return out
    path = out["path"] = os.path.join(parent, name)
    if len(path) > PATH_MAX:
        out["why"] = f"The full path is {len(path)} characters; keep it to {PATH_MAX} or less"
    elif os.path.exists(parent) and not os.path.isdir(parent):
        out["why"] = f"{parent} is a file, not a folder"
    elif not os.path.isdir(parent) and not os.path.isdir(os.path.dirname(parent)):
        out["why"] = f"{parent} is not a folder, and neither is the one above it: choose a folder that exists"
    elif os.path.exists(path) and not os.path.isdir(path):
        out["why"] = f"A file called {name} is already there"
    elif os.path.isdir(path) and os.listdir(path):
        out["existing"] = True
        out["why"] = "That folder already has files. Open it as an existing project, or use another name"
    else:
        out["ok"] = True
        free = shutil.disk_usage(parent if os.path.isdir(parent) else os.path.dirname(parent)).free / 1e9
        notes = ([f"{parent} will be created"] if not os.path.isdir(parent) else []) \
            + ([f"Warning: only {free:.1f} GB free on that drive"] if free < LOW_GB else [])
        out["why"] = ". ".join(notes)
    return out


def identity(cwd):
    """Whether git knows who to commit as, looking from cwd or its nearest existing parent."""
    cwd = os.path.abspath(cwd or os.path.expanduser("~"))
    while not os.path.isdir(cwd) and os.path.dirname(cwd) != cwd:
        cwd = os.path.dirname(cwd)
    return git_ops.has_identity(cwd)


def create(parent, name, idea, ident=None):
    """Make the folder, its repository and first commit; returns the repository's path. ident ({name, email})
    is set in this repository only, and only when git has none. ValueError says why, and what was made."""
    t = check_target(parent, name)
    if not t["ok"]:
        raise ValueError(t["why"])
    path = t["path"]
    who = {k: str((ident or {}).get(k) or "").strip() for k in ("name", "email")}
    if not identity(parent) and not (who["name"] and who["email"]):
        raise ValueError("Git has no name and email to commit with: give both")
    made, new_folder = [], not os.path.isdir(path)
    try:
        if not os.path.isdir(parent):
            os.mkdir(os.path.abspath(parent))
            made.append("the folder it goes in")
        if new_folder:
            os.mkdir(path)
            made.append("the folder")
        git_ops.git(path, "init", "-q", "-b", "main")
        made.append("a git repository")
        if not git_ops.has_identity(path):
            git_ops.git(path, "config", "user.name", who["name"])
            git_ops.git(path, "config", "user.email", who["email"])
        for fn, text in (("README.md", f"# {name}\n\n{str(idea or '').strip()}\n"), (".gitignore", GITIGNORE)):
            with open(os.path.join(path, fn), "x", encoding="utf-8", newline="\n") as f:
                f.write(text)
            made.append(fn)
        git_ops.git(path, "add", "README.md", ".gitignore")
        git_ops.git(path, "commit", "-q", "-m", f"Start {name}")
    except (OSError, git_ops.GitError) as e:
        if new_folder and os.path.isdir(path) and not os.listdir(path):
            os.rmdir(path)
            made = []
        left = f" Left in {path}: {', '.join(made)}." if made else " Nothing was left behind."
        raise ValueError(f"The project could not be created: {e}.{left}")
    return path
