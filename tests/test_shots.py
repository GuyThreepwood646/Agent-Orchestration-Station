"""The pictures sessions keep, shown on the dashboard: matching them to log steps, reused names, finding them
by id while they move, and that none reaches a brief."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from PIL import Image  # noqa: E402

from aos import browse, shots  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "shots")


def _writable(fn, path, _):                    # git's object files are read-only on Windows
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onerror=_writable)
os.makedirs(WORK)


def pic(path, colour, at):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", (800, 600), colour).save(path)
    os.utime(path, (at, at))


def tool(inp="", out=""):
    return {"kind": "tool", "input": inp, "output": out}


def names(step):
    return [(s["name"], s["older"]) for s in step.get("shots", [])]


def matching():
    d, now = os.path.join(WORK, "match"), time.time()
    pic(os.path.join(d, "home.png"), "red", now - 30)
    browse.keep_older(os.path.join(d, "home.png"))
    pic(os.path.join(d, "home.png"), "blue", now - 20)
    pic(os.path.join(d, "unity.png"), "green", now - 10)
    pic(os.path.join(d, "alone.png"), "white", now)
    save = tool("python browse.py shot / --name home", "Saved F:\\w\\evidence\\home.png (12 bytes)")
    look = tool("python look.py check F:\\w\\evidence\\home.png --check x", "1. PASS")
    steps = [dict(save), dict(look), dict(save), dict(look), tool("ls", "home.png\nunity.png"), tool("ls", "unity.png"),
             tool("cat myhome.png")]
    rest = shots.attach(steps, shots.scan(d))
    assert [names(s) for s in steps] == [[("home.png", True)]] * 2 + [[("home.png", False)]] * 2 + \
        [[("unity.png", False)], [], []], [names(s) for s in steps]
    assert [s["name"] for s in rest] == ["alone.png"] and "path" not in rest[0], rest
    cut = [dict(save), dict(look)]                      # the start of a long log is missing
    shots.attach(cut, shots.scan(d))
    assert [names(s) for s in cut] == [[("home.png", False)]] * 2, cut


def engine_side():
    repo = os.path.join(WORK, "repo")
    os.makedirs(repo)
    open(os.path.join(repo, "a.py"), "w").close()
    for c in (["init", "-q", "-b", "main"], ["add", "-A"],
              ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"]):
        subprocess.run(["git", *c], cwd=repo, check=True)
    e = Engine(repo)
    e.paused = True
    iid = e.create_item("shots", task_type=next(iter(e.cfg["task_types"])), files=["a.py"], status="proposed")
    wt, now = os.path.join(WORK, "wt"), time.time()
    ev = os.path.join(wt, ".aos-scratch", "evidence")
    pic(os.path.join(ev, "home.png"), "red", now - 5)
    row = dict(work_item_id=iid, role="implementer", provider="x", model="x", worktree=wt)
    sid = e.store.insert("sessions", status="running", started=now - 60, **row)
    e.store.update("work_items", iid, session_id=sid)
    live = e.session_shots(e.store.get("sessions", sid))
    assert [s["name"] for s in live] == ["home.png"], live
    # An earlier session of the item kept a picture of the same name: both stay, under their own ids.
    kept = os.path.join(e.evidence_dir, f"item{iid}", "home.png")
    pic(kept, "blue", now - 500)
    e.store.update("sessions", sid, status="done", ended=now)
    e._close_scratch(sid)
    s = e.store.get("sessions", sid)
    assert [x["id"] for x in e.session_shots(s)] == [live[0]["id"]], "same picture, same id, after the move"
    g = e.item_shots(iid)["attempts"]
    assert [(x["name"], x["older"]) for x in g[0]["shots"]] == [("home.png", False), ("home.png", True)], g
    data, ctype = e.shot_data(iid, live[0]["id"])
    assert ctype == "image/png" and data == open(kept, "rb").read()
    small, ctype = e.shot_data(iid, live[0]["id"], thumb=True)
    assert ctype == "image/jpeg" and small[:2] == b"\xff\xd8"
    for bad in ("", "../../state.db", kept):
        assert e.shot_data(iid, bad) is None, bad
    assert "older" not in e._evidence_list(e.store.get("work_items", iid)), "earlier versions stay out of briefs"
    st = next(i for i in e.state()["items"] if i["id"] == iid)
    assert st["shots_n"] == 2, st["shots_n"]
    # The finished session's worktree now belongs to another item: its pictures are not this item's.
    pic(os.path.join(ev, "other.png"), "green", now)
    assert len(e._item_shots(iid)) == 2
    return e


matching()
engine_side()
print("OK")
sys.stdout.flush()
os._exit(0)
