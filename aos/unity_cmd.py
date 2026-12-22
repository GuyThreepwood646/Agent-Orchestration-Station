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

A run that repeats the previous one unchanged is answered from its saved result instead (see saved_answer):
the same session, the same arguments, nothing in Assets, Packages or ProjectSettings changed since the last run,
and the last two runs ended with the same exit code. The answer says Unity was not started; --force runs it.

To stop a run you started in this lane, and nothing else:
    python -X utf8 <AOS>/aos/unity_cmd.py --stop
Never stop Unity by name: other sessions, AOS's own checks and the user run it too.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

ERROR_LINE = re.compile(r"error CS\d+|\bException\b|\bFailed\b|Scripts have compiler errors|\berror:|Error: ", re.I)
OWN = {"-projectPath": 1, "-batchmode": 0, "-nographics": 0, "-logFile": 1, "-quit": 0}
NO_QUIT_MIN = 30          # default hard limit for a --no-quit run
CRASHED = re.compile(r"Crash!!!|Fatal Error|Access violation|UnhandledException", re.I)


def kill_tree(p):
    """Kill Unity and the helper processes it started (shader compiler, licensing client)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    try:
        p.kill()
    except OSError:
        pass


def pid_file(project, logs):
    """Where a lane's running Unity is noted, for --stop."""
    key = hashlib.sha1(os.path.normcase(os.path.abspath(project)).encode("utf-8")).hexdigest()[:12]
    return os.path.join(logs, f"unity-lane-{key}.pid")


def command_line(pid):
    """The command line of a running process, or ''."""
    if os.name == "nt":
        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
               f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"]
    else:
        cmd = ["ps", "-o", "args=", "-p", str(int(pid))]
    try:
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                              timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def stop(project, logs):
    """--stop: end this lane's Unity run. The process must still be one on this project: Windows reuses ids."""
    path = pid_file(project, logs)
    try:
        with open(path, encoding="utf-8") as f:
            pid = int(f.read())
    except (OSError, ValueError):
        print("No Unity run of this lane is going.")
        return 0
    if os.path.normcase(project) not in os.path.normcase(command_line(pid)):
        print("No Unity run of this lane is going.")
    else:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.kill(pid, 9)
        print(f"Stopped this lane's Unity run (process {pid}).")
    forget(path, pid)
    return 0


def forget(path, pid):
    """Remove a lane's note, unless a newer run has written its own."""
    try:
        with open(path, encoding="utf-8") as f:
            mine = f.read().strip() == str(pid)
        if mine:
            os.remove(path)
    except OSError:
        pass


def fingerprint(project):
    """A hash of every file's path, size and time under Assets, Packages and ProjectSettings, or None when any
    of them cannot be read (then Unity just runs). Library is Unity's own cache and changes by itself."""
    h = hashlib.sha1()
    stack = [d for d in (os.path.join(project, n) for n in ("Assets", "Packages", "ProjectSettings"))
             if os.path.isdir(d)]
    try:
        while stack:
            top = stack.pop()
            with os.scandir(top) as it:
                for e in sorted(it, key=lambda e: e.name):
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    else:
                        st = e.stat(follow_symlinks=False)
                        h.update(f"{e.path}\0{st.st_size}\0{st.st_mtime_ns}\n".encode("utf-8", "replace"))
    except OSError:
        return None
    return h.hexdigest()


def run_key(project, exe, graphics, args):
    """What makes two runs the same run: project, arguments, graphics setting and the Unity build."""
    try:
        st = os.stat(exe)
        build = f"{st.st_size}:{st.st_mtime_ns}"
    except OSError:
        build = "?"
    return hashlib.sha1(json.dumps([os.path.normcase(os.path.abspath(project)), args, graphics, exe, build,
                                    input_files(args)])
                        .encode("utf-8")).hexdigest()


def input_files(args):
    """Size and time of every existing file the arguments name (also as -name=value), except the -testResults file,
    which the run writes itself: a method may read one, and a changed one must not get an old answer."""
    out, skip = [], False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a == "-testResults":
            skip = True
            continue
        for v in (a, a.split("=", 1)[1] if a.startswith("-") and "=" in a else ""):
            if v and not v.startswith("-") and os.path.isfile(v):
                st = os.stat(v)
                out.append([os.path.abspath(v), st.st_size, st.st_mtime_ns])
    return out


