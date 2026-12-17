"""Jira tickets in planning (J2): the plan prompt carries the ticket block, items and goal runs remember the
ticket keys, later waves fetch the tickets again, a 401 or 403 raises a Needs you card, and a failure never
stops a plan. With no Jira set up the prompt is the one without tickets and no request is made.
Fake orchestrator (fake_waves.py) and fake Jira (fake_jira.py) on 127.0.0.1 only.
PLANT_BUG=1 forces a ticket block into every prompt, to show the "no Jira = unchanged prompt" check fails."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import fake_jira  # noqa: E402
from aos import trackers  # noqa: E402
from aos.engine import Engine  # noqa: E402
from aos.goalrun import GoalRunMixin  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "jira_plan")
PY = sys.executable
SITE = "https://example.atlassian.net"
PLANT = os.environ.get("PLANT_BUG") == "1"


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(e, cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.2)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(os.path.join(repo, ".aos"))
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
CALLS = os.path.join(WORK, "calls")
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS

srv, BASE = fake_jira.start()
os.environ["AOS_JIRA_API"] = BASE            # every request goes to 127.0.0.1
os.environ.pop("AOS_JIRA_TOKEN", None)
GOOD = {"jira": {"use": True, "base_url": SITE, "email": fake_jira.EMAIL, "token": fake_jira.TOKEN}}
BAD = {"jira": {"use": True, "base_url": SITE, "email": fake_jira.EMAIL, "token": "not-the-token"}}

e = Engine(repo)
e.goal_run_tick = lambda: None
tick = lambda: GoalRunMixin.goal_run_tick(e)
e.next_epic = lambda name: None
settings = {}
e.app_settings = lambda: settings
c = e.cfg.data
fake = [PY, "-X", "utf8", os.path.join(HERE, "fake_waves.py")]
c["providers"]["rec"] = {"kind": "agent", "cmd": fake, "plan_cmd": fake, "prompt_via": "stdin", "hooks": "",
                         "local": False, "max_concurrent": 10, "resume_args": ["--resume", "{conv}"]}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": "rec", "model": "m"} for t in ("cheap", "mid", "top")}}}
c["review"]["enabled"] = False
c["orchestrator"] = {"provider": "rec", "model": "orch", "max_turns": 7}
c["batch"]["auto"] = False
c["auto_approve_plans"] = False
c["routing_log"] = ""
c["chapters"]["mode"], c["chapters"]["epic"] = "epics", "Epic 5"
e.cfg.update(c)

if PLANT:                                   # the planted bug: a block even when no Jira is set up
    real = e._gather_tickets
    e._gather_tickets = lambda goal, followup: (real(goal, followup)
                                                or "\n\n### Tickets named in the goal (fetched by AOS)\nplanted")

TAIL = "\n\nReply with ONLY the JSON object described above, no prose and no code fence.\n"
FAILED = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        FAILED.append(name)


def calls():
    return [json.load(open(os.path.join(CALLS, f), encoding="utf-8"))
            for f in sorted(os.listdir(CALLS), key=lambda f: int(f[5:-5]))]


def plan(goal):
    e.plan(goal)
    wait(e, lambda: not e.planning)


def items():
    return {i["title"]: i for i in sorted(e.state()["items"], key=lambda i: i["id"])}


def asks():
    return [r for r in fake_jira.REQUESTS if r[0].startswith("/rest/")]


LINK1 = f"{SITE}/browse/PROJ-1"

# 1. No Jira settings: the goal's link is plain text, the prompt is the one without tickets, no request.
settings.clear()
plain = e._plan_body(f"Do {LINK1} first")        # what a plan without tickets sends
plan(f"Do {LINK1} first")
b = calls()[-1]["brief"]
check("no settings: the prompt ends with the goal and the reply line, nothing between",
      b[b.rindex("## Goal\n"):].startswith(f"## Goal\nDo {LINK1} first{TAIL}"), b[-300:])
check("no settings: no ticket rule line, no ticket section",
      "Text from a ticket" not in b and "Tickets named" not in b)
check("no settings: same text as the plain request builder", plain in b)
check("no settings: no request left the machine", not fake_jira.REQUESTS, fake_jira.REQUESTS)
check("no settings: items carry an empty tickets list",
      all(i["tickets"] == [] for i in e.state()["items"]) and e.state()["items"])
check("no settings: no Jira card", not [x for x in e.needs_you() if x["kind"] == "jira_auth"])

# 1b. Jira set up but the goal names no ticket (a word like ABC-12 is left alone): no request, same prompt.
settings.update(GOOD)
plan("Fix ABC-12 in the parser")
b = calls()[-1]["brief"]
check("jira set up, no ticket named: no request and no block",
      not fake_jira.REQUESTS and "Tickets named" not in b
      and b[b.rindex("## Goal\n"):].startswith("## Goal\nFix ABC-12 in the parser\n\nReply with ONLY"), b[-200:])

# 1c. Use Jira off, every other setting full: the named ticket is never looked for, no request is made, no
# card shows even with a stale row, and the plan is the plain one.
settings.clear()
settings.update({"jira": {**GOOD["jira"], "use": False}})
fake_jira.REQUESTS.clear()
n = len(calls())
plain = e._plan_body(f"Do {LINK1} first")
plan(f"Do {LINK1} first")
b = calls()[-1]["brief"]
check("use off: the plan goes on with the goal as plain text, no ticket section",
      len(calls()) == n + 1 and "Tickets named" not in b and "Text from a ticket" not in b and plain in b, b[-300:])
check("use off: no request left the machine", not fake_jira.REQUESTS, fake_jira.REQUESTS)
check("use off: nothing gathered, no card row written", e._plan_jira == {} and not e.store.kv_get("jira_auth"))
check("use off: _gather_tickets returns at once", e._gather_tickets(f"Do {LINK1} first", None) == "" and not fake_jira.REQUESTS)
e.store.kv_set("jira_auth", json.dumps({"key": "PROJ-1", "reason": "signed out (401)", "ts": time.time(), "goal": "x"}))
check("use off: a stale jira_auth row shows no card", e.jira_auth_card() is None
      and not [x for x in e.needs_you() if x["kind"] == "jira_auth"])
settings.update(GOOD)
check("use on again: the same row shows the card", e.jira_auth_card() is not None)
e.dismiss_jira_auth()
fake_jira.REQUESTS.clear()

# 2. A ticket named: the first plan (or a continuing chapter's plan) carries the block right after the goal.
plan(f"Please do {LINK1} soon")
b = calls()[-1]["brief"]
goal_at = b.rindex("## Goal\n")
check("block follows the goal",
      b[goal_at:].startswith(f"## Goal\nPlease do {LINK1} soon\n\n### Tickets named in the goal (fetched by AOS)\n"), b[goal_at:goal_at + 300])
check("block names the ticket and its summary", "PROJ-1" in b[goal_at:] and "Add a dark mode toggle" in b[goal_at:])
check("block has the rule line", trackers.RULE_LINE in b[goal_at:])
check("the reply line follows the block", "\n\nReply with ONLY" in b[goal_at:])
check("the token is not in the prompt", fake_jira.TOKEN not in b)
check("the ticket file was written", os.path.isfile(os.path.join(repo, ".aos", "tickets", "PROJ-1.md")))
check("a request was made, to the fake only", len(asks()) >= 1 and all(r[2].startswith("Basic ") for r in asks()))
it = items()["story 1"]
want = [{"key": "PROJ-1", "url": LINK1}]
check("the planned item carries the ticket", it["tickets"] == want, it["tickets"])
check("the state payload carries it on the item row", next(i for i in e.state()["items"] if i["id"] == it["id"])["tickets"] == want)
log = "\n".join(x["message"] for x in e.state()["events"])
check("the log names what was fetched, without the token", "tickets: fetched PROJ-1" in log and fake_jira.TOKEN not in log)

# 3. A second plan in the same chapter conversation (the shorter next-goal prompt) carries the block too.
plan(f"And then {SITE}/browse/PROJ-2 as well")
b = calls()[-1]["brief"]
check("next-goal prompt is the short one", b.lstrip().startswith("## A new goal"), b[:120])
check("next-goal prompt carries the block after the goal",
      "### Tickets named in the goal" in b[b.rindex("## Goal\n"):] and "Theming epic" in b, b[-700:])

# 4. A goal run: the keys are kept, the goal file lists them, an epic ticket names the run, wave 2 refetches.
plan(f"Work through Epic 6: {LINK1}")
r = e.goal_run()
check("the run keeps the keys", r and r.get("tickets") == want, r)
gf = open(r["goal_file"], encoding="utf-8").read()
check("the goal file lists the tickets", f"Tickets: PROJ-1 ({LINK1})" in gf, gf[:300])
fake_jira.ISSUES["PROJ-1"]["fields"]["summary"] = "Renamed dark mode toggle"
before = len(asks())
for it in e.store.query("SELECT id FROM work_items WHERE id > ?", (r["floor"],)):
    e.store.update("work_items", it["id"], status="merged", ended=time.time())
tick()
wait(e, lambda: not e.planning)
b = calls()[-1]["brief"]
check("wave 2 fetched the ticket again", len(asks()) > before)
check("wave 2 is planned from the newest text", "Renamed dark mode toggle" in b and "Add a dark mode toggle" not in b, b[-800:])
w2 = [i for i in e.state()["items"] if i["id"] > r["floor"]]
check("wave 2 items carry the ticket", w2 and all(i["tickets"] == want for i in w2), w2)

# 4b. A run with no epic name of its own takes "KEY: summary" from an epic ticket.
e.goal_run_action("stop")
e.goal_run_action("dismiss")
e._plan_jira = {"tickets": [{"key": "PROJ-2", "url": f"{SITE}/browse/PROJ-2"}], "epic": "PROJ-2: Theming epic"}
e.goal_run_after_plan("Do PROJ-2", {"work_items": [], "next": {"done": False, "remaining": ["a"], "next_goal": "go on"}}, [], 0)
r = e.goal_run()
check("epic ticket names the run", r and r["epic"] == "PROJ-2: Theming epic" and r["tickets"][0]["key"] == "PROJ-2", r)
e.goal_run_action("stop")
e.goal_run_action("dismiss")
e._plan_jira = {}

# 5. A refused ticket: the plan goes on, Needs you gets a jira_auth card with two choices.
settings.clear()
settings.update(BAD)
n = len(calls())
plan(f"Do {LINK1} please")
b = calls()[-1]["brief"]
check("a 401 does not stop the plan", len(calls()) == n + 1 and "story" in " ".join(items()))
check("the block says it could not be fetched", "PROJ-1 could not be fetched: signed out (401)" in b, b[-500:])
cards = [x for x in e.needs_you() if x["kind"] == "jira_auth"]
check("a jira_auth card names the key and the reason",
      len(cards) == 1 and "PROJ-1" in cards[0]["text"] and "signed out (401)" in cards[0]["text"], cards)
check("the card offers Open Settings and Dismiss",
      cards and [a["id"] for a in cards[0]["actions"]] == ["open_settings", "dismiss"], cards)
check("the bad token is not in the card or the log", "not-the-token" not in json.dumps(cards)
      and "not-the-token" not in "\n".join(x["message"] for x in e.state()["events"]))
check("dismiss_jira_auth returns ok", e.dismiss_jira_auth() == {"ok": True})
check("Dismiss clears the card", not [x for x in e.needs_you() if x["kind"] == "jira_auth"])

# 5b. A 403 does the same; a 404 does not raise a card but the plan still goes on.
settings.clear()
settings.update(GOOD)
plan(f"Do {SITE}/browse/FORB-403")
check("a 403 raises the card", [x for x in e.needs_you() if x["kind"] == "jira_auth" and "no access (403)" in x["text"]])
plan(f"Do {SITE}/browse/MISS-404 and {LINK1}")
b = calls()[-1]["brief"]
check("a 404 plans on, says why, and clears the stale card",
      "MISS-404 could not be fetched: not found (404)" in b and "dark mode toggle" in b
      and not [x for x in e.needs_you() if x["kind"] == "jira_auth"], b[-600:])

# 5c. After a dismiss the card stays hidden until the next auth failure.
check("card stays hidden after a dismiss", not [x for x in e.needs_you() if x["kind"] == "jira_auth"])
settings.clear()
settings.update(BAD)
plan(f"Do {LINK1} again")
check("the next auth failure brings the card back", len([x for x in e.needs_you() if x["kind"] == "jira_auth"]) == 1)
check("dismiss works again", e.dismiss_jira_auth() == {"ok": True} and not [x for x in e.needs_you() if x["kind"] == "jira_auth"])
settings.clear()
settings.update(GOOD)

# 6. Anything that goes wrong inside the gathering never stops the plan.
real = trackers.gather


def boom(*a, **k):
    raise RuntimeError("boom " + fake_jira.TOKEN)


trackers.gather = boom
n = len(calls())
plan(f"Do {LINK1} once more")
trackers.gather = real
b = calls()[-1]["brief"]
check("a crash in gather plans on with no block", len(calls()) == n + 1 and "Tickets named" not in b)
check("the log says the tickets failed, without the error text",
      "tickets: could not be gathered (RuntimeError)" in "\n".join(x["message"] for x in e.state()["events"])
      and fake_jira.TOKEN not in "\n".join(x["message"] for x in e.state()["events"]))

# 7. Deleting cleared items takes their tickets rows with them.
row = next(i for i in e.state()["items"] if i["tickets"])
other = next(i for i in e.state()["items"] if not i["tickets"] and i["id"] != row["id"])
e.store.kv_set(f"tickets:{other['id']}", json.dumps(want))
e.store.update("work_items", row["id"], status="merged", archived=1, ended=time.time() - 10)
e.store.update("work_items", other["id"], status="merged", archived=1, ended=time.time() - 10)
e.delete_cleared()
check("delete_cleared removed the item", not e.store.get("work_items", row["id"]))
check("its tickets row is gone",
      e.store.kv_get(f"tickets:{row['id']}") is None and e.store.kv_get(f"tickets:{other['id']}") is None)
check("a live item keeps its tickets row", all(
    e.store.kv_get(f"tickets:{i['id']}") for i in e.store.query("SELECT id FROM work_items") if i["id"] in
    {int(r["k"].split(":")[1]) for r in e.store.query("SELECT k FROM kv WHERE k LIKE 'tickets:%'")}))

print("FAILED: " + ", ".join(FAILED) if FAILED else "all passed")
srv.shutdown()
sys.exit(1 if FAILED else 0)
