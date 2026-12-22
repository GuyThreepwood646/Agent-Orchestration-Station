"""Planner modules: a plan brief carries only the task types, and the type-specific planner notes, for
what this project uses. Unity types need a Unity project, asset-3d needs Blender, vgac needs a Unity
project and the VGAC skill on its type; plan_types forces types in or out; the brief is the same from
build to build. No agents run.
Run: python tests/test_planner_modules.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "planner-modules")

from aos import providers  # noqa: E402
from aos.engine import Engine  # noqa: E402

TYPE_WORDS = re.compile(r"vgac|unity|blender", re.I)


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


def engine(repo, blender=False, **cfg):
    e = Engine(repo)
    e.set_paused(True)
    e.stop()
    if not e.cfg.trusted:
        e.trust(e.cfg.trust_info["sha"])
    c = e.cfg.data
    for k, v in cfg.items():
        c[k] = v
    e.cfg.update(c)
    # Whatever is installed on this PC: Blender is there only when the test says so.
    e.tools.exe = lambda name: ("blender.exe" if blender else None) if name == "blender" else "unity.exe"
    return e


def brief(e):
    """The static part of the plan prompt (role card and PLAN_BRIEF), without the per-plan request."""
    _, text = e._plan_brief("add a command line flag")
    return text.split("## The repository")[0]


def routed(text):
    return set(re.findall(r"(?m)^- ([\w-]+): ", text.split("## Task types and their model tiers")[1]
                          .split("## Project training document")[0].split("## Notes on these task types")[0]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
time.sleep(0.1)
PLAIN = make_repo("plain", {"app/main.py": "print('hi')\n", "tests/test_main.py": "def test_x():\n    pass\n"})
GAME = make_repo("game", {"Game/ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6000.0.1f1\n",
                          "Game/Assets/Scripts/A.cs": "class A {}\n"})
plain = engine(PLAIN)
game = engine(GAME)
c = game.cfg.data
c["tools"]["unity"]["project_path"] = "Game"
c["packs"] = ["software", "game-unity", "game-3d"]      # asset-3d belongs to the game-3d pack
c["task_types"]["vgac"]["skills"] = ["vgac-unity-assets"]
game.cfg.update(c)


def test_plain_project_has_no_game_engine_text():
    text = brief(plain)
    assert not TYPE_WORDS.search(text), TYPE_WORDS.search(text).group(0) + " in: ..." + text[
        max(0, TYPE_WORDS.search(text).start() - 300):TYPE_WORDS.search(text).start() + 100]
    types = routed(text)
    assert {"feature", "bugfix", "docs"} <= types, types
    assert not types & {"vgac", "asset-3d", "unity-scene", "unity-editor"}, types
    # The only notes a plain project gets are the software types' (security-review, debugging, ui, migration, dependency), never a game type's.
    noted = re.findall(r"(?m)^- ([\w-]+): ", text.split("## Notes on these task types")[1].split("##")[0])
    assert noted == ["security-review", "debugging", "ui", "migration", "dependency"], noted


def test_unity_and_vgac_project_without_blender():
    text = brief(game)
    types = routed(text)
    assert {"vgac", "unity-scene", "unity-editor", "feature"} <= types, types
    assert "asset-3d" not in types, types
    assert "Never ask a unity-scene item to run Unity" in text
    assert "Its files list must" in text and "cover what the generators write" in text
    assert "15 to 30 minutes of GPU time" in text and "it changes no repo files itself" in text
    assert "greybox blockouts" not in text            # asset-3d's note
    # VGAC needs its skill on the type as well as a Unity project.
    c = game.cfg.data
    c["task_types"]["vgac"]["skills"] = []
    game.cfg.update(c)
    try:
        assert "vgac" not in routed(brief(game)) and "GPU time" not in brief(game)
    finally:
        c["task_types"]["vgac"]["skills"] = ["vgac-unity-assets"]
        game.cfg.update(c)
    # Blender found: asset-3d comes in with its note.
    game.tools.exe = lambda name: "blender.exe" if name == "blender" else "unity.exe"
    try:
        text = brief(game)
        assert "asset-3d" in routed(text) and "greybox blockouts" in text
    finally:
        game.tools.exe = lambda name: None if name == "blender" else "unity.exe"


def test_include_and_exclude_overrides():
    c = plain.cfg.data
    c["plan_types"] = {"include": ["unity-scene"], "exclude": ["docs"]}
    plain.cfg.update(c)
    try:
        text = brief(plain)
        types = routed(text)
        assert "unity-scene" in types and "docs" not in types and "feature" in types, types
        assert "Never ask a unity-scene item to run Unity" in text
        assert "vgac" not in types and "unity-editor" not in types, types
        pt = plain.plan_types()
        assert pt["docs"]["in"] is False and "plan_types" in pt["docs"]["why"], pt["docs"]
        assert pt["unity-scene"]["in"] is True
        assert pt["unity-editor"]["in"] is False and "Unity project" in pt["unity-editor"]["why"]
    finally:
        c["plan_types"] = {"include": [], "exclude": []}
        plain.cfg.update(c)
    # Exclude wins over a type's own needs being met.
    c = game.cfg.data
    c["plan_types"] = {"include": [], "exclude": ["vgac"]}
    game.cfg.update(c)
    try:
        assert "vgac" not in routed(brief(game)) and "unity-editor" in routed(brief(game))
    finally:
        c["plan_types"] = {"include": [], "exclude": []}
        game.cfg.update(c)


def test_brief_is_identical_build_to_build():
    for e in (plain, game):
        a, b = brief(e), brief(e)
        assert a == b
        time.sleep(1.1)
        assert brief(e) == a


def test_saving_for_plain_project():
    """Today every plan carries every type and the 3D guidance; this is what a plain project saves."""
    text = brief(plain)
    c = plain.cfg.data
    c["plan_types"] = {"include": list(c["task_types"]), "exclude": []}
    plain.cfg.update(c)
    try:
        everything = brief(plain)
    finally:
        c["plan_types"] = {"include": [], "exclude": []}
        plain.cfg.update(c)
    saved = len(everything) - len(text)
    print(f"plain project plan brief: {len(text)} chars, with every type and note {len(everything)} chars; "
          f"saves {saved} chars (about {saved // 4} tokens) per plan")
    assert saved > 1500, saved
    assert PLACEHOLDER_FREE(text)


def PLACEHOLDER_FREE(text):
    return not re.search(r"\{[a-z_]+\}", text)


def test_plan_brief_template_has_no_type_text():
    """The static template itself names none of the optional types; their text lives in plan_notes."""
    assert not TYPE_WORDS.search(providers.PLAN_BRIEF), TYPE_WORDS.search(providers.PLAN_BRIEF).group(0)
    assert "{type_notes}" in providers.PLAN_BRIEF


def test_older_config_gets_the_notes_once():
    """A config saved before task_types_version 9 gets plan_notes and plan_needs on its types; a type the
    user already gave notes keeps them."""
    import copy
    import json
    from aos.config import DEFAULTS, Config
    repo = make_repo("old", {"a.py": "\n"})
    tts = copy.deepcopy(DEFAULTS["task_types"])
    for tt in tts.values():
        tt.pop("plan_notes", None)
        tt.pop("plan_needs", None)
    tts["unity-scene"]["plan_notes"] = "mine"
    os.makedirs(os.path.join(repo, ".aos"))
    with open(os.path.join(repo, ".aos", "config.json"), "w", encoding="utf-8") as f:
        json.dump({"task_types": tts, "task_types_version": 8, "skills_seeded": True}, f)
    cfg = Config(repo)
    assert "GPU time" in cfg["task_types"]["vgac"]["plan_notes"]
    assert cfg["task_types"]["vgac"]["plan_needs"] == ["unity_project", "skill:vgac-unity-assets"]
    assert cfg["task_types"]["unity-scene"]["plan_notes"] == "mine"
    assert cfg["task_types"]["asset-3d"]["plan_needs"] == ["tool:blender"]
    assert "plan_notes" not in cfg["task_types"]["feature"]
    assert cfg["plan_types"] == {"include": [], "exclude": []}


def test_intake_logs_a_type_not_in_use():
    import json
    plan_file = os.path.join(WORK, "plan.json")
    fake = os.path.join(WORK, "fake_planner.py")
    open(fake, "w").write(f"import sys\nsys.stdin.read()\nprint(open({plan_file!r}, encoding='utf-8').read())\n")
    c = plain.cfg.data
    c["providers"]["fake"] = {"kind": "agent", "cmd": [sys.executable, fake], "plan_cmd": [sys.executable, fake],
                              "prompt_via": "stdin", "local": False, "max_concurrent": 99}
    c["orchestrator"] = {"provider": "fake", "model": "m"}
    plain.cfg.update(c)
    plain.auth_blocked = lambda pname: ""
    with open(plan_file, "w", encoding="utf-8") as f:
        json.dump({"work_items": [
            {"title": "make a blockout", "description": "a cube", "task_type": "asset-3d", "files": ["x.blend"],
             "independent": True, "independent_reason": "alone"},
            {"title": "odd one", "description": "?", "task_type": "no-such-type", "files": ["y.py"],
             "independent": True, "independent_reason": "alone"}]}, f)
    plain._plan("goal")
    rows = plain.store.query("SELECT title, task_type FROM work_items ORDER BY id")
    got = {r["title"]: r["task_type"] for r in rows}
    assert got.get("make a blockout") == "asset-3d", got                  # kept, as before
    assert got.get("odd one") == next(iter(plain.cfg["task_types"])), got   # unknown: the usual fallback
    msgs = [x["message"] for x in plain.state()["events"]]
    assert any("asset-3d" in m and "not in use" in m for m in msgs), msgs[:10]
    assert any("no-such-type" in m for m in msgs), msgs[:10]


def test_no_tests_card_and_accept():
    """With nothing to run tests, a merged item raises the no-tests card; Accept the risk (dashboard, or the phone's
    reply) keeps it away until a check is set, and clearing the checks again brings it back."""
    from aos.telegram import Telegram
    e = engine(make_repo("no_tests_card", {"a.py": "# a\n"}))
    kind = next(iter(e.cfg["task_types"]))
    cards = lambda: [n for n in e.needs_you() if n["kind"] == "no_tests"]
    assert not cards(), "nothing merged yet: no card"
    e.create_item("merged one", "d", kind, ["a.py"], [], 5, "merged")
    assert [a["id"] for a in cards()[0]["acts"]] == ["set", "accept"], cards()
    assert Telegram._buttons(cards()[0]) == [("Accept the risk", "accept the risk")]
    reply = Telegram._act(Telegram.__new__(Telegram), e, {"kind": "no_tests", "item": None}, "accept the risk",
                          "accept the risk")
    assert "Accepted" in reply and not cards(), reply
    c = e.cfg.data
    c["test_command"] = "python -c pass"
    e.cfg.update(c)
    assert not cards(), "a test command is set: no card"
    c["test_command"] = ""
    e.cfg.update(c)
    assert len(cards()) == 1, "the risk is forgotten once the checks change"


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
