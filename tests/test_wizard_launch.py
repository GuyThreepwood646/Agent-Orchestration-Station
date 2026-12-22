"""From the approved plan to the build (aos/wizlaunch.py), without agents or Unity: every launch step stopped before
it could be noted and run again repeats nothing, a failed foundation has its card and Try again works, a half-made
Unity project is completed, and later epics stay out of the first one's goal run."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "wizlaunch")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)
os.environ.update(AOS_SETTINGS=os.path.join(WORK, "app.json"), AOS_TRUST=os.path.join(WORK, "trust.json"))

from aos import engine, newproject, planform, planstages, wizlaunch  # noqa: E402

PRODUCT, ARCH, EPICS, BRIEF = planstages.PRODUCT, planstages.ARCHITECTURE, planstages.EPICS, planstages.DESIGN_BRIEF


def section(name, body):
    return f"## {name}\n{body}\n\n"


def documents(game):
    mark = "it is shown after a reload of the page."
    product = ["Summary", "Rules for every feature"] + (["Core loop"] if game else [])
    out = {
        PRODUCT: f"# Dinners: {'game design' if game else 'product'}\n\n" + "".join(section(n, "None yet.") for n in product)
        + section("Week plan", f"- R-1 A week shows seven days. Pass: {mark}")
        + section("Shopping list", f"- R-2 A list is made. Pass: {mark}") + section("Not in version 1", "Sharing."),
        ARCH: "# Dinners: architecture\n\n" + "".join(section(n, b) for n, b in (
            ("Summary", "Plain."), ("Structure", "src"),
            ("Commands", "- unity: 6000.0.1f1\n- unity folder: game" if game else
             "- test: npm test\n- install: npm ci\n- dev: npm run dev -- --port {port}\n- url: http://127.0.0.1:{port}/"),
            ("Foundation", "One test and FOUNDATION WORDS."),
            ("Shared contracts", "None yet." if game else "- types | Week types | owner: src | used by: src/ui | files: src/week.ts"),
            ("Conventions", "None."), ("Costs and services", "None."))),
        EPICS: "# Dinners: epics\n\n## E1 Plan one week\nOutcome: A week can be filled.\nIn: week view.\nOut: sharing.\n"
               f"Requirements: R-1\nRead: {PRODUCT}#Week plan\nDone when:\n1. Seven days show.\n2. A failed save says so.\n\n"
               "## E2 Shopping list\nOutcome: The week becomes a list.\nRequirements: R-2\n"}
    if game:
        out[BRIEF] = planstages.template_text(BRIEF, "game", "quick").replace("<!-- open -->\n", "").replace("<Name>", "Lamp")
    return out


def project(name, game=False):
    repo = newproject.create(WORK, name, "Plan dinners", {"name": "t", "email": "t@t"})
    e = engine.Engine(repo)
    e.paused = True
    e._last_chapter_tick = float("inf")      # only this test ticks: the scheduler's own tick would run a step beside it
    e.wizard_start({"name": name, "idea": "Plan dinners"})
    e.wizard_basics({"path": "game" if game else "app", "depth": "quick", "kind": "x"})
    for rel, text in documents(game).items():
        path = os.path.join(repo, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    git(e, "add", "docs")
    git(e, "commit", "-q", "-m", "plan")
    e.wizard_update(lambda w: w["stages"].update(quick={"status": "approved"}))
    return e


def git(e, *a):
    return subprocess.run(["git", "-C", e.repo, *a], check=True, capture_output=True, text=True).stdout.strip()


def launch(e):
    return e.wizard_record()["launch"]


def tick(e):
    e.wizard_tick()
    return launch(e)["step"]


def stopped_before_noting(e, step):
    """Run the step twice as if AOS was stopped each time before it could write down that the step was done."""
    assert launch(e)["step"] == step, launch(e)
    e._launch_next = lambda s: e.wizard_update(lambda w: w.update(state="planning"))      # ends the tick's loop
    for _ in range(2):
        e.wizard_tick()
        assert not launch(e)["error"], launch(e)
        e.wizard_update(lambda w: w.update(state="launching"))
    del e._launch_next


def refused(fn, *a, says=""):
    try:
        fn(*a)
    except ValueError as x:
        assert says in str(x), x
        return
    raise AssertionError(f"not refused: {a}")


def count(e, sql="1=1"):
    return e.store.query(f"SELECT COUNT(*) n FROM work_items WHERE {sql}")[0]["n"]


# ---- web: what the launch page is told, and what blocks it
e = project("Dinners")
view = e.wizard_plan_view()
assert view["preview"]["commands"] == {"test": "npm test", "install": "npm ci", "dev": "npm run dev -- --port {port}",
                                       "url": "http://127.0.0.1:{port}/"} and view["preview"]["models"]["Review"], view["preview"]
risk = e.matter_add("risk", "Storage is not chosen", due="design", blocking=True)
loose = e.matter_add("assumption", "One household", due="launch")
later = e.matter_add("risk", "Amounts may not add up", due="E2", blocking=True)
refused(e.wizard_launch, "start", says="Storage")
e.matter_set(risk, "done")
assert e.wizard_launch("start") == {"step": "docs"}
refused(e.wizard_launch, "start", says="already launching")
assert e.store.get("plan_matters", loose)["state"] == "assumed"

# ---- each quick step, twice
asked = []
e.plan = lambda goal, *a: asked.append(goal)
for step in ("docs", "packs", "engine", "config"):
    stopped_before_noting(e, step)
    e._launch_next(step)
assert git(e, "log", "--format=%s").splitlines().count("Planning: approve the register") == 1 and not git(e, "status", "--porcelain")
assert "One household" in git(e, "show", "HEAD:docs/planning/decisions.md")
assert e.cfg["test_command"] == "npm test" and e.cfg["worktree_setup"]["install_in"] == ["integration"] and e.cfg.trusted
assert e.cfg.data["packs"] == ["software", "web"], e.cfg.data["packs"]

# ---- the foundation: one item, its card when it fails, Try again
stopped_before_noting(e, "foundation")
e.wizard_update(lambda w: w["launch"].update(item=None))         # stopped between making it and noting its id
assert tick(e) == "foundation" and count(e) == 1
item = e.store.get("work_items", launch(e)["item"])
assert item["status"] == "queued" and item["task_type"] == "build-config" and item["files"] == ["**"], dict(item)
assert "FOUNDATION WORDS" in item["description"] and "npm ci" in item["description"] and len(item["description"]) <= 4000
assert e.item_docs(item) == [ARCH + "#Conventions"], e.item_docs(item)
e.store.update("work_items", item["id"], status="failed", notes="npm was not found")
tick(e)
card = next(c for c in e.needs_you() if c["kind"] == "wizard_launch")
assert "npm was not found" in card["text"] and (card["act"], card["decline"]) == ("retry", "by_hand"), card
e.wizard_launch("retry")
assert tick(e) == "foundation" and not launch(e)["error"] and count(e) == 2
again = e._latest_attempt(item["id"])
assert again["id"] != item["id"] and again["status"] == "queued", dict(again)
e.store.update("work_items", again["id"], status="merged")
os.makedirs(os.path.join(e.repo, "src"))
with open(os.path.join(e.repo, "src", "tokens.css"), "w") as f:
    f.write(":root {}\n")
git(e, "add", "src")
git(e, "commit", "-q", "-m", "foundation")

# ---- contracts, installs, one survey
assert tick(e) == "settle"
stopped_before_noting(e, "settle")
assert count(e, "task_type='survey'") == 1
assert {c["name"]: c["files"] for c in e.contracts_list()} == {
    "Project plan": ["docs/planning/*.md"], "Week types": ["src/week.ts"], "Design tokens": ["src/tokens.css"]}
assert e.cfg["worktree_setup"]["install_in"] == ["work", "lane", "integration"] and "{port}" in e.cfg["dev_server"]["command"]
e.store.update("work_items", launch(e)["survey"], status="failed")          # a survey that fails does not stop it

# ---- the first epic: asked for once, again after a restart, and a failed plan has its card
assert tick(e) == "epic" and len(asked) == 1 and asked[0].startswith("E1 Plan one week. A week can be filled."), asked
goal = asked[0]
e.planning = True
tick(e)
assert len(asked) == 1
e.planning, e._epic_asked = False, ""                             # AOS was stopped while it planned
tick(e)
assert len(asked) == 2
tick(e)                                                           # this time the plan ended with nothing
assert "plan for E1 failed" in launch(e)["error"] and len(asked) == 2
e.wizard_launch("retry")
tick(e)
assert len(asked) == 3 and not launch(e)["error"]

# ---- its plan lists later epics as left: they stay out, and the goal counts as planned in full
ids = [e.create_item(f"part {n}", files=[f"p{n}"]) for n in range(3)]
for i in ids:
    e.store.update("work_items", i, plan_id="p1", plan_goal=" ".join(goal.split()))
nxt = {"done": False, "remaining": ["E2 Shopping list"], "next_goal": "Plan E2 Shopping list", "epic": "E1"}
e.goal_run_after_plan(goal, {"next": nxt}, ids, 0, plan_id="p1")
assert e.goal_run() is None and e.wizard_record()["epics"]["E1"]["plans"] == ["p1"], e.goal_run()
mixed = e.wizard_next(goal, {"done": False, "remaining": ["E1: move a dish", "E2 Shopping list"], "next_goal": "Plan E1's move"})
assert mixed["remaining"] == ["E1: move a dish"] and mixed["next_goal"] and mixed["done"] is False, mixed
own = {"done": False, "remaining": ["E2"], "next_goal": "E2"}
assert e.wizard_next("another goal of the user's", own) is own
assert tick(e) == "" and e.wizard_record()["state"] == "building"

# ---- the epic is over when its items and its goal check are; the matter for the next one asks then, and can wait
matter = lambda: [c for c in e.wizard_needs() if c["kind"] == "wizard_matter"]  # noqa: E731
assert e.wizard_epic_state("E1") == "building" and not matter()
for i in ids:
    e.store.update("work_items", i, status="merged")
assert e.wizard_epic_state("E1") == "building"                   # its goal check has not run yet
e._save_checks({})
e.wizard_tick()
assert e.wizard_record()["epics"]["E1"]["state"] == "done" and e.wizard_view()["epic"] == "E2"
assert [c["matter"] for c in matter()] == [later] and "later" in [a["id"] for a in matter()[0]["acts"]]
assert e.matter_later(later) == "release" and not matter() and e.store.get("plan_matters", later)["state"] == "later"
refused(e.wizard_epic, "E2", "start", says="outline")

# ---- Unity: made once; one that was cut off is opened, which completes it; its own ignore rules; its check
g = project("Lamp", game=True)
fake = os.path.join(WORK, "unity.py")
with open(fake, "w") as f:
    f.write("import os, sys\na = sys.argv\nopen(os.path.join(os.path.dirname(__file__), 'unity.log'), 'a').write(a[4] + '\\n')\n"
            "p = a[5]\nfor d in ('Assets', 'Library', 'ProjectSettings'):\n    os.makedirs(os.path.join(p, d), exist_ok=True)\n"
            "    open(os.path.join(p, d, 'x.txt'), 'w').write('x')\n"
            "open(os.path.join(p, 'ProjectSettings', 'ProjectVersion.txt'), 'w').write('m_EditorVersion: 6000.0.1f1')\n"
            "sys.exit(1 if a[4] == '-createProject' else 0)\n")
with open(os.path.join(WORK, "Unity.cmd"), "w") as f:
    f.write(f'@"{sys.executable}" "{fake}" %*\n')
g._unity_editor = lambda want="": (os.path.join(WORK, "Unity.cmd"), "6000.0.1f1")
g._fits_tool = lambda need: (True, None, "")
g.wizard_launch("start")


def until_engine(cond):
    end = time.time() + 40
    while not cond():
        assert time.time() < end, launch(g)
        tick(g)
        time.sleep(0.1)


until_engine(lambda: launch(g)["error"])
assert "exit 1" in launch(g)["error"] and "licence" in launch(g)["error"], launch(g)
g.wizard_launch("retry")
until_engine(lambda: launch(g)["step"] == "foundation")
assert open(os.path.join(WORK, "unity.log")).read().split() == ["-createProject", "-projectPath"]
files = git(g, "ls-files", "game").splitlines()
assert "game/.gitignore" in files and "game/ProjectSettings/ProjectVersion.txt" in files and "game/Library/x.txt" not in files, files
assert g.cfg["batch_checks"] == [wizlaunch.UNITY_TESTS] and g.cfg["tools"]["unity"]["project_path"] == "game"
item = g.store.get("work_items", launch(g)["item"])
assert item["task_type"] == "unity-editor" and item["files"] == ["game/**", ".gitignore"], dict(item)
assert not planform.commands(g._plan_text(ARCH))["test"]
json.dumps(g.wizard_plan_view())
print("ok")
sys.stdout.flush()
os._exit(0)
