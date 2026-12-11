"""VGAC files in the main checkout (and a .meta the Editor writes after the report): a stand-in vgac item writes assets straight into Assets/VGAC of the
main checkout (as VGAC does), the item that depends on it waits until exactly those files are committed
to the base branch, the one-click commit refuses another branch or other staged changes, commits only
those files, and the dependent item then starts with the files in its worktree. Also the Telegram notice,
the report-text fallback and an _incoming import the Editor has since moved."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from aos.telegram import Telegram  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "vgac-test")
PY = sys.executable


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def git(*a):
    return subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True).stdout


def wait(e, cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(os.path.join(repo, "ProjectSettings"))
os.makedirs(os.path.join(repo, "Assets"))
open(os.path.join(repo, "ProjectSettings", "ProjectVersion.txt"), "w").write("m_EditorVersion: 6000.4.3f1\n")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
open(os.path.join(repo, "Assets", "keep.txt"), "w").write("keep\n")
git("init", "-q", "-b", "main")
git("add", "-A")
git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
git("config", "user.name", "t")
git("config", "user.email", "t@t")

# Something of the user's own was already uncommitted under Assets/VGAC before the session.
os.makedirs(os.path.join(repo, "Assets", "VGAC", "Old"))
open(os.path.join(repo, "Assets", "VGAC", "Old", "old.txt"), "w").write("mine\n")
os.makedirs(os.path.join(repo, "Assets", "VGAC", "Fox"))
open(os.path.join(repo, "Assets", "VGAC", "Fox", "notes.txt"), "w").write("my notes\n")    # in the asset's folder

# The stand-in VGAC session: imports a fox into the main checkout, then reports.
vgac_script = os.path.join(WORK, "fake_vgac.py")
open(vgac_script, "w").write(f"""import os, sys
sys.stdin.read()
root = {repo!r}
d = os.path.join(root, "Assets", "VGAC", "Fox")
os.makedirs(d, exist_ok=True)
open(os.path.join(d, "Fox.prefab"), "w").write("prefab\\n")
open(os.path.join(d, "Fox.prefab.meta"), "w").write("guid: 1\\n")
open(os.path.join(root, "Assets", "VGAC", "Fox.meta"), "w").write("guid: 2\\n")
print("Made the fox: Assets/VGAC/Fox/Fox.prefab. Commit Assets/VGAC/Fox/.")
""")
agent = [PY, os.path.join(HERE, "fake_agent.py"), "0.5"]
vgac = [PY, vgac_script]

e = Engine(repo)
c = e.cfg.data
c["providers"]["fake"] = {"kind": "text", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin", "local": False,
                          "max_concurrent": 10}
c["providers"]["fake-vgac"] = {"kind": "agent", "cmd": vgac, "plan_cmd": vgac, "prompt_via": "stdin", "local": False,
                               "max_concurrent": 10}
f = {"provider": "fake", "model": "m"}
v = {"provider": "fake-vgac", "model": "v"}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {"cheap": f, "mid": f, "top": f}},
                   "vgac": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "produces": "report",
                            "max_running": 1, "tiers": {"cheap": v, "mid": v, "top": v}}}
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
c["autonomy"]["consult_orchestrator"] = False
c["vgac"] = {"auto_commit": False, "auto_wire": False}     # the one-click commit; test_vgac_project covers the rest
e.cfg.update(c)
assert e._vgac_dir() == "Assets/VGAC", e._vgac_dir()

# 1. The vgac item reports; it records only the files it wrote, not the user's own.
fox = e.create_item("make a fox", task_type="vgac")
uses = e.create_item("add fox", task_type="t", files=["fox.py"], depends_on=[fox])
wait(e, lambda: e.store.get("work_items", fox)["status"] == "reported")
want = ["Assets/VGAC/Fox.meta", "Assets/VGAC/Fox/Fox.prefab", "Assets/VGAC/Fox/Fox.prefab.meta"]
got = e.store.get("work_items", fox)["vgac_files"]
assert got == want, (got, [x["message"] for x in e.state()["events"][:15]])

# 2. The dependent item waits, saying why, and does not start.
wait(e, lambda: "waiting for VGAC files" in (e.store.get("work_items", uses)["notes"] or ""))
time.sleep(3)
it = e.store.get("work_items", uses)
assert it["status"] == "queued", it["status"]
assert it["notes"] == (f"Waiting: waiting for VGAC files from #{fox} to be committed to main: "
                       + ", ".join(want)), it["notes"]

# 2b. The Editor writes a .meta after the report: it joins the list at the next wait check; the user's
# notes.txt, uncommitted there since before the session, stays out.
open(os.path.join(repo, "Assets", "VGAC", "Fox", "Fox.mat.meta"), "w").write("guid: 4\n")
want = sorted(want + ["Assets/VGAC/Fox/Fox.mat.meta"])
wait(e, lambda: e.store.get("work_items", uses)["notes"].endswith(", ".join(want)))
assert e.store.get("work_items", fox)["vgac_files"] == want, e.store.get("work_items", fox)["vgac_files"]
assert e.store.get("work_items", uses)["status"] == "queued"

# 3. Needs you shows it with the paths and who waits.
n = [x for x in e.needs_you() if x["kind"] == "vgac_commit"]
assert len(n) == 1 and n[0]["item"] == fox and n[0]["paths"] == want and n[0]["dependents"] == [uses], n

# 4. The Telegram notice: a Commit button and the file list.
tg = Telegram.__new__(Telegram)
tg.app = types.SimpleNamespace(engines={repo: e})
assert Telegram._buttons(n[0]) == [("Commit them", "commit")]
msg = tg._format(e, n[0])
assert "Assets/VGAC/Fox/Fox.prefab" in msg and "Reply commit" in msg, msg
assert "Reply commit" in tg._act(e, {"kind": "vgac_commit", "item": fox}, "later", "later")

# 5. The commit refuses another branch, and other staged changes.
git("checkout", "-q", "-b", "elsewhere")
try:
    e.item_action(fox, "commit_vgac")
    raise AssertionError("committed on another branch")
except ValueError as x:
    assert "is on elsewhere, not main" in str(x), x
git("checkout", "-q", "main")
open(os.path.join(repo, "a.py"), "a").write("# staged\n")
git("add", "a.py")
try:
    e.item_action(fox, "commit_vgac")
    raise AssertionError("committed over staged changes")
except ValueError as x:
    assert "other staged changes (a.py)" in str(x), x
assert "Fox" not in git("show", "--name-only", "HEAD")
git("reset", "-q", "--", "a.py")          # a.py stays modified, unstaged: it must not be committed

# 6. One click (here, the Telegram reply) commits exactly those files to main.
head = git("rev-parse", "HEAD").strip()
reply = tg._act(e, {"kind": "vgac_commit", "item": fox}, "commit", "commit")
assert reply.startswith(f"Done: committed {len(want)} VGAC file(s)"), reply
assert git("rev-parse", "HEAD~1").strip() == head
files = sorted(git("show", "--name-only", "--format=", "HEAD").split())
assert files == want, files
st = git("status", "--porcelain", "--untracked-files=all")
assert " M a.py" in st and "Assets/VGAC/Old/old.txt" in st and "Assets/VGAC/Fox/notes.txt" in st, st
assert e.vgac_pending(e.store.get("work_items", fox)) == []
assert not [x for x in e.needs_you() if x["kind"] == "vgac_commit"]
assert "already on main" in e.commit_vgac(fox)

# 7. The dependent item now starts, cut from main with the fox in it.
wait(e, lambda: e.store.get("work_items", uses)["status"] == "ready")
s = e.store.get("sessions", e.store.get("work_items", uses)["session_id"])
assert "Assets/VGAC/Fox/Fox.prefab" in git("ls-tree", "-r", "--name-only", s["branch"])

# 8. A file VGAC changes again after the commit counts as pending again.
open(os.path.join(repo, "Assets", "VGAC", "Fox", "Fox.prefab"), "w").write("prefab v2\n")
assert e.vgac_pending(e.store.get("work_items", fox)) == ["Assets/VGAC/Fox/Fox.prefab"]
git("checkout", "--", "Assets/VGAC/Fox/Fox.prefab")

# 9. No snapshot (the app restarted mid-session): the report's paths decide, the user's file stays out.
os.makedirs(os.path.join(repo, "Assets", "VGAC", "Owl"))
open(os.path.join(repo, "Assets", "VGAC", "Owl", "Owl.prefab"), "w").write("owl\n")
open(os.path.join(repo, "Assets", "VGAC", "Owl.meta"), "w").write("guid: 3\n")
owl = e.create_item("make an owl", task_type="vgac", status="cancelled")
e._record_vgac_files(e.store.get("work_items", owl), "Made `F:\\Game\\Assets\\VGAC\\Owl\\Owl.prefab`. Commit Assets/VGAC/Owl/.")
assert e.store.get("work_items", owl)["vgac_files"] == ["Assets/VGAC/Owl.meta", "Assets/VGAC/Owl/Owl.prefab"], \
    e.store.get("work_items", owl)["vgac_files"]

# 10. A file that waited in _incoming and that the Editor has since imported: the asset folder's new files count.
e.store.update("work_items", owl, vgac_files=["Assets/VGAC/Owl/_incoming/owl.zip"])
assert e.vgac_pending(e.store.get("work_items", owl)) == ["Assets/VGAC/Owl.meta", "Assets/VGAC/Owl/Owl.prefab"]

# 11. A report that built nothing can be retried: it stops counting as done, so what depends on it waits.
bat = e.create_item("make a bat", task_type="vgac", status="cancelled")
e.store.update("work_items", bat, status="reported", review="Built nothing: the guard refused vgac.py.")
new = e.item_action(bat, "requeue")
assert e.store.get("work_items", bat)["status"] == "retried", e.store.get("work_items", bat)["status"]
n_it = e.store.get("work_items", new)
assert n_it["parent_id"] == bat and "Built nothing" in n_it["description"], n_it
assert not e._chain_merged(bat, {r["id"] for r in e.store.query(
    "SELECT id FROM work_items WHERE status IN ('merged','reported')") if r["id"] != new})
print("OK")
sys.stdout.flush()
os._exit(0)
