"""AOS waits on VGAC for a vgac session: the session starts its builds and ends its turn with
"VGAC_WAIT: <ids>", the item waits without holding a session, a second item waits while VGAC already holds
max_pending_builds, AOS resumes the item when a build stops on a problem (once per stop, not every poll) and
again when all finish, keeps
one build-state section in the brief, keeps waiting (and says why) while VGAC does not answer, and the final
turn reports as usual. A stand-in VGAC answers /api/health and /api/assets/<id>."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "vgac-wait-test")
PY = sys.executable
A1, A2 = "aaaaaaaa-0000-4000-8000-000000000001", "bbbbbbbb-0000-4000-8000-000000000002"
STATES = {A1: "running", A2: "running"}


class Fake(BaseHTTPRequestHandler):
    stage = "mesh"

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/api/health":
            body = {"ok": True}
        elif self.path.startswith("/api/assets/") and self.path.rsplit("/", 1)[-1] in STATES:
            aid = self.path.rsplit("/", 1)[-1]
            body = {"id": aid, "name": "fox" if aid == A1 else "owl",
                    "autopilot": {"status": STATES[aid], "stage": Fake.stage,
                                  "reason": "a check failed" if STATES[aid] == "paused" else None}}
        else:
            self.send_response(404)
            self.end_headers()
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(e, cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
open(os.path.join(repo, "a.py"), "w").write("# a\n")
for a in (["init", "-q", "-b", "main"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "i"]):
    subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)

srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_port}"

# The stand-in session: starts both builds, fixes the one that stopped, then reports.
runs = os.path.join(WORK, "runs.txt")
script = os.path.join(WORK, "fake_session.py")
open(script, "w").write(f"""import sys
brief = sys.stdin.read()
open({runs!r}, "a").write(("fox" if "make a fox" in brief else "other") + "\\n")
if "Every build finished" in brief:
    print("Report: fox and owl are built.")
elif "stopped and need you" in brief:
    print("Fixed the owl and started it again.\\nVGAC_WAIT: {A2}")
else:
    print("Started both.\\n\\nVGAC_WAIT: `{A1}` `{A2}`")
""")
cmd = [PY, script]

e = Engine(repo)
c = e.cfg.data
v = {"provider": "fake-vgac", "model": "v"}
c["providers"]["fake-vgac"] = {"kind": "agent", "cmd": cmd, "plan_cmd": cmd, "prompt_via": "stdin", "local": False,
                               "max_concurrent": 10}
c["task_types"] = {"vgac": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "produces": "report",
                            "max_running": 1, "max_pending_builds": 2,
                            "needs_service": {"name": "VGAC", "url": url + "/api/health"},
                            "tiers": {"cheap": v, "mid": v, "top": v}}}
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
c["autonomy"]["consult_orchestrator"] = False
e.cfg.update(c)
e._last_vgac_poll = time.time() + 10 ** 6          # this test polls by hand

# 1. The session starts its builds and ends its turn: the item waits on VGAC, holding no session.
fox = e.create_item("make a fox and an owl", task_type="vgac")
wait(e, lambda: e.store.get("work_items", fox)["status"] == "waiting_vgac")
w = json.loads(e.store.kv_get(f"vgac_wait:{fox}"))
assert w["assets"] == [A1, A2], w
assert os.path.isdir(json.loads(w["resume"])["worktree"])
assert not [s for s in e.store.query("SELECT * FROM sessions") if s["status"] == "running"]
assert e.vgac_pending_builds() == 2

# 2. Another vgac item waits while VGAC holds max_pending_builds builds (max_running alone would let it start).
cat = e.create_item("make a cat", task_type="vgac")
why = e._why_waiting(e.store.get("work_items", cat), set(), {})
assert "VGAC already has 2 builds" in why, why

# 3. One finished, one still running: still waiting, and it says how far along.
STATES[A1] = "done"
e.poll_vgac_waits()
it = e.store.get("work_items", fox)
assert it["status"] == "waiting_vgac" and it["notes"] == "Waiting for VGAC: 1 of 2 build(s) finished", it["notes"]

# 4. VGAC stops answering: the item keeps waiting and says why.
e.cfg.data["task_types"]["vgac"]["needs_service"]["url"] = "http://127.0.0.1:9/api/health"
e.poll_vgac_waits()
it = e.store.get("work_items", fox)
assert it["status"] == "waiting_vgac" and "not answering" in it["notes"], it["notes"]
e.cfg.data["task_types"]["vgac"]["needs_service"]["url"] = url + "/api/health"

# 5. A build stops on a problem: the same conversation continues at once with each build's state, fixes it
# and waits again on the one build left.
STATES[A2] = "paused"
e.poll_vgac_waits()
it = e.store.get("work_items", fox)
assert it["status"] == "queued" and json.loads(it["resume"])["worktree"], it["status"]
assert f"- owl ({A2}): paused at mesh. a check failed" in it["description"], it["description"]
wait(e, lambda: e.store.get("work_items", fox)["status"] == "waiting_vgac"
     and (json.loads(e.store.kv_get(f"vgac_wait:{fox}") or "null") or {}).get("assets") == [A2])
assert json.loads(e.store.kv_get(f"vgac_wait:{fox}"))["assets"] == [A2]

# 5b. The build is still stopped as the session was told: no new run (that looped every poll before), the
# item waits and asks the user, in its note and on the needs-you list.
e.poll_vgac_waits()
e.poll_vgac_waits()
it = e.store.get("work_items", fox)
assert it["status"] == "waiting_vgac" and it["notes"].startswith("Needs you in VGAC: owl is paused at mesh"), it["notes"]
assert [n for n in e.needs_you() if n["kind"] == "vgac_held" and n["item"] == fox], e.needs_you()
assert open(runs).read().split().count("fox") == 2, open(runs).read()

# 5c. It stops somewhere else: that is news, and the session is told.
Fake.stage = "rig"
e.poll_vgac_waits()
it = e.store.get("work_items", fox)
assert it["status"] == "queued" and f"- owl ({A2}): paused at rig" in it["description"], it["description"]
wait(e, lambda: e.store.get("work_items", fox)["status"] == "waiting_vgac")
e.poll_vgac_waits()
assert e.store.get("work_items", fox)["status"] == "waiting_vgac"
assert open(runs).read().split().count("fox") == 3, open(runs).read()

# 6. All finished: it continues once more and reports; the brief holds one build-state section, not two.
STATES[A2] = "done"
e.poll_vgac_waits()
desc = e.store.get("work_items", fox)["description"]
assert desc.count("## VGAC builds (from AOS)") == 1 and "Every build finished." in desc, desc
wait(e, lambda: e.store.get("work_items", fox)["status"] == "reported")
assert "fox and owl are built" in e.store.get("work_items", fox)["review"]
assert open(runs).read().split().count("fox") == 4, open(runs).read()

# 7. Cancelling a waiting item takes its worktree away.
STATES[A1] = STATES[A2] = "running"
wait(e, lambda: e.store.get("work_items", cat)["status"] == "waiting_vgac")
wt = json.loads(json.loads(e.store.kv_get(f"vgac_wait:{cat}"))["resume"])["worktree"]
assert os.path.isdir(wt)
e.item_action(cat, "cancel")
assert e.store.get("work_items", cat)["status"] == "cancelled" and not os.path.isdir(wt)
assert e.vgac_pending_builds() == 0

srv.shutdown()
print("OK")
