"""The shapes of the New project wizard's planning documents and of the planner's replies:
parse them, and check in code what a program can check. Standard library only."""
import json
import re

from . import planstages, projectdocs, survey
from .planstages import ARCHITECTURE, ART_BIBLE, BRIEF, DESIGN_BRIEF, EPICS, PRODUCT, UI_GUIDE, UX

# characters a document may have at most; (quick, otherwise)
LIMITS = {BRIEF: (6000, 6000), PRODUCT: (8000, 32000), UX: (12000, 12000), UI_GUIDE: (3000, 3000),
          DESIGN_BRIEF: (3000, 3000), ART_BIBLE: (3000, 3000), ARCHITECTURE: (6000, 16000),
          EPICS: (12000, 12000), "docs/planning/decisions.md": (8000, 8000)}
HEADING_BUDGETS = {PRODUCT: 600, UX: 400, UI_GUIDE: 300, ARCHITECTURE: 400}
# Documents sessions are handed by heading or whole, so their headings and sections are checked
LISTED = (PRODUCT, UX, UI_GUIDE, DESIGN_BRIEF, ART_BIBLE, ARCHITECTURE)
SECTION_WARN, SECTION_MAX, HEADING_MAX = 1500, 3000, 60
EPIC_LIMITS = (("name", 50), ("outcome", 150), ("in", 180), ("out", 110))
READ_MAX, DONE_MIN, DONE_MAX, DONE_CHARS = 6, 2, 5, 90
REQUIREMENTS_WARN, PASS_MIN = 12, 15
# Product sections that need no requirement of their own: every other subject is built only through one.
UNTESTED = ("summary", "users and needs", "measures", "not in version 1")
COVERED_BY = ("epics", "quick", "ready")      # stages where a subject with no requirement is an error
FIRST_PARAGRAPH, GOAL_MAX = 600, 1500          # engine.PLAN_GOAL_CAP and goalrun.GOAL_PASTE

_OPEN = re.compile(r"^[ \t]*<!--\s*open\s*-->[ \t]*$", re.M)
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_REQUIREMENT = re.compile(r"^- (R-\d+) (.+?) Pass: (.+)$")
_REQUIREMENT_LIKE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s*\**R-?\d+\b")
_ID = re.compile(r"\bR-\d+\b")
_VAGUE = re.compile(r"\b(fast|easy|intuitive|fun|nice)\b", re.I)
_FAILURE = re.compile(r"\b(fail\w*|errors?|cannot|can't|not|no|none|nothing|without|lost|los[es]s?|empty|missing|"
                      r"invalid|refus\w*|reject\w*|offline|zero|full|denied|dies?|defeat)\b", re.I)
_TAIL = re.compile(r"^```aos[ \t]*\n(.*?)(?:^```[ \t]*$\n?|\Z)", re.M | re.S)
_EPIC = re.compile(r"^(E\d+)\b[ \t]*(.*)$")
_FIELD = re.compile(r"^(Outcome|In|Out|Requirements|Read|Done when):[ \t]*(.*)$")
_CHECK = re.compile(r"^(tool:[\w.+-]{1,40}|disk:\d{1,5})$")          # what planchecks.py can answer
FINDINGS_MAX = 8
_SHELL = re.compile(r"[;&|<>`]|\$\(")


def _bare(text):
    """The text without HTML comments (template hints and markers), with its line count kept."""
    return _COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), str(text or "").replace("\r\n", "\n"))


def _body(text, name):
    """The lines under the level 2 heading of that name, comments removed."""
    text = _bare(text)
    lines = text.split("\n")
    for level, title, start, end in projectdocs.headings(text):
        if level == 2 and title.lower() == name.lower():
            return lines[start + 1:end]
    return []


