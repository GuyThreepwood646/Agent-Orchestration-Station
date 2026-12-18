"""The workspace map and the contracts between members: the card, the map item's brief, MAP.md in the workspace
records, the candidates, contracts.json, and what member items are told and held on. A fake agent.
Run: python tests/test_workspace_map.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import copy
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "workspace-map")


def force(fn, path, _):
    os.chmod(path, 0o700)       # git marks object files read-only on Windows
    fn(path)


if os.path.isdir(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")
DUMP = os.path.join(WORK, "dump")
MODE = os.path.join(WORK, "mode.txt")
os.environ["AOS_TEST_DUMP"] = DUMP

import aos.app as appmod  # noqa: E402
from aos import config, contracts, survey  # noqa: E402
from aos.workspace import Workspace  # noqa: E402

GOOD = """# Workspace map
## Members
- backend: the API (`backend:api.py:1`).
- ui: the client (`ui:client.js:1`).

## How they connect
- MAP-MARKER POST /api/saves is defined at `backend:api.py:1` and called at `ui:client.js:1`.

## Candidate contracts
```json
[{"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["ui"], "files": ["backend:api.py:1"],
  "evidence": "ui:client.js:1 calls it", "change": "with-users"}]
```
"""

AGENT = r'''import os, subprocess, sys
brief = sys.stdin.read()
kind = "map" if "Map the workspace" in brief and "## Review rules" not in brief else \
    "review" if "## Review rules" in brief else "work"
dump = os.environ["AOS_TEST_DUMP"]
os.makedirs(dump, exist_ok=True)
with open(os.path.join(dump, "%02d-%s-%d.txt" % (len(os.listdir(dump)), kind, os.getpid())), "w",
          encoding="utf-8") as f:
    f.write(brief)
if kind == "map":
    mode = open(MODE_FILE).read().strip()
    print("I looked around." if mode == "bad" else GOOD_MAP)
elif kind == "review":
    print('{"verdict": "accept", "summary": "Looks right.", "findings": []}')
else:
    p = subprocess.run([sys.executable, FAKE, "0"], input=brief, text=True, capture_output=True, encoding="utf-8")
    sys.stdout.write(p.stdout)
    sys.exit(p.returncode)
'''
AGENT_PATH = os.path.join(WORK, "agent.py")
with open(AGENT_PATH, "w", encoding="utf-8") as fh:
    fh.write(f"MODE_FILE = {MODE!r}\nGOOD_MAP = {GOOD!r}\nFAKE = {os.path.join(HERE, 'fake_agent.py')!r}\n" + AGENT)


def set_mode(mode):
    with open(MODE, "w") as f:
        f.write(mode)


def wait(e, cond, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


def make_repo(name, files):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    run = lambda *c: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *c], cwd=repo, check=True,
                                    capture_output=True)
    run("init", "-q", "-b", "main")
    for f in files:
        open(os.path.join(repo, f), "w", newline="\n").write(f"# {f}\n")
    run("add", "-A")
    run("commit", "-qm", "init")
    return repo


def configure(e):
    agent = [sys.executable, "-X", "utf8", AGENT_PATH]
    cfg = e.cfg.data
    cfg["providers"]["fake"] = {"kind": "text", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin",
                                "local": False, "max_concurrent": 10}
    fake = {"provider": "fake", "model": "fake"}
    tiers = {"cheap": fake, "mid": fake, "top": fake}
    survey_tt = copy.deepcopy(config.DEFAULTS["task_types"]["survey"])
    survey_tt.update(tiers=tiers, skills=[])
    cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "tiers": tiers},
                         "survey": survey_tt}
    cfg["review"] = {"enabled": False, "max_rounds_per_tier": 2}
    cfg["routing_log"] = ""
    cfg["autonomy"]["consult_orchestrator"] = False
    cfg["test_command"] = f'"{sys.executable}" -c "pass"'
    cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
    e.cfg.update(cfg)
    e.auth_blocked = lambda pname: ""


def ws_cards(ws, app, kind):
    return [n for n in ws.state(app)["needs_you"] if n["kind"] == kind]


def dumps(kind):
    return [open(os.path.join(DUMP, f), encoding="utf-8").read()
            for f in sorted(os.listdir(DUMP)) if f.split("-")[1] == kind]


def unit():
    roles = ["backend", "ui"]
    assert contracts.split_ref("Backend:src/a.py:3", roles) == ("backend", "src/a.py:3")
    assert contracts.split_ref("ui", roles) == ("ui", "")
    for ref in ("F:/x.py", "a.py:12"):
        assert contracts.split_ref(ref, roles) == ("", ref), ref
    c = {"name": "s", "owner": "backend", "used_by": ["ui:web/**"], "files": ["backend:a.py", "b.py"]}
    assert contracts.member_view([c], "backend", roles) == [(c, ["a.py", "b.py"], [])]
    assert contracts.member_view([c], "ui", roles) == [(c, [], ["web/**"])]
    assert contracts.member_view([c], "other", roles) == []
    assert survey.parse_map(GOOD)["errors"] == [] and len(survey.parse_map(GOOD)["contracts"]) == 1
    assert survey.parse_map("# Workspace map\n## Members\n")["errors"]
    assert survey.parse_map(GOOD.replace('"owner"', 'owner'))["errors"], "json that does not parse"
    print("OK unit: role:path splitting, member views, parse_map")


unit()
set_mode("bad")
app = appmod.App()
try:
    api = make_repo("api", ["api.py"])
    web = make_repo("web", ["client.js", "other.js"])
    ref = make_repo("sdk", ["sdk.py"])
    for r in (api, web):
        configure(app.open(r))
    folder = os.path.join(WORK, "ws")
    Workspace.create(folder, "Shop", [{"path": api, "role": "backend"}, {"path": web, "role": "ui"},
                                      {"path": ref, "role": "sdk", "reference": True}])
    ws = app.open_workspace(folder)
    back, ui = app.get(api), app.get(web)
    assert back.workspace is ws and ui.workspace is ws

    # The card, with two members open and no map
    cards = ws_cards(ws, app, "ws_map")
    assert len(cards) == 1 and [a["label"] for a in cards[0]["acts"]] == ["Map", "Not now"], cards

    # The map item: its brief names every member; a bad report goes back, a good one lands
    out = ws.map_run(app)
    first = out["id"]
    assert out["member"] == api and ws.map_run(app)["id"] == first, "one at a time"
    assert not ws_cards(ws, app, "ws_map")
    assert back.survey_item_open() is None, "a map is not this repository's own survey"
    wait(back, lambda: back.store.get("work_items", first)["status"] == "sent_back")
    brief = dumps("map")[0]
    for needle in (f"role backend: {api} (working", f"role ui: {web} (working", f"role sdk: {ref} (reference",
                   "'## How they connect'"):
        assert needle in brief, needle
    assert not os.path.exists(ws.map_path())
    set_mode("good")
    wait(back, lambda: ws.contract_candidates())   # written last
    assert any("not a usable workspace map" in b for b in dumps("map")), "the retry says what was wrong"
    assert "MAP-MARKER" in open(ws.map_path(), encoding="utf-8").read()
    log = subprocess.run(["git", "log", "--format=%s"], cwd=os.path.join(folder, "records"), capture_output=True,
                         text=True, check=True).stdout
    assert "Workspace map" in log, log
    assert [c["name"] for c in ws.contract_candidates()] == ["save-api"]
    assert back.survey_meta() == {} and back.contract_candidates() == [], "nothing goes to the repository survey"

    # Accept all
    cards = ws_cards(ws, app, "ws_candidates")
    assert len(cards) == 1 and [a["label"] for a in cards[0]["acts"]] == ["Accept all", "Dismiss"], cards
    assert ws.contracts_accept()["accepted"] == ["save-api"]
    saved = json.load(open(os.path.join(folder, "contracts.json"), encoding="utf-8"))
    assert saved[0]["files"] == ["backend:api.py"] and saved[0]["used_by"] == ["ui"], saved
    assert os.path.isfile(os.path.join(folder, "records", "contracts", "save-api.md"))
    assert not ws_cards(ws, app, "ws_candidates") and not ws_cards(ws, app, "ws_map")

    # A UI item that uses the backend's contract is told so, naming the backend
    item = ui.create_item("call saves", task_type="t", files=["client.js"])
    wait(ui, lambda: ui.store.get("work_items", item)["status"] == "ready")
    brief = [b for b in dumps("work") if "call saves" in b][0]
    want = f"Contract save-api (api) is used by this item: read {os.path.join(folder, 'records', 'contracts')}"
    assert want in brief and f"not the internals of the backend member ({api})" in brief, brief[-2000:]
    # The owner's item is told who uses it
    row = {"id": 0, "files": ["api.py"]}
    text = back.contracts_brief_text(row, "implementer")
    assert "save-api (api)" in text and f"users: the ui member ({web})" in text, text
    assert "Check that the change" in back.contracts_brief_text(row, "reviewer")
    assert back.contracts_brief_text({"id": 0, "files": ["unrelated.py"]}, "implementer") == ""

    # An approve contract between members holds an item of its owner
    ws.contract_set({"name": "rules", "kind": "spec", "owner": "backend", "used_by": ["ui"],
                     "files": ["backend:spec.md"]})
    held = back.create_item("spec change", task_type="t", files=["spec.md"])
    time.sleep(1.5)
    assert back.store.get("work_items", held)["status"] == "queued"
    cards = [n for n in back.needs_you() if n["kind"] == "contract_approve"]
    assert len(cards) == 1 and cards[0]["item"] == held and cards[0]["names"] == ["rules"], cards
    back.contract_approve(held)
    wait(back, lambda: back.store.get("work_items", held)["status"] != "queued")
    ws.contract_remove("rules")
    assert [c["name"] for c in ws.contracts_list()] == ["save-api"]

    # Closing the workspace takes it off the engines it did not open; reopening puts it back
    wait(back, lambda: not back.busy() and not ui.busy())
    app.close_workspace(folder)
    assert back.workspace is None and ui.workspace is None
    assert ui.contracts_brief_text({"id": 0, "files": ["client.js"]}, "implementer") == ""
    # A repository outside any workspace gets nothing new
    lone = app.open(make_repo("lone", ["a.py"]))
    assert lone.workspace is None and lone.contracts_brief_text({"id": 0, "files": ["a.py"]}, "implementer") == ""
    print("test_workspace_map: ok")
finally:
    app.shutdown()
