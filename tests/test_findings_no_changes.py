"""Open findings from items that ended with no changes: the FINDING: and IDEA: lines in the implementer's
report of a no_changes item (ALREADY DONE: and no file changed) reach open_findings the way a merged item's
do, read from the latest implementer session's summary. A no_changes item never gives a REPORT entry.
Run: python tests/test_findings_no_changes.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "findings-no-changes")

from aos.engine import Engine  # noqa: E402


def make_repo(name):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    with open(os.path.join(repo, "a.txt"), "w", encoding="utf-8") as fh:
        fh.write("x\n")
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True)
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


ENGINES = []


def engine(repo):
    e = Engine(repo)
    ENGINES.append(e)
    e.set_paused(True)
    e.stop()
    if not e.cfg.trusted:
        e.trust(e.cfg.trust_info["sha"])
    e.tools.exe = lambda name: None if name == "blender" else "unity.exe"
    return e


def no_change_item(e, title, task_type, summary):
    """An item that ended no_changes, with its implementer's summary kept in the sessions table."""
    item = e.create_item(title, "", task_type, files=["a"], status="queued")
    e.store.update("work_items", item, status="no_changes", review="ALREADY DONE: nothing to change.")
    if summary is not None:
        e.store.insert("sessions", role="implementer", work_item_id=item, provider="claude", model="x",
                       status="done", summary=summary)
    return item


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def fresh(name):
    folder = os.path.join(WORK, name)
    if os.path.exists(folder):
        shutil.rmtree(folder, onerror=force)   # git objects are read-only on Windows
    return engine(make_repo(name))


def test_tagged_lines_of_a_no_changes_item_are_open():
    e = fresh("open")
    n = no_change_item(e, "Add the shop", "feature",
                       "ALREADY DONE: the shop exists.\nFINDING: the shop terminal does not open (ShopTerminal)\n"
                       "IDEA: louder pickup sound")
    quiet = no_change_item(e, "Add the craft menu", "feature", "ALREADY DONE: nothing to change.")
    scene = no_change_item(e, "Scene check", "scene-check", None)
    got = {f["id"]: (f["kind"], f["item"]) for f in e.open_findings()}
    assert got == {f"{n}.1": ("FINDING", n), f"{n}.2": ("IDEA", n)}, got
    assert all(f["kind"] != "REPORT" for f in e.open_findings()), got
    assert not [k for k in got if k.split(".")[0] in (str(quiet), str(scene))], got
    sec = e.findings_section()
    assert f"#{n}.1 FINDING: the shop terminal" in sec, sec


def test_dismissed_and_named_no_changes_findings_are_not_returned():
    e = fresh("dismissed")
    dismissed = no_change_item(e, "Old idea", "feature", "IDEA: a sound for the door")
    named = no_change_item(e, "Shop terminal", "feature", "FINDING: the terminal does not open")
    kept = no_change_item(e, "Shop sign", "feature", "IDEA: a bigger sign")
    e.create_item(f"Wire the terminal (#{named}.1)", "", "feature", files=["b"], status="queued")
    assert e.dismiss_findings([{"id": f"#{dismissed}", "why": "not now"}]) == 1
    ids = {f["id"] for f in e.open_findings()}
    assert ids == {f"{kept}.1"}, ids


def test_many_no_changes_items_do_not_crowd_out_a_merged_finding():
    e = fresh("crowd")
    old = e.create_item("Old shop", "", "feature", files=["a"], status="queued")
    e.store.update("work_items", old, status="merged")
    e.store.insert("sessions", role="implementer", work_item_id=old, provider="claude", model="x",
                   status="done", summary="FINDING: the old shop leaks (Shop)")
    for i in range(450):                      # newer than the merged item: more than any one window holds
        n = e.store.insert("work_items", title=f"quiet {i}", description="", task_type="feature",
                           status="no_changes", files="[]", created=time.time(), updated=time.time(), review="ALREADY DONE: nothing to change.")
        e.store.insert("sessions", role="implementer", work_item_id=n, provider="claude", model="x",
                       status="done", summary="ALREADY DONE: nothing to change.")
    ids = {f["id"] for f in e.open_findings()}
    assert f"{old}.1" in ids, sorted(ids)[:5]


if __name__ == "__main__":
    failed = []
    try:
        for name in sorted(n for n in dir() if n.startswith("test_")):
            try:
                globals()[name]()
                print("ok", name)
            except Exception as e:
                failed.append(name)
                print("FAIL", name, repr(e)[:300])
    finally:
        for eng in ENGINES:                         # release state.db so the folder can go
            try:
                eng.store.db.close()
            except Exception:
                pass
        shutil.rmtree(WORK, onexc=lambda fn, path, _: (os.chmod(path, 0o700), fn(path)))   # git objects: read-only
    if failed:
        sys.exit(f"{len(failed)} failed: {', '.join(failed)}")
