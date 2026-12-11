"""Prompt size and prompt caching: the repository overview, the review diff cap, the turn cap, the
consult and chat model, briefs that start with the same static text, plans that start fresh and
resume only to continue a question round, and a chat that resumes its conversation. Fake agents only."""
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

# 4. Consults and chat have their own model entry, Sonnet by default, merged into saved configs.
if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(os.path.join(repo, ".aos"))
json.dump({"orchestrator": {"provider": "claude", "model": "claude-opus-5-5"}},
          open(os.path.join(repo, ".aos", "config.json"), "w"))
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
cfg = Config(repo)
assert cfg["consult"]["provider"] == "claude" and cfg["consult"]["model"] == "claude-sonnet-5-5", cfg["consult"]
assert cfg["consult"]["max_turns"] > 0 and not cfg["consult"]["same_as_orchestrator"]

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
c["orchestrator"] = {"provider": "rec", "model": "orch"}
c["consult"] = {"same_as_orchestrator": False, "provider": "rec", "model": "chat", "max_turns": 7}
c["batch"]["auto"] = False
c["autonomy"]["retry_failures"] = False          # a failed item stays failed, so no implementer runs meanwhile
c["auto_approve_plans"] = False
c["routing_log"] = ""
e.cfg.update(c)
assert e.consult_cfg() == {"provider": "rec", "model": "chat", "effort": None, "max_turns": 7}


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

# 6. A plan lists only work still in flight, and a new goal starts a fresh conversation.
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
assert q and q["questions"] == ["A or B?"] and q["seen"]["max_id"] >= i2, q
n_ask = [i + 1 for i, x in enumerate(calls()) if x["brief"] == pb][0]     # call numbers count from 1
assert q["conv"] == f"p{n_ask}", (q["conv"], n_ask)
print(f"plan brief on the test repo: {len(pb)} chars")

# 7. Answering its questions resumes that conversation with only the answers and what changed, even
# when a new goal was planned (in a conversation of its own) while the questions were open.
e.plan("an unrelated goal planned meanwhile")
wait(e, lambda: not e.planning)
assert e.orchestrator_questions()["conv"] == f"p{n_ask}"
start = len(calls())
e.answer_orchestrator("B, please.")
wait(e, lambda: not e.planning)
follow = new_calls(start, "## Your questions are answered")
assert len(follow) == 1, follow
argv, fb = follow[0]["argv"], follow[0]["brief"]
assert argv[argv.index("--resume") + 1] == f"p{n_ask}", argv
assert "## Your questions are answered" in fb and "B, please." in fb and "A or B?" in fb, fb
assert "ask first: split the work" in fb and "unrelated goal" not in fb, fb      # the goal it continues
assert "## Routing rules" not in fb and "## Your role" not in fb and len(fb) < 1500, len(fb)
assert "new: #" in fb and "first part" in fb, fb                      # the item the first plan made
assert not PLACEHOLDER.search(fb)
assert len(fb) < len(pb) / 3, (len(fb), len(pb))

# A new goal after that starts fresh again, with the whole brief.
start = len(calls())
e.plan("another goal")
wait(e, lambda: not e.planning)
again = new_calls(start)[0]
assert "--resume" not in again["argv"] and "## Routing rules" in again["brief"], again["argv"]

