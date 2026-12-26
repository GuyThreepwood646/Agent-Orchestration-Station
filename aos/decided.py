"""What a task's own text already decides, put beside a session's question before the orchestrator answers it.

A brief can say what to do when something turns out not to be possible, and a session can overlook it and offer answers
that all go against it. note() lists the sentences that decide such things, numbered, and the offered answers that need
a file the item may not change. The words only find the sentences: whether one settles the question is the orchestrator's
to judge, for a limit that no longer fits the facts is often lifted. So nothing here answers a question or holds it back.
"""
import re

MOST, CHARS = 12, 2000      # sentences in one note, and their length together
_CASE = re.compile(r"\b(if|when|where|unless)\b.{0,120}\b(no|not|none|cannot|can't|fails?|impossible|missing|neither|conflicts?)\b"
                   r"|\brefusal\b", re.I)
_RULE = re.compile(r"\b(do not|don't|never|must not|may not|out of scope|not part of this|unchanged|only if|change nothing)\b", re.I)
_BULLET = re.compile(r"^\s*(?:[-*]|\d{1,2}[.)])\s+")
_END = re.compile(r"(?<=[.!?;])\s+(?=[A-Z(\"'`*])")
_OPTION = re.compile(r"^\s*OPTION:\s*(?P<line>.+)$|(?:^|(?<=[\s*]))(?P<mark>\((?:[A-Ea-e]|[1-5])(?:, [^)\n]{1,20})?\)|[A-E]\)(?=\s))", re.M)
_PATH = re.compile(r"[\w.~\-]+(?:/[\w.~\-]+)*\.[A-Za-z]\w{0,9}(?![\w/])")
_OUTSIDE = re.compile(r"\boutside (?:this|my|the) (?:item|claim|files|cleared)|\bnot among (?:this item's|my) files", re.I)


def sentences(text):
    return [s.strip() for ln in (text or "").splitlines() for s in _END.split(_BULLET.sub("", ln)) if s.strip()]


def deciding(limits, if_blocked, brief, pass_mark):
    """[(where it stands, sentence)]: the item's limits and if_blocked, then what the brief and the pass mark say for a case
    that does not work out, then what they forbid."""
    said = [("brief", s) for s in sentences(brief)] + [("pass mark", s) for s in sentences(pass_mark)]
    rows = [("limit", x) for x in limits or []] + ([("if it cannot be done", if_blocked)] if if_blocked else []) \
        + [r for r in said if _CASE.search(r[1])] + [r for r in said if not _CASE.search(r[1]) and _RULE.search(r[1])]
    out, seen, left = [], set(), CHARS
    for where, s in rows:
        s = " ".join(s.split())[:400]
        if s in seen or len(out) == MOST or len(s) > left:
            continue
        seen.add(s)
        left -= len(s)
        out.append((where, s))
    return out


def options(question):
    """The answers a question offers: its OPTION: lines, or the parts that begin with (a), (1) or A)."""
    found = list(_OPTION.finditer(question or ""))
    lines = [m.group("line").strip() for m in found if m.group("line")]
    if lines:
        return lines
    marks = [m for m in found if m.group("mark")]
    ends = [m.start() for m in marks[1:]] + [len(question or "")]
    # An answer ends with its line, and a letter that comes again ("I recommend (a)") begins none.
    out = {}
    for m, e in zip(marks, ends):
        out.setdefault(m.group("mark").strip("()")[0].lower(), " ".join(question[m.start():e].split("\n")[0].replace("**", "").split()))
    return list(out.values()) if len(out) > 1 else []


def outside(question, owned, known):
    """[(answer, why)] for the offered answers that need a file the item may not change. known(path or name): the
    repository's paths it can mean."""
    out = []
    for o in options(question):
        names = [p for p in _PATH.findall(o) if known(p) and not any(owned(f) for f in known(p))]
        if names:
            out.append((o, f"it names {', '.join(dict.fromkeys(names))}, which the item may not change"))
        elif _OUTSIDE.search(o):
            out.append((o, "it says so itself"))
    return out


def note(rows, marked):
    """The part of the consult that puts both beside the question. "" when there is nothing to put there."""
    out = []
    if rows:
        out.append("What the task itself says for such cases. AOS picked these sentences by their words, so some may have nothing to "
                   "do with the question:\n" + "\n".join(f"{n}. ({where}) {s}" for n, (where, s) in enumerate(rows, 1))
                   + "\nIf one of them settles the question, answer with it and quote it, also when the agent did not offer that. "
                     "Decide against one only when it no longer fits the facts, and say in the answer that you lift it and why.")
    if marked:
        out.append("These answers need a change outside the item's files:\n" + "\n".join(f"- {o[:200]} ({why})" for o, why in marked))
    if out:
        out.append("If you pass the question on to the user, end each answer that goes against the task with "
                   '"(changes the task: <what it goes against>)".')
    return "\n\n".join(out)
