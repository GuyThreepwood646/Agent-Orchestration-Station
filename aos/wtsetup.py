"""Preparing a new worktree before its session (or the batch tests) starts: copy the listed git-ignored files
from the main checkout, run the project's install command with a shared package cache, hand out ports and
build the worktree's environment. All of it is off until worktree_setup is filled in (aos/config.py).

AOS runs the install, not the agent, and without a shell, like a check. What it copies must be git-ignored
in the main checkout and in the worktree, so a copied .env can never be committed."""
import fnmatch
import glob
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time

from . import git_ops, tools

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STATE_KEY = "wt_setup"
LOCK = threading.RLock()
SHELL_WORDS = {"&&", "||", "|", ";", "&", ">", ">>", "<", "2>&1"}
SHELLS = {"cmd", "powershell", "pwsh", "bash", "sh"}


class SetupError(RuntimeError):
    """The worktree could not be prepared. info is what the item shows (see Engine._prep_info)."""

    def __init__(self, msg, info=None):
        super().__init__(msg)
        self.info = info or {}


def norm(path):
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def has_shell_words(argv):
    return any(a in SHELL_WORDS or a.endswith(";") for a in argv)


def command_needs_shell(cmd):
    """Whether a command line uses shell syntax (&&, |, ;, redirection), which AOS's no-shell run cannot."""
    import shlex
    try:
        return has_shell_words(shlex.split(cmd, posix=False))
    except ValueError:
        return True


# ---------------------------------------------------------------- copying git-ignored files
def vet_copy_files(repo, specs):
    """(items, problems): items are (repo-relative path, absolute source) that may be copied; problems are the
    plain reasons for each entry that may not. Every path must resolve inside the repo, must not be or lie
    under .git or .aos, and must be git-ignored in the main checkout (and hold no tracked file)."""
    items, problems = [], []
    root = os.path.realpath(repo)
    for spec in specs:
        raw = str(spec).strip().replace("\\", "/")
        if not raw:
            continue
        if os.path.isabs(raw) or re.match(r"^[A-Za-z]:", raw):
            problems.append(f"{spec}: must be a path inside the repository, not an absolute one")
            continue
        parts = [p for p in raw.split("/") if p not in ("", ".")]
        if ".." in parts:
            problems.append(f"{spec}: leaves the repository")
            continue
        if parts and parts[0].lower() in (".git", ".aos"):
            problems.append(f"{spec}: never copied (it is {parts[0]})")
            continue
        if "*" in raw or "?" in raw or "[" in raw:
            hits = sorted(glob.glob(os.path.join(root, *parts), recursive=True))
        else:
            hits = [os.path.join(root, *parts)] if os.path.lexists(os.path.join(root, *parts)) else []
        if not hits:
            continue                                        # nothing there to copy is not an error
        for hit in hits:
            real = os.path.realpath(hit)
            if real != root and not real.startswith(root + os.sep):
                problems.append(f"{spec}: {os.path.relpath(hit, root)} resolves outside the repository")
                continue
            rel = os.path.relpath(hit, root).replace("\\", "/")
            top = rel.split("/")[0].lower()
            if top in (".git", ".aos"):
                problems.append(f"{spec}: {rel} is under {top}, which is never copied")
                continue
            why = _not_ignored(repo, rel, os.path.isdir(hit))
            if why:
                problems.append(f"{spec}: {rel} {why}")
                continue
            items.append((rel, hit))
    return items, problems


def _not_ignored(repo, rel, is_dir):
    """Why rel may not be copied, or ''."""
    ok = git_ops.git(repo, "check-ignore", "-q", "--", rel, check=False).returncode == 0
    if not ok:
        return "is not git-ignored in the main checkout, so a copy could be committed. Add it to .gitignore first"
    tracked = git_ops.git(repo, "ls-files", "-z", "--", rel, check=False).stdout
    if tracked.strip("\0"):
        return "holds files git tracks, so a copy could be committed"
    return ""


