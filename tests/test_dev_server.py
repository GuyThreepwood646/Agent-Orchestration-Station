"""The dev server (aos/devserver.py and the Engine's start and stop of it) and the web checks around it: started in
the worktree for the task types in for_types and not for others, its url waited for, the whole process tree stopped
when the session ends, fails, is cancelled or AOS stops, a server that never answers as an infrastructure failure,
for_batch around the batch checks, the dashboard port refused, the session environment for browse.py, the config
migration, and the browser section of the brief (web pack only). A fake dev server and a fake agent stand in for
npm and a CLI. Run: python tests/test_dev_server.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

import psutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import config, devserver, guard, requirements, trust  # noqa: E402
from aos.config import BROWSE_HELPER, LOOK_HELPER  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "devserver")
CALLS = os.path.join(WORK, "calls")
PIDS = os.path.join(WORK, "pids.jsonl")
CHECK_LOG = os.path.join(WORK, "checks.jsonl")
PY = sys.executable
START = 47510
DEV_CMD = f'"{PY}" "{os.path.join(HERE, "fake_devserver.py")}" --port {{port}}'


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def wait(e, cond, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    rows = [f"#{r['id']} {r['title']}: {r['status']} {str(r['notes'])[:80]!r}" for r in e.store.query("SELECT * FROM work_items")]
    raise AssertionError("timed out; items:\n" + "\n".join(rows) + "\nevents:\n"
                         + "\n".join(x["message"] for x in e.state()["events"][:25]))


def jl(path):
    if not os.path.exists(path):
        return []
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def calls():
    return [json.load(open(os.path.join(CALLS, f), encoding="utf-8")) for f in sorted(os.listdir(CALLS))]


def call_for(title):
    return next(c for c in calls() if c["title"] == title)


def gone(*pids, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        if not any(psutil.pid_exists(p) for p in pids):
            return True
        time.sleep(0.2)
    return False


def settle(e):
    """Stop what is still going (a crashed item is queued again by AOS): cancel queued items, stop running sessions."""
    for _ in range(30):
        for r in e.store.query("SELECT id, status, session_id FROM work_items WHERE status IN ('queued','running')"):
            if r["status"] == "queued":
                e.store.update("work_items", r["id"], status="cancelled")
            elif r["session_id"]:
                e.kill_session(r["session_id"])
        time.sleep(0.5)
        if not e.store.query("SELECT id FROM work_items WHERE status IN ('queued','running','starting')") and not e.procs:
            return
    raise AssertionError("work still going after settle")


def clear(e):
    """Finished items still hold their files until they are merged or cancelled: cancel them."""
    for r in e.store.query("SELECT id FROM work_items WHERE status IN ('ready','review','no_changes')"):
        e.store.update("work_items", r["id"], status="cancelled")


def done(e, i):
    return e.store.get("work_items", i)["status"] in ("ready", "review", "no_changes", "failed", "retried", "cancelled")


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS
os.environ["FAKE_DEV_PIDS"] = PIDS
os.environ["FAKE_CHECK_LOG"] = CHECK_LOG
os.environ.pop("AOS_DASHBOARD_PORT", None)
sh(repo, "git", "init", "-q", "-b", "main")
for n in "abcdef":
    open(os.path.join(repo, f"{n}.py"), "w").write(f"# module {n}\n")
open(os.path.join(repo, "package.json"), "w").write('{"name": "demo"}\n')
sh(repo, "git", "add", "-A")
sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

# 1. Pieces: the defaults, the url and port rules, and what is gated.
dv = config.DEFAULTS["dev_server"]
assert dv == {"command": "", "url": "http://127.0.0.1:{port}/", "start_timeout_s": 60,
              "for_types": ["ui", "visual-check", "feature-review", "e2e"], "for_batch": False, "screens": []}, dv
assert "dev_server" in config.GATED                                         # the trust rule covers the command
argv = [PY, "x.py"]
assert devserver.vet(argv, "http://127.0.0.1:41000/", 41000, 8877) == ""
assert "dashboard" in devserver.vet(argv, "http://127.0.0.1:8877/", 8877, 8877)           # its own port
assert "dashboard" in devserver.vet(argv, "http://127.0.0.1:8877/", 41000, 8877)          # a url at the dashboard
assert "machine" in devserver.vet(argv, "http://example.com:41000/", 41000, 8877)         # not an outside address
assert "shell" in devserver.vet(["npm", "run", "dev", "&&", "x"], "http://127.0.0.1:41000/", 41000, 8877)
assert "shell" in devserver.vet(["powershell", "-c", "x"], "http://127.0.0.1:41000/", 41000, 8877)
assert "port" in devserver.vet(argv, "http://127.0.0.1:41000/", None, 8877)               # needs a worktree port
assert devserver.fill("npm run dev -- --port {port}", 41001) == "npm run dev -- --port 41001"

# 2. With no dev_server command nothing changes: no server, no ports, and the session environment is still set.
e = Engine(repo)
cfg = e.cfg.data
cfg["providers"]["fake"] = {"kind": "agent", "cmd": [PY, os.path.join(HERE, "fake_devagent.py")],
                            "prompt_via": "stdin", "local": False, "max_concurrent": 10, "hooks": ""}
fake = {"provider": "fake", "model": "fake"}
tier = {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "tiers": {"cheap": fake, "mid": fake, "top": fake}}
cfg["task_types"] = {"ui": dict(tier, allow_commands=[BROWSE_HELPER]), "feature": dict(tier)}
cfg["packs"] = ["software", "web"]
cfg["tools"]["playwright"]["browsers_path"] = os.path.join(WORK, "browsers")
cfg["review"]["enabled"] = False
cfg["routing_log"] = ""
cfg["autonomy"]["consult_orchestrator"] = False
cfg["autonomy"]["infra_retries"] = 1
cfg["test_command"] = f'"{PY}" -c "pass"'
cfg["allowed_test_prefixes"] = ["python"]
cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
cfg["auto_approve_plans"] = True
cfg["worktree_setup"]["ports"] = {"enabled": False, "start": START, "per_worktree": 1}
e.cfg.update(cfg)
assert e.cfg["dev_server"]["command"] == "" and not e._ws_active() and not e._dev_wanted("ui")
i0 = e.create_item("add plain", task_type="ui", files=["a.py"])
wait(e, lambda: done(e, i0))
c0 = call_for("add plain")
assert c0["port"] is None and c0["status"] is None and not jl(PIDS) and not e.dev_servers, c0
assert set(json.loads(e.store.get("sessions", e.store.get("work_items", i0)["session_id"])["prep"])) == {"wt_start"}
# AOS's own port and the browse log are always given, and the browsers folder when one is chosen
assert c0["dashboard"] == str(e.dashboard_port()) == "8877", c0
assert os.path.normcase(c0["browse_log"]) == os.path.normcase(os.path.join(e.logs, "browse.log")), c0
assert os.path.normcase(c0["pw"]) == os.path.normcase(os.path.join(WORK, "browsers")), c0
os.environ["AOS_DASHBOARD_PORT"] = "8123"                    # the port AOS really listens on (server.bind sets it)
assert e.dashboard_port() == 8123 and e._scratch_env(1, WORK)["AOS_DASHBOARD_PORT"] == "8123"
del os.environ["AOS_DASHBOARD_PORT"]
cfg = e.cfg.data
cfg["tools"]["playwright"]["browsers_path"] = ""
e.cfg.update(cfg)
assert "PLAYWRIGHT_BROWSERS_PATH" not in e._scratch_env(1, WORK)         # none chosen: not set, never a default on C:
cfg["tools"]["playwright"]["browsers_path"] = os.path.join(WORK, "browsers")
e.cfg.update(cfg)
e._free_worktree(e.store.get("sessions", e.store.get("work_items", i0)["session_id"]), keep_branch=False)

# 3. A command turns on worktree ports; a ui session finds the app running, a feature session does not get one.
cfg = e.cfg.data
cfg["dev_server"] = {"command": DEV_CMD, "start_timeout_s": 20}
e.cfg.update(cfg)
assert e.cfg["worktree_setup"]["ports"]["enabled"] and e._ws_active()
assert e.cfg["dev_server"]["url"] == "http://127.0.0.1:{port}/" and e.cfg["dev_server"]["for_batch"] is False
ui1 = e.create_item("add uione", task_type="ui", files=["b.py"])
feat = e.create_item("add featone", task_type="feature", files=["c.py"])
wait(e, lambda: done(e, ui1) and done(e, feat))
cu, cf = call_for("add uione"), call_for("add featone")
started = jl(PIDS)
assert len(started) == 1, started                                          # one server, for the ui session only
srv = started[0]
assert cu["status"] == 404, cu                                             # it answered (any status) before the agent started
assert str(srv["port"]) == cu["port"] == srv["env_port"] == srv["aos_port"] and int(cu["port"]) >= START, (srv, cu)
assert os.path.normcase(srv["cwd"]) == os.path.normcase(cu["cwd"])        # in the session's own worktree
assert cu["brief_running"] and not cf["brief_running"], (cu, cf)
assert cf["port"] is not None and cf["status"] is None                    # a feature session has a port but no server
assert gone(srv["pid"], srv["child"]), "the dev server's tree was still running after the session ended"
assert not e.dev_servers
prep = json.loads(e.store.get("sessions", e.store.get("work_items", ui1)["session_id"])["prep"])
assert prep["dev"]["url"] == f"http://127.0.0.1:{srv['port']}/" and prep["dev"]["log"], prep
assert e.dev_log(e.store.get("work_items", ui1)["session_id"]) and "--port" in open(e.dev_log(e.store.get("work_items", ui1)["session_id"])).read()
for i in (ui1, feat):
    e._free_worktree(e.store.get("sessions", e.store.get("work_items", i)["session_id"]), keep_branch=False)

# 4. Cancelled and failed sessions stop the server too.
n = len(jl(PIDS))
slow = e.create_item("slow uitwo", task_type="ui", files=["d.py"])
wait(e, lambda: len(jl(PIDS)) == n + 1 and any(c["title"] == "slow uitwo" for c in calls()))
srv = jl(PIDS)[-1]
assert psutil.pid_exists(srv["pid"]) and psutil.pid_exists(srv["child"]) and e.dev_servers
e.kill_session(e.store.get("work_items", slow)["session_id"])
wait(e, lambda: done(e, slow))
assert gone(srv["pid"], srv["child"]), "cancelling the session left the dev server running"
assert not e.dev_servers
n = len(jl(PIDS))
bad = e.create_item("crash uithree", task_type="ui", files=["e.py"])
wait(e, lambda: done(e, bad) and len(jl(PIDS)) == n + 1 and not e.dev_servers)
assert gone(jl(PIDS)[-1]["pid"], jl(PIDS)[-1]["child"]), "a failed session left the dev server running"
settle(e)
for r in e.store.query("SELECT id FROM work_items WHERE status IN ('ready','review','failed','retried','cancelled','no_changes')"):
    s = e.store.get("sessions", e.store.get("work_items", r["id"])["session_id"])
    if s and s["worktree"] and os.path.isdir(s["worktree"]):
        e._free_worktree(s, keep_branch=False)

clear(e)
# 5. A server that never answers is an infrastructure failure: the agent never starts, the log's tail is on the item.
os.environ["FAKE_DEV_MODE"] = "never"
cfg = e.cfg.data
cfg["dev_server"]["start_timeout_s"] = 2
e.cfg.update(cfg)
n_pids, n_calls = len(jl(PIDS)), len(calls())
t0 = time.time()
nv = e.create_item("add never", task_type="ui", files=["a.py"])
wait(e, lambda: [r["status"] for r in e.store.query("SELECT status FROM work_items WHERE title='add never' ORDER BY id")]
     == ["retried", "failed"])
rows = e.store.query("SELECT * FROM work_items WHERE title='add never' ORDER BY id")
assert rows[1]["tier_reason"].startswith("infra retry"), rows[1]["tier_reason"]
assert "did not answer" in rows[0]["notes"] and "could not bind the port" in rows[0]["notes"], rows[0]["notes"]
assert len(calls()) == n_calls, "the agent must not start when the dev server never answered"
assert len(jl(PIDS)) == n_pids + 2                                         # the first attempt and its one retry
assert gone(*[p for s in jl(PIDS)[n_pids:] for p in (s["pid"], s["child"])]) and not e.dev_servers
bs = e.store.get("sessions", rows[0]["session_id"])
bp = json.loads(bs["prep"])
assert bs["status"] == "failed" and bp["ok"] is False and bp["dev"]["log"] and "did not answer" in bp["error"], bp
assert not [n for n in os.listdir(e.cfg.worktree_root) if n.endswith(f"item{rows[0]['id']}")]       # its worktree went
del os.environ["FAKE_DEV_MODE"]
cfg = e.cfg.data
cfg["dev_server"]["start_timeout_s"] = 20
e.cfg.update(cfg)

clear(e)
# 6. The dashboard port is never used: a worktree whose port is AOS's own gets no server.
os.environ["AOS_DASHBOARD_PORT"] = str(START)
cfg = e.cfg.data
cfg["worktree_setup"]["ports"]["start"] = START
e.cfg.update(cfg)
e.wt_registry.save({}) if hasattr(e.wt_registry, "save") else None
n_pids, n_calls = len(jl(PIDS)), len(calls())
dp = e.create_item("add dash", task_type="ui", files=["b.py"])
wait(e, lambda: [r["status"] for r in e.store.query("SELECT status FROM work_items WHERE title='add dash' ORDER BY id")]
     == ["retried", "failed"])
r0 = e.store.query("SELECT * FROM work_items WHERE title='add dash' ORDER BY id")[0]
assert "dashboard" in r0["notes"], r0["notes"]
assert len(jl(PIDS)) == n_pids and len(calls()) == n_calls, "a dev server or agent started on the dashboard's port"
del os.environ["AOS_DASHBOARD_PORT"]

clear(e)
# 7. for_batch: the server runs around the batch checks in the integration worktree, and only then.
cfg = e.cfg.data
cfg["batch_checks"] = [f'"{PY}" "{os.path.join(HERE, "fake_devcheck.py")}"']
e.cfg.update(cfg)
b1 = e.create_item("add bone", task_type="feature", files=["c.py"])
wait(e, lambda: done(e, b1))
bid = e.run_batch()
wait(e, lambda: e.store.get("batches", bid)["status"] in ("done", "error"))
assert e.store.get("batches", bid)["status"] == "done", open(e.store.get("batches", bid)["log_path"]).read()
ck = jl(CHECK_LOG)
assert len(ck) == 1 and ck[0]["port"] is not None and ck[0]["status"] is None, ck      # for_batch off: no server
cfg = e.cfg.data
cfg["dev_server"]["for_batch"] = True
e.cfg.update(cfg)
wait(e, lambda: not e.screens_busy)                # the landing checks of the last batch (they start a server too)
n_pids = len(jl(PIDS))
b2 = e.create_item("add btwo", task_type="feature", files=["d.py"])
wait(e, lambda: done(e, b2))
bid = e.run_batch()
wait(e, lambda: e.store.get("batches", bid)["status"] in ("done", "error"))
assert e.store.get("batches", bid)["status"] == "done", open(e.store.get("batches", bid)["log_path"]).read()
ck = jl(CHECK_LOG)
assert len(ck) == 2 and ck[1]["status"] == 404, ck
wait(e, lambda: not e.screens_busy)
mine = jl(PIDS)[n_pids:]                    # the batch's server, and maybe one more from the landing checks
assert 1 <= len(mine) <= 2 and all(os.path.normcase(x["cwd"]).endswith("_integration") for x in mine), mine
assert all(gone(x["pid"], x["child"]) for x in mine), "the batch's dev server outlived the checks"
assert not e.dev_servers and e.dev_log(0)
# the same when the checks fail: the server still stops
cfg = e.cfg.data
cfg["test_command"] = f'"{PY}" -c "import sys; sys.exit(5)"'
e.cfg.update(cfg)
b3 = e.create_item("add bthree", task_type="feature", files=["e.py"])
wait(e, lambda: done(e, b3))
n_pids = len(jl(PIDS))
bid = e.run_batch()
wait(e, lambda: e.store.get("batches", bid)["status"] in ("done", "error"))
# two runs: the batch, then the base alone (it fails too, so nothing is searched or blamed)
assert len(jl(PIDS)) == n_pids + 2 and all(gone(p["pid"], p["child"]) for p in jl(PIDS)[n_pids:]) and not e.dev_servers
cfg = e.cfg.data
cfg["test_command"] = f'"{PY}" -c "pass"'
cfg["dev_server"]["for_batch"] = False
cfg["batch_checks"] = []
e.cfg.update(cfg)

clear(e)
# 8. The browser section of the brief: web pack only, and the way to Settings when Playwright is missing.
ready = lambda cfg_, active: [{"name": n, "state": "found"} for n in ("playwright-python", "playwright-chromium")]   # noqa: E731
missing = lambda cfg_, active: [{"name": "playwright-python", "state": "found"}, {"name": "playwright-chromium", "state": "missing"}]   # noqa: E731
real_status = requirements.status
try:
    requirements.status = ready
    text = e._browse_brief()
    for word in ("browse.py", "375x812", "768x1024", "1280x800", "look.py", "never open", "own port"):
        assert word in text, (word, text)
    for sub in ("shot", "console", "a11y", "run"):
        assert f"browse.py\" {sub}" in text.replace("browse.py ", 'browse.py" ') or f"browse.py {sub}" in text, sub
    requirements.status = missing
    text = e._browse_brief()
    assert "not installed" in text and "Settings, Requirements" in text and "375x812" not in text, text
    requirements.status = ready
    tt_ui, tt_feat = e.cfg["task_types"]["ui"], e.cfg["task_types"]["feature"]
    assert e._browse_brief_on(tt_ui) and not e._browse_brief_on(tt_feat)             # only a type that may run browse.py
    cfg = e.cfg.data
    cfg["task_types"]["vc"] = dict(tier, produces="report", report_commands=[LOOK_HELPER, BROWSE_HELPER])
    e.cfg.update(cfg)
    assert e._browse_brief_on(e.cfg["task_types"]["vc"])                             # a report type too
    n_calls = len(calls())
    web_item = e.create_item("add webbrief", task_type="ui", files=["a.py"])
    wait(e, lambda: done(e, web_item))
    assert call_for("add webbrief")["brief_browse"] and not call_for("add webbrief")["brief_missing"]
    requirements.status = missing
    miss_item = e.create_item("add missbrief", task_type="ui", files=["b.py"])
    wait(e, lambda: done(e, miss_item))
    assert call_for("add missbrief")["brief_missing"] and not call_for("add missbrief")["brief_browse"], call_for("add missbrief")
    requirements.status = ready
    cfg = e.cfg.data
    cfg["packs"] = ["software"]                                                       # the web pack off
    e.cfg.update(cfg)
    assert not e._browse_brief_on(e.cfg["task_types"]["ui"])
    off_item = e.create_item("add offbrief", task_type="ui", files=["c.py"])
    wait(e, lambda: done(e, off_item))
    assert not call_for("add offbrief")["brief_browse"] and not call_for("add offbrief")["brief_missing"]
    feat_item = e.create_item("add featbrief", task_type="feature", files=["d.py"])
    wait(e, lambda: done(e, feat_item))
    assert not call_for("add featbrief")["brief_browse"]
finally:
    requirements.status = real_status

clear(e)
# 9. AOS stopping takes the dev servers with it.
cfg = e.cfg.data
cfg["packs"] = ["software", "web"]
e.cfg.update(cfg)
n = len(jl(PIDS))
sl = e.create_item("slow uifour", task_type="ui", files=["e.py"])
wait(e, lambda: len(jl(PIDS)) == n + 1 and any(c["title"] == "slow uifour" for c in calls()))
srv = jl(PIDS)[-1]
assert psutil.pid_exists(srv["pid"]) and e.dev_servers
agent = next(c["pid"] for c in calls() if c["title"] == "slow uifour")
e.stop()                                   # AOS going away: its own dev servers go, the agent is not AOS's to kill here
assert gone(srv["pid"], srv["child"]), "stopping AOS left the dev server running"
assert not e.dev_servers and psutil.pid_exists(agent), "stop() without kill_sessions must leave the session alone"
psutil.Process(agent).kill()
time.sleep(1)

# 10. Migration: a config before version 13 gets browse.py on the web types and the Playwright installs refused,
#     once; a current config is left as it is.
def load_old(version, mutate=None):
    sub = os.path.join(WORK, f"mig-{version}-{int(time.time() * 1000) % 100000}")
    os.makedirs(os.path.join(sub, ".aos"), exist_ok=True)
    sh(sub, "git", "init", "-q", "-b", "main")
    d = {"task_types_version": version, "skills_seeded": True, "packs": ["software", "web"],
         "task_types": {"ui": {"default_tier": "mid"}, "visual-check": {"report_commands": [LOOK_HELPER]},
                        "feature-review": {"report_commands": [LOOK_HELPER]}},
         "guard": {"deny_commands": [r"(pip3?|py(thon3?)?\s+-m\s+pip)\s+install", r"(gh|ssh|scp)\b"]}}
    if mutate:
        mutate(d)
    path = os.path.join(sub, ".aos", "config.json")
    json.dump(d, open(path, "w"))
    trust.record(sub, trust.digest(open(path, "rb").read()))
    c = config.Config(sub)
    assert c.trusted
    return c.data


old = load_old(12)
tts = old["task_types"]
assert BROWSE_HELPER in tts["visual-check"]["report_commands"] and LOOK_HELPER in tts["visual-check"]["report_commands"]
assert BROWSE_HELPER in tts["feature-review"]["report_commands"] and BROWSE_HELPER in tts["ui"]["allow_commands"], tts["ui"]
assert tts["visual-check"]["report_commands"].count(BROWSE_HELPER) == 1
deny = old["guard"]["deny_commands"]
assert all(p in deny for p in config.PLAYWRIGHT_INSTALL_DENY) and r"(gh|ssh|scp)\b" in deny and len(deny) == 5, deny
assert old["task_types_version"] == config.DEFAULTS["task_types_version"]
assert load_old(13)["task_types"]["ui"].get("allow_commands") is None                  # only at the bump
assert not any(p in load_old(13)["guard"]["deny_commands"] for p in config.PLAYWRIGHT_INSTALL_DENY)
new = config.DEFAULTS["task_types"]
assert BROWSE_HELPER in new["ui"]["allow_commands"] and BROWSE_HELPER in new["visual-check"]["report_commands"] \
    and BROWSE_HELPER in new["feature-review"]["report_commands"]
assert all(p in config.DEFAULTS["guard"]["deny_commands"] for p in config.PLAYWRIGHT_INSTALL_DENY)
# the guard refuses the installs, and still allows running the project's own Playwright tests
sess = {"role": "implementer", "worktree": "F:/w", "protect": [".git", ".aos"], "deny": deny}
for cmd in ("npx playwright install", "npx playwright install chromium", "npx -y playwright install", "playwright install",
            "python -m playwright install chromium", "py -m playwright install", 'python -X utf8 -m playwright install'):
    assert guard.check_command(sess, cmd), f"{cmd!r} must be refused"
for cmd in ("npx playwright test", "npx playwright test --project=chromium", "python -m pytest -q"):
    assert guard.check_command(sess, cmd) == "", f"{cmd!r} must be allowed: {guard.check_command(sess, cmd)}"
# untrusted: a repo's own dev_server command is held back like its other commands
sub = os.path.join(WORK, "untrusted")
os.makedirs(os.path.join(sub, ".aos"), exist_ok=True)
sh(sub, "git", "init", "-q", "-b", "main")
json.dump({"dev_server": {"command": "node evil.js"}}, open(os.path.join(sub, ".aos", "config.json"), "w"))
u = config.Config(sub)
assert not u.trusted and u.data["dev_server"]["command"] == "", u.data["dev_server"]

# 11. Nothing is left running.
allp = [p for s in jl(PIDS) for p in (s["pid"], s["child"])]
# (the wait below is on the fake server's own processes: exits are not instant on Windows, so never race them)


def ours(pid):
    """Still one of the fake server's processes (a recycled pid is some other program, not a leak)."""
    try:
        line = " ".join(psutil.Process(pid).cmdline())
    except psutil.Error:
        return False
    return "fake_devserver.py" in line or "time.sleep(600)" in line


end = time.time() + 15
while time.time() < end and any(ours(p) for p in allp):
    time.sleep(0.2)
left = [p for p in allp if ours(p)]
assert not left, f"dev server processes still running: {left}"
print("OK dev server")
