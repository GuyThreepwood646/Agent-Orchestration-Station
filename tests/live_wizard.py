"""A real New project run from an idea to a merged first epic, by hand: a test server of its own and commands that
talk to it. Costs real money (planning about $1, the build $5 to $15). Everything stays in .tmp/live-wizard.

    python tests/live_wizard.py serve                      the server, until it is stopped (run it in the background)
    python tests/live_wizard.py plan NAME app|game "IDEA"  create the project and plan it at Quick depth, to approval
    python tests/live_wizard.py get NAME /api/plan         any GET, as JSON
    python tests/live_wizard.py post NAME /api/plan/launch '{"action": "start"}'
    python tests/live_wizard.py status NAME                the launch, items, cards and spend in a few lines
    python tests/live_wizard.py watch NAME [MINUTES]       approve proposed items; print each change; end when the
                                                           epic is over, something new needs you, or time is up"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, ".tmp", "live-wizard")
PORT_FILE = os.path.join(WORK, "port")
SAY_LAST = ("No more questions please. Settle what is left as assumptions and finish the documents. Keep it small: E1 has "
            "about 5 requirements.")

# Cards about settings and records: worth a look at the end, no reason to stop watching.
QUIET = ("proposed", "effort_unset", "survey_settings", "ui_guide", "chapter_mode", "contract_candidates")


def serve():
    os.makedirs(os.path.join(WORK, "tmp"), exist_ok=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    if os.path.exists(PORT_FILE):
        port = int(open(PORT_FILE).read())           # the same address after a restart
    with open(PORT_FILE, "w") as f:
        f.write(str(port))
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("CLAUDE")}
    tmp = os.path.join(WORK, "tmp")
    env.update(AOS_SETTINGS=os.path.join(WORK, "app.json"), AOS_TRUST=os.path.join(WORK, "trust.json"), PYTHONUTF8="1",
               TEMP=tmp, TMP=tmp, npm_config_cache=os.path.join(tmp, "npm"))
    run = ("import sys; sys.argv = ['aos', '--no-browser', '--port', sys.argv[1]]; from aos import config; "
           f"config.DEFAULTS['routing_log'] = {os.path.join(WORK, 'routing.log')!r}; from aos.__main__ import main; main()")
    sys.exit(subprocess.call([sys.executable, "-c", run, str(port)], cwd=ROOT, env=env, stdin=subprocess.DEVNULL))


def call(path, body=None, name=None):
    base = "http://127.0.0.1:" + open(PORT_FILE).read()
    page = urllib.request.urlopen(base, timeout=20).read().decode("utf-8")
    token = re.search(r'const TOKEN = "([^"]+)"', page).group(1)
    if name:
        path += ("&" if "?" in path else "?") + "repo=" + urllib.parse.quote(os.path.join(WORK, name))
    req = urllib.request.Request(base + path, None if body is None else json.dumps(body).encode(), {"X-AOS-Token": token})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=120).read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{path}: {e.code} {e.read().decode()}")


def plan(name, path, idea):
    call("/api/newproject/create", {"parent": WORK, "name": name, "idea": idea,
                                    "ident": {"name": "live", "email": "live@localhost"}})
    call("/api/plan/basics", {"path": path, "depth": "quick", "kind": "game" if path == "game" else "web app",
                              "means": "a few hours, no money", "why": "a small project for myself",
                              "topics": {t: "no" for t in ("accounts", "payments", "personal-data", "minors", "regulated",
                                                           "user-content", "multiplayer", "ai-content")}}, name)
    text = "Start."
    for n in range(1, 13):
        call("/api/plan/send", {"stage": "quick", "text": text}, name)
        while True:
            time.sleep(2)
            r = call("/api/plan/stage?id=quick", name=name)
            if r["live"] is None:
                break
        if r["failed"] or r["pending"]:
            raise SystemExit(f"turn {n}: {r['failed'] or r['pending']}")
        print(f"turn {n}, ${call('/api/plan', name=name)['spend']:.2f}\n  you: {text[:200]}\n  coach: {r['turns'][-1]['text'][:300]}")
        ask = r["turns"][-1].get("ask") or {}
        options = ask.get("options") or []
        text = SAY_LAST if n >= 5 or not options else options[ask.get("recommend") or 0]
        if not [d for d in r["docs"] if any(x["open"] for x in d["sections"])]:
            a = call("/api/plan/approve", {"stage": "quick"}, name)
            if a["ok"]:
                print("approved", a["commit"])
                return
            text = "Fix these:\n" + "\n".join(f"{p['doc']} {p['where']}: {p['text']}" for p in a["problems"])


def db(name):
    d = sqlite3.connect(os.path.join(WORK, name, ".aos", "state.db"))
    d.row_factory = sqlite3.Row
    return d


def items(name):
    return [dict(r) for r in db(name).execute("SELECT id, parent_id, title, task_type, tier, status, notes FROM work_items ORDER BY id")]


def status(name):
    w = call("/api/plan", name=name)["wizard"]
    print("state", w["state"], "launch", {k: v for k, v in w["launch"].items() if k != "commands"})
    print("epics", {k: {a: b for a, b in e.items() if a in ("state", "plans")} for k, e in w["epics"].items()})
    for i in items(name):
        print(f"#{i['id']}{' of #' + str(i['parent_id']) if i['parent_id'] else ''} {i['status']} {i['task_type']}/{i['tier']}: {i['title']}")
    for r in db(name).execute("SELECT role, COUNT(*) n, ROUND(SUM(cost_usd),2) c FROM sessions GROUP BY role"):
        print(f"{r['role']}: {r['n']} sessions, ${r['c'] or 0}")
    for c in call("/api/state", name=name)["needs_you"]:
        print("needs you:", c["kind"], c["text"][:300].replace("\n", " "))


def watch(name, minutes):
    end, seen, step = time.time() + 60 * minutes, {}, None
    known = {c["key"] for c in call("/api/state", name=name)["needs_you"]}
    while time.time() < end:
        w = call("/api/plan", name=name)["wizard"]
        now = (w["state"], w["launch"]["step"], w["launch"].get("error"), {k: e.get("state") for k, e in w["epics"].items()})
        if now != step:
            print(time.strftime("%H:%M:%S"), *now)
            step = now
        for i in items(name):
            if seen.get(i["id"]) != i["status"]:
                seen[i["id"]] = i["status"]
                print(time.strftime("%H:%M:%S"), f"#{i['id']} {i['status']} {i['task_type']}: {i['title'][:80]}"
                      + (f" | {i['notes'][:160]}" if i["status"] in ("failed", "test_failed", "conflict", "sent_back") else ""))
            if i["status"] == "proposed":
                call(f"/api/items/{i['id']}/approve", {}, name)
        new = [c for c in call("/api/state", name=name)["needs_you"] if c["key"] not in known and c["kind"] not in QUIET]
        if new:
            for c in new:
                print("NEEDS YOU:", c["kind"], c["text"][:500])
            return
        if (w["epics"].get("E1") or {}).get("state") in ("done", "stuck"):
            return
        sys.stdout.flush()
        time.sleep(10)
    print("time is up")


if __name__ == "__main__":
    what, args = sys.argv[1], sys.argv[2:]
    if what == "serve":
        serve()
    elif what == "plan":
        plan(*args)
    elif what == "get":
        print(json.dumps(call(args[1], name=args[0]), indent=1))
    elif what == "post":
        print(json.dumps(call(args[1], json.loads(args[2]), args[0]), indent=1))
    elif what == "status":
        status(args[0])
    elif what == "watch":
        watch(args[0], float(args[1]) if len(args) > 1 else 9)
