"""Real Ollama smoke test: two text-mode items on different local models, then one batch."""
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from tool_skip import have  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "live-ollama")
MODELS = sys.argv[1:] or ["gemma3:latest", "qwen2.5-coder:14b"]
if not have("ollama", shutil.which("ollama")):
    sys.exit(0)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "greet.py"), "w").write('def greet(name):\n    return "hi " + name\n')
open(os.path.join(repo, "mathx.py"), "w").write("def add(a, b):\n    return a + b\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
c = e.cfg.data
c["task_types"] = {f"local{i}": {"provider": "ollama", "model": m, "cpu": 2, "ram_gb": 2, "vram_gb": 0, "about": m}
                   for i, m in enumerate(MODELS)}
c["batch"]["auto"] = False
c["test_command"] = (f'"{sys.executable}" -c "import greet, mathx; '
                     f'assert greet.farewell(\'x\') == \'bye x\'; assert mathx.mul(2, 3) == 6"')
e.cfg.update(c)

a = e.create_item("Add a farewell function", "Add farewell(name) to greet.py returning 'bye ' + name. Keep greet.",
                  "local0", ["greet.py"])
b = e.create_item("Add a mul function", "Add mul(a, b) to mathx.py returning a * b. Keep add.",
                  f"local{len(MODELS) - 1}", ["mathx.py"])
t0 = time.time()
last = None
while time.time() - t0 < 900:
    st = {i: (e.store.get("work_items", i)["status"], e.store.get("work_items", i)["notes"]) for i in (a, b)}
    if st != last:
        print(f"{time.time() - t0:5.0f}s", st, flush=True)
        last = st
    if all(s[0] not in ("queued", "running") for s in st.values()):
        break
    time.sleep(2)
for s in e.store.query("SELECT * FROM sessions"):
    print(f"s{s['id']} {s['model']} {s['status']} exit={s['exit_code']} vram={s['res_vram']} gpu={s['gpu_index']} "
          f"time={(s['ended'] or 0) - (s['started'] or 0):.0f}s touched={s['touched']}")
    print("   summary:", (s["summary"] or "")[-300:].replace("\n", " "))
if any(e.store.get("work_items", i)["status"] == "ready" for i in (a, b)):
    bid = e.run_batch()
    while e.store.get("batches", bid)["status"] == "running":
        time.sleep(1)
    bt = e.store.get("batches", bid)
    print("batch:", bt["status"], "merged", bt["merged"], "failed", bt["failed"], "runs", bt["test_runs"])
    print(open(bt["log_path"], encoding="utf-8").read()[-1500:])
print(open(os.path.join(repo, "greet.py")).read())
print(open(os.path.join(repo, "mathx.py")).read())
