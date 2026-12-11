"""Data from before the rename (agentdeck) moves to the new names: the project folder, the log paths in
its database, its config, a batch worktree on the old integration branch, and the app settings file."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import migrate  # noqa: E402
from aos.engine import Engine  # noqa: E402
from aos.store import Store  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "migrate")
if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=lambda fn, path, _: (os.chmod(path, 0o700), fn(path)))
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@t"}


def git(*a, cwd=repo):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout


git("init", "-q", "-b", "main")
git("commit", "-q", "--allow-empty", "-m", "init")
old = os.path.join(repo, ".agentdeck")
os.makedirs(os.path.join(old, "logs"))
open(os.path.join(old, "logs", "session-1.log"), "w").write("log\n")
json.dump({"base_branch": "main", "testing": {"policy_doc": ".agentdeck/TESTING.md"}},
          open(os.path.join(old, "config.json"), "w"))
st = Store(os.path.join(old, "state.db"))
st.insert("sessions", role="implementer", provider="p", model="m", status="done",
          log_path=os.path.join(old, "logs", "session-1.log"))
st.db.close()
wt = os.path.join(WORK, "repo.worktrees", "_integration")
git("worktree", "add", "-q", "-b", "agentdeck/integration", wt, "HEAD")

e = Engine(repo)
e.trust(e.cfg.trust_info["sha"])          # its own policy_doc: a repo setting the user trusts once
new = os.path.join(repo, ".aos")
assert not os.path.exists(old) and os.path.isdir(new)
s = e.store.get("sessions", 1)
assert s["log_path"] == os.path.join(new, "logs", "session-1.log") and os.path.exists(s["log_path"]), s
assert e.cfg["testing"]["policy_doc"] == ".aos/TESTING.md"
assert "aos/integration" in git("branch", "--list") and "agentdeck/integration" not in git("branch", "--list")
assert any("renamed app" in x["message"] for x in e.state()["events"])
e.stop()

app_old = os.path.join(WORK, ".agentdeck-app.json")
app_new = os.path.join(WORK, ".aos-app.json")
open(app_old, "w").write('{"open": []}')
migrate.app_settings(app_new)
assert os.path.exists(app_new) and not os.path.exists(app_old)
print("OK migrate")
sys.stdout.flush()
os._exit(0)
