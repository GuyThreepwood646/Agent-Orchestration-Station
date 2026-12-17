"""Batch tests on another machine over SSH (Settings: remote_tests), such as a Linux laptop.

The batch's test_command runs there instead of here: the tested commit is pushed over SSH to a bare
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
import hashlib
import os
import re
import shlex
import shutil
import subprocess

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
READY = "AOS-REMOTE-READY"         # printed on the other machine right before the tests start
SETUP_FAILED = 98
LOCKED = 97
TIMED_OUT = 124                    # timeout(1)'s exit code
UNREACHABLE = 255                  # ssh's own exit code for a connection failure
MARGIN = 180                       # seconds on top of the test timeout for connecting, pushing and setup


def _part(cfg, key):
    """cfg[key] from a Config or a plain dict, or None."""
    try:
        return cfg[key]
    except (KeyError, TypeError):
        return None


def wanted(cfg, cmd):
    """True when this batch check should run on the other machine."""
    if _part(cfg, "local_mode"):
        return False                   # Local Mode never pushes: the batch's tests run on this PC
    r = _part(cfg, "remote_tests") or {}
    if not (r.get("enabled") and (r.get("host") or "").strip()):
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


def run_script(r, name, cmd, timeout_s):
    """Check out the pushed commit into the kept folder, run setup, then the tests under timeout."""
    f = _folder_sh(r.get("folder"))
    setup = (r.get("setup_command") or "").strip()
    lines = [
        "set -e",
        f"cd {f}",
        # One batch at a time per project on that machine; wait as long as a whole run may take.
        f"if command -v flock >/dev/null 2>&1; then exec 9>{name}.lock; "
        f"flock -w {int(timeout_s) + 60} 9 || {{ echo 'another batch held the test machine too long'; exit {LOCKED}; }}; fi",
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
        f"if command -v timeout >/dev/null 2>&1; then timeout -k 30 {int(timeout_s)} bash -lc {shlex.quote(cmd)} 9>&-; "
        f"else bash -lc {shlex.quote(cmd)} 9>&-; fi",
    ]
    return "\n".join(lines)


def _call(argv, timeout, env=None, cwd=None):
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=NO_WINDOW, env=env)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return None, "timed out"
    except OSError as e:
        return UNREACHABLE, str(e)


def check(r):
    """(ok, message) for Settings: can AOS log in and find git and bash there."""
    if not (r.get("host") or "").strip():
        return False, "no host set"
    code, out = _call(ssh_argv(r, "command -v git >/dev/null && command -v bash >/dev/null && echo ok "
                                  "&& uname -sr && nproc && (command -v flock >/dev/null || echo 'no flock: runs are not queued')"),
                      int(r.get("connect_timeout_s") or 5) + 15)
    out = out.strip()
    if code == 0 and out.startswith("ok"):
        return True, "connected: " + " | ".join(out.splitlines()[1:])
    if code is None:
        return False, "no answer"
    if code == UNREACHABLE:
        return False, out[-400:] or "could not connect"
    return False, "connected, but git or bash is missing there"


def run(cfg, repo, wt, cmd, timeout_s, note):
    """Run cmd (the batch's test_command) on the other machine at wt's HEAD.
    Returns (exit_code, output) when the tests ran there, ("timeout", output) when they hit the time limit,
    or None when they did not run there: the caller runs them here (note() has said why)."""
    r = cfg["remote_tests"]
    host = r["host"].strip()
    name = project_name(repo)
    cmd = (r.get("test_command") or "").strip() or cmd
    wait = int(r.get("connect_timeout_s") or 5) + 20

    code, out = _call(ssh_argv(r, prepare_script(r, name)), wait)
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

    note(f"running on {host}: {cmd}")
    code, out = _call(ssh_argv(r, "bash -c " + shlex.quote(run_script(r, name, cmd, timeout_s))), timeout_s + MARGIN)
    before, sep, after = out.partition(READY)
    if not sep:
        why = ("its setup command failed" if code == SETUP_FAILED else
               "another batch held it" if code == LOCKED else
               "no answer" if code is None else f"exit {code}")
        note(f"the test machine {host} could not start the tests ({why}):\n{before.strip()[-3000:]}\nrunning the tests here")
        return None
    if before.strip():
        note(before.strip()[-2000:])
    after = after.lstrip("\r\n")
    if code is None or code == TIMED_OUT:
        return "timeout", after
    return code, after
