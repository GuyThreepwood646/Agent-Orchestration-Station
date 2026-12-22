"""Hot reload: an engine that stops without killing its sessions is replaced by a new one that adopts them.
Also: begin_drain/drained, and paused / deferred consults / killed surviving a restart."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import json
import shutil
import subprocess
import sys
import threading
import time

import psutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "reload_adopt")


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def wait(cond, what, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out: " + what)


def make_repo(name, delay):
    """A temp repo with a configured fake text-mode agent that sleeps `delay` seconds. Returns (repo, engine)."""
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    sh(repo, "git", "init", "-q", "-b", "main")
    for n in ("a", "b"):
        with open(os.path.join(repo, f"{n}.py"), "w") as f:
            f.write(f"# module {n}\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    e = Engine(repo)
    cfg = e.cfg.data
    cfg["providers"]["fake"] = {"kind": "text", "cmd": [sys.executable, os.path.join(HERE, "fake_agent.py"), str(delay)],
                                "prompt_via": "stdin", "local": False, "max_concurrent": 10}
    fake = {"provider": "fake", "model": "fake"}
    cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                               "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
    cfg["review"]["enabled"] = False
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = False
    cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
    e.cfg.update(cfg)
    return repo, e


def running_session(e, iid):
    rows = e.store.query("SELECT * FROM sessions WHERE work_item_id=? AND status='running' AND pid IS NOT NULL", (iid,))
    return rows[0] if rows else None


def main():
    def force(fn, path, _):
        os.chmod(path, 0o700)
        fn(path)
    if os.path.exists(WORK):
        shutil.rmtree(WORK, onexc=force)
    os.makedirs(WORK)

    # 1. A running session is adopted by the next engine and finishes normally.
    repo, a = make_repo("adopt", 5)
    iid = a.create_item("add fa", task_type="t", files=["a.py"])
    wait(lambda: running_session(a, iid), "session running")
    s = running_session(a, iid)
    pid = s["pid"]
    # Its prompt is delivered first (see _spawn); from then on it does not block.
    wait(a.drained, "a merely running session must not block drained()", 30)
    assert s["id"] in a.procs and a.procs[s["id"]].poll() is None
    a.stop(kill_sessions=False)
    assert psutil.pid_exists(pid), "stop(kill_sessions=False) killed the session"
    assert a.store.get("sessions", s["id"])["status"] == "running"
    b = Engine(repo)
    ev = " ".join(x["message"] for x in b.state()["events"][:30])
    assert "taken over" in ev, ev
    assert s["id"] in b.procs
    wait(lambda: b.store.get("work_items", iid)["status"] == "ready", "adopted item ready")
    row = b.store.get("sessions", s["id"])
    assert row["status"] == "done" and row["exit_code"] == 0, dict(row)
    assert "def fa()" in open(os.path.join(row["worktree"], "a.py")).read()
    assert b.drained() and s["id"] not in b.procs
    b.stop(kill_sessions=True)

    # 2. A session whose process ended while no engine ran is finished from its log.
    repo, a = make_repo("dead", 1)
    iid = a.create_item("add fa", task_type="t", files=["a.py"])
    wait(lambda: running_session(a, iid), "session running")
    s = running_session(a, iid)
    a.stop(kill_sessions=False)
    wait(lambda: not psutil.pid_exists(s["pid"]), "session process ended")
    assert a.store.get("sessions", s["id"])["status"] == "running"
    b = Engine(repo)
    wait(lambda: b.store.get("work_items", iid)["status"] == "ready", "item finished from its log")
    row = b.store.get("sessions", s["id"])
    assert row["status"] == "done", dict(row)
    ev = " ".join(x["message"] for x in b.state()["events"][:30])
    assert "finished from its log" in ev, ev
    b.stop(kill_sessions=True)

    # 3. A row whose pid now belongs to another process is not adopted, and that process is left alone.
    repo, a = make_repo("reused", 1)
    a.set_paused(True)
    a.stop()
    iid = a.create_item("add fa", task_type="t", files=["a.py"], status="running")
    log = os.path.join(a.logs, "session-x.log")
    with open(log, "w") as f:
        f.write("$ x\n\n")
    sid = a.store.insert("sessions", role="implementer", work_item_id=iid, provider="fake", model="fake",
                         status="running", pid=os.getpid(), started=time.time() - 86400, log_path=log)
    a.store.update("work_items", iid, session_id=sid)
    b = Engine(repo)
    assert b.store.get("sessions", sid)["status"] == "lost"
    assert b.store.get("work_items", iid)["status"] != "running" and "restarted" in b.store.get("work_items", iid)["notes"], dict(b.store.get("work_items", iid))
    assert sid not in b.procs and psutil.pid_exists(os.getpid())
    b.stop(kill_sessions=True)

    # 3b. A session whose start was slow (started is set before the worktree is prepared) is still adopted, by the
    # process creation time recorded at spawn, and keeps its row values over two reloads in a row.
    repo, a = make_repo("slow", 25)
    try:
        iid = a.create_item("add fa", task_type="t", files=["a.py"])
        wait(lambda: running_session(a, iid), "session running")
        s = running_session(a, iid)
        assert s["proc_created"] and abs(s["proc_created"] - psutil.Process(s["pid"]).create_time()) < 2, dict(s)
        a.store.update("sessions", s["id"], started=time.time() - 400)      # the prep took over six minutes
        a.stop(kill_sessions=False)
        b = Engine(repo)
        assert s["id"] in b.procs and b.store.get("sessions", s["id"])["status"] == "running", "slow start was not adopted"
        b.stop(kill_sessions=False)
        c = Engine(repo)                                                    # adopted again
        assert s["id"] in c.procs and psutil.pid_exists(s["pid"])
        row = c.store.get("sessions", s["id"])
        assert row["proc_created"] == s["proc_created"] and row["pid"] == s["pid"], dict(row)
        wait(lambda: c.store.get("work_items", iid)["status"] == "ready", "twice-adopted item ready", 90)
        c.stop(kill_sessions=True)
    finally:                                      # a failed run must not leave its agent running
        for r in psutil.Process().children(recursive=True):
            if "fake_agent" in " ".join(r.cmdline()):
                r.kill()

    # 3c. Stand-in processes of our own: a reused pid is not adopted or killed; an old row without the column is
    # adopted by its prep time and log; a lost row whose process is proven ours has that process stopped.
    repo, a = make_repo("ident", 1)
    a.set_paused(True)
    a.stop()
    stand = []

    def standin():
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
        stand.append(p)
        return p

    def row(role, pid, **kw):
        iid = a.create_item("add fa", task_type="t", files=["a.py"], status="running")
        log = os.path.join(a.logs, f"session-{len(stand)}-{iid}.log")
        with open(log, "w") as f:
            f.write("$ x\n\n")
        sid = a.store.insert("sessions", role=role, work_item_id=iid, provider="fake", model="fake",
                             status="running", pid=pid, log_path=log, **kw)
        a.store.update("work_items", iid, session_id=sid)
        return sid

    try:
        p1, p2, p3, p4 = standin(), standin(), standin(), standin()
        ct = lambda p: psutil.Process(p.pid).create_time()
        reused = row("implementer", p1.pid, started=time.time(), proc_created=ct(p1) - 500)
        old = row("implementer", p2.pid, started=time.time() - 900,
                  prep=json.dumps({"at": ct(p2) - 3, "ok": True}))
        proven = row("reviewer", p3.pid, started=time.time() - 900, proc_created=ct(p3))
        doubt = row("reviewer", p4.pid, started=time.time(), proc_created=ct(p4) - 500)
        b = Engine(repo)
        assert b.store.get("sessions", reused)["status"] == "lost" and reused not in b.procs
        assert p1.poll() is None, "a reused pid was killed"
        assert old in b.procs and b.store.get("sessions", old)["status"] == "running", "old row not adopted"
        assert abs(b.store.get("sessions", old)["proc_created"] - ct(p2)) < 2, "adoption did not keep the create time"
        assert b.store.get("sessions", proven)["status"] == "lost"
        wait(lambda: p3.poll() is not None, "a proven-ours lost process stopped", 20)
        assert b.store.get("sessions", doubt)["status"] == "lost" and p4.poll() is None, "unproven process was killed"
        b.stop(kill_sessions=False)
        c = Engine(repo)                                                # adopted again, from the kept value
        assert old in c.procs and psutil.pid_exists(p2.pid)
        c.stop(kill_sessions=True)
    finally:
        for p in stand:
            if p.poll() is None:
                p.kill()

    # 4. begin_drain: nothing new starts, paused is untouched, begin_drain is not persisted.
    repo, a = make_repo("drain", 1)
    a.begin_drain()
    assert a._draining and not a.paused and a.drained()
    iid = a.create_item("add fa", task_type="t", files=["a.py"])
    time.sleep(5)
    assert a.store.get("work_items", iid)["status"] == "queued"
    assert not a.store.query("SELECT id FROM sessions")
    try:
        a.run_batch()
        raise AssertionError("run_batch started during a drain")
    except ValueError as ex:
        assert "restarting" in str(ex), ex
    a.stop()
    b = Engine(repo)
    assert not b._draining
    wait(lambda: b.store.get("work_items", iid)["status"] == "ready", "work starts again in the new engine")
    b.stop(kill_sessions=True)

    # 5. drained() is False while a session finish is in flight.
    repo, a = make_repo("finish", 1)
    inside, release = threading.Event(), threading.Event()
    orig = a._finish_session

    def slow(sid, code):
        inside.set()
        release.wait(30)
        return orig(sid, code)
    a._finish_session = slow
    iid = a.create_item("add fa", task_type="t", files=["a.py"])
    assert inside.wait(60), "finish never began"
    a.begin_drain()
    assert not a.drained(), "drained() True during a session finish"
    release.set()
    wait(a.drained, "drained after the finish")
    assert a.store.get("work_items", iid)["status"] == "ready"
    a.stop(kill_sessions=True)

    # 6. paused, a parked consult and a killed id survive a restart.
    repo, a = make_repo("state", 1)
    iid = a.create_item("add fa", task_type="t", files=["a.py"], status="proposed")
    a.set_paused(True)
    root = a.store.get("work_items", iid)
    a._deferred_consults.append((iid, "question", "which one?", root))
    a.consulting.add(iid)
    sid = a.store.insert("sessions", role="orchestrator", provider="fake", model="fake", status="running",
                         started=time.time())
    a.killed.add(sid)
    a._save_state()
    a.stop()
    b = Engine(repo)
    assert b.paused, "paused was forgotten"
    assert [(d[0], d[1], d[2], d[3]["id"]) for d in b._deferred_consults] == [(iid, "question", "which one?", iid)]
    assert iid in b.consulting
    assert sid in b.killed
    b.set_paused(False)
    b.stop()
    d = Engine(repo)
    assert not d.paused
    d.stop(kill_sessions=True)
    print("OK")


if __name__ == "__main__":
    main()
