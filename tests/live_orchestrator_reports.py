"""Live check: an orchestrator asked to act on earlier audit reports reads the saved report file and
plans items that carry the findings. Costs one orchestrator call.
Usage: python tests/live_orchestrator_reports.py [provider] [model]"""
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from tool_skip import have  # noqa: E402

PROV = sys.argv[1] if len(sys.argv) > 1 else "antigravity"
MODEL = sys.argv[2] if len(sys.argv) > 2 else "gemini-4-neon-medium"
CLI = {"antigravity": "agy"}.get(PROV, PROV)
if not have(CLI, shutil.which(CLI)):
    sys.exit(0)
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "live-orch")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(os.path.join(repo, "tests"))
subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
open(os.path.join(repo, "shop.py"), "w").write("def price(n):\n    return max(0, n) * 3\n")
open(os.path.join(repo, "tests", "test_shop.py"), "w").write(
    "from shop import price\n\ndef test_one():\n    assert price(1) == 3\n\ndef test_two():\n    assert price(2) == 6\n\n"
    "def test_three():\n    assert price(3) == 9\n\ndef test_constant():\n    assert 3 == 3\n")
subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], cwd=repo, check=True)

e = Engine(repo)
c = e.cfg.data
c["orchestrator"] = {"provider": PROV, "model": MODEL}
c["routing_log"] = ""
c["batch"]["auto"] = False
e.cfg.update(c)
e.set_paused(True)                       # plan only; start nothing
iid = e.create_item("Test audit: shop", "Audit tests/test_shop.py", "code-review", ["tests/test_shop.py"],
                    status="proposed")
e.store.update("work_items", iid, status="reported", review=(
    "Audit of tests/test_shop.py.\n1. MERGE: test_one, test_two, test_three (tests/test_shop.py:3, 6, 9) differ "
    "only in inputs; make one parametrized test test_price with cases (1,3), (2,6), (3,9).\n"
    "2. DELETE: test_constant (tests/test_shop.py:12) asserts a constant and guards nothing.\n"
    "3. GAP: no test for a negative amount; price(-5) must be 0.\nTotals: 4 tests today, 2 after."))
t0 = time.time()
e.plan("We completed our test audits. Review them and set sessions to work fixing the findings you agree with.")
while e.planning:
    time.sleep(2)
s = e.store.query("SELECT * FROM sessions WHERE role='orchestrator' ORDER BY id DESC LIMIT 1")[0]
items = e.store.query("SELECT * FROM work_items WHERE id != ? ORDER BY id", (iid,))
print(f"{PROV}/{MODEL}: {s['status']} in {time.time() - t0:.0f}s; {s['summary'][:300]}")
print("guard refusals:", [d["reason"][:90] for d in e.guard_denials(s["id"])])
for it in items:
    print(f"\n#{it['id']} [{it['status']}] {it['task_type']} {it['title']}\n  files: {it['files']}\n  "
          + it["description"][:500].replace("\n", "\n  "))
ok = s["status"] == "done" and items and any("test_constant" in it["description"] or "parametr" in it["description"].lower()
                                             for it in items)
print("\nOK" if ok else "\nFAILED")
e.stop(kill_sessions=True)
sys.stdout.flush()
os._exit(0)