# ---------------------------------------------------------------- the coach's reply
def parse_reply(text):
    """{"message", "ask", "decided", "matters", "settled", "done", "ok"} from a reply that ends in one ```aos block, and "error", why, when that block cannot be read."""
    text = str(text or "").replace("\r\n", "\n")
    out = {"message": text.strip(), "ask": None, "decided": [], "matters": [], "settled": [], "done": False, "ok": False}
    blocks = list(_TAIL.finditer(text))
    if not blocks:
        return out
    block = blocks[-1]
    rest = (text[:block.start()] + text[block.end():]).strip()
    out["message"] = rest or out["message"]
    try:
        data = json.loads(block.group(1))
    except ValueError as e:
        return dict(out, error=str(e))
    if not isinstance(data, dict):
        return dict(out, error="it is not a JSON object")
    out.update(message=rest, ok=True, done=data.get("done") is True)
    if isinstance(data.get("look"), dict):
        out["look"] = data["look"]

    def word(v):
        return v.strip() if isinstance(v, str) else ""

    def dicts(v):
        return [d for d in v if isinstance(d, dict) and word(d.get("text"))] if isinstance(v, list) else []

    ask = data.get("ask")
    if isinstance(ask, dict) and word(ask.get("question")):
        options = [word(o) for o in ask.get("options") or [] if word(o)] if isinstance(ask.get("options"), list) else []
        pick = ask.get("recommend")
        out["ask"] = {"question": word(ask["question"]), "options": options, "why": word(ask.get("why")),
                      "recommend": pick if type(pick) is int and 0 <= pick < len(options) else 0}
    ids = lambda v: [i for i in v if type(i) is int] if isinstance(v, list) else []  # noqa: E731
    out["decided"] = [{"topic": word(d.get("topic")), "text": word(d["text"]),
                       "by": "user" if d.get("by") == "user" else "assumed", "replaces": ids(d.get("replaces"))}
                      for d in dicts(data.get("decided"))]
    out["settled"] = ids(data.get("settled"))
    out["matters"] = [{"kind": d["kind"] if d.get("kind") in ("assumption", "risk", "task") else "assumption",
                       "text": word(d["text"]), "due": word(d.get("due")), "blocking": d.get("blocking") is True,
                       "replaces": ids(d.get("replaces")),
                       "check": word(d.get("check")) if _CHECK.match(word(d.get("check"))) else ""}
                      for d in dicts(data.get("matters"))]
    return out


def parse_findings(text):
    """{"message", "findings": [{"doc", "where", "problem", "fix"}], "ok"} from a critic's reply."""
    text = str(text or "").replace("\r\n", "\n")
    blocks = list(_TAIL.finditer(text))
    out = {"message": (text[:blocks[-1].start()] if blocks else text).strip(), "findings": [], "ok": False}
    try:
        found = json.loads(blocks[-1].group(1))["findings"] if blocks else None
    except (ValueError, KeyError, TypeError):
        found = None
    if not isinstance(found, list):
        return dict(out, message=text.strip())
    word = lambda v: " ".join(v.split()) if isinstance(v, str) else ""  # noqa: E731
    rows = [{k: word(f.get(k)) for k in ("doc", "where", "problem", "fix")} for f in found if isinstance(f, dict)]
    return dict(out, ok=True, findings=[f for f in rows if f["problem"]][:FINDINGS_MAX])


def parse_critique(text):
    """{"ok", "summary", "checks": {name: text}, "biggest": {"problem", "subject", "change", "prompt"} or None}
    from the reply of the critic of one direction of the look."""
    text = str(text or "").replace("\r\n", "\n")
    blocks = list(_TAIL.finditer(text))
    out = {"ok": False, "summary": text.strip()[:2000], "checks": {}, "biggest": None}
    try:
        data = json.loads(blocks[-1].group(1))["look"] if blocks else None
    except (ValueError, KeyError, TypeError):
        data = None
    if not isinstance(data, dict):
        return out
    word = lambda v: " ".join(v.split())[:1500] if isinstance(v, str) else ""  # noqa: E731
    checks = data.get("checks") if isinstance(data.get("checks"), dict) else {}
    big = data.get("biggest") if isinstance(data.get("biggest"), dict) else {}
    big = {k: word(big.get(k)) for k in ("problem", "subject", "change", "prompt")}
    return {"ok": True, "summary": word(data.get("summary")), "checks": {k: word(v) for k, v in checks.items()},
            "biggest": big if big["change"] and big["prompt"] else None}