def copy_in(repo, wt, items):
    """Copy items into wt where they are missing. Returns (copied, problems). A copy the worktree does not
    ignore is removed again: .gitignore can differ there."""
    copied, problems = [], []
    for rel, src in items:
        dst = os.path.join(wt, *rel.split("/"))
        if os.path.lexists(dst):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        except OSError as e:
            problems.append(f"{rel}: could not copy ({e})")
            continue
        if git_ops.git(wt, "check-ignore", "-q", "--", rel, check=False).returncode != 0:
            shutil.rmtree(dst, ignore_errors=True) if os.path.isdir(dst) else os.remove(dst)
            problems.append(f"{rel}: the worktree does not ignore it, so the copy was removed")
            continue
        copied.append(rel)
    return copied, problems


# ---------------------------------------------------------------- install
def signature(wt, patterns):
    """A hash of the install_when_changed files (by pattern, relative to the worktree root) as they are now."""
    h = hashlib.sha256()
    for pat in patterns:
        for f in sorted(glob.glob(os.path.join(wt, pat))):
            if os.path.isfile(f):
                h.update(os.path.relpath(f, wt).replace("\\", "/").encode() + b"\0")
                with open(f, "rb") as fh:
                    h.update(hashlib.sha256(fh.read()).digest())
    return h.hexdigest()


# What an install leaves in the worktree, kept while the worktree is parked and its lock files are unchanged.
KEEP_DIRS = ("node_modules", ".venv")
# Each package manager's own record of a finished install, inside what it made: a kept folder without one is
# not trusted (a half-finished or hand-altered install runs again).
INSTALL_MARKS = ((".package-lock.json", ".yarn-integrity", ".modules.yaml", ".pnp.cjs", ".yarn-state.yml"), ("pyvenv.cfg",))
# Package managers whose cache is safe for two installs at once.
PARALLEL_SAFE = {"pnpm", "uv"}


def install_slots(ws, argv):
    """How many installs may run at once: 1, or worktree_setup.install_parallel (at most 2) when the install
    command is a package manager whose cache allows it."""
    prog = os.path.splitext(os.path.basename(argv[0]))[0].lower() if argv else ""
    return 2 if int(ws.get("install_parallel") or 1) >= 2 and prog in PARALLEL_SAFE else 1


def kept_record(wt, ws, reg_entry, cmd):
    """What to keep when wt is parked: {"sig", "cmd", "paths", "installed", "secs"} while the install there
    succeeded, was made by this command and the lock files are as it saw them; else None."""
    if not reg_entry.get("installed_ok") or reg_entry.get("cmd") != cmd:
        return None
    sig = signature(wt, ws["install_when_changed"])
    if reg_entry.get("sig") != sig:
        return None
    paths = [d for d in KEEP_DIRS if os.path.isdir(os.path.join(wt, d)) and not os.path.islink(os.path.join(wt, d))]
    if not paths:
        return None
    return {"sig": sig, "cmd": cmd, "paths": paths, "installed": reg_entry.get("installed"),
            "secs": reg_entry.get("secs")}


def fast_check(wt, paths):
    """Whether every kept folder still shows its package manager's finished-install record."""
    for p in paths:
        base = os.path.join(wt, p)
        marks = INSTALL_MARKS[1] if p != "node_modules" else INSTALL_MARKS[0]
        if not os.path.isdir(base) or not any(os.path.exists(os.path.join(base, m)) for m in marks):
            return False
    return bool(paths)


def cache_root(cfg, ws):
    d = str(ws.get("cache_dir") or "").strip()
    return os.path.expanduser(d) if d else os.path.join(cfg.worktree_root, "_cache")


def cache_env(cache):
    """Where each package manager keeps what it downloads: one shared place on the project's drive."""
    return {"npm_config_cache": os.path.join(cache, "npm"), "YARN_CACHE_FOLDER": os.path.join(cache, "yarn"),
            "npm_config_store_dir": os.path.join(cache, "pnpm-store"), "PIP_CACHE_DIR": os.path.join(cache, "pip"),
            "UV_CACHE_DIR": os.path.join(cache, "uv")}


def scratch_tmp(wt):
    d = os.path.join(wt, git_ops.SCRATCH_DIR, "tmp")
    os.makedirs(d, exist_ok=True)
    return d


