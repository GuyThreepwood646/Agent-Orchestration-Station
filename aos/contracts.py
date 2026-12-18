"""Contracts: the things other work relies on staying as they are, kept in contracts.json.

A contract is one entry of a JSON list: name, kind, owner, used_by, files, doc, change, evidence. The
design is in docs/plan-multi-repo-workspaces.md, section "Contracts". This module reads and writes that
file, and answers the questions the planner, the briefs, the reviewers and the drift check ask: which
contracts a set of files touches, which plan items cover a contract's users, and what each role is told.

Standard library only. It takes KINDS, DEFAULT_CHANGE, CHANGES and the entry validation from aos/survey.py
and does not import the engine (it is heavy). Path matching repeats the rules of engine.claims_overlap and
engine.glob_match, so the answers agree; tests/test_contracts.py compares them with the engine.

Nothing here raises on bad input. load() reports problems as warnings and returns what it could read; the
other functions skip what they cannot use.
"""
import json
import os
import re
import tempfile

from aos import survey

FIELDS = ("name", "kind", "owner", "used_by", "files", "doc", "change", "evidence")
DOC_DIR = "records/contracts"
BRIEF_LIMIT = 1499            # the brief is kept under 1500 characters
BRIEF_NOTE = "(Trimmed: more contracts are touched than fit here; the rest are in contracts.json.)"
REVIEW_LINE = "Check that the change and its users agree, and that the contract's doc was updated."
CHANGE_RULES = {
    "with-users": "a change must come with matching items in every user",
    "approve": "a change waits for your approval before it starts",
    "free": "tracked for context only",
}

_GLOB_CACHE = {}
_GLOB_CHARS = re.compile(r"[*?\[]")


# ---- path matching: the same rules as engine.claims_overlap / engine.glob_match ----

def _clean(p):
    """engine._clean: forward slashes, no leading './' and no trailing '/'."""
    return re.sub(r"^(\./)+", "", p.strip().replace("\\", "/")).rstrip("/")


def _norm(p):
    """engine._norm: _clean, lower-cased on Windows where paths ignore case."""
    p = _clean(p)
    return p.lower() if os.name == "nt" else p


def _static_prefix(p):
    """engine._static_prefix: the part of a path before its first glob character."""
    m = _GLOB_CHARS.search(p)
    return p if not m else p[:m.start()]


def _glob_match(path, pattern):
    """engine.glob_match: '*' and '?' stay inside one folder, '**' crosses folders (unlike fnmatch)."""
    rx = _GLOB_CACHE.get(pattern)
    if rx is None:
        out, i = "", 0
        while i < len(pattern):
            c = pattern[i]
            if pattern.startswith("**/", i):
                out, i = out + "(?:.*/)?", i + 3
            elif pattern.startswith("**", i):
                out, i = out + ".*", i + 2
            elif c == "*":
                out, i = out + "[^/]*", i + 1
            elif c == "?":
                out, i = out + "[^/]", i + 1
            elif c == "[":
                j = pattern.find("]", i + 1)
                if j == -1:
                    out, i = out + re.escape(c), i + 1
                else:
                    out, i = out + "[" + pattern[i + 1:j].replace("!", "^", 1) + "]", j + 1
            else:
                out, i = out + re.escape(c), i + 1
        rx = _GLOB_CACHE[pattern] = re.compile(out + r"\Z")
    return bool(rx.match(path))


def _overlap(a, b):
    """engine.claims_overlap: True if two claimed paths or globs could name the same file."""
    a, b = _norm(a), _norm(b)
    if a == b:
        return True
    if _glob_match(a, b) or _glob_match(b, a):
        return True
    if a.startswith(b + "/") or b.startswith(a + "/"):     # one is a directory holding the other
        return True
    pa, pb = _static_prefix(a), _static_prefix(b)
    if pa != a and pb != b:                                # both globs: compare fixed prefixes
        return pa.startswith(pb) or pb.startswith(pa)
    return False


def _hit(path, pattern):
    """True if a file or claim and a contract pattern (or claim) could name the same file.
    Empty strings match nothing (engine.claims_overlap would call them a match)."""
    if not isinstance(path, str) or not isinstance(pattern, str):
        return False
    if not _norm(path) or not _norm(pattern):
        return False
    return _overlap(path, pattern)


# ---- small helpers that accept bad input ----

def _strs(value):
    """The non-empty strings in a list (a lone string counts as a list of one); anything else is []."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple, set)):
        return []
    return [v.strip() for v in value if isinstance(v, str) and v.strip()]


def _each(contracts):
    """The entries of a contract list that are dicts."""
    if not isinstance(contracts, (list, tuple)):
        return []
    return [c for c in contracts if isinstance(c, dict)]


def _entry(item, warnings, index=0):
    """One validated contract: survey._contract's rules, plus doc. None (with a warning) if dropped."""
    contract = survey._contract(item, index, warnings)
    if contract is None:
        return None
    doc = item.get("doc")
    contract["doc"] = doc.strip() if isinstance(doc, str) else ""
    return contract


