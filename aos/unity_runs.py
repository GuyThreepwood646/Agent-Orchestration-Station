"""Unity starts AOS makes: a record of each run's time, and the Unity Accelerator arguments.

Every Unity start AOS makes goes through aos/tools.py (batch checks and shard runs) or aos/unity_cmd.py (a
unity-editor session's wrapper). Both append one line per run to <project .aos>/logs/unity-runs.jsonl
({"start", "end", "source", "code"}), which Reports reads for Unity run time per day. The file is
small (one line per Unity start) and only appended to.

This module is imported by aos/unity_cmd.py as a script too, so it imports nothing from the aos package.
"""
import json
import os
import re
import socket

RUNS_FILE = "unity-runs.jsonl"


def record(logs, start, end, source, code=None):
    """Append one Unity run to logs/unity-runs.jsonl. Never raises: a run is not failed for its record."""
    if not logs:
        return
    try:
        os.makedirs(logs, exist_ok=True)
        with open(os.path.join(logs, RUNS_FILE), "a", encoding="utf-8") as f:
            f.write(json.dumps({"start": round(start, 2), "end": round(end, 2), "source": source,
                                "code": code}) + "\n")
    except OSError:
        pass


def read(logs, since=0):
    """The recorded runs that ended at or after since, oldest first: [{start, end, source, code}]."""
    out = []
    try:
        with open(os.path.join(logs, RUNS_FILE), encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    if float(r["end"]) >= since and float(r["end"]) >= float(r["start"]):
                        out.append(r)
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        pass
    return out


# The Editor's Unity Accelerator arguments, from Unity's manual, "Editor command line arguments", section
# "Unity Accelerator arguments" (Unity 6.3 LTS):
#   https://docs.unity.com/en-us/engine/6000.3/manual/unity-editor/command-line-arguments/editor
# -EnableCacheServer turns it on and needs -cacheServerEndpoint <host:port>; -cacheServerEnableDownload and
# -cacheServerEnableUpload take true or false; -cacheServerWaitForUploadCompletion keeps a run that ends with
# -quit open until its uploads are done (the -quit section of the same page asks for it). The manual says these
# override the Editor Preferences; it does not say they override a project's own Accelerator mode.
def accel_args(endpoint, quits):
    """The cache-server arguments for one Unity start, or [] when no Accelerator is set. quits: the run ends
    with -quit (it waits for its uploads). A -runTests run quits by itself, so it waits too."""
    endpoint = (endpoint or "").strip()
    if not endpoint:
        return []
    args = ["-EnableCacheServer", "-cacheServerEndpoint", endpoint,
            "-cacheServerEnableDownload", "true", "-cacheServerEnableUpload", "true"]
    return args + (["-cacheServerWaitForUploadCompletion"] if quits else [])


def add_accel(cmd, endpoint):
    """cmd with the Accelerator arguments added after it, unless it already names a cache server."""
    if not (endpoint or "").strip() or any(str(a).lower() == "-enablecacheserver" for a in cmd):
        return list(cmd)
    lower = [str(a).lower() for a in cmd]
    quits = "-quit" in lower or "-runtests" in lower
    return list(cmd) + accel_args(endpoint, quits)


def reachable(endpoint, timeout=2.0):
    """'' when something accepts a TCP connection at host:port, else why not."""
    m = re.fullmatch(r"(?:ssl://)?\[?([^\]\s]+?)\]?:(\d{1,5})", (endpoint or "").strip())
    if not m:
        return f"{endpoint!r} is not host:port"
    try:
        with socket.create_connection((m.group(1), int(m.group(2))), timeout=timeout):
            return ""
    except OSError as e:
        return f"nothing answers at {endpoint} ({e.__class__.__name__})"


# How the project's own Project Settings > Editor > Accelerator Cache Server is stored in
# ProjectSettings/EditorSettings.asset. Unity's manual names the choices (Use global settings, Enabled,
# Disabled) but not the file's keys; m_CacheServerMode 0, 1, 2 is how Unity writes them.
MODES = {"0": "leave the Accelerator to the global Preferences setting", "1": "turn the Accelerator on",
         "2": "turn the Accelerator off"}


def project_setting(project):
    """What the Unity project's own settings say about the Accelerator, in plain words, or '' when the file
    cannot be read. From Unity 6.5, Cache Import Results is off by default in new projects (Unity manual,
    "Accelerator caching": https://docs.unity.com/en-us/engine/6000.7/manual/assets-and-media/importing-caching-assets/accelerator-caching)."""
    try:
        with open(os.path.join(project, "ProjectSettings", "EditorSettings.asset"), encoding="utf-8",
                  errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    keys = dict(re.findall(r"^[ \t]*(m_CacheServer\w*|m_\w*ImportResult\w*)[ \t]*:[ \t]*(.*?)[ \t]*$", text, re.M))
    mode = keys.get("m_CacheServerMode")
    parts = [f"The project's Editor settings {MODES.get(mode, 'set an unknown Accelerator mode ' + repr(mode))}"
             if mode is not None else "The project's Editor settings do not set an Accelerator mode"]
    if keys.get("m_CacheServerEndpoint"):
        parts.append(f"with the address {keys['m_CacheServerEndpoint']}")
    caching = next((v for k, v in keys.items() if "ImportResult" in k), None)
    if caching is not None:
        parts.append("and import-result caching is " + ("on" if caching.strip() in ("1", "true") else "off"))
    else:
        parts.append("and they do not say whether import results are cached (from Unity 6.5 a new project "
                     "does not cache them unless Cache Import Results is turned on)")
    return " ".join(parts) + "."