def results_file(args):
    """The -testResults file the run names (relative to where the session runs), or ''."""
    if "-testResults" in args and args.index("-testResults") + 1 < len(args):
        return os.path.abspath(args[args.index("-testResults") + 1])
    return ""


def saved_answer(state_path, sid, key, fp, args):
    """The saved record when this run repeats the last two unchanged and may be answered without Unity, else None.
    Only the same session's own runs count; two runs in a row that ended alike (one free rerun first)."""
    try:
        with open(state_path, encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        return None
    if not sid or fp is None or s.get("sid") != sid or s.get("key") != key or s.get("post") != fp:
        return None
    codes = s.get("codes") or []
    if len(codes) < 2 or codes[-1] != codes[-2]:
        return None
    if not os.path.isfile(s.get("log", "")) or (s.get("results") and not os.path.isfile(s["results"])):
        return None
    return s


def save_state(state_path, sid, key, pre, post, code, saved, args, clean):
    """Remember this run so an unchanged repeat can be answered. Nothing is kept for a run that did not end
    cleanly or could not be fingerprinted."""
    old = {}
    try:
        with open(state_path, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        pass
    if not (sid and clean and pre and post):
        old = None
    else:
        chain = old.get("sid") == sid and old.get("key") == key and old.get("post") == pre
        old = dict(sid=sid, key=key, post=post, log=saved, results=results_file(args), when=time.time(),
                   codes=((old.get("codes") or []) if chain else [])[-1:] + [code])
    try:
        if old is None:
            os.remove(state_path)
        else:
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(old, f)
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
    logs = os.environ.get("AOS_UNITY_LOG_DIR") or project
    if "--stop" in argv:
        return stop(project, logs)
    args, i, no_quit, own_limit, force = [], 0, False, None, False
    while i < len(argv):                       # the coordinator owns these; drop the session's copies
        a = argv[i]
        if a == "--no-quit":
            no_quit, i = True, i + 1
            continue
        if a == "--force":
            force, i = True, i + 1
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
    sid = os.environ.get("AOS_SESSION_ID", "")
    key = run_key(project, exe, graphics, args + ["--no-quit"] * no_quit)
    state_path = os.path.join(logs, f"unity-lane-{hashlib.sha1(key.encode()).hexdigest()[:12]}.state")
    pre = fingerprint(project)
    prev = None if force else saved_answer(state_path, sid, key, pre, args)
    if prev:
        print(f"Unity was NOT started: this repeats your last run with nothing changed in Assets, Packages or "
              f"ProjectSettings, and the last two runs ended alike. Saved result of the run at "
              f"{time.strftime('%H:%M:%S', time.localtime(prev['when']))}: Unity exited with code {prev['codes'][-1]}.\n"
              f"Its log: {prev['log']}" + (f"\nIts result file: {prev['results']}" if prev.get("results") else "")
              + "\nPass --force to run Unity anyway; do so too if you changed anything else the method reads "
              "(an environment variable, or a file outside these folders).")
        return prev["codes"][-1]
    saved = os.path.join(logs, f"unity-lane-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.log")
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
    note = pid_file(project, logs)
    try:
        with open(note, "w", encoding="utf-8") as f:
            f.write(str(p.pid))
    except OSError:
        pass
    late = ""
    try:
        code = p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(p)
        p.wait()
        code, late = 124, f"\nUnity timed out after {timeout / 60:g} minutes and was stopped."
        if no_quit:
            late += " With --no-quit the method must call EditorApplication.Exit when it is done."
    forget(note, p.pid)
    try:
        with open(saved, encoding="utf-8", errors="replace") as f:
            out = f.read() + late
    except OSError:
        out, saved = "(Unity wrote no log)" + late, "(not saved)"
    save_state(state_path, sid, key, pre, fingerprint(project), code, saved, args,
               code != 124 and saved != "(not saved)" and not CRASHED.search(out))
    errors = list(dict.fromkeys(l.strip() for l in out.splitlines() if ERROR_LINE.search(l)))
    if errors:
        print("Error lines:\n" + "\n".join(errors[:60]))
    print(f"\nFull log: {saved}\nEnd of output:\n{out[-4000:]}\nUnity exited with code {code}.")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
