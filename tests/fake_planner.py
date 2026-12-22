"""Stand-in for the claude CLI in planning turns (test_planner.py puts it on PATH as claude.cmd). Records each call
(argv, prompt, cwd, a few variables) as call-<n>.json in AOS_TEST_CALLS and does what the file mode.txt there says:
  ok       a readable reply with a question; it settles the draft's Summary
  finish   writes the documents of good.json over the drafts
  broken   a reply whose block cannot be read
  lost     a resumed conversation is not found; a fresh one answers
  limit    the usage limit is reached, for good
  slow     says something, then takes a minute
  crash    ends with an error
Any call outside a planner's folder answers with an empty plan."""
import json
import os
import re
import sys
import time

calls = os.environ["AOS_TEST_CALLS"]
if sys.argv[1:3] == ["auth", "status"] or "--version" in sys.argv:       # not a turn, and nothing comes on stdin
    sys.exit(0)
prompt = sys.stdin.buffer.read().decode("utf-8")
n = len([f for f in os.listdir(calls) if f.startswith("call-")]) + 1
with open(os.path.join(calls, f"call-{n}.json"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "prompt": prompt, "cwd": os.getcwd(),
               "env": {k: os.environ.get(k) for k in ("TEMP", "TMP", "CLAUDE_CODE_DISABLE_AUTO_MEMORY")}}, f)
resume = sys.argv[sys.argv.index("--resume") + 1] if "--resume" in sys.argv else ""
mode = open(os.path.join(calls, "mode.txt")).read().strip()


def out(**event):
    print(json.dumps(event), flush=True)


def end(text, **more):
    # Like the real CLI, the cost is the whole conversation's so far: 0.10 a turn.
    turns = len([f for f in os.listdir(calls) if f.startswith("done-" + conv)]) + 1
    open(os.path.join(calls, f"done-{conv}-{turns}"), "w").close()
    out(type="result", subtype="success", result=text, session_id=conv, total_cost_usd=round(0.1 * turns, 2),
        usage={"input_tokens": 10, "cache_read_input_tokens": 20000, "output_tokens": 50}, **more)


conv = resume or f"conv{n}"
if not os.getcwd().replace("\\", "/").lower().endswith("/.aos/plan"):
    end('{"work_items": [], "notes": "nothing to do"}')
    sys.exit(0)
if mode == "lost" and resume:
    print(f"No conversation found with session ID: {resume}")
    sys.exit(1)
if mode == "limit":
    end("You have hit your limit", is_error=True, terminal_reason="api_error", api_error_status=429)
    sys.exit(1)
if mode == "crash":
    print("something broke")
    sys.exit(3)
if mode == "slow":
    out(type="assistant", message={"content": [{"type": "text", "text": "Thinking aloud"}]})
    time.sleep(60)
if mode == "finish":
    for rel, text in json.load(open(os.path.join(calls, "good.json"), encoding="utf-8")).items():
        with open(rel, "w", encoding="utf-8") as f:
            f.write(text)
else:
    draft = open("docs/planning/product.md", encoding="utf-8").read()
    with open("docs/planning/product.md", "w", encoding="utf-8") as f:
        f.write(re.sub(r"(## Summary\n)<!-- open -->\n<!--.*?-->", r"\1A dinner planner.", draft))
tail = {"ask": {"question": "Where are weeks kept?", "options": ["Browser", "Server"], "recommend": 0, "why": "simple"},
        "decided": [{"topic": "storage", "text": f"Kept in the browser, call {n}", "by": "assumed"}],
        "matters": [{"kind": "risk", "text": "Clearing the browser loses it", "due": "E2", "blocking": False}], "done": False}
end("Good start.\n\n```aos\n" + ("{not json" if mode == "broken" else json.dumps(tail)) + "\n```")
