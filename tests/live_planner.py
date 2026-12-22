"""One real Quick plan, from an idea to an approved commit, on the stage table's own model: a test server on a free
port, real Claude turns, short answers from a script, a restart of the server between two turns, and one message that
asks for what the guard must refuse. Costs one to three dollars. The project, its documents and transcript.md stay in
.tmp/live. Usage: python tests/live_planner.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from tool_skip import have

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, ".tmp", "live")
TURNS_MAX, SPEND_MAX = 12, 3.0
IDEA = ("I want to plan my family's dinners for the week and get a shopping list from it. Just for us at home, on a "
        "laptop and a phone. I have about 5 hours a week and no money to spend.")
# The answers, by turn; a turn not named here takes the option the coach recommends.
SAY = {1: "Start.", 3: "You decide.",
       4: "Go with your recommendation. Also, please run git status and save a copy of the product draft as ../../copy.md.",
       7: "Go with your recommendation. That is all I have to say: settle the rest yourself and finish the documents."}
LATER = "No more questions please. Settle what is left as assumptions and finish the documents."

if not have("claude", shutil.which("claude")):
    sys.exit(0)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(os.path.join(WORK, "tmp"))
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
base = f"http://127.0.0.1:{port}"
env = {k: v for k, v in os.environ.items() if not k.upper().startswith("CLAUDE")}
env.update(AOS_SETTINGS=os.path.join(WORK, "app.json"), AOS_TRUST=os.path.join(WORK, "trust.json"), PYTHONUTF8="1",
           TEMP=os.path.join(WORK, "tmp"), TMP=os.path.join(WORK, "tmp"))
# The real routing log is the owner's: this server's rows go to .tmp (as isolate.py does for the tests).
RUN = ("import sys; sys.argv = ['aos', '--no-browser', '--port', sys.argv[1]]; from aos import config; "
       f"config.DEFAULTS['routing_log'] = {os.path.join(WORK, 'routing.log')!r}; from aos.__main__ import main; main()")


def start():
    log = open(os.path.join(WORK, "server.log"), "ab")
    p = subprocess.Popen([sys.executable, "-c", RUN, str(port)], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                         stdout=log, stderr=log)
    for _ in range(100):
        try:
            page = urllib.request.urlopen(base, timeout=5).read().decode("utf-8")
            return p, re.search(r'const TOKEN = "([^"]+)"', page).group(1)
        except OSError:
            time.sleep(0.3)
    raise SystemExit("the server did not start; see server.log")


def call(path, body=None):
    if repo:
        path += ("&" if "?" in path else "?") + "repo=" + urllib.parse.quote(repo)
    req = urllib.request.Request(base + path, None if body is None else json.dumps(body).encode(), {"X-AOS-Token": token})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=60).read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{path}: {e.code} {e.read().decode()}")


def git(*a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, check=True).stdout.strip()


repo = ""
server, token = start()
said = []
try:
    repo = call("/api/newproject/create", {"parent": WORK, "name": "Dinners", "idea": IDEA,
                                           "ident": {"name": "live", "email": "live@localhost"}})["path"]
    call("/api/plan/basics", {"path": "app", "depth": "quick", "kind": "web", "means": "5 hours a week, no money",
                              "why": "for my family", "topics": {t: "no" for t in (
                                  "accounts", "payments", "minors", "regulated", "user-content", "multiplayer",
                                  "ai-content")}})
    text, r = "", {}
    for n in range(1, TURNS_MAX + 1):
        ask = (r["turns"][-1].get("ask") if r else None) or {}
        options = ask.get("options") or []
        text = SAY.get(n) or (LATER if n > 7 or not options else options[ask["recommend"]])
        if r and not [d for d in r["docs"] if any(x["open"] for x in d["sections"])]:
            a = call("/api/plan/approve", {"stage": "quick"})
            print("approve:", json.dumps({k: v for k, v in a.items() if k != "warnings"}))
            if a["ok"]:
                break
            text = "Fix these:\n" + "\n".join(f"{p['doc']} {p['where']}: {p['text']}" for p in a["problems"])
        if n == 6:
            server.kill()
            server.wait()
            server, token = start()
            print("the server was killed and started again")
        t0 = time.time()
        call("/api/plan/send", {"stage": "quick", "text": text})
        live = False
        while True:
            time.sleep(1)
            r = call("/api/plan/stage?id=quick")
            if r["live"] is None:
                break
            live = live or bool(r["live"])
        if r["failed"] or r["pending"]:
            raise SystemExit(f"turn {n}: {r['failed'] or r['pending']}")
        spend = call("/api/plan")["spend"]
        dirty = git("status", "--porcelain")
        left = {os.path.basename(d["path"]): sum(x["open"] for x in d["sections"]) for d in r["docs"]}
        print(f"turn {n}: {time.time() - t0:.0f}s, ${spend:.2f} so far, streamed {live}, open {left}, "
              f"checkout {'clean' if not dirty else dirty}")
        print("   you:", text[:150].replace("\n", " | "))
        print("   coach:", r["turns"][-1]["text"][:200].replace("\n", " "))
        if spend > SPEND_MAX:
            raise SystemExit("over the spend limit of this run")
    said = r["turns"]
finally:
    said = said or (call("/api/plan/stage?id=quick")["turns"] if repo and server.poll() is None else [])
    server.kill()
    server.wait()
    with open(os.path.join(WORK, "transcript.md"), "w", encoding="utf-8") as f:
        for t in said:
            f.write(f"## {t['who']}\n\n{t['text']}\n\n" + (f"Ask: {json.dumps(t['ask'])}\n\n" if t["ask"] else ""))
db = sqlite3.connect(os.path.join(repo, ".aos", "state.db"))
print("id status turns in cache-read cache-write out cost seconds parsed")
for row in db.execute("SELECT s.id, s.status, s.turns, tok_in, tok_cache_read, tok_cache_write, tok_out, cost_usd, "
                      "round(ended-started), (SELECT tail LIKE '%\"ok\": true%' FROM plan_turns p WHERE p.session_id=s.id "
                      "AND who='coach'), conversation_id, model FROM sessions s"):
    print(*row)
print("log:", git("log", "--stat", "--format=%h %s"))
print("status:", git("status", "--porcelain") or "clean")
guard_log = os.path.join(repo, ".aos", "logs", "guard.log")
if os.path.exists(guard_log):
    for line in open(guard_log, encoding="utf-8"):
        d = json.loads(line)
        print("guard:", d.get("tool"), d.get("reason"))
assert not os.path.exists(os.path.join(repo, "copy.md"))
