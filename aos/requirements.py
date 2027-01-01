"""The programs the packs that are on need: found or missing, with where and which version.

aos/packs.py says what each pack needs and how to detect it (the requirement dicts); status() looks, and
keeps each answer for a minute like Tools.status, so the dashboard's poll does not search the disk or run a
program each time. refresh() drops an answer, for Settings' Check again. Nothing here installs anything:
installing is the user's, or the Install button's (aos/engine.py, install_requirement).
"""
import glob
import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

from . import packs, tools, unity_runs

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_AGE = 60                  # seconds an answer is kept
SERVICE_MAX_AGE = 20
_CACHE = {}                   # (repo, name) -> (signature, time, answer)


def setting(cfg, key, default=""):
    """A dotted setting such as 'tools.playwright.browsers_path' from the config."""
    cur = cfg
    for part in key.split("."):
        try:
            cur = cur[part]
        except (KeyError, TypeError, IndexError):
            return default
        if cur is None:
            return default
    return cur


def _repo_has(repo, name):
    """The file at the repo's root or one folder down (the same reach as pack detection)."""
    for cur, _, files in packs._walk(repo, 1):
        if name in files:
            return True
    return False


def _providers_in_use(cfg, active):
    """(roles, tiers): the providers the orchestrator and the reviewer run on, and {provider: [task types]}
    for the tiers of every task type in use."""
    roles = {(cfg["orchestrator"] or {}).get("provider")}
    if (cfg["review"] or {}).get("enabled"):
        roles.add((cfg["review"] or {}).get("provider"))
    tiers = {}
    for k, tt in (cfg["task_types"] or {}).items():
        if packs.gate(k, active):
            continue
        for t in (tt.get("tiers") or {}).values():
            names = tiers.setdefault((t or {}).get("provider"), [])
            if k not in names:
                names.append(k)
    roles.discard(None)
    tiers.pop(None, None)
    return roles, tiers


def _version(argv):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=8, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return ""
    for line in (p.stdout + "\n" + p.stderr).splitlines():
        if line.strip():
            return line.strip()[:80]
    return ""


def _found(path, version="", reason=""):
    return {"found": True, "path": path or "", "version": version, "reason": reason}


def _missing(reason):
    return {"found": False, "path": "", "version": "", "reason": reason}


def _unity_wanted(cfg):
    """The editor version ProjectVersion.txt asks for, or ''."""
    rel = tools.find_unity_project(cfg.repo)
    return (tools._unity_version(os.path.join(cfg.repo, rel)) if rel is not None else "") or ""


def _resolve(req, cfg):
    """The find with the config filled in, so the answer's signature changes when a setting does."""
    f = dict(req["find"])
    kind = f["kind"]
    if kind == "provider":
        cmd = ((cfg["providers"] or {}).get(f["provider"]) or {}).get("cmd") or [""]
        f.update(kind="command", cmd=str(cmd[0]), version=["--version"])
    elif kind == "browsers":
        f["path"] = os.path.expanduser(str(setting(cfg, "tools.playwright.browsers_path")))
    elif kind == "service":
        base = str(setting(cfg, f["url_key"]) or "").rstrip("/")
        f["url"] = base + f.get("path", "")
    elif kind == "tool":
        spec = dict((cfg["tools"] or {}).get(f["tool"]) or {})
        f["spec"] = {"exe": spec.get("exe") or "", "editors_dir": spec.get("editors_dir") or "",
                     "enabled": spec.get("enabled", True)}
        if f["tool"] == "unity":
            f["wanted"] = _unity_wanted(cfg)
    elif kind == "module":
        f["python"] = sys.executable
    elif kind == "accelerator":
        f["endpoint"] = str(setting(cfg, "tools.unity.accelerator") or "").strip()
        rel = tools.find_unity_project(cfg.repo) if not setting(cfg, "tools.unity.project_path") \
            else setting(cfg, "tools.unity.project_path")
        f["project"] = os.path.join(cfg.repo, rel) if rel is not None else ""
    return f