def _shape(contract):
    """The fields of a contract, in file order, with lists and strings forced to their types."""
    return {
        "name": str(contract.get("name", "")),
        "kind": contract.get("kind", ""),
        "owner": contract.get("owner") if isinstance(contract.get("owner"), str) else "",
        "used_by": _strs(contract.get("used_by")),
        "files": _strs(contract.get("files")),
        "doc": contract.get("doc") if isinstance(contract.get("doc"), str) else "",
        "change": contract.get("change") if isinstance(contract.get("change"), str) else "",
        "evidence": contract.get("evidence") if isinstance(contract.get("evidence"), str) else "",
    }


def _items(items):
    """Plan items that are dicts with a usable id: (id, files) pairs."""
    out = []
    if not isinstance(items, (list, tuple)):
        return out
    for item in items:
        if isinstance(item, dict) and item.get("id") not in (None, ""):
            out.append((item["id"], _strs(item.get("files"))))
    return out


# ---- the public API ----

def load(path):
    """(contracts, warnings). A missing file gives ([], []). Bad JSON or bad entries give warnings."""
    warnings = []
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        return [], []
    except (OSError, TypeError, ValueError) as exc:
        return [], [f"cannot read {path}: {exc}; no contracts read"]
    try:
        data = json.loads(text)
    except ValueError as exc:
        return [], [f"{path} is not valid JSON ({exc}); no contracts read"]
    if not isinstance(data, list):
        return [], [f"{path} is not a JSON list; no contracts read"]
    contracts = []
    for index, item in enumerate(data):
        contract = _entry(item, warnings, index)
        if contract is not None:
            contracts.append(contract)
    return contracts, warnings


def save(path, contracts):
    """Write contracts as pretty JSON (indent 2), atomically: a temp file beside it, then os.replace."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    data = json.dumps([_shape(c) for c in _each(contracts)], indent=2, ensure_ascii=False) + "\n"
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".contracts-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def slug(name):
    """A file-name slug: lower case, a-z 0-9 and hyphens."""
    s = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")
    return s or "contract"


def from_candidates(candidates, existing=()):
    """Contracts from survey candidates. Skips names already in existing (names, or contract dicts),
    and a second candidate with a name already seen. A candidate with no doc gets
    records/contracts/<slug>.md. Invalid candidates are dropped."""
    taken = set()
    if isinstance(existing, (list, tuple, set)):
        for x in existing:
            name = x.get("name") if isinstance(x, dict) else x
            if isinstance(name, str):
                taken.add(name.strip())
    out = []
    for candidate in candidates if isinstance(candidates, (list, tuple)) else []:
        contract = _entry(candidate, [])
        if contract is None or contract["name"] in taken:
            continue
        taken.add(contract["name"])
        if not contract["doc"]:
            contract["doc"] = f"{DOC_DIR}/{slug(contract['name'])}.md"
        out.append(contract)
    return out


def touching(contracts, files):
    """The contracts whose files match any of the given paths or claims."""
    paths = _strs(files)
    return [c for c in _each(contracts)
            if any(_hit(p, pat) for p in paths for pat in _strs(c.get("files")))]


def _covers(path, user):
    """True when a claimed path is the work of a contract's user. The survey may name a user by its module
    ("tests", "ui") instead of a path; a module is matched by a folder of that name anywhere in the path."""
    if _hit(path, user):
        return True
    name = _norm(user)
    return bool(name) and not re.search(r"[/*?\[.:]", name) and name.lower() in _norm(path).lower().split("/")


def users_of(contract, items):
    """For each used_by pattern of a contract, the ids of the plan items whose files match it.
    A pattern no item matches maps to []."""
    plan = _items(items)
    out = {}
    for pattern in _strs(contract.get("used_by")) if isinstance(contract, dict) else []:
        out[pattern] = [item_id for item_id, files in plan
                        if any(_covers(f, pattern) for f in files)]
    return out


def plan_check(contracts, items):
    """Problem lines for a plan: an item that touches a with-users contract needs an item (other than
    itself) for each of the contract's users. Empty when the plan is fine."""
    plan = _items(items)
    problems = []
    for item_id, files in plan:
        for c in touching(contracts, files):
            if c.get("change") != "with-users":
                continue
            for pattern in _strs(c.get("used_by")):
                # the item itself counts when its own files hit the user pattern (one-repository change sets)
                covered = any(any(_covers(f, pattern) for f in other_files)
                              for _other_id, other_files in plan)
                if not covered:
                    problems.append(
                        f"#{item_id} changes contract {c.get('name')} ({c.get('kind')}); plan a matching "
                        f"item for its users in {pattern}, or say why none is needed.")
    return problems


def needs_approval(contracts, files):
    """The contracts with change 'approve' that the files touch."""
    return [c for c in touching(contracts, files) if c.get("change") == "approve"]


def _join(lines, tail):
    """The lines and the tail, kept under BRIEF_LIMIT. Drops contract lines from the end, with a note."""
    parts = lines + ([tail] if tail else [])
    text = "\n".join(parts)
    if len(text) <= BRIEF_LIMIT:
        return text
    kept = list(lines)
    while kept:
        kept.pop()
        candidate = "\n".join(kept + [BRIEF_NOTE] + ([tail] if tail else []))
        if len(candidate) <= BRIEF_LIMIT:
            return candidate
    return "\n".join([BRIEF_NOTE] + ([tail] if tail else []))[:BRIEF_LIMIT]


