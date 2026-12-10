"""Stand-in optimization analyst: checks the brief points at the data and the skill, then suggests one
applicable change, one it cannot apply, and one for a task type that does not exist."""
import json
import re
import sys

brief = sys.stdin.read()
m = re.search(r"Read (\S+data\.json)", brief)
data = json.load(open(m.group(1), encoding="utf-8")) if m else {}
ok = bool(data.get("settings", {}).get("task_types")) and "model-optimizer" in brief and "optimization analyst" in brief
print(json.dumps({
    "summary": f"Data read: {ok}. t merges often on cheap.",
    "inferences": ["t: 1 item, n=1."],
    "suggestions": [
        {"title": "Start t on mid", "target": "task_type", "task_type": "t", "change": {"default_tier": "mid"},
         "why": "test", "expected": "fewer retries", "confidence": "low", "sample": 1},
        {"title": "Put the reviewer on m-top", "target": "review", "change": {"provider": "fake-opt", "model": "m-top"},
         "why": "test", "confidence": "low", "sample": 1},
        {"title": "Use a model for nope", "target": "task_type", "task_type": "nope", "tier": "cheap",
         "change": {"provider": "fake-opt", "model": "x"}},
    ],
    "data_gaps": ["more items"]}))