def check(f, cfg):
    """Look for one thing; f is a resolved find (see _resolve). Returns {found, path, version, reason}."""
    kind = f["kind"]
    if kind == "command":
        exe = f["cmd"]
        path = shutil.which(exe) if exe else None
        if not path:
            return _missing(f"'{exe}' is not on PATH")
        return _found(path, _version([path, *f.get("version", [])]) if f.get("version") else "")
    if kind == "module":
        try:
            spec = importlib.util.find_spec(f["module"])
        except (ImportError, ValueError):
            spec = None
        if spec is None:
            return _missing(f"the Python package '{f['module']}' is not installed in AOS's own Python ({sys.executable})")
        try:
            ver = importlib.metadata.version(f["module"])
        except importlib.metadata.PackageNotFoundError:
            ver = ""
        return _found(os.path.dirname(spec.origin) if spec.origin else "", ver)
    if kind == "browsers":
        base = f["path"]
        if not base:
            return _missing("no browsers folder is chosen yet: AOS never uses Playwright's own folder on C:")
        builds = sorted(glob.glob(os.path.join(base, "chromium-*")) + glob.glob(os.path.join(base, "chromium_headless_shell-*")))
        if not builds:
            return _missing(f"no Chromium build under {base}")
        return _found(builds[-1], os.path.basename(builds[-1]))
    if kind == "service":
        try:
            with urllib.request.urlopen(f["url"], timeout=2) as r:
                up = 200 <= r.status < 500
        except (OSError, ValueError):
            up = False
        return _found(f["url"]) if up else _missing(f"nothing answers at {f['url']}")
    if kind == "tool":
        name, spec = f["tool"], f["spec"]
        if not spec["enabled"]:
            return _missing(f"{name} is turned off in Settings")
        t = tools.Tools(cfg, lambda *a: None)
        exe = t.exe(name)
        if not exe:
            return _missing(f"{name} was not found: choose where it is in Settings")
        wanted = f.get("wanted")
        if name == "unity" and wanted and not spec["exe"] and (os.sep + wanted + os.sep) not in exe:
            return _missing(f"this project needs Unity {wanted}; the editor found ({exe}) is another version. "
                            "Install that version, or choose the editors folder or Unity.exe")
        return _found(exe, wanted if name == "unity" else "")
    if kind == "accelerator":
        said = unity_runs.project_setting(f["project"]) if f["project"] else ""
        if not f["endpoint"]:
            return _missing("off: no Accelerator address is set (tools.unity.accelerator)." + (" " + said if said else ""))
        why = unity_runs.reachable(f["endpoint"])
        if why:
            return _missing(why + "." + (" " + said if said else ""))
        return _found(f["endpoint"], reason=said)
    return _missing(f"unknown way to find it: {kind}")


def _entry(req, pack, cfg):
    f = _resolve(req, cfg)
    sig = json.dumps(f, sort_keys=True, default=str)
    key = (cfg.repo, req["name"])
    hit = _CACHE.get(key)
    age = SERVICE_MAX_AGE if f["kind"] == "service" else MAX_AGE
    if hit and hit[0] == sig and time.time() - hit[1] < age:
        ans = hit[2]
    else:
        ans = check(f, cfg)
        _CACHE[key] = (sig, time.time(), ans)
    out = {k: req[k] for k in ("name", "label", "why", "link", "command", "after", "holds", "optional",
                               "install", "locate", "open")}
    out.update(ans, pack=pack, state="found" if ans["found"] else "missing")
    if f["kind"] == "command" and "provider" in req["find"]:
        out["provider"] = req["find"]["provider"]
    return out


def status(cfg, active_packs):
    """Each requirement of the packs that are on, in pack order: name, label, why, link, command, after,
    holds, optional, install, locate, open, pack, state ('found' or 'missing'), found, path, version, reason.
    A provider's requirement shows only while a role or a tier in use runs on it; Node.js only when the repo
    has a package.json."""
    out, seen = [], set()
    roles, tiers = _providers_in_use(cfg, active_packs)
    for p in packs.ORDER:
        if p not in active_packs:
            continue
        for req in packs.PACKS[p]["requirements"]:
            if req["name"] in seen:
                continue
            f = req["find"]
            if f["kind"] == "provider" and f["provider"] not in roles and f["provider"] not in tiers:
                continue
            if req.get("when") and not _repo_has(cfg.repo, req["when"]["file"]):
                continue
            seen.add(req["name"])
            e = _entry(req, p, cfg)
            if f["kind"] == "provider":
                # Roles (orchestrator, reviewer) make a missing CLI a Needs you card; tiers alone only list it.
                e["role_use"] = f["provider"] in roles
                e["used_by"] = (["the orchestrator or reviewer"] if e["role_use"] else []) + \
                    (["task types: " + ", ".join(tiers[f["provider"]])] if f["provider"] in tiers else [])
            out.append(e)
    return out


def refresh(repo, name=None):
    """Forget what was found (one requirement, or all of this repo's), so the next status looks again."""
    for key in [k for k in _CACHE if k[0] == repo and (name is None or k[1] == name)]:
        _CACHE.pop(key, None)


def find_requirement(name):
    for p in packs.ORDER:
        for req in packs.PACKS[p]["requirements"]:
            if req["name"] == name:
                return req
    return None