# ---------------------------------------------------------------- documents
def progress(text):
    """{"sections": [{"name", "open", "chars"}], "open": how many are open} for the level 2 sections."""
    text = str(text or "").replace("\r\n", "\n")
    lines, sections = text.split("\n"), []
    for level, name, start, end in projectdocs.headings(_bare(text)):
        if level == 2:
            body = "\n".join(lines[start:end]).strip()
            sections.append({"name": name, "open": bool(_OPEN.search(body)), "chars": len(body)})
    return {"sections": sections, "open": sum(s["open"] for s in sections)}


def _requirement_lines(text):
    """(line, the level 2 heading it is under) for every line that looks like a requirement."""
    text = _bare(text)
    heads = [(start, name) for level, name, start, _ in projectdocs.headings(text) if level == 2]
    for i, line in enumerate(text.split("\n")):
        if _REQUIREMENT_LIKE.match(line):
            yield line.rstrip(), next((n for s, n in reversed(heads) if s < i), "")


def requirements(text):
    """[{"id", "text", "pass", "section"}] for the well formed requirement lines."""
    out = []
    for line, where in _requirement_lines(text):
        m = _REQUIREMENT.match(line)
        if m:
            out.append({"id": m.group(1), "text": m.group(2).strip(), "pass": m.group(3).strip(), "section": where})
    return out


def epics(text):
    """[{"id", "name", "outcome", "in", "out", "requirements", "read", "done", "thin"}] in file order."""
    text = _bare(text)
    lines, out = text.split("\n"), []
    for level, heading, start, end in projectdocs.headings(text):
        m = _EPIC.match(heading) if level == 2 else None
        if not m:
            continue
        fields, field = {}, ""
        for line in lines[start + 1:end]:
            line = line.strip()
            f = _FIELD.match(line)
            if f:
                field = f.group(1)
                fields[field] = [f.group(2)] if f.group(2) else []
            elif line and field:
                fields[field].append(line)
        done = []
        for line in fields.get("Done when", []):
            item = re.match(r"(?:\d+[.)]|-)\s+(.*)$", line)
            if item or not done:
                done.append(item.group(1) if item else line)
            else:
                done[-1] += " " + line              # a wrapped line
        value = lambda k: " ".join(fields.get(k, [])).strip()  # noqa: E731
        out.append({"id": m.group(1), "name": m.group(2).strip(), "outcome": value("Outcome"), "in": value("In"),
                    "out": value("Out"), "requirements": _ID.findall(value("Requirements")),
                    "read": [r.strip() for r in value("Read").split(";") if r.strip()], "done": done,
                    "thin": not done})
    return out


def commands(text):
    """{"test", "install", "dev", "url", "unity", "unity_folder"} from "## Commands"; "" where there is none."""
    out = dict.fromkeys(("test", "install", "dev", "url", "unity", "unity_folder"), "")
    for line in _body(text, "Commands"):
        m = re.match(r"^\s*-\s*(test|install|dev|url|unity folder|unity)\s*:\s*(.*)$", line, re.I)
        if m:
            out[m.group(1).lower().replace(" ", "_")] = m.group(2).strip().strip("`").strip()
    return out


def _contracts(text):
    """(contracts, the lines that are not one) from "## Shared contracts"."""
    good, bad = [], []
    for line in _body(text, "Shared contracts"):
        line = line.strip()
        if not line.startswith(("- ", "* ")):
            continue
        parts = [p.strip() for p in line[2:].split("|")]
        if len(parts) == 1 and parts[0].lower().startswith("none"):
            continue
        fields = {}
        for p in parts[2:]:
            key, colon, value = p.partition(":")
            key = key.strip().lower().replace(" ", "_")
            if not colon or key not in ("owner", "used_by", "files", "change"):
                key = "?"
            fields[key] = value.strip().strip("`")
        files = [f.strip() for f in fields.get("files", "").split(",") if f.strip()]
        change = fields.get("change") or survey.DEFAULT_CHANGE.get(parts[0], "")
        if (len(parts) < 3 or "?" in fields or parts[0] not in survey.KINDS or not parts[1] or not files
                or change not in survey.CHANGES):
            bad.append(line)
            continue
        good.append({"name": parts[1], "kind": parts[0], "owner": fields.get("owner", ""),
                     "used_by": [u.strip() for u in fields.get("used_by", "").split(",") if u.strip()],
                     "files": files, "evidence": "", "change": change, "doc": ""})
    return good, bad


