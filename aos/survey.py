"""The project survey: the brief an agent gets to write PROJECT.md, and the parser that turns that file into data.

Standard library only. brief() returns the task text; the engine replaces the literal "{out}" with the
path it wants PROJECT.md written to. parse() never raises: every problem becomes a string in "warnings".
"""
import json
import re

from . import projectdocs

KINDS = ("api", "types", "schema", "spec", "tokens", "golden", "env")
DEFAULT_CHANGE = {"api": "with-users", "types": "with-users", "schema": "with-users", "env": "with-users",
                  "spec": "approve", "tokens": "approve", "golden": "approve"}
CHANGES = ("with-users", "approve", "free")

# A survey is stale when more commits than this have landed since it, or it is older than this many days.
STALE_COMMITS = 50
STALE_DAYS = 30

REQUIRED = ("Layout", "Build, run and test", "Conventions", "Guidance files", "Suggested settings",
            "Candidate contracts")

MAP_REQUIRED = ("Members", "How they connect", "Candidate contracts")

_MAP_TITLE_RE = re.compile(r"^# Workspace map[ \t]*$", re.M)
_TITLE_RE = re.compile(r"^# Project survey[ \t]*$", re.M)
_HEAD_RE = re.compile(r"^Surveyed:[ \t]*(\d{4}-\d{2}-\d{2}) at commit ([0-9a-fA-F]{4,40})[ \t]*$", re.M)
_SECTION_RE = re.compile(r"^##[ \t]+(.+?)[ \t]*$", re.M)
_FENCE_RE = re.compile(r"```json[ \t]*\n(.*?)\n[ \t]*```", re.S)
_SEP_CELL_RE = re.compile(r"[:\- ]+")


def brief(repo_name, overview, previous=None, report=False):
    """The task text for a survey agent. {out} is left in for the engine to replace.
    report=True (the engine's survey task type): the agent writes no file; its final report is the PROJECT.md text."""
    if report:
        lines = [
            f"Survey the repository {repo_name} and write its project survey.",
            "",
            "Follow the project-survey skill. Read the repository and change nothing in it, and write no file.",
            "Your final report is the full text of PROJECT.md, in the exact format the skill gives: the",
            "'# Project survey' title first, the Surveyed line, then the headings in order, facts only, each",
            "with a file reference, under about 250 lines. Put nothing before the title and nothing after the",
            "last section: no preamble, no summary, no code fence around the whole file.",
            "",
        ]
    else:
        lines = [
            f"Survey the repository {repo_name} and write its project survey.",
            "",
            "Follow the project-survey skill. Read the repository and change nothing in it.",
            "Write only the file {out}, in the exact format the skill gives: the headings in order,",
            "facts only, each with a file reference, under about 250 lines.",
            "",
        ]
    lines += [
        "Repository overview from AOS (for orientation only; check it against the files):",
        str(overview),
    ]
    if previous:
        lines += [
            "",
            "This is a re-survey. The previous PROJECT.md is below. Keep the facts that still hold,",
            "correct the ones that do not, and put the new commit in the Surveyed line.",
            "<previous_survey>",
            str(previous),
            "</previous_survey>",
        ]
    return "\n".join(lines) + "\n"


def map_brief(name, members, previous=None):
    """The task text for a workspace map. members: [{"path", "role", "reference", "about"}]."""
    lines = [
        f"Map the workspace {name}: how its member repositories talk to each other.",
        "",
        "Follow the Workspace map part of the project-survey skill. Read the members by their absolute paths,",
        "change nothing in any of them, and write no file. Your final report is the full text of MAP.md: the",
        "'# Workspace map' title first, then '## Members', '## How they connect' and '## Candidate contracts'.",
        "Put nothing before the title and nothing after the last section.",
        "",
        "Members:",
    ]
    for m in members:
        kind = "reference, context only" if m.get("reference") else "working"
        about = f"; {m['about']}" if m.get("about") else ""
        lines.append(f"- role {m['role']}: {m['path']} ({kind}{about})")
    if previous:
        lines += ["", "The previous MAP.md is below. Keep the facts that still hold and correct the others.",
                  "<previous_map>", str(previous), "</previous_map>"]
    return "\n".join(lines) + "\n"


