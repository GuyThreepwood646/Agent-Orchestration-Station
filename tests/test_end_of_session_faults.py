"""A23 and A41: the end of a session. A run with no final message is sent once into the same conversation, not
reviewed; a refused read (denied_actions, empty answer) is an infrastructure fault; a quota error is a limit;
"ALREADY DONE by #n" is a claim; an item with no file to change is not retried for having no diff; a chat turn a
restart cut says so; the Codex card has two working buttons. Fake agent, real December log lines.
Run: python tests/test_end_of_session_faults.py"""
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
from aos import engine as engine_mod, providers  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "end-of-session-faults")
CALLS = os.path.join(WORK, "calls")
PY = sys.executable

# Real tails of Antigravity logs (Scrapitalism .aos/logs, December 2026), nothing else of the logs. session-1758:
# the account quota. session-3896: a refused read, an empty answer, exit 0 (its failed read_file step is shown here with
# a generic path in place of the project's own).
QUOTA = '''{"event":"step_update","step_update":{"conversation_id":"76a027ec-ae7b-4e9b-886f-9d3e97bf1e03","step_index":2,"state":"DONE","step_type":"error_message"}}
error: Individual quota reached. Please upgrade your subscription to increase your limits. Resets in 22h40m51s.
AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): Individual quota reached. Please upgrade your subscription to increase your limits. Resets in 22h40m51s.","status":"RESOURCE_EXHAUSTED","error_code":429,"code_kind":"http","retryable":true,"error_id":"24c2d9c0-1d77-450e-a18f-0e52bc304dcd-2"}
{"event":"result","result":{"conversation_id":"76a027ec-ae7b-4e9b-886f-9d3e97bf1e03","status":"ERROR","response":"","error":"Individual quota reached. Please upgrade your subscription to increase your limits. Resets in 22h40m51s.","duration_seconds":1.1473442,"num_turns":1,"usage":{"input_tokens":0,"output_tokens":0,"thinking_tokens":0,"cache_read_tokens":0,"total_tokens":0},"finished_reason":"error"}}
'''
DENIED = '''{"event":"step_update","step_update":{"conversation_id":"820aad82-bf7c-4c52-b732-3c68ded1cdfa","step_index":6,"state":"ERROR","step_type":"tool","tool_name":"read_file","tool_info":{"name":"read_file","parameters":{"Path":"F:\\\\proj\\\\.aos\\\\records\\\\knowledge\\\\chapter-24.md"}}}}
jetski: no output produced \u2014 a tool required the "read_file" permission that headless mode cannot prompt for, so it was auto-denied. Add an allow-rule under permissions.allow in settings.json (e.g. read_file(<target>)). Alternatively, re-run with --dangerously-skip-permissions to auto-approve all tools.
{"event":"result","result":{"conversation_id":"820aad82-bf7c-4c52-b732-3c68ded1cdfa","status":"SUCCESS","response":"","duration_seconds":11.4046331,"num_turns":1,"usage":{"input_tokens":24938,"output_tokens":461,"thinking_tokens":0,"cache_read_tokens":12174,"total_tokens":25399},"denied_actions":[{"action":"read_file","display_name":"ReadFile"}]}}
'''
AGY = {"cmd": ["agy", "--output-format", "stream-json", "-p={brief}"]}


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(cond, what, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out: " + what + "; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


# 0. Pure parts, on the real log tails.
f = providers.fault(AGY, QUOTA)
assert f and f["kind"] == "limit" and f["until"] and "Individual quota reached" in f["line"], f   # QX4: already a limit
assert providers.refused_action(DENIED) == "read_file on F:\\proj\\.aos\\records\\knowledge\\chapter-24.md", providers.refused_action(DENIED)
assert providers.refused_action(QUOTA) == ""
ok_result = DENIED.replace('"response":""', '"response":"Done."')
assert providers.refused_action(ok_result) == "", "a denied action with an answer is not a refused run"
assert providers.no_final_message(providers.parse_output(DENIED)[0])
assert providers.no_final_message(providers.parse_output(QUOTA)[0])
assert not providers.no_final_message(providers.parse_output(ok_result)[0])
for text in ("ALREADY DONE: a.py:1 has it.", "ALREADY DONE by #672. I changed no files.", "**ALREADY DONE by #672**"):
    assert re.search(engine_mod.ALREADY_DONE_RE, text), text
for text in ("It is already done by #672.", "Not ALREADY DONE: the work is open.", "ALREADY DONE is the word I would not use.",
             "The report said ALREADY DONE: and was wrong."):
    assert not re.search(engine_mod.ALREADY_DONE_RE, text), text

if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# module a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
e.trust(e.cfg.trust_info["sha"])
c = e.cfg.data
agent = [PY, os.path.join(HERE, "fake_nofinal.py"), "--output-format", "stream-json"]
c["providers"]["fake-agy"] = {"kind": "agent", "cmd": agent, "plan_cmd": agent, "prompt_via": "stdin", "local": False,
                              "max_concurrent": 10, "resume_args": ["--resume", "{conv}"], "hooks": ""}
c["providers"]["fake-claude"] = {"kind": "agent", "cmd": [PY, "x"], "plan_cmd": [PY, "x"], "prompt_via": "stdin",
                                 "local": False, "max_concurrent": 10, "hooks": "claude"}
c["providers"]["fake-codex"] = {"kind": "agent", "cmd": ["codex", "exec"], "plan_cmd": ["codex", "exec"],
                                "prompt_via": "stdin", "local": False, "max_concurrent": 10, "hooks": ""}
c["providers"]["fake-nores"] = dict(c["providers"]["fake-agy"], resume_args=[])        # cannot resume a conversation
grab = os.path.join(HERE, "fake_grab_reviewer.py")
c["providers"]["fake-grab"] = {"kind": "agent", "cmd": [PY, grab, WORK], "plan_cmd": [PY, grab, WORK],
                               "prompt_via": "stdin", "local": False, "max_concurrent": 10}
tiers = {t: {"provider": "fake-agy", "model": f"m-{t}"} for t in ("cheap", "mid", "top")}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "tiers": tiers},
                   "n": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": "fake-nores", "model": "m"} for t in ("cheap", "mid", "top")}},
                   "ux": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "brief": "run {unity_cmd}",
                          "tiers": tiers}}