def contract_lines(text):
    """The shared contracts of an architecture document, with the fields contracts._entry takes."""
    return _contracts(text)[0]


def epic_goal(epic, reqs=None):
    """The goal AOS plans for an epic. Every id the epic names is listed, so reqs is not needed."""
    def sentence(s):
        s = s.strip()
        return s if not s or s[-1] in ".!?" else s + "."

    first = [sentence(f"{epic['id']} {epic['name']}"), sentence(epic["outcome"])]
    if epic.get("in"):
        first.append("In scope: " + sentence(epic["in"]))
    if epic.get("out"):
        first.append("Not in scope: " + sentence(epic["out"]))
    first.append("Plan this epic only; later epics are not part of this goal.")
    rest = []
    if epic.get("requirements"):
        rest.append(f"Requirements, with their pass marks, are in {PRODUCT}: {', '.join(epic['requirements'])}.")
    if epic.get("read"):
        rest += ['Give each item the sections it needs in "docs":'] + [f"- {r}" for r in epic["read"]]
    if epic.get("done"):
        rest += ["Done when:"] + [f"{n}. {d}" for n, d in enumerate(epic["done"], 1)]
    return " ".join(p for p in first if p) + ("\n\n" + "\n".join(rest) if rest else "")


# ---------------------------------------------------------------- checks
def check(docs, path, depth, stage=None, approved=None):
    """What code finds wrong: [{"level": "error"|"warn", "doc", "where", "text"}].

    docs is {relative path: text}. With a stage, the documents it writes are checked (and must be there); the
    others are only read, to resolve references. With none, or a stage that writes none, all are checked.
    approved is the {path: text} last approved, which the change stage compares requirement ids with."""
    found = []

    def add(level, doc, where, text):
        found.append({"level": level, "doc": doc, "where": where, "text": text})

    writes = planstages.STAGES[stage]["writes"][path] if stage else ()
    for doc in writes:
        if doc not in docs:
            add("error", doc, "", "the document is missing")
    checked = [d for d in (writes or docs) if d in docs]
    for doc in checked:
        _check_text(doc, docs[doc], path, depth, stage, add)
    if PRODUCT in checked:
        _check_requirements(docs[PRODUCT], add)
        if EPICS in docs:
            _check_cover(docs[PRODUCT], "error" if stage in COVERED_BY else "warn", add)
    if EPICS in checked:
        _check_epics(docs, add)
    if ARCHITECTURE in checked:
        if path == "app" and not commands(docs[ARCHITECTURE])["test"]:
            add("error", ARCHITECTURE, "Commands", "there is no test command")
        for key in ("test", "install", "dev"):
            if _SHELL.search(commands(docs[ARCHITECTURE])[key]):
                add("error", ARCHITECTURE, "Commands", f"the {key} command has a shell operator")
        for line in _contracts(docs[ARCHITECTURE])[1]:
            add("error", ARCHITECTURE, "Shared contracts", f"not a contract line: {line[:120]} (it needs the "
                "form - kind | name | owner: x | used by: y | files: z | change: c, with kind one of "
                f"{', '.join(survey.KINDS)} and change one of {', '.join(survey.CHANGES)})")
    if stage == "epics" and approved and PRODUCT in docs:
        _check_only_added(approved.get(PRODUCT, ""), docs[PRODUCT], add)
    if stage in ("change", "epics") and approved and PRODUCT in docs:
        now = {r["id"]: r for r in requirements(docs[PRODUCT])}
        by_text = {r["text"]: r["id"] for r in now.values()}
        for old in requirements(approved.get(PRODUCT, "")):
            if old["id"] not in now:
                new = by_text.get(old["text"])
                add("error", PRODUCT, old["id"], f"renumbered to {new}" if new else "the id was removed")
    return found