def _sections(text, warnings):
    """{heading: body} for each '## ' section; a repeated one is noted and the first kept."""
    matches = list(_SECTION_RE.finditer(text))
    sections = {}
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        name = match.group(1)
        if name in sections:
            warnings.append(f"section {name!r} appears twice; first kept")
            continue
        sections[name] = text[match.end():end].strip()
    return sections


def parse_map(text):
    """Parse MAP.md text. Never raises. result["errors"] is non-empty when it is not a usable map;
    "warnings" also lists the contract entries that were dropped or adjusted."""
    result = {"sections": {}, "contracts": [], "warnings": [], "errors": []}
    warnings, errors = result["warnings"], result["errors"]
    try:
        text = text if isinstance(text, str) else ""
        if not _MAP_TITLE_RE.search(text):
            errors.append("missing the '# Workspace map' title")
        sections = result["sections"] = _sections(text, warnings)
        errors += [f"missing section: {n}" for n in MAP_REQUIRED if n not in sections]
        if "Candidate contracts" in sections:
            before = len(warnings)
            result["contracts"] = _contracts(sections["Candidate contracts"], warnings)
            errors += [w for w in warnings[before:] if w.startswith("Candidate contracts")]
    except Exception as exc:  # never raise, as parse()
        errors.append(f"the map could not be read: {exc}")
    return result


def _default_settings():
    return {"test_command": None, "packs": [], "copy_files": [], "pre_review_checks": [], "project_docs": []}


def _str_list(value, label, warnings):
    if value is None:
        return []
    if not isinstance(value, list):
        warnings.append(f"{label} is not a list; ignored")
        return []
    keep = [item for item in value if isinstance(item, str)]
    if len(keep) != len(value):
        warnings.append(f"{label} has non-string items; they were dropped")
    return keep


def _json_block(body):
    """The first fenced json block in a section, as text, or None."""
    match = _FENCE_RE.search(body or "")
    return match.group(1) if match else None


def _guidance_rows(body, warnings):
    rows = []
    for line in (body or "").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if cells and cells[0].lower() == "path":
            continue
        if all(_SEP_CELL_RE.fullmatch(c) for c in cells):
            continue
        if len(cells) < 3:
            warnings.append(f"guidance row has fewer than three cells: {stripped[:80]}")
            continue
        read_by = [t.strip().lower() for t in cells[2].split(",") if t.strip()]
        rows.append({"path": cells[0].strip("`"), "summary": cells[1], "read_by": read_by})
    return rows


def _settings(body, warnings):
    settings = _default_settings()
    text = _json_block(body)
    if text is None:
        warnings.append("Suggested settings has no json block; defaults used")
        return settings
    try:
        data = json.loads(text)
    except ValueError as exc:
        warnings.append(f"Suggested settings json does not parse ({exc}); defaults used")
        return settings
    if not isinstance(data, dict):
        warnings.append("Suggested settings json is not an object; defaults used")
        return settings
    for key in ("test_command", "packs", "copy_files"):
        if key not in data:
            warnings.append(f"Suggested settings has no {key}; default used")
    if "test_command" in data:
        value = data["test_command"]
        if value is None or isinstance(value, str):
            settings["test_command"] = value
        else:
            warnings.append("test_command is not a string or null; default used")
    if "packs" in data:
        settings["packs"] = _str_list(data["packs"], "packs", warnings)
    if "copy_files" in data:
        settings["copy_files"] = _str_list(data["copy_files"], "copy_files", warnings)
    # Optional: older surveys have no such key, and that is not a warning.
    if "pre_review_checks" in data:
        settings["pre_review_checks"] = _str_list(data["pre_review_checks"], "pre_review_checks", warnings)
    if "project_docs" in data:
        settings["project_docs"] = projectdocs.entries(data["project_docs"], warnings)
    return settings


