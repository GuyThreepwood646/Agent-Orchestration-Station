"""Jobs on other machines over SSH (Settings > Machines; aos/machines.py holds the machine list and placement).

Two job kinds run here: `test`, the batch's test_command, and `blender-render`, the 3D review's Blender renders
(run_render, called from aos/geom.py). Each job gets a row in the jobs table (store.jobs; aos/machines.py's
MemoryJobs when there is no database) with its machine, state, times and deadline. A result that arrives after
AOS gave up on the machine and ran the job here is dropped and logged.

A test job: placement (machines.place) picks a machine that takes tests from this project, is within its hours
and has room by its live readings less the reservations in its ledger, else the tests run here. The job's own
ssh call takes its reservation in that ledger (and gives it back when it ends); a machine that has no room by
then is passed over for the next one. Its time limit is this PC's, scaled by the machine's benchmark. A machine that does not answer is woken when it has a
MAC address (one bounded wait), else, or when the wait ends, the tests run here. A test that fails there runs again
on another machine or here before any item is blamed. Every job runs under systemd-inhibit when the machine has
it, so it stays awake while it works (its screen may still turn off). A job returns the files its kind names
(machines.RETURNS) over the same SSH connection, base64 after its output.

The test job itself: the tested commit is pushed over SSH to a bare
repository on that machine, checked out into a folder that is kept between runs (so installs and
caches survive), the optional setup command runs, then the tests. Only the test's own exit code
decides the batch. When the machine cannot be reached, or anything before the tests fails (push,
checkout, setup), the tests run here as before and the batch log says why.

Never sent: the worktree's untracked files, worktree_setup.env, ports, and tool checks (unity,
blender), which always run here. With dev_server.for_batch on the tests stay here, since they need
the server this machine starts.

The other machine needs: an SSH server, a key-based login that works without a password prompt
(BatchMode), git and bash. flock and timeout (util-linux and coreutils, on every Linux) are used
when present.
"""
import base64
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import tarfile
import threading
import time

from . import machines

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
READY = "AOS-REMOTE-READY"         # printed on the other machine right before the tests start
SETUP_FAILED = 98
LOCKED = 97
TIMED_OUT = 124                    # timeout(1)'s exit code
UNREACHABLE = 255                  # ssh's own exit code for a connection failure
MARGIN = 180                       # seconds on top of the test timeout for connecting, pushing and setup
GRACE = 600                        # a job AOS gave up on may still answer this much later (its result is dropped)
RESULTS_BEGIN, RESULTS_END = "AOS-RESULTS-BEGIN", "AOS-RESULTS-END"
RESULTS_CAP = 64 * 1024 * 1024     # most bytes of returned files (base64) per job


def _part(cfg, key):
    """cfg[key] from a Config or a plain dict, or None."""
    try:
        return cfg[key]
    except (KeyError, TypeError):
        return None


def test_machines(cfg):
    """The machines that are on and take this project's tests (the app list joined with its machine_use)."""
    return [m for m in machines.for_project(cfg) if m.get("enabled") and "test" in (m.get("kinds") or [])
            and (m.get("address") or "").strip()]


def wanted(cfg, cmd):
    """True when this batch check should go to another machine (placement still may run it here)."""
    if _part(cfg, "local_mode"):
        return False                   # Local Mode never pushes: the batch's tests run on this PC
    if not test_machines(cfg):
        return False
    if not (cmd or "").strip() or cmd.strip() != (_part(cfg, "test_command") or "").strip():
        return False
    return not (_part(cfg, "dev_server") or {}).get("for_batch")


def project_name(repo):
    """A folder name for this project on the other machine: the repo's name plus a short hash of its path,
    so two checkouts of one project never share a folder."""
    base = re.sub(r"[^A-Za-z0-9._-]", "-", os.path.basename(os.path.normpath(repo))) or "repo"
    return f"{base}-{hashlib.sha1(os.path.normcase(os.path.abspath(repo)).encode()).hexdigest()[:8]}"


def _folder_sh(folder):
    """The folder as a shell word on the other machine, with ~ still expanding."""
    folder = (folder or "~/aos-remote").strip().rstrip("/") or "~/aos-remote"
    if folder == "~":
        return '"$HOME"'
    if folder.startswith("~/"):
        return '"$HOME"/' + shlex.quote(folder[2:])
    return shlex.quote(folder)


