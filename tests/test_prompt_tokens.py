"""Prompt size and prompt caching: the repository overview, the review diff cap, the turn cap, briefs
that start with the same static text, and the chapter conversation: plans, consults and the chat all
resume one orchestrator conversation, send only what it has not seen, and take turns. Fake agents only."""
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
from aos import providers  # noqa: E402
from aos.config import DEFAULTS, Config  # noqa: E402
from aos.engine import Engine, repo_overview, review_diff  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "prompt-tokens")
PY = sys.executable
PLACEHOLDER = re.compile(r"\{[a-z_]+\}")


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


def shared_prefix(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


# 1. The repository overview stays small however many files there are, and keeps every folder's count.
many = [f"src/mod{i % 40}/file{i}.py" for i in range(5000)] + ["README.md", "Assets/Art/b.png"]
ov = repo_overview(many)
assert len(ov) <= 4100, len(ov)
assert "src/mod0: " in ov and "file17.py" not in ov and "README.md" in ov and "src/mod0" in ov, ov[:500]
assert "All tracked files by folder" in ov and "Assets/Art: 1" in ov, ov[-400:]
small = repo_overview(["a.py", "lib/b.py", "lib/c.png"])
assert "lib/b.py" in small and "c.png" not in small.split("All tracked")[0], small

# 2. The review diff: whole up to the cap; above it, the claimed files' hunks first and the rest named.
hunk = lambda p, n: f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n@@ -1 +1 @@\n" + "+x\n" * n
small_diff = hunk("a.py", 10)
assert review_diff(small_diff, ["a.py"]) == small_diff
big = hunk("other/gen.json", 9000) + hunk("src/a.py", 200) + hunk("src/b.py", 200)
cut = review_diff(big, ["src/*.py"], cap=20000, base="abc123")
assert "diff --git a/src/a.py" in cut and "diff --git a/src/b.py" in cut and "diff --git a/other" not in cut, cut[:300]
assert "- other/gen.json" in cut and "git diff abc123..HEAD" in cut and len(cut) < 21000, cut[-500:]
huge = review_diff(hunk("src/a.py", 30000), ["src/a.py"], cap=20000)
assert len(huge) < 21000 and "src/a.py (cut; the rest of it)" in huge
# A claimed file larger than the room is cut, not dropped, even when smaller files would fit; the
# smaller claimed file goes in whole first, and unclaimed files only get what is left.
mixed = review_diff(hunk("src/big.py", 30000) + hunk("src/small.py", 100) + hunk("docs/x.md", 50),
                    ["src/*.py"], cap=20000)
assert "diff --git a/src/big.py" in mixed and "this file's diff is cut here" in mixed, mixed[-600:]
assert "diff --git a/src/small.py" in mixed and "- src/big.py (cut; the rest of it)" in mixed
assert "diff --git a/docs/x.md" not in mixed and "- docs/x.md" in mixed and len(mixed) < 21000
# With nothing claimed, the smallest changes go in whole and the largest are named.
none = review_diff(hunk("gen/huge.json", 30000) + hunk("a.py", 100) + hunk("b.py", 300), [], cap=20000)
assert "diff --git a/a.py" in none and "diff --git a/b.py" in none and "diff --git a/gen" not in none
assert "- gen/huge.json" in none

# 3. The turn cap is a provider setting, like effort: Claude Code takes --max-turns, others nothing.
claude = DEFAULTS["providers"]["claude"]
cmd = providers.build_command(claude, "m", "b", plan=True, effort="low", max_turns=12)
assert cmd[cmd.index("--max-turns") + 1] == "12" and "--effort" in cmd, cmd
assert "--max-turns" not in providers.build_command(claude, "m", "b", plan=True, max_turns=0)
old_claude = {k: v for k, v in claude.items() if k != "max_turns_args"}      # a config saved before it existed
assert "--max-turns" in providers.build_command(old_claude, "m", "b", plan=True, max_turns=5)
codex = DEFAULTS["providers"]["chatgpt"]
cx = providers.build_command(codex, "m", "b", plan=True, max_turns=5)
assert "--max-turns" not in cx and cx[-1] == "-", cx

# 4. Consults and chat run on the orchestrator; a saved consult turn cap moves to it, and the consult
# block is dropped.
if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(os.path.join(repo, ".aos"))
json.dump({"orchestrator": {"provider": "claude", "model": "claude-opus-5-5"},
           "consult": {"same_as_orchestrator": False, "provider": "claude", "model": "claude-sonnet-5-5",
                       "max_turns": 9}},
          open(os.path.join(repo, ".aos", "config.json"), "w"))
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
cfg = Config(repo)
assert "consult" not in cfg.data and cfg["orchestrator"]["max_turns"] == 9, cfg.data.get("consult")
assert DEFAULTS["orchestrator"]["max_turns"] == 15 and "consult" not in DEFAULTS

for n in ("a", "b", "c", "d"):
    open(os.path.join(repo, f"{n}.py"), "w").write(f"# module {n}\n")
open(os.path.join(repo, ".aos", "TRAINING.md"), "w").write(
    "# Test training\n\n## 7. Briefs\nBACKGROUND-MARKER: run python only.\n\n## 8. Tests\nnone\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
CALLS = os.path.join(WORK, "calls")
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS

e = Engine(repo)
c = e.cfg.data
fake = [PY, "-X", "utf8", os.path.join(HERE, "fake_recorder.py")]
c["providers"]["rec"] = {"kind": "agent", "cmd": fake, "plan_cmd": fake, "prompt_via": "stdin", "hooks": "",
                         "local": False, "max_concurrent": 10, "resume_args": ["--resume", "{conv}"],
                         "max_turns_args": ["--max-turns", "{turns}"]}
c["task_types"] = {k: {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                        "tiers": {t: {"provider": "rec", "model": "m"} for t in ("cheap", "mid", "top")}}
                    for k in ("t", "r")}
c["task_types"]["r"]["produces"] = "report"
c["review"] = {"enabled": True, "provider": "rec", "model": "rev", "max_rounds_per_tier": 2,
               "skip_small": {"task_types": []}}
c["orchestrator"] = {"provider": "rec", "model": "orch", "max_turns": 7}
c["batch"]["auto"] = False
c["autonomy"]["retry_failures"] = False          # a failed item stays failed, so no implementer runs meanwhile
c["auto_approve_plans"] = False
c["routing_log"] = ""
e.cfg.update(c)


def calls():
    out = []
    for name in sorted(os.listdir(CALLS), key=lambda f: int(f[5:-5])):
        out.append(json.load(open(os.path.join(CALLS, name), encoding="utf-8")))
    return out


def new_calls(since, kind="## Your role: orchestrator"):
    """Calls after the first `since`, of one kind: plans, consults and chat open with the orchestrator card."""
    kind = "## Their latest message" if kind == "chat" else kind
    return [x for x in calls()[since:] if kind in x["brief"]]


# 5. Two implementer briefs and two reviewer briefs of one task type share their static start.
i1 = e.create_item("change module a", "Append to a.", "t", ["a.py"], pass_mark="a changed")
i2 = e.create_item("change module c, a longer title", "Append to c, then stop.", "t", ["c.py"], pass_mark="c changed")
wait(e, lambda: all(e.store.get("work_items", i)["status"] == "ready" for i in (i1, i2)))
impl = [x["brief"] for x in calls() if "## Files you are cleared to change" in x["brief"]]
revs = [x["brief"] for x in calls() if "## Diff" in x["brief"]]
assert len(impl) == 2 and len(revs) == 2, [x["brief"][:80] for x in calls()]
for b in impl + revs:
    assert not PLACEHOLDER.search(b), PLACEHOLDER.search(b).group(0)
    assert b.index("## Your role") < b.index("## This session") < b.index("## Work item #"), b[:300]
    assert "BACKGROUND-MARKER" in b or "## Diff" in b
impl_prefix = shared_prefix(*impl)
rev_prefix = shared_prefix(*revs)
# The shared start runs through the rules and the training background, up to the session block.
assert impl_prefix >= impl[0].index("## This session") - 1 and impl_prefix > 3000, impl_prefix
assert rev_prefix >= revs[0].index("## This session") - 1 and rev_prefix > 1500, rev_prefix
assert "BACKGROUND-MARKER" in impl[0][:impl_prefix] and "## Rules" in impl[0][:impl_prefix]
assert "Reply with ONLY a JSON object" in revs[0][:rev_prefix]
print(f"shared prefix: implementer {impl_prefix} of {len(impl[0])} chars, reviewer {rev_prefix} of {len(revs[0])} chars")

# A report brief is ordered the same way, with every placeholder filled.
rep = e.create_item("audit module a", "Check a.", "r", ["a.py"], pass_mark="findings with evidence")
wait(e, lambda: e.store.get("work_items", rep)["status"] == "reported")
rb = [x["brief"] for x in calls() if "## Where to look" in x["brief"]][0]
assert not PLACEHOLDER.search(rb) and "BACKGROUND-MARKER" in rb, rb
assert rb.index("## Your role: reporter") < rb.index("## Rules") < rb.index("## This session") \
    < rb.index("## Work item #") < rb.index("## Where to look"), rb

# The guard's after-summary restatement still carries the whole card, specifics included.
static, session = e._role_parts("implementer", id=i1, title="change module a", worktree="W", branch="B")
card = e._role_card("implementer", id=i1, title="change module a", worktree="W", branch="B")
assert static in card and f'#{i1}, "change module a", in the worktree W on branch B' in card
e._guard_session(990, "implementer", repo, card)
sess = json.load(open(os.path.join(e.guard_dir, "s990.json"), encoding="utf-8"))
assert card in sess["purpose"] and card in sess["keep"] and "on branch B" in sess["purpose"]

# Reviews, consults and chat start without the user's skills and without the Skill tool.
e.cfg.data["providers"]["lean"] = dict(DEFAULTS["providers"]["claude"])
lc = e._lean(["claude", "-p"], e.cfg.data["providers"]["lean"], 991, "Read,Glob,Grep", skills_off=True)
assert "--disable-slash-commands" in lc and "Skill" not in lc[lc.index("--tools") + 1], lc
# ...and without the user's own settings (their plugins, hooks and personal CLAUDE.md).
assert lc[lc.index("--setting-sources") + 1] == "project,local", lc
e.cfg.data["session_setting_sources"] = None
assert "--setting-sources" not in e._lean(["claude", "-p"], e.cfg.data["providers"]["lean"], 992, "Read")
e.cfg.data.pop("session_setting_sources")

# 6. The first plan of a chapter gets the whole request, and lists only work still in flight.
e.store.update("work_items", i1, status="failed")
gone = e.create_item("old archived thing", "", "t", ["d.py"])
e.store.update("work_items", gone, archived=1)
start = len(calls())
e.plan("ask first: split the work")
wait(e, lambda: not e.planning)
first = new_calls(start)
assert len(first) == 1 and "--resume" not in first[0]["argv"] and "--max-turns" not in first[0]["argv"], first[0]["argv"]
pb = first[0]["brief"]
assert not PLACEHOLDER.search(pb), PLACEHOLDER.search(pb).group(0)
inflight = pb.split("## Work already in flight", 1)[1].split("## Goal", 1)[0]
assert f"#{i2} [ready]" in inflight and "old archived" not in inflight, inflight
assert f"#{i1} [failed]" in inflight, inflight                 # failed work still waits on the user
assert f"#{rep} " not in inflight, inflight                    # a finished report is not in flight
assert pb.index("## Routing rules") < pb.index("## Project training document") < pb.index("## The repository") \
    < pb.index("## Goal"), "static text must come first"
q = e.orchestrator_questions()
ch1 = e.chapter()
assert q and q["questions"] == ["A or B?"] and q["seen"]["max_id"] >= i2 and q["chapter"] == ch1["id"], q
n_ask = [i + 1 for i, x in enumerate(calls()) if x["brief"] == pb][0]     # call numbers count from 1
assert ch1["conv"] == f"p{n_ask}" and ch1["state"]["kinds"] == ["plan"], ch1
print(f"plan brief on the test repo: {len(pb)} chars")


def resumed(call):
    return call["argv"][call["argv"].index("--resume") + 1] if "--resume" in call["argv"] else None


# 7. A new goal in the same chapter goes on in its conversation with only what changed and the goal.
start = len(calls())
e.plan("an unrelated goal planned meanwhile")
wait(e, lambda: not e.planning)
nxt = new_calls(start, "## A new goal")
assert len(nxt) == 1 and resumed(nxt[0]) == f"p{n_ask}", [x["argv"] for x in calls()[start:]]
nb = nxt[0]["brief"]
assert "## Routing rules" not in nb and "## Your role" not in nb and "unrelated goal" in nb, nb[:400]
assert "new: #" in nb and "first part" in nb and not PLACEHOLDER.search(nb), nb      # the first plan's item
assert len(nb) < len(pb) / 3, (len(nb), len(pb))
n_next = [i + 1 for i, x in enumerate(calls()) if x["brief"] == nb][0]

# Answering the questions goes on in the chapter's conversation with only the answers and what changed,
# naming the goal it continues, not the one planned meanwhile.
start = len(calls())
e.answer_orchestrator("B, please.")
wait(e, lambda: not e.planning)
follow = new_calls(start, "## Your questions are answered")
assert len(follow) == 1 and resumed(follow[0]) == f"p{n_next}", follow
fb = follow[0]["brief"]
assert "B, please." in fb and "A or B?" in fb and "ask first: split the work" in fb and "unrelated goal" not in fb, fb
# Item brief paths in "what changed" depend on where the checkout lives: they are not counted.
assert "## Routing rules" not in fb and "## Your role" not in fb and len(fb.replace(e.briefs_dir, "")) < 1500 and not PLACEHOLDER.search(fb)
plan_sessions = e.store.query("SELECT DISTINCT chapter_id FROM sessions WHERE reason LIKE 'plan:%'")
assert [r["chapter_id"] for r in plan_sessions] == [ch1["id"]], plan_sessions

# 8. The chat is the same orchestrator: its first message in the chapter resumes the conversation with
# the chat's rules and the state (no role card again), on the orchestrator's model and turn cap.
start = len(calls())
e.talk("What is going on?")
wait(e, lambda: not e.talking)
t1 = new_calls(start, "chat")
assert len(t1) == 1 and resumed(t1[0]) == e.store.query(
    "SELECT conversation_id c FROM sessions WHERE reason='chat with you'")[0]["c"], t1[0]["argv"]
assert resumed(t1[0]) and t1[0]["argv"][t1[0]["argv"].index("--max-turns") + 1] == "7", t1[0]["argv"]
chat_sess = e.store.query("SELECT model, chapter_id FROM sessions WHERE reason='chat with you' ORDER BY id DESC LIMIT 1")[0]
assert chat_sess["model"] == "orch" and chat_sess["chapter_id"] == ch1["id"], chat_sess
b1 = t1[0]["brief"]
assert "### Work items (newest first)" in b1 and "You cannot change anything yourself" in b1 and not PLACEHOLDER.search(b1)
assert "## Your role" not in b1
assert b1.index("Reply with ONLY a JSON object") < b1.index("## Now (") < b1.index("## Their latest message")
assert '{"type": "pause"}' in b1 and "{{" not in b1, "the action examples must read as single-brace JSON"
e.create_item("brand new item", "", "t", ["d.py"], status="proposed")
start = len(calls())
e.talk("And now?")
wait(e, lambda: not e.talking)
t2 = new_calls(start, "chat")[0]
n1 = int(re.search(r"Reply (\d+)", e._orch_chat()[-3]["text"]).group(1))
assert resumed(t2) == f"t{n1}", (t2["argv"], n1)
b2 = t2["brief"]
assert "## What changed since their last message" in b2 and "brand new item" in b2 and "And now?" in b2, b2
assert "You cannot change anything yourself" not in b2 and "change module c" not in b2, b2   # unchanged items stay out
assert len(b2) < len(b1), (len(b2), len(b1))
assert not PLACEHOLDER.search(b2)
assert e._orch_chat()[-1]["text"].startswith("Reply"), e._orch_chat()[-1]

# 9. Consults are the same orchestrator too: the first one in the chapter brings the consult rules, a
# later one only the options and the item; both on the orchestrator's model and turn cap.
item = e.store.get("work_items", i2)
start = len(calls())
e._consult_run(i2, "question", "Should it return 1 or 2?", item)
cb = new_calls(start, "## Situation")
assert len(cb) == 1 and resumed(cb[0]), cb[0]["argv"]          # the chapter's conversation goes on
cb = cb[0]
assert cb["argv"][cb["argv"].index("--max-turns") + 1] == "7" and not PLACEHOLDER.search(cb["brief"])
assert "## Project background" in cb["brief"] and "## Your role" not in cb["brief"]
assert cb["brief"].index("## Your options") < cb["brief"].index("## Situation") < cb["brief"].index("## Work item #")
consult_sess = e.store.query("SELECT model, chapter_id, about_item FROM sessions WHERE reason LIKE 'consult on%' "
                             "ORDER BY id DESC LIMIT 1")[0]
assert consult_sess == {"model": "orch", "chapter_id": ch1["id"], "about_item": i2}, consult_sess
start = len(calls())
e._consult_run(i2, "question", "And 3 or 4?", item)
cb2 = new_calls(start, "## Situation")[0]
assert resumed(cb2) == resumed(cb), (cb2["argv"], cb["argv"])          # the consult kept the conversation
assert "## Project background" not in cb2["brief"] and "same rules and reply format" in cb2["brief"]
# Accepted work to fold into the records rides on whichever orchestrator call comes next, so compare
# the consults without it.
own = lambda t: t.split("## Accepted work to fold into the records")[0]
assert "## Your options" in cb2["brief"] and "And 3 or 4?" in cb2["brief"] and len(own(cb2["brief"])) < len(own(cb["brief"]))

# 10. One call at a time: while a plan or consult holds the conversation, a chat message is taken and
# waits (it is not refused), and runs when the conversation is free.
e.orch_lock.acquire()
e.orch_busy = "planning"
start = len(calls())
assert e.talk("Are you there?") == "asked"
time.sleep(1.5)
assert e.talking and not new_calls(start, "chat"), ("the chat must wait for the conversation", e.talking,
                                                    e._orch_chat()[-1])
assert e.state()["orch_busy"] == "planning"
try:
    e.talk("And again?")
    raise AssertionError("a second chat message while one waits must be refused")
except ValueError:
    pass
e.orch_busy = ""
e.orch_lock.release()
wait(e, lambda: not e.talking)
assert len(new_calls(start, "chat")) == 1 and e._orch_chat()[-1]["text"].startswith("Reply"), e._orch_chat()[-1]

# 11. A resumed answer that stops at the turn cap is not asked again fresh: one call, and the reply says so.
start = len(calls())
e.talk("cap me if you can")
wait(e, lambda: not e.talking)
capped = new_calls(start, "chat")
assert len(capped) == 1 and "--resume" in capped[0]["argv"], [x["argv"] for x in capped]
assert "cap of 7 turns" in e._orch_chat()[-1]["text"], e._orch_chat()[-1]

# A conversation the CLI no longer has is asked again once, fresh, with the whole request.
e._chapter_save(e.chapter(), conv="gone")
start = len(calls())
e.talk("Still there?")
wait(e, lambda: not e.talking)
lost = new_calls(start, "chat")
assert len(lost) == 2 and resumed(lost[0]) == "gone" and "--resume" not in lost[1]["argv"], [x["argv"] for x in lost]
assert "## Your role" in lost[1]["brief"] and e._orch_chat()[-1]["text"].startswith("Reply"), e._orch_chat()[-1]

# 12. A new chapter: the next chat starts fresh in chapter 2 with the role card. (The dashboard's "New
# orchestrator" hands over with a close-out first: tests/test_chapters.py.)
e.new_chapter()
ch2 = e.chapter()
assert ch2["id"] != ch1["id"] and not ch2["conv"] and ch2["title"] == "Chapter 2", ch2
assert e.store.get("chapters", ch1["id"])["ended"], "the first chapter must be ended"
start = len(calls())
e.talk("Fresh start?")
wait(e, lambda: not e.talking)
t3 = new_calls(start, "chat")[0]
assert "--resume" not in t3["argv"] and "## Your role" in t3["brief"] and "### Work items (newest first)" in t3["brief"]
assert e.state()["chapter"]["id"] == ch2["id"] and e.state()["chapter"]["resumes"]

# A changed orchestrator model starts the chapter's conversation fresh.
e.cfg.data["orchestrator"]["model"] = "orch2"
start = len(calls())
e.talk("Other model?")
wait(e, lambda: not e.talking)
t4 = new_calls(start, "chat")[0]
assert "--resume" not in t4["argv"] and e.chapter()["model"] == "orch2"
e.cfg.data["orchestrator"]["model"] = "orch"

# 13. The reply shows while it is written: the state carries the part written so far, and the finished
# message replaces it.
e.talk("slow stream please")
seen = set()
deadline = time.time() + 30
while e.talking and time.time() < deadline:
    seen.add(e.state()["orch_partial"])
    time.sleep(0.1)
assert "First half," in seen and not any("{" in x or "actions" in x for x in seen), seen
assert e.state()["orch_partial"] == "" and e._orch_chat()[-1]["text"] == "First half, then the rest.", e._orch_chat()[-1]

# 14. The plan lists a report once, and only when the records have not taken it in. A second plan in the
# same conversation does not send the reports list again; INDEX.md holds every report.
e.cfg.data["auto_approve_plans"] = True            # a handover then goes on without waiting for a read-back
t0 = time.time()
e.store.kv_set("records_fold", "[]")
e.store.kv_set("records_fold_since", str(t0))     # everything that finished before t0 is in the records


def make_report(word, ended):
    i = e.create_item(f"audit {word}", "", "r", ["a.py"], status="proposed")
    e.store.update("work_items", i, status="reported", ended=ended, review=f"{word} findings: all fine.\nMore text.")
    return i


old_rep = make_report("zzoldfolded", t0 - 100)
new_rep = make_report("zznewone", t0 + 10)
listed = e.reports_index()
assert f"#{new_rep} " in listed and f"#{old_rep} " not in listed, listed
assert "INDEX.md" in listed and "grep it" in listed, listed
index_text = open(os.path.join(e.reports_dir, "INDEX.md"), encoding="utf-8").read()
assert f"#{new_rep} " in index_text and f"#{old_rep} " in index_text and "chars" in index_text, index_text
assert f"#{old_rep} " in e.reports_index(f"look at #{old_rep} again"), "a report the goal names stays listed"
assert f"#{new_rep} " not in e.reports_index("", skip={new_rep})

e.cfg.data["chapters"] = {"cost_limit": 1000000}
e.new_chapter("a clean start for the report checks")
start = len(calls())
e.plan("goal for the first full plan")
wait(e, lambda: not e.planning)
full = new_calls(start)
assert len(full) == 1 and "--resume" not in full[0]["argv"], [x["argv"] for x in full]
fb1 = full[0]["brief"]
rep1 = fb1.split("## Reports from earlier work items")[1].split("## Open findings")[0].split("## Work already")[0]
assert rep1.count(f"#{new_rep} ") == 1 and f"#{old_rep} " not in rep1, rep1
assert "## Reports from earlier work items" in fb1 and "INDEX.md" in fb1

late_rep = make_report("zzlatenew", time.time() + 20)
start = len(calls())
e.plan("goal for the second plan")
wait(e, lambda: not e.planning)
second = new_calls(start, "## A new goal")
assert len(second) == 1 and "--resume" in second[0]["argv"], [x["argv"] for x in calls()[start:]]
sb = second[0]["brief"]
head = sb.split("## Tried and dropped")[0]
tail = sb.split("## Reports from earlier work items")[1].split("## Work already")[0]
assert head.count(f"#{late_rep} ") == 1 and "new report" in head and f"#{late_rep} " not in tail, sb   # once
# The records' fold-in list is its own section and may name the report, depending on whether the background
# chapter tick scanned before this plan; it is not the reports list, so leave it out of the check.
sb_no_fold = re.sub(r"\n## Accepted work to fold into the records\n.*?(?=\n## |\Z)", "", sb, flags=re.S)
assert f"#{new_rep} " not in sb_no_fold and f"#{old_rep} " not in sb_no_fold, sb   # the earlier list is not sent again
assert "INDEX.md" in sb and not PLACEHOLDER.search(sb), sb

# The next prompt would push the conversation past the cost limit: a fresh chapter conversation starts
# first, and the plan goes out as a full request.
ch_before = e.chapter()
e.cfg.data["chapters"] = {"cost_limit": 100000}
st = ch_before["state"]
st["last_input"] = 99990
e._chapter_save(ch_before, state=st)
start = len(calls())
e.plan("goal after the limit would be passed")
wait(e, lambda: not e.planning and not e._closing, 90)
ch_after = e.chapter()
assert ch_after["id"] != ch_before["id"] and e.store.get("chapters", ch_before["id"])["ended"], (ch_before["id"], ch_after["id"])
assert "input tokens" in e.store.get("chapters", ch_before["id"])["end_reason"], e.store.get("chapters", ch_before["id"])
early = new_calls(start, "goal after the limit")
# It goes into the new chapter's conversation (the read-back's), as a full request, not a delta.
assert len(early) == 1 and resumed(early[0]).startswith("r"), \
    [x["argv"] for x in calls()[start:]]
assert "## Routing rules" in early[0]["brief"] and "## A new goal" not in early[0]["brief"], early[0]["brief"][:300]
# Below the limit the same plan stays in the conversation.
st = ch_after["state"]
st["last_input"] = 10
e._chapter_save(ch_after, state=st)
start = len(calls())
e.plan("goal that fits")
wait(e, lambda: not e.planning)
fit = [x for x in new_calls(start, "goal that fits")]
assert e.chapter()["id"] == ch_after["id"] and len(fit) == 1, e.chapter()
e.cfg.data["auto_approve_plans"] = False

# The delta of the tried-and-dropped and findings lists: rows with an id that the last plan had not seen
# pass through; knowledge-file bullets (no id), "Older items" and "- and N more" lines are left out.
drop_text = "\n".join(["- #41 old row [failed] (brief: .aos/briefs/41.md)", "- #42 new row [failed] (brief: .aos/briefs/42.md)",
                       "- a knowledge bullet without an id", "Older items: x/knowledge, and older items in .aos/briefs"])
assert e._lines_since(drop_text, [41]) == "- #42 new row [failed] (brief: .aos/briefs/42.md)", e._lines_since(drop_text, [41])
find_text = "\n".join(["- #7.1 FINDING: seen", "- #9.2 FINDING: fresh", "- and 12 more in x/findings.md"])
assert e._lines_since(find_text, ["7.1"]) == "- #9.2 FINDING: fresh", e._lines_since(find_text, ["7.1"])
assert e._lines_since(find_text, []).count("\n") == 1          # the "and N more" line is never a delta

# 15. A large history: 300 reports (80 with an open finding), 60 failed items and a 20 KB training document.
# Each plan section stays within its plan_budgets limit; the first plan is under 30,000 characters and a
# continuation under 12,000.
for i in range(300):
    review = ("FINDING: a defect in src/a.py near line %d; fix it. " % i) if i < 80 else ""
    e.store.insert("work_items", title=f"Audit {i}", description="", task_type="r", files=[], status="reported", created=time.time(), updated=time.time(),
                   review=review + "Report text for the audit. " * 40, ended=time.time())
for i in range(60):
    e.store.insert("work_items", title=f"Failed item {i}", description="", task_type="t", files=[],
                   status="failed", review="The reviewer sent it back. " * 20, ended=time.time(), created=time.time(), updated=time.time())
training = e.policy.training_path()
os.makedirs(os.path.dirname(training), exist_ok=True)
with open(training, "w", encoding="utf-8", newline="\n") as f:
    f.write("# Big training\n\n## Rules\n" + "".join(f"- Rule {i}: keep the change small and say why.\n"
                                                     for i in range(900)))
goal = "Plan the big history"
# With records off, every report not yet in a plan is listed: no fold scan of the run decides which.
e.cfg.data["records"]["enabled"] = False
b = e.cfg["plan_budgets"]
parts = e._plan_parts(goal)
for name, text in parts.items():
    assert len(text) <= b[name], (name, len(text), b[name])
assert "cut at 6000 characters" in parts["training"] and "cut at 6000 characters" in parts["reports"], parts["reports"][-200:]
fresh = e._plan_body(goal)
assert len(fresh) < 30000, len(fresh)
snap = e._plan_snapshot()
e.create_item("new work after the snapshot", "Append to a.", "t", ["a.py"], pass_mark="a changed")
cparts = e._next_parts(snap)
for name, text in cparts.items():
    assert len(text) <= b[name], (name, len(text), b[name])
assert "new: #" in cparts["changes"], cparts["changes"][:300]
cont = providers.PLAN_NEXT.format(changes=cparts["changes"], dropped=cparts["dropped"],
                                  findings=cparts["findings"], index="INDEX.md", total=300,
                                  existing=cparts["existing"], goal=goal)
assert len(cont) < 12000, len(cont)
print(f"big history: fresh plan {len(fresh)} characters, continuation {len(cont)} characters")

print("OK")
sys.stdout.flush()
os._exit(0)
