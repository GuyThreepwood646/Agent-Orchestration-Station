"""Model check: a Claude session served a model other than the one AOS asked for is put back on it.

Made-up stream-json lines go through the real parsing (aos/modelcheck.py) and a stand-in CLI goes through
Engine._spawn: the first run is served the wrong model, the process is stopped, and the same conversation is
resumed with the asked-for --model and --effort and the note as its prompt. No attempt is used; after 2
corrections an implementer ends as an infrastructure fault, and a second fault on the item is left for the
user (an item_failed card). A read-only role is let finish. Effort is never read from the output."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import aos.app as appmod  # noqa: E402
from aos import modelcheck  # noqa: E402
from aos.engine import MODEL_FAULT_NOTE  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "model-check")
PY = sys.executable
ASKED, WRONG = "claude-opus-5-6", "claude-sonnet-5-6"


def rec(model, **kw):
    return json.dumps({"type": "assistant", "message": {"model": model, "role": "assistant"}, **kw})


# 1. The parsing: one matching, one mismatched, one synthetic, one alias, plus the cases that must not count.
assert modelcheck.line_model(rec(ASKED)) == ASKED
assert modelcheck.line_model(rec("<synthetic>")) == ""
assert modelcheck.line_model(rec(WRONG, parent_tool_use_id="toolu_1")) == "", "sub-agent records are skipped"
assert modelcheck.same(ASKED, ASKED) and modelcheck.same(ASKED, ASKED + "[1m]") and modelcheck.same(ASKED + "[1m]", ASKED)
assert not modelcheck.same(ASKED, "claude-opus-5-1"), "another version of the same family is a mismatch"
assert modelcheck.same(ASKED, ASKED + "-20261201") and modelcheck.same(ASKED, ASKED + "[1m]")
assert not modelcheck.same("opus", ASKED), "a family word names no version; the session holds the first served"
assert modelcheck.mismatch("opus", "\n".join([rec(ASKED), rec(ASKED)])) == ""
assert modelcheck.mismatch("opus", "\n".join([rec(ASKED), rec("claude-opus-5-1")])) == "claude-opus-5-1", "mid-session swap"
u = modelcheck.usage_of("\n".join(json.dumps({"type": "assistant", "message": {
    "id": i, "model": ASKED, "usage": {"input_tokens": 2, "output_tokens": n, "cache_read_input_tokens": 10}}})
    for i, n in (("a", 5), ("a", 7), ("b", 3))))
assert u == {"input": 4, "cache_read": 20, "cache_write": 0, "output": 10}, u
assert modelcheck.same("fast", ASKED, {"fast": ASKED}) and not modelcheck.same("fast", WRONG, {"fast": ASKED})
assert not modelcheck.same(ASKED, WRONG)
assert modelcheck.mismatch(ASKED, "\n".join([rec(ASKED), rec("<synthetic>"), rec(ASKED + "[1m]")])) == ""
assert modelcheck.mismatch(ASKED, "\n".join([rec(ASKED), rec(WRONG)])) == WRONG
assert modelcheck.mismatch("opus", rec(ASKED)) == ""
assert modelcheck.mismatch(ASKED, json.dumps({"type": "result", "modelUsage": {WRONG: {}}})) == WRONG
assert modelcheck.mismatch(ASKED, json.dumps({"type": "result", "modelUsage": {ASKED: {}, "claude-haiku-5-5": {}}})) == ""
assert modelcheck.asked_of(["claude", "-p", "--model", ASKED, "--effort", "high"]) == (ASKED, "high")
assert modelcheck.asked_of(["claude", "-p", "--model", ASKED]) == (ASKED, ""), "effort is never guessed"

# 2. A stand-in CLI: serves the wrong model for the first N runs (env FAKE_WRONG), and records what it was given.
FAKE = os.path.join(WORK, "fake_claude.py")
FAKE_SRC = '''
import json, os, sys, time
d = os.environ["FAKE_DIR"]
n = len([f for f in os.listdir(d) if f.startswith("run-")]) + 1
prompt = sys.stdin.read()
args = sys.argv[1:]
asked = args[args.index("--model") + 1]
json.dump({"args": args, "prompt": prompt}, open(os.path.join(d, f"run-{n}.json"), "w"))
served = asked if n > int(os.environ["FAKE_WRONG"]) else os.environ["FAKE_SERVED"]
out = lambda o: print(json.dumps(o), flush=True)
out({"type": "system", "subtype": "init", "session_id": "conv-1", "model": served})
out({"type": "assistant", "message": {"model": "<synthetic>", "role": "assistant"}})
out({"type": "assistant", "message": {"id": "m%d" % n, "model": served, "role": "assistant",
     "usage": {"input_tokens": 3, "output_tokens": 4}}})
if served != asked:
    time.sleep(float(os.environ.get("FAKE_LINGER", "30")))
out({"type": "result", "result": "done", "session_id": "conv-1", "num_turns": 1,
     "usage": {"input_tokens": 1, "output_tokens": 1}})
'''


def wait(cond, timeout=40):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.2)
    raise AssertionError("timed out")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
open(FAKE, "w").write(FAKE_SRC)
subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
open(os.path.join(repo, "a.py"), "w").write("# a\n")
subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], cwd=repo, check=True)

app = appmod.App()
e = app.open(repo)
c = e.cfg.data
c["providers"]["fake"] = {"kind": "agent", "cmd": [PY, FAKE], "prompt_via": "stdin", "local": False,
                          "max_concurrent": 10, "hooks": "", "model_check": True,
                          "effort_args": ["--effort", "{effort}"]}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.1, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {x: {"provider": "fake", "model": ASKED} for x in ("cheap", "mid", "top")}}}
c["routing_log"] = ""
e.cfg.update(c)
e.set_paused(True)
prov = e.cfg["providers"]["fake"]


def run(name, wrong, role, linger="30"):
    """One session through Engine._spawn; returns (sid, exit code, run records)."""
    d = os.path.join(WORK, name)
    os.makedirs(d)
    os.environ.update(FAKE_DIR=d, FAKE_WRONG=str(wrong), FAKE_SERVED=WRONG, FAKE_LINGER=linger)
    item = e.create_item("add " + name, "", "t", [name + ".py"], status="running")
    log = os.path.join(WORK, name + ".log")
    sid = e.store.insert("sessions", role=role, work_item_id=item, provider="fake", model=ASKED, status="running",
                         log_path=log, effort="high", started=time.time())
    cmd = [PY, FAKE, "-p", "--model", ASKED, "--output-format", "stream-json", "--effort", "high"]
    proc = e._spawn(sid, cmd, repo, log, "the brief", None, prov)
    code = proc.wait()
    runs = [json.load(open(os.path.join(d, f))) for f in sorted(os.listdir(d))]
    return item, sid, code, runs


sessions_before = len(e.store.query("SELECT id FROM sessions"))

# 3. One wrong run: corrected in the same session; same conversation, asked-for model and effort, the note.
item, sid, code, runs = run("once", 1, "implementer")
assert code == 0 and len(runs) == 2, (code, len(runs))
note = f"AOS: you were served {WRONG} instead of {ASKED}; you are back on {ASKED} at high effort. Carry on where you left off."
a2 = runs[1]["args"]
assert runs[1]["prompt"] == note, runs[1]["prompt"]
assert a2[a2.index("--resume") + 1] == "conv-1" and a2[a2.index("--model") + 1] == ASKED
assert a2[a2.index("--effort") + 1] == "high"
assert "--resume" not in runs[0]["args"] and runs[0]["prompt"] == "the brief"
row = e.store.get("sessions", sid)
assert (row["served_model"], row["model_mismatches"], row["model_fixes"]) == (WRONG, 1, 1), dict(row)
evs = [ev for ev in e.store.query("SELECT * FROM events WHERE kind='session'") if f"s{sid} was served" in ev["message"]]
assert len(evs) == 1 and WRONG in evs[0]["message"] and ASKED in evs[0]["message"], evs
assert len(e.store.query("SELECT id FROM sessions")) == sessions_before + 1, "the correction made a session"
assert e.store.get("work_items", item)["round"] in (None, 0, 1) and not e.store.query(
    "SELECT id FROM work_items WHERE parent_id=?", (item,)), "an attempt was used"
assert sid not in e.model_faults
e._record_usage(sid)
row = e.store.get("sessions", sid)
assert (row["tok_in"], row["tok_out"]) == (1 + 3, 1 + 4), "the stopped run's tokens are counted too: " + str((row["tok_in"], row["tok_out"]))

# 4. Always wrong: 2 corrections, then the implementer is stopped and ends as an infrastructure fault.
item, sid, code, runs = run("always", 99, "implementer")
assert len(runs) == 3 and sid in e.model_faults, len(runs)
row = e.store.get("sessions", sid)
assert (row["model_fixes"], row["model_mismatches"]) == (2, 3), dict(row)
e.store.update("sessions", sid, worktree=None)
e._finish_session(sid, code)
s = e.store.get("sessions", sid)
assert s["status"] == "failed" and s["summary"].startswith("Infrastructure fault"), dict(s)
kids = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (item,))
assert len(kids) == 1 and kids[0]["tier_reason"].startswith("infra retry"), "an infra retry, no round used"
assert kids[0]["tier"] == e.store.get("work_items", item)["tier"] and (kids[0]["round"] or 1) == (
    e.store.get("work_items", item)["round"] or 1)

# 5. A further fault on the same item: no retry, an item_failed card (Retry / Cancel), and Work without me leaves it.
item2, sid2, code2, _ = run("again", 99, "implementer")
e.store.kv_set(f"model_faults:{item2}", "1")
e.store.update("sessions", sid2, worktree=None)
e._finish_session(sid2, code2)
it = e.store.get("work_items", item2)
assert it["status"] == "failed" and it["notes"].startswith(MODEL_FAULT_NOTE), dict(it)
assert not e.store.query("SELECT id FROM work_items WHERE parent_id=?", (item2,)), "it was retried"
card = [n for n in e.needs_you() if n["kind"] == "item_failed" and n["item"] == item2]
assert card and "Model fault" in card[0]["text"], card
app.set_away(True)
e.set_paused(False)
e.autopilot()
e.set_paused(True)
assert e.store.get("work_items", item2)["status"] == "failed" and not e.store.query(
    "SELECT id FROM work_items WHERE parent_id=?", (item2,)), "Work without me retried a model fault"
app.set_away(False)

# 6. A read-only role is corrected twice, then let finish its answer (never stopped, never looped).
item3, sid3, code3, runs3 = run("review", 99, "reviewer", linger="1")
assert code3 == 0 and len(runs3) == 3, (code3, len(runs3))
assert e.store.get("sessions", sid3)["model_fixes"] == 2

# 7. Right model throughout: nothing recorded.
item4, sid4, code4, runs4 = run("clean", 0, "implementer")
assert code4 == 0 and len(runs4) == 1
assert e.store.get("sessions", sid4)["model_mismatches"] == 0 and e.store.get("sessions", sid4)["served_model"] is None

# 8. Reply output tokens are summed per session from the log, for the effort watch.
e._record_usage(sid4)
row = e.store.get("sessions", sid4)
assert (row["replies"], row["reply_out"]) == (1, 4), (row["replies"], row["reply_out"])
watch = e.metrics(24)["effort_watch"]
assert any(r["model"] == ASKED and r["effort"] == "high" and r["now"]["replies"] >= 1 and r["now"]["mean"] for r in watch), watch
assert modelcheck.reply_stats("\n".join([
    json.dumps({"type": "assistant", "message": {"id": "a", "model": ASKED, "usage": {"output_tokens": 3}}}),
    json.dumps({"type": "assistant", "message": {"id": "a", "model": ASKED, "usage": {"output_tokens": 9}}}),
    json.dumps({"type": "assistant", "message": {"id": "b", "model": "<synthetic>", "usage": {"output_tokens": 50}}}),
    json.dumps({"type": "assistant", "parent_tool_use_id": "t", "message": {"id": "c", "model": ASKED, "usage": {"output_tokens": 70}}}),
    json.dumps({"type": "assistant", "message": {"id": "d", "model": ASKED, "usage": {"output_tokens": 1}}})])) == (2, 10)

# 9. An unset effort on a Claude model is listed in one Needs you card; it goes once the effort is set, and
# Not now hides it until the list changes. Work without me does not touch it.
def cards():
    return [n for n in e.needs_you() if n["kind"] == "effort_unset"]
c = e.cfg.data
c["review"].update(enabled=True, provider="claude", model=ASKED)
c["review"].pop("effort", None)
e.cfg.update(c)
assert cards() and any(p.startswith("reviewer") for p in cards()[0]["places"]), cards()
app.set_away(True)
e.set_paused(False)
e.autopilot()
e.set_paused(True)
app.set_away(False)
assert cards(), "Work without me acted on it"
e.hide_effort_unset()
assert not cards()
c["review"]["effort"] = "medium"
e.cfg.update(c)
assert not any(p.startswith("reviewer") for n in cards() for p in n["places"])
c["review"].pop("effort")
e.cfg.update(c)
assert cards(), "the list changed, so the card is back"

# 10. Reports count them per model and role.
rows = e.metrics(24)["model_checks"]
assert any(r["model"] == ASKED and r["role"] == "implementer" and r["corrections"] >= 3 for r in rows), rows
assert any(r["role"] == "reviewer" for r in rows)
print("ok: model check")