def _git_url(r, name):
    folder = (r.get("folder") or "~/aos-remote").strip().rstrip("/") or "~/aos-remote"
    path = ("/" + folder) if folder.startswith("~") else folder
    port = int(r.get("port") or 22)
    host = r["host"].strip()
    return f"ssh://{host}{':' + str(port) if port != 22 else ''}{path}/{name}.git"


SSH = None      # tests put a fake ssh here, as an argv list


def ssh_cmd():
    return list(SSH) if SSH else [shutil.which("ssh") or "ssh"]


def ssh_options(r):
    """Options for every ssh call: never prompt (a missing key or unknown host fails at once), give up on a
    machine that does not answer within connect_timeout_s."""
    opts = ["-o", "BatchMode=yes", "-o", f"ConnectTimeout={int(r.get('connect_timeout_s') or 5)}",
            "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=4"]
    key = (r.get("identity_file") or "").strip()
    if key:
        opts += ["-i", os.path.expanduser(key)]
    return opts


def ssh_argv(r, remote_cmd):
    port = int(r.get("port") or 22)
    return [*ssh_cmd(), *ssh_options(r), *(["-p", str(port)] if port != 22 else []), r["host"].strip(), remote_cmd]


def git_ssh_command(r):
    """GIT_SSH_COMMAND for the push (git runs it through sh, so forward slashes and quotes)."""
    words = [w.replace("\\", "/") for w in [*ssh_cmd(), *ssh_options(r)]]
    return " ".join(shlex.quote(w) for w in words)


def prepare_script(r, name):
    """Makes the folder and the bare repository the push goes to. Exit 0 also proves the machine answers."""
    f = _folder_sh(r.get("folder"))
    return f"mkdir -p {f} && cd {f} && {{ test -d {name}.git || git init -q --bare {name}.git; }} && echo ok"


def run_script(r, name, cmd, timeout_s, take=""):
    """Check out the pushed commit into the kept folder, run setup, then the tests under timeout. take: the
    ledger block (machines.ledger_block) that holds this job's reservation, taken once the project lock is held."""
    f = _folder_sh(r.get("folder"))
    setup = (r.get("setup_command") or "").strip()
    lines = [
        "set -e",
        f"cd {f}",
        # One batch at a time per project on that machine; wait as long as a whole run may take.
        f"if command -v flock >/dev/null 2>&1; then exec 9>{name}.lock; "
        f"flock -w {int(timeout_s) + 60} 9 || {{ echo 'another batch held the test machine too long'; exit {LOCKED}; }}; fi",
        *([take] if take else []),
        f"mkdir -p {name} && cd {name}",
        "test -d .git || git init -q",
        f"git fetch -q --force ../{name}.git +refs/aos/run:refs/aos/run",
        "git checkout -q -f --detach refs/aos/run",
        "git clean -q -fd",          # untracked files go; ignored ones (installs, caches) stay
        'echo "on $(hostname): $(git rev-parse --short HEAD) in $(pwd)"',
    ]
    if setup:
        lines.append(f"echo '$ {setup.replace(chr(39), '')}'")
        lines.append(f"bash -lc {shlex.quote(setup)} 9>&- || exit {SETUP_FAILED}")
    lines += [
        f"echo {READY}",
        "set +e",
        # 9>&-: the lock stays with this script. A helper the tests leave running (dotnet's compiler server,
        # a gradle daemon) must not inherit it, or every later run would wait for that helper to exit.
        f"touch ../{name}.stamp",     # outside the checkout: only files the tests write after this come back
        f"if command -v timeout >/dev/null 2>&1; then timeout -k 30 {int(timeout_s)} bash -lc {shlex.quote(cmd)} 9>&-; "
        f"else bash -lc {shlex.quote(cmd)} 9>&-; fi",
        "rc=$?",
        returns_script("test", f"../{name}.stamp"),
        "exit $rc",
    ]
    return "\n".join(lines)


