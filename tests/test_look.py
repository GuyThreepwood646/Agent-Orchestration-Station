"""The look command (aos/look.py) and the per-session scratch folder. Run: python tests/test_look.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import io
import json
import os
import shutil
import subprocess
import sys
import time
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "look")
from PIL import Image  # noqa: E402

from aos import look  # noqa: E402
from aos.engine import Engine  # noqa: E402


def run(*argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = look.main(list(argv))
    return code, buf.getvalue()


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def look_command():
    os.makedirs(WORK, exist_ok=True)
    os.environ["AOS_SCRATCH"] = os.path.join(WORK, "scratch")
    os.environ["AOS_LOOK_LOG"] = os.path.join(WORK, "look.log")
    os.environ["AOS_LOOK_MAX_EDGE"] = "640"
    os.environ["AOS_LOOK_CMD"] = json.dumps([sys.executable, os.path.join(HERE, "fake_vision.py")])
    base, same, moved, small = (os.path.join(WORK, n) for n in ("base.png", "same.png", "moved.png", "small.png"))
    img = Image.new("RGB", (1920, 1080), (20, 20, 40))
    img.save(base)
    img.save(same)
    img.paste((255, 255, 255), (100, 200, 300, 260))        # a 200x60 change
    img.save(moved)
    Image.new("RGB", (800, 600)).save(small)

    code, out = run("diff", same, base)
    assert code == 0 and out.startswith("MATCH"), out
    code, out = run("diff", moved, base)
    assert code == 1 and "1 changed area" in out, out
    assert "x=96..304 y=192..272" in out, out                 # the box snaps to the 16 px grid around the change
    marked = out.split("Marked picture: ")[1].strip()
    assert os.path.isfile(marked) and marked.startswith(os.environ["AOS_SCRATCH"])
    code, out = run("diff", moved, base, "--tolerance", "0.05")
    assert code == 0, out                                     # 0.6% changed is within 5%
    code, out = run("diff", small, base)
    assert code == 1 and "sizes differ" in out, out

    code, out = run("shrink", base)
    assert code == 0 and "640x360" in out and "about 299 tokens" in out, out
    assert look.visual_tokens(1920, 1080) == 69 * 39

    if os.path.exists(os.environ["AOS_LOOK_LOG"]):
        os.remove(os.environ["AOS_LOOK_LOG"])
    code, out = run("check", base, "--check", "the title is visible", "--check", "the button is not covered")
    assert code == 1, out
    assert "1. PASS" in out and "2. FAIL" in out and "Other: none" in out and "1 of 2 passed." in out, out
    code, out = run("check", base, "--check", "the title is visible")
    assert code == 0 and "1 of 1 passed." in out, out
    code, out = run("ask", base, "What is it?")
    assert code == 0 and "red square" in out, out
    log = [json.loads(l) for l in open(os.environ["AOS_LOOK_LOG"], encoding="utf-8")]
    assert len(log) == 3 and log[0]["input_tokens"] == 900 and log[0]["cost_usd"] == 0.0012, log

    code, out = run("check", os.path.join(WORK, "missing.png"), "--check", "x")
    assert code == 2 and "No image" in out, out
    os.environ["AOS_LOOK_CMD"] = json.dumps(["no-such-vision-cli-xyz"])
    code, out = run("ask", base, "?")
    assert code == 2 and "was not found" in out, out
    for k in ("AOS_SCRATCH", "AOS_LOOK_LOG", "AOS_LOOK_MAX_EDGE", "AOS_LOOK_CMD"):
        del os.environ[k]
    print("look command OK")


def look_art_tools():
    """sheet and contrast call no model and write only to the evidence folder; judge scores a rubric."""
    root = os.path.join(WORK, "art")
    shutil.rmtree(root, ignore_errors=True)
    shots, evidence, scratch = (os.path.join(root, n) for n in ("shots", "evidence", "scratch"))
    os.makedirs(shots)
    env = {"AOS_SCRATCH": scratch, "AOS_LOOK_LOG": os.path.join(root, "look.log"),
           "AOS_LOOK_CMD": json.dumps([sys.executable, os.path.join(HERE, "fake_vision.py")])}
    saved = {k: os.environ.pop(k, None) for k in [*env, "AOS_EVIDENCE", "AOS_LOOK_JUDGE_MODEL", "AOS_LOOK_MODEL"]}
    os.environ.update(env)
    try:
        frames = []
        for i in (10, 2, 1):                             # given out of order, numbered in the name
            p = os.path.join(shots, f"f{i}.png")
            Image.new("RGB", (400, 800), (i * 20, 0, 0)).save(p)
            frames.append(p)
        os.environ["AOS_EVIDENCE"] = evidence
        code, out = run("sheet", *frames, "--frames", "--name", "burst", "--width", "100")
        made = os.path.join(evidence, "burst.png")
        assert code == 0 and made in out and "3 tiles" in out, out
        img = Image.open(made).convert("RGB")
        assert [img.getpixel((12 + i * 112 + 50, 130))[0] for i in range(3)] == [20, 40, 200], "frame order"
        assert [look._number(p) for p in frames] == [10, 2, 1]
        many = [frames[0]] * (look.MAX_TILES + 5)
        code, out = run("sheet", *many, "--frames", "--width", "4000", "--cols", "1")
        assert code == 0 and f"{look.MAX_TILES} of {len(many)} frames sampled" in out, out
        assert max(Image.open(os.path.join(evidence, "sheet.png")).size) <= look.MAX_SHEET_EDGE, out
        code, out = run("sheet", *many)
        assert code == 2 and "at most" in out, out       # screens are never dropped in silence
        for bad in ("../out", os.path.join(root, "out"), ".."):
            code, out = run("sheet", frames[0], "--name", bad)
            assert code == 2 and "no folders" in out, (bad, out)
        assert not os.path.exists(os.path.join(root, "out.png"))
        del os.environ["AOS_EVIDENCE"]
        code, out = run("sheet", frames[0])
        assert code == 0 and os.path.isfile(os.path.join(scratch, "sheet.png")), out
        del os.environ["AOS_SCRATCH"]
        code, out = run("sheet", frames[0])
        assert code == 2 and "neither is set" in out, out
        os.environ["AOS_SCRATCH"] = scratch

        shot = os.path.join(shots, "ui.png")
        img = Image.new("RGB", (100, 40), (255, 255, 255))
        img.paste((119, 119, 119), (0, 0, 20, 10))
        img.save(shot)
        code, out = run("contrast", shot, "5,5", "50,20", "0,0,20,10", "40,0,30,30")
        assert code == 0 and out.count("4.47:1") == 2 and "body text (4.5) FAIL" in out, out
        assert "large text and UI (3) PASS" in out, out
        code, out = run("contrast", "#000000", "#FFFFFF")
        assert code == 0 and "21.00:1" in out, out
        code, out = run("contrast", shot, "99,39,5,5", "1,1")
        assert code == 2 and "outside" in out, out
        code, out = run("contrast", shot, "5,5")
        assert code == 2 and "pairs" in out, out
        assert not os.path.exists(env["AOS_LOOK_LOG"]), "sheet and contrast call no model"

        def judged(text, *more):
            path = os.path.join(root, "rubric.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return run("judge", shot, "--rubric", path, *more)

        other = os.path.join(root, "ui.png")             # a reference with the same name as the shot
        img.save(other)
        code, out = judged("pass: 7\nfloor: 5\n- palette: warm\n- focal point\n", "--ref", other, other)
        assert code == 0 and "palette: 8/10 - seen with 2 refs" in out and "VERDICT: PASS (average 8.0" in out, out
        code, out = judged("pass: 5\n- palette\n- weak silhouette\n")
        assert code == 1 and "VERDICT: FAIL" in out, out       # average 5.5, but a row is under the floor
        code, out = judged("pass: 9\n- palette\n")
        assert code == 1 and "VERDICT: FAIL" in out, out
        for row in ("mute row", "huge row"):
            code, out = judged(f"- palette\n- {row}\n")
            assert code == 1 and "VERDICT: UNSURE" in out and f"{row}: UNSURE" in out, out
        code, out = judged("just words\n")
        assert code == 2 and "rows" in out, out
        code, out = run("judge", shot)
        assert code == 0 and "readability: 8/10" in out, out  # the built-in rubric
        os.environ["AOS_LOOK_JUDGE_MODEL"] = "my-judge"
        run("judge", shot)
        run("ask", shot, "What is it?")
        log = [json.loads(l) for l in open(env["AOS_LOOK_LOG"], encoding="utf-8")]
        assert log[0]["kind"] == "judge" and log[0]["model"] == "claude-sonnet-5-5" and log[0]["cost_usd"], log[0]
        assert [r["model"] for r in log[-2:]] == ["my-judge", look.DEFAULT_MODEL], log[-2:]
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    print("look art tools OK")


def scratch_folder():
    root = os.path.join(WORK, "e2e")
    if os.path.exists(root):
        shutil.rmtree(root, onexc=force)
    repo = os.path.join(root, "repo")
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    open(os.path.join(repo, "a.py"), "w").write("# a\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], cwd=repo, check=True)

    e = Engine(repo)
    assert ".aos-scratch/" in open(os.path.join(repo, ".git", "info", "exclude")).read()
    cfg = e.cfg.data
    cfg["providers"]["fake"] = {"kind": "agent", "cmd": [sys.executable, os.path.join(HERE, "fake_scratch_agent.py")],
                                "prompt_via": "stdin", "local": False, "max_concurrent": 2, "hooks": ""}
    fake = {"provider": "fake", "model": "fake"}
    cfg["task_types"] = {"t": {"images": True, "default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                               "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
    cfg["review"]["enabled"] = False
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = False
    cfg["batch"]["auto"] = False
    cfg["vision"]["cmd"] = [sys.executable, os.path.join(HERE, "fake_vision.py")]
    e.cfg.update(cfg)
    iid = e.create_item("scratch use", task_type="t", files=["a.py"])
    end = time.time() + 60
    while e.store.get("work_items", iid)["status"] not in ("ready", "failed") and time.time() < end:
        time.sleep(0.3)
    it = e.store.get("work_items", iid)
    s = e.store.get("sessions", it["session_id"])
    assert it["status"] == "ready", (it["status"], it["notes"], open(s["log_path"]).read()[-2000:])
    time.sleep(1)                                     # the scratch folder closes right after the item settles
    assert not os.path.exists(os.path.join(s["worktree"], ".aos-scratch")), "scratch folder must be deleted"
    kept = os.path.join(repo, ".aos", "evidence", f"item{iid}", "shot.png")
    assert os.path.isfile(kept), "evidence must be kept with the item"
    # The reviewer reads the report and the evidence list: both point where the evidence was kept.
    summary = e.store.get("sessions", s["id"])["summary"]
    assert os.path.dirname(kept) in summary and ".aos-scratch/evidence" not in summary, summary
    assert kept in e._evidence_list(it), e._evidence_list(it)
    committed = subprocess.run(["git", "show", "--stat", "--format=", s["branch"]], cwd=repo, capture_output=True,
                               text=True).stdout
    assert "a.py" in committed and ".aos-scratch" not in committed, committed

    # The look call the session made is recorded against it and its item, and counted everywhere.
    calls = e.store.query("SELECT * FROM look_calls")
    assert len(calls) == 1 and calls[0]["session_id"] == s["id"] and calls[0]["work_item_id"] == iid, calls
    assert calls[0]["kind"] == "check" and calls[0]["tok_in"] == 900 and calls[0]["cost_usd"] == 0.0012, calls
    assert e.ingest_look_calls() == 0                          # each log line is read once
    st = e.state()
    si = next(x for x in st["sessions"] if x["id"] == s["id"])
    ii = next(x for x in st["items"] if x["id"] == iid)
    assert si["look_n"] == 1 and si["look_tokens"] == 940 and si["look_cost"] == 0.0012, si
    assert ii["look_n"] == 1 and ii["tokens"] >= 940 and ii["cost"] >= 0.0012, ii
    assert any(r["kind"] == "look (vision)" and r["sessions"] == 1 for r in st["token_use"]), st["token_use"]
    m = e.metrics(hours=2)
    vk = next(k for k in m["kinds"] if k["kind"] == "Look (vision)")
    assert vk["group"] == "Vision" and vk["sessions"] == 1 and vk["tokens"] == 940, vk
    assert "Vision" in m["groups"] and m["totals"]["look_calls"] == 1
    assert sum(b["cost"].get("Vision", 0) for b in m["buckets"]) == 0.0012
    assert e._spent([iid])[0] >= 940
    rep = e.reports()
    assert next(r for r in rep["summary"] if r["task_type"] == "t")["cost"] >= 0.0012
    e.stop()
    print("scratch folder OK")


def look_diff_out():
    """diff --out writes only where sheet writes: the evidence folder, else the scratch folder."""
    root = os.path.join(WORK, "out")
    shutil.rmtree(root, ignore_errors=True)
    evidence, sibling, scratch = (os.path.join(root, n) for n in ("evidence", "evidence2", "scratch"))
    for d in (os.path.join(evidence, "sub"), sibling, scratch):
        os.makedirs(d)
    a, b = os.path.join(root, "a.png"), os.path.join(root, "b.png")
    Image.new("RGB", (64, 64), (0, 0, 0)).save(a)
    Image.new("RGB", (64, 64), (255, 255, 255)).save(b)
    saved = {k: os.environ.pop(k, None) for k in ("AOS_EVIDENCE", "AOS_SCRATCH")}
    try:
        os.environ["AOS_EVIDENCE"] = evidence
        code, out = run("diff", a, b, "--out", os.path.join(evidence, "sub", "d.png"))
        assert code == 1 and os.path.isfile(os.path.join(evidence, "sub", "d.png")) and "Marked picture" in out, out
        for bad in (os.path.join(evidence, "..", "escape.png"), os.path.join(sibling, "d.png"),   # a prefix is not inside
                    evidence, os.path.join(WORK, "outside.png")):
            code, out = run("diff", a, b, "--out", bad)
            assert code == 2 and "diff --out writes only inside" in out, (bad, out)
        assert not os.path.exists(os.path.join(root, "escape.png")) and not os.path.exists(os.path.join(WORK, "outside.png"))
        link = os.path.join(evidence, "link")
        try:
            os.symlink(sibling, link, target_is_directory=True)
        except OSError:
            print("  (no symlinks here: the link case was not run)")
        else:
            code, out = run("diff", a, b, "--out", os.path.join(link, "d.png"))
            assert code == 2 and not os.path.exists(os.path.join(sibling, "d.png")), (code, out)
        del os.environ["AOS_EVIDENCE"]
        os.environ["AOS_SCRATCH"] = scratch              # no evidence folder: the scratch folder is the one
        code, out = run("diff", a, b, "--out", os.path.join(scratch, "d.png"))
        assert code == 1 and os.path.isfile(os.path.join(scratch, "d.png")), out
        code, out = run("diff", a, b, "--out", os.path.join(evidence, "sub", "e.png"))
        assert code == 2 and not os.path.exists(os.path.join(evidence, "sub", "e.png")), out
        del os.environ["AOS_SCRATCH"]                    # neither set (look used by hand): any path, as before
        code, out = run("diff", a, b, "--out", os.path.join(root, "free.png"))
        assert code == 1 and os.path.isfile(os.path.join(root, "free.png")), out
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    print("look diff out OK")


def look_colors():
    """colors lists every colour literal with where it is, marks token colours, caps its rows, and reads only."""
    root = os.path.join(WORK, "colors")
    shutil.rmtree(root, ignore_errors=True)
    src, tokens = os.path.join(root, "src"), os.path.join(root, "tokens.json")
    os.makedirs(src)
    with open(os.path.join(src, "ui.cs"), "w", encoding="utf-8") as f:
        f.write('var a = "#FF8800";\nvar b = "#ff8800";\nvar c = new Color(1, 0.5, 0);\n')
    with open(tokens, "w", encoding="utf-8") as f:
        f.write('{"primary": "#FF8800"}\n')
    with open(os.path.join(src, "many.cs"), "w", encoding="utf-8") as f:
        f.write("\n".join(f"#{i:06X}" for i in range(1, 51)) + "\n")
    before = sorted(os.path.join(d, n) for d, _, names in os.walk(root) for n in names)
    env_before = {k: os.environ.get(k) for k in ("AOS_LOOK_CMD", "AOS_LOOK_LOG")}
    os.environ["AOS_LOOK_CMD"] = json.dumps(["no-such-vision-cli-xyz"])   # no model may be reached
    os.environ["AOS_LOOK_LOG"] = os.path.join(root, "look.log")
    try:
        code, out = run("colors", os.path.join(src, "ui.cs"), "--tokens", tokens)
        assert code == 0 and "2 distinct colours, 3 occurrences in 1 files." in out, out
        assert "| #FF8800 | 2 | 1 | hex | yes |  | " in out and "ui.cs:1, " in out, out
        assert "| #FF8000 | 1 | 1 | Color | no | #FF8800 (" in out and "ui.cs:3" in out, out
        assert "primary" not in out, "the token file is not counted as source"
        code, out = run("colors", src, "--max-rows", "5")
        rows = [l for l in out.splitlines() if l.startswith("| #")]
        assert code == 0 and len(rows) == 5 and "... 47 more colours (" in out, out   # 50 + 2 colours, 5 listed
        code, out = run("colors", src)
        assert len([l for l in out.splitlines() if l.startswith("| #")]) == 40 and "12 more colours" in out, out
        code, out = run("colors", os.path.join(root, "nope"))
        assert code == 2 and "No file or folder" in out, out
        code, out = run("colors", src, "--max-rows", "0")
        assert code == 2 and "at least 1" in out, out
        assert not os.path.exists(os.path.join(root, "look.log")), "colors calls no model"
    finally:
        for k, v in env_before.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    after = sorted(os.path.join(d, n) for d, _, names in os.walk(root) for n in names)
    assert before == after, "colors writes nothing"
    # A file on another drive has no relative path (Windows raises ValueError): its absolute path is shown.
    real_relpath = os.path.relpath

    def other_drive(*_a, **_k):
        raise ValueError("path is on mount 'D:', start on mount 'F:'")
    os.path.relpath = other_drive
    try:
        code, out = run("colors", os.path.join(src, "ui.cs"))
    finally:
        os.path.relpath = real_relpath
    assert code == 0 and f"| {os.path.abspath(os.path.join(src, 'ui.cs'))}:1" in out, out
    print("look colors OK")


if __name__ == "__main__":
    look_command()
    look_art_tools()
    scratch_folder()
    look_diff_out()
    look_colors()
    print("OK")
