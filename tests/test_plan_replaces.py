"""Plan "replaces": a planned item may name the existing items it takes the place of. Applying the plan
cancels those items (and their later attempts), moves what waited on them onto the new items, and logs
each one; an item whose work is merged, reported or in a batch is left alone and the reason is logged.
A chat "retry" of a replaced item is refused, and a plan without "replaces" works as before.
No agents run: the planner is a stand-in script that prints a fixed plan.
Run: python tests/test_plan_replaces.py   (or python -m pytest tests/test_plan_replaces.py -q)"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "plan-replaces")
PY = sys.executable

from aos.engine import Engine  # noqa: E402


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def git(*a):
    return subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
open(os.path.join(repo, "a.py"), "w").write("# a\n")
git("init", "-q", "-b", "main")
git("add", "-A")
git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

PLAN_FILE = os.path.join(WORK, "plan.json")
FAKE_PLANNER = os.path.join(WORK, "fake_planner.py")
open(FAKE_PLANNER, "w").write(f"""import sys
sys.stdin.read()
print(open({PLAN_FILE!r}, encoding="utf-8").read())
""")

e = Engine(repo)
e.set_paused(True)
e.stop()                     # no scheduler: each test drives the steps itself
time.sleep(0.5)
if not e.cfg.trusted:
    e.trust(e.cfg.trust_info["sha"])
c = e.cfg.data
c["providers"]["fake"] = {"kind": "agent", "cmd": [PY, FAKE_PLANNER], "plan_cmd": [PY, FAKE_PLANNER],
                          "prompt_via": "stdin", "local": False, "max_concurrent": 99}
for tt in c["task_types"].values():
    tt["tiers"] = {t: {"provider": "fake", "model": "m"} for t in ("cheap", "mid", "top")}
c["orchestrator"] = {"provider": "fake", "model": "m"}
c["auto_approve_plans"] = True
c["base_branch"] = "main"
e.cfg.update(c)
e.auth_blocked = lambda pname: ""
e._service_up = lambda url: True
e.tools.exe = lambda name: "unity.exe"


def plan(items):
    """Run plan intake on a fixed plan; the created items, in plan order."""
    before = max([r["id"] for r in e.store.query("SELECT id FROM work_items")] or [0])
    with open(PLAN_FILE, "w", encoding="utf-8") as f:
        json.dump({"work_items": items}, f)
    e._plan("goal")
    made = e.store.query("SELECT * FROM work_items WHERE id>? ORDER BY id", (before,))
    assert len(made) == len(items), [s["summary"] for s in e.store.query(
        "SELECT summary FROM sessions WHERE role='orchestrator' ORDER BY id DESC LIMIT 1")]
    return [e.store.get("work_items", m["id"]) for m in made]


def item(title, task_type="feature", files=(), depends_on=(), status="queued", **kw):
    return e.create_item(title, task_type=task_type, files=list(files), depends_on=list(depends_on),
                         status=status, **kw)


def capture_log():
    """Start recording the engine's log lines; returns the list they go into (call stop_log to restore)."""
    lines, real = [], e.log

    def log(kind, msg):
        lines.append(msg)
        real(kind, msg)
    e.log = log
    return lines


def stop_log():
    e.__dict__.pop("log", None)                  # back to the class's log method


def ids_of(items):
    return [i["id"] for i in items]


# ------------------------------------------------------------------ (a) a queued item is replaced
def test_replacing_a_queued_item_cancels_it_and_moves_its_dependents():
    old = item("Old big job", files=["big/a.py"], status="queued")
    waiter = item("Waits for the old job", files=["other.py"], depends_on=[old])
    lines = capture_log()
    try:
        n1, n2 = plan([{"title": "New part one", "task_type": "feature", "files": ["big/a.py"],
                        "replaces": [old], "independent": True, "independent_reason": "first part"},
                       {"title": "New part two", "task_type": "feature", "files": ["big/b.py"],
                        "replaces": [f"#{old}"], "depends_on": ["New part one"]}])
    finally:
        stop_log()
    row = e.store.get("work_items", old)
    assert row["status"] == "cancelled", row
    assert row["notes"].startswith(f"Replaced by #{n1['id']}, #{n2['id']} (plan)"), row["notes"]
    assert e.store.get("work_items", waiter)["depends_on"] == [n1["id"], n2["id"]], \
        e.store.get("work_items", waiter)["depends_on"]
    assert f"#{old} replaced by #{n1['id']}, #{n2['id']}" in lines, lines
    # The new items are the only live work for that job: the old one is not queued any more.
    assert e.store.get("work_items", n1["id"])["status"] == "queued"


