"""Chapters and records: the records folder and its edit rules, accepted work folded into the knowledge
file, rule proposals, the close-out and read-back (with and without approval), and each way of breaking up
work (auto triggers, goals, epics, a change of subject, the cost limit). Fake agents only."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.config import Config  # noqa: E402
from aos.engine import Engine  # noqa: E402
from aos.records import Records  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "chapters")
PY = sys.executable


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(e, cond, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


# 1. The records: edit rules, budgets and history, on their own.
if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
os.makedirs(os.path.join(WORK, "solo"))
open(os.path.join(WORK, "solo", "TRAINING.md"), "w").write("# Rules\n\n## 7. Briefs\nBRIEF-MARK\n")
r = Records(os.path.join(WORK, "solo"), {"knowledge": 600}).ensure(training=os.path.join(WORK, "solo", "TRAINING.md"))
assert os.path.isfile(r.path("RULES.md")) and not os.path.exists(os.path.join(WORK, "solo", "TRAINING.md"))
assert r.history() and r.history()[-1]["message"] == "Records started", r.history()
res = r.apply([{"file": "RULES.md", "op": "append", "text": "x"}, {"file": "../escape.md", "op": "write", "text": "x"},
               {"file": "STATE.md", "op": "write", "text": "x"}, {"file": "knowledge/a.txt", "op": "write", "text": "x"},
               {"file": "notes.md", "op": "write", "text": "x"}, {"file": "knowledge/a.md", "op": "append",
                                                                  "text": "- fact one (evidence: #1)"}])
assert [x["file"] for x in res["applied"]] == ["knowledge/a.md"], res
assert len(res["refused"]) == 5 and "propose" in res["refused"][0]["why"], res["refused"]
know = r.read("knowledge/a.md")
assert know.startswith("# Knowledge: a") and "## Tried and dropped" in know and "fact one" in know, know
res = r.apply([{"file": "knowledge/a.md", "op": "replace", "old": "fact one", "text": "fact 1"},
               {"file": "knowledge/a.md", "op": "replace", "old": "not there", "text": "y"}])
assert len(res["applied"]) == 1 and "exactly once" in res["refused"][0]["why"], res
res = r.apply([{"file": "knowledge/a.md", "op": "append", "text": "- padding " * 55}])
assert res["over"] == ["knowledge/a.md"] and r.over_budget() == ["knowledge/a.md"], res
res = r.apply([{"file": "knowledge/a.md", "op": "move", "to": "archive/a.md"}])
assert res["applied"] and os.path.isfile(r.path("archive/a.md")) and not r.over_budget(), res
assert r.history()[0]["message"].startswith("the orchestrator:") and len(r.history()) >= 4
assert "archive" in r.index() and "LESSONS.md" in r.index()
# An edit that leaves a file over 1.5 times its budget (600 here) is refused with a reason.
res = r.apply([{"file": "knowledge/big.md", "op": "write", "text": "x" * 1000}])
assert not res["applied"] and "over 1.5 times its budget" in res["refused"][0]["why"], res
assert not os.path.exists(r.path("knowledge/big.md"))
r2 = Records(os.path.join(WORK, "solo")).ensure()            # opening again changes nothing
assert len(r2.history()) == len(r.history())

# 2. An engine on a test repository, with the recording fake as every agent.
repo = os.path.join(WORK, "repo")
os.makedirs(os.path.join(repo, ".aos"))
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
for n in ("a", "b", "c"):
    open(os.path.join(repo, f"{n}.py"), "w").write(f"# module {n}\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
open(os.path.join(repo, ".aos", "TRAINING.md"), "w").write("# Test rules\n\n## 7. Briefs\nRULES-MARK\n")
CALLS = os.path.join(WORK, "calls")
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS
APIFAIL = os.path.join(WORK, "apifail")
os.environ["AOS_TEST_APIFAIL"] = APIFAIL

e = Engine(repo)
c = e.cfg.data
fake = [PY, "-X", "utf8", os.path.join(HERE, "fake_recorder.py")]
c["providers"]["rec"] = {"kind": "agent", "cmd": fake, "plan_cmd": fake, "prompt_via": "stdin", "hooks": "",
                         "local": False, "max_concurrent": 10, "resume_args": ["--resume", "{conv}"],
                         "max_turns_args": ["--max-turns", "{turns}"]}
c["task_types"] = {k: {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                        "tiers": {t: {"provider": "rec", "model": "m"} for t in ("cheap", "mid", "top")}}
                    for k in ("t", "r")}
c["review"]["enabled"] = False
c["orchestrator"] = {"provider": "rec", "model": "orch", "max_turns": 7}
c["batch"]["auto"] = False
c["autonomy"]["retry_failures"] = False
c["auto_approve_plans"] = False
c["routing_log"] = ""
e.cfg.update(c)
e.paused = True                    # planned items stay put: only the orchestrator's own calls run


def calls():
    return [json.load(open(os.path.join(CALLS, f), encoding="utf-8"))
            for f in sorted(os.listdir(CALLS), key=lambda f: int(f[5:-5]))]


def merged_item(title, files=("a.py",), task_type="t"):
    i = e.create_item(title, "", task_type, list(files), status="proposed")
    e.store.update("work_items", i, status="merged", ended=time.time())
    return i


# The setup question waits in Needs you until answered; AOS decides meanwhile.
assert any(n["kind"] == "chapter_mode" for n in e.needs_you())
assert e.chapter_mode() == "auto"

# 3. The first orchestrator request makes the records: the training document moves in as RULES.md.
e.fold_scan()                                       # starts counting finished work from now
e.talk("Hello?")
wait(e, lambda: not e.talking)
rec = e.records
assert os.path.isfile(rec.path("RULES.md")) and not os.path.exists(os.path.join(repo, ".aos", "TRAINING.md"))
assert e.policy.training_path() == rec.path("RULES.md") and "RULES-MARK" in e.policy.brief_background()
b = calls()[-1]["brief"]
assert "## Project records" in b and rec.root in b and "knowledge/chapter-1.md" in b.replace("\\", "/"), b[-1500:]
assert os.path.isfile(rec.path("STATE.md")) and "## Work in flight" in rec.read("STATE.md")
assert subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout.strip() == "", \
    "the records must not show in the project's git status"
assert not subprocess.run(["git", "ls-files", "STATE.md"], cwd=rec.root, capture_output=True, text=True).stdout.strip(), \
    "STATE.md is generated, not history"

# 4. Accepted work is folded into the chapter's knowledge file by the next orchestrator request.
i1 = merged_item("first done thing")
e.fold_scan()
assert [f["id"] for f in e._fold_list()] == [i1], e._fold_list()
e.talk("Anything new?")
wait(e, lambda: not e.talking)
b = calls()[-1]["brief"]
assert "## Accepted work to fold" in b and f"#{i1} [merged] first done thing" in b, b[-1200:]
assert "## Project records\nAs before" in b, "a resumed request gets only the short records reminder"
assert f"item {i1} is done (evidence: #{i1})" in rec.read("knowledge/chapter-1.md"), rec.read("knowledge/chapter-1.md")
assert e._fold_list() == [], e._fold_list()
assert any(h["message"].startswith("orchestrator (talk)") for h in rec.history()), rec.history()
note = e.worker_records_note()
assert rec.root in note and "chapter-1.md" in note and "never change them" in note, note

# 5. A rule change is proposed, waits in Needs you, and lands in RULES.md once approved.
e.talk("propose me a rule")
wait(e, lambda: not e.talking)
props = e.records_proposals()
assert len(props) == 1 and any(n["kind"] == "records_proposal" for n in e.needs_you()), props
assert "Always run the linter" not in rec.read("RULES.md")
e.decide_proposal(props[0]["id"], True)
assert "- Always run the linter." in rec.read("RULES.md") and not e.records_proposals()
assert any(h["message"].startswith("you (approved proposal)") for h in rec.history())

# 5b. A proposal is stored whole, never cut: a rewrite of the whole file (7,700 characters) applies as the
# whole file; a replace whose old text is missing is refused; one over twice the budget is not stored.
whole = "# Rewritten rules\n" + ("- A rule with its reason.\n" * 295)
assert 7500 < len(whole) < 8000
e._take_records({"proposals": [{"text": whole, "whole": True, "why": "tidy"}]}, "talk", [])
props = e.records_proposals()
assert len(props) == 1 and props[0]["text"] == whole and props[0]["whole"], [len(p["text"]) for p in props]
e.decide_proposal(props[0]["id"], True)
assert rec.read("RULES.md") == whole, len(rec.read("RULES.md"))
e._take_records({"proposals": [{"text": "new", "old": "text that is not there", "why": "x"}]}, "talk", [])
try:
    e.decide_proposal(e.records_proposals()[0]["id"], True)
    raise AssertionError("a replace whose old text is missing must be refused")
except ValueError as err:
    assert "exactly once" in str(err), err
e.decide_proposal(e.records_proposals()[0]["id"], False)
e._take_records({"proposals": [{"text": "y" * 16001, "whole": True, "why": "too long"}]}, "talk", [])
assert not e.records_proposals()
# A refused records edit is named in the next curation call's reason.
e._take_records({"records": [{"file": "knowledge/chapter-1.md", "op": "write", "text": "z" * 13000}]}, "talk", [])
assert "AOS refused" in e.store.kv_get("records_curate") and "chapter-1.md" in e.store.kv_get("records_curate")
e.store.kv_set("records_curate", "")
rec.apply([{"file": "RULES.md", "op": "write", "text": "# Test rules\n\n## 7. Briefs\nRULES-MARK\n"}], rules_too=True)

# 6. Auto mode: the merged-item weight ends the chapter at a quiet point; the outgoing orchestrator
# writes its summary and a lesson, and the new one's read-back waits for approval.
e.cfg.data.setdefault("chapters", {})["trigger_weight"] = 2
ch1 = e.chapter()
assert not e.chapter_due()
merged_item("second done thing")
assert e.chapter_due().startswith("2 merged-item weight"), e.chapter_due()
e.chapter_tick()
wait(e, lambda: e.readback_pending(), 60)
ch2 = e.chapter()
assert ch2["id"] != ch1["id"] and e.store.get("chapters", ch1["id"])["ended"], (ch1, ch2)
summary = rec.read(f"chapters/{ch1['id']}.md")
assert "Chapter summary." in summary and "1. Watch the flaky test." in summary and "second done thing" in summary, summary
assert "lesson (review 2027-01-11)" in rec.read("LESSONS.md")
close_call = [x for x in calls() if "## This chapter ends" in x["brief"]][-1]
assert "--resume" in close_call["argv"], "the close-out runs in the outgoing conversation"
rb_call = [x for x in calls() if "You take over as the orchestrator" in x["brief"]][-1]
assert "--resume" not in rb_call["argv"] and "## Your role" in rb_call["brief"], rb_call["argv"]
assert f"chapters{os.sep}{ch1['id']}.md" in rb_call["brief"] or f"chapters/{ch1['id']}.md" in rb_call["brief"]
# The read-back names RULES.md and STATE.md to read with the file tools, and lists the records by size and
# path; it does not paste their text (RULES.md holds RULES-MARK).
rb_tail = rb_call["brief"][rb_call["brief"].index("## Project records"):]
assert "Read RULES.md and STATE.md with your file tools" in rb_tail and "RULES.md (" in rb_tail, rb_tail[:600]
assert "RULES-MARK" not in rb_tail and "chars" in rb_tail, rb_tail[:600]
p = e.readback_pending()
assert "#999 does not exist" in p["mismatches"], p
assert any(n["kind"] == "readback" for n in e.needs_you())
try:
    e.plan("anything")
    raise AssertionError("a plan must wait for the read-back")
except ValueError as x:
    assert "read-back" in str(x)
e.decide_readback("#999 is not real; start with the queue.")
wait(e, lambda: not e.talking)
assert not e.readback_pending()
corr = [x for x in calls() if "A correction to your read-back" in x["brief"]]
assert corr and "--resume" in corr[-1]["argv"], "the correction goes into the new orchestrator's conversation"
assert any("Quiet. #999 is next." in (m.get("text") or "") for m in e._orch_chat())

# 7. With "queue plans without my approval" on, the read-back is shown and work goes on. "New
# orchestrator" (the dashboard's button) hands over this way, and clears the chat first.
e.cfg.data["auto_approve_plans"] = True
e.cfg.data["chapters"]["trigger_weight"] = 100
e.reset_orchestrator()
wait(e, lambda: e.chapter()["id"] != ch2["id"] and not e._closing, 60)
assert not e.readback_pending() and "Quiet. #999 is next." in e._orch_chat()[-1]["text"], e._orch_chat()[-1]
assert not e.store.kv_get("chapter_close")
assert len(e._orch_chat()) == 1, e._orch_chat()                 # cleared, then the new read-back
assert e.store.get("chapters", ch2["id"])["end_reason"] == "you asked for a new orchestrator"

# 8. Goals mode: a new goal after a plan starts a new orchestrator, named after the goal.
e.set_chapter_mode("goals")
assert not any(n["kind"] == "chapter_mode" for n in e.needs_you())
e.plan("goal one")
wait(e, lambda: not e.planning)
g1 = e.chapter()
assert "plan" in g1["state"]["kinds"], g1
e.plan("goal two: the next thing")
wait(e, lambda: not e.planning and not e._closing, 90)
g2 = e.chapter()
assert g2["id"] != g1["id"] and g2["title"] == "goal two: the next thing", g2
last_plan = e.store.query("SELECT chapter_id FROM sessions WHERE reason LIKE 'plan:%' ORDER BY id DESC LIMIT 1")[0]
assert last_plan["chapter_id"] == g2["id"], last_plan

# 9. Epics mode: naming the next epic ends the chapter; the new one carries the epic's name.
e.set_chapter_mode("epics", "Epic One")
e.chapter_tick()
wait(e, lambda: e.chapter()["title"] == "Epic One" and not e._closing, 60)
e.next_epic("Epic Two")
e.chapter_tick()
wait(e, lambda: e.chapter()["title"] == "Epic Two" and not e._closing, 60)
assert e.state()["chapters"]["mode"] == "epics" and e.state()["chapters"]["epic"] == "Epic Two"

# 10. Auto mode: a plan far from the chapter's work so far is a change of subject. Without "queue
# plans without my approval", AOS asks first.
e.set_chapter_mode("auto")
e.cfg.data["auto_approve_plans"] = False
for n in range(3):
    e.create_item(f"near work {n}", "", "t", ["a.py"], status="proposed")
e.plan("far away: a different area")
wait(e, lambda: not e.planning)
ask = [n for n in e.needs_you() if n["kind"] == "chapter_ask"]
assert ask and "change of subject" in ask[0]["text"], [n["kind"] for n in e.needs_you()]
e.decide_chapter_ask(True)
assert e.store.kv_get("chapter_close").startswith("a change of subject")
e.store.kv_set("chapter_close", "")

# 11. The cost limit ends a chapter in any mode.
ch = e.chapter()
st = ch["state"]
st["last_input"] = 400000
e._chapter_save(ch, state=st)
assert "400,000 input tokens" in e.chapter_due(), e.chapter_due()
st["last_input"] = 10
e._chapter_save(ch, state=st)

# The next plan's size counts: a conversation near the limit is handed over before it, not after.
ch = e.chapter()
st = ch["state"]
st["last_input"] = 149000
e._chapter_save(ch, state=st)
e.cfg.data["chapters"].pop("cost_limit", None)
assert e.chapter_cfg()["cost_limit"] == 150000
assert e.plan_overflow(lambda: 5000) and "would pass the limit" in e.plan_overflow(lambda: 5000)
assert not e.plan_overflow(lambda: 500)
st["last_input"] = 10
e._chapter_save(ch, state=st)
assert not e.plan_overflow(lambda: 5000)

# The fold-in brief lists accepted work by id, status, title and report path (no excerpt) and names the
# files over budget so they are trimmed in the same reply.
fold_it = merged_item("excerpt check item")
e.store.update("work_items", fold_it, notes="EXCERPT-MARK should not be sent")
e.store.kv_set("records_fold", json.dumps([{"id": fold_it, "title": "x", "ts": time.time()}]))
rec.apply([{"file": "knowledge/fat.md", "op": "write", "text": "- padding " * 1100}])
assert "knowledge/fat.md" in rec.over_budget()
fold_text = e.records_section(True, "talk")
assert f"#{fold_it} [merged] excerpt check item" in fold_text and "EXCERPT-MARK" not in fold_text, fold_text
assert "Over budget now: " in fold_text and "knowledge/fat.md" in fold_text and "Trim every file" in fold_text, fold_text
rec.apply([{"file": "knowledge/fat.md", "op": "move", "to": "archive/fat.md"}])
e.store.kv_set("records_fold", "[]")

# 12. A file over its budget gets a curation call of its own at a quiet point.
e.store.kv_set("records_curate", "over budget: knowledge/x.md")
e.chapter_tick()
wait(e, lambda: not e._closing and not e.store.kv_get("records_curate"), 60)
assert os.path.isfile(rec.path("archive/old.md")), rec.files()
cur = [x for x in calls() if "## Curate the project records" in x["brief"]][-1]
assert "over budget: knowledge/x.md" in cur["brief"]

# 13. Work without me settles a waiting read-back and a change-of-subject question; rule changes stay yours.
e.store.kv_set("readback_pending", json.dumps({"chapter": e.chapter()["id"], "title": "t", "text": "read-back",
                                               "sid": 0, "ts": time.time(), "mismatches": []}))
e.store.kv_set("chapter_ask", json.dumps({"ts": time.time(), "why": "a change of subject: test"}))
e.away, e.paused = True, False
e._autopilot_one(next(n for n in e.needs_you() if n["kind"] == "readback"))
e._autopilot_one(next(n for n in e.needs_you() if n["kind"] == "chapter_ask"))
assert e._autopilot_one(next(n for n in e.needs_you() if n["kind"] == "records_proposal")) == ""
e.away, e.paused = False, True
assert not e.readback_pending() and not e.store.kv_get("chapter_ask"), e.needs_you()
assert e.store.kv_get("chapter_close") == "a change of subject: test"
e.store.kv_set("chapter_close", "")

# 14. Settings: an unknown mode is cleared; the records overview lists files, history and chapters.
d = json.loads(json.dumps(e.cfg.data))
d["chapters"]["mode"] = "sometimes"
e.cfg.update(d, base_rev=e.cfg.rev)
assert e.cfg["chapters"]["mode"] == "", e.cfg["chapters"]
ov = e.records_overview()
assert any(f["path"] == "RULES.md" for f in ov["files"]) and ov["history"] and len(ov["chapters"]) >= 5, ov["chapters"]
cfg2 = Config(repo)
assert cfg2["records"]["budgets"]["knowledge"] == 8000

# The read-back's records part stays within 2,000 characters however many files there are: 60 knowledge
# files and 40 archived ones. RULES.md and STATE.md are named, and each folder is one line with its count.
for i in range(60):
    write_file = os.path.join(rec.root, "knowledge", f"big-{i}.md")
    os.makedirs(os.path.dirname(write_file), exist_ok=True)
    open(write_file, "w", encoding="utf-8").write(f"# Big knowledge {i}\n" + "Fact with evidence. " * 30)
for i in range(40):
    write_file = os.path.join(rec.root, "archive", f"old-{i}.md")
    os.makedirs(os.path.dirname(write_file), exist_ok=True)
    open(write_file, "w", encoding="utf-8").write(f"# Old {i}\nClosed work.\n")
records_text = e.readback_records_text(e.chapter())
assert len(records_text) <= 2000, len(records_text)
assert "RULES.md (" in records_text and "STATE.md (" in records_text, records_text
assert "- archive/: " in records_text.replace("\\", "/"), records_text
assert "knowledge/: " in records_text.replace("\\", "/"), records_text

# A first plan lists the records as the read-back does: at most 2,000 characters however many files there are.
first = e.records_section(False, "plan")
listed = first.split("for you):\n", 1)[1].split("\nThe state generated", 1)[0]
assert 0 < len(listed) <= 2000, len(listed)
assert "knowledge/: " in listed.replace("\\", "/") or "more file(s)" in listed, listed[-400:]

# A close-out that cannot reach the model (an API outage) keeps the chapter open and is tried again from
# chapter_tick; after 3 calls the chapter ends with the empty summary. The read-back is retried the same way.
e.store.kv_set("records_curate", "")
e.store.kv_set("records_fold", "[]")
open(APIFAIL, "w").close()
ch_a = e.chapter()["id"]
close_calls = lambda: len([x for x in calls() if "## This chapter ends" in x["brief"]])
before = close_calls()
e.store.kv_set("chapter_close", "test: api outage")
e.chapter_tick()
wait(e, lambda: not e._closing, 60)
assert e.chapter()["id"] == ch_a and e.store.kv_get("chapter_close") == "test: api outage"
assert e.store.kv_get("chapter_close_tries") == "1" and float(e.store.kv_get("chapter_close_next")) > time.time()
assert close_calls() == before + 1 and not os.path.exists(rec.path(f"chapters/{ch_a}.md"))
assert any("could not reach the model (API error); retrying in 5 minutes" in x["message"] for x in e.state()["events"])
e.chapter_tick()                                    # not due yet: no new call
time.sleep(1)
assert close_calls() == before + 1 and not e._closing
e.store.kv_set("chapter_close_next", "0")
e.chapter_tick()
wait(e, lambda: not e._closing, 60)
assert e.chapter()["id"] == ch_a and e.store.kv_get("chapter_close_tries") == "2" and close_calls() == before + 2
e.store.kv_set("chapter_close_next", "0")
e.chapter_tick()
wait(e, lambda: e.chapter()["id"] != ch_a and not e._closing, 60)
assert close_calls() == before + 3
assert "(the outgoing orchestrator wrote none)" in rec.read(f"chapters/{ch_a}.md")
assert not e.store.kv_get("chapter_close") and not e.store.kv_get("chapter_close_tries") \
    and not e.store.kv_get("chapter_close_next")
# The new chapter's read-back failed too: it waits for a retry, and no plan starts without it.
rbp = e.readback_pending()
assert rbp and rbp["retry"]["tries"] == 1, rbp
try:
    e.plan("anything")
    raise AssertionError("a plan must wait for the read-back")
except ValueError as x:
    assert "read-back" in str(x)
rb_calls = lambda: len([x for x in calls() if "You take over as the orchestrator" in x["brief"]])
n_rb = rb_calls()
e.chapter_tick()                                    # not due yet
time.sleep(1)
assert rb_calls() == n_rb
os.remove(APIFAIL)                                  # the API is back
rbp["retry"]["next"] = 0
e.store.kv_set("readback_pending", json.dumps(rbp))
e.chapter_tick()
wait(e, lambda: not e._closing and not (e.readback_pending() or {}).get("retry"), 60)
rbp = e.readback_pending()
assert rb_calls() == n_rb + 1 and rbp and "Quiet. #999 is next." in rbp["text"], rbp
assert not e.store.kv_get("plan_after_readback"), "a held plan is released once, and only when the wait ends"

# 7. A close-out with 60 merged items (long titles) is still written: under the budget, with the whole summary
# and notes, the merged lines that fit, and a count line for the rest.
big = {"id": 9001, "title": "Big chapter", "started": time.time() - 3600}
for n in range(60):
    merged_item(f"item {n:02d} " + "work done in this chapter, " * 3)
total = len(e.store.query("SELECT id FROM work_items WHERE status='merged' AND ended >= ?", (big["started"],)))
summ = " ".join(f"Sentence {k} is here." for k in range(40))
e._write_chapter_summary(big, "test", summ, ["Keep the first note.", "Keep the second note."])
assert rec.path("chapters/9001.md") and os.path.isfile(rec.path("chapters/9001.md")), "the close-out file must be written"
text = rec.read("chapters/9001.md")
assert len(text) <= 3000 and summ in text and "Keep the second note." in text, len(text)
shown = text.count("\n- #")
assert 0 < shown < 60 and re.search(rf"\nand {total - shown} more: see STATE\.md\n$", text), text[-200:]

# 7b. A summary too long for the file is cut at a sentence end; the notes stay whole and the file is written.
long = " ".join(f"Sentence {k} about the work." for k in range(400))
e._write_chapter_summary({"id": 9002, "title": "Long summary", "started": time.time()}, "test", long, ["Keep this note."])
text = rec.read("chapters/9002.md")
assert len(text) <= 3000 and "Sentence 0 about the work." in text and "Sentence 399" not in text, len(text)
assert re.search(r"about the work\.\n\(the summary is cut", text) and "Keep this note." in text, text[-400:]

print("OK")
sys.stdout.flush()
os._exit(0)
