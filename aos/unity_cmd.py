"""Run Unity headless for a unity-editor session, in the session's Unity lane.

A unity-editor session may run Unity only through this script (the guard refuses Unity.exe itself):
    python -X utf8 <AOS>/aos/unity_cmd.py -executeMethod Namespace.Class.Method [more Unity arguments]

The coordinator sets the Unity editor, the project folder and the time limit in the environment, so
the session cannot point Unity at another project (such as the main checkout the user has open).
It also decides, through AOS_UNITY_GRAPHICS, whether Unity starts with a graphics device (still
-batchmode, no window) so Editor code can render pictures; the session's own flags never change that.
Prints the error lines and the end of Unity's log, saves the whole log, and exits with Unity's code.

The wrapper adds -quit to every run but -runTests, so Unity exits once the method returns. A method that
works over several frames and calls EditorApplication.Exit itself (one that enters Play Mode to capture,
say) needs Unity to stay up: pass --no-quit with its -executeMethod. Unity then runs until the method
exits it, or until a hard time limit (30 minutes, or --timeout-min N; never past the coordinator's own
limit), when the wrapper kills Unity and its helper processes and exits with code 124.
"""
import os
import re
import shutil
import subprocess
import sys
import time

ERROR_LINE = re.compile(r"error CS\d+|\bException\b|\bFailed\b|Scripts have compiler errors|\berror:|Error: ", re.I)
OWN = {"-projectPath": 1, "-batchmode": 0, "-nographics": 0, "-logFile": 1, "-quit": 0}
NO_QUIT_MIN = 30          # default hard limit for a --no-quit run


def kill_tree(p):
    """Kill Unity and the helper processes it started (shader compiler, licensing client)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    try:
        p.kill()
    except OSError:
        pass


def main(argv):
    exe = os.environ.get("AOS_UNITY_EXE", "")
    project = os.environ.get("AOS_UNITY_PROJECT", "")
    if not exe or not os.path.isfile(exe):
        print("Unity is not available to this session (AOS_UNITY_EXE is not set or missing).")
        return 2
    if not project or not os.path.isdir(os.path.join(project, "ProjectSettings")):
        print(f"No Unity project at {project!r}.")
        return 2
    args, i, no_quit, own_limit = [], 0, False, None
    while i < len(argv):                       # the coordinator owns these; drop the session's copies
        a = argv[i]
        if a == "--no-quit":
            no_quit, i = True, i + 1
            continue
        if a == "--timeout-min":
            try:
                own_limit = float(argv[i + 1])
            except (IndexError, ValueError):
                print("--timeout-min needs a number of minutes.")
                return 2
            i += 2
            continue
        if a in OWN:
            i += 1 + OWN[a]
            continue
        args.append(a)
        i += 1
    if not args:
        print(__doc__)
        return 2
    if no_quit and "-executeMethod" not in args:
        print("--no-quit is only for -executeMethod runs whose method calls EditorApplication.Exit itself.")
        return 2
    seed = os.environ.get("AOS_UNITY_SEED_FROM", "")
    lib = os.path.join(project, "Library")
    if seed and os.path.isdir(seed) and not os.path.isdir(lib):
        print(f"First run in this lane: copying the Unity Library from {seed} (once; this can take a while).", flush=True)
        shutil.copytree(seed, lib, ignore=shutil.ignore_patterns("*.lock", "ShaderCache", "Bee"), dirs_exist_ok=True)
    graphics = os.environ.get("AOS_UNITY_GRAPHICS") == "1"
    logs = os.environ.get("AOS_UNITY_LOG_DIR") or project
    saved = os.path.join(logs, f"unity-lane-{time.strftime('%Y%m%d-%H%M%S')}.log")
    try:
        os.makedirs(logs, exist_ok=True)
    except OSError:
        pass
    # Unity writes its log to a file, not to a pipe: Unity's helper processes (shader compiler, licensing
    # client) inherit a pipe and keep it open after Unity exits, so reading one would wait on them too.
    cmd = [exe, "-batchmode", *([] if graphics else ["-nographics"]), "-projectPath", project, "-logFile", saved, *args]
    if "-runTests" not in args and not no_quit:
        cmd.append("-quit")
    limit = float(os.environ.get("AOS_UNITY_TIMEOUT_MIN", "60"))
    if no_quit or own_limit is not None:
        limit = min(limit, own_limit if own_limit is not None else NO_QUIT_MIN)
    timeout = max(limit, 0.1) * 60
    print("Running: Unity " + " ".join(cmd[1:]), flush=True)
    if no_quit:
        print(f"No -quit: Unity runs until the method calls EditorApplication.Exit, at most {limit:g} minutes.",
              flush=True)
    if not graphics:
        print("Unity has no graphics device in this lane (-nographics): rendering and pictures will fail.", flush=True)
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    late = ""
    try:
        code = p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(p)
        p.wait()
        code, late = 124, f"\nUnity timed out after {timeout / 60:g} minutes and was stopped."
        if no_quit:
            late += " With --no-quit the method must call EditorApplication.Exit when it is done."
    try:
        with open(saved, encoding="utf-8", errors="replace") as f:
            out = f.read() + late
    except OSError:
        out, saved = "(Unity wrote no log)" + late, "(not saved)"
    errors = list(dict.fromkeys(l.strip() for l in out.splitlines() if ERROR_LINE.search(l)))
    if errors:
        print("Error lines:\n" + "\n".join(errors[:60]))
    print(f"\nFull log: {saved}\nEnd of output:\n{out[-4000:]}\nUnity exited with code {code}.")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
