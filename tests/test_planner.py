"""The stage runner of New project (aos/planner.py) with a stand-in CLI: a turn, its resume, a lost conversation,
a limit, a broken reply, Stop, a restart in the middle; approval into one commit and the checkouts it must not touch;
what the guard lets a planner do; and that nothing of planning reaches another session."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "planner")
CALLS, BIN = os.path.join(WORK, "calls"), os.path.join(WORK, "bin")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(CALLS)
os.makedirs(BIN)
os.environ.update(AOS_TEST_CALLS=CALLS, AOS_SETTINGS=os.path.join(WORK, "app.json"),
                  AOS_TRUST=os.path.join(WORK, "trust.json"), PATH=BIN + os.pathsep + os.environ["PATH"])
with open(os.path.join(BIN, "claude.cmd"), "w") as f:
    f.write(f'@"{sys.executable}" "{os.path.join(HERE, "fake_planner.py")}" %*\n')

from aos import engine, guard, newproject, planform, planner, planstages  # noqa: E402

PRODUCT, ARCH, EPICS = planstages.PRODUCT, planstages.ARCHITECTURE, planstages.EPICS


def mode(name):
    with open(os.path.join(CALLS, "mode.txt"), "w") as f:
        f.write(name)


def calls():
    names = sorted((f for f in os.listdir(CALLS) if f.startswith("call-")), key=lambda x: int(x[5:-5]))
    return [json.load(open(os.path.join(CALLS, f), encoding="utf-8")) for f in names]


def wait(cond, what, timeout=40):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.05)
    raise AssertionError(f"timed out: {what}\n" + "\n".join(x["message"] for x in e.state()["events"][:12]))


def turn(text, how="ok", files=()):
    mode(how)
    sid = e.planner_send("quick", text, files)
    wait(lambda: not e.planner_busy(), "the turn")
    return e.store.get("sessions", sid)


def view():
    return e.planner_view("quick")


def stage():
    return e.wizard_record()["stages"]["quick"]


def git(*a):
    return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True).stdout.strip()


def refused(fn, *a, says=""):
    try:
        fn(*a)
    except ValueError as x:
        assert says in str(x), x
        return
    raise AssertionError(f"not refused: {a}")


def section(name, body):
    return f"## {name}\n{body}\n\n"


mark = "it is shown after a reload of the page."
GOOD = {
    PRODUCT: "# Dinners: product\n\n" + section("Summary", "A planner.") + section("Rules for every feature", "None yet.")
    + section("Week plan", f"- R-1 A week shows seven days. Pass: {mark}") + section("Not in version 1", "Sharing."),
    ARCH: "# Dinners: architecture\n\n" + "".join(section(n, b) for n, b in (
        ("Summary", "Plain web."), ("Structure", "src"), ("Commands", "- test: npm test"), ("Foundation", "One test."),
        ("Shared contracts", "None yet."), ("Conventions", "None."), ("Costs and services", "None."))),
    EPICS: "# Dinners: epics\n\n## E1 Plan one week\nOutcome: A week can be filled.\nIn: week view.\nOut: sharing.\n"
           f"Requirements: R-1\nRead: {PRODUCT}#Week plan\nDone when:\n1. Seven days show.\n2. A failed save says so.\n"}
json.dump(GOOD, open(os.path.join(CALLS, "good.json"), "w"))

repo = newproject.create(WORK, "Dinners", "Plan dinners", {"name": "t", "email": "t@t"})
e = engine.Engine(repo)
e.paused = True                       # only planning runs here
e.wizard_start({"name": "Dinners", "idea": "Plan dinners. " * 90})
refused(e.planner_send, "quick", "Start.", says="Basics")
e.wizard_basics({"path": "app", "depth": "quick", "kind": "web", "topics": {"payments": "no"}})
home = e.plan_home

# ---- the first turn, then a resumed one that is told only the message, with files and the cost of the turn alone
s = turn("Start.", files=[{"name": "../../my notes.txt", "text": "from my notebook"}])
first, v = calls()[-1], view()
assert s["status"] == "done" and s["role"] == "planner" and s["cost_usd"] == 0.1, dict(s)
assert os.path.normcase(first["cwd"]) == os.path.normcase(home) and first["env"]["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1"
assert os.path.normcase(first["env"]["TEMP"]).startswith(os.path.normcase(home)), first["env"]
argv = first["argv"]
assert argv[argv.index("--tools") + 1] == "Read,Glob,Grep,Edit,Write,WebSearch,WebFetch", argv
assert "Bash" not in " ".join(argv) and "Edit" not in argv[argv.index("--allowedTools") + 1], argv
assert "--disable-slash-commands" in argv and "--plugin-dir" not in argv
for part in ("planning coach", "# Coaching rules", "# Quick plan: web app", "Ruled out, do not ask again: payments",
             "Name: Dinners", PRODUCT, "inputs/in-my-notes.txt", "## The user's message\nStart."):
    assert part in first["prompt"], part
assert open(os.path.join(home, "inputs", "in-my-notes.txt")).read() == "from my notebook"
assert [t["who"] for t in v["turns"]] == ["you", "coach"] and v["turns"][1]["ask"]["options"] == ["Browser", "Server"]
assert v["turns"][1]["text"] == "Good start." and v["live"] is None and v["status"] == "open"
assert "# Dinners: product" in v["docs"][0]["text"] and not v["docs"][0]["sections"][0]["open"]
assert v["docs"][0]["sections"][1]["open"] and not [c for c in v["checks"] if "open" in c["text"]], v["checks"]
s = turn("You decide.")
assert calls()[-1]["prompt"] == "You decide." and "--resume" in calls()[-1]["argv"] and s["cost_usd"] == 0.1, dict(s)
kept = [(m["kind"], m["state"]) for m in e.matters() if m["state"] != "dropped"]
assert kept == [("risk", "open"), ("decision", "assumed")], kept      # one storage decision, the later one
assert git("status", "--porcelain") == "" and e.drained()

# ---- a lost conversation is asked again, fresh, by itself; so is a large one whose cache is gone
s = turn("In the browser.", "lost")
assert s["status"] == "failed" and len([t for t in view()["turns"] if t["who"] == "you"]) == 3 and "failed" not in stage()
again = calls()[-1]
assert "--resume" not in again["argv"] and "Good start." in again["prompt"] and again["prompt"].endswith("In the browser.")
e.wizard_update(lambda w: w["stages"]["quick"].update(last=time.time() - 4000, context=90000))
turn("Go on.")
assert "--resume" not in calls()[-1]["argv"]

# ---- a broken block is shown as text and not asked for again
n = len(calls())
turn("And now?", "broken")
last = view()["turns"][-1]
assert len(calls()) == n + 1 and last["text"].startswith("Good start.") and last["ask"] is None, last

# ---- failures give the message back; the limit keeps it and sends it once when the hold ends
turn("Crash.", "crash")
v = view()
assert v["failed"]["text"] == "Crash." and "something broke" in v["failed"]["reason"], v["failed"]
assert v["turns"][-1]["who"] == "coach"
turn("Wait for me.", "limit")
v = view()
assert v["pending"]["text"] == "Wait for me." and "limit" in v["pending"]["why"] and not v["failed"], v["pending"]
n = len(calls())
assert e.planner_send("quick", "And this.") == 0 and len(calls()) == n     # known before a session is paid for
mode("ok")
e.planner_tick()
assert len(calls()) == n and not e.planner_busy()
e.resume_provider("claude")
e.planner_tick()
wait(lambda: not e.planner_busy(), "the resend")
e.planner_tick()
assert calls()[-1]["prompt"].endswith("Wait for me.\n\nAnd this.") and len(calls()) == n + 1 and not view()["pending"]
e.cfg.data["planning"]["max_spend_usd"] = 0.2
refused(e.planner_send, "quick", "More.", says="limit")
e.cfg.data["planning"]["max_spend_usd"] = 20

# ---- Stop; and AOS ending in the middle of a turn
mode("slow")
sid = e.planner_send("quick", "Slowly.")
wait(lambda: view()["live"] == "Thinking aloud", "the live text")
assert e.busy() and not e.drained()
refused(e.planner_send, "quick", "Again.", says="still working")
refused(e.planner_approve, "quick", says="still working")
e.planner_stop()
wait(lambda: not e.planner_busy(), "the stop")
assert view()["failed"] == {"reason": "You stopped it.", "text": "Slowly."}
sid = e.planner_send("quick", "Restart me.")
wait(lambda: view()["live"], "the live text")
e.stop(kill_sessions=True)
wait(lambda: not e.planner_busy(), "the end")
e = engine.Engine(repo)
e.paused = True
v = view()
assert v["failed"]["text"] == "Restart me." and "restarted" in v["failed"]["reason"] and v["turns"][-1]["who"] == "coach"

# ---- approve: not with errors, not into a checkout in use, then one commit of these files alone
r = e.planner_approve("quick")
assert not r["ok"] and r["problems"] and git("rev-list", "--count", "HEAD") == "1"
turn("Finish it.", "finish")
assert view()["checks"] == [] and "failed" not in stage(), view()["checks"]


def waits(why):
    r = e.planner_approve("quick")
    assert not r["ok"] and why in r["waiting"] and why in view()["checks"][0]["text"], r
    assert git("rev-list", "--count", "HEAD") == "1" and not os.path.exists(os.path.join(repo, "docs", "planning"))


git("switch", "-q", "-c", "side")
waits("on side")
git("switch", "-q", "main")
open(os.path.join(repo, "mine.txt"), "w").write("mine")
git("add", "mine.txt")
waits("staged")
git("reset", "-q")
with e.batch_lock:
    waits("batch")
hook = os.path.join(repo, ".git", "hooks", "pre-commit")
open(hook, "w", newline="\n").write("#!/bin/sh\necho no >&2\nexit 1\n")
refused(e.planner_approve, "quick", says="git commit failed")
assert git("status", "--porcelain") == "?? mine.txt" and stage()["status"] == "open"
os.remove(hook)
e.planner_tick()                                     # the approval that waited lands by itself, beside a dirty file
assert stage()["status"] == "approved", stage()
assert git("rev-list", "--count", "HEAD") == "2" and git("log", "-1", "--format=%s") == "Planning: approve Quick plan"
files = set(git("show", "--name-only", "--format=", "HEAD").split())
assert files == {PRODUCT, ARCH, EPICS, "docs/planning/decisions.md", "docs/planning/open-matters.md"}, files
assert git("status", "--porcelain") == "?? mine.txt" and open(os.path.join(repo, PRODUCT)).read() == GOOD[PRODUCT]
assert {d["kind"] for d in e.project_docs()} == {"product", "architecture", "decisions"}
refused(e.planner_send, "quick", "More.", says="reopen")

# ---- your own edit and a newer draft: you choose, and the other text is kept
e.planner_reopen("quick")
for root, word in ((repo, "Yours."), (home, "Drafted.")):
    with open(os.path.join(root, PRODUCT), "w", newline="\n") as f:
        f.write(GOOD[PRODUCT].replace("A planner.", word))
r = e.planner_approve("quick")
assert r.get("conflict") and "Yours." in open(os.path.join(repo, PRODUCT)).read(), r
r = e.planner_approve("quick", "draft")
assert r["ok"] and "Drafted." in open(os.path.join(repo, PRODUCT)).read() and git("rev-parse", "HEAD") == r["commit"]
lost = [open(os.path.join(d, f)).read() for d, _, fs in os.walk(os.path.join(home, "replaced")) for f in fs]
assert any("Yours." in t for t in lost), lost
refused(e.planner_skip, "quick", "no", says="cannot be skipped")

# ---- the guard: documents in its home, no commands, nothing else
aosdir = os.path.dirname(home)
sess = {"role": "planner", "worktree": home, "repo": repo, "web": True, "protect": [], "read": [planstages.BUNDLE]}
P = lambda *p: os.path.join(*p)  # noqa: E731
for tool, args, ok in (
        ("Write", {"file_path": P(home, "docs", "planning", "product.md")}, True),
        ("Edit", {"file_path": "docs/ui-guide.md"}, True),
        ("Write", {"file_path": P(repo, "docs", "planning", "product.md")}, False),
        ("Write", {"file_path": P(home, ".claude", "settings.local.json")}, False),       # hooks: a way to run a program
        ("Write", {"file_path": P(home, "docs", ".claude", "x.md")}, False),
        ("Write", {"file_path": P(home, "docs", "x.py")}, False),
        ("Edit", {"file_path": P(home, "docs", "..", "stage-quick.md")}, False),
        ("NotebookEdit", {"notebook_path": P(home, "docs", "x.md")}, False),
        ("Write", {}, False),
        ("Bash", {"command": "git commit -am x"}, False), ("Bash", {"command": "ls"}, False),
        ("PowerShell", {"command": "Get-ChildItem"}, False), ("Agent", {"prompt": "x"}, False),
        ("Skill", {"skill": "x"}, False), ("mcp__any__tool", {}, False),
        ("Read", {"file_path": P(planstages.BUNDLE, "refs", "gds", "game-types.csv")}, True),
        ("Read", {"file_path": P(repo, "README.md")}, True), ("Grep", {"pattern": "x"}, True),
        ("Read", {"file_path": P(aosdir, "config.json")}, False), ("Read", {"file_path": P(WORK, "app.json")}, False),
        ("Read", {"file_path": P(repo, ".git", "config")}, False),
        ("Read", {"file_path": P(repo, ".env")}, False), ("Read", {"file_path": P(repo, "web", ".ENV.local")}, False),
        ("Read", {"file_path": P(repo, ".env.example")}, True), ("Grep", {"pattern": "KEY", "glob": ".env*"}, False),
        ("Glob", {"pattern": "docs/**/*.md"}, True), ("Glob", {"pattern": P(WORK, "**", "*")}, False),
        ("Glob", {"pattern": "../../../*"}, False),
        ("WebSearch", {"query": "x"}, True), ("WebFetch", {"url": "https://example.com/a", "prompt": "x"}, True),
        ("WebFetch", {"url": "http://127.0.0.1:8877/api/state"}, False), ("WebFetch", {"url": "http://localhost./"}, False),
        ("WebFetch", {"url": "http://127.1/"}, False), ("WebFetch", {"url": "http://[::1]:8877/"}, False)):
    why = guard.decide(sess, tool, args)
    assert (why == "") == ok, (tool, args, why)
assert guard.decide(dict(sess, web=False), "WebFetch", {"url": "https://example.com"})
assert guard.decide(dict(sess, read_only=True), "Write", {"file_path": "docs/x.md"})

# ---- nothing of planning reaches another session: its command, its request, the brief of any task type
n = len(calls())
e.paused = False
e.plan("Add a page")
wait(lambda: len(calls()) > n and not e.planning, "a plan")
e.paused = True
texts = {"plan": json.dumps(calls()[-1])}
prov = e.cfg["providers"]["claude"]
for tt in e.cfg["task_types"]:
    item = e.store.get("work_items", e.create_item("A thing", "Do it.", tt, [] if tt in ("vgac",) else ["x.txt"]))
    texts[tt] = e._implementer_brief(item, "b", "m", "cheap", "r", 0, {"cpu": 1, "ram": 1, "vram": 0}, prov)
for role in ("orchestrator", "optimizer", "implementer", "report", "reviewer"):
    texts[role] = e._role_parts(role, id=1, title="t", worktree="w", branch="b")[0]
for name, text in texts.items():
    flat = text.replace("\\\\", "/").replace("\\", "/").lower()
    for word in ("aos-planning", ".aos/plan/", "coaching rules", "planning coach", "bmad", "refs/gds"):
        assert word not in flat, (name, word)

# ---- the bundled guides are what the manifest says, and every one the table names is there
p = subprocess.run([sys.executable, os.path.join(os.path.dirname(HERE), "tools", "planning_bundle.py"), "--check"],
                   capture_output=True, text=True)
assert p.returncode == 0, p.stdout
for row in planstages.STAGES.values():
    for ref in {r for refs in row["refs"].values() for r in refs}:
        assert os.path.isfile(os.path.join(planstages.BUNDLE, "refs", ref.format(genre="puzzle"))), ref
assert planform and planner
e.stop()
print("planner: ok")
