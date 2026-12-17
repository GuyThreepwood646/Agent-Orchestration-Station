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


if __name__ == "__main__":
    look_command()
    scratch_folder()
    print("OK")
