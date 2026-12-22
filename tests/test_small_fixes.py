"""Unity's solution file is put back, a waiting note is written only when its reason changes, a small change
skips review only when that is safe, and captures survive the session's scratch folder.
Run: python tests/test_small_fixes.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import config, engine  # noqa: E402
from aos.engine import Engine, glob_match  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "small_fixes")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


def write(root, path, text="x\n", mode="w"):
    full = os.path.join(root, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, mode) as f:
        f.write(text)


def make(name, saved=None):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    write(repo, "a.py", "# a\n")
    write(repo, "game.slnx", "base\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    if saved:
        write(repo, ".aos/config.json", json.dumps(saved))
    before = set(threading.enumerate())
    e = Engine(repo)
    e.stop()
    for th in set(threading.enumerate()) - before:
        if getattr(th, "_target", None) == e._loop:
            th.join(60)
    e.stopped = False
    return e, repo


def item(e, files=(), task_type="trivial", **kw):
    now = time.time()
    i = e.store.insert("work_items", title="an item", task_type=task_type, status="queued", files=list(files),
                       depends_on=[], created=now, updated=now, priority=1, **kw)
    return e.store.get("work_items", i)


def worktree(e, repo, name):
    wt = os.path.join(e.cfg.worktree_root, name)
    git(repo, "worktree", "add", "-q", "-b", f"agent/{name}", wt, "main")
    return wt, {"id": 1, "base_commit": git(repo, "rev-parse", "main").strip(), "worktree": wt}


def test_a_the_unity_solution_file_is_put_back():
    for path in ("x.slnx", "_lane-unity-editor.slnx", "deep/er/x.slnx"):
        assert glob_match(path, "**/*.slnx"), path
    e, repo = make("slnx")
    cfg = e.cfg.data

    def run(name, files):
        wt, s = worktree(e, repo, name)
        write(wt, "game.slnx", "rewritten\n")
        write(wt, "sub/_lane-x.slnx")
        write(wt, "Assets/Addressables/group.asset")
        return sorted(e._restore_for(item(e, files), wt, s, "")), wt

    cfg["packs"] = ["software"]
    assert run("off", ["a.py"])[0] == [], "only while the Unity pack is on"
    cfg["packs"] = ["software", "game-unity"]
    done, wt = run("on", ["a.py"])
    assert done == ["game.slnx", "sub/_lane-x.slnx"], done
    assert open(os.path.join(wt, "game.slnx")).read() == "base\n" and not os.path.exists(os.path.join(wt, "sub", "_lane-x.slnx"))
    assert open(os.path.join(repo, "game.slnx")).read() == "base\n"
    assert run("claimed", ["game.slnx"])[0] == ["sub/_lane-x.slnx"], "a claimed file keeps its change"
    assert run("noclaim", [])[0] == ["game.slnx", "sub/_lane-x.slnx"]
    cfg["guard"]["revert_generated"] = cfg["guard"]["revert_generated"] + ["!**/*.slnx"]
    assert run("turnedoff", ["a.py"])[0] == [], "the setting turns it off"
    cfg["guard"]["revert_generated"] = [".vscode/settings.json"]
    # An edit to it while the session runs is not flagged as out of its claim.
    wt, _ = worktree(e, repo, "scan")
    write(wt, "game.slnx", "rewritten\n")
    it = item(e, ["a.py"])
    sid = e.store.insert("sessions", role="implementer", work_item_id=it["id"], provider="p", model="m",
                         status="running", worktree=wt, started=time.time(), violations=[], touched=[])
    e.scan_touches()
    assert e.store.get("sessions", sid)["violations"] == [], e.store.get("sessions", sid)["violations"]


def test_b_the_waiting_note_is_written_only_for_a_new_reason():
    e, repo = make("waiting")
    c = e.cfg.data
    c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.1, "ram_gb": 0.1, "vram_gb": 0,
                             "tiers": {k: {"provider": "claude", "model": "m"} for k in ("cheap", "mid", "top")}}}
    e._why_waiting = lambda *a: ""
    e.live_sessions = lambda: [{"role": "implementer", "provider": "x", "res_cpu": 0, "res_ram": 0, "res_vram": 0, "gpu_index": None}]
    pct = [97.0]
    e.hw.snapshot = lambda: {"cpu_pct": pct[0], "cpu_count": 64, "ram_total_gb": 64, "ram_avail_gb": 32, "gpus": []}
    i = item(e, ["a.py"], "t")["id"]
    e.schedule()
    first = e.store.get("work_items", i)
    assert first["notes"] == "Waiting: CPU busy", first["notes"]
    time.sleep(0.05)
    pct[0] = 99.0
    e.schedule()
    assert e.store.get("work_items", i)["updated"] == first["updated"], "a new percentage is not a new reason"
    e._why_waiting = lambda *a: "#1 is not done"
    e.schedule()
    after = e.store.get("work_items", i)
    assert after["notes"] == "Waiting: #1 is not done" and after["updated"] > first["updated"]


def test_c_review_is_skipped_only_when_that_is_safe():
    e, repo = make("skip")

    def why(name, files, changes, claim=("a.py",)):
        wt, s = worktree(e, repo, name)
        for path, data in changes.items():
            write(wt, path, data, "wb" if isinstance(data, bytes) else "w")
        git(wt, "add", "-A")
        git(wt, "commit", "-qm", "w")
        return e._review_skip(item(e, files), wt, s, None, [])

    assert why("small", ["a.py"], {"a.py": "# b\n"}), "a small claimed text change skips review"
    assert not why("noclaim", [], {"a.py": "# b\n"})
    assert not why("binary", ["a.py", "p.png"], {"p.png": b"\x89PNG\x00\x01"})
    assert not why("test", ["tests/test_a.py"], {"tests/test_a.py": "# t\n"})
    assert not why("lfs", [".gitattributes", "m.fbx"], {".gitattributes": "*.fbx filter=lfs diff=lfs merge=lfs -text\n", "m.fbx": "p\n"})
    # Local Mode commits nothing: the files are compared with the snapshot.
    e.cfg.data["local_mode"] = True
    wt = os.path.join(e.cfg.worktree_root, "local")
    git(repo, "worktree", "add", "-q", "--detach", wt, "main")
    write(wt, "a.py", "# c\n" * 100)
    s = {"base_commit": git(repo, "rev-parse", "main").strip()}
    assert not e._review_skip(item(e, ["a.py"]), wt, s, None, []), "100 lines are not a small change"
    write(wt, "a.py", "# c\n")
    assert e._review_skip(item(e, ["a.py"]), wt, s, None, []), "one line is"


def test_d_captures_outlive_the_scratch_folder():
    e, repo = make("captures")
    wt, _ = worktree(e, repo, "cap")
    scratch = os.path.join(wt, ".aos-scratch")
    write(scratch, "evidence/shot.png", "evidence")
    write(scratch, "shot.png", "loose")
    write(scratch, "menu.PNG", "loose")
    write(scratch, "notes.log")
    write(scratch, "tmp/t.png")
    write(scratch, "huge.png", "h" * 50)
    it = item(e, ["a.py"])
    sid = e.store.insert("sessions", role="report", work_item_id=it["id"], provider="p", model="m", status="done",
                         worktree=wt, started=time.time())
    keep, engine.KEEP_IMAGE_BYTES = engine.KEEP_IMAGE_BYTES, 20
    try:
        text = e._close_scratch(sid, "see .aos-scratch/menu.PNG and " + os.path.join(scratch, "shot.png"))
    finally:
        engine.KEEP_IMAGE_BYTES = keep
    dest = os.path.join(e.evidence_dir, f"item{it['id']}")
    assert sorted(os.listdir(dest)) == ["menu.PNG", "scratch-shot.png", "shot.png"], os.listdir(dest)
    assert open(os.path.join(dest, "shot.png")).read() == "evidence"
    assert os.path.join(dest, "menu.PNG") in text and os.path.join(dest, "scratch-shot.png") in text, text
    assert not os.path.exists(scratch)


def test_e_play_briefs_point_at_the_evidence_folder():
    assert "AOS_SCRATCH" not in config.PLAY_BRIEF + config.GAME_PLAN_NOTES and "AOS_EVIDENCE" in config.PLAY_BRIEF
    old = config.PLAY_BRIEF_V21 + config.PLAYTEST_BRIEF
    mine = config.PLAY_BRIEF_V21 + config.SCENE_CHECK_BRIEF + "My own line.\n"
    tts = {"playtest": dict(config.DEFAULTS["task_types"]["playtest"], brief=old),
           "scene-check": dict(config.DEFAULTS["task_types"]["scene-check"], brief=mine)}
    e, repo = make("migrate", {"task_types_version": 21, "skills_seeded": True, "task_types": tts})
    got = e.cfg["task_types"]
    assert got["playtest"]["brief"] == config.PLAY_BRIEF + config.PLAYTEST_BRIEF_KIT
    assert got["scene-check"]["brief"] == mine, "an edited brief is left alone"
    assert e.cfg.data["task_types_version"] == config.DEFAULTS["task_types_version"]


if __name__ == "__main__":
    for name, fn in [(n, f) for n, f in globals().items() if n.startswith("test_")
                     and n.startswith(os.environ.get("SF_ONLY", ""))]:
        fn()
        print("OK", name)
    sys.stdout.flush()
    os._exit(0)
