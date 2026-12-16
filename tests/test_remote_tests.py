"""Batch tests on another machine (aos/remote.py): the commit is pushed and checked out there, ignored files
survive between runs while untracked ones go, the test's own exit code counts, a remote test_command and a
setup command are used, and an unreachable machine or a failed setup sends the tests back here (None). Also
which checks go there and the config clean-up of the host. A fake ssh (tests/fake_ssh.py) stands in for the
other machine, using a folder as its home. Run: python tests/test_remote_tests.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import config, remote  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "remote-tests")
HOME = os.path.join(WORK, "laptop-home")
REPO = os.path.join(WORK, "proj")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def sh(*cmd):
    subprocess.run(cmd, cwd=REPO, check=True, capture_output=True)


def commit(name, text):
    with open(os.path.join(REPO, name), "w", newline="\n") as f:
        f.write(text)
    sh("git", "add", "-A")
    sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", name)


shutil.rmtree(WORK, onerror=force, ignore_errors=False) if os.path.isdir(WORK) else None
os.makedirs(REPO)
sh("git", "init", "-q", "-b", "main")
commit(".gitignore", "cache/\n")
commit("check.sh", "echo tests passed on $(uname -s)\n")
os.environ["FAKE_SSH_HOME"] = HOME
remote.SSH = [sys.executable, os.path.join(HERE, "fake_ssh.py")]

R = {"enabled": True, "host": "user@laptop", "port": 22, "identity_file": "", "folder": "~/aos-remote",
     "setup_command": "", "test_command": "", "connect_timeout_s": 5}
CFG = {"remote_tests": R, "test_command": "bash check.sh", "dev_server": {"for_batch": False}}
notes = []
note = notes.append
far = os.path.join(HOME, "aos-remote", remote.project_name(REPO))

# Which checks go there: only test_command, only when on with a host, never with a batch dev server.
assert remote.wanted(CFG, "bash check.sh") and not remote.wanted(CFG, "unity -runTests")
assert not remote.wanted(dict(CFG, remote_tests=dict(R, enabled=False)), "bash check.sh")
assert not remote.wanted(dict(CFG, remote_tests=dict(R, host="")), "bash check.sh")
assert not remote.wanted(dict(CFG, dev_server={"for_batch": True}), "bash check.sh")
assert not remote.wanted(dict(CFG, test_command=""), "")
print("OK which checks go to the test machine")

# A host that looks like an ssh option is dropped, so it cannot add options; numbers are kept in range.
_d = config._merge(config.DEFAULTS, {"remote_tests": {"host": "-oProxyCommand=calc", "port": 99999, "folder": " "}})
config.tidy(_d)
assert _d["remote_tests"]["host"] == "" and _d["remote_tests"]["port"] == 22 and _d["remote_tests"]["folder"] == "~/aos-remote"
assert "remote_tests" in config.GATED
print("OK the host setting is cleaned")

# A passing run: the commit is there, the output comes back.
res = remote.run(CFG, REPO, REPO, "bash check.sh", 60, note)
assert res, notes
code, out = res
assert code == 0 and "tests passed" in out, (code, out, notes)
assert os.path.isfile(os.path.join(far, "check.sh"))
# Ignored files (installs, caches) survive the next run; untracked ones do not.
os.makedirs(os.path.join(far, "cache"))
open(os.path.join(far, "cache", "kept"), "w").close()
open(os.path.join(far, "stray.txt"), "w").close()
commit("check.sh", "test -f cache/kept || exit 7\necho failing on purpose\nexit 3\n")
res = remote.run(CFG, REPO, REPO, "bash check.sh", 60, note)
assert res, notes
code, out = res
assert code == 3 and "failing on purpose" in out, (code, out, notes)
assert not os.path.exists(os.path.join(far, "stray.txt"))
print("OK the commit runs there, its exit code counts, installs survive")

# The machine's own test command and setup command.
commit("check.sh", "echo plain\n")
code, out = remote.run(dict(CFG, remote_tests=dict(R, test_command="echo linux-tests",
                                                    setup_command="echo setting-up")), REPO, REPO, "bash check.sh", 60, note)
assert code == 0 and "linux-tests" in out and "plain" not in out, (code, out)
assert any("setting-up" in n for n in notes), notes
print("OK test_command and setup_command for the test machine")

# Nothing runs there: back here, with a reason in the log.
notes.clear()
t = time.time()
assert remote.run(dict(CFG, remote_tests=dict(R, host="user@down")), REPO, REPO, "bash check.sh", 60, note) is None
assert time.time() - t < 20 and "running the tests here" in notes[-1], notes
notes.clear()
assert remote.run(dict(CFG, remote_tests=dict(R, setup_command="exit 1")), REPO, REPO, "bash check.sh", 60, note) is None
assert "setup command failed" in notes[-1], notes
print("OK an unreachable machine or a failed setup runs the tests here")

# A test that runs past the limit is a timeout, not a pass or an infrastructure failure.
commit("check.sh", "sleep 30\n")
code, out = remote.run(CFG, REPO, REPO, "bash check.sh", 2, note)
assert code == "timeout", (code, out)
print("OK a run past the time limit times out")

ok, msg = remote.check(R)
assert ok and msg.startswith("connected"), msg
assert remote.check(dict(R, host="down"))[0] is False
print("OK the connection check")
shutil.rmtree(WORK, onerror=force)
print("ALL OK")
