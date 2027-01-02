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

A -runTests run that passed is also kept for other sessions (see unity_results.py). When a later session asks for the
same tests on the same content (Assets, Packages and ProjectSettings, compared by content, so a commit and a new
checkout do not matter) with the same arguments, environment variables, graphics setting and Unity build, Unity is
not started: the session gets copies of that run's result file (at its own -testResults path), log and evidence files,
and the output says which session ran it and when. Only passes are shared, never a failure, a crash or a timeout, and
never an -executeMethod, --then or --no-quit run. Such runs need -testResults. --force always runs Unity; use it when
the tests read something outside those folders that changed.

Several methods in one Unity start: repeat --then Namespace.Class.Method after -executeMethod. They run in
order inside one start and stop at the first failure (a thrown exception, or a method that exits Unity with a code);
the exit code is that failure's. Unity itself runs only one -executeMethod per start, so the wrapper puts a
small Editor script (AosThenRunner, below) in Assets/_AosThen for the length of the run, which calls each method
by name, and removes it, with its .meta files, when the run ends (also after a stop or a timeout; a leftover from a
killed wrapper is removed by the next run). The folder is added to the project's .git/info/exclude, so it never
reaches a commit. Each method must finish inside its own call (no waiting over frames); one that does goes
in its own call (so does one that calls EditorApplication.Exit, which ends Unity: it goes last, or the wrapper
returns 3 and names the methods that did not run). --no-quit and -runTests are refused with --then. The output lists each method's result.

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

try:
    import unity_results                       # run as a script, from this folder
    import unity_runs
except ImportError:
    from aos import unity_results, unity_runs

ERROR_LINE = re.compile(r"error CS\d+|\bException\b|\bFailed\b|Scripts have compiler errors|\berror:|Error: ", re.I)
OWN = {"-projectPath": 1, "-batchmode": 0, "-nographics": 0, "-logFile": 1, "-quit": 0}
EARLY_EXIT = 3            # a --then run that Unity ended with code 0 before every method was ok
NO_RESULTS = 4            # a test run with no fresh results file to believe (or the old one could not be removed)
NO_QUIT_MIN = 30          # default hard limit for a --no-quit run
THEN_LINE = re.compile(r"\[AOS-THEN\] (begin|ok|FAILED) (\d+)/(\d+) (\S+)")
METHOD_NAME = re.compile(r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*)+$")
RUNNER_MARK = "// AOS-THEN-RUNNER"
RUNNER_DIR = os.path.join("Assets", "_AosThen")
RUNNER_CS = RUNNER_MARK + """: written by aos/unity_cmd.py for one --then run and removed after it. Never commit.
#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;

public static class AosThenRunner
{
    public static void Run()
    {
        var names = new List<string>();
        var a = Environment.GetCommandLineArgs();
        for (int i = 0; i < a.Length - 1; i++) if (a[i] == "-aosThen") names.Add(a[i + 1]);
        for (int n = 0; n < names.Count; n++)
        {
            string tag = (n + 1) + "/" + names.Count + " " + names[n];
            Debug.Log("[AOS-THEN] begin " + tag);
            string err = Call(names[n]);
            if (err != null)
            {
                Debug.LogError("[AOS-THEN] FAILED " + tag + ": " + err);
                throw new Exception("[AOS-THEN] FAILED " + tag);
            }
            Debug.Log("[AOS-THEN] ok " + tag);
        }
    }

    static string Call(string full)
    {
        try
        {
            int dot = full.LastIndexOf('.');
            Type type = null;
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                type = asm.GetType(full.Substring(0, dot), false);
                if (type != null) break;
            }
            if (type == null) return "no type " + full.Substring(0, dot);
            var m = type.GetMethod(full.Substring(dot + 1), BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
            if (m == null || m.GetParameters().Length != 0) return "no static method without parameters " + full;
            m.Invoke(null, null);
            return null;
        }
        catch (TargetInvocationException e) { return e.InnerException.ToString(); }
        catch (Exception e) { return e.ToString(); }
    }
}
#endif
"""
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


def remove_runner(project):
    """Remove AosThenRunner's folder and .meta files, when it is the wrapper's own."""
    d = os.path.join(project, RUNNER_DIR)
    try:
        with open(os.path.join(d, "Editor", "AosThenRunner.cs"), encoding="utf-8") as f:
            ours = f.readline().startswith(RUNNER_MARK)
    except OSError:
        ours = False
    if ours:
        shutil.rmtree(d, ignore_errors=True)
    if ours and os.path.isfile(d + ".meta"):
        try:
            os.remove(d + ".meta")
        except OSError:
            pass


