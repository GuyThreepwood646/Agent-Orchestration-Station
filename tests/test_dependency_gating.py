"""Dependency gating: an item never starts before the work it relies on is done.
Plan intake infers dependencies the planner left out (shared files, a named title, a VGAC item's output,
Unity items after a VGAC item) and records why; an item after a VGAC item waits until the VGAC item has
reported and its files are on the base branch, also across retries; an orchestrator split chains its parts
and re-points items that waited on the split item; a cancelled dependency says so instead of waiting
silently. No agents run: the planner is a stand-in script that prints a fixed plan.
Run: python -m pytest tests/test_dependency_gating.py -q"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "dependency-gating")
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
# Nothing outside dependencies holds an item here: no sign-in check, VGAC is up, Unity is installed.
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


def why(iid):
    """The scheduler's waiting reason for an item, as schedule() computes it."""
    merged = {r["id"] for r in e.store.query("SELECT id FROM work_items WHERE status IN ('merged','reported')")}
    return e._why_waiting(e.store.get("work_items", iid), merged, {})


def held_by_deps(reason):
    return bool(reason) and ("waits for" in reason or "depends on" in reason or "VGAC files" in reason)


def item(title, task_type="feature", files=(), depends_on=(), status="queued", **kw):
    return e.create_item(title, task_type=task_type, files=list(files), depends_on=list(depends_on),
                         status=status, **kw)


def write(path, text):
    full = os.path.join(repo, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, "w").write(text)


# ------------------------------------------------------------------ step 2: inferred dependencies at intake
def test_plan_infers_dependency_from_overlapping_files():
    a, b = plan([{"title": "Write the parser", "task_type": "feature", "files": ["src/parse/parser.py"]},
                 {"title": "Tidy the package", "task_type": "feature", "files": ["src/parse/*.py"]}])
    assert b["depends_on"] == [a["id"]], b
    assert a["depends_on"] == [], a
    assert f"#{a['id']}" in b["notes"] and "inferred" in b["notes"].lower(), b["notes"]


def test_plan_infers_dependency_from_named_title():
    a, b = plan([{"title": "Add the scoring module", "task_type": "feature", "files": ["score.py"]},
                 {"title": "Document scoring", "task_type": "docs" if "docs" in c["task_types"] else "feature",
                  "files": ["README.md"], "description": "Describe what Add the scoring module built."}])
    assert b["depends_on"] == [a["id"]], b
    assert "inferred" in b["notes"].lower(), b["notes"]


def test_plan_keeps_independent_and_explicit_items():
    a, b, d = plan([{"title": "Base work", "task_type": "feature", "files": ["x/one.py"]},
                    {"title": "Unrelated tweak", "task_type": "feature", "files": ["x/*.py"],
                     "independent": True, "independent_reason": "touches a different function"},
                    {"title": "Stated deps", "task_type": "feature", "files": ["x/one.py"],
                     "depends_on": ["Unrelated tweak"]}])
    assert b["depends_on"] == [], b
    assert d["depends_on"] == [b["id"]], d             # stated: nothing inferred on top


def test_plan_infers_vgac_dependencies():
    v, u, f, ind = plan([
        {"title": "Make a fox", "task_type": "vgac", "files": [],
         "description": "Generate a fox creature. It lands in Assets/VGAC/Fox."},
        {"title": "Place the fox", "task_type": "unity-editor", "files": ["Assets/Game/Scenes/**"],
         "description": "Put a creature in the meadow scene."},
        {"title": "Fox spawn code", "task_type": "feature", "files": ["Assets/Game/Scripts/Spawn.cs"],
         "description": "Load the prefab from Assets/VGAC/Fox/Fox.prefab."},
        {"title": "Menu label", "task_type": "unity-scene", "files": ["Assets/Game/UI/Menu.cs"],
         "independent": True, "independent_reason": "a label only"}])
    assert u["depends_on"] == [v["id"]], u            # Unity item in a plan with a VGAC item
    assert f["depends_on"] == [v["id"]], f            # refers to the VGAC item's output path
    assert ind["depends_on"] == [], ind
    assert v["depends_on"] == [], v
    assert f"#{v['id']}" in u["notes"] and "inferred" in u["notes"].lower(), u["notes"]


def test_plan_independence_without_a_reason_still_infers():
    a, b, d = plan([{"title": "Base layer", "task_type": "feature", "files": ["y/one.py"]},
                    {"title": "Claims no deps", "task_type": "feature", "files": ["y/*.py"], "independent": True},
                    {"title": "Empty reason", "task_type": "feature", "files": ["y/one.py"], "independent": True,
                     "independent_reason": "  "}])
    assert b["depends_on"] == [a["id"]], b
    assert a["id"] in d["depends_on"], d
    for it in (b, d):
        assert "claimed independence without a reason" in it["notes"], it["notes"]


