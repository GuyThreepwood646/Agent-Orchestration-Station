"""Engine runtime fixes: slim state rows and the full-row endpoint, live usage read from the sampler
instead of measured by state(), scan_touches writing only on change, the cli_missing cache, needs_you
loading sessions in one query, the guard hook under python -I -S, and the consult settings round trip.
No agents run. Run: python tests/test_engine_runtime.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import copy
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "engine-runtime")

from aos import engine as engmod, providers, server  # noqa: E402
from aos.config import StaleConfig  # noqa: E402
from aos.engine import PREVIEW_CHARS, Engine  # noqa: E402
from aos.hardware import Hardware  # noqa: E402


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def git_repo(path):
    os.makedirs(path)
    run = lambda *c: subprocess.run(c, cwd=path, check=True, capture_output=True)
    run("git", "init", "-q", "-b", "main")
    open(os.path.join(path, "a.py"), "w").write("# a\n")
    open(os.path.join(path, "b.py"), "w").write("# b\n")
    run("git", "add", "-A")
    run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return path


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = git_repo(os.path.join(WORK, "repo"))
e = Engine(repo)
e.set_paused(True)
e.stop()                     # no scheduler: this test drives each step itself
time.sleep(0.5)
now = time.time()


# 1. State rows carry previews of long text; full_row and /api/row give the whole row.
long_desc = "D" * 2000
iid = e.create_item("long one", description=long_desc, task_type="feature", files=["a.py"], status="proposed",
                    pass_mark="P" * 500, notes="short note")
e.store.update("work_items", iid, review="R" * 900, chat=json.dumps([{"who": "agent", "text": "Q?", "ts": now}]))
short = e.create_item("short one", description="tiny", task_type="feature", status="proposed")
sid = e.store.insert("sessions", role="reviewer", work_item_id=iid, provider="claude", model="m", status="done",
                     summary="S" * 1000, tests_output="T" * 50, started=now)
st = e.state()
row = next(i for i in st["items"] if i["id"] == iid)
assert len(row["description"]) == PREVIEW_CHARS and row["description"] == long_desc[:PREVIEW_CHARS], len(row["description"])
assert set(row["cut"]) == {"description", "pass_mark", "review"}, row["cut"]
assert row["notes"] == "short note" and "chat" not in row and row["chat_n"] == 1, row
srow = next(i for i in st["items"] if i["id"] == short)
assert srow["cut"] == [] and srow["description"] == "tiny" and srow["chat_n"] == 0, srow
sess = next(s for s in st["sessions"] if s["id"] == sid)
assert sess["cut"] == ["summary"] and len(sess["summary"]) == PREVIEW_CHARS and sess["tests_output"] == "T" * 50, sess
full = e.full_row("item", iid)
assert full["description"] == long_desc and full["review"] == "R" * 900 and full["pass_mark"] == "P" * 500
assert json.loads(full["chat"])[0]["text"] == "Q?" and full["files"] == ["a.py"], full
assert e.full_row("session", sid)["summary"] == "S" * 1000
for bad in (("bogus", iid), ("item", 999999)):
    try:
        e.full_row(*bad)
        raise AssertionError(f"full_row{bad} did not refuse")
    except ValueError:
        pass


class OneRepo:
    def get(self, _repo):
        return e


httpd = server.ExclusiveServer(("127.0.0.1", 0), server.make_handler(OneRepo(), 0))
port = httpd.server_address[1]
httpd.RequestHandlerClass = server.make_handler(OneRepo(), port)    # the Host check needs the real port
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def api(path):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"X-AOS-Token": server.TOKEN})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as ex:
        return ex.code, ex.read()


code, body = api(f"/api/row?kind=item&id={iid}&repo=x")
assert code == 200 and json.loads(body)["description"] == long_desc, (code, body[:200])
code, body = api("/api/row?kind=item&id=999999&repo=x")
assert code == 400, code
code, body = api(f"/api/row?kind=session&id={sid}&repo=x")
assert code == 200 and json.loads(body)["summary"] == "S" * 1000

# Size: 50 items with 2 KB descriptions, the whole /api/state reply against the rows sent whole.
for n in range(50):
    e.create_item(f"item {n}", description=("x" * 2047) + "\n", task_type="feature", status="proposed")
code, body = api("/api/state?repo=x")
slim_bytes = len(body)
real = engmod.slim_row
engmod.slim_row = lambda row, fields: dict.update(row, cut=[]) or row   # the old behaviour: nothing cut
try:
    st_whole = e.state()
    for i in st_whole["items"]:
        i["chat"] = e.store.get("work_items", i["id"])["chat"]
        i.pop("chat_n")
    whole_bytes = len(json.dumps(server.state_reply(st_whole), default=str).encode())
finally:
    engmod.slim_row = real
assert slim_bytes < whole_bytes - 50 * 1500, (slim_bytes, whole_bytes)
print(f"/api/state with 50 items of 2 KB: {whole_bytes} bytes whole, {slim_bytes} bytes slim")
httpd.shutdown()

# 2. state() never measures processes; it shows the sampler's last reading.
calls = []
real_usage = Hardware.process_usage
Hardware.process_usage = staticmethod(lambda pid: (calls.append(pid), {"cpu_pct": 42.0, "ram_gb": 1.5, "procs": 2})[1])
try:
    live = e.store.insert("sessions", role="reviewer", work_item_id=iid, provider="claude", model="m",
                          status="running", pid=4321, started=now)
    st = e.state()
    assert calls == [], calls
    assert next(s for s in st["sessions"] if s["id"] == live)["usage"] is None
    e._sample_usage()
    assert calls == [4321], calls
    st = e.state()
    assert calls == [4321], calls                       # still only the sampler's call
    assert next(s for s in st["sessions"] if s["id"] == live)["usage"]["cpu_pct"] == 42.0
    e.store.update("sessions", live, status="done", pid=None)
    e._sample_usage()
    assert live not in e._last_usage, e._last_usage
finally:
    Hardware.process_usage = real_usage

# 3. scan_touches writes a session row only when what it edits changed.
wt = git_repo(os.path.join(WORK, "wt"))
e.store.update("work_items", iid, status="running")
impl = e.store.insert("sessions", role="implementer", work_item_id=iid, provider="claude", model="m",
                      status="running", worktree=wt, started=now)
e.store.update("work_items", iid, session_id=impl)
writes = []
real_update = e.store.update
e.store.update = lambda table, id_, **f: (writes.append((table, id_, sorted(f))), real_update(table, id_, **f))[1]
try:
    open(os.path.join(wt, "a.py"), "a").write("# edit\n")
    e.scan_touches()
    assert writes == [("sessions", impl, ["touched", "violations"])], writes
    assert e.store.get("sessions", impl)["touched"] == ["a.py"]
    e.scan_touches()
    assert len(writes) == 1, writes                     # nothing changed: no write
    open(os.path.join(wt, "b.py"), "a").write("# edit\n")
    e.scan_touches()
    assert len(writes) == 2 and e.store.get("sessions", impl)["violations"] == ["b.py"], writes
finally:
    e.store.update = real_update
e.store.update("sessions", impl, status="done")
e.store.update("work_items", iid, status="proposed")

# 4. cli_missing remembers a lookup for a minute.
found = []
real_which = shutil.which
shutil.which = lambda p: (found.append(p), "C:/bin/" + p)[1]
try:
    providers._WHICH.clear()
    assert providers.cli_missing({"cmd": ["somecli", "-p"]}) == ""
    assert providers.cli_missing({"cmd": ["somecli"]}) == ""
    assert found == ["somecli"], found
    providers._WHICH["somecli"] = (time.time() - providers.WHICH_TTL - 1, False)
    assert providers.cli_missing({"cmd": ["somecli"]}) == "" and found == ["somecli", "somecli"], found
    shutil.which = lambda p: None
    providers._WHICH.clear()
    assert providers.cli_missing({"cmd": ["gonecli"]}) == "gonecli"
    assert providers.cli_missing({}) == ""
finally:
    shutil.which = real_which
    providers._WHICH.clear()

# 5. needs_you loads the sessions it names in one query, not one store.get per item.
asked = []
for n in range(5):
    s = e.store.insert("sessions", role="reviewer" if n % 2 else "implementer", provider="claude", model="m",
                       status="done", started=now)
    it = e.create_item(f"asks {n}", task_type="feature", status="proposed")
    e.store.update("work_items", it, status="needs_input", session_id=s, review=f"question {n}?")
    asked.append((it, "reviewer" if n % 2 else "implementer"))
gets = []
real_get = e.store.get
e.store.get = lambda table, id_: (gets.append(table), real_get(table, id_))[1]
try:
    ny = e.needs_you()
finally:
    e.store.get = real_get
assert "sessions" not in gets, gets
for it, role in asked:
    entry = next(x for x in ny if x.get("item") == it)
    assert f" {role}: #{it} " in entry["who"], entry["who"]

# 6. The guard hook runs under python -I -S, as registered with the CLI, and still decides.
gwt = os.path.join(WORK, "wt-guard")
os.makedirs(gwt, exist_ok=True)
e._guard_session(77, "implementer", gwt, "card")
cmd = e._guard_hooks(77, ["claude", "-p"], gwt, e.cfg["providers"]["claude"])
settings = json.load(open(cmd[cmd.index("--settings") + 1], encoding="utf-8"))
hook = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
assert " -I -S " in hook, hook
# Claude Code sessions may read the reports and records their briefs name; settings and guard files stay closed.
readable = settings["permissions"]["allow"]
assert readable and all(r.startswith("Read(//") and "\\" not in r and ":" not in r for r in readable), readable
assert any(r.endswith("/.aos/reports/**)") for r in readable), readable
assert not any(r.endswith(("/.aos/**)", "/guard/**)")) for r in readable), readable


def hook_says(payload):
    p = subprocess.run(hook, input=json.dumps(payload).encode(), capture_output=True, timeout=30,
                       shell=os.name != "nt")
    return p.returncode, p.stderr.decode("utf-8", "replace")


rc, err = hook_says({"hook_event_name": "PreToolUse", "tool_name": "Read",
                     "tool_input": {"file_path": os.path.join(gwt, "a.py")}})
assert rc == 0 and not err, (rc, err)
rc, err = hook_says({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git status"}})
assert rc == 0, (rc, err)
rc, err = hook_says({"hook_event_name": "PreToolUse", "tool_name": "Write",
                     "tool_input": {"file_path": os.path.join(WORK, "outside.txt")}})
assert rc == 2 and "AOS guard" in err and "guard error" not in err, (rc, err)
rc, err = hook_says({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git push"}})
assert rc == 2 and "guard error" not in err, (rc, err)

# 7. The orchestrator's turn cap (consults and chat) saves, reads back, and the revision check still
# guards it; an old consult block is dropped on save.
d, rev = copy.deepcopy(e.cfg.data), e.cfg.rev
d["orchestrator"]["max_turns"] = 0
d["consult"] = {"same_as_orchestrator": False, "provider": "claude", "model": "claude-haiku-5-5"}
e.cfg.update(d, base_rev=rev)
assert e.cfg["orchestrator"]["max_turns"] == 0 and "consult" not in e.cfg.data, e.cfg.data.get("consult")
try:
    e.cfg.update(d, base_rev=rev)
    raise AssertionError("a stale save was accepted")
except StaleConfig:
    pass
d2 = copy.deepcopy(e.cfg.data)
d2["orchestrator"]["max_turns"] = -5
e.cfg.update(d2, base_rev=e.cfg.rev)
assert e.cfg["orchestrator"]["max_turns"] == 15, e.cfg["orchestrator"]          # out of range: the default

print("engine runtime OK")