def write_runner(project):
    """Put AosThenRunner in the project for one run. False when the folder is taken by something else."""
    remove_runner(project)
    d = os.path.join(project, RUNNER_DIR)
    if os.path.exists(d) or os.path.exists(d + ".meta"):
        return False
    try:                                       # local ignore (never committed), best effort
        r = subprocess.run(["git", "-C", project, "rev-parse", "--git-path", "info/exclude"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=30)
        path = os.path.join(project, r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else ""
        if path:
            have = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
            add = [l for l in ("_AosThen/", "_AosThen.meta") if l not in have.splitlines()]
            if add:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "a", encoding="utf-8") as f:
                    f.write(("" if not have or have.endswith("\n") else "\n") + "\n".join(add) + "\n")
    except (OSError, subprocess.SubprocessError):
        pass
    os.makedirs(os.path.join(d, "Editor"))
    with open(os.path.join(d, "Editor", "AosThenRunner.cs"), "w", encoding="utf-8", newline="\n") as f:
        f.write(RUNNER_CS)
    return True


def then_states(out):
    """Each method's last runner line in the log: {number: begin | ok | FAILED}."""
    return {int(m.group(2)): m.group(1) for m in THEN_LINE.finditer(out)}


def early_exit(out, names):
    """For a --then run that Unity ended with code 0: one line naming the method that ended it and those that did not
    run, or '' when every method reported ok."""
    state = then_states(out)
    todo = [n for n in range(1, len(names) + 1) if state.get(n) != "ok"]
    if not todo:
        return ""
    first = todo[0]
    if todo == [len(names)] and state.get(first) == "begin":
        return ""                                # the last method ended Unity itself: nothing was left to run
    rest = [names[n - 1] for n in todo[1:]] if state.get(first) == "begin" else [names[n - 1] for n in todo]
    who = f"method {first} ({names[first - 1]}) ended Unity itself" if state.get(first) == "begin" else \
        f"Unity ended before method {first} ({names[first - 1]})"
    return f"Unity exited with code 0 but {who}; not run: {', '.join(rest) or 'none'}. Put a method that calls EditorApplication.Exit last or in its own call."


def then_summary(out, names, code):
    """One line per method of a --then run: ok, FAILED, or not run, from the runner's lines in the log."""
    state = then_states(out)
    lines = []
    for n, name in enumerate(names, 1):
        k = state.get(n)
        lines.append(f"  {n}. {name}: " + {"ok": "ok", "FAILED": "FAILED"}.get(
            k, "stopped inside it (exit code %s)" % code if k == "begin" else "not run"))
    return "Methods in this start:\n" + "\n".join(lines)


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


def _open_in_unity(library):
    """Whether a Unity editor has the project of this Library open: Unity holds Temp/UnityLockfile while it runs."""
    return os.path.exists(os.path.join(os.path.dirname(library), "Temp", "UnityLockfile"))


def seed_library(seeds, lib):
    """Copy a Library into a lane that has none, from the first of seeds (os.pathsep-separated) that exists and
    has no editor open on it. A copy that an editor started on part way through is dropped, since its database
    may be torn; Unity then imports from scratch, which is only slower."""
    if os.path.isdir(lib):
        return
    for seed in [p for p in (seeds or "").split(os.pathsep) if p]:
        if not os.path.isdir(seed) or _open_in_unity(seed):
            continue
        print(f"First run in this lane: copying the Unity Library from {seed} (once; this can take a while).", flush=True)
        try:
            shutil.copytree(seed, lib, ignore=shutil.ignore_patterns("*.lock", "ShaderCache", "Bee"), dirs_exist_ok=True)
        except (OSError, shutil.Error) as e:
            print(f"The copy failed ({e}); Unity imports the project instead.", flush=True)
            shutil.rmtree(lib, ignore_errors=True)
            return
        if _open_in_unity(seed):
            print("Unity opened the source project during the copy; dropping it so Unity imports instead.", flush=True)
            shutil.rmtree(lib, ignore_errors=True)
        return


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
    args, i, no_quit, own_limit, force, then = [], 0, False, None, False, []
    while i < len(argv):                       # the coordinator owns these; drop the session's copies
        a = argv[i]
        if a == "--no-quit":
            no_quit, i = True, i + 1
            continue
        if a == "--force":
            force, i = True, i + 1
            continue
        if a == "--then":
            if i + 1 >= len(argv) or not METHOD_NAME.match(argv[i + 1]):
                print("--then needs Namespace.Class.Method.")
                return 2
            then.append(argv[i + 1])
            i += 2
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
    names = []
    if then and no_quit:
        print("--no-quit cannot be combined with --then: the later methods would never run. Give the method that needs "
              "--no-quit its own call.")
        return 2
    if then:
        if args.count("-executeMethod") != 1 or args.index("-executeMethod") + 1 >= len(args) or "-runTests" in args:
            print("--then needs exactly one -executeMethod Namespace.Class.Method before it, and is not for -runTests.")
            return 2
        at = args.index("-executeMethod") + 1
        names = [args[at]] + then
        if not all(METHOD_NAME.match(n) for n in names):
            print("-executeMethod needs Namespace.Class.Method.")
            return 2
        args[at] = "AosThenRunner.Run"
        args += [x for n in names for x in ("-aosThen", n)]
    remove_runner(project)                     # a leftover of a killed run
    seed_library(os.environ.get("AOS_UNITY_SEED_FROM", ""), os.path.join(project, "Library"))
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
    share = None                               # passing test runs are shared with other sessions
    if "-runTests" in args and "-executeMethod" not in args:
        try:
            share = unity_results.Share(project, exe, graphics, args, logs)
        except unity_results.NoKey as e:
            print(f"This run is not shared with other sessions: {e}.", flush=True)
        answer = share.reuse() if share and not force else ""
        if answer:
            print(answer)
            return 0
    if names and not write_runner(project):
        print(f"{RUNNER_DIR} exists in the project and is not the wrapper's: cannot run --then. Call each method alone.")
        return 2
    saved = os.path.join(logs, f"unity-lane-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.log")
    try:
        os.makedirs(logs, exist_ok=True)
    except OSError:
        pass
    # Unity writes its log to a file, not to a pipe: Unity's helper processes (shader compiler, licensing
    # client) inherit a pipe and keep it open after Unity exits, so reading one would wait on them too.
    cmd = [exe, "-batchmode", *([] if graphics else ["-nographics"]), "-projectPath", project, "-logFile", saved, *args]
    gpu = os.environ.get("AOS_UNITY_GPU_INDEX", "").strip()
    if graphics and gpu.isdigit():
        # The card AOS's Settings chose. Unity 6 ignores "-force-device-index=N": only the spaced form works.
        cmd[1:1] = ["-force-device-index", gpu]
    if "-runTests" not in args and not no_quit:
        cmd.append("-quit")
    # The Unity Accelerator (tools.unity.accelerator), when set; a run that quits waits for its uploads.
    cmd = unity_runs.add_accel(cmd, os.environ.get("AOS_UNITY_ACCELERATOR", ""))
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
    results = list(unity_results.result_places(args, project).values())
    why = unity_results.drop_results(results)
    if why:
        remove_runner(project)
        print(f"no fresh test results: {why}")
        return NO_RESULTS
    if share:
        share.before()
    started = time.time()
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        remove_runner(project)
        raise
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
    unity_runs.record(os.environ.get("AOS_UNITY_LOG_DIR", ""), started, time.time(), "lane", code)
    if names:
        remove_runner(project)
    try:
        with open(saved, encoding="utf-8", errors="replace") as f:
            out = f.read() + late
    except OSError:
        out, saved = "(Unity wrote no log)" + late, "(not saved)"
    if names and code == 0 and early_exit(out, names):
        print(early_exit(out, names))
        code = EARLY_EXIT
    why = unity_results.stale_results(results, started) if results and code == 0 else ""
    if why:
        code = NO_RESULTS
    clean = not why and code != 124 and saved != "(not saved)" and not CRASHED.search(out)
    save_state(state_path, sid, key, pre, fingerprint(project), code, saved, args, clean)
    kept = share.finish(code, saved, clean) if share else ""
    summary = then_summary(out, names, code) if names else ""
    errors = list(dict.fromkeys(l.strip() for l in out.splitlines() if ERROR_LINE.search(l)))
    if errors:
        print("Error lines:\n" + "\n".join(errors[:60]))
    if summary:
        print("\n" + summary)
    print(f"\nFull log: {saved}\nEnd of output:\n{out[-4000:]}\n" + (kept + "\n" if kept else "")
          + (f"no fresh test results: {why}" if why else f"Unity exited with code {code}."))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