def returns_script(kind, stamp=""):
    """Shell lines that print the files this job kind returns (machines.RETURNS), as a base64 tar.gz between two
    markers, after the job's own output. With a stamp, only files newer than it (ignored folders survive runs)."""
    pats = " ".join(machines.RETURNS[kind])           # fixed patterns from the code, never from settings
    newer = f' && [ "$f" -nt {stamp} ]' if stamp else ""
    return (f"shopt -s globstar nullglob; aos_files=(); for f in {pats}; do [ -f \"$f\" ]{newer} && aos_files+=(\"$f\"); "
            f"done; if [ ${{#aos_files[@]}} -gt 0 ] && command -v base64 >/dev/null 2>&1; then echo; echo {RESULTS_BEGIN}; "
            f"tar -czf - -- \"${{aos_files[@]}}\" | base64 -w0 | head -c {RESULTS_CAP}; echo; echo {RESULTS_END}; fi")


def inhibit(script):
    """The remote command for a job script: under systemd-inhibit when the machine has it and allows it, so it
    stays awake only while the job runs (sleep:idle; the screen may turn off)."""
    # The script appears once (a long command line is cut short on some systems), in a variable.
    return (f"aos_job={shlex.quote(script)}; if command -v systemd-inhibit >/dev/null 2>&1 && systemd-inhibit "
            "--what=sleep:idle --who=AOS --why='AOS check' true >/dev/null 2>&1; then exec systemd-inhibit "
            "--what=sleep:idle --who=AOS --why='AOS job' bash -c \"$aos_job\"; else exec bash -c \"$aos_job\"; fi")


def split_results(out):
    """(output without the returned files, the tar.gz bytes or None)."""
    i = out.find(RESULTS_BEGIN)
    if i < 0:
        return out, None
    j = out.find(RESULTS_END, i)
    blob = out[i + len(RESULTS_BEGIN):j if j >= 0 else len(out)]
    rest = out[:i].rstrip("\r\n") + ("\n" + out[j + len(RESULTS_END):].strip() if j >= 0 else "")
    try:
        return rest, base64.b64decode("".join(blob.split()), validate=False)
    except (ValueError, TypeError):
        return rest, None


def unpack(blob, dest, strip=""):
    """Extract a returned tar.gz into dest: regular files only, never outside dest. [paths written]."""
    done = []
    if not blob:
        return done
    root = os.path.abspath(dest)
    try:
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
            for mem in tf.getmembers():
                name = mem.name.replace("\\", "/")
                if strip and name.startswith(strip):
                    name = name[len(strip):]
                if not mem.isfile() or not name or name.startswith("/") or ".." in name.split("/"):
                    continue
                path = os.path.abspath(os.path.join(root, name))
                if not path.startswith(root + os.sep):
                    continue
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with tf.extractfile(mem) as src, open(path, "wb") as f:
                    shutil.copyfileobj(src, f)
                done.append(path)
    except (tarfile.TarError, OSError, EOFError):
        pass
    return done


def _call(argv, timeout, env=None, cwd=None, input=None):
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=NO_WINDOW, env=env, input=input)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return None, "timed out"
    except OSError as e:
        return UNREACHABLE, str(e)




def check(m, projects=None):
    """The Add machine check for Settings (machines.check): every step, with the fix for each missing piece, the
    hardware record and the suggested roles for the open projects."""
    return machines.check(m, call=_call, projects=projects)


def _jobs(store):
    return store if store is not None and hasattr(store, "job_start") else machines.MEMORY


def _down(code):
    return code is None or code == UNREACHABLE


def _reach(m, r, script, note, wait):
    """Run a short first script there; wake a machine that does not answer (when it can be woken) and try once
    more. (exit code, output)."""
    code, out = _call(ssh_argv(r, script), wait)
    if _down(code) and machines.wake_and_wait(m, note):
        code, out = _call(ssh_argv(r, script), wait)
    return code, out