def _check_text(doc, text, path, depth, stage, add):
    """Markers, required headings, size, and for a listed document its headings and sections."""
    text = str(text or "").replace("\r\n", "\n")
    bare = _bare(text)
    heads = projectdocs.headings(bare)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        where = next((n for _, n, s, _e in reversed(heads) if s <= i), "")
        if _OPEN.match(line) and (stage != "explore" or where == "Concept"):       # the rest is the brief's
            add("error", doc, where, "still marked open")
    for i, line in enumerate(bare.split("\n")):
        where = next((n for _, n, s, _e in reversed(heads) if s <= i), "")
        left = re.search(r"\b(TBD|TODO)\b|^#.*<[Nn]ame>", line)
        if left:
            add("error", doc, where, f"{left.group(0)} is left in the text")
    if stage != "explore":
        have = {projectdocs._key(h[1]) for h in heads if h[0] == 2}
        for level, name, _s, _e in projectdocs.headings(_bare(planstages.template_text(doc, path, depth))):
            if level == 2 and "<" not in name and projectdocs._key(name) not in have:
                add("error", doc, name, "the template's heading is missing")
    # A look document grows with what the build adds to it: its sizes bind only the stage that writes it.
    size = "warn" if doc in planstages.LIVING and stage != "look" else "error"
    limit = LIMITS.get(doc)
    if limit:
        limit = limit[0 if depth == "quick" else 1]
        if len(text) > limit:
            # a plan often ends at its limit: a change after launch may go a quarter past it
            grown = (stage in ("change", "epic") or stage == "epics" and doc == PRODUCT) and len(text) <= limit * 5 // 4
            add("warn" if grown else size, doc, "", f"{len(text)} characters; the limit is {limit}")
    if doc not in LISTED:
        return
    seen = set()
    for level, name, start, _end in heads:
        key, raw = projectdocs._key(name), lines[start].lstrip("#").strip()
        if key in seen:
            add("error", doc, name, "two headings have this name")
        seen.add(key)
        if ";" in raw or "#" in raw:
            add("error", doc, name, "a heading may not contain ; or #")
        if len(name) > HEADING_MAX:
            add("error", doc, name, f"the heading is over {HEADING_MAX} characters")
        if projectdocs._NUMBER.match(name):
            add("error", doc, name, "headings are not numbered")
    budget = HEADING_BUDGETS.get(doc)
    size = len("; ".join(h[1] for h in heads if h[0] <= 3))
    if budget and size > budget:
        add("error", doc, "", f"the headings are {size} characters together; the budget is {budget}")
    for level, name, start, end in heads:
        if level != 2:
            continue
        cuts = [start] + [s for lv, _, s, _e in heads if lv == 3 and start < s < end] + [end]
        for a, b in zip(cuts, cuts[1:]):
            chars = len("\n".join(lines[a:b]).strip())
            where = lines[a].lstrip("#").strip()
            if chars > SECTION_MAX:
                add(size, doc, where, f"{chars} characters; a section holds {SECTION_MAX} at most")
            elif chars > SECTION_WARN:
                add("warn", doc, where, f"{chars} characters; aim for {SECTION_WARN}")


def _check_requirements(text, add):
    seen = set()
    for line, where in _requirement_lines(text):
        m = _REQUIREMENT.match(line)
        if not m:
            why = "has no pass mark" if "Pass:" not in line else "is not '- R-1 text. Pass: fact.'"
            add("error", PRODUCT, where, f"a requirement {why}: {line[:80]}")
            continue
        rid, mark = m.group(1), m.group(3).strip()
        if rid in seen:
            add("error", PRODUCT, where, f"{rid} is used twice")
        seen.add(rid)
        if len(mark) < PASS_MIN:
            add("error", PRODUCT, where, f"{rid}: the pass mark is under {PASS_MIN} characters")
        elif _VAGUE.search(mark) and not re.search(r"\d", mark):
            add("warn", PRODUCT, where, f"{rid}: '{_VAGUE.search(mark).group(0)}' cannot be judged; say what is seen")


