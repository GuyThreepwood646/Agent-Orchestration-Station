"""Why queued items wait is kept in item_waits, one row per change of the reason's code (A4). Each plan call
writes one size line beside its saved prompt, whose parts add up to the prompt's length, and the planner's
tool calls are read from its stream (A7). No agents run: the planner is a stand-in script that prints a fixed plan.
Run: python tests/test_waits_and_plan_sizes.py   (or python -m pytest tests/test_waits_and_plan_sizes.py -q)"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "waits-plan-sizes")
PY = sys.executable

from aos import logview  # noqa: E402
from aos.engine import Engine, plan_size_table, plan_stream_sizes  # noqa: E402


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
open(os.path.join(repo, "a.py"), "w").write("# a\n")
subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], cwd=repo, check=True)

PLAN_FILE = os.path.join(WORK, "plan.json")
FAKE_PLANNER = os.path.join(WORK, "fake_planner.py")
open(PLAN_FILE, "w", encoding="utf-8").write(json.dumps({"work_items": []}))
open(FAKE_PLANNER, "w").write(f"""import sys
sys.stdin.read()
print(open({PLAN_FILE!r}, encoding="utf-8").read())
""")

e = Engine(repo)
e.set_paused(True)
e.stop()                     # no scheduler thread: each test drives the steps itself
time.sleep(0.5)
if not e.cfg.trusted:
    e.trust(e.cfg.trust_info["sha"])
c = e.cfg.data
c["providers"]["fake"] = {"kind": "agent", "cmd": [PY, FAKE_PLANNER], "plan_cmd": [PY, FAKE_PLANNER],
                          "prompt_via": "stdin", "local": False, "max_concurrent": 99}
for tt in c["task_types"].values():
    tt["tiers"] = {t: {"provider": "fake", "model": "m"} for t in ("cheap", "mid", "top")}
c["task_types"]["feature"]["max_running"] = 1
c["orchestrator"] = {"provider": "fake", "model": "m"}
c["auto_approve_plans"] = True
c["base_branch"] = "main"
e.cfg.update(c)
e.auth_blocked = lambda pname: ""
e._service_up = lambda url: True
e.tools.exe = lambda name: "unity.exe"


def test_waits_are_recorded_by_code_and_only_when_the_code_changes():
    running = e.create_item("Running feature", task_type="feature", files=["r.py"])
    e.store.update("work_items", running, status="running")
    gone = e.create_item("Cancelled dependency", task_type="feature", files=["g.py"], status="cancelled")
    dep = e.create_item("Waits for the cancelled one", task_type="feature", files=["d.py"], depends_on=[gone])
    mr = e.create_item("Waits for the running one", task_type="feature", files=["m.py"])
    ghost = e.create_item("Unknown type", task_type="feature", files=["u.py"])
    e.store.update("work_items", ghost, task_type="ghost")
    e.paused = False
    try:
        e.schedule()
        rows = e.store.query("SELECT item_id, reason_code FROM item_waits ORDER BY id")
        got = {r["item_id"]: r["reason_code"] for r in rows}
        assert got == {dep: "dependency", mr: "max_running", ghost: "other"}, rows
        assert "was cancelled" in e.store.get("work_items", dep)["notes"], e.store.get("work_items", dep)["notes"]
        n = len(rows)
        e.schedule()
        e.schedule()
        assert len(e.store.query("SELECT id FROM item_waits")) == n, "a row was written while the reason stayed"
    finally:
        e.paused = True


def test_a_plan_call_writes_one_size_line_that_adds_up_to_its_prompt():
    goal = "Add the size log"
    e._plan(goal)
    s = e.store.query("SELECT * FROM sessions WHERE role='orchestrator' ORDER BY id DESC LIMIT 1")[0]
    prompt = logview.read_prompt(s["log_path"])
    assert prompt, "the plan's prompt was not saved"
    with open(s["log_path"][:-4] + ".plansizes.jsonl", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["prompt_chars"] == len(prompt), (row["prompt_chars"], len(prompt))
    assert sum(row["parts"].values()) == len(prompt), row["parts"]
    assert row["parts"]["goal"] == len(goal) and row["parts"]["rest"] > 0, row["parts"]
    assert row["tools"] == [], row["tools"]          # the stand-in prints no stream
    table = plan_size_table(e.logs)
    assert table["calls"] == 1 and table["prompt_chars"] == len(prompt), table


def test_stream_sizes_name_each_tool_call_and_read_the_first_usage():
    lines = [
        {"type": "assistant", "message": {"usage": {"input_tokens": 3, "cache_creation_input_tokens": 500,
                                                    "cache_read_input_tokens": 0, "output_tokens": 9},
                                          "content": [{"type": "tool_use", "id": "t1", "name": "Read"}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "abcdef"}]}},
        {"type": "assistant", "message": {"usage": {"input_tokens": 1, "cache_creation_input_tokens": 7},
                                          "content": [{"type": "text", "text": "x"}]}},
    ]
    s = plan_stream_sizes("\n".join(json.dumps(x) for x in lines))
    assert s["tools"] == [{"tool": "Read", "result_chars": 6}], s
    assert s["first_request"]["cache_creation_input_tokens"] == 500, s


def test_an_odd_stream_does_not_break_the_plan_call():
    # A usage value that is not a number must not stop the plan: the size line is skipped and logged.
    odd = json.dumps({"type": "assistant", "message": {"usage": {"input_tokens": "x"}, "content": []}})
    log = os.path.join(e.logs, "orchestrator-odd.log")
    measure = {"first": {"prompt": 10, "goal": 4}, "sid": 1, "log": log, "out": odd}
    e._plan_size_line(measure)                    # must return, not raise
    msgs = [r["message"] for r in e.store.query("SELECT message FROM events WHERE kind='engine'")]
    assert any("the plan's size line was not written" in m for m in msgs), msgs
    assert not os.path.exists(log[:-4] + ".plansizes.jsonl")
    skip = os.path.join(WORK, "skip")
    os.makedirs(skip, exist_ok=True)
    with open(os.path.join(skip, "x.plansizes.jsonl"), "w", encoding="utf-8") as f:
        f.write("not json\n" + json.dumps({"prompt_chars": 5, "parts": {"goal": 5, "rest": 0}, "tools": [],
                                          "first_request": {}}) + "\n")
    assert plan_size_table(skip)["calls"] == 1


if __name__ == "__main__":
    import traceback
    failed = 0
    for name, fn in [(k, v) for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]:
        try:
            fn()
            print("PASS", name)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    print(f"{failed} failed" if failed else "all passed")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1 if failed else 0)