c["review"] = {"enabled": False, "provider": "fake-agy", "model": "rev", "max_rounds_per_tier": 2}
c["batch"]["auto"] = False
e.cfg.update(c)


def chain(i):
    out = []
    while i:
        it = e.store.get("work_items", i)
        out.append(it)
        kids = e.store.query("SELECT id FROM work_items WHERE parent_id=?", (i,))
        i = kids[0]["id"] if kids else None
    return out


def calls():
    return [json.load(open(os.path.join(CALLS, f), encoding="utf-8"))
            for f in sorted(os.listdir(CALLS), key=lambda x: int(x[5:-5]))]


# 1. (a) No final message: not reviewed, no round used; one resend into the same conversation.
nf = e.create_item("nofinal one", task_type="t", files=["nofinal_one.py"])
wait(lambda: len(chain(nf)) == 2 and chain(nf)[1]["status"] not in ("queued", "running"), "the resend")
first, second = chain(nf)
s1, s2 = (e.store.get("sessions", i["session_id"]) for i in (first, second))
assert "without a final message" in (s1["summary"] or "") and s1["status"] == "failed", s1["summary"]
assert second["round"] == first["round"] and second["tier"] == first["tier"], (first["round"], second["round"])
assert s1["conversation_id"] == "conv-nofinal-one" and "--resume" in calls()[1]["argv"], calls()[1]["argv"]
assert providers.NO_FINAL_MESSAGE not in (s2["summary"] or "") and e.NO_REPORT_RESEND in calls()[1]["brief"], calls()[1]["brief"][-400:]
assert e.store.kv_get(f"no_report_resend:{nf}") == "1"

