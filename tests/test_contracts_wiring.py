"""Contracts wired into the engine: the candidates card, the planner's Contracts block and plan check, the approval
hold, the briefs, the docs kept true after a merge and drift in a batch. Fake agents (tests/fake_contract_agent.py).
Run: python tests/test_contracts_wiring.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import contracts  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "contracts-wiring")
PY = sys.executable
ID = ["-c", "user.name=t", "-c", "user.email=t@t"]
SAVE_API = {"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["web/**"], "files": ["api/saves.py"],
            "doc": "records/contracts/save-api.md", "change": "with-users", "evidence": "web/ui.py calls it"}
RULES_SPEC = {"name": "rules-spec", "kind": "spec", "owner": "design", "used_by": [], "files": ["spec/rules.md"],
              "doc": "records/contracts/rules-spec.md", "change": "approve", "evidence": ""}


def sh(cwd, *cmd):
    return subprocess.run(["git", *ID, *cmd], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def force(fn, path, _):
    os.chmod(path, 0o700)       # git marks object files read-only on Windows
    fn(path)


def wait(e, cond, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


def item(title, files):
    return {"title": title, "description": "d", "task_type": "t", "files": files, "independent": True,
            "independent_reason": "alone", "pass_mark": "1. the change is made. 2. the tests pass."}


class Scene:
    """A repository whose agents are all tests/fake_contract_agent.py."""

    def __init__(self, name, with_contracts=True, paused=False, review=True):
        root = os.path.join(WORK, name)
        if os.path.exists(root):
            shutil.rmtree(root, onexc=force)
        self.root, self.repo, self.dump = root, os.path.join(root, "repo"), os.path.join(root, "dump")
        os.makedirs(self.repo)
        self.plan1, self.plan2 = os.path.join(root, "plan1.json"), os.path.join(root, "plan2.json")
        self.activate()
        sh(self.repo, "init", "-q", "-b", "main")
        for rel in ("api/saves.py", "web/ui.py", "spec/rules.md", "other.py"):
            full = os.path.join(self.repo, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            open(full, "w", newline="\n").write(f"# {rel}\n")
        sh(self.repo, "add", "-A")
        sh(self.repo, "commit", "-qm", "init")
        if with_contracts:
            os.makedirs(os.path.join(self.repo, ".aos"), exist_ok=True)
            contracts.save(os.path.join(self.repo, ".aos", "contracts.json"), [SAVE_API, RULES_SPEC])
        e = self.e = Engine(self.repo)
        agent = [PY, "-X", "utf8", os.path.join(HERE, "fake_contract_agent.py")]
        cfg = e.cfg.data
        cfg["providers"]["fake"] = {"kind": "text", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin",
                                    "local": False, "max_concurrent": 10}
        cfg["providers"]["fake-orch"] = {"kind": "agent", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin",
                                         "hooks": "", "local": False, "max_concurrent": 10,
                                         "resume_args": ["--resume", "{conv}"]}
        cfg["providers"]["fake-review"] = {"kind": "agent", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin",
                                           "local": False, "max_concurrent": 10}
        fake = {"provider": "fake", "model": "fake"}
        tiers = {"cheap": fake, "mid": fake, "top": fake}
        cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "tiers": tiers}}
        cfg["orchestrator"] = {"provider": "fake-orch", "model": "m"}
        cfg["review"] = {"enabled": review, "provider": "fake-review", "model": "rev", "max_rounds_per_tier": 2}
        cfg["routing_log"] = ""
        cfg["autonomy"]["consult_orchestrator"] = False
        cfg["test_command"] = f'"{PY}" -c "pass"'
        cfg["allowed_test_prefixes"] = ["python"]
        cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
        cfg["auto_approve_plans"] = not paused
        e.cfg.update(cfg)
        e.auth_blocked = lambda pname: ""
        if paused:
            e.set_paused(True)

    def activate(self):
        os.environ["AOS_TEST_DUMP"] = self.dump
        os.environ["AOS_PLAN1"], os.environ["AOS_PLAN2"] = self.plan1, self.plan2

    def cards(self, *kinds):
        return [n for n in self.e.needs_you() if n["kind"] in kinds]

    def briefs(self, kind):
        if not os.path.isdir(self.dump):
            return []
        return [open(os.path.join(self.dump, f), encoding="utf-8").read()
                for f in sorted(os.listdir(self.dump)) if f.split("-")[1] == kind]

    def plan(self, items1, items2=None):
        self.activate()
        json.dump({"work_items": items1}, open(self.plan1, "w"))
        if items2 is not None:
            json.dump({"work_items": items2}, open(self.plan2, "w"))
        before = len(self.briefs("plan"))
        self.e.plan("add things")
        end = time.time() + 60
        while self.e.planning and time.time() < end:
            time.sleep(0.2)
        assert not self.e.planning
        return self.briefs("plan")[before:]

    def status(self, iid):
        return self.e.store.get("work_items", iid)["status"]

    def doc(self, name):
        p = os.path.join(self.repo, ".aos", "records", "contracts", f"{name}.md")
        return open(p, encoding="utf-8").read() if os.path.isfile(p) else None


def case_a_candidates():
    s = Scene("a_cands", with_contracts=False)
    e = s.e
    assert not s.cards("contract_candidates")
    cands = [{"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["web/**"], "files": ["api/saves.py:3"],
              "evidence": "web/ui.py:2 calls it", "change": "with-users"},
             {"name": "tokens", "kind": "tokens", "owner": "design", "used_by": ["web/**"], "files": ["spec/rules.md"],
              "evidence": "", "change": ""}]
    e.store.kv_set("survey:candidates", json.dumps(cands))
    cards = s.cards("contract_candidates")
    assert len(cards) == 1, e.needs_you()
    c = cards[0]
    assert c["text"].startswith("2 candidate contracts from the survey"), c["text"]
    assert [a["label"] for a in c["acts"]] == ["Accept all", "Dismiss"], c
    assert c["act"] == "contracts_accept" and c["decline"] == "contracts_drop", c
    out = e.contracts_accept()
    assert out["accepted"] == ["save-api", "tokens"], out
    saved = json.load(open(os.path.join(s.repo, ".aos", "contracts.json"), encoding="utf-8"))
    assert [x["name"] for x in saved] == ["save-api", "tokens"] and saved[0]["files"] == ["api/saves.py"], saved
    assert saved[1]["change"] == "approve", "the default change rule for tokens"
    doc = s.doc("save-api")
    assert doc and "Kind: api" in doc and "Owner: backend" in doc and "web/**" in doc and "web/ui.py:2 calls it" in doc, doc
    assert s.doc("tokens") is not None
    assert "Contracts accepted" in sh(os.path.join(s.repo, ".aos", "records"), "log", "--format=%s")
    assert not s.cards("contract_candidates"), "accepted candidates are not offered again"
    # Dismiss on a fresh scene hides the card for good.
    d = Scene("a_drop", with_contracts=False)
    d.e.store.kv_set("survey:candidates", json.dumps(cands))
    assert d.cards("contract_candidates")
    d.e.contracts_drop()
    assert not d.cards("contract_candidates") and not os.path.exists(d.e.contracts_path())
    # One at a time: Accept one, Drop the other.
    o = Scene("a_one", with_contracts=False)
    o.e.store.kv_set("survey:candidates", json.dumps(cands))
    o.e.contracts_accept(["tokens"])
    o.e.contracts_drop(["save-api"])
    assert [c["name"] for c in o.e.contracts_list()] == ["tokens"] and not o.cards("contract_candidates")
    # Add, edit and remove from Settings.
    new = dict(SAVE_API, name="extra", files=["other.py"])
    o.e.contract_set(new)
    o.e.contract_set(dict(new, owner="someone"), "extra")
    assert [c["owner"] for c in o.e.contracts_list() if c["name"] == "extra"] == ["someone"]
    o.e.contract_remove("extra")
    assert [c["name"] for c in o.e.contracts_list()] == ["tokens"]
    print("OK (a) candidates card: Accept all writes contracts.json and doc stubs, Dismiss hides, one by one, add/edit/remove")


def case_b_nothing_without_contracts():
    s = Scene("b_none", with_contracts=False, paused=True)
    e = s.e
    assert "## Contracts" not in e._plan_body("add things") and e.contracts_plan_text() == ""
    assert not s.cards("contract_candidates", "contract_approve")
    i = e.create_item("x", task_type="t", files=["spec/rules.md"])
    row = e.store.get("work_items", i)
    assert e.contract_hold(row) == "" and e.contracts_brief_text(row, "implementer") == ""
    assert e.contracts_brief_text(row, "reviewer") == "" and e.state()["contracts"]["items"] == []
    got = s.plan([item("one", ["other.py"])])
    assert len(got) == 1, "no contracts: the plan is not asked again"
    assert e.store.kv_get("contracts:plan_warning") in (None, "")
    print("OK (b) no contracts: no prompt text, cards, holds or second plan call")


def case_c_plan_prompt_and_check():
    s = Scene("c_plan", paused=True)
    e = s.e
    body = e._plan_body("add things")
    assert "## Contracts" in body and "save-api (api); owner: backend; used_by: web/**; files: api/saves.py; " \
        "change: with-users" in body and "rules-spec (spec)" in body, body[-2500:]
    e.cfg.data["plan_budgets"]["contracts"] = 150
    assert "cut at 150 characters" in e.contracts_plan_text()
    e.cfg.data["plan_budgets"]["contracts"] = 2000
    # A plan missing the user's item is asked once more, in the same conversation; the second reply is kept.
    got = s.plan([item("change save", ["api/saves.py"])],
                 [item("change save", ["api/saves.py"]), item("update ui", ["web/ui.py"])])
    assert len(got) == 2, len(got)
    assert "breaks these rules" in got[1] and 'Item "change save" changes contract save-api (api)' in got[1]
    assert "web/**" in got[1] and "## Goal" not in got[1], "only the problems are sent again"
    rows = e.store.query("SELECT * FROM work_items ORDER BY id")
    assert [r["title"] for r in rows] == ["change save", "update ui"], rows
    assert not e.store.kv_get("contracts:plan_warning"), "the second reply was right: no warning"
    assert all(e.store.kv_get(f"plan_sid:{r['id']}") for r in rows), "the planning session is recorded for the reviewer brief"
    # A stubborn orchestrator: asked once, the plan is kept, with a warning.
    os.remove(s.plan2)
    got = s.plan([item("change save again", ["api/saves.py"])])
    assert len(got) == 2, "asked once more and no more"
    w = json.loads(e.store.kv_get("contracts:plan_warning"))
    assert len(w["problems"]) == 1 and "save-api" in w["problems"][0] and len(w["items"]) == 1, w
    assert e.state()["contracts"]["plan_warning"]["problems"] == w["problems"]
    last = e.store.get("work_items", w["items"][0])
    assert last["title"] == "change save again" and "Contract warning" in last["notes"], last["notes"]
    # The next plan that is right clears it.
    s.plan([item("fine", ["other.py"])])
    assert not e.store.kv_get("contracts:plan_warning")
    print("OK (c) Contracts block in the plan prompt; a plan missing a user is asked again once, then kept with a warning")


def case_c2_plan_faults():
    s = Scene("c2_faults", paused=True)
    e = s.e
    # Three faults the contract rules do not see: an empty pass mark, a dependency that matches nothing, and an item
    # that changes code with no files. One resend names all three; a second bad reply is kept, not asked again.
    bad = [{**item("no mark", ["api/saves.py"]), "pass_mark": ""},
           {**item("needs ghost", ["web/ui.py"]), "depends_on": ["no such item"]},
           {**item("no files", []), "description": "d"}]
    got = s.plan(bad)
    assert len(got) == 2, f"one resend, then no more: {len(got)}"
    for part in ("pass mark is missing", 'depends on "no such item"', "changes code but names no files"):
        assert part in got[1], (part, got[1][-800:])
    assert len(e.store.query("SELECT id FROM work_items")) == 3, "the plan is kept as the reply came"
    # A good plan causes no extra call.
    got = s.plan([item("fine", ["other.py"])])
    assert len(got) == 1, f"a good plan is asked once: {len(got)}"
    print("OK (c2) three plan faults get one resend that names all of them; a good plan costs no extra call")


def case_d_approval():
    s = Scene("d_approve")
    e = s.e
    held = e.create_item("spec change", task_type="t", files=["spec/rules.md"])
    free = e.create_item("add fo", task_type="t", files=["other.py"])
    wait(e, lambda: s.status(free) == "ready")
    time.sleep(1.5)
    row = e.store.get("work_items", held)
    assert row["status"] == "queued" and "approval to change contract rules-spec" in row["notes"], row
    cards = s.cards("contract_approve")
    assert len(cards) == 1 and cards[0]["item"] == held, e.needs_you()
    assert cards[0]["text"] == f"#{held} would change contract rules-spec (spec)", cards[0]["text"]
    assert [a["label"] for a in cards[0]["acts"]] == ["Approve", "Refuse"]
    e.away = True
    e.autopilot()
    assert s.status(held) == "queued" and s.cards("contract_approve"), "away mode does not approve for you"
    e.away = False
    e.contract_approve(held)
    assert not s.cards("contract_approve")
    wait(e, lambda: s.status(held) in ("ready", "review", "running"))
    # Refuse cancels it with a note.
    other = e.create_item("another spec change", task_type="t", files=["spec/rules.md"])
    wait(e, lambda: bool(s.cards("contract_approve")))
    e.contract_refuse(other)
    row = e.store.get("work_items", other)
    assert row["status"] == "cancelled" and "you refused the change to contract rules-spec" in row["notes"], row
    assert not s.cards("contract_approve")
    print("OK (d) an approve contract holds the item until Approve, also away; Refuse cancels it with a note")


def case_e_briefs_docs_drift():
    s = Scene("e_briefs")
    e = s.e
    a = e.create_item("docsection add fa", task_type="t", files=["api/saves.py"])
    b = e.create_item("add fb", task_type="t", files=["web/ui.py"])
    for i in (a, b):
        e.store.kv_set(f"plan_sid:{i}", "77")             # as a plan makes them (case c checks that part)
    drift = e.create_item("drift add fd", task_type="t", files=[])
    for i in (a, b, drift):
        wait(e, lambda i=i: s.status(i) == "ready")
    work = s.briefs("work")
    a_brief = next(x for x in work if "docsection add fa" in x)
    b_brief = next(x for x in work if "## Work item #%d: add fb" % b in x)
    part = contracts.brief_part(e.contracts_list(), ["api/saves.py"], "implementer")
    assert part in a_brief and "## Contract <name>" in a_brief, a_brief[-2500:]
    assert a_brief.index(part) < a_brief.index("## Work item #"), "after the shared part, before the item"
    assert "Contracts this item touches" not in b_brief
    assert "Contract save-api (api) is used by this item: read records/contracts/save-api.md" in b_brief, b_brief[-2000:]
    assert "is used by this item" not in a_brief
    reviews = s.briefs("review")
    ra = next(x for x in reviews if "docsection add fa" in x)
    assert contracts.brief_part(e.contracts_list(), ["api/saves.py"], "reviewer") in ra
    assert f"Users of save-api in web/**: #{b} add fb (" in ra and "send the change back" in ra.lower(), ra[-2500:]
    rb = next(x for x in reviews if "## Work item #%d: add fb" % b in x)
    assert "Contracts this item touches" not in rb
    # Merge: the report's Contract section becomes the doc; the item that gave none leaves the stub; drift is logged.
    long_report = e.store.get("sessions", e.store.get("work_items", a)["session_id"])["summary"]
    assert "SAVE-API-NEW-DOC" not in long_report and len(long_report) == 3000, "the cut summary lost the section"
    assert json.loads(e.store.kv_get(f"contract_docs:{a}"))["save-api"].startswith("SAVE-API-NEW-DOC")
    before = s.doc("save-api")
    assert before is None, "contracts.json was written by hand here: no doc yet"
    bid = e.run_batch()
    wait(e, lambda: e.store.get("batches", bid)["status"] != "running")
    batch = e.store.get("batches", bid)
    log = open(batch["log_path"], encoding="utf-8").read()
    assert sorted(batch["merged"]) == sorted([a, b, drift]), (batch, log[-1500:])
    assert "Afterword" not in s.doc("save-api") and "Long text" not in s.doc("save-api"), "only the section is the doc"
    assert not e.store.kv_get(f"contract_docs:{a}"), "the kept sections are cleared after the doc is written"
    after = s.doc("save-api")
    assert after.startswith("# Contract: save-api") and "SAVE-API-NEW-DOC: saves now take a slot number." in after, after
    assert "Contract docs from #%d" % a in sh(os.path.join(s.repo, ".aos", "records"), "log", "--format=%s")
    assert f"DRIFT #{drift}: contract rules-spec changed outside the item's claim (spec/rules.md)" in log, log[-1500:]
    assert "Drift: contract rules-spec" in e.store.get("work_items", drift)["notes"]
    assert "DRIFT #%d" % a not in log and "DRIFT #%d" % b not in log, "items inside their claims do not drift"
    assert not any(c["kind"].startswith("contract") for c in e.needs_you() if c["kind"] != "contract_approve"), \
        "drift adds a note, not a Needs you card"
    print("OK (e) briefs for implementer, user and reviewer; Contract section updates the doc after merge; drift in the batch log")


def main():
    case_a_candidates()
    case_b_nothing_without_contracts()
    case_c_plan_prompt_and_check()
    case_c2_plan_faults()
    case_d_approval()
    case_e_briefs_docs_drift()
    print("ALL OK")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
