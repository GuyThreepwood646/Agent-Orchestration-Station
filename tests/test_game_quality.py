"""Game quality checks: the game pack's play-check task types and skills, the shared Unity lane, the design
brief in plans and briefs, the wave gate a game goal run passes after each wave (the checks it adds, the
verdict lines it reads, the stop on a broken loop), the orphan scan, and the config migration to version
16. No agents run.
Run: python tests/test_game_quality.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import copy
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "game_quality")

from aos import packs, unity_orphans  # noqa: E402
from aos.config import DEFAULTS, Config  # noqa: E402
from aos.engine import Engine  # noqa: E402
from aos.goalrun import GoalRunMixin, _verdicts  # noqa: E402
from tool_skip import have  # noqa: E402

UNITY = {"ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6000.0.1f1\n", "Assets/A.cs": "class A {}\n"}
PLAY = ("integration-check", "playtest", "scene-check")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def make_repo(name, files):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    for rel, text in files.items():
        p = os.path.join(repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(text)
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True)
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


def engine(repo):
    e = Engine(repo)
    e.set_paused(True)
    e.stop()
    if not e.cfg.trusted:
        e.trust(e.cfg.trust_info["sha"])
    e.tools.exe = lambda name: None if name == "blender" else "unity.exe"
    return e


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
time.sleep(0.1)
os.makedirs(WORK)


def test_play_types_and_skills():
    tt = DEFAULTS["task_types"]
    for t in PLAY:
        assert tt[t]["produces"] == "report" and tt[t]["lane"] == "unity-editor", t
        assert tt[t]["needs_tool"] == "unity" and tt[t]["graphics"] is True, t
        assert "{unity_cmd}" in tt[t]["brief"], t
        assert "Capture only a rendered game" in tt[t]["brief"] and "look diff" in tt[t]["brief"], t
    assert "{orphans}" in tt["integration-check"]["brief"]
    assert "LOOP:" in tt["playtest"]["brief"] and "FUN:" in tt["playtest"]["brief"]
    for t in ("pillar-review", "triage"):
        assert tt[t]["produces"] == "report" and not tt[t].get("lane"), t
    on = ["software", "game-unity", "narrative"]
    assert packs.suggested("playtest", on) == ["game-playtester"]
    assert packs.suggested("integration-check", on) == []
    assert packs.suggested("scene-check", on) == ["art-director"]
    assert packs.suggested("triage", on) == []
    assert packs.suggested("pillar-review", on) == ["game-mechanics-designer"]
    assert packs.suggested("unity-editor", on) == ["unity-engineer"]
    assert packs.suggested("storyboard", on) == ["narrative-designer"]
    assert packs.gate("playtest", ["software"]) and not packs.gate("playtest", on)
    every = {s for p in packs.PACKS.values() for v in p["skills"].values() for s in v}
    assert "story-architect" not in every


def test_lane_is_shared_with_unity_editor():
    repo = make_repo("lane", UNITY)
    e = engine(repo)
    assert e.lane_name("playtest") == "unity-editor" == e.lane_name("unity-editor")
    assert e.lane_name("feature") is None
    e.cfg.data["task_types"]["playtest"]["lane"] = "../../evil"
    assert e.lane_name("playtest") == "playtest"                  # not a folder name: its own lane
    e.cfg.data["task_types"]["playtest"]["lane"] = "unity-editor"
    a = e.create_item("Wire it", "", "unity-editor", files=["Assets/**"], status="queued")
    b = e.create_item("Play it", "", "playtest", status="queued")
    e.store.update("work_items", a, status="running")
    why = e._why_waiting(e.store.get("work_items", b), set(), e._per_provider())
    assert "unity-editor lane is in use by #%d" % a in why, why


def test_design_brief_comes_from_the_base_branch_when_the_checkout_is_elsewhere():
    repo = make_repo("brief-base", dict(UNITY, **{"docs/design-brief.md": "Pillar one: from main.\n"}))
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True)
    git("checkout", "-q", "-b", "old")
    git("rm", "-q", "docs/design-brief.md")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "no brief here")
    e = engine(repo)
    e.cfg.data["packs"] = ["software", "game-unity"]
    e.cfg.data["base_branch"] = "main"
    assert e.design_brief_text() == "Pillar one: from main."


def test_plan_check_refuses_files_under_dot_claude():
    e = engine(make_repo("dotclaude", UNITY))
    item = {"title": "Kit profile", "task_type": "docs", "description": "d", "pass_mark": "1. It names every journey."}
    said = lambda *files: [p for p in e._plan_general_problems({"work_items": [dict(item, files=list(files))]})
                           if ".claude/" in p]
    assert said("docs/kit.md", ".claude/playtest-profile.md") and not said("docs/kit.md", "docs/.claude-notes.md")


def test_design_brief_reaches_plans():
    repo = make_repo("brief", UNITY)
    e = engine(repo)
    e.cfg.data["packs"] = ["software", "game-unity"]
    assert e.design_brief_text() == ""                            # missing: the plan asks for it
    body = e._plan_body("Build the next epic")
    assert "Notes on game work" in body and "Build the core loop first" in body
    assert "has no design brief yet" in body
    os.makedirs(os.path.join(repo, "docs"))
    open(os.path.join(repo, "docs", "design-brief.md"), "w", encoding="utf-8").write("Pillar one: trash is the world.\n")
    assert e.design_brief_text().startswith("Pillar one")
    body = e._plan_body("Build the next epic")
    assert "Pillar one: trash is the world." in body and "has no design brief yet" not in body
    e.cfg.data["design_brief"] = "../outside.md"
    assert e.design_brief_text() is None                          # only a file inside the repository
    e.cfg.data["design_brief"] = "docs/design-brief.md"
    e.cfg.data["packs"] = ["software"]
    assert e.design_brief_text() is None                          # not a game project
    assert "Notes on game work" not in e._plan_body("x")


def test_verdict_lines():
    v = _verdicts("text\n**LOOP: broken** (no way to sell)\nFUN: 3.5/10\nROUTES: 4/9\nORPHANS: 12\n")
    assert v == {"loop": "broken", "fun": 3.5, "routes": "4/9", "orphans": "12"}, v
    assert _verdicts("LOOP: works | broken")["loop"] == "works | broken"   # the template, not a verdict
    assert "fun" not in _verdicts("LOOP: works\nFUN: 85")


def test_a_playtest_that_only_read_code_gives_no_verdicts():
    assert _verdicts("BASIS: code only\nLOOP: broken\nFUN: 2/10") == {"basis": "code only"}
    got = _verdicts("BASIS: partly played\nLOOP: works\nFUN: 7 out of 10 (journey 1)")
    assert got["loop"] == "works" and got["fun"] == 7.0
    assert _verdicts("LOOP: works\nFUN: 7/10") == {"loop": "works", "fun": 7.0}   # a report from before BASIS
    assert "fun" not in _verdicts("BASIS: played\nFUN: 4/5")
    assert "fun" not in _verdicts("BASIS: partly played\nLOOP: works\nFUN: 6/6 (about 7/10 by my reading)")


def test_scene_verdict_new_and_old_forms():
    assert _verdicts("SCENE: PASS")["scene"] == "pass"
    assert _verdicts("text\nSCENE: FAIL 3\n")["scene"] == "fail 3"
    assert _verdicts("SCENE: lamp floats; ground missing")["scene"] == "fail, count unknown"
    assert _verdicts("SCENE: FAIL")["scene"] == "fail, count unknown"


def test_scene_and_routes_gate_the_game_run_only_as_set():
    e = engine(make_repo("scene-gate", UNITY))
    run = {"gates": [{"loop": "works", "fun": 8.0, "routes": "4/9", "scene": "fail 5"}]}
    short, _ = e._game_short({"plans": []}, run)
    assert short == "", short                                   # the defaults: no ROUTES and no SCENE gate
    e.cfg.data["goal_runs"]["routes_gate"] = True
    short, _ = e._game_short({"plans": []}, run)
    assert "The integration check reaches 4 of 9 listed features." in short and "scene" not in short, short
    e.cfg.data["goal_runs"]["routes_gate"] = False
    e.cfg.data["goal_runs"]["scene_fail_limit"] = 3
    short, _ = e._game_short({"plans": []}, run)
    assert "The scene check says 5 problems" in short, short
    run["gates"][0]["scene"] = "fail, count unknown"
    short, _ = e._game_short({"plans": []}, run)
    assert "scene check" not in short, short


def test_wave_gate_adds_checks_once_and_stops_on_a_broken_loop():
    repo = make_repo("gate", UNITY)
    e = engine(repo)
    e.cfg.data["packs"] = ["software", "game-unity"]
    e.cfg.data["auto_approve_plans"] = False
    a = e.create_item("Build crafting", "", "feature", files=["Assets/A.cs"], status="queued")
    e.store.update("work_items", a, status="merged")
    run = {"goal": "Epic 1", "wave": 1, "floor": a - 1, "state": "running", "stalls": 0, "done": False}
    assert GoalRunMixin._wave_gate(e, run, a - 1) is True
    made = e.store.query("SELECT id, task_type, status, depends_on, description FROM work_items WHERE id > ? ORDER BY id", (a,))
    assert [m["task_type"] for m in made] == ["integration-check", "playtest", "triage"], made
    assert all(m["status"] == "proposed" for m in made)
    assert made[2]["depends_on"] == [made[0]["id"], made[1]["id"]]
    assert f"#{a} Build crafting" in made[0]["description"]
    assert GoalRunMixin._wave_gate(e, run, a - 1) is False         # once per wave
    assert len(e.store.query("SELECT id FROM work_items WHERE id > ?", (a,))) == 3
    e.store.update("work_items", made[0]["id"], status="reported", review="ok\nROUTES: 1/1\nORPHANS: 0")
    e.store.update("work_items", made[1]["id"], status="reported", review="stuck\nLOOP: broken\nFUN: 2")
    e.store.update("work_items", made[2]["id"], status="reported", review="fix list")
    GoalRunMixin._wave_gate(e, run, a - 1)
    assert run["gates"][-1]["loop"] == "broken" and run["gates"][-1]["fun"] == 2.0
    assert "stopped_by_gate" not in run                            # one broken wave: the next plans the fix
    note = GoalRunMixin._gate_note(e, run)
    assert "LOOP: broken" in note and "fix it first" in note
    # The next wave: built again, still broken: the run stops for the user.
    run["wave"] = 2
    b = e.create_item("Fix selling", "", "feature", files=["Assets/A.cs"], status="queued")
    e.store.update("work_items", b, status="merged")
    assert GoalRunMixin._wave_gate(e, run, b - 1) is True
    for m in e.store.query("SELECT id, task_type FROM work_items WHERE id > ?", (b,)):
        e.store.update("work_items", m["id"], status="reported",
                       review="LOOP: broken\nFUN: 1" if m["task_type"] == "playtest" else "done")
    GoalRunMixin._wave_gate(e, run, b - 1)
    assert "core loop broken after wave 1 and again after wave 2" in run["stopped_by_gate"], run


def test_wave_gate_off_or_not_needed():
    repo = make_repo("nogate", UNITY)
    e = engine(repo)
    e.cfg.data["packs"] = ["software"]                              # not a game project
    a = e.create_item("x", "", "feature", files=["a"], status="queued")
    e.store.update("work_items", a, status="merged")
    run = {"goal": "g", "wave": 1, "state": "running"}
    assert GoalRunMixin._wave_gate(e, run, a - 1) is False
    e.cfg.data["packs"] = ["software", "game-unity"]
    e.cfg.data["goal_runs"] = {"game_gates": False}
    assert GoalRunMixin._wave_gate(e, run, a - 1) is False
    e.cfg.data["goal_runs"] = {}
    e.store.update("work_items", a, status="cancelled")               # the wave merged nothing: no checks
    assert GoalRunMixin._wave_gate(e, dict(run), a - 1) is False
    assert not e.store.query("SELECT id FROM work_items WHERE id > ?", (a,))
    # A wave that planned its own playtest gets only the checks it lacks.
    e.store.update("work_items", a, status="merged")
    p = e.create_item("Play it", "", "playtest", status="queued")
    assert GoalRunMixin._wave_gate(e, {"goal": "g", "wave": 3, "state": "running"}, a - 1) is True
    added = [r["task_type"] for r in e.store.query("SELECT task_type FROM work_items WHERE id > ?", (p,))]
    assert added == ["integration-check", "triage"], added


def test_orphan_scan():
    root = os.path.join(WORK, "orphans")
    files = {
        "Assets/Game/Placed.cs": "public class Placed : MonoBehaviour { }",
        "Assets/Game/Placed.cs.meta": "guid: " + "a" * 32,
        "Assets/Game/Unplaced.cs": "public class Unplaced : MonoBehaviour { }",
        "Assets/Game/Unplaced.cs.meta": "guid: " + "b" * 32,
        "Assets/Game/Added.cs": "public sealed class Added : BaseView { }\npublic abstract class BaseView : MonoBehaviour { }",
        "Assets/Game/Adder.cs": "public class Adder : MonoBehaviour { void A() { gameObject.AddComponent<Added>(); } }",
        "Assets/Game/Adder.cs.meta": "guid: " + "c" * 32,
        "Assets/Game/Service.cs": "public class Service { }",
        "Assets/Game/Used.cs": "public class Used { }\npublic class User { Used u = new Used(); }",
        "Assets/Game/Lonely.cs": "public static class Lonely { }",
        "Assets/Game/Helpers.cs": "public static class ListExtensions { }",
        "Assets/Game/Nested.cs": "public class Outer { class Inner { } Inner i; } // Service in a comment",
        "Assets/Tests/ServiceTests.cs": "class ServiceTests { Service s; User u; }",
        "Assets/Editor/Tool.cs": "class Tool : MonoBehaviour { }",
        "Assets/Plugins/Vendor.cs": "class Vendor : MonoBehaviour { }",
        "Assets/Scenes/Main.unity": "m_Script: {fileID: 11500000, guid: " + "a" * 32 + ", type: 3}\n"
                                    "m_Script: {fileID: 11500000, guid: " + "c" * 32 + ", type: 3}",
    }
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(text)
    got = {o["class"]: o["kind"] for o in unity_orphans.scan(root)}
    assert got == {"Unplaced": "unplaced", "Service": "tests only", "Lonely": "unused", "User": "tests only",
                   "Outer": "unused"}, got


def test_migration_to_16():
    repo = make_repo("old", UNITY)
    os.makedirs(os.path.join(repo, ".aos"))
    old = {"task_types_version": 15, "skills_seeded": True, "packs": ["software", "game-unity", "narrative"],
           "task_types": {k: copy.deepcopy(v) for k, v in DEFAULTS["task_types"].items() if k not in
                          ("integration-check", "playtest", "scene-check", "pillar-review", "triage")}}
    old["task_types"]["unity-editor"]["skills"] = []
    old["task_types"]["storyboard"]["skills"] = ["story-architect"]
    old["task_types"]["copy"]["skills"] = ["story-architect", "narrative-designer"]
    json.dump(old, open(os.path.join(repo, ".aos", "config.json"), "w"))
    c = Config(repo)
    tt = c.data["task_types"]
    assert c.data["task_types_version"] == DEFAULTS["task_types_version"]
    for t in PLAY + ("pillar-review", "triage"):
        assert t in tt, t
    assert tt["playtest"]["skills"] == ["game-playtester"], tt["playtest"]["skills"]
    assert tt["unity-editor"]["skills"] == ["unity-engineer"]
    assert tt["storyboard"]["skills"] == ["narrative-designer"]
    assert tt["copy"]["skills"] == ["narrative-designer"]
    assert c.data["design_brief"] == "docs/design-brief.md"


def test_findings_stay_open_until_work_names_them():
    repo = make_repo("findings", UNITY)
    e = engine(repo)
    r1 = e.create_item("Playtest wave 1", "", "playtest", status="queued")
    e.store.update("work_items", r1, status="reported",
                   review="LOOP: broken\nFINDING: the shop terminal does not open (ShopTerminal)\n"
                          "IDEA: louder pickup sound")
    r2 = e.create_item("Scene check", "", "scene-check", status="queued")
    e.store.update("work_items", r2, status="reported", review="Props float in the bone marsh.")
    v = e.create_item("Make a creature", "", "vgac", status="queued")
    e.store.update("work_items", v, status="reported", review="Made it.")
    m = e.create_item("Build crafting", "", "feature", files=["a"], status="queued")
    e.store.update("work_items", m, status="merged")
    sid = e.store.insert("sessions", role="implementer", work_item_id=m, provider="claude", model="x",
                         status="done", summary="Changed a.cs.\nFINDING: the craft menu has no close key")
    assert sid
    ids = {f["id"]: f["kind"] for f in e.open_findings()}
    assert ids == {f"{r1}.1": "FINDING", f"{r1}.2": "IDEA", str(r2): "REPORT", f"{m}.1": "FINDING"}, ids
    sec = e.findings_section()
    assert f"#{r1}.1 FINDING: the shop terminal" in sec and '"dismissed"' in sec
    e.create_item(f"Wire the shop terminal (#{r1}.1)", "", "unity-scene", files=["b"], status="queued")
    e.create_item("Fix floating props", f"From #{r2}: ground them.", "unity-scene", files=["c"], status="queued")
    ids = {f["id"] for f in e.open_findings()}
    assert ids == {f"{r1}.2", f"{m}.1"}, ids
    assert e.dismiss_findings([{"id": f"#{r1}.2", "why": "polish later"}, {"id": "nonsense"}]) == 1
    assert {f["id"] for f in e.open_findings()} == {f"{m}.1"}
    assert "Open findings" in e._plan_body("next")


def test_long_reports_keep_their_findings():
    from aos.engine import _keep_report, REPORT_KEEP
    long = "Verdict: not met" + "\n" + "x" * 60000 + "\n" + "FINDING: the shop terminal does not open" + "\n" + "LOOP: broken"
    kept = _keep_report(long)
    assert len(kept) <= REPORT_KEEP and kept.startswith("Verdict") and "middle cut" in kept
    assert _verdicts(kept)["loop"] == "broken" and "FINDING: the shop terminal" in kept
    assert _keep_report("short") == "short"


def test_checkout_on_another_branch_is_raised():
    repo = make_repo("offbase", UNITY)
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True).stdout
    os.makedirs(os.path.join(repo, "Assets", "Art", "rock"))
    open(os.path.join(repo, "Assets", "Art", "rock", "rock.fbx"), "w").write("mesh")
    git("add", "-A"); git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "art on main")
    e = engine(repo)                                             # base branch: main
    git("switch", "-q", "-c", "art", "HEAD~1")                  # a branch from before the art landed
    open(os.path.join(repo, "mine.txt"), "w").write("x")
    git("add", "-A"); git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "my own work")
    os.makedirs(os.path.join(repo, "Assets", "Art", "rock"))
    open(os.path.join(repo, "Assets", "Art", "rock", "rock.fbx"), "w").write("mesh")     # same as on main
    open(os.path.join(repo, "Assets", "Art", "rock", "new.png"), "w").write("png")       # really new
    e._offbase_cache = None
    off = e.checkout_off_base()
    assert off["branch"] == "art" and off["ahead"] == 1 and off["behind"] == 1, off
    card = [n for n in e.needs_you() if n["kind"] == "checkout_off_base"]
    assert card and "merge art into main first" in card[0]["text"] and "my own work" in card[0]["commits"][0], card
    e.dismiss_checkout_notice()
    assert not [n for n in e.needs_you() if n["kind"] == "checkout_off_base"]
    assert e._not_on_base(["Assets/Art/rock/rock.fbx", "Assets/Art/rock/new.png"]) == ["Assets/Art/rock/new.png"]
    card = [n for n in e.needs_you() if n["kind"] == "checkout_off_base"]
    # Go for it: refused while the Editor has the project open, then merged and switched.
    e._unity_open_on_repo = lambda: True
    try:
        e.checkout_to_base()
        raise AssertionError("switched with the Editor open")
    except ValueError as err:
        assert "Unity Editor" in str(err)
    e._unity_open_on_repo = lambda: False
    main_before = git("rev-parse", "main").strip()
    msg = e.checkout_to_base()
    assert "merged 1 commit(s) from art into main" in msg and "switched" in msg, msg
    assert git("branch", "--show-current").strip() == "main"
    assert git("rev-parse", "main^1").strip() == main_before                   # main moved by the merge only
    assert os.path.isfile(os.path.join(repo, "mine.txt"))                      # the branch's own work is on main
    assert open(os.path.join(repo, "Assets", "Art", "rock", "rock.fbx")).read() == "mesh"
    assert os.path.isfile(os.path.join(repo, "Assets", "Art", "rock", "new.png"))   # loose, kept
    assert e.checkout_off_base() is None


def test_checkout_merge_conflict_changes_nothing():
    repo = make_repo("offbase-clash", UNITY)
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True).stdout
    commit = lambda m: (git("add", "-A"), git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", m))
    e = engine(repo)
    git("switch", "-q", "-c", "art")
    open(os.path.join(repo, "Assets", "A.cs"), "w").write("class A { int art; }\n"); commit("art side")
    git("switch", "-q", "main")
    open(os.path.join(repo, "Assets", "A.cs"), "w").write("class A { int main; }\n"); commit("main side")
    git("switch", "-q", "art")
    e._offbase_cache = None
    e._unity_open_on_repo = lambda: False
    before = git("rev-parse", "main").strip()
    try:
        e.checkout_to_base()
        raise AssertionError("a conflicting merge went through")
    except ValueError as err:
        assert "conflicts in 1 file(s)" in str(err) and "Assets/A.cs" in str(err), err
    assert git("rev-parse", "main").strip() == before and git("branch", "--show-current").strip() == "art"
    assert not os.path.exists(os.path.join(e.cfg.worktree_root, "_checkout-merge"))


def test_migration_to_17_updates_untouched_play_briefs():
    from aos import config as C
    repo = make_repo("mig17", UNITY)
    e = engine(repo)
    d = e.cfg.data
    d["task_types"]["playtest"]["brief"] = C.PLAY_BRIEF_V16 + C.PLAYTEST_BRIEF
    d["task_types"]["scene-check"]["brief"] = "my own brief"
    d["task_types_version"] = 16
    e.cfg.save()
    e2 = engine(repo)
    tt = e2.cfg["task_types"]
    assert "Capture only a rendered game" in tt["playtest"]["brief"]
    assert tt["scene-check"]["brief"] == "my own brief"
    assert e2.cfg["task_types_version"] == DEFAULTS["task_types_version"]
    assert "Capture only a rendered game" not in C.PLAY_BRIEF_V16 and C.PLAY_BRIEF_V16.endswith(
        C.PLAY_BRIEF[C.PLAY_BRIEF.index("- Judge every picture"):])


def test_migration_to_18_adds_no_quit_to_unity_briefs():
    from aos import config as C
    repo = make_repo("mig18", UNITY)
    e = engine(repo)
    d = e.cfg.data
    d["task_types"]["unity-editor"]["brief"] = C.UNITY_EDITOR_BRIEF.replace(C.UNITY_NO_QUIT, "") + "My note.\n"
    d["task_types"]["playtest"]["brief"] = C.PLAY_BRIEF.replace(C.UNITY_NO_QUIT, "") + C.PLAYTEST_BRIEF
    d["task_types"]["scene-check"]["brief"] = "my own brief"
    d["task_types_version"] = 17
    e.cfg.save()
    tt = engine(repo).cfg["task_types"]
    assert tt["unity-editor"]["brief"].count("--no-quit") == 1 and tt["unity-editor"]["brief"].endswith("My note.\n")
    assert tt["unity-editor"]["brief"].index(C.UNITY_NO_QUIT_AFTER) < tt["unity-editor"]["brief"].index("--no-quit")
    assert tt["playtest"]["brief"] == C.PLAY_BRIEF + C.PLAYTEST_BRIEF_KIT   # pinned: v23 adds the kit text
    assert tt["scene-check"]["brief"] == "my own brief"


def test_migration_to_20_lowers_only_the_old_default_rules_budget():
    repo = make_repo("mig20", UNITY)
    e = engine(repo)
    e.cfg.data["records"]["budgets"]["rules"] = 12000
    e.cfg.data["task_types_version"] = 19
    e.cfg.save()
    assert engine(repo).cfg["records"]["budgets"]["rules"] == 8000
    e = engine(repo)
    e.cfg.data["records"]["budgets"]["rules"] = 9500
    e.cfg.data["task_types_version"] = 19
    e.cfg.save()
    assert engine(repo).cfg["records"]["budgets"]["rules"] == 9500


def test_unity_compile_check_is_offered_once_and_added():
    repo = make_repo("unitycheck", UNITY)
    e = engine(repo)
    cards = lambda: [n for n in e.needs_you() if n["kind"] == "unity_check"]
    assert e.cfg["test_command"] in ("", None) or "unity" not in e.cfg["test_command"]
    assert cards() and cards()[0]["command"] == "unity -quit"
    e.add_unity_check()
    assert e.cfg["batch_checks"][0] == "unity -quit" and e.cfg["tools"]["unity"]["seed_library"] is True
    assert e.cfg.trusted and not cards()                         # still trusted: saved through AOS
    e.add_unity_check()
    assert e.cfg["batch_checks"].count("unity -quit") == 1
    other = engine(make_repo("unitycheck2", UNITY))
    other.store.kv_set("unity_check_dismissed", "1")
    assert not [n for n in other.needs_you() if n["kind"] == "unity_check"]
    web = engine(make_repo("notunity", {"package.json": "{}"}))
    assert not web.unity_check_missing()


def test_lfs_pointer_files_are_filled():
    from aos import git_ops
    if not have("git-lfs", subprocess.run(["git", "lfs", "version"], capture_output=True).returncode == 0):
        return
    repo = make_repo("lfs", {".gitattributes": "*.bin filter=lfs diff=lfs merge=lfs -text\n"})
    git = lambda *a, cwd=repo, env=None: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True,
                                                         text=True, env=env).stdout
    git("lfs", "install", "--local")
    open(os.path.join(repo, "model.bin"), "wb").write(b"real model bytes " * 50)
    git("add", "-A"); git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "model")
    wt = os.path.join(WORK, "lfs-wt")
    git("worktree", "add", "-q", wt, "HEAD", env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
    assert open(os.path.join(wt, "model.bin"), "rb").read().startswith(b"version https://git-lfs")
    assert git_ops.lfs_placeholders(wt) == ["model.bin"]
    e = engine(repo)
    assert e._fill_lfs(wt, "test") == ""
    assert open(os.path.join(wt, "model.bin"), "rb").read().startswith(b"real model bytes")
    assert git_ops.lfs_placeholders(wt) == [] and git_ops.lfs_placeholders(WORK) is None
    wt2 = os.path.join(WORK, "lfs-wt2")                          # content missing from the local store
    git("worktree", "add", "-q", "--detach", wt2, "HEAD", env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
    store = os.path.join(repo, ".git", "lfs", "objects")
    shutil.move(store, store + ".gone")
    try:
        line = e._fill_lfs(wt2, "test")
    finally:
        shutil.move(store + ".gone", store)
    assert "1 Git LFS file(s) here are pointer files" in line and "model.bin" in line, line


def test_kit_requirements_reach_only_kit_items_through_the_planner():
    from aos.config import GAME_PLAN_NOTES
    assert "pass_mark of every item that builds or extends the kit" in GAME_PLAN_NOTES
    for want in ("compiles in Unity", "free port", "ready signals", "skip the remaining points"):
        assert want in GAME_PLAN_NOTES, want
    assert packs.PACKS["game-unity"]["plan_notes"] == GAME_PLAN_NOTES       # game planners only
    assert "free port" not in DEFAULTS["task_types"]["unity-scene"].get("brief", "")   # not in every session


def test_planner_leaves_work_under_way_elsewhere():
    from aos import providers
    assert "built outside AOS" in providers.PLAN_BRIEF and "Never plan it or a copy of it" in providers.PLAN_BRIEF
    assert "11. next:" in providers.PLAN_BRIEF and "ask (rule 10)" in providers.PLAN_BRIEF


def test_migration_to_19_trims_check_skills_and_briefs():
    from aos import config as C
    repo = make_repo("mig19", UNITY)
    e = engine(repo)
    d = e.cfg.data
    tt = d["task_types"]
    tt["integration-check"]["skills"] = ["qa-engineer", "game-playtest-harness"]
    tt["playtest"]["skills"] = ["game-playtester", "game-playtest-harness"]
    tt["playtest"]["brief"] = C.PLAY_BRIEF_V18 + C.PLAYTEST_BRIEF
    tt["pillar-review"]["skills"] = ["game-mechanics-designer", "narrative-designer", "my-own"]
    tt["triage"]["skills"] = ["release-triage"]
    tt["triage"]["brief"] = C.TRIAGE_BRIEF_V18
    d["task_types_version"] = 18
    e.cfg.save()
    t2 = engine(repo).cfg["task_types"]
    assert t2["integration-check"]["skills"] == [] and t2["playtest"]["skills"] == ["game-playtester"]
    assert t2["pillar-review"]["skills"] == ["game-mechanics-designer", "my-own"] and t2["triage"]["skills"] == []
    assert "engines.md section 11" in t2["playtest"]["brief"] and "{aos_skills}" in t2["triage"]["brief"]


def test_sessions_get_only_the_context_their_type_uses():
    from aos import skills
    repo = make_repo("targeted", dict(UNITY, **{"docs/design-brief.md": "# Brief\nPillar: scrap is life.\n"}))
    e = engine(repo)
    tt = e.cfg["task_types"]
    whole = e._design_brief_part("unity-scene", tt["unity-scene"])
    assert "Pillar: scrap is life." in whole
    line = e._design_brief_part("dependency", tt["dependency"])
    assert "Pillar" not in line and "docs/design-brief.md" in line
    assert "Pillar" in e._design_brief_part("dependency", dict(tt["dependency"], design_brief=True))
    assert e._images_likely("playtest", tt["playtest"]) and e._images_likely("ui", tt["ui"])
    assert not e._images_likely("feature", tt["feature"]) and not e._images_likely("unity-scene", tt["unity-scene"])
    assert "or Unity" in e._never_run(tt["feature"])                        # a Unity project
    assert "Run Unity only the way your brief" in e._never_run(tt["unity-editor"])
    web = engine(make_repo("targeted-web", {"package.json": "{}"}))
    assert "Unity" not in web._never_run(web.cfg["task_types"]["feature"])
    assert web._design_brief_part("feature", web.cfg["task_types"]["feature"]) == ""
    sec = skills.brief_section(["unity-engineer"], repo, repo, "claude", False, inline=True)
    assert "this brief wins" in sec and "Check first in an unfamiliar Unity project" not in sec


def test_art_bible_and_judge_reach_only_the_types_that_see_art():
    repo = make_repo("artbible", dict(UNITY, **{"docs/design-brief.md": "Pillar: scrap.\n",
                                                "docs/art-bible.md": "Palette: rust.\n" + "x" * 5000}))
    e = engine(repo)
    tt = e.cfg["task_types"]
    assert "Palette: rust." in e._art_bible_part("ui", tt["ui"])
    assert e._art_bible_part("dependency", tt["dependency"]) == ""       # a type that sees no art gets nothing
    judged = e._judge_against("ui", tt["ui"])                             # a reviewer of a visual item
    assert "## Judge against these" in judged and "Pillar: scrap." in judged and "Palette: rust." in judged
    assert "(shortened)" in judged and len(judged) < 2 * 3000 + 400       # each text cut to 3,000
    feature = e._judge_against("feature", tt["feature"])
    assert "Pillar: scrap." in feature and "Palette" not in feature
    assert e._judge_against("dependency", tt["dependency"]) == ""
    assert e._scratch_env(7, WORK)["AOS_LOOK_JUDGE_MODEL"] == "claude-sonnet-5-6"
    plain = engine(make_repo("artbible-web", {"package.json": "{}"}))
    assert plain._art_bible_part("ui", plain.cfg["task_types"]["ui"]) == ""
    assert plain._judge_against("ui", plain.cfg["task_types"]["ui"]) == ""


def test_game_pass_marks_get_reach_and_kit_requirements():
    e = engine(make_repo("passmarks", UNITY))
    e.packs_active = lambda: ["software", "game-unity"]
    pm, added = e._game_pass_mark("unity-scene", "Hub deposit kiosk", "wire the kiosk", "EditMode tests pass")
    assert added == ["how a player reaches it"] and "from the boot scene" in pm and pm.startswith("EditMode tests pass")
    pm, added = e._game_pass_mark("feature", "Deposit", "", "In PlayMode from Hub.unity, pressing E at the kiosk deposits")
    assert added == []
    pm, added = e._game_pass_mark("unity-scene", "Playtest kit: J7 trade journey", "", "In PlayMode the journey passes")
    assert added == ["the playtest kit requirements"] and "free port" in pm
    assert e._game_pass_mark("balance", "Tune prices", "", "sim in band") == ("sim in band", [])
    e.packs_active = lambda: ["software", "web"]
    assert e._game_pass_mark("feature", "Login", "", "tests pass") == ("tests pass", [])


def test_audio_type_and_game_foundations_are_planned():
    from aos import config as C
    a = DEFAULTS["task_types"]["audio"]
    assert a["default_tier"] == "cheap" and a["tiers"]["cheap"]["model"] == "claude-sonnet-5-6"
    assert a["tiers"]["mid"]["model"] == a["tiers"]["top"]["model"] == "claude-opus-5-6"
    assert (a["cpu"], a["ram_gb"], a["vram_gb"], a["max_running"]) == (1, 1.0, 0, 1)
    assert "needs_service" not in a and "audio" in packs.PACKS["game-unity"]["types"]
    assert packs.suggested("audio", ["game-unity"]) == ["comfyui-game-music"]
    assert a["plan_notes"] == C.AUDIO_PLAN_NOTES and "pass_mark names each event" in C.AUDIO_PLAN_NOTES
    for want in ("UI tokens asset", "Input Actions asset", "one-page conventions", "Later items name and use them",
                 "says which sounds it needs", "an audio item makes them"):
        assert want in C.GAME_PLAN_NOTES, want
    for want in ("look sheet --frames", "burst captures", "telemetry file", "time to first input", "frames from input"):
        assert want in C.GAME_PLAN_NOTES, want
    pb = DEFAULTS["task_types"]["playtest"]["brief"]
    assert "time to first input" in pb and pb.index("guess the numbers") < pb.index("End the report with exactly")
    assert "guess the numbers" in C.PLAYTEST_KIT_BRIEF
    assert DEFAULTS["task_types_version"] == 28


def test_migration_to_23_adds_audio_and_keeps_an_own_audio_type():
    from aos import config as C
    repo = make_repo("mig23a", UNITY)
    e = engine(repo)
    e.cfg.data["task_types"].pop("audio")
    checks = {"integration-check": C.INTEGRATION_CHECK_BRIEF, "playtest": C.PLAYTEST_BRIEF,
              "scene-check": C.SCENE_CHECK_BRIEF}
    for name, rest in checks.items():
        e.cfg.data["task_types"][name]["brief"] = C.PLAY_BRIEF_V22 + rest
    e.cfg.data["vision"].pop("judge_model")
    e.cfg.data.pop("art_bible")
    e.cfg.data["task_types_version"] = 22
    e.cfg.save()
    t = engine(repo).cfg["task_types"]
    assert t["audio"]["default_tier"] == "cheap" and t["audio"]["tiers"]["top"]["model"] == "claude-opus-5-6"
    for name in checks:
        assert t[name]["brief"] == DEFAULTS["task_types"][name]["brief"] != C.PLAY_BRIEF_V22 + checks[name], name
    data = engine(repo).cfg.data
    assert data["vision"]["judge_model"] == "claude-sonnet-5-6" and data["art_bible"] == "docs/art-bible.md"

    repo2 = make_repo("mig23b", UNITY)
    e2 = engine(repo2)
    own = dict(DEFAULTS["task_types"]["audio"], about="My own audio", cpu=2, ram_gb=4.0)
    e2.cfg.data["task_types"]["audio"] = own
    e2.cfg.data["task_types_version"] = 22
    e2.cfg.save()
    t2 = engine(repo2).cfg["task_types"]
    assert t2["audio"]["about"] == "My own audio" and t2["audio"]["cpu"] == 2, t2["audio"]
    assert engine(repo2).cfg["task_types_version"] == DEFAULTS["task_types_version"]
    repo3 = make_repo("mig23c", UNITY)
    e3 = engine(repo3)
    e3.cfg.data["task_types"]["playtest"]["brief"] = C.PLAY_BRIEF + C.PLAYTEST_BRIEF + "My own line.\n"
    e3.cfg.data["task_types_version"] = 22
    e3.cfg.save()
    assert engine(repo3).cfg["task_types"]["playtest"]["brief"].endswith("My own line.\n")   # an edited brief stays



def test_migration_to_24_updates_built_in_text_and_keeps_the_owners():
    from aos import config as C
    repo = make_repo("mig24", UNITY)
    e = engine(repo)
    tt = e.cfg.data["task_types"]
    tt["playtest"]["brief"] = C.PLAY_BRIEF_V23 + C.PLAYTEST_BRIEF_KIT
    tt["scene-check"]["brief"] = C.PLAY_BRIEF_V23 + C.SCENE_CHECK_BRIEF + "My own line.\n"
    tt["asset-3d"]["plan_notes"], tt["vgac"]["plan_notes"] = C.ASSET_3D_PLAN_NOTES_V23, "mine"
    tt["ui"].pop("plan_notes")
    e.cfg.data["task_types_version"] = 23
    e.cfg.save()
    t, d = engine(repo).cfg["task_types"], DEFAULTS["task_types"]
    assert t["playtest"]["brief"] == d["playtest"]["brief"] != C.PLAY_BRIEF_V23 + C.PLAYTEST_BRIEF_KIT
    assert "never for a settled picture" in t["playtest"]["brief"]
    assert t["asset-3d"]["plan_notes"] == d["asset-3d"]["plan_notes"] and t["ui"]["plan_notes"] == C.UI_PLAN_NOTES
    assert t["scene-check"]["brief"].endswith("My own line.\n") and t["vgac"]["plan_notes"] == "mine"


def test_migration_to_25_moves_opus_and_sonnet_to_5_6_and_keeps_effort():
    repo = make_repo("mig25", UNITY)
    e = engine(repo)
    d = e.cfg.data
    d["orchestrator"].update(model="claude-opus-5-5", effort="high")
    d["vision"]["judge_model"] = "claude-sonnet-5-5"
    d["providers"]["claude"]["models"] = ["claude-opus-5-5", "my-own"]
    d["task_types"]["ui"]["tiers"] = {"cheap": {"provider": "claude", "model": "claude-sonnet-5-5", "effort": "low"},
                                      "mid": {"provider": "antigravity", "model": "claude-opus-5-5"},
                                      "top": {"provider": "claude", "model": "claude-haiku-5-5"}}
    d["task_types_version"] = 24
    e.cfg.save()
    d = engine(repo).cfg.data
    assert (d["orchestrator"]["model"], d["orchestrator"]["effort"]) == ("claude-opus-5-6", "high")
    assert d["vision"]["judge_model"] == "claude-sonnet-5-6"
    assert d["providers"]["claude"]["models"] == ["claude-opus-5-6", "claude-opus-5-5", "my-own"]
    t = d["task_types"]["ui"]["tiers"]
    assert (t["cheap"]["model"], t["cheap"]["effort"]) == ("claude-sonnet-5-6", "low")
    assert t["mid"]["model"] == "claude-opus-5-5" and t["top"]["model"] == "claude-haiku-5-5"


def test_migration_to_27_renews_the_scene_and_kit_blocks_and_keeps_the_owners_line():
    from aos import config as C
    repo = make_repo("mig27", UNITY)
    e = engine(repo)
    tt = e.cfg.data["task_types"]
    tt["scene-check"]["brief"] = C.PLAY_BRIEF + C.SCENE_CHECK_BRIEF_V26 + "My own line.\n"
    tt["playtest"]["brief"] = C.PLAY_BRIEF + C.PLAYTEST_BRIEF_KIT_V26 + "My own line.\n"
    e.cfg.data["task_types_version"] = 26
    e.cfg.save()
    t = engine(repo).cfg["task_types"]
    assert t["scene-check"]["brief"] == C.PLAY_BRIEF + C.SCENE_CHECK_BRIEF + "My own line.\n", t["scene-check"]["brief"]
    assert t["playtest"]["brief"] == C.PLAY_BRIEF + C.PLAYTEST_BRIEF_KIT + "My own line.\n", t["playtest"]["brief"]


def test_migration_to_28_adds_the_debugging_brief_and_keeps_the_owners():
    from aos import config as C
    repo = make_repo("mig28", UNITY)
    e = engine(repo)
    tt = e.cfg.data["task_types"]
    tt["debugging"]["brief"] = ""                  # a stored type from before the brief existed
    tt["debugging"]["plan_notes"] = C.DEBUGGING_PLAN_NOTES_V27
    e.cfg.data["task_types_version"] = 27
    e.cfg.save()
    t = engine(repo).cfg["task_types"]
    assert t["debugging"]["brief"] == C.DEBUGGING_BRIEF, t["debugging"]["brief"]
    assert t["debugging"]["plan_notes"] == C.DEBUGGING_PLAN_NOTES
    e2 = engine(repo)
    e2.cfg.data["task_types"]["debugging"]["brief"] = "My own debugging rules.\n"
    e2.cfg.data["task_types_version"] = 27
    e2.cfg.save()
    assert engine(repo).cfg["task_types"]["debugging"]["brief"] == "My own debugging rules.\n"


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