# 2. (A41-2) A refused read with an empty answer: an infrastructure fault naming the action and path; the retry goes on.
dn = e.create_item("denied read", task_type="t", files=["denied_read.py"])
wait(lambda: len(chain(dn)) == 2 and chain(dn)[1]["status"] not in ("queued", "running"), "the retry after a refused read")
first, second = chain(dn)
s1 = e.store.get("sessions", first["session_id"])
assert "refused read_file on F:\\proj" in s1["summary"] and s1["summary"].startswith("Infrastructure fault"), s1["summary"]
assert (second["tier_reason"] or "").startswith("infra retry") and second["round"] == first["round"], second["tier_reason"]

# 3. (c) "ALREADY DONE by #672." is a claim (review is off, so it ends no_changes), not a no-change failure to retry.
ad = e.create_item("already by", task_type="t", files=["already_by.py"])
wait(lambda: e.store.get("work_items", ad)["status"] not in ("queued", "running"), "the claim")
it = e.store.get("work_items", ad)
assert it["status"] == "no_changes" and it["notes"].startswith("Already done:") and len(chain(ad)) == 1, (it["status"], it["notes"])

# 3b. Without a way to resend, work the session changed is kept and goes on, not freed and redone (fix 1).
nr = e.create_item("nofinal changed", task_type="n", files=["nofinal_changed.py"])
wait(lambda: e.store.get("work_items", nr)["status"] not in ("queued", "running"), "the unresumable session")
it = e.store.get("work_items", nr)
s1 = e.store.get("sessions", it["session_id"])
assert len(chain(nr)) == 1 and it["status"] in ("review", "ready") and s1["status"] == "done", (it["status"], s1["status"])
assert "nofinal_changed.py" in json.loads(s1["touched"]) if isinstance(s1["touched"], str) else "nofinal_changed.py" in s1["touched"]
assert not e.store.kv_get(f"no_report_resend:{nr}"), "the resend was spent although none was possible"

# 3c. A run-only item (no file, a Unity type) with a reviewer goes to review; any other item without a diff, and one with
# no reviewer, is retried as before (fix 2).
e.cfg.update(dict(e.cfg.data, review={"enabled": True, "provider": "fake-grab", "model": "rev", "max_rounds_per_tier": 2}))
ro = e.create_item("quiet run text", task_type="ux", files=[])
ra = e.create_item("already run only", task_type="ux", files=[])
rev = lambda i: os.path.join(WORK, f"rev-{i}.txt")
wait(lambda: os.path.exists(rev(ro)) and os.path.exists(rev(ra)), "both reviews")
assert len(chain(ro)) == 1 and len(chain(ra)) == 1, "a run-only item was retried instead of reviewed"
# Its review is of a run; an ALREADY DONE claim, also on a run-only item, keeps its own text, word for word.
run_text, claim_text = open(rev(ro), encoding="utf-8").read(), open(rev(ra), encoding="utf-8").read()
assert "## This review is of a run, not a change" in run_text and "claim, not a change" not in run_text, run_text[-1500:]
assert "## This review is of a claim, not a change" in claim_text and "of a run, not a change" not in claim_text
assert providers.REVIEW_CLAIM_SECTION in claim_text and providers.REVIEW_RUN_SECTION in run_text
nf2 = e.create_item("quiet plain no files", task_type="t", files=[])
wait(lambda: len(chain(nf2)) >= 2, "a non-Unity item without files is retried")
assert chain(nf2)[0]["status"] == "retried" and "without changing any file" in chain(nf2)[0]["notes"], chain(nf2)[0]["notes"]
e.cfg.update(dict(e.cfg.data, review={"enabled": False, "provider": "fake-agy", "model": "rev", "max_rounds_per_tier": 2}))
ro2 = e.create_item("quiet run only two", task_type="ux", files=[])
wait(lambda: len(chain(ro2)) >= 2, "with no reviewer a run-only item is retried")
assert chain(ro2)[0]["status"] == "retried", chain(ro2)[0]["status"]
qf = e.create_item("quiet with file", task_type="t", files=["quiet_with_file.py"])
wait(lambda: len(chain(qf)) >= 2, "the retry of a quiet item that names a file")
assert chain(qf)[0]["status"] == "retried" and "without changing any file" in chain(qf)[0]["notes"], chain(qf)[0]["notes"]

