"""Current look: which pictures become screens, their history, and AOS's own pictures of a web app from the merged
code. A fake dev server runs; the browser is a stand-in, so no Playwright is needed."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from PIL import Image  # noqa: E402

from aos import config, screens  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "screens")
os.environ["FAKE_DEV_PIDS"] = os.path.join(WORK, "pids.jsonl")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def git(cwd, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def pic(path, colour, at):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", (640, 400), colour).save(path)
    os.utime(path, (at, at))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
git(repo, "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").close()
git(repo, "add", "-A")
git(repo, "commit", "-qm", "init")
e = Engine(repo)
e.paused = True
first = git(repo, "rev-parse", "main")
now = time.time()


def check(kind, status, files, ago):
    """A finished session of a report type that saved these pictures."""
    iid = e.create_item(kind, task_type=kind, status="proposed")
    for n, colour in files.items():
        pic(os.path.join(e.evidence_dir, f"item{iid}", n), colour, now - ago)
    sid = e.store.insert("sessions", status="done", started=now - ago - 30, ended=now - ago + 5, work_item_id=iid,
                         role="implementer", provider="x", model="x", base_commit=git(repo, "rev-parse", "main"))
    e.store.update("work_items", iid, status=status, session_id=sid)
    return sid


assert config.tidy_routes(["/", " /a ", "/a", "//evil.com", "http://x", "a", 3, "/\\evil.com"]) == ["/", "/a"]
e.cfg.data["task_types"].setdefault("playtest", dict(config.DEFAULTS["task_types"]["playtest"]))

# Play checks: named pictures become screens; working pictures and unfinished or unmerged work do not.
check("playtest", "reported", {"HUD.png": "red", "j6-build-sheet.png": "red", "base.png": "blue"}, 300)
check("feature", "merged", {"mock.png": "red"}, 290)
check("playtest", "failed", {"broken.png": "red"}, 280)
e._backfill_screens()                                    # evidence from before AOS kept screens
v = {s["name"]: s for s in e.screens_view()["screens"]}
assert set(v) == {"HUD", "base"} and v["HUD"]["since"] == 0, v

# A later check of the same screen is the newest; the same picture again adds no history.
git(repo, "commit", "-q", "--allow-empty", "-m", "two")
e._keep_check_screens(check("playtest", "reported", {"hud.png": "green", "base.png": "blue"}, 100))
v = {s["name"]: s for s in e.screens_view()["screens"]}
assert len(v["HUD"]["shots"]) == 2 and v["HUD"]["since"] == 0 and v["HUD"]["shots"][1]["commit"] == first, v
assert len(v["base"]["shots"]) == 1 and v["base"]["since"] == 0, "seen again at the newer commit"
git(repo, "commit", "-q", "--allow-empty", "-m", "three")
assert e.screens_view()["screens"][0]["since"] == 1
assert e.screen_data(v["HUD"]["shots"][0]["id"])[1] == "image/jpeg" and e.screen_data("../screens") is None
e.screens_act("hide", "HUD")
again = screens.Screens(e.screens.folder)                # as after a restart
assert again.data["screens"]["hud"]["hidden"] and len(again.data["screens"]) == 2

# History and the number of screens stay within their limits, and dropped files go.
p = os.path.join(WORK, "p.png")
for i in range(screens.HISTORY + 3):
    pic(p, (i * 9, 0, 0), now)
    e.screens.add("many", p, now + i, first, "t")
assert len(e.screens.data["screens"]["many"]["shots"]) == screens.HISTORY
kept = sum(len(s["shots"]) for s in e.screens.data["screens"].values())
assert len([f for f in os.listdir(e.screens.folder) if f.endswith(".jpg")]) == kept

# A web app: the pages are pictured from the merged code, one failure is named, and everything is stopped after.
assert not e.capture_screens_soon(), "nothing configured"
cfg = e.cfg.data
cfg["dev_server"] = {"command": f'"{sys.executable}" "{os.path.join(HERE, "fake_devserver.py")}" --port {{port}}',
                     "start_timeout_s": 20, "screens": ["/", "/bad"]}
cfg["worktree_setup"]["ports"] = {"enabled": True, "start": 47710, "per_worktree": 1}
cfg["tools"]["playwright"]["browsers_path"] = os.path.join(WORK, "browsers")
e.cfg.update(cfg)
seen = []


def shoot(url, cwd, env):
    seen.append((url, 0 in e.dev_servers, git(os.path.join(e.cfg.worktree_root, "_integration"), "rev-parse", "HEAD")))
    if url.endswith("/bad"):
        return "browse: it broke"
    out = os.path.join(cwd, "screen.png")
    pic(out, "purple", time.time())
    return f"Saved {out} (12 bytes)\n"


e._shoot = shoot
e.screens_act("capture")
end = time.time() + 60
while e.screens_busy and time.time() < end:
    time.sleep(0.2)
view = e.screens_view()
home = next((s for s in view["screens"] if s["name"] == "/"), None)
assert home and home["since"] == 0 and home["shots"][0]["source"] == "AOS", view
assert "/bad: browse: it broke" in view["error"], view["error"]
assert [u.split("/", 3)[3] for u, _, _ in seen] == ["", "bad"] and all(up for _, up, _ in seen), seen
assert {h for _, _, h in seen} == {git(repo, "rev-parse", "main")}
assert not e.dev_servers and not e.batch_lock.locked()
assert not [d for d in os.listdir(e.screens.folder) if d.startswith("tmp-")]

# A batch that lands pictures the pages by itself, at the commit it landed.
git(repo, "checkout", "-q", "-b", "work")
open(os.path.join(repo, "new.txt"), "w").close()
git(repo, "add", "-A")
git(repo, "commit", "-qm", "work")
git(repo, "checkout", "-q", "main")
sid = e.store.insert("sessions", role="implementer", provider="x", model="x", status="done", branch="work", started=now)
iid = e.store.insert("work_items", title="work", task_type="feature", status="merging", files=["new.txt"], depends_on=[],
                     created=now, updated=now, ready_at=now, session_id=sid)
bid = e.store.insert("batches", status="running", items=[iid], started=now)
seen.clear()
e.batch_lock.acquire()
e._batch(bid, [e.store.get("work_items", iid)])
assert e.store.get("work_items", iid)["status"] == "merged", e.store.get("work_items", iid)["notes"]
while e.screens_busy and time.time() < end + 60:
    time.sleep(0.2)
assert len(seen) == 2 and {h for _, _, h in seen} == {git(repo, "rev-parse", "main")}, seen
print("OK")
sys.stdout.flush()
os._exit(0)
