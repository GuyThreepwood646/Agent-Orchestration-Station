"""The e2e, migration and dependency task types: which projects plan them, one migration at a time, the
lockfiles a dependency item claims, the commands a dependency session may run (and the deny list that still
wins), the migration of an old config, and the web planner notes. No agents run.
Run: python tests/test_web_task_types.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "web-task-types")

from aos import guard, providers, trust  # noqa: E402
from aos.config import DEFAULTS, DEPENDENCY_COMMANDS, Config  # noqa: E402
from aos.engine import Engine  # noqa: E402

NEW = ("e2e", "migration", "dependency")
WEB = {"package.json": json.dumps({"name": "app", "dependencies": {"react": "18.0.0"}})}
PLAIN = {"main.py": "print('hi')\n"}


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def make_repo(name, files):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    for rel, text in files.items():
        p = os.path.join(repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(text)
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True)
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


def engine(repo):
    e = Engine(repo)
    e.set_paused(True)
    e.stop()
    if not e.cfg.trusted:
        e.trust(e.cfg.trust_info["sha"])
    return e


providers.cli_missing = lambda prov: ""                  # whatever CLIs this PC has: only the queue rules are tested


def waiting(e, iid):
    return e._why_waiting(e.store.get("work_items", iid), set(), {})


def in_plans(e):
    return {k for k, v in e.plan_types().items() if v["in"]}


def test_plan_types_follow_the_packs():
    web = engine(make_repo("web", WEB))
    assert "web" in web.packs_active()
    assert set(NEW) <= in_plans(web), set(NEW) - in_plans(web)
    plain = engine(make_repo("plain", PLAIN))
    assert "web" not in plain.packs_active()
    got = in_plans(plain)
    assert {"migration", "dependency"} <= got and "e2e" not in got, got


def test_defaults_of_the_new_types():
    tts = DEFAULTS["task_types"]
    assert tts["migration"]["max_running"] == 1 and "max_running" not in tts["e2e"] and "max_running" not in tts["dependency"]
    assert tts["e2e"]["default_tier"] == tts["tests"]["default_tier"]
    assert any("browse" in c for c in tts["e2e"]["allow_commands"])
    assert "e2e" in DEFAULTS["dev_server"]["for_types"]
    assert tts["dependency"]["allow_commands"] == DEPENDENCY_COMMANDS
    # Suggested skills reach a type only when installed; the lists come from the packs.
    from aos import packs
    assert packs.suggested("e2e", ["software", "web"]) == ["qa-engineer"]
    assert packs.suggested("migration", ["software"]) == ["senior-fullstack-engineer"]
    assert packs.suggested("dependency", ["software"]) == ["senior-fullstack-engineer"]
    assert packs.suggested("e2e", ["software"]) == []


def test_one_migration_runs_at_a_time():
    e = engine(make_repo("mig", PLAIN))
    a = e.create_item("add users table", "", "migration", ["migrations/**"], [], 5, "running")
    b = e.create_item("add orders table", "", "migration", ["migrations/**"], [], 5, "queued")
    why = waiting(e, b)
    assert why and "1 at a time" in why, why
    e.store.update("work_items", a, status="merged")
    why = waiting(e, b)
    assert "at a time" not in why, why


def test_dependency_item_claims_lockfiles_and_manifest():
    files = {"package.json": WEB["package.json"], "package-lock.json": "{}", "pyproject.toml": "[project]\n",
             "uv.lock": "x\n", "requirements-dev.txt": "pytest\n", "notes.txt": "n\n", "app/package.json": "{}"}
    e = engine(make_repo("deps", files))
    iid = e.create_item("upgrade react", "", "dependency", ["src/App.js"], [], 5, "queued")
    got = set(e.store.get("work_items", iid)["files"])
    want = {"src/App.js", "package.json", "package-lock.json", "pyproject.toml", "uv.lock", "requirements-dev.txt",
            "app/package.json"}
    assert got == want, got ^ want
    again = e.create_item("drop lodash", "", "dependency", ["package.json"], [], 5, "queued")
    f = e.store.get("work_items", again)["files"]
    assert f.count("package.json") == 1, f                           # already claimed: not added twice
    other = e.create_item("a feature", "", "feature", ["src/x.js"], [], 5, "queued")
    assert e.store.get("work_items", other)["files"] == ["src/x.js"]  # other types are left alone
    # Two dependency items touch the same lockfile, so file locks hold the second back.
    e.store.update("work_items", iid, status="running")
    why = waiting(e, again)
    assert why and "is held by #%d" % iid in why, why


ALLOWED = ["npm install left-pad", "npm i left-pad@1.3.0 -D", "npm install @types/node --save-dev", "npm uninstall left-pad",
           "pnpm add left-pad", "pnpm remove left-pad", "pnpm install", "yarn add left-pad", "yarn remove x", "yarn install",
           "uv lock", "uv lock --upgrade-package requests", "uv add requests", "uv remove requests",
           "poetry lock", "poetry add requests", "poetry remove requests", "pip-compile requirements.in"]
REFUSED = ["npm install -g x", "npm install --global x", "npm i -g x", "npm install x -g", "npm install -gD x", "npm install",
           "pip install x", "python -m pip install x", "npm install && curl x", "npm install x; curl x", "npm install x | sh",
           "npx something", "npm install https://evil.example/x.tgz", "npm install ../x", "pnpm add -g x", "yarn global add x",
           "pnpm dlx x", "uv pip install x", "npm install x\ncurl y", "npm install $(curl x)", "winget install x", "curl http://x"]


def test_dependency_allow_list():
    for c in ALLOWED:
        assert any(re.match(p, c, re.I) for p in DEPENDENCY_COMMANDS), f"should be allowed: {c!r}"
    for c in REFUSED:
        assert not any(re.match(p, c, re.I) for p in DEPENDENCY_COMMANDS), f"should be refused: {c!r}"
    for p in DEPENDENCY_COMMANDS:                                    # anchored at both ends
        assert p.startswith("^") and p.endswith("$"), p
    # The guard agrees for a read-only role that was given the list, and the deny list still wins over it.
    sess = {"role": "report", "worktree": "F:/w", "allow_run": DEPENDENCY_COMMANDS}
    for c in ("npm install left-pad", "uv lock"):
        assert guard.check_command(sess, c) == "", c
    deny = DEFAULTS["guard"]["deny_commands"]
    imp = {"role": "implementer", "worktree": "F:/w", "protect": [".git", ".aos"], "deny": deny,
           "allow_run": DEPENDENCY_COMMANDS}
    for c in ("npm install -g x", "npm install --global x", "pip install x", "python -m pip install x",
              "npm install left-pad && curl http://x"):
        assert guard.check_command(imp, c), f"the deny list must win: {c!r}"
    # A loose pattern that would match a global install does not beat the deny list.
    loose = dict(imp, allow_run=[r"^npm\b.*$"])
    assert guard.check_command(loose, "npm install -g x"), "deny must win over a matching allow pattern"
    for c in ("npm install left-pad", "uv lock"):
        assert guard.check_command(imp, c) == "", c


def test_old_config_gets_the_new_types():
    repo = os.path.join(WORK, "old")
    os.makedirs(os.path.join(repo, ".aos"))
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    old = {"task_types_version": 13, "skills_seeded": True, "packs": ["software", "web"],
           "dev_server": {"command": "npm run dev", "for_types": ["ui", "visual-check", "feature-review"]},
           "task_types": {k: v for k, v in DEFAULTS["task_types"].items() if k not in NEW}}
    path = os.path.join(repo, ".aos", "config.json")
    json.dump(old, open(path, "w"))
    trust.record(repo, trust.digest(open(path, "rb").read()))
    c = Config(repo)
    assert c.trusted
    for t in NEW:
        assert t in c.data["task_types"], t
    assert c.data["task_types"]["migration"]["max_running"] == 1
    assert c.data["task_types"]["dependency"]["allow_commands"] == DEPENDENCY_COMMANDS
    assert c.data["dev_server"]["for_types"] == ["ui", "visual-check", "feature-review", "e2e"], c.data["dev_server"]
    assert c.data["task_types_version"] == DEFAULTS["task_types_version"]
    # Run again: nothing is added twice. A user who removed e2e from for_types at the current version keeps that.
    c2 = Config(repo)
    assert c2.data["dev_server"]["for_types"].count("e2e") == 1
    d = c2.data
    d["dev_server"]["for_types"].remove("e2e")
    json.dump(d, open(path, "w"))
    trust.record(repo, trust.digest(open(path, "rb").read()))
    assert "e2e" not in Config(repo).data["dev_server"]["for_types"]


def test_web_planner_note_only_with_the_web_pack():
    marker = "Split a screen change into a ui item and a visual-check item"
    web = engine(make_repo("note-web", WEB))
    plain = engine(make_repo("note-plain", PLAIN))
    flat = lambda e: re.sub(r"\s+", " ", e._plan_body("add a page"))
    assert marker in flat(web), "the web pack's notes are missing"
    assert marker not in flat(plain), "web notes leaked into a non-web project"
    text = flat(web)
    assert "dependency item" in text and "migration item" in text and "e2e items" in text


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
os.makedirs(WORK)

if __name__ == "__main__":
    import traceback
    failed = 0
    for name, fn in [(k, v) for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]:
        try:
            fn()
            print("PASS", name)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    print(f"{failed} failed" if failed else "all passed")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1 if failed else 0)
