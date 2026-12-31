"""The owner's verdicts on art, kept so later art briefs can learn from them.

One file, <repo>/.aos/verdicts.json: every verdict from the 3D review tab (approve, fix, rethink) and every art
item the owner sent back, with its note, its picture paths, the task type, the asset kinds and the look version.
section() is the part of a brief: the verdicts of the item's own kind only, under the current look first, then the
newest, under LIMIT characters."""
import json
import os
import re
import threading
import time

from . import geom

ART_2D = "art-2d"                        # the kind of a picture that is none of the 3D kinds
COUNT = 4
LIMIT = 1500                             # characters of the whole brief section
MAX_NOTE = 4000
MAX_PICTURES = 4
HEADER = ("## Owner's past verdicts (the newer verdict wins)\nRepeat what was APPROVED; do not repeat what was "
          "REJECTED. Open the pictures yourself.")
# The words of a title or asset name that give its kind when nothing states it.
WORDS = {kind: re.compile(rf"(?<![a-z])(?:{words})(?![a-z])") for kind, words in {
    "character": r"characters?|npcs?|creatures?|avatars?|player model",
    "hands": r"hands|arms|gloves?|first[- ]person hand",
    "item": r"held items?|weapons?|tools?",
    "building": r"buildings?|houses?|sheds?|cabins?|huts?|towers?|barns?",
    "vehicle": r"vehicles?|cars?|trucks?|carts?|boats?|tractors?",
    "plant": r"plants?|trees?|bush(?:es)?|flowers?|shrubs?",
    "prop": r"props?|crates?|barrels?|signs?|rocks?|fences?|benche?s?",
}.items()}
KIND_LINE = re.compile(r"^\W*KIND[ \t]+(.+?):[ \t]*([a-z]+)", re.M | re.I)        # in a report
_STATED = re.compile(r"^[ \t]*kind:[ \t]*`?([a-z0-9-]+)", re.M | re.I)            # in an item's description
_LOCK = threading.Lock()                 # one server process writes the file


def stated(description):
    """The kinds the "kind:" lines of an item's description name."""
    return sorted({k.lower() for k in _STATED.findall(description or "")
                   if k.lower() in geom.THRESHOLDS or k.lower() == ART_2D})


def guessed(text):
    text = str(text or "").lower()
    return sorted(k for k, rx in WORDS.items() if rx.search(text))


def _path(repo):
    return os.path.join(repo, ".aos", "verdicts.json")


def _load(repo):
    try:
        with open(_path(repo), encoding="utf-8") as f:
            return json.load(f)["verdicts"]
    except FileNotFoundError:
        return []
    except (ValueError, KeyError, TypeError):
        # Never start over on top of it: the verdicts in it are the owner's.
        raise ValueError("cannot read .aos/verdicts.json: repair or move it first")


def record(repo, key, word, note, pictures, task_type, kinds, look, subject):
    """Keep one verdict. The same key (one version of a model, one attempt) replaces its earlier one."""
    got = {"key": key, "word": word, "note": str(note or "").strip()[:MAX_NOTE], "pictures": pictures[:MAX_PICTURES],
           "task_type": task_type, "kinds": sorted(kinds), "look": look, "subject": str(subject or ""),
           "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with _LOCK:
        rows = [r for r in _load(repo) if r["key"] != key] + [got]
        os.makedirs(os.path.dirname(_path(repo)), exist_ok=True)
        tmp = _path(repo) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"verdicts": rows}, f, indent=1)
        os.replace(tmp, _path(repo))


def relevant(repo, task_type, kinds, look):
    """The COUNT verdicts for an item: those sharing a kind with it, never another kind's. An item of unknown kind
    gets those of unknown kind of its own task type. Under the current look first, then the newest."""
    with _LOCK:
        rows = _load(repo)
    rows = [r for r in reversed(rows)                       # newest first: the file is in the order written
            if (set(kinds) & set(r["kinds"]) if kinds else not r["kinds"] and r["task_type"] == task_type)]
    rows.sort(key=lambda r: r["look"] != look)              # stable
    return rows[:COUNT]


def _one_line(text):
    return " ".join(str(text or "").split())


def _cut(text, size):
    return text if len(text) <= size else text[:max(size - 3, 0)].rstrip() + "..."


def _parts(r, pictures):
    word = "APPROVED" if r["word"] == "approve" else f"REJECTED ({r['word']})"
    look = f", look v{r['look']}" if r["look"] is not None else ""
    head = f"- {word} {r['at'][:10]}{look}, {_cut(_one_line(r['subject']), 40)}: "
    tail = f" [{r['pictures'][0]}]" if pictures and r["pictures"] else ""
    return head, _one_line(r["note"]) or "(no note)", tail


def section(rows):
    """The brief section for these verdicts, at most LIMIT characters; "" for none. Long notes are cut to an equal
    share; when the pictures' paths leave no room for words, the least relevant entry goes, then the path."""
    rows, pictures = list(rows), True
    while rows:
        parts = [_parts(r, pictures) for r in rows]
        room = LIMIT - len(HEADER) - sum(len(h) + len(t) + 1 for h, _, t in parts)
        if room >= sum(min(len(n), 80) for _, n, _ in parts):
            sizes, left = {}, len(parts)
            for i in sorted(range(len(parts)), key=lambda i: len(parts[i][1])):
                sizes[i] = min(len(parts[i][1]), room // left)
                room, left = room - sizes[i], left - 1
            return "\n".join([HEADER] + [h + _cut(n, sizes[i]) + t for i, (h, n, t) in enumerate(parts)])
        if len(rows) > 1:
            rows.pop()
        elif pictures:
            pictures = False
        else:
            break
    return ""
