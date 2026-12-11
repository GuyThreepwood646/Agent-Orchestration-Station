"""A question already answered does not come back to the user: answers given on any attempt go on to
every later one, a repeat goes to the orchestrator with those answers first, and a GPU or a local
service (ComfyUI) is a grant on the item that the coordinator acts on, not a question."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import engine as eng_mod, guard  # noqa: E402
from aos.engine import Engine, _answers, _strip_answers, _answers_block, _needs  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "repeat-questions")
PY = sys.executable


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
sh(repo, "git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
sh(repo, "git", "add", "-A")
sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

SECTION = ("\n\n## Your question and the answer\nYou asked: {q}\n{by} answered: {a}\nContinue the work "
           "with that answer. Your earlier work is already in the worktree.")

# 1. Answers are read from both forms, stripped, and rebuilt in one list that reads back the same.
d = "Make sounds." + SECTION.format(q="How?\n(a) model (b) code", by="The user", a="A") \
    + "\n\n## Previous attempt (#1, failed)\nnothing" + SECTION.format(q="GPU?", by="The orchestrator", a="Use 1")
got = _answers(d)
assert got == [("How?\n(a) model (b) code", "user", "A"), ("GPU?", "orchestrator", "Use 1")], got
base = _strip_answers(d)
assert "answered" not in base and "## Previous attempt" in base, base
again = "Make sounds." + _answers_block(got) + "\n\n## Previous attempt (#2, x)\ny"
assert _answers(again) == got, _answers(again)
assert _strip_answers(again) == "Make sounds.\n\n## Previous attempt (#2, x)\ny", _strip_answers(again)

# 2. NEEDS lines and refused local calls become a grant request; only addresses on this PC count.
w = _needs("Did nothing.\nNEEDS_GPU: 8\nNEEDS_SERVICE: http://localhost:8188/prompt and https://example.com",
           [{"detail": json.dumps({"command": "curl -s http://127.0.0.1:8188/system_stats"})}])
assert w == {"gpu_gb": 8.0, "services": ["http://127.0.0.1:8188"]}, w
assert _needs("QUESTION: which?") == {"gpu_gb": 0.0, "services": []}

# 3. The guard lets a granted session call its local services, and nothing else.
deny = [r"(curl|wget|invoke-webrequest|iwr|invoke-restmethod|irm)\b"]
s = {"role": "implementer", "worktree": repo, "deny": deny, "allow_urls": ["http://127.0.0.1:8188"]}
assert guard.check_command(s, "curl -s http://localhost:8188/system_stats") == ""
assert guard.check_command(s, "curl -s -X POST http://127.0.0.1:8188/prompt -d @wf.json | jq .") == ""
assert guard.check_command(s, "curl https://example.com/x")
assert guard.check_command(s, "curl http://127.0.0.1:8188/a http://127.0.0.1:9999/b")
assert guard.check_command(s, "curl http://127.0.0.1:81880/x")
no = dict(s, allow_urls=[])
assert "NEEDS_SERVICE" in guard.check_command(no, "curl http://127.0.0.1:8188/system_stats")
assert "NEEDS_SERVICE" not in guard.check_command(no, "curl https://example.com")

e = Engine(repo)
e.set_paused(True)
c = e.cfg.data
f = {"provider": "fake", "model": "m"}
c["providers"]["fake"] = {"kind": "agent", "cmd": [PY, "-c", "pass"], "prompt_via": "stdin", "local": False,
                          "max_concurrent": 10}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {"cheap": f, "mid": f, "top": f}}}
c["orchestrator"] = {"provider": "fake", "model": "m"}
# consults and chat run on the orchestrator (the fake)
c["review"]["enabled"] = False
c["routing_log"] = ""
e.cfg.update(c)

# 4. An answer given on a middle attempt reaches every later attempt (it used to be lost).
root = e.create_item("sfx", "Make sounds." + SECTION.format(q="How?", by="The user", a="A"), "t", ["s.py"])
mid = e._next_attempt(e.store.get("work_items", root), "it changed nothing", "Nothing changed.", None)
e.store.update("work_items", mid, status="needs_input", review="Model installed?")
e.answer_item(e.store.get("work_items", mid), "I added MOSS to ComfyUI")
e.store.update("work_items", mid, status="needs_input", review="Reserve a GPU?")
e.answer_item(e.store.get("work_items", mid), "1")
last = e._next_attempt(e.store.get("work_items", mid), "it changed nothing", "Nothing again.", None)
desc = e.store.get("work_items", last)["description"]
asked = [q for q, _, _ in _answers(desc)]
assert asked == ["How?", "Model installed?", "Reserve a GPU?"], (asked, desc)
assert desc.count("## Previous attempt") == 1 and "Nothing again." in desc, desc
assert "Continue the work with that answer" not in desc, desc

# 5. Once questions were answered, a new one goes to the orchestrator even past consults_per_item.
ran = []
e._consult_run = lambda iid, sit, det, rt: ran.append(iid)
for _ in range(2):
    e.store.insert("consults", ts=0, root_id=root, item_id=root, situation="question", action="ask_user")
e._consult(e.store.get("work_items", last), "question", "Reserve a GPU?")
assert ran == [last], ran
fresh = e.create_item("other", "", "t", ["o.py"])
for _ in range(2):
    e.store.insert("consults", ts=0, root_id=fresh, item_id=fresh, situation="question", action="ask_user")
e._consult(e.store.get("work_items", fresh), "question", "Which?")
assert ran == [last], "a new question with no earlier answers still keeps the limit"
e.consulting.clear()

# 6. The orchestrator can grant a GPU and a local service; it is kept on the first attempt for all.
e.store.update("work_items", last, status="needs_input", review="Needs a GPU",
               wants=json.dumps({"gpu_gb": 8, "services": ["http://127.0.0.1:8188"]}))
assert any(n["kind"] == "command_blocked" and n["item"] == last for n in e.needs_you())
e._apply_consult(e.store.get("work_items", last), "question", "", "grant", "the user chose 1",
                 {"gpu_gb": 8, "services": ["http://localhost:8188", "https://example.com"], "answer": "Use MOSS."})
assert e._grants(e.store.get("work_items", last)) == {"gpu_gb": 8.0, "services": ["http://127.0.0.1:8188"]}
assert json.loads(e.store.get("work_items", root)["grants"])["gpu_gb"] == 8
it = e.store.get("work_items", last)
assert it["status"] == "queued" and it["wants"] == "{}" and "Use MOSS." in it["description"], it

# 7. The brief says the GPU and the services are this item's; the guard file allows the calls.
brief = e._implementer_brief(it, "b", "m", "cheap", "r", 0, {"cpu": 1, "ram": 1, "vram": 8}, c["providers"]["fake"])
assert "GPU 0 (8 GB) is reserved for this item" in brief and "http://127.0.0.1:8188" in brief, brief
assert "Start no GPU job" not in brief
e._guard_session(999, "implementer", repo, "card", allow_urls=e._grants(it)["services"])
sess = json.load(open(os.path.join(e.guard_dir, "s999.json"), encoding="utf-8"))
assert guard.check_command(sess, "curl http://127.0.0.1:8188/prompt") == ""

# 8. A granted GPU is reserved as a whole GPU, never moved to system RAM.
snap = {"cpu_count": 16, "cpu_pct": 0, "ram_total_gb": 64, "ram_avail_gb": 60, "gpus": [
    {"index": 0, "vram_total_gb": 12, "vram_used_gb": 10}]}
e.hw.snapshot = lambda: snap
ok, gpu, why = e.fits({"cpu": 1, "ram": 1, "vram": 8}, offload=False)
assert not ok and gpu is None, (ok, gpu, why)
assert e.fits({"cpu": 1, "ram": 1, "vram": 8})[0]                      # a local model may still offload

# 8b. A granted GPU is used through a local service (ComfyUI) whose loaded models fill the card: that use
#     is the item's own, so only other AOS reservations count, and a grant bigger than every card fits the
#     largest one instead of waiting forever.
snap["gpus"] = [{"index": 0, "vram_total_gb": 10, "vram_used_gb": 3.8},
                {"index": 1, "vram_total_gb": 12, "vram_used_gb": 7.9}]
ok, gpu, why = e.fits({"cpu": 1, "ram": 1, "vram": 10}, offload=False, granted=True)
assert ok and gpu == 1, (ok, gpu, why)                                   # most free by reservations
need = {"cpu": 1, "ram": 1, "vram": 12}
ok, gpu, why = e.fits(need, offload=False, granted=True)
assert ok and gpu == 1 and need["vram"] == 12 - e.cfg["limits"]["vram_headroom_gb"], (ok, gpu, why, need)
need = {"cpu": 1, "ram": 1, "vram": 16}
ok, gpu, why = e.fits(need, offload=False, granted=True)
assert ok and gpu == 1 and need["vram"] == 12 - e.cfg["limits"]["vram_headroom_gb"], (ok, gpu, why, need)
assert not e.fits({"cpu": 1, "ram": 1, "vram": 10}, offload=False)[0]  # without a grant, measured use counts
snap["gpus"] = [{"index": 0, "vram_total_gb": 12, "vram_used_gb": 10}]

# 9. You can grant it too, with the button or by answering yes.
y = e.create_item("other sfx", "", "t", ["y.py"])
e.store.update("work_items", y, status="needs_input", review="Needs a GPU", wants=json.dumps({"gpu_gb": 4}))
e.item_action(y, "allow_commands")
assert e._grants(e.store.get("work_items", y))["gpu_gb"] == 4
z = e.create_item("third sfx", "", "t", ["z.py"])
e.store.update("work_items", z, status="needs_input", review="Needs ComfyUI",
               wants=json.dumps({"services": ["http://127.0.0.1:8188"]}))
e.answer_item(e.store.get("work_items", z), "yes")
assert e._grants(e.store.get("work_items", z))["services"] == ["http://127.0.0.1:8188"]

e.shutdown() if hasattr(e, "shutdown") else None
print("repeat questions: ok")
