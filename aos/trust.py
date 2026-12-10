"""Which repositories' .aos/config.json the user has trusted.

A repo's config can name commands AOS runs (provider CLIs, test and setup commands, batch checks) and
can loosen the guard. A cloned repo may carry an attacker's config, so those keys come from DEFAULTS
until the user has trusted the exact file (see Config). The record lives in AOS's own app folder, next
to .aos-app.json, never in the repo: path -> sha256 of the config.json bytes the user trusted. AOS's
own saves (Settings, an "Allow" click) record the new hash, so the user's edits stay trusted; any other
change to the file makes the repo untrusted again.
"""
import hashlib
import json
import os
import subprocess
import threading
import time

_LOCK = threading.Lock()
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def path():
    """AOS_TRUST, else beside AOS_SETTINGS (tests), else <AOS folder>/.aos-trust.json."""
    if os.environ.get("AOS_TRUST"):
        return os.environ["AOS_TRUST"]
    settings = os.environ.get("AOS_SETTINGS")
    if settings:
        return os.path.splitext(settings)[0] + ".trust.json"
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".aos-trust.json")


def _key(repo):
    return os.path.normcase(os.path.abspath(repo))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _load():
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _store(data):
    """Write the record whole. Windows refuses a replace while another reader has the file open (a
    virus scanner, a second AOS window), so try a few times."""
    p = path()
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    tmp = p + f".{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    for i in range(20):
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            if i == 19:
                os.remove(tmp)
                raise
            time.sleep(0.05 * (i + 1))


def recorded(repo, kind=""):
    """kind "": the trusted config.json hash. kind "db": the id AOS gave the repo's state.db."""
    with _LOCK:
        return _load().get(_key(repo) + (f"|{kind}" if kind else ""))


def record(repo, value, kind=""):
    """Trust this repo's config.json while its bytes hash to value (or, kind "db", remember its db's id).
    Entries for folders that are gone are dropped, so the file does not grow with every temporary repo."""
    with _LOCK:
        data = {k: v for k, v in _load().items() if os.path.isdir(k.split("|", 1)[0])}
        data[_key(repo) + (f"|{kind}" if kind else "")] = value
        _store(data)


def aos_tracked(repo):
    """Files under .aos that git tracks: AOS never commits them, so they came with the clone."""
    try:
        p = subprocess.run(["git", "ls-files", "--", ".aos", ".agentdeck"], cwd=repo, capture_output=True,
                           text=True, timeout=30, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return []
    return [l.strip() for l in p.stdout.splitlines() if l.strip()] if p.returncode == 0 else []
