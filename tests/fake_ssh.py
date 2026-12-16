"""A stand-in for ssh in tests/test_remote_tests.py: runs the remote command with Git's bash on this machine,
with HOME set to FAKE_SSH_HOME, so the "other machine" is a folder. Host "down" fails like an unreachable
machine (exit 255). Also serves git push (git-receive-pack) through GIT_SSH_COMMAND."""
import os
import shutil
import subprocess
import sys

args = sys.argv[1:]
i = 0
while i < len(args) and args[i].startswith("-"):
    i += 2 if args[i] in ("-o", "-p", "-i", "-l") else 1
host, words = args[i], args[i + 1:]
if host.split("@")[-1] == "down":
    sys.stderr.write("ssh: connect to host down port 22: Connection timed out\n")
    sys.exit(255)

# Git's own bash (not WSL's): up from git.exe (...\Git\cmd or ...\Git\mingw64\bin) to the Git folder.
d = os.path.dirname(shutil.which("git"))
bash = None
for _ in range(4):
    bash = next((p for p in (os.path.join(d, "bin", "bash.exe"), os.path.join(d, "usr", "bin", "bash.exe"))
                 if os.path.isfile(p)), None)
    if bash:
        break
    d = os.path.dirname(d)
env = dict(os.environ, HOME=os.environ["FAKE_SSH_HOME"], CHERE_INVOKING="1")
os.makedirs(env["HOME"], exist_ok=True)
# Like sshd: the words are joined and run by the login shell, from the home folder.
sys.exit(subprocess.run([bash, "-c", " ".join(words)], cwd=env["HOME"], env=env).returncode)