def _supervise(jobs, jid, argv, limit, note, label, parse, input=None):
    """Run one job's ssh call in a thread and wait until its deadline. The thread records the result; a result
    that comes after AOS gave up (job_give_up) is refused by the job record and dropped. (accepted, parsed)."""
    box = {}

    def work():
        code, out = _call(argv, limit + GRACE, input=input)
        parsed = parse(code, out)
        box["parsed"] = parsed
        box["accepted"] = jobs.job_finish(jid, parsed["state"], parsed.get("code"), parsed.get("why", ""))
        if not box["accepted"]:
            try:
                note(f"a late result from {label} was dropped (AOS had already run the job here)")
            except (ValueError, OSError):        # the batch log may be closed by now
                pass

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(limit)
    if t.is_alive():
        if jobs.job_give_up(jid, f"no result within {int(limit)} s"):
            note(f"{label} gave no result within {int(limit)} s: AOS gave up on it and runs the job here")
            return False, None
        t.join()                                  # it finished just now
    return box.get("accepted", False), box.get("parsed")


def run(cfg, repo, wt, cmd, timeout_s, note, store=None, batch_id=None, results_dir=None):
    """Run cmd (the batch's test_command) on a machine at wt's HEAD (placement: machines.place, by room).
    Returns (exit_code, output) when the tests ran there, ("timeout", output) when they hit the time limit,
    or None when they did not run there: the caller runs them here (note() has said why). A failure there runs
    once more on another machine with room, or returns None so it runs here, before any item is blamed."""
    jobs = _jobs(store)
    rows = test_machines(cfg)
    need, limits = machines.need_for(cfg, "test"), machines.limits_for(cfg)
    tried, failed = [], None
    while True:
        m, why = machines.place(rows, "test", need, limits, exclude=tried)
        if not m:
            if not tried:
                note(f"no machine has room for tests ({why or 'none set'}); running the tests here")
            elif failed:
                note("no other machine has room: running the tests here before blaming any item")
            else:
                note(f"no machine has room for tests now ({why}); running the tests here")
            return None
        tried.append(m["name"])
        res = _test_on(m, cfg, repo, wt, cmd, timeout_s, note, jobs, batch_id, results_dir, need, limits)
        if res == "noroom":
            continue
        if res is None:
            return None
        code, out = res
        if code == 0 or code == "timeout" or failed:
            if failed and code == 0:
                note(f"the tests passed on {m['name']} after failing on {failed} (that machine, not the code)")
            return res
        failed = m["name"]
        note(f"the tests failed on {m['name']} (exit {code}):\n{out.strip()[-3000:]}\n"
             "running them once more, on another machine or here, before blaming any item")


def _no_room(out):
    """The reason after AOS-NO-ROOM in a job's output, or ""."""
    i = (out or "").find("AOS-NO-ROOM")
    return (out[i + len("AOS-NO-ROOM"):].splitlines() or [""])[0].strip() or "no room" if i >= 0 else ""


