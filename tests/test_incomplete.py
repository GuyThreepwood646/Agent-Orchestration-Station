"""The implementer's STATUS line and the "incomplete" send-back kind: partial goes straight back twice and is
then reviewed, blocked goes to the orchestrator instead of being retried, no STATUS line is reviewed as
before, and the reviewer's "incomplete" counts toward a bigger tier only from the second time. Fake
implementer and reviewer, no network.
Run: python tests/test_incomplete.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import engine, providers  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "incomplete")
PY = sys.executable

# Stand-in implementer: the title's first word picks its STATUS line; every round writes something new.
IMPL = r'''
import re, sys, time
brief = sys.stdin.read()
title = re.search(r"## Work item #\d+: (.+)", brief).group(1)
kind, name = title.split()[0], title.split()[-1]
head = {"partial": "STATUS: partial - the docs\n- docs: not met, not written\n",
        "blocked": "STATUS: blocked - the parser item\n",
        "garbled": "STATUS: mostly there\nLeft undone: the docs.\n",
        "claim": "STATUS: complete\nALREADY DONE: a.py:1\n" + "x" * 4000 + "\n"}.get(kind, "")
if kind in ("barred", "mixed"):
    head = ("STATUS: partial - the Unity run\n\nNOT RUN HERE: the Unity run - rule 2\nOTHER GAPS: %s\n"
            % ("none" if kind == "barred" else "the docs"))
if kind == "claim":
    print(head + "Nothing to change.")
elif kind == "blocked":
    print(head + "I could not start.")
elif kind == "conflict":
    print("=== FILE: %s.py ===\n<<<<<<< HEAD\nv = 1\n=======\nv = 2\n>>>>>>> other\n=== END FILE ===\nDone." % name)
else:
    print("=== FILE: %s.py ===\n# STATUS: blocked - file text\nv = %d\n=== END FILE ===\n%sDone."
          % (name, time.time_ns(), head))
'''

# Stand-in reviewer: "lacking" titles are sent back as incomplete, everything else is accepted.
REVIEWER = r'''
import sys
brief = sys.stdin.read()
if "## Work item #" in brief and ": lacking " in brief:
    print('{"verdict": "send_back", "kind": "incomplete", "summary": "Docs missing.", "findings": ["1. docs"]}')
else:
    print('{"verdict": "accept", "summary": "Fine.", "findings": []}')
'''


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def wait(cond, what, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError("timed out: " + what + "; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:20]))


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo, AD = os.path.join(WORK, "repo"), os.path.join(WORK, "scratch")
os.makedirs(repo)
os.makedirs(AD)
for name, body in (("impl.py", IMPL), ("reviewer.py", REVIEWER)):
    open(os.path.join(AD, name), "w", encoding="utf-8").write(body)
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# module a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
e.trust(e.cfg.trust_info["sha"])
consults = []
e._consult = lambda item, situation, detail: consults.append((item["id"], situation, detail))
c = e.cfg.data
impl, rev = [PY, os.path.join(AD, "impl.py")], [PY, os.path.join(AD, "reviewer.py")]
c["providers"]["fake-impl"] = {"kind": "text", "cmd": impl, "plan_cmd": impl, "prompt_via": "stdin",
                               "local": False, "max_concurrent": 10}
c["providers"]["fake-review"] = {"kind": "agent", "cmd": rev, "plan_cmd": rev, "prompt_via": "stdin",
                                 "local": False, "max_concurrent": 10}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {t: {"provider": "fake-impl", "model": f"m-{t}"} for t in ("cheap", "mid", "top")}}}
c["review"] = {"enabled": True, "provider": "fake-review", "model": "rev", "max_rounds_per_tier": 2}
c["batch"]["auto"] = False
e.cfg.update(c)


def item(title):
    return e.create_item(title, task_type="t", files=[title.split()[-1] + ".py"], pass_mark="done, with docs")


def get(i):
    return e.store.get("work_items", i)


def chain(i):
    out = [get(i)]
    while True:
        kids = e.store.query("SELECT id FROM work_items WHERE parent_id=?", (out[-1]["id"],))
        if not kids:
            return out
        out.append(get(kids[0]["id"]))


def reviews(i):
    return e.store.query("SELECT COUNT(*) n FROM sessions WHERE role='reviewer' AND work_item_id=?", (i,))[0]["n"]


# The STATUS line: three words only, never guessed, file content is not the report.
assert engine._status("**STATUS:** partial - the docs")[0] == "partial"
assert engine._status("STATUS: complete\r\n- a: met")[0] == "complete"
for bad in ("", "partial, the docs are left undone", "STATUS: partially", "STATUS: partial or blocked",
            "=== FILE: a.py ===\nSTATUS: partial - x\n=== END FILE ===\nDone"):
    assert engine._status(bad)[0] is None, bad
long = "STATUS: partial - docs\nALREADY DONE: a.py:1\n" + "y" * 5000 + "\nFINDING: z"
cut = engine._cut_report(long)
assert len(cut) <= 3000 and cut.startswith("STATUS: partial - docs\nALREADY DONE: a.py:1\n") and cut.endswith("FINDING: z")
assert engine._cut_report("z" * 4000) == "z" * 1000 + "\n...\n" + "z" * 1995     # no such lines: a start and an end
assert "First line, exactly one of: `STATUS: complete`" in providers.IMPLEMENTER_RULES and "STATUS:" in providers.RESUME_ITEM
assert '"incomplete"' in providers.REVIEW_BRIEF

# 1. partial: two send-backs on the same tier without a review, then it is reviewed.
p = item("partial p")
wait(lambda: len(chain(p)) == 3 and chain(p)[-1]["status"] == "ready", "partial goes back twice, then review")
ch = chain(p)
assert [(i["tier"], i["status"], i["review_kind"]) for i in ch[:2]] == [("cheap", "sent_back", "incomplete")] * 2, ch
assert ch[2]["tier"] == "cheap" and [reviews(i["id"]) for i in ch] == [0, 0, 1]
assert "the docs" in ch[1]["description"] and "not written" in ch[1]["description"], ch[1]["description"]

# 1b. A barred Unity run as the only gap: reviewed at once. A doable gap too, or a type that runs Unity: back.
unity, e.tools.unity_project = e.tools.unity_project, lambda: "6000.4"
c["task_types"]["ue"] = dict(c["task_types"]["t"], brief='run "{unity_cmd}"')
e.cfg.update(c)
only = item("barred u")
wait(lambda: get(only)["status"] == "ready", "a barred run alone goes to review")
assert len(chain(only)) == 1 and reviews(only) == 1 and "Not run here: the Unity run" in get(only)["notes"]
for title, kind in (("mixed v", "t"), ("barred w", "ue")):
    i = e.create_item(title, task_type=kind, files=[title.split()[-1] + ".py"], pass_mark="done, with docs")
    wait(lambda: len(chain(i)) >= 2, title + " goes back")
    assert chain(i)[0]["review_kind"] == "incomplete" and reviews(i) == 0, chain(i)[0]
    e.item_action(chain(i)[-1]["id"], "cancel")
for empty in ("none", "Nothing - all ran", "n/a (no Unity needed)", "-"):
    assert not e._not_run({"task_type": "t"}, "STATUS: complete\nNOT RUN HERE: " + empty), empty
assert e._not_run({"task_type": "t"}, "NOT RUN HERE: none of the Unity checks")
e.tools.unity_project = unity

# 2. No STATUS line, or one that cannot be read: reviewed as before.
for title in ("plain q", "garbled r"):
    i = item(title)
    wait(lambda: get(i)["status"] == "ready", title)
    assert len(chain(i)) == 1 and reviews(i) == 1

# 3. A long claim keeps its STATUS and ALREADY DONE lines, so it is still judged as a claim.
claim = item("claim a")
wait(lambda: get(claim)["status"] == "no_changes", "claim accepted")
assert reviews(claim) == 1

# 4. The reviewer's "incomplete": the first does not count, later ones do (2 counting rounds a tier).
lack = item("lacking s")
wait(lambda: len(chain(lack)) >= 4, "incomplete escalates")
assert [i["tier"] for i in chain(lack)[:4]] == ["cheap", "cheap", "cheap", "mid"], [i["tier"] for i in chain(lack)]
e.item_action(chain(lack)[-1]["id"], "cancel")

# 5. blocked: not retried; it goes to the question consult, which may split it or make it wait.
b = item("blocked b")
wait(lambda: get(b)["status"] == "needs_input" and consults, "blocked asks")
assert len(chain(b)) == 1 and consults[-1][:2] == (b, "question") and "the parser item" in consults[-1][2]
assert e._blocked(get(b)) and "depends_on" in e._blocked_options(get(b))
dep = e.create_item("parser", task_type="t", files=["parser.py"], status="proposed")
after = e.create_item("after b", task_type="t", files=["after.py"], depends_on=[b], status="proposed")
assert not e._add_dependency(get(b), [b, after, 999999, "x"], "")          # itself, a cycle, unknown
e._apply_consult(get(b), "question", "", "depend", "r", {"depends_on": [dep]})
assert get(b)["depends_on"] == [dep] and get(b)["status"] == "queued" and f"#{dep}" in get(b)["description"]

s = item("blocked c")
wait(lambda: get(s)["status"] == "needs_input", "blocked asks again")
e._apply_consult(get(s), "question", "", "split", "r", {"items": [{"title": "part", "files": ["part.py"]}]})
assert get(s)["status"] == "cancelled" and "Split by the orchestrator" in get(s)["notes"]

# 6. Conflict markers left in the change: sent back as a bug, and no review is paid for.
k = item("conflict k")
wait(lambda: len(chain(k)) >= 2 and chain(k)[1]["status"] == "sent_back", "conflict is sent back twice")
assert [(i["status"], i["review_kind"]) for i in chain(k)[:2]] == [("sent_back", "bug")] * 2, [(i["status"], i["review_kind"]) for i in chain(k)]
assert reviews(k) == 0 and "k.py:1" in chain(k)[0]["review"], chain(k)[0]["review"]
e.item_action(chain(k)[-1]["id"], "cancel")

e.stop()
print("test_incomplete: all passed")
