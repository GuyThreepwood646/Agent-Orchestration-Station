"""Signed-out providers: each CLI's sign-out message is recognised, a session that hits one is stopped
at once and its item waits (no attempt counted), Needs you asks for a sign-in, and the work carries on
in the same worktree once the CLI's status check passes."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import providers  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "signin")


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def wait(engine, cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.5)
    raise AssertionError("timed out; events:\n" + "\n".join(e["message"] for e in engine.state()["events"][:20]))


def check_patterns():
    claude, agy, codex = ({"cmd": [c]} for c in ("claude", "agy.exe", "codex"))
    # What each CLI printed when signed out (captured from the real CLIs, trimmed).
    assert providers.signed_out(claude, '{"duration_api_ms":0,"is_error":true,"num_turns":1,"subtype":"success",'
                                        '"result":"Not logged in · Please run /login","type":"result"}')
    assert providers.signed_out(claude, '{"type":"result","subtype":"success","is_error":true,'
                                        '"result":"OAuth token has expired. Please run /login"}')
    assert providers.signed_out(agy, "$ agy -p=x\n\nAuthentication required. Please visit the URL to log in:\n  https://")
    assert providers.signed_out(codex, '{"type":"error","message":"Reconnecting... 2/5 (unexpected status 401 '
                                       'Unauthorized: Missing bearer or basic authentication in header"}')
    assert providers.signed_out(codex, "Not logged in")
    # Not a sign-out: a finished result, an agent quoting the words, a tool's 401, another CLI.
    assert not providers.signed_out(claude, '{"type":"result","is_error":false,"result":"Fixed the Not logged in banner"}')
    assert not providers.signed_out(agy, '{"event":"say","text":"Authentication required. Please visit the URL"}')
    assert not providers.signed_out(codex, '{"type":"item.completed","item":{"aggregated_output":"HTTP 401 Unauthorized"}}')
    assert not providers.signed_out({"cmd": ["ollama"]}, "Authentication required. Please visit the URL")
    # A provider's own "auth" entry wins; an empty one turns the check off.
    assert providers.signed_out({"cmd": ["x"], "auth": {"signed_out": [r"^LOGIN NEEDED"]}}, "LOGIN NEEDED now")
    assert not providers.signed_out({"cmd": ["claude"], "auth": {}}, '{"type":"result","is_error":true,'
                                                                       '"result":"Not logged in"}')


# The lines the CLIs printed for a usage limit (shortened).
LIMIT_LOG = ('{"type":"rate_limit_event","rate_limit_info":{"status":"rejected","resetsAt":4000000000}}\n'
             '{"type":"result","is_error":true,"terminal_reason":"api_error","api_error_status":429,'
             '"api_error":"usage_limit_reached","result":"You\'ve hit your 5-hour limit"}\n')
AGY_LOG = ('AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): Individual quota reached. Resets in '
           '36h20m27s.","status":"RESOURCE_EXHAUSTED","error_code":429}\n'
           '{"event":"result","result":{"status":"ERROR","response":""}}\n')


def check_faults(e):
    claude = {"cmd": ["claude", "--output-format", "stream-json"]}
    assert providers.fault(claude, LIMIT_LOG)["until"] == 4000000000
    assert abs(providers.fault(claude, AGY_LOG)["until"] - time.time() - 130827) < 60
    quoted = json.dumps({"type": "result", "is_error": False, "result": LIMIT_LOG + AGY_LOG})
    assert not providers.fault(claude, quoted), "a report that quotes a limit line is not a fault"
    ssl = ('{"type":"result","is_error":true,"terminal_reason":"api_error","api_error_status":null,'
           '"result":"API Error: Unable to connect to API: SSL certificate hostname mismatch"}')
    assert providers.fault(claude, ssl)["kind"] == "connection"
    # A Claude 5xx is the service's fault (a connection, held briefly); a 400 is the agent's own.
    over = ('{"type":"result","is_error":true,"terminal_reason":"api_error","api_error_status":529,'
            '"result":"API Error: 529 Overloaded"}')
    assert providers.fault(claude, over)["kind"] == "connection", "a 529 is the provider's fault"
    bad = over.replace("529", "400")
    assert providers.fault(claude, bad) is None, "a 400 is the agent's, not a provider fault"

    # A session stopped by a usage limit: queued again with no round used, its provider held until Resume now.
    e.set_paused(True)
    e.cfg.data["providers"]["cc"] = dict(claude, kind="text", max_concurrent=1)
    iid = e.create_item("limited", task_type="t", files=["a.py"])
    log = os.path.join(WORK, "limit.log")
    open(log, "w").write(LIMIT_LOG)
    sid = e.store.insert("sessions", role="implementer", work_item_id=iid, provider="cc", model="m",
                         status="running", log_path=log, started=time.time())
    e.store.update("work_items", iid, status="running", session_id=sid)
    e._finish_session(sid, 1)
    it = e.store.get("work_items", iid)
    assert it["status"] == "queued" and it["round"] == 1, it
    assert not e.store.query("SELECT id FROM work_items WHERE parent_id=?", (iid,))
    assert e.auth_blocked("cc") and not e.auth_blocked("fake")
    assert [n for n in e.needs_you() if n["kind"] == "usage_limit" and n["provider"] == "cc"]
    e.resume_provider("cc")
    assert not e.auth_blocked("cc") and not e.store.get("work_items", iid)["notes"]
    e.item_action(iid, "cancel")
    e.set_paused(False)


def main():
    check_patterns()

    def force(fn, path, _):
        os.chmod(path, 0o700)
        fn(path)
    if os.path.exists(WORK):
        shutil.rmtree(WORK, onexc=force)
    repo = os.path.join(WORK, "repo")
    os.makedirs(repo)
    sh(repo, "git", "init", "-q", "-b", "main")
    for name in ("a", "b", "c"):
        open(os.path.join(repo, f"{name}.py"), "w").write(f"# module {name}\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    signed_in = os.path.join(WORK, "signed_in")       # the CLI works
    status_ok = os.path.join(WORK, "status_ok")       # its status command says signed in
    open(status_ok, "w").close()
    status = [sys.executable, "-c", f"import os, sys; sys.exit(0 if os.path.exists({status_ok!r}) else 1)"]

    e = Engine(repo)
    cfg = e.cfg.data
    cfg["providers"]["fake"] = {
        "kind": "text", "cmd": [sys.executable, os.path.join(HERE, "fake_signedout.py"), signed_in, "0.5"],
        "prompt_via": "stdin", "local": False, "max_concurrent": 4,
        "auth": {"signed_out": providers.AUTH["agy"]["signed_out"], "status": status, "login": ["fake", "login"]}}
    fake = {"provider": "fake", "model": "fake"}
    cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                               "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
    cfg["review"]["enabled"] = False
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = False
    cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
    e.cfg.update(cfg)
    check_faults(e)
    before = e.store.query("SELECT COUNT(*) n FROM sessions")[0]["n"]

    # 1. The status check passes but the CLI asks for a sign-in: the session is stopped within seconds
    #    (not after the CLI's 60-second wait), the item waits in the queue, the provider is held.
    t0 = time.time()
    iid = e.create_item("add fa", task_type="t", files=["a.py"])
    wait(e, lambda: "fake" in e.signed_out_providers())
    wait(e, lambda: e.store.get("work_items", iid)["status"] == "queued" and e.store.get("work_items", iid)["resume"])
    assert time.time() - t0 < 30, "the signed-out session was not stopped early"
    it = e.store.get("work_items", iid)
    first = e.store.get("sessions", it["session_id"])
    assert first["status"] == "failed" and "signed out" in first["summary"], first["summary"]
    assert it["round"] == 1 and not e.store.query("SELECT id FROM work_items WHERE parent_id=?", (iid,)), \
        "a sign-out must not count as a failed attempt"
    resume_wt = json.loads(it["resume"])["worktree"]
    assert os.path.isdir(resume_wt)
    held = e.signed_out_providers()["fake"]
    assert "Authentication required" in held["what"], held
    needs = [n for n in e.needs_you() if n["kind"] == "signed_out"]
    assert needs and needs[0]["provider"] == "fake" and needs[0]["login"] == "fake login", needs
    assert "1 queued item(s)" in needs[0]["text"], needs[0]["text"]

    # 2. While held nothing new starts on it, and the poll keeps the hold while the status check fails.
    os.remove(status_ok)
    iid2 = e.create_item("add fb", task_type="t", files=["b.py"])
    time.sleep(5)
    e.poll_signins()
    assert "fake" in e.signed_out_providers()
    assert e.store.get("work_items", iid2)["status"] == "queued"
    assert "signed out" in (e.store.get("work_items", iid2)["notes"] or ""), e.store.get("work_items", iid2)["notes"]
    assert e.store.query("SELECT COUNT(*) n FROM sessions")[0]["n"] == before + 1, "a session started while signed out"
    assert e.check_signin("fake", force=True) is False, "the status check still says signed out"

    # 3. Signed in: the poll lifts the hold, and the item carries on in the worktree it had.
    open(signed_in, "w").close()
    open(status_ok, "w").close()
    wait(e, lambda: "fake" not in e.signed_out_providers())
    wait(e, lambda: e.store.get("work_items", iid)["status"] == "ready" and e.store.get("work_items", iid2)["status"] == "ready")
    s2 = e.store.get("sessions", e.store.get("work_items", iid)["session_id"])
    assert os.path.normcase(s2["worktree"] or resume_wt) == os.path.normcase(resume_wt), (s2["worktree"], resume_wt)
    assert s2["branch"] == first["branch"]
    assert not [n for n in e.needs_you() if n["kind"] == "signed_out"]

    # 4. A status check that fails before anything starts holds the provider without running a session.
    e.stop(kill_sessions=True)
    os.remove(status_ok)
    e2 = Engine(repo)
    n0 = e2.store.query("SELECT COUNT(*) n FROM sessions")[0]["n"]
    iid3 = e2.create_item("add fc", task_type="t", files=["c.py"])
    wait(e2, lambda: "fake" in e2.signed_out_providers())
    time.sleep(3)
    assert e2.store.get("work_items", iid3)["status"] == "queued"
    assert e2.store.query("SELECT COUNT(*) n FROM sessions")[0]["n"] == n0
    assert "status" in e2.signed_out_providers()["fake"]["what"] or "says it is not signed in" in \
        e2.signed_out_providers()["fake"]["what"]
    e2.stop(kill_sessions=True)
    print("OK")


if __name__ == "__main__":
    main()