def _test_on(m, cfg, repo, wt, cmd, timeout_s, note, jobs, batch_id, results_dir, need=None, limits=None):
    """One try on machine m: None runs the tests here, "noroom" tries the next machine, else the result."""
    need = need or machines.need_for(cfg, "test")
    limits = limits or machines.limits_for(cfg)
    r = machines.spec(m)
    host = f"{m['name']} ({r['host']})"
    name = project_name(repo)
    cmd = (r.get("test_command") or "").strip() or cmd
    wait = int(r.get("connect_timeout_s") or 5) + 20

    code, out = _reach(m, r, prepare_script(r, name), note, wait)
    if code != 0:
        note(f"test machine {host} not used ({'no answer' if code is None else out.strip()[-300:] or f'exit {code}'}); "
             "running the tests here")
        return None

    env = {**os.environ, "GIT_SSH_COMMAND": git_ssh_command(r), "GIT_SSH_VARIANT": "ssh", "GIT_TERMINAL_PROMPT": "0"}
    code, out = _call(["git", "push", "-q", "--force", "--no-verify", _git_url(r, name), "HEAD:refs/aos/run"],
                      max(120, wait), env=env, cwd=wt)
    if code != 0:
        note(f"pushing to the test machine {host} failed ({out.strip()[-300:]}); running the tests here")
        return None

    limit = machines.scaled_timeout(m, timeout_s)
    note(f"running on {host}: {cmd}" + (f" (time limit {limit / 60:g} min, scaled by its benchmark)"
                                        if limit != timeout_s else ""))
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=wt, capture_output=True, text=True,
                          creationflags=NO_WINDOW).stdout.strip()
    jid = jobs.job_start("test", m["name"], head, time.time() + limit + MARGIN, batch_id=batch_id)

    def parse(code, out):
        before, sep, after = out.partition(READY)
        after, blob = split_results(after.lstrip("\r\n"))
        if not sep:
            why = ("its setup command failed" if code == SETUP_FAILED else
                   "another batch held it" if code == LOCKED else
                   "no room: " + _no_room(out) if code == machines.ROOM_NO else
                   "no answer" if code is None else f"exit {code}")
            return {"state": "failed_start", "why": why, "before": before, "code": code}
        state = "timeout" if code is None or code == TIMED_OUT else "done" if code == 0 else "failed"
        return {"state": state, "code": code, "before": before, "after": after, "blob": blob}

    take = machines.ledger_block(m, need, limits, limit + MARGIN, jid, machines.who(
        os.path.basename(os.path.normpath(repo)), jid, "test", f"batch-{batch_id}" if batch_id else ""))
    machines._reserve_cached(m, need)          # until the next reading, so a second job here sees it
    ok, p = _supervise(jobs, jid, ssh_argv(r, inhibit(run_script(r, name, cmd, limit, take))), limit + MARGIN, note,
                       host, parse)
    if not ok or p is None:
        return None
    if p["state"] == "failed_start" and p.get("code") == machines.ROOM_NO:
        machines.forget_room(m)
        note(f"{host} had no room when the job started ({p['why'][9:]}); trying the next machine")
        return "noroom"
    machines.forget_room(m)                    # its reservation is given back: read it afresh next time
    if p["state"] == "failed_start":
        note(f"the test machine {host} could not start the tests ({p['why']}):\n{p['before'].strip()[-3000:]}\n"
             "running the tests here")
        return None
    if p["before"].strip():
        note(p["before"].strip()[-2000:])
    if p["blob"] and results_dir:
        got = unpack(p["blob"], os.path.join(results_dir, f"job-{jid}"))
        if got:
            note(f"{len(got)} result file(s) from {m['name']} in {os.path.join(results_dir, f'job-{jid}')}")
    if p["state"] == "timeout":
        return "timeout", p["after"]
    return p["code"], p["after"]


# ------------------------------------------------------------------------------------------- Blender renders
def _mesh_files(mesh):
    """The mesh and the files beside it that it names (a .gltf's buffers and images, an .obj's .mtl and its
    textures): [(path here, name there)]. Secrets are never sent."""
    mesh = os.path.abspath(mesh)
    folder = os.path.dirname(mesh)
    out = [(mesh, os.path.basename(mesh))]
    names = []
    ext = os.path.splitext(mesh)[1].lower()
    try:
        if ext == ".gltf":
            data = json.load(open(mesh, encoding="utf-8"))
            names = [x.get("uri", "") for key in ("buffers", "images") for x in data.get(key, []) if isinstance(x, dict)]
        elif ext == ".obj":
            for line in open(mesh, encoding="utf-8", errors="replace"):
                if line.startswith("mtllib "):
                    mtl = line.split(None, 1)[1].strip()
                    names.append(mtl)
                    for l2 in open(os.path.join(folder, mtl), encoding="utf-8", errors="replace"):
                        if l2.strip().lower().startswith("map_"):
                            names.append(l2.split()[-1])
    except (OSError, ValueError):
        pass
    for n in names:
        if not n or n.startswith("data:") or "://" in n:
            continue
        p = os.path.abspath(os.path.join(folder, n))
        if p.startswith(folder + os.sep) and os.path.isfile(p) and not machines.secretish(p):
            out.append((p, os.path.relpath(p, folder).replace("\\", "/")))
    return out