def _check_cover(text, level, add):
    """A subject of the product file with no requirement in it or its parts, and none that names it ("each line
    under Content for version 1"): nothing in it is built."""
    lines = list(_requirement_lines(text))
    have = {where.lower() for line, where in lines}
    said = "\n".join(line for line, _ in lines).lower()
    for lv, name, _s, _e in projectdocs.headings(_bare(text)):
        if lv == 2 and name.lower() not in UNTESTED and name.lower() not in have and name.lower() not in said:
            add(level, PRODUCT, name, "no requirement names anything in this section, so none of it is built: "
                "give each thing it promises a requirement that fails without it")


def _check_only_added(old, new, add):
    """The Epics stage adds requirement lines to the product file and changes nothing else in it."""
    kept = {ln.strip() for ln in new.replace("\r\n", "\n").split("\n")}
    for ln in str(old or "").replace("\r\n", "\n").split("\n"):
        if ln.strip() and not _REQUIREMENT_LIKE.match(ln) and ln.strip() not in kept:
            add("error", PRODUCT, "", f"this stage only adds requirements, but this line was changed or removed: {ln.strip()[:80]}")


def _check_epics(docs, add):
    found = epics(docs[EPICS])
    product = docs.get(PRODUCT)
    reqs = {r["id"]: r for r in requirements(product or "")}
    first = next((e for e in found if e["id"] == "E1"), None)
    if not first:
        add("error", EPICS, "", "there is no E1")
    elif first["thin"]:
        add("error", EPICS, "E1", "E1 has no 'Done when:' lines")
    for e in found:
        eid = e["id"]
        full = eid == "E1" or not e["thin"]
        for key, limit in EPIC_LIMITS if full else EPIC_LIMITS[:2]:
            if len(e[key]) > limit:
                add("error", EPICS, eid, f"{key} is {len(e[key])} characters; the limit is {limit}")
        if not e["outcome"]:
            add("error", EPICS, eid, "there is no 'Outcome:' line")
        for rid in e["requirements"] if product is not None else ():
            if rid not in reqs:
                add("error", EPICS, eid, f"{rid} is not in {PRODUCT}")
        for ref in e["read"]:
            doc, name = projectdocs.split_ref(ref)
            title = projectdocs.section(_bare(docs.get(doc, "")), name)[0]
            if not title or projectdocs._key(title) != projectdocs._key(name):
                add("error", EPICS, eid, f"Read: {ref} is not a heading of that document")
        if e["thin"]:
            continue
        if len(e["read"]) > READ_MAX:
            add("error", EPICS, eid, f"Read names more than {READ_MAX} sections")
        if not DONE_MIN <= len(e["done"]) <= DONE_MAX:
            add("error", EPICS, eid, f"'Done when:' needs {DONE_MIN} to {DONE_MAX} lines")
        if any(len(d) > DONE_CHARS for d in e["done"]):
            add("error", EPICS, eid, f"a 'Done when:' line is over {DONE_CHARS} characters")
        if not any(_FAILURE.search(d) for d in e["done"]):
            add("error", EPICS, eid, "no 'Done when:' line is a failure case")
        goal = epic_goal(e)
        para = len(goal.split("\n\n")[0])
        if para > FIRST_PARAGRAPH or len(goal) > GOAL_MAX:
            add("error", EPICS, eid, f"the goal is {para} and {len(goal)} characters; "
                                     f"the limits are {FIRST_PARAGRAPH} and {GOAL_MAX}")
    if product is None:
        return
    if first and not first["thin"]:
        if not any(reqs[r]["section"].lower() != "rules for every feature" for r in first["requirements"] if r in reqs):
            add("error", EPICS, "E1", "no requirement of E1 is something a user can see")
        if len(first["requirements"]) > REQUIREMENTS_WARN:
            add("warn", EPICS, "E1", f"over {REQUIREMENTS_WARN} requirements: it is two epics")
    placed = {r for e in found for r in e["requirements"]}
    placed |= set(_ID.findall("\n".join(_body(product, "Not in version 1"))))
    for rid in reqs:
        if rid not in placed:
            add("error", EPICS, rid, "in no epic and not under 'Not in version 1'")
