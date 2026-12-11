"""Two repos open in one App share the machine: max_sessions counts sessions across both."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import aos.app as appmod  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "app-test")
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")      # keep the real settings file untouched


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def make_repo(name):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
    run("git", "init", "-q", "-b", "trunk")
    for f in ("a.py", "b.py"):
        open(os.path.join(repo, f), "w").write("# x\n")
    run("git", "add", "-A")
    run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
os.makedirs(WORK)
empty = os.path.join(WORK, "empty")
os.makedirs(empty)
subprocess.run(["git", "init", "-q"], cwd=empty, check=True)

app = appmod.App()
try:
    app.open(empty)
    raise AssertionError("opened a repo with no commits")
except Exception as e:
    assert "no commits" in str(e), e

engines = [app.open(make_repo(n)) for n in ("one", "two")]
assert engines[0].cfg["base_branch"] == "trunk"          # picked up from the repo, not assumed
for e in engines:
    c = e.cfg.data
    c["providers"]["fake"] = {"kind": "text", "cmd": [sys.executable, os.path.join(HERE, "fake_agent.py"), "6"],
                              "prompt_via": "stdin", "local": False, "max_concurrent": 10}
    c["task_types"] = {"t": {"provider": "fake", "model": "fake", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0}}
    c["limits"]["max_sessions"] = 3
    c["batch"]["auto"] = False
    c["review"]["enabled"] = False
    c["routing_log"] = ""
    c["autonomy"]["consult_orchestrator"] = False      # never reach a real orchestrator CLI
    e.cfg.update(c)
    e.create_item("add fa", task_type="t", files=["a.py"])
    e.create_item("add fb", task_type="t", files=["b.py"])

time.sleep(4)
live = sum(len(e.live_sessions()) for e in engines)
print("running across both repos:", live)
assert live == 3, live
reserved = engines[0].state()["reserved"]["cpu"]
assert reserved == 1.5, reserved
st = app.summary()
assert len(st["repos"]) == 2 and "ollama" in st["services"]

# Closing a busy repo is refused; reopening state is remembered.
try:
    app.close(engines[0].repo)
    raise AssertionError("closed a busy repo")
except ValueError:
    pass
assert len(appmod.App().settings["open"]) == 2
print("OK")
sys.stdout.flush()
os._exit(0)