def _contract(item, index, warnings):
    if not isinstance(item, dict):
        warnings.append(f"contract {index + 1} is not an object; dropped")
        return None
    name = item.get("name")
    if not isinstance(name, str) or not name.strip():
        warnings.append(f"contract {index + 1} has no name; dropped")
        return None
    kind = item.get("kind")
    if kind not in KINDS:
        warnings.append(f"contract {name}: unknown kind {kind!r}; dropped")
        return None
    change = item.get("change")
    if change is None or change == "":
        change = DEFAULT_CHANGE[kind]
    elif change not in CHANGES:
        warnings.append(f"contract {name}: unknown change {change!r}; {DEFAULT_CHANGE[kind]} used")
        change = DEFAULT_CHANGE[kind]
    owner = item.get("owner")
    evidence = item.get("evidence")
    return {
        "name": name.strip(),
        "kind": kind,
        "owner": owner if isinstance(owner, str) else "",
        "used_by": _str_list(item.get("used_by"), f"contract {name}: used_by", warnings),
        "files": _str_list(item.get("files"), f"contract {name}: files", warnings),
        "evidence": evidence if isinstance(evidence, str) else "",
        "change": change,
    }


def _contracts(body, warnings):
    text = _json_block(body)
    if text is None:
        warnings.append("Candidate contracts has no json block; none read")
        return []
    try:
        data = json.loads(text)
    except ValueError as exc:
        warnings.append(f"Candidate contracts json does not parse ({exc}); none read")
        return []
    if not isinstance(data, list):
        warnings.append("Candidate contracts json is not a list; none read")
        return []
    out = []
    for index, item in enumerate(data):
        contract = _contract(item, index, warnings)
        if contract is not None:
            out.append(contract)
    return out


def _fill(text, result):
    warnings = result["warnings"]
    if not _TITLE_RE.search(text):
        warnings.append("missing the '# Project survey' title")
    head = _HEAD_RE.search(text)
    if head:
        result["surveyed_at"], result["commit"] = head.group(1), head.group(2)
    else:
        warnings.append("missing the 'Surveyed: <date> at commit <sha>' line")

    sections = result["sections"] = _sections(text, warnings)
    for name in REQUIRED:
        if name not in sections:
            warnings.append(f"missing section: {name}")

    result["guidance"] = _guidance_rows(sections.get("Guidance files"), warnings)
    result["settings"] = _settings(sections.get("Suggested settings"), warnings)
    result["contracts"] = _contracts(sections.get("Candidate contracts"), warnings)


def parse(text):
    """Parse PROJECT.md text. Never raises; problems are listed in result["warnings"]."""
    result = {"surveyed_at": None, "commit": None, "sections": {}, "guidance": [],
              "settings": _default_settings(), "contracts": [], "warnings": []}
    if not isinstance(text, str):
        result["warnings"].append(f"survey is not text ({type(text).__name__}); nothing read")
        return result
    try:
        _fill(text, result)
    except Exception as exc:  # the contract is: never raise, always say what was lost
        result["warnings"].append(f"survey could not be read fully: {exc}")
    return result


def guidance_for(parsed, task_type):
    """Guidance rows a task of this type should read: those listing the type or 'all'."""
    wanted = str(task_type).strip().lower()
    return [row for row in parsed.get("guidance", [])
            if "all" in row.get("read_by", []) or wanted in row.get("read_by", [])]


def stale(surveyed_commit, commits_since, age_days):
    """'' when the survey is fresh, else one line saying why it is stale."""
    where = surveyed_commit or "an unknown commit"
    if commits_since is None and age_days is not None:
        return (f"PROJECT.md was surveyed at {where}, a commit this repository no longer has; "
                "offer a re-survey.")
    if commits_since is None or age_days is None:
        return f"PROJECT.md (surveyed at {where}) has an unknown age; offer a re-survey."
    if commits_since > STALE_COMMITS or age_days > STALE_DAYS:
        return (f"PROJECT.md (surveyed at {where}) is stale: {commits_since} commits and "
                f"{age_days} days since; offer a re-survey.")
    return ""
