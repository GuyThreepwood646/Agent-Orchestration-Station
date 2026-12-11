"""Project packs: detection from a repository's files, the config migration that keeps every task type of an
existing project, plan types per pack, the Needs you card, skill suggestions per pack, and the test rules'
wording per pack. No agents run.
Run: python tests/test_packs.py"""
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
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "packs")

from aos import packs, skills, testing  # noqa: E402
from aos.config import DEFAULTS, Config  # noqa: E402
from aos.engine import Engine  # noqa: E402

UNITY = {"Game/ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6000.0.1f1\n", "Game/Assets/A.cs": "class A {}\n"}
VITE = {"package.json": json.dumps({"dependencies": {"react": "^19"}, "devDependencies": {"vite": "^7"}}),
        "src/main.tsx": "export {}\n"}
GAME_ONLY = {"unity-scene", "unity-editor", "balance", "vgac", "asset-3d"}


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
    # Whatever is installed on this PC: no Blender, and a Unity "found" wherever the project is.
    e.tools.exe = lambda name: None if name == "blender" else "unity.exe"
    return e


def in_plans(e):
    return {k for k, v in e.plan_types().items() if v["in"]}


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
time.sleep(0.1)
os.makedirs(WORK)
R_UNITY = make_repo("unity", UNITY)
R_VITE = make_repo("vite", VITE)
R_PLAIN = make_repo("plain", {"app/main.py": "print('hi')\n", "README.md": "x\n"})
R_BOTH = make_repo("both", {**UNITY, "web/package.json": VITE["package.json"]})
R_BLEND = make_repo("blend", {"art/models/rock.blend": "x"})
R_NM = make_repo("nm", {"node_modules/pkg/rock.blend": "x", "Library/PackageCache/b.blend": "x"})


def test_detection_per_kind_of_repo():
    assert packs.detect(R_UNITY, fresh=True) == ["software", "game-unity"]
    assert packs.detect(R_VITE, fresh=True) == ["software", "web"]
    assert packs.detect(R_PLAIN, fresh=True) == ["software"]
    assert packs.detect(R_BOTH, fresh=True) == ["software", "web", "game-unity"]
    assert packs.detect(R_BLEND, fresh=True) == ["software", "game-3d"]
    assert packs.detect(R_NM, fresh=True) == ["software"]                                # node_modules, Library skipped
    assert packs.detect(R_PLAIN, vgac=True, fresh=True) == ["software", "game-3d"]    # a pinned VGAC project
    page = make_repo("page", {"public/index.html": "<html></html>"})
    assert packs.detect(page, fresh=True) == ["software", "web"]
    other = make_repo("express", {"package.json": json.dumps({"dependencies": {"express": "4"}})})
    assert packs.detect(other, fresh=True) == ["software"]                              # a server, not a web UI


def test_migration_keeps_every_type_of_a_unity_project():
    repo = make_repo("old-unity", UNITY)
    os.makedirs(os.path.join(repo, ".aos"))
    old = {"task_types_version": 10, "skills_seeded": True,
           "task_types": {k: copy.deepcopy(v) for k, v in DEFAULTS["task_types"].items()}}
    old["task_types"]["vgac"]["skills"] = ["vgac-unity-assets"]
    json.dump(old, open(os.path.join(repo, ".aos", "config.json"), "w"))
    e = engine(repo)
    assert e.cfg.data["packs"] == ["software", "game-unity", "game-3d", "narrative"], e.cfg.data["packs"]
    assert e.cfg.data["task_types_version"] == DEFAULTS["task_types_version"]
    assert e.packs_needed() is None                                  # chosen by the migration: no card
    # Before packs, the plan offered everything except asset-3d (no Blender here).
    # (e2e is new with the web pack, so a project without it never had it.)
    assert in_plans(e) == set(DEFAULTS["task_types"]) - {"asset-3d", "e2e"}, set(DEFAULTS["task_types"]) - in_plans(e)
    # A Unity project set in Settings (not found in the files) counts as well.
    repo2 = make_repo("old-set", {"a.txt": "a\n"})
    os.makedirs(os.path.join(repo2, ".aos"))
    old["tools"] = {"unity": {"project_path": "Elsewhere"}}
    json.dump(old, open(os.path.join(repo2, ".aos", "config.json"), "w"))
    assert Config(repo2).data["packs"] == ["software", "game-unity", "game-3d", "narrative"]
    # A plain old project gets software and narrative only.
    repo3 = make_repo("old-plain", {"a.txt": "a\n"})
    os.makedirs(os.path.join(repo3, ".aos"))
    json.dump({"task_types_version": 10, "skills_seeded": True}, open(os.path.join(repo3, ".aos", "config.json"), "w"))
    assert Config(repo3).data["packs"] == ["software", "narrative"]