def brief_part(contracts, files, role):
    """A short section for an implementer or reviewer about the contracts the files touch; '' if none."""
    touched = touching(contracts, files)
    if not touched:
        return ""
    lines = ["Contracts this item touches (other work relies on them):"]
    for c in touched:
        users = ", ".join(_strs(c.get("used_by"))) or "none listed"
        rule = CHANGE_RULES.get(c.get("change"), "")
        lines.append(f"- {c.get('name')} ({c.get('kind')}); owner: {c.get('owner') or 'not set'}; "
                     f"users: {users}; change: {c.get('change')} ({rule}); "
                     f"doc: {c.get('doc') or 'none yet'}")
    tail = REVIEW_LINE if role == "reviewer" else ""
    return _join(lines, tail)


def user_part(contracts, files):
    """One line per contract whose used_by the files fall under, and that the files do not change.
    '' when none."""
    paths = _strs(files)
    touched = {c.get("name") for c in touching(contracts, paths)}
    lines = []
    for c in _each(contracts):
        if c.get("name") in touched:
            continue
        if any(_hit(p, pat) for p in paths for pat in _strs(c.get("used_by"))):
            where = c.get("doc") if isinstance(c.get("doc"), str) and c.get("doc") else "the contract's files"
            owner = c.get("owner") if isinstance(c.get("owner"), str) and c.get("owner") else "the owner"
            lines.append(f"Contract {c.get('name')} ({c.get('kind')}) is used by this item: read {where} "
                         f"for it, not the internals of {owner}.")
    return "\n".join(lines)


def split_ref(ref, roles):
    """("backend", "src/x.py") for "backend:src/x.py" when "backend" is one of the roles (any case), else ("", ref).
    A bare role gives (role, ""). A drive letter or a "file.py:12" line suffix is not a role."""
    ref = ref.strip() if isinstance(ref, str) else ""
    head, _sep, rest = ref.partition(":")
    role = {r.lower(): r for r in _strs(roles)}.get(head.strip().lower())
    return (role, rest.strip()) if role else ("", ref)


def member_view(contracts, role, roles):
    """Contracts between workspace members as one member sees them: [(contract, files, uses)] for those that
    name the role. files are the member's own paths that define it; uses are the member's paths that rely on it
    ("**" when used_by names the whole member). A file with no "role:" prefix belongs to the owner."""
    mine = role.lower()
    out = []
    for c in _each(contracts):
        owns = str(c.get("owner") or "").strip().lower() == mine
        files, uses = [], []
        for ref in _strs(c.get("files")):
            r, path = split_ref(ref, roles)
            if path and (r.lower() == mine or (not r and owns)):
                files.append(path)
        for ref in _strs(c.get("used_by")):
            r, path = split_ref(ref, roles)
            if r.lower() == mine:
                uses.append(path or "**")
        if files or uses:
            out.append((c, files, uses))
    return out


def drift(contracts, changed_files, planned_files):
    """Contracts the changed files touch where none of those touching files is covered by a planned path.
    Each is {"name", "files": [the touching changed files]}."""
    changed = _strs(changed_files)
    planned = _strs(planned_files)
    out = []
    for c in touching(contracts, changed):
        pats = _strs(c.get("files"))
        hit_files = [f for f in changed if any(_hit(f, pat) for pat in pats)]
        if not any(_hit(p, f) for p in planned for f in hit_files):
            out.append({"name": c.get("name"), "files": hit_files})
    return out


def cross_plan_check(contracts, roles, items):
    """Problem lines for one workspace plan. items: [{"key", "id", "member", "files", "linked"}], where "linked"
    holds the keys of the plan items joined to it by depends_on_external (in either direction) and "member" is a
    role. A with-users contract whose provider side (its files in the item's member) an item changes needs, for
    each user ref, an item in that member that hits the user path (or any item there when the path is the whole
    member), or a linked item there. An item of the same member counts as itself, as in plan_check. Empty when fine."""
    problems = []
    plan = [it for it in items if isinstance(it, dict)]
    for it in plan:
        files = _strs(it.get("files"))
        linked = set(it.get("linked") or [])
        for c in _each(contracts):
            if c.get("change") != "with-users":
                continue
            views = member_view([c], it.get("member") or "", roles)
            if not views:
                continue
            provided = views[0][1]
            if not any(_hit(f, p) for f in files for p in provided):
                continue
            for ref in _strs(c.get("used_by")):
                role, path = split_ref(ref, roles)
                target = role or it.get("member")

                def covers(o):
                    if o.get("member") != target:
                        return False
                    if not path or any(_hit(f, path) for f in _strs(o.get("files"))):
                        return True
                    return o.get("key") in linked

                if not any(covers(o) for o in plan):
                    problems.append(
                        f"{it.get('id')} changes contract {c.get('name')} ({c.get('kind')}); plan a matching "
                        f"item for its users in {ref}, or link one with depends_on_external.")
    return problems
