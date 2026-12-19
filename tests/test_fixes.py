"""Checks for the adversarial-review fixes that need a real repo: plan dependencies by title (forward
references too), a dirty main checkout holding batches, follow-ups keeping dependencies, cleanup
keeping a branch a follow-up needs, pause, and edit."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import logview  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "fixes")
PY = sys.executable


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def wait(cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
sh(repo, "git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
sh(repo, "git", "add", "-A")
sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

# A fake orchestrator whose plan lists B (depending on A, listed later) before A.
plan = {"work_items": [
    {"title": "B uses A", "task_type": "t", "files": ["b.py"], "depends_on": ["A base"]},
    {"title": "A base", "task_type": "t", "files": ["a.py"], "depends_on": []},
    {"title": "C after #1", "task_type": "t", "files": ["c.py"], "depends_on": ["#1", "Nonexistent"]},
]}
orch = os.path.join(WORK, "orch.py")
open(orch, "w").write("import sys\nsys.stdin.read()\nprint(%r)\n" % json.dumps(plan))

e = Engine(repo)
c = e.cfg.data
agent = [PY, os.path.join(HERE, "fake_agent.py"), "1"]
c["providers"]["fake"] = {"kind": "text", "cmd": agent, "plan_cmd": [PY, orch], "prompt_via": "stdin",
                          "local": False, "max_concurrent": 10}
f = {"provider": "fake", "model": "m"}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {"cheap": f, "mid": f, "top": f}}}
c["orchestrator"] = {"provider": "fake", "model": "m"}
# consults and chat run on the orchestrator (the fake)
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
e.cfg.update(c)

# 1. Pause holds new work; plan wires dependencies in any order.
e.set_paused(True)
e.plan("make things")
wait(lambda: not e.planning)
items = {i["title"]: i for i in e.store.query("SELECT * FROM work_items")}
a, b, cc = items["A base"], items["B uses A"], items["C after #1"]
assert b["depends_on"] == [a["id"]], b["depends_on"]
assert cc["depends_on"] == [1] and "Nonexistent" in cc["notes"], (cc["depends_on"], cc["notes"])
assert all(i["status"] == "proposed" for i in items.values())

# 2. Edit a proposed item.
e.item_action(cc["id"], "edit", json.dumps({"title": "C edited", "files": ["./c.py", "d.py"], "depends_on": []}))
cc = e.store.get("work_items", cc["id"])
assert cc["title"] == "C edited" and cc["files"] == ["c.py", "d.py"] and cc["depends_on"] == []
e.item_action(cc["id"], "cancel")

assert len(e.approve_all()) == 2
time.sleep(3)
assert e.store.get("work_items", a["id"])["status"] == "queued", "paused engine started work"
e.set_paused(False)
wait(lambda: e.store.get("work_items", a["id"])["status"] == "ready")

# 3. A follow-up keeps its dependencies; cleanup keeps the branch it starts from.
wait(lambda: e.store.get("work_items", b["id"])["status"] in ("queued", "running", "ready"), 5)
e.item_action(b["id"], "cancel")
child = e.item_action(b["id"], "requeue")
assert e.store.get("work_items", child)["depends_on"] == [a["id"]]
e.item_action(child, "cancel")

# 4. A dirty main checkout stops a batch before it starts, and auto-batch holds instead of looping.
open(os.path.join(repo, "a.py"), "a").write("# local edit\n")
try:
    e.run_batch()
    raise AssertionError("batch ran over a dirty checkout")
except ValueError as ex:
    assert "uncommitted" in str(ex), ex
e.cfg.data["batch"]["auto"] = True
e.maybe_auto_batch()
assert e.batch_hold and "uncommitted" in e.batch_hold[1]
assert e.store.get("work_items", a["id"])["status"] == "ready"
held = [n for n in e.needs_you() if n["kind"] == "batch_held"]
assert held and held[0]["dirty"] and held[0]["who"].startswith("batch")
assert e.settle_checkout("stash").startswith("stashed") and not e.batch_hold
assert not e._main_checkout_blocker()
sh(repo, "git", "stash", "drop")
e.cfg.data["batch"]["auto"] = False          # start this batch by hand, not race the loop for it
e.batch_hold = None
try:
    bid = e.run_batch()
except ValueError:      # the scheduler loop may have started the same batch a moment earlier
    wait(lambda: e.store.query("SELECT id FROM batches"))          # its row may not be written yet
    bid = e.store.query("SELECT id FROM batches ORDER BY id DESC LIMIT 1")[0]["id"]
wait(lambda: e.store.get("batches", bid)["status"] != "running")
assert e.store.get("batches", bid)["merged"] == [a["id"]]

# 5. Cleanup of a sent-back attempt keeps the branch its follow-up starts from.
iid = e.create_item("D", "", "t", ["d.py"])
wait(lambda: e.store.get("work_items", iid)["status"] == "ready")
item = e.store.get("work_items", iid)
s = e.store.get("sessions", item["session_id"])
e.store.update("work_items", iid, status="review")
nxt = e.item_action(iid, "send_back", "1. do better")
e.item_action(iid, "cleanup")
assert s["branch"] in subprocess.run(["git", "branch"], cwd=repo, capture_output=True, text=True).stdout
e.item_action(e.store.query("SELECT id FROM work_items WHERE start_from=?", (s["branch"],))[0]["id"], "cancel")
# 6. Measured reservations replace the guess after 3 sessions; reviews do not take session slots.
for cpu, ram in ((0.2, 0.4), (0.4, 0.6), (0.3, 0.5)):
    e._learn("usage:claude:t", cpu, ram)
lu = e.learned_usage("claude", "t")
assert lu and abs(lu["cpu"] - 0.3) < 1e-6 and lu["cpu_res"] == 0.45 and lu["ram_res"] == 0.62, lu
need = e.resource_need(e.cfg["task_types"]["t"], "claude", "m", kind="t")
assert need["cpu"] == 0.45 and need["ram"] == 0.62, need
assert e.resource_need(e.cfg["task_types"]["t"], "fake", "m", kind="t")["cpu"] == 0.5    # nothing measured
e.cfg.data["limits"]["max_sessions"] = 1
# A fixed, idle machine: fits() otherwise reads the real CPU load, and a busy PC says "CPU busy".
e.hw.snapshot = lambda: {"cpu_pct": 0, "cpu_count": 64, "ram_total_gb": 64, "ram_avail_gb": 60, "gpus": []}
fake_live = [{"role": "implementer", "provider": "fake", "res_cpu": 0, "res_ram": 0, "res_vram": 0, "gpu_index": None}]
e.peers = lambda: fake_live
assert not e.fits({"cpu": 0.1, "ram": 0.1, "vram": 0})[0]
assert e.fits({"cpu": 0.1, "ram": 0.1, "vram": 0}, role="reviewer")[0]
assert e.fits({"cpu": 0.1, "ram": 0.1, "vram": 0}, role="tool")[0]
e.cfg.data["limits"]["max_sessions"] = 0                     # no fixed cap
assert e.fits({"cpu": 0.1, "ram": 0.1, "vram": 0})[0]
e.peers = lambda: []

# 7. Housekeeping: finished work ages into cleared, cleared work ages out for good.
old = time.time() - 40 * 86400
fin = e.store.query("SELECT id, session_id FROM work_items WHERE status IN ('merged','cancelled','sent_back')")
for it in fin:
    e.store.db.execute("UPDATE work_items SET ended=? WHERE id=?", (old, it["id"]))
    if it["session_id"]:
        e.store.db.execute("UPDATE sessions SET ended=? WHERE id=?", (old, it["session_id"]))
e.store.db.execute("UPDATE batches SET ended=?", (old,))
# An attempt sent back is cleared even while its follow-up is still open (the follow-up replaces it);
# the open follow-up and a failed item nobody has retried are not.
sb = e.create_item("old attempt", "", "t", ["sb.py"], status="proposed")
fu = e.create_item("its follow-up", "", "t", ["sb.py"], status="proposed", parent_id=sb)
fl = e.create_item("failed one", "", "t", ["fl.py"], status="proposed")
e.store.update("work_items", sb, status="sent_back")
e.store.update("work_items", fl, status="failed")
e.store.db.execute("UPDATE work_items SET ended=? WHERE id IN (?, ?)", (old, sb, fl))
# A finished consult about the failed item stays in view while the item does.
cs = e.store.insert("sessions", role="orchestrator", work_item_id=None, about_item=fl, provider="fake", model="m",
                    status="done", started=old, ended=old, reason=f"consult on #{fl}: failed")
# The old attempt's done sessions: an earlier one is cleared, its latest (the one the item points to) stays.
sb_old = e.store.insert("sessions", role="implementer", work_item_id=sb, provider="fake", model="m",
                        status="done", started=old, ended=old)
sb_last = e.store.insert("sessions", role="implementer", work_item_id=sb, provider="fake", model="m",
                         status="done", started=old, ended=old)
e.store.update("work_items", sb, session_id=sb_last)
e.store.db.commit()
# A done session of a still-open item: an earlier one is cleared, the latest (the one it points to) stays.
fl_old = e.store.insert("sessions", role="implementer", work_item_id=fl, provider="fake", model="m",
                        status="failed", started=old, ended=old)
fl_last = e.store.insert("sessions", role="implementer", work_item_id=fl, provider="fake", model="m",
                         status="failed", started=old, ended=old)
e.store.update("work_items", fl, session_id=fl_last)
e.store.db.commit()
assert e.clear_finished(older_than_days=7)["items"] == len(fin) + 1
assert e.store.get("work_items", sb)["archived"], "a sent-back attempt with a follow-up was kept"
assert not e.store.get("work_items", fu)["archived"] and not e.store.get("work_items", fl)["archived"]
assert not e.store.get("sessions", cs)["archived"], "consult cleared while its item is still open"
assert e.store.get("sessions", sb_old)["archived"] and e.store.get("sessions", sb_last)["archived"], \
    "sessions of a replaced attempt not cleared"
assert e.store.get("sessions", fl_old)["archived"], "earlier session of a live item not cleared"
assert not e.store.get("sessions", fl_last)["archived"], "a live item's latest session was cleared"
e.item_action(fu, "cancel")
e.item_action(fl, "cancel")
assert e.clear_finished()["items"] == 2                    # settled now: the follow-up and the failed one
assert e.store.get("sessions", cs)["archived"], "consult not cleared with its item"
logs = [s_["log_path"] for s_ in e.store.query("SELECT log_path FROM sessions WHERE archived=1") if s_["log_path"]]
live_child = e.create_item("child of an old item", "", "t", ["zz.py"], [fin[0]["id"]], status="proposed")
# The file stage deletes logs and the prompts beside them but keeps the rows (Reports and the optimizer read them).
for p_ in logs:
    open(logview.prompt_path(p_), "w").close()
n_rows = len(e.store.query("SELECT id FROM sessions WHERE archived=1"))
fres = e.delete_cleared_files(older_than_days=30)
assert fres["sessions"] >= 1, fres
assert len(e.store.query("SELECT id FROM sessions WHERE archived=1")) == n_rows, "file stage deleted rows"
assert e.store.get("work_items", fin[1]["id"]), "file stage deleted an item"
assert not any(os.path.exists(p_) or os.path.exists(logview.prompt_path(p_)) for p_ in logs[1:]), "logs or prompts kept"
assert e.delete_cleared_files(older_than_days=30)["sessions"] == 0, "file stage redoes finished work"
res = e.delete_cleared(older_than_days=30)
assert res["items"] == len(fin) and res["batches"] >= 1, res      # fin[0] kept (a live item depends on it); the old attempt goes
assert e.store.get("work_items", fin[0]["id"]) and not e.store.get("work_items", fin[1]["id"])
assert logs and not any(os.path.exists(p_) for p_ in logs[1:]), "session logs not deleted"
e.item_action(live_child, "cancel")

# 8. A session that asks a question waits for the user; the answer continues it in a new session.
qid = e.create_item("ask qq", "", "t", ["q.py"])
wait(lambda: e.store.get("work_items", qid)["status"] == "needs_input")
q = e.store.get("work_items", qid)
assert "return 1 or 2" in q["review"], q["review"]
# The fake orchestrator here cannot settle a question, so after the consult it comes to you.
wait(lambda: any(n["kind"] == "item_question" and n["item"] == qid for n in e.needs_you()))
assert qid in e.active_claims()                          # it keeps its files while it waits
wt_before = e.store.get("sessions", q["session_id"])["worktree"]
assert wt_before and os.path.isdir(wt_before)              # the work waits in its worktree
assert e.item_action(qid, "answer", "Return 1.") == qid   # same item, continued
wait(lambda: e.store.get("work_items", qid)["status"] in ("ready", "review"))
q = e.store.get("work_items", qid)
assert "The user answered: Return 1." in q["description"]
assert e.store.get("sessions", q["session_id"])["worktree"] == wt_before     # same worktree reused
assert [m["who"] for m in json.loads(q["chat"])] == ["agent", "you"]

# 8a. A command the CLI refused becomes a one-click allow; allowing it adds it and resumes the work.
pm = e.create_item("needperm pp", "", "t", ["pp.py"])
wait(lambda: e.store.get("work_items", pm)["status"] == "needs_input")
nb = [n for n in e.needs_you() if n.get("item") == pm]
assert nb and nb[0]["kind"] == "command_blocked" and nb[0]["commands"] == ["terraform"], nb
e.item_action(pm, "allow_commands")
assert "terraform" in e.cfg["guard"]["allow_commands"]
wait(lambda: e.store.get("work_items", pm)["status"] in ("ready", "review"))
assert "You may now run terraform" in e.store.get("work_items", pm)["description"]

# 8b. A crashed attempt is retried by itself; Retry all retries what waits on you.
cr = e.create_item("crash cc", "", "t", ["cr.py"])
wait(lambda: e.store.query("SELECT id FROM work_items WHERE parent_id=?", (cr,)))
assert e.store.get("work_items", cr)["status"] == "retried"
nx = e.store.query("SELECT id FROM work_items WHERE parent_id=?", (cr,))[0]["id"]
wait(lambda: e.store.get("work_items", nx)["status"] in ("ready", "review"))
fx = e.create_item("manual fail", "", "t", ["mf.py"], status="proposed")
e.store.update("work_items", fx, status="failed")
assert any(n["kind"] == "item_failed" and n["item"] == fx for n in e.needs_you())
assert len(e.retry_all()) == 1
assert not any(n.get("item") == fx for n in e.needs_you())        # retried: no longer waiting on you
for r_ in e.store.query("SELECT id FROM work_items WHERE parent_id=?", (fx,)):
    e.item_action(r_["id"], "cancel")

# 9. Orchestrator questions are kept, shown, and can be dismissed.
e.store.kv_set("orch_questions", json.dumps({"goal": "g", "questions": ["A or B?"], "sid": 1, "ts": time.time()}))
assert any(n["kind"] == "orchestrator_questions" for n in e.needs_you())
e.dismiss_orchestrator_questions()
assert not any(n["kind"] == "orchestrator_questions" for n in e.needs_you())
e.stop(kill_sessions=True)
print("OK")
sys.stdout.flush()
os._exit(0)
