"""What the owner rejected or praised in how a game plays, moves or feels, kept in the owner's own words.

One file, <repo>/.aos/judgements.json. Rows come from chat messages (aos/feedback.py): the quote is always an exact
piece of the owner's message. section() is the part of a build or review brief: only the judgements whose words match
the item. plan_section() is the planner's list of all of them. The owner deletes entries in Settings. Standard
library only."""
import json
import os
import re
import threading
import time
import uuid

VERDICTS = ("rejected", "praised")
GAME_PACKS = ("game-unity", "game-3d")
# The task types that build or judge how a game plays.
TYPES = ("feature", "bugfix", "design", "balance", "ui", "audio", "art-2d", "asset-3d", "vgac", "playtest",
         "visual-check", "feature-review", "unity-scene")
MAX_QUOTE, MAX_CONTEXT, MAX_SUBJECT = 1000, 300, 60
MAX_PER_MESSAGE = 10
ROWS, LIMIT = 6, 1500                    # a brief
PLAN_ROWS, PLAN_LIMIT = 10, 2000         # the plan brief
HEADER = ("## Owner's judgements (their words, newest first)\nREJECTED: do not bring it back unless the item says "
          "so. PRAISED: keep it as it is unless the item says to change it.")
PLAN_HEADER = ("## Owner's judgements (their words, newest first)\nDo not plan a REJECTED idea again, or a change to "
               "something PRAISED, unless the goal asks for it.")
# Words too common to say what area a judgement is about.
_COMMON = frozenset("""the and for but not too very much more less than then that this these those with without from
into onto over under after before when while what which who how why are was were been being has have had does did
done can could should would will just only also really quite bit lot now still again back out off its it's you your
they them their there here feel feels feeling felt look looks like likes love loved hate hated good great bad nice
better worse best worst way thing things make makes made get gets got one two all any some game play plays playing
player want wants need needs keep new old add fix use using change right wrong same don't isn't doesn't""".split())
_LOCK = threading.Lock()                 # one server process writes the file


def _path(repo):
    return os.path.join(repo, ".aos", "judgements.json")


def _load(repo):
    try:
        with open(_path(repo), encoding="utf-8") as f:
            return json.load(f)["judgements"]
    except FileNotFoundError:
        return []
    except (ValueError, KeyError, TypeError):
        # Never start over on top of it: the words in it are the owner's.
        raise ValueError("cannot read .aos/judgements.json: repair or move it first")


def _save(repo, rows):
    os.makedirs(os.path.dirname(_path(repo)), exist_ok=True)
    tmp = _path(repo) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"judgements": rows}, f, indent=1)
    os.replace(tmp, _path(repo))


def _one_line(text):
    return " ".join(str(text or "").split())


def _cut(text, size):
    return text if len(text) <= size else text[:max(size - 3, 0)].rstrip() + "..."


def checked(message, entries):
    """The entries of a reply that are usable: a known verdict, a subject, and a quote that is an exact piece of the
    owner's message. An entry that is not is left out alone."""
    out = []
    for e in entries if isinstance(entries, list) else []:
        if not isinstance(e, dict):
            continue
        verdict = str(e.get("verdict") or "").strip().lower()
        subject = _one_line(e.get("subject"))[:MAX_SUBJECT]
        quote = e.get("quote")
        if verdict in VERDICTS and subject and isinstance(quote, str) and quote.strip() and quote.strip() in message:
            out.append({"verdict": verdict, "subject": subject, "quote": quote.strip()[:MAX_QUOTE]})
    return out[:MAX_PER_MESSAGE]


def record(repo, entries, context, source, item):
    """Keep checked() entries, each with what it answered."""
    at = time.strftime("%Y-%m-%dT%H:%M:%S")
    with _LOCK:
        rows = _load(repo)
        rows += [dict(e, id=uuid.uuid4().hex[:12], context=_one_line(context)[:MAX_CONTEXT], source=source,
                      item=item, at=at) for e in entries]
        _save(repo, rows)


def replace(repo, source, context, entries):
    """Put entries in place of the rows that source and context made before (a report made again)."""
    at = time.strftime("%Y-%m-%dT%H:%M:%S")
    with _LOCK:
        rows = [r for r in _load(repo) if not (r.get("source") == source and r.get("context") == context)]
        rows += [dict(e, id=uuid.uuid4().hex[:12], context=context, source=source, item=None, at=at) for e in entries]
        _save(repo, rows)


def listed(repo):
    """Every judgement, newest first."""
    with _LOCK:
        return _load(repo)[::-1]                    # the file is in the order written


def delete(repo, jid):
    with _LOCK:
        rows = _load(repo)
        left = [r for r in rows if r["id"] != jid]
        if len(left) == len(rows):
            raise ValueError("no such judgement")
        _save(repo, left)


def _words(text):
    """The words that can name an area, a plural's s dropped."""
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in re.findall(r"[a-z0-9']+", str(text or "").lower()) if len(w) > 2 and w not in _COMMON}


def _render(header, rows, limit):
    """The rows under header, at most limit characters, each cut to an equal share; "" for none."""
    if not rows:
        return ""
    share = (limit - len(header)) // len(rows) - 1
    lines = []
    for r in rows:
        head = f"- {r['verdict'].upper()} {r['at'][:10]}, {_cut(r['subject'], 40)}: "
        about = f" (answering: {_cut(r['context'], 60)})" if r["context"] else ""
        lines.append(head + '"' + _cut(_one_line(r["quote"]), share - len(head) - len(about) - 2) + '"' + about)
    return "\n".join([header] + lines)


def section(repo, title, description):
    """The part of a brief for one item: the newest judgements whose subject or quote words the item names."""
    named = _words(f"{title}\n{description}")
    rows = [r for r in listed(repo) if named & _words(f"{r['subject']} {r['quote']}")]
    return _render(HEADER, rows[:ROWS], LIMIT)


def plan_section(repo):
    """The planner's list: the newest judgements, whatever they are about. A file that cannot be read is said,
    not raised: planning goes on."""
    try:
        return _render(PLAN_HEADER, listed(repo)[:PLAN_ROWS], PLAN_LIMIT)
    except (OSError, ValueError) as e:
        return f"## Owner's judgements\nNot available: {e}"