def test_replacing_cancels_later_attempts_too():
    old = item("Failing job", files=["fail.py"], status="failed")
    retry = item("Failing job, retry", files=["fail.py"], status="queued", parent_id=old)
    e.store.update("work_items", old, status="retried")
    (new,) = plan([{"title": "Redo the job", "task_type": "feature", "files": ["fail.py"], "replaces": [old],
                    "independent": True, "independent_reason": "replaces the job"}])
    assert e.store.get("work_items", retry)["status"] == "cancelled", e.store.get("work_items", retry)
    assert e.store.get("work_items", old)["notes"].startswith(f"Replaced by #{new['id']} (plan)")
    assert e.store.get("work_items", retry)["notes"].startswith(f"Replaced by #{new['id']} (plan)")


def test_new_item_inherits_what_the_old_item_waited_for():
    gate = item("Gate work", files=["gate.py"], status="queued")
    old = item("Gated job", files=["gated.py"], depends_on=[gate], status="queued")
    (new,) = plan([{"title": "Gated job, redone", "task_type": "feature", "files": ["gated.py"],
                    "replaces": [old], "depends_on": []}])
    assert e.store.get("work_items", new["id"])["depends_on"] == [gate], e.store.get("work_items", new["id"])


# ------------------------------------------------------------------ (b) a merged or reported item is left alone
def test_replacing_a_merged_item_is_ignored_and_logged():
    done = item("Already merged work", files=["done.py"], status="merged")
    lines = capture_log()
    try:
        (new,) = plan([{"title": "Redo merged work", "task_type": "feature", "files": ["done.py"],
                        "replaces": [done], "independent": True, "independent_reason": "a redo"}])
    finally:
        stop_log()
    row = e.store.get("work_items", done)
    assert row["status"] == "merged" and not (row["notes"] or "").startswith("Replaced by"), row
    assert any(f"#{done} not replaced by #{new['id']}" in m and "merged" in m for m in lines), lines
    assert e.store.get("work_items", new["id"])["status"] == "queued"


def test_replacing_a_reported_or_batched_item_is_ignored():
    rep = item("Reported work", files=["rep.py"], status="reported")
    batched = item("Work in a batch", files=["batch.py"], status="merging")
    lines = capture_log()
    try:
        plan([{"title": "Redo reported", "task_type": "feature", "files": ["rep.py"], "replaces": [rep],
               "independent": True, "independent_reason": "a redo"},
              {"title": "Redo batched", "task_type": "feature", "files": ["batch.py"], "replaces": [batched],
               "independent": True, "independent_reason": "a redo"}])
    finally:
        stop_log()
    assert e.store.get("work_items", rep)["status"] == "reported"
    assert e.store.get("work_items", batched)["status"] == "merging"
    assert any(f"#{rep} not replaced" in m for m in lines) and any(f"#{batched} not replaced" in m for m in lines), lines


def test_replacing_a_missing_item_is_logged_and_the_rest_of_the_plan_runs():
    lines = capture_log()
    try:
        (new,) = plan([{"title": "Redo nothing", "task_type": "feature", "files": ["n.py"], "replaces": [999999],
                        "independent": True, "independent_reason": "x"}])
    finally:
        stop_log()
    assert e.store.get("work_items", new["id"])["status"] == "queued"
    assert any("#999999 not replaced" in m and "no such item" in m for m in lines), lines


# ------------------------------------------------------------------ (c) chat "retry" of a replaced item
_SUGGESTED = [1.0e9]


def _suggest(actions):
    """Add a chat message with suggested actions; returns its ts (unique, so the lookup by ts finds it)."""
    _SUGGESTED[0] += 1000.0
    ts = _SUGGESTED[0]
    thread = e._orch_chat()
    thread.append({"who": "orchestrator", "text": "suggestion", "ts": ts,
                   "actions": [dict(a, id=n, status="pending", label="x") for n, a in enumerate(actions)]})
    e._save_orch_chat(thread)
    return ts


