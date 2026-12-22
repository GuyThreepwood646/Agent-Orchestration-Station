"""Quality questions on trial, for ui, bugfix and debugging items only.

The reviewer of such an item answers a short list of yes-or-no questions in the JSON verdict it already
returns, in one field, "quality". AOS stores the answers with the list's version on the item and does
nothing else with them: a "no" never sends work back, changes a verdict or makes a card, and a missing or
broken field is ignored. Implementers never see the list. The trial stops by itself after LIMIT reviewed
items of a type. Lists are kept short; left out: C1 (the review rules already
ask for the proof of each claim), C3 (what was not run: the open-points rule), ui 1 and 2 (the review rules
ask for each state and for cut-off or overlapping text), bugfix and debugging 1 and 2 (the review rules ask
for a test that fails without the fix, and for the other places with the same pattern).
Version 2 (A18): the limit rule (was C2) and the traced-cause rule (was C4) are review rules now, in
aos/policy.py, for every reviewer; F4, U5 and U6 had no signal and were dropped. Answers stored with
version 1 keep their ids and stay as they are."""
import json
import re

VERSION = 2                     # the list's version, stored with each answer: 1 had C2, C4, F4, U5 and U6
LIMIT = 50                      # reviewed items per task type before the trial stops
ANSWER_RE = re.compile(r"\s*(yes|no|run|n/a)\b", re.I)

LISTS = {
    "screen": [
        ("U3", "The layout follows a value or setting that changes while the screen is open, and goes back when it "
               "changes back. Name file:line."),
        ("U4", "Text contrast is at least 4.5 to 1 (3 to 1 for large text). Give the numbers."),
    ],
    "fix": [
        ("F3", "Where an earlier item tried to fix this fault, the report says why that fix did not work. n/a if none "
               "did."),
    ],
}
TYPE_LIST = {"ui": "screen", "bugfix": "fix", "debugging": "fix"}

INTRO = ("## Quality questions (trial)\n"
         "Each statement holds when the change is sound. Answer in the JSON field \"quality\", an object keyed by id, "
         "for example {\"U3\": \"yes\", \"U4\": \"no: Hud.cs:88\"}: yes = holds, no = fault, "
         "run = only a run can show it, n/a = does not apply. Give the place or reason. A no is only recorded: it does "
         "not send the work back or change the verdict.\n")


def active(store, task_type, enabled):
    """True when the list should go to this review: the trial is on, the type has a list, and it is not over."""
    if not enabled or task_type not in TYPE_LIST:
        return False
    return int(store.kv_get(f"quality_trial:{task_type}", "0") or 0) < LIMIT


def brief(task_type):
    """The text added to the reviewer's item part: the questions of the type's list, one per line."""
    lines = [f"- {cid}: {q}" for cid, q in LISTS[TYPE_LIST[task_type]]]
    return INTRO + "\n".join(lines) + "\n\n"


def answers(raw, task_type):
    """{id: answer text} for the questions the reviewer answered with yes, no, run or n/a; None if none did."""
    if task_type not in TYPE_LIST or not isinstance(raw, dict):
        return None
    out = {}
    for cid, _ in LISTS[TYPE_LIST[task_type]]:
        text = raw.get(cid)
        if isinstance(text, str) and ANSWER_RE.match(text):
            out[cid] = text.strip()[:200]
    return out or None


def record(store, item_id, task_type, data):
    """Store the answers on the item and count the review toward the trial. Never changes the item's status."""
    if not isinstance(data, dict) or data.get("verdict") not in ("accept", "send_back"):
        return
    key = f"quality_trial:{task_type}"
    store.kv_set(key, str(int(store.kv_get(key, "0") or 0) + 1))
    found = answers(data.get("quality"), task_type)
    if found:
        store.update("work_items", item_id, quality=json.dumps({"v": VERSION, "answers": found}))
