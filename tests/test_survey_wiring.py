"""The project survey wired into the engine: the survey report type, PROJECT.md in the records, the Needs you
cards, and the text the planner and the briefs get. Fake agents (tests/fake_survey_agent.py), as in test_flow.py.
Run: python tests/test_survey_wiring.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import copy
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import config, survey  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "survey-wiring")
PY = sys.executable
ID = ["-c", "user.name=t", "-c", "user.email=t@t"]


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


class Scene:
    """A repository with an engine whose agents are all tests/fake_survey_agent.py."""

    def __init__(self, name, mode="good"):
        root = os.path.join(WORK, name)
        if os.path.exists(root):
            shutil.rmtree(root, onexc=force)
        self.root, self.repo = root, os.path.join(root, "repo")
        self.dump = os.path.join(root, "dump")
        self.mode_file = os.path.join(root, "mode.txt")
        os.makedirs(self.repo)
        open(self.mode_file, "w").write(mode)
        self.activate()
        sh(self.repo, "init", "-q", "-b", "main")
        for n in ("a", "b"):
            open(os.path.join(self.repo, f"{n}.py"), "w", newline="\n").write(f"# module {n}\n")
        sh(self.repo, "add", "-A")
        sh(self.repo, "commit", "-qm", "init")
        e = self.e = Engine(self.repo)
        agent = [PY, os.path.join(HERE, "fake_survey_agent.py")]
        cfg = e.cfg.data
        cfg["providers"]["fake"] = {"kind": "text", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin",
                                    "local": False, "max_concurrent": 10}
        cfg["providers"]["fake-review"] = {"kind": "agent", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin",
                                           "local": False, "max_concurrent": 10}
        fake = {"provider": "fake", "model": "fake"}
        tiers = {"cheap": fake, "mid": fake, "top": fake}
        base = {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "tiers": tiers}
        survey_tt = copy.deepcopy(config.DEFAULTS["task_types"]["survey"])
        survey_tt["tiers"] = tiers
        survey_tt["skills"] = []
        cfg["task_types"] = {"t": dict(base), "ui": dict(base), "survey": survey_tt}
        cfg["review"] = {"enabled": True, "provider": "fake-review", "model": "rev", "max_rounds_per_tier": 2}
        cfg["routing_log"] = ""
        cfg["autonomy"]["consult_orchestrator"] = False
        cfg["test_command"] = f'"{PY}" -c "pass"'
        cfg["allowed_test_prefixes"] = ["python"]
        cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
        cfg["auto_approve_plans"] = True
        e.cfg.update(cfg)

    def activate(self):
        """The fake agents read these from the environment of the engine that starts them."""
        os.environ["AOS_TEST_DUMP"] = self.dump
        os.environ["AOS_SURVEY_MODE"] = self.mode_file

    def cards(self, *kinds):
        return [n for n in self.e.needs_you() if n["kind"] in kinds]

    def surveyed(self, item_id):
        wait(self.e, lambda: self.e.store.get("work_items", item_id)["status"] == "reported")

    def project_md(self):
        return os.path.join(self.repo, ".aos", "records", "PROJECT.md")

    def briefs(self, kind):
        if not os.path.isdir(self.dump):
            return []
        return [open(os.path.join(self.dump, f), encoding="utf-8").read()
                for f in sorted(os.listdir(self.dump)) if f.split("-")[1] == kind]


def case_a_first_open():
    s = Scene("a_first")
    e = s.e
    cards = s.cards("survey_first")
    assert len(cards) == 1, e.needs_you()
    c = cards[0]
    assert c["act"] == "survey_run" and c["decline"] == "survey_dismiss", c
    assert [a["label"] for a in c["acts"]] == ["Survey", "Not now"], c
    assert "No project survey yet." in e._plan_body("add things"), "the planner gets one line when there is no survey"
    assert s.briefs("work") == [] and e.survey_brief_text("t") == ""
    iid = e.survey_run()
    assert e.survey_run() == iid, "a survey already waiting is not started twice"
    item = e.store.get("work_items", iid)
    assert item["task_type"] == "survey" and item["status"] in ("queued", "running"), item
    assert not s.cards("survey_first"), "the card goes while a survey is on its way"
    s.surveyed(iid)
    assert os.path.isfile(s.project_md()), "the report becomes records/PROJECT.md"
    text = open(s.project_md(), encoding="utf-8").read()
    assert text.startswith("# Project survey") and "CONVENTION-MARKER" in text
    log = sh(os.path.join(s.repo, ".aos", "records"), "log", "--format=%s")
    assert "Project survey" in log, log
    cands = json.loads(e.store.kv_get("survey:candidates"))
    assert [x["name"] for x in cands] == ["save-api"], cands
    assert json.loads(e.store.kv_get("survey:settings"))["test_command"] == "python -m unittest -q suggested"
    meta = json.loads(e.store.kv_get("survey:meta"))
    assert meta["commit"] == sh(s.repo, "rev-parse", "main") and meta["item"] == iid and meta["at"], meta
    st = e.state()["survey"]
    assert st["exists"] and st["surveyed_at"] == "2026-12-17" and st["commit"] == meta["commit"][:10], st
    assert not s.cards("survey_first", "survey_stale")
    print("OK (a) first-open card, Survey, report -> PROJECT.md, candidates and settings in kv")
    return s


def case_b_malformed():
    s = Scene("b_bad", mode="bad-once")
    e = s.e
    first = e.survey_run()
    wait(e, lambda: e.store.get("work_items", first)["status"] == "sent_back")
    assert not os.path.exists(s.project_md()), "a malformed report must not become PROJECT.md"
    child = next(i for i in e.store.query("SELECT * FROM work_items WHERE parent_id=?", (first,)))
    assert child["task_type"] == "survey" and "not a usable project survey" in child["description"], child
    assert "missing the '# Project survey' title" in child["description"], child["description"][-600:]
    s.surveyed(child["id"])
    assert os.path.isfile(s.project_md()), "the second attempt is taken in"
    print("OK (b) a malformed survey is sent back with the warnings, the next attempt is taken in")


def case_c_prompts(s):
    s.activate()
    e = s.e
    plan = e._plan_body("add things")
    assert "CONVENTION-MARKER" in plan and "Build, run and test" in plan and "small modules" in plan, plan[-1500:]
    assert "No project survey yet." not in plan
    assert "GUIDE-MARKER" not in plan and "UI-MARKER" not in plan, "the planner never gets the guidance table"
    e.cfg.data["plan_budgets"]["survey"] = 120
    assert "cut at 120 characters" in e.survey_plan_text(), e.survey_plan_text()
    e.cfg.data["plan_budgets"]["survey"] = 3000
    i_t = e.create_item("add fa", task_type="t", files=["a.py"])
    i_ui = e.create_item("add fb", task_type="ui", files=["b.py"])
    for i in (i_t, i_ui):
        wait(e, lambda i=i: e.store.get("work_items", i)["status"] == "ready")
    work = s.briefs("work")
    t_brief = next(b for b in work if "add fa" in b)
    ui_brief = next(b for b in work if "add fb" in b)
    line = "Read before you start: docs/GUIDE.md: GUIDE-MARKER how to add a function"
    assert line in t_brief and "CONVENTION-MARKER" in t_brief, t_brief[-1500:]
    assert "UI-MARKER" not in t_brief, "a guidance row for another task type is not listed"
    assert "Read before you start: docs/UI.md: UI-MARKER screen rules" in ui_brief and "GUIDE-MARKER" not in ui_brief
    assert t_brief.index("CONVENTION-MARKER") > t_brief.index("## Work item #") - 3000 and \
        t_brief.index("CONVENTION-MARKER") < t_brief.index("## Work item #"), "after the shared part, before the item"
    reviews = s.briefs("review")
    assert len(reviews) == 2 and any(line in r for r in reviews), "the reviewer reads the same guidance"
    assert all("UI-MARKER" not in r for r in reviews if "add fa" in r)
    # No survey: nothing is added to a brief.
    assert Scene("c_none").e.survey_brief_text("t") == ""
    s.activate()
    print("OK (c) planner prompt has the survey, briefs have conventions and matching guidance only")


def case_d_settings(s):
    e = s.e
    cards = s.cards("survey_settings")
    assert len(cards) == 1, e.needs_you()
    c = cards[0]
    assert c["act"] == "survey_settings_apply" and c["decline"] == "survey_settings_dismiss", c
    keys = {d["key"] for d in c["diff"]}
    assert keys == {"test_command", "copy_files"}, keys
    e.survey_settings_dismiss()
    assert not s.cards("survey_settings"), "Dismiss hides the card"
    out = e.survey_settings_apply()
    assert sorted(out["applied"]) == ["copy_files", "test_command"], out
    assert e.cfg["test_command"] == "python -m unittest -q suggested", e.cfg["test_command"]
    assert ".env.local" in e.cfg["worktree_setup"]["copy_files"]
    assert not s.cards("survey_settings") and e.survey_settings_diff() == []
    print("OK (d) the settings card: Dismiss hides it; Apply writes test_command and copy_files into the config")


def case_e_stale(s):
    s.activate()
    e = s.e
    meta = json.loads(e.store.kv_get("survey:meta"))
    meta["at"] = time.time() - 40 * 86400
    e.store.kv_set("survey:meta", json.dumps(meta))
    e.__dict__.pop("_survey_stale", None)
    cards = s.cards("survey_stale")
    assert len(cards) == 1 and "stale" in cards[0]["text"], e.needs_you()
    assert cards[0]["act"] == "survey_run" and cards[0]["decline"] == "survey_dismiss"
    assert "stale" in e.survey_plan_text(), "the planner is told the survey is stale"
    e._survey_head = e._survey_git_count = lambda *a: 1 / 0
    assert "stale" in e.survey_stale_note(), "a dashboard poll asks git nothing while the note is cached"
    del e._survey_head, e._survey_git_count
    e.survey_dismiss()
    assert not s.cards("survey_stale"), "Not now hides it until 50 more commits"
    iid = e.survey_run("test")
    assert e.store.get("work_items", iid)["title"] == "Survey again"
    assert "<previous_survey>" in e.store.get("work_items", iid)["description"]
    print("OK (e) the stale card, Not now, and a re-survey carrying the previous one")


def case_f_not_now_and_away():
    s = Scene("f_notnow")
    s.e.survey_dismiss()
    assert not s.cards("survey_first"), "Not now hides the first-open card for this repository"
    a = Scene("f_away")
    a.e.away = True
    a.e.autopilot()
    rows = a.e.store.query("SELECT * FROM work_items WHERE task_type='survey'")
    assert len(rows) == 1, "away: the survey item is created without asking"
    a.e.autopilot()
    assert len(a.e.store.query("SELECT * FROM work_items WHERE task_type='survey'")) == 1
    print("OK (f) Not now hides the card; away mode creates the item once")


def main():
    s = case_a_first_open()
    case_b_malformed()
    case_c_prompts(s)
    case_d_settings(s)
    case_e_stale(s)
    case_f_not_now_and_away()
    print("ALL OK")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