def test_retry_of_a_replaced_item_is_refused():
    old = item("Retry me later", files=["retry.py"], status="failed")
    retry_child = item("Retry me later, attempt 2", files=["retry.py"], status="queued", parent_id=old)
    e.store.update("work_items", old, status="retried")
    plan([{"title": "Replacement for the retry", "task_type": "feature", "files": ["retry.py"],
           "replaces": [old], "independent": True, "independent_reason": "replaces it"}])
    assert e.store.get("work_items", retry_child)["status"] == "cancelled"
    ts = _suggest([{"type": "retry", "item": old}])
    try:
        e._talk_action(ts, 0, True)
    except ValueError as err:
        msg = str(err)
    else:
        raise AssertionError("a retry of a replaced item should be refused")
    assert msg.startswith(f"#{old} was replaced by #") and msg.endswith("nothing to retry"), msg


def test_retry_then_plan_order_leaves_no_copy_running():
    # The retry runs first and queues attempt 2; the plan that replaces the item then cancels that attempt.
    old = item("Failed then retried", files=["order.py"], status="failed")
    ts = _suggest([{"type": "retry", "item": old}])
    new_attempt = e._talk_action(ts, 0, True)["result"]
    assert new_attempt.startswith("retrying as #"), new_attempt
    attempt_id = int(new_attempt.split("#")[1])
    plan([{"title": "Replacement after retry", "task_type": "feature", "files": ["order.py"], "replaces": [old],
           "independent": True, "independent_reason": "replaces it"}])
    assert e.store.get("work_items", attempt_id)["status"] == "cancelled", e.store.get("work_items", attempt_id)


# ------------------------------------------------------------------ (d) no "replaces": as before
def test_plan_without_replaces_changes_nothing_else():
    keep = item("Untouched work", files=["keep.py"], status="queued")
    waiter = item("Waits for untouched work", files=["w.py"], depends_on=[keep])
    lines = capture_log()
    try:
        a, b = plan([{"title": "Plain item", "task_type": "feature", "files": ["p.py"],
                      "independent": True, "independent_reason": "plain"},
                     {"title": "Plain follow", "task_type": "feature", "files": ["p.py"], "depends_on": [keep]}])
    finally:
        stop_log()
    assert e.store.get("work_items", keep)["status"] == "queued"
    assert e.store.get("work_items", waiter)["depends_on"] == [keep]
    assert b["depends_on"] == [keep], b
    assert a["depends_on"] == [], a
    assert not any("replaced" in m or "not replaced" in m for m in lines), lines


def test_a_long_description_is_cut_at_4000_characters_and_logged():
    lines = capture_log()
    try:
        (new,) = plan([{"title": "Long description", "task_type": "feature", "files": ["long.py"],
                        "description": "d" * 6000, "independent": True, "independent_reason": "x"}])
    finally:
        stop_log()
    desc = new["description"]
    assert len(desc) < 4100 and desc.endswith("(cut by AOS at 4000 characters)"), len(desc)
    assert any("Long description" in m and "cut" in m for m in lines), lines


def test_bad_replaces_values_are_ignored():
    from aos.engine import _replace_ids
    assert _replace_ids([3, "#4", " 5 ", 3, True, None, "x", -2, 0, 1.5, {"id": 6}]) == [3, 4, 5]
    assert _replace_ids(None) == [] and _replace_ids("7") == []
    keep = item("Bad values keep", files=["bad.py"], status="queued")
    lines = capture_log()
    try:
        (new,) = plan([{"title": "Bad values plan", "task_type": "feature", "files": ["bad.py"],
                        "replaces": ["x", None, True, -1], "independent": True, "independent_reason": "x"}])
    finally:
        stop_log()
    assert e.store.get("work_items", keep)["status"] == "queued"
    assert not any("replaced by" in m for m in lines), lines
    assert e.store.get("work_items", new["id"])["status"] == "queued"


if __name__ == "__main__":
    import traceback
    failed = 0
    for name, fn in [(k, v) for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]:
        try:
            fn()
            print("PASS", name)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    print(f"{failed} failed" if failed else "all passed")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1 if failed else 0)