def _bundle(files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for path, arc in files:
            tf.add(path, arcname=arc, recursive=False)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _relocate(value, folder):
    """Paths in a returned manifest.json ("out/front.png") made into paths here."""
    if isinstance(value, dict):
        return {k: _relocate(v, folder) for k, v in value.items()}
    if isinstance(value, list):
        return [_relocate(v, folder) for v in value]
    if isinstance(value, str) and value.startswith("out/"):
        return os.path.join(folder, value[4:].replace("/", os.sep))
    return value


def run_render(rows, script, mesh, folder, args, timeout, note, store=None, need=None, limits=None, project=""):
    """The 3D review's Blender render on a machine that takes blender-render and has room (machines.place): the
    mesh and the review script go along, the pictures and manifest.json come back into folder. True when it ran
    there; False when the caller renders here (note() has said why). need and limits: what a render reserves and
    this PC's headroom (machines.need_for, limits_for)."""
    jobs = _jobs(store)
    rows = [m for m in rows or [] if m.get("enabled", True) and "blender-render" in (m.get("kinds") or [])]
    if not rows or machines.secretish(mesh):
        return False
    need = need or {"cpu": 2.0, "ram": 4.0, "vram": 0.0}
    tried = []
    while True:
        m, why = machines.place(rows, "blender-render", need, limits, exclude=tried)
        if not m:
            if tried or why:
                note(f"no machine has room for the render ({why or 'none left'}); rendering here")
            return False
        tried.append(m["name"])
        got = _render_on(m, script, mesh, folder, args, timeout, note, jobs, need, limits, project)
        if got != "noroom":
            return got


def _render_on(m, script, mesh, folder, args, timeout, note, jobs, need, limits, project):
    limits = limits or machines.limits_for({})
    r = machines.spec(m)
    host = f"{m['name']} ({r['host']})"
    base = (r.get("folder") or "~/aos-remote").strip().rstrip("/") + "/renders"
    code, out = _reach(m, r, f"mkdir -p {_folder_sh(base)} && echo ok", note, int(r["connect_timeout_s"]) + 20)
    if code != 0:
        note(f"render machine {host} not used ({'no answer' if code is None else out.strip()[-300:]}); rendering here")
        return False
    files = _mesh_files(mesh)
    payload = _bundle([(script, "blender_review.py")] + [(p, "in/" + a) for p, a in files])
    limit = machines.scaled_timeout(m, timeout)
    jid = jobs.job_start("blender-render", m["name"], "", time.time() + limit + MARGIN)
    d = f"{_folder_sh(base)}/job-{jid}-$$"
    words = " ".join(shlex.quote(str(a)) for a in args)
    lines = [
        "set -e", machines.ledger_block(m, need, limits, limit + MARGIN, jid, machines.who(
            project or "render", jid, "blender-render",
            f"session-{os.environ['AOS_SESSION_ID']}" if os.environ.get("AOS_SESSION_ID") else "")),
        f"d={d}", 'mkdir -p "$d"', 'cd "$d"', "base64 -d | tar -xzf -", f"echo {READY}", "set +e",
        f"$(command -v timeout >/dev/null 2>&1 && echo timeout -k 30 {int(limit)}) blender -b --factory-startup --python-exit-code 1 -P blender_review.py -- "
        f"render in/{shlex.quote(files[0][1])} out {words}",
        "rc=$?", returns_script("blender-render"), 'cd / && rm -rf "$d"', "exit $rc",
    ]

    def parse(code, out):
        before, sep, after = out.partition(READY)
        after, blob = split_results(after)
        state = ("failed_start" if not sep else "timeout" if code is None or code == TIMED_OUT
                 else "done" if code == 0 else "failed")
        return {"state": state, "code": code, "out": (before + after).strip(), "blob": blob}

    note(f"rendering on {host}: {os.path.basename(mesh)}")
    machines._reserve_cached(m, need)
    ok, p = _supervise(jobs, jid, ssh_argv(r, inhibit("\n".join(lines))), limit + MARGIN, note, host, parse,
                       input=payload)
    if not ok or p is None:
        return False
    if p["state"] == "failed_start" and p["code"] == machines.ROOM_NO:
        machines.forget_room(m)
        note(f"{host} had no room when the render started ({_no_room(p['out'])}); trying the next machine")
        return "noroom"
    machines.forget_room(m)
    if p["state"] != "done":
        note(f"the render on {host} did not finish ({p['state']}, exit {p['code']}): {p['out'][-600:]}; rendering here")
        return False
    got = unpack(p["blob"], folder, strip="out/")
    man = os.path.abspath(os.path.join(folder, "manifest.json"))
    if man not in got:
        note(f"the render on {host} returned no manifest.json; rendering here")
        return False
    with open(man, encoding="utf-8") as f:
        data = _relocate(json.load(f), os.path.abspath(folder))
    with open(man, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return True