def run_install(argv, wt, env, log_path, timeout_s, cpu, ram, on_start=None):
    """Run the install without a shell, its output to log_path. Returns (exit code, seconds). It reserves
    cpu and ram while it runs. on_start(proc) is called once it runs (so a cancel can kill it)."""
    prog = shutil.which(argv[0])
    if not prog:
        raise SetupError(f"install: '{argv[0]}' was not found on PATH", {"error": f"'{argv[0]}' was not found on PATH"})
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    t0 = time.time()
    with tools.reservation("install", cpu, ram, wt), open(log_path, "wb") as log:
        log.write(f"$ {' '.join(argv)}\n(cwd {wt})\n\n".encode())
        log.flush()
        proc = subprocess.Popen([prog, *argv[1:]], cwd=wt, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        if on_start:
            on_start(proc)
        try:
            code = proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                           creationflags=NO_WINDOW) if os.name == "nt" else proc.kill()
            proc.wait()
            log.write(f"\ntimed out after {timeout_s // 60} minutes\n".encode())
            code = -1
    return code, time.time() - t0


def log_tail(path, chars=350):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = [l for l in f.read().splitlines() if not (l.startswith("$ ") or l.startswith("(cwd "))]
        return "\n".join(lines).strip()[-chars:]
    except OSError:
        return ""


# ---------------------------------------------------------------- ports and environment
def can_bind(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def pick_ports(taken, start, n, free=can_bind):
    """n ports from start upwards that are not in taken and that nothing listens on."""
    out, p = [], start
    while len(out) < n and p < 65535:
        if p not in taken and free(p):
            out.append(p)
        p += 1
    return out


def fill(text, ctx):
    """Replace {port} {port1}.. {worktree} {item} {repo} in text; anything else is left as it is."""
    return re.sub(r"\{(\w+)\}", lambda m: str(ctx.get(m.group(1), m.group(0))), str(text))


def context(ports, wt, item, repo):
    ctx = {"worktree": wt, "item": item, "repo": repo}
    for i, p in enumerate(ports):
        ctx["port" if i == 0 else f"port{i}"] = p
    return ctx


def port_env(ports):
    """PORT and AOS_PORT (the first port), AOS_PORT_1.. for the rest."""
    if not ports:
        return {}
    env = {"PORT": str(ports[0]), "AOS_PORT": str(ports[0])}
    env.update({f"AOS_PORT_{i}": str(p) for i, p in enumerate(ports) if i})
    return env


def ports_on(ws):
    return bool((ws.get("ports") or {}).get("enabled")) or any("{port" in str(v) for v in (ws.get("env") or {}).values())


# ---------------------------------------------------------------- what is recorded per worktree
class Registry:
    """What AOS knows about each prepared worktree, in the store: its ports, and what the last install
    there saw. An entry whose folder is gone is dropped on every read, which frees its ports."""

    def __init__(self, store):
        self.store = store

    def load(self):
        try:
            data = json.loads(self.store.kv_get(STATE_KEY) or "{}")
        except ValueError:
            data = {}
        return {k: v for k, v in data.items() if os.path.isdir(v.get("path", k))}

    def save(self, data):
        self.store.kv_set(STATE_KEY, json.dumps(data))

    def get(self, wt):
        with LOCK:
            return self.load().get(norm(wt), {})

    def update(self, wt, **fields):
        with LOCK:
            data = self.load()
            e = data.setdefault(norm(wt), {"path": wt})
            e.update(fields)
            self.save(data)
            return e

    def ports_for(self, wt, start, n, free=can_bind):
        """The worktree's ports: those it has, else n new ones no live worktree holds."""
        with LOCK:
            data = self.load()
            key = norm(wt)
            have = (data.get(key) or {}).get("ports") or []
            if len(have) == n:
                return have
            taken = {p for k, e in data.items() if k != key for p in e.get("ports", [])}
            ports = pick_ports(taken, start, n, free)
            e = data.setdefault(key, {"path": wt})
            e["ports"] = ports
            self.save(data)
            return ports

    def forget(self, wt):
        with LOCK:
            data = self.load()
            if data.pop(norm(wt), None) is not None:
                self.save(data)