# 8. The chat runs on its own model with a turn cap, resumes its conversation with only what changed,
# and starts fresh after "New conversation".
start = len(calls())
e.talk("What is going on?")
wait(e, lambda: not e.talking)
t1 = new_calls(start, "chat")
assert len(t1) == 1 and "--resume" not in t1[0]["argv"], t1[0]["argv"]
assert t1[0]["argv"][t1[0]["argv"].index("--max-turns") + 1] == "7", t1[0]["argv"]
chat_sess = e.store.query("SELECT model FROM sessions WHERE reason='chat with you' ORDER BY id DESC LIMIT 1")[0]
assert chat_sess["model"] == "chat", chat_sess
b1 = t1[0]["brief"]
assert "### Work items (newest first)" in b1 and "You cannot change anything yourself" in b1 and not PLACEHOLDER.search(b1)
assert b1.index("Reply with ONLY a JSON object") < b1.index("## Now (") < b1.index("## Their latest message")
assert '{"type": "pause"}' in b1 and "{{" not in b1, "the action examples must read as single-brace JSON"
e.create_item("brand new item", "", "t", ["d.py"], status="proposed")
start = len(calls())
e.talk("And now?")
wait(e, lambda: not e.talking)
t2 = new_calls(start, "chat")[0]
n1 = int(re.search(r"Reply (\d+)", e._orch_chat()[-3]["text"]).group(1))
assert t2["argv"][t2["argv"].index("--resume") + 1] == f"t{n1}", (t2["argv"], n1)
b2 = t2["brief"]
assert "## What changed since their last message" in b2 and "brand new item" in b2 and "And now?" in b2, b2
assert "You cannot change anything yourself" not in b2 and "change module c" not in b2, b2   # unchanged items stay out
assert len(b2) < len(b1), (len(b2), len(b1))
assert not PLACEHOLDER.search(b2)
assert e._orch_chat()[-1]["text"].startswith("Reply"), e._orch_chat()[-1]
e.reset_orchestrator()
start = len(calls())
e.talk("Fresh start?")
wait(e, lambda: not e.talking)
t3 = new_calls(start, "chat")[0]
assert "--resume" not in t3["argv"] and "### Work items (newest first)" in t3["brief"], t3["argv"]

# A changed chat model starts fresh too (the saved conversation is kept per provider and model).
e.cfg.data["consult"]["model"] = "chat2"
start = len(calls())
e.talk("Other model?")
wait(e, lambda: not e.talking)
t4 = new_calls(start, "chat")[0]
assert "--resume" not in t4["argv"]
n3 = int(re.search(r"Reply (\d+)", e._orch_chat()[-3]["text"]).group(1))          # the "Fresh start?" reply
n4 = int(re.search(r"Reply (\d+)", e._orch_chat()[-1]["text"]).group(1))

# Back on the first model, the chat resumes its own conversation and is told what was said meanwhile,
# the other model's replies included.
e.cfg.data["consult"]["model"] = "chat"
start = len(calls())
e.talk("Back again?")
wait(e, lambda: not e.talking)
t5 = new_calls(start, "chat")
assert len(t5) == 1 and t5[0]["argv"][t5[0]["argv"].index("--resume") + 1] == f"t{n3}", t5[0]["argv"]
b5 = t5[0]["brief"]
assert "Other model?" in b5 and f"Reply {n4}." in b5 and f"Reply {n3}." not in b5, b5

# A resumed answer that stops at the turn cap is not asked again fresh: one call, and the reply says so.
start = len(calls())
e.talk("cap me if you can")
wait(e, lambda: not e.talking)
capped = new_calls(start, "chat")
assert len(capped) == 1 and "--resume" in capped[0]["argv"], [x["argv"] for x in capped]
assert "cap of 7 turns" in e._orch_chat()[-1]["text"], e._orch_chat()[-1]

# A saved conversation the CLI no longer has is asked again once, fresh.
e.store.kv_set("orch_conv:talk:rec:chat", json.dumps({"conv": "gone", "seen": {}, "tag": "x"}))
start = len(calls())
e.talk("Still there?")
wait(e, lambda: not e.talking)
lost = new_calls(start, "chat")
assert len(lost) == 2 and "gone" in lost[0]["argv"] and "--resume" not in lost[1]["argv"], [x["argv"] for x in lost]
assert e._orch_chat()[-1]["text"].startswith("Reply"), e._orch_chat()[-1]

# 9. Consults run on the consult model with the static text first.
e.cfg.data["consult"]["model"] = "chat"
item = e.store.get("work_items", i2)
start = len(calls())
e._consult_run(i2, "question", "Should it return 1 or 2?", item)
cb = new_calls(start, "## Situation")[0]
assert cb["argv"][cb["argv"].index("--max-turns") + 1] == "7" and not PLACEHOLDER.search(cb["brief"])
assert cb["brief"].index("## Your options") < cb["brief"].index("## Situation") < cb["brief"].index("## Work item #")
consult_sess = e.store.query("SELECT model FROM sessions WHERE reason LIKE 'consult on%' ORDER BY id DESC LIMIT 1")[0]
assert consult_sess["model"] == "chat", consult_sess

print("OK")
sys.stdout.flush()
os._exit(0)