def test_web_repo_plans_leave_out_game_types():
    e = engine(R_VITE)
    assert e.cfg.data["packs"] is None and e.packs_active() == ["software", "web"]
    got = in_plans(e)
    assert not got & GAME_ONLY, got & GAME_ONLY
    assert {"feature", "ui", "visual-check", "feature-review", "build-config"} <= got, got
    assert "the game-unity pack is off" in e.plan_types()["unity-scene"]["why"]
    assert "the game-3d pack is off" in e.plan_types()["vgac"]["why"]
    assert "creative-writing" not in got                                  # narrative is not on
    # include and exclude still win.
    c = copy.deepcopy(e.cfg.data)
    c["plan_types"] = {"include": ["balance"], "exclude": ["ui"]}
    e.cfg.update(c)
    pt = e.plan_types()
    assert pt["balance"]["in"] and not pt["ui"]["in"], (pt["balance"], pt["ui"])
    # A type that waits on a pack through plan_needs.
    tt = {"plan_needs": ["pack:game-unity"]}
    assert e._plan_missing(tt) == ["the game-unity pack is off"]
    assert e._plan_missing({"plan_needs": ["pack:web"]}) == []
    # A type no pack lists (made by the user) is always in.
    c = copy.deepcopy(e.cfg.data)
    c["task_types"]["my-own"] = copy.deepcopy(c["task_types"]["docs"])
    e.cfg.update(c)
    assert e.plan_types()["my-own"]["in"]


def test_plain_software_repo_keeps_screen_and_review_types():
    got = in_plans(engine(R_PLAIN))
    assert {"ui", "visual-check", "feature-review"} <= got, got
    assert not got & GAME_ONLY, got & GAME_ONLY


def test_new_repo_is_offered_packs_in_needs_you_once():
    repo = make_repo("fresh-web", VITE)
    e = engine(repo)
    assert e.cfg.data["packs_suggested"] == ["software", "web"]
    card = [n for n in e.needs_you() if n["kind"] == "packs"]
    assert len(card) == 1 and "web app" in card[0]["text"], card
    on = {p["name"]: p["on"] for p in card[0]["packs"]}
    assert on == {"software": True, "web": True, "game-unity": False, "game-3d": False, "narrative": False}, on
    assert all(p["about"] for p in card[0]["packs"])
    assert e.set_packs(["web", "narrative"]) == ["software", "web", "narrative"]      # software cannot be left off
    assert not [n for n in e.needs_you() if n["kind"] == "packs"]
    assert Config(repo).data["packs"] == ["software", "web", "narrative"]             # saved
    assert "creative-writing" in in_plans(e)
    st = e.state()["packs"]
    assert st["active"] == ["software", "web", "narrative"] and "unity" in st["hidden_sections"]


def test_skill_suggestions_union_and_no_overwrite():
    installed = {"senior-ux-engineer", "art-director", "game-playtester", "senior-fullstack-engineer"}
    web, both = ["software", "web"], ["software", "web", "game-unity"]
    assert skills.suggested_for("ui", installed, both) == ["senior-ux-engineer"]           # no duplicate
    assert skills.suggested_for("visual-check", installed, web) == ["senior-ux-engineer"]
    assert skills.suggested_for("visual-check", installed, both) == ["senior-ux-engineer", "art-director"]
    assert skills.suggested_for("feature-review", installed, web) == []                    # product-reviewer: not installed
    assert skills.suggested_for("feature-review", installed | {"product-reviewer"}, web) == ["product-reviewer"]
    assert skills.suggested_for("feature-review", installed, both) == ["game-playtester"]
    # Turning a pack on fills empty skill lists and leaves a list the user set alone.
    repo = make_repo("skills", {"a.txt": "a\n"})
    real = skills.discover
    skills.discover = lambda repo, max_age=60: {n: {"name": n, "description": "", "dir": "", "scope": "aos"}
                                                for n in installed}
    try:
        e = engine(repo)
        c = copy.deepcopy(e.cfg.data)
        c["task_types"]["visual-check"]["skills"] = ["my-skill"]
        c["task_types"]["feature-review"]["skills"] = []
        e.cfg.update(c)
        e.set_packs(["game-unity"])
        tt = e.cfg["task_types"]
        assert tt["visual-check"]["skills"] == ["my-skill"], tt["visual-check"]["skills"]
        assert tt["feature-review"]["skills"] == ["game-playtester"], tt["feature-review"]["skills"]
        assert tt["ui"]["skills"] == ["senior-ux-engineer"]
    finally:
        skills.discover = real


def test_test_rules_wording_per_pack():
    cfg = Config(make_repo("rules", {"a.txt": "a\n"}))
    base = testing.rules(cfg, cfg.repo, ["software"])
    web = testing.rules(cfg, cfg.repo, ["software", "web"])
    unity = testing.rules(cfg, cfg.repo, ["software", "game-unity"])
    for text in (base, web, unity):
        assert "a user or another module" in text and "player" not in text, text[:300]
        assert "integration tests" in text
    assert "EditMode" not in base and "EditMode" not in web and "component tests" not in base
    assert "component tests" in web and "end-to-end" in web and "EditMode" not in web
    assert "EditMode over PlayMode" in unity and "component tests" not in unity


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