# 4. (b) A chat turn cut by a restart says so; a workspace member's turn is left alone.
e.store.insert("sessions", role="orchestrator", provider="fake-agy", model="m", status="running", reason="chat with you",
               started=time.time())
e.store.insert("sessions", role="orchestrator", provider="fake-agy", model="m", status="running", reason="plan: x",
               started=time.time())
before = len(e._orch_chat())
e._recover()
chat = e._orch_chat()
assert len(chat) == before + 1 and chat[-1]["who"] == "orchestrator" and "restarted before I answered; ask again" in chat[-1]["text"], chat[-1]

# 5. (d) The Codex card: shown for a Codex tier, "Keep" is remembered for those tiers, "Move these tiers" moves them.
d = e.cfg.data
d["task_types"]["t"]["tiers"]["mid"] = {"provider": "fake-codex", "model": "gpt"}
e.cfg.update(d)
want = copy = json.dumps(e.cfg["task_types"]["t"]["tiers"], sort_keys=True)
card = e.codex_card()
assert card and card["kind"] == "codex_unguarded" and card["tiers"] == ["t/mid"] and "without the AOS guard" in card["text"], card
assert [a["id"] for a in card["acts"]] == ["move", "keep"] and card["act"] == "codex_move" and card["decline"] == "codex_keep"
assert sum(n["kind"] == "codex_unguarded" for n in e.needs_you()) == 1
assert json.dumps(e.cfg["task_types"]["t"]["tiers"], sort_keys=True) == want, "showing the card changed a tier"
e.codex_keep()
assert e.codex_card() is None and not [n for n in e.needs_you() if n["kind"] == "codex_unguarded"]
d = e.cfg.data
d["task_types"]["t"]["tiers"]["top"] = {"provider": "fake-codex", "model": "gpt"}
e.cfg.update(d)
card = e.codex_card()
assert card and card["tiers"] == ["t/mid", "t/top"], "the card did not return for new tiers"
d = e.cfg.data
d["task_types"]["t"]["tiers"]["cheap"] = {"provider": "fake-claude", "model": "m-cheap"}
e.cfg.update(d)
r = e.codex_move()
assert r["moved"] == ["t/mid", "t/top"] and not r["left"], r
assert {e.cfg["task_types"]["t"]["tiers"][t]["provider"] for t in ("cheap", "mid", "top")} == {"fake-claude"}
assert e.codex_card() is None
srv = open(os.path.join(os.path.dirname(HERE), "aos", "server.py"), encoding="utf-8").read()
page = open(os.path.join(os.path.dirname(HERE), "aos", "static", "index.html"), encoding="utf-8").read()
for route, fn in (("/api/codex/move", "codex_move"), ("/api/codex/keep", "codex_keep")):
    assert f'"{route}"' in srv and f"eng.{fn}()" in srv and f"post('{route}')" in page, f"{route} is not wired"

# 6. (A41-3) For an Antigravity session the bearing part of the knowledge record is in the brief, not a path it cannot read.
e.chapter()
know = os.path.join(e.cfg.dir, "records", e.knowledge_file())
os.makedirs(os.path.dirname(know), exist_ok=True)
open(know, "w", encoding="utf-8").write("# Chapter\n\n## Parser\nThe tokenizer drops blank lines; keep that.\n\n"
                                         "## Audio\nSound effects need the SFX model installed.\n\n## Filler\n" + "x " * 6000)
item = e.store.get("work_items", nf)
item = dict(item, title="Fix the tokenizer", description="", files=["parser.py"])
plain, inline = e.worker_records_note(item, False), e.worker_records_note(item, True)
assert know.replace("\\", "/") in plain.replace("\\", "/") and "tokenizer drops blank lines" not in plain, plain
assert "tokenizer drops blank lines" in inline and "SFX model" not in inline and len(inline) < 7000, inline[:600]
assert "cannot read" in inline and know not in inline
print("ok")