# ------------------------------------------------------------------ step 3: the VGAC gate, end to end
def test_vgac_then_unity_waits_until_files_are_on_base():
    v, u = plan([{"title": "Make an owl", "task_type": "vgac", "files": [],
                  "description": "Generate an owl. It lands in Assets/VGAC/Owl."},
                 {"title": "Place the owl", "task_type": "unity-editor", "files": ["Assets/Game/Owl/**"],
                  "description": "Put the owl prefab in the forest scene."}])
    assert u["depends_on"] == [v["id"]], u
    for status in ("queued", "running", "review"):
        e.store.update("work_items", v["id"], status=status)
        assert held_by_deps(why(u["id"])), (status, why(u["id"]))
    write("Assets/VGAC/Owl/Owl.prefab", "owl\n")
    e.store.update("work_items", v["id"], status="reported", vgac_files=["Assets/VGAC/Owl/Owl.prefab"])
    reason = why(u["id"])
    assert held_by_deps(reason) and "Owl.prefab" in reason, reason
    git("add", "Assets/VGAC/Owl/Owl.prefab")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "owl")
    assert why(u["id"]) is None or not held_by_deps(why(u["id"])), why(u["id"])
    assert not why(u["id"]), why(u["id"])


def test_vgac_retry_gate_follows_the_later_attempt():
    first = item("Make a crow", task_type="vgac", status="running")
    unity = item("Place the crow", task_type="unity-editor", files=["Assets/Game/Crow/**"], depends_on=[first])
    assert held_by_deps(why(unity))
    e.store.update("work_items", first, status="retried")
    second = item("Make a crow", task_type="vgac", status="running", parent_id=first)
    assert held_by_deps(why(unity)), why(unity)
    write("Assets/VGAC/Crow/Crow.prefab", "crow\n")
    e.store.update("work_items", second, status="reported", vgac_files=["Assets/VGAC/Crow/Crow.prefab"])
    reason = why(unity)
    assert held_by_deps(reason) and f"#{second}" in reason, reason
    git("add", "Assets/VGAC/Crow/Crow.prefab")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "crow")
    assert not why(unity), why(unity)


# ------------------------------------------------------------------ step 4: splits
def _split(parallel=False):
    big = item("Big job", files=["big/a.py", "big/b.py"], status="failed")
    after = item("After the big job", files=["other.py"], depends_on=[big])
    data = {"items": [{"title": f"Part {n}", "description": "d", "files": [f"big/{n}.py"]} for n in "abc"]}
    if parallel:
        data["parallel"] = True
    e._apply_consult(e.store.get("work_items", big), "exhausted", "", "split", "too big", data)
    parts = [r["id"] for r in e.store.query("SELECT id FROM work_items WHERE id>? AND title LIKE 'Part %' "
                                           "ORDER BY id", (after,))]
    assert len(parts) == 3, parts
    return big, after, parts


def test_split_dependents_start_once_the_parts_are_done():
    big, after, parts = _split()
    for p in parts:
        e.store.update("work_items", p, status="merged")
    assert not why(after), why(after)                  # on main: "depends on #<split item>" forever


def test_split_parts_chain_and_dependents_follow_the_last_part():
    big, after, parts = _split()
    deps = [e.store.get("work_items", p)["depends_on"] for p in parts]
    assert deps == [[], [parts[0]], [parts[1]]], deps
    assert e.store.get("work_items", after)["depends_on"] == [parts[2]]
    for p in parts:
        e.store.update("work_items", p, status="merged")
    assert not why(after), why(after)                  # on main it waited for the cancelled split item forever


def test_split_parallel_parts_and_dependents_wait_for_all():
    big, after, parts = _split(parallel=True)
    assert all(e.store.get("work_items", p)["depends_on"] == [] for p in parts)
    assert sorted(e.store.get("work_items", after)["depends_on"]) == parts
    e.store.update("work_items", parts[0], status="merged")
    assert held_by_deps(why(after))
    for p in parts:
        e.store.update("work_items", p, status="merged")
    assert not why(after), why(after)


# ------------------------------------------------------------------ steps 5 and 6: visible reasons
def test_cancelled_dependency_is_named():
    gone = item("Dropped work", status="cancelled")
    waiter = item("Needs dropped work", files=["w.py"], depends_on=[gone])
    reason = why(waiter)
    assert f"waits for #{gone}, which was cancelled: remove the dependency or re-queue it" in reason, reason


def test_waiting_reason_lists_dependencies():
    a = item("First dep", status="running")
    b = item("Second dep", status="queued", files=["s.py"])
    w = item("Waiter", files=["t.py"], depends_on=[a, b])
    assert why(w).startswith(f"waits for #{a}, #{b}"), why(w)


def test_orchestrator_sees_retries_and_cancelled_briefs():
    """What the orchestrator reads names the retry that decides a dependency, and every item's brief,
    a cancelled one's too, is a file it can read (it cannot read state.db)."""
    a = item("Sent back first try", files=["sb.py"], description="Do the sent-back thing.", status="sent_back")
    r = item("Sent back first try", files=["sb.py"], description="Do the sent-back thing.", status="merged",
             parent_id=a)
    w = item("Waits on the first try", files=["wt.py"], depends_on=[a])
    assert not held_by_deps(why(w)), why(w)
    listed = e._plan_existing()
    assert f"#{a} via retry #{r} [merged]" in listed, listed
    state = e.write_state_view()
    if state:
        assert f"retried as #{r} [merged]" in state, state
    snap = e._plan_snapshot()
    c = item("To be cancelled", files=["cx.py"], description="The full brief of the cancelled one.")
    snap["items"][str(c)] = "queued"
    e.item_action(c, "cancel")
    path = e.brief_path(c)
    assert os.path.exists(path)
    assert "The full brief of the cancelled one." in open(path, encoding="utf-8").read()
    assert "Status: cancelled" in open(path, encoding="utf-8").read()
    assert f"(its brief: {path})" in e._plan_changes(snap)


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
