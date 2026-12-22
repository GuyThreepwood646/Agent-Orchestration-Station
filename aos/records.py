"""The project's curated records, in <repo>/.aos/records: what only a model can write and AOS cannot
work out from its database. Rules (RULES.md, changed only with the user's approval), dated lessons
(LESSONS.md), knowledge per chapter or epic (knowledge/<name>.md: done-when, facts with evidence, tried
and dropped, open items), chapter summaries (chapters/<n>.md) and closed knowledge (archive/).

The folder sits inside .aos, which git ignores and the guard protects: agents read it, but only AOS
writes it. The orchestrator asks for changes in its JSON reply ("records": [...]); AOS checks the path
and the size budget, applies them and commits them to the folder's own git repository, so every change
can be compared and undone. STATE.md is written by AOS from its database for the user to read; nobody
edits it.
"""
import datetime
import json
import os
import re
import subprocess
import threading

from .hardware import NO_WINDOW

RULES = "RULES.md"
LESSONS = "LESSONS.md"
STATE = "STATE.md"

# Budgets in characters; config records.budgets overrides them.
BUDGETS = {"rules": 8000, "knowledge": 8000, "lessons": 4000, "chapter": 3000}

# An orchestrator edit that leaves a file over this many times its budget is refused.
HARD_FACTOR = 1.5

README = """# AOS records

Written by AOS and its orchestrator; read by the orchestrator and the agents. Edit RULES.md yourself
if you like; the rest is kept by the orchestrator. Every change is a commit in this folder's own git
repository (never pushed, never part of the project).

| File | What | Who writes it |
|---|---|---|
| RULES.md | the project's rules for the orchestrator and the agents | you, or the orchestrator with your approval |
| LESSONS.md | dated lessons, each with a review date | the orchestrator |
| knowledge/<name>.md | per chapter or epic: done-when, facts with evidence, tried and dropped, open items | the orchestrator |
| chapters/<n>.md | each chapter's summary and notes for the next orchestrator | the outgoing orchestrator |
| archive/ | closed knowledge, read only when needed | the orchestrator |
| STATE.md | the current state, generated from AOS's database | AOS (do not edit) |
"""

KNOWLEDGE_TEMPLATE = """# Knowledge: {title}

## Done when

## What is known (each fact with its evidence path)

## Tried and dropped

## Open items in order
"""

LESSONS_TEMPLATE = """# Lessons

One line each: date, the lesson, its source, and a review date. At each chapter close the orchestrator
proposes which to promote to RULES.md, merge or retire.
"""

# Files and folders the orchestrator may change directly. RULES.md only through a proposal the user
# approves; STATE.md never.
EDITABLE = (LESSONS, "knowledge/", "chapters/", "archive/")


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:60] or "general"


class Records:
    def __init__(self, aos_dir, budgets=None, log=None):
        self.root = os.path.join(aos_dir, "records")
        self.budgets = dict(BUDGETS, **(budgets or {}))
        self.log = log or (lambda kind, msg: None)
        self.lock = threading.RLock()

    # ------------------------------------------------------------------ setup
    def path(self, rel=""):
        return os.path.join(self.root, *rel.replace("\\", "/").split("/")) if rel else self.root

    def ensure(self, training=None):
        """Create the folder, its README and LESSONS.md, and its git repository. training: an existing
        training document to move in as RULES.md (only when RULES.md does not exist yet)."""
        with self.lock:
            fresh = not os.path.isdir(self.root)
            for d in ("", "knowledge", "chapters", "archive"):
                os.makedirs(self.path(d), exist_ok=True)
            if not os.path.exists(self.path("README.md")):
                self._write("README.md", README)
            if not os.path.exists(self.path(LESSONS)):
                self._write(LESSONS, LESSONS_TEMPLATE)
            if training and os.path.isfile(training) and not os.path.exists(self.path(RULES)):
                os.replace(training, self.path(RULES))
                self.log("records", f"the training document moved into the records as {RULES}")
            if not os.path.exists(self.path(".gitignore")):
                self._write(".gitignore", STATE + "\n")      # generated from the database: not history
            if not os.path.isdir(self.path(".git")):
                self._git("init", "-q")
                self.commit("Records started" if fresh else "Records put under version control")
            elif self._git("ls-files", STATE).strip():
                self._git("rm", "-q", "--cached", STATE)
                self.commit("STATE.md is generated: no longer kept in the history")
        return self

    def _git(self, *args):
        try:
            p = subprocess.run(["git", "-c", "user.name=AOS", "-c", "user.email=aos@localhost",
                                "-c", "core.autocrlf=false", *args], cwd=self.root, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=60, creationflags=NO_WINDOW)
            return p.stdout if p.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""

    def commit(self, message):
        with self.lock:
            self._git("add", "-A")
            if self._git("status", "--porcelain").strip():
                self._git("commit", "-q", "-m", message[:300])

    def history(self, limit=40):
        out = self._git("log", f"-{int(limit)}", "--format=%h%x09%ad%x09%s", "--date=format:%Y-%m-%d %H:%M",
                        "--stat=100")
        entries, cur = [], None
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) == 3 and re.fullmatch(r"[0-9a-f]{4,}", parts[0]):
                cur = {"commit": parts[0], "when": parts[1], "message": parts[2], "files": []}
                entries.append(cur)
            elif cur and "|" in line:
                cur["files"].append(line.split("|")[0].strip())
        return entries

    def show(self, commit):
        if not re.fullmatch(r"[0-9a-f]{4,40}", commit or ""):
            raise ValueError("not a commit id")
        return self._git("show", "--format=%h %ad %s", "--date=format:%Y-%m-%d %H:%M", commit)[:200_000]

    # ------------------------------------------------------------------ reading
    def read(self, rel):
        p = self._safe(rel, any_file=True)
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return ""

    def files(self):
        """Every record file: path, size, budget and whether it is over it."""
        out = []
        for dirpath, dirs, names in os.walk(self.root):
            dirs[:] = [d for d in dirs if d != ".git"]
            for n in sorted(n for n in names if n != ".gitignore"):
                full = os.path.join(dirpath, n)
                rel = os.path.relpath(full, self.root).replace("\\", "/")
                size = os.path.getsize(full)
                budget = self.budget_of(rel)
                out.append({"path": rel, "size": size, "budget": budget, "over": bool(budget and size > budget)})
        return sorted(out, key=lambda f: (f["path"].count("/"), f["path"]))

    def budget_of(self, rel):
        if rel == RULES:
            return self.budgets["rules"]
        if rel == LESSONS:
            return self.budgets["lessons"]
        if rel.startswith("knowledge/"):
            return self.budgets["knowledge"]
        if rel.startswith("chapters/"):
            return self.budgets["chapter"]
        return 0

    def over_budget(self):
        return [f["path"] for f in self.files() if f["over"]]

    def index(self, titles=True):
        """What a brief names: each knowledge file with its first lines' gist, the lessons and the last
        chapter summary, as paths the reader opens itself. titles=False lists only the size and the path."""
        lines = []
        for f in self.files():
            if f["path"] in ("README.md", STATE) or f["path"].startswith("archive/"):
                continue
            text = self.read(f["path"]) if titles else ""
            title = next((l.strip("# ").strip() for l in text.splitlines() if l.strip()), "")
            gist = f": {title[:120]}" if titles else ""
            lines.append(f"- {self.path(f['path'])} ({f['size']} chars{', OVER its budget of ' + str(f['budget']) if f['over'] else ''}){gist}")
        arch = [f for f in self.files() if f["path"].startswith("archive/")]
        if arch:
            lines.append(f"- {self.path('archive')}: {len(arch)} archived file(s), read only when acting on old work")
        return "\n".join(lines) or "(no records yet)"

    def readback_index(self, current, recent=5):
        """The read-back's list of the records: the top-level files, the current chapter's knowledge file
        (rel path) and the most recently changed other knowledge files, each with its size and path under the
        root. The other files are counted per folder, one line each."""
        files = [f for f in self.files() if f["path"] != "README.md"]
        others = [f for f in files if f["path"].startswith("knowledge/") and f["path"] != current]
        others.sort(key=lambda f: os.path.getmtime(self.path(f["path"])), reverse=True)
        shown = [f for f in files if "/" not in f["path"] or f["path"] == current] + others[:recent]
        shown_paths = {f["path"] for f in shown}
        lines = [f"- {f['path']} ({f['size']} chars{', OVER its budget of ' + str(f['budget']) if f['over'] else ''})"
                 for f in shown]
        folders = {}
        for f in files:
            if f["path"] not in shown_paths:
                folder = f["path"].split("/")[0]
                folders[folder] = folders.get(folder, 0) + 1
        lines += [f"- {folder}/: {n} more file(s), not listed; read them with your file tools when they bear on the work"
                  for folder, n in sorted(folders.items())]
        return "\n".join(lines) or "(no records yet)"

    def last_chapter_summary(self):
        names = [f["path"] for f in self.files() if f["path"].startswith("chapters/")]
        names.sort(key=lambda p: int(re.sub(r"\D", "", p) or 0))
        return (names[-1], self.read(names[-1])) if names else ("", "")

    # ------------------------------------------------------------------ writing
    @staticmethod
    def _changed(op, old_text, e):
        """The file's text after an append, write or replace. ValueError when "old" is not there just once."""
        text = str(e.get("text") or "")
        if op == "append":
            return ((old_text.rstrip("\n") + "\n") if old_text else "") + text.rstrip("\n") + "\n"
        if op == "write":
            return text.rstrip("\n") + "\n"
        old = str(e.get("old") or "")
        if old_text is None or not old or old_text.count(old) != 1:
            raise ValueError("'old' must occur exactly once in the file")
        at = old_text.index(old)
        if not text.strip() and old_text[:at][-1:] in ("", "\n") and old_text[at + len(old):][:1] == "\n":
            old, text = old + "\n", ""                  # removing whole lines leaves no empty one
        return old_text.replace(old, text)

    def rule_edit(self, p):
        """The edit of RULES.md that approving a proposal makes."""
        op = "write" if p.get("whole") else "replace" if p["old"] else "append"
        return {"file": RULES, "op": op, "old": p["old"], "text": p["text"]}

    def rules_after(self, p):
        """RULES.md as it would be once the proposal is approved; None when it cannot be applied."""
        e = self.rule_edit(p)
        try:
            return self._changed(e["op"], self.read(RULES) or None, e)
        except ValueError:
            return None

    def _safe(self, rel, any_file=False):
        rel = (rel or "").replace("\\", "/").lstrip("/")
        if not rel or ".." in rel.split("/") or rel.startswith(".git") or re.match(r"^[a-zA-Z]:", rel):
            raise ValueError(f"{rel!r} is not a records path")
        if not any_file:
            if rel in (RULES, STATE, "README.md"):
                raise ValueError(f"{rel} is not the orchestrator's to change"
                                 + (": propose the change instead" if rel == RULES else ""))
            if not any(rel == e or (e.endswith("/") and rel.startswith(e)) for e in EDITABLE):
                raise ValueError(f"{rel} is outside the editable records ({', '.join(EDITABLE)})")
            if not rel.endswith(".md"):
                raise ValueError(f"{rel}: records are Markdown files (.md)")
        full = os.path.normpath(os.path.join(self.root, rel))
        if not (full + os.sep).startswith(os.path.normpath(self.root) + os.sep):
            raise ValueError(f"{rel!r} is outside the records")
        return full

    def _write(self, rel, text):
        full = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def write_state(self, text):
        """The generated state view. Not committed on every change: it is in the database already."""
        with self.lock:
            self._write(STATE, "<!-- Written by AOS from its database. Do not edit: changes are overwritten. -->\n"
                        + text)

    def apply(self, edits, who="the orchestrator", rules_too=False):
        """Apply record edits: a list of {"file", "op": "append" | "replace" | "write" | "move", "text",
        "old", "to"}. Returns {"applied": [...], "refused": [...], "over": [...]}. rules_too lets RULES.md
        be changed (for an approved proposal). Commits once for all of them."""
        applied, refused = [], []
        with self.lock:
            for e in edits if isinstance(edits, list) else []:
                if not isinstance(e, dict):
                    refused.append({"edit": str(e)[:200], "why": "not an object"})
                    continue
                rel = str(e.get("file") or "")
                op = str(e.get("op") or ("replace" if e.get("old") else "append"))
                try:
                    if rules_too and rel == RULES:
                        full = os.path.join(self.root, RULES)
                    else:
                        full = self._safe(rel)
                    old_text = open(full, encoding="utf-8").read() if os.path.exists(full) else None
                    if op in ("append", "write", "replace"):
                        new = self._changed(op, old_text, e)
                    elif op == "move":
                        to = str(e.get("to") or "")
                        dest = self._safe(to)
                        if old_text is None:
                            raise ValueError("nothing to move")
                        if os.path.exists(dest):
                            raise ValueError(f"{to} exists already")
                        os.makedirs(os.path.dirname(dest), exist_ok=True)
                        os.replace(full, dest)
                        applied.append({"file": rel, "op": op, "to": to})
                        continue
                    elif op == "delete":
                        if not rel.startswith("archive/") and not rel.startswith("knowledge/"):
                            raise ValueError("only knowledge and archive files may be deleted")
                        if old_text is not None:
                            os.remove(full)
                        applied.append({"file": rel, "op": op})
                        continue
                    else:
                        raise ValueError(f"unknown op {op!r}")
                    if old_text is None and rel.startswith("knowledge/") and op == "append":
                        new = KNOWLEDGE_TEMPLATE.format(title=os.path.basename(rel)[:-3]) + "\n" + new
                    budget = 0 if rules_too else self.budget_of(rel)
                    if budget and len(new) > budget * HARD_FACTOR and len(new) > len(old_text or ""):
                        raise ValueError(f"the file would be {len(new)} characters, over {HARD_FACTOR} times its budget "
                                         f"of {budget}; shorten the edit or move closed parts to archive/ first")
                    os.makedirs(os.path.dirname(full), exist_ok=True)
                    with open(full, "w", encoding="utf-8", newline="\n") as f:
                        f.write(new)
                    applied.append({"file": rel, "op": op})
                except (ValueError, OSError) as x:
                    refused.append({"file": rel, "op": op, "why": str(x)[:300]})
            if applied:
                self.commit(f"{who}: " + ", ".join(sorted({a['file'] for a in applied}))[:250])
        over = sorted({a["file"] for a in applied} & set(self.over_budget()))
        for r in refused:
            self.log("records", f"refused {r.get('op')} on {r.get('file') or '?'}: {r['why']}")
        return {"applied": applied, "refused": refused, "over": over}


# A workspace keeps its own records (how its members fit together) in <workspace folder>/records.
WORKSPACE = "workspace"
_shared = {}
_shared_lock = threading.Lock()

WORKSPACE_SECTION = """
## Records of the workspace
This repository set is one workspace. Each member keeps its own records; the workspace keeps those about how
the members fit together. Read them with your file tools when they bear on the request.
{members}
- workspace: {root}
This request concerns the member "{about}". Its knowledge file: {knowledge}
In this workspace each entry of "records" and "proposals" also takes "member":
a member's role (a lesson about that repository alone) or "workspace" (a lesson about how members fit
together: an interface between them, an order of work, a shared convention). Without "member" it goes to
"{about}". Proposals change the rules of one member.
"""


def workspace_records(folder, log=None):
    """The one Records of a workspace folder in this process, so every writer shares its lock."""
    key = os.path.normcase(os.path.abspath(folder))
    with _shared_lock:
        r = _shared.get(key)
        if r is None:
            r = _shared[key] = Records(folder, log=log)
    return r.ensure()


def split_by_member(data, roles, default):
    """An orchestrator reply's "records" and "proposals", grouped by the role each names (or "workspace").
    A missing or unknown "member" goes to default."""
    known = {r.lower(): r for r in roles}
    known[WORKSPACE] = WORKSPACE
    out = {}
    for field in ("records", "proposals"):
        for e in data.get(field) or []:
            who = known.get(str(e.get("member") or "").strip().lower(), default) if isinstance(e, dict) else default
            out.setdefault(who, {}).setdefault(field, []).append(e)
    return out


def today():
    return datetime.date.today().isoformat()


def knowledge_files(root):
    """Paths of the knowledge files (knowledge/*.md) under a records folder, newest first."""
    d = os.path.join(root, "knowledge")
    if not os.path.isdir(d):
        return []
    paths = [os.path.join(d, n) for n in os.listdir(d) if n.endswith(".md")]
    return sorted(paths, key=os.path.getmtime, reverse=True)


# ---------------------------------------------------------------- rules kept for other projects
# A rule the owner approves with "Also keep for other projects" is appended to the AOS library: one lessons
# file per pack, in the AOS app folder (aos-library/lessons, beside .aos-app.json). A project with the same
# pack is offered those rules once; Adopt makes each a proposal in that project, never a rule.
LESSON = re.compile(r"^- (?P<text>.+) \(from (?P<project>.+), (?P<date>\d{4}-\d{2}-\d{2})\)$")


def project_name(repo):
    return os.path.basename(os.path.normpath(repo))


def _norm_rule(text):
    return " ".join(str(text or "").split()).strip("- ").lower()


def read_kept(lessons_dir, pack):
    """The rules kept for one pack, oldest first: dicts with pack, text, project and date."""
    try:
        with open(os.path.join(lessons_dir, f"{pack}.md"), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        m = LESSON.match(line)
        if m:
            out.append({"pack": pack, "text": m["text"], "project": m["project"], "date": m["date"]})
    return out


def keep_rule(lessons_dir, packs, text, project, today):
    """Append one rule to the lessons file of each pack, unless that pack already has it (compared without
    spacing, case or bullet). Returns the packs it was added to."""
    line = " ".join(str(text or "").split()).strip("- ")
    if not line:
        return []
    added = []
    os.makedirs(lessons_dir, exist_ok=True)
    for pack in packs:
        if any(_norm_rule(r["text"]) == _norm_rule(line) for r in read_kept(lessons_dir, pack)):
            continue
        path = os.path.join(lessons_dir, f"{pack}.md")
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            if os.path.getsize(path) == 0:
                f.write(f"# Rules kept for other projects: {pack}\n\nA rule true for one project can mislead another. "
                        "Adopting one in a project only proposes it there.\n\n")
            f.write(f"- {line} (from {project}, {today})\n")
        added.append(pack)
    return added


def _asked_path(lessons_dir):
    return os.path.join(os.path.dirname(os.path.normpath(lessons_dir)), "asked.json")


def _asked(lessons_dir, repo):
    try:
        with open(_asked_path(lessons_dir), encoding="utf-8") as f:
            return set(json.load(f).get(os.path.normcase(os.path.abspath(repo)), []))
    except (OSError, ValueError, AttributeError):
        return set()


def kept_offers(lessons_dir, packs, repo):
    """The kept rules a project has not been offered yet: from its packs, not from this project's own name,
    each rule once. Each dict has the rule's text, project, date and key."""
    name, asked, out, seen = project_name(repo), _asked(lessons_dir, repo), [], set()
    for pack in packs:
        for r in read_kept(lessons_dir, pack):
            key = _norm_rule(r["text"])
            if r["project"] == name or key in asked or key in seen:
                continue
            seen.add(key)
            out.append(dict(r, key=key))
    return out


def mark_offered(lessons_dir, repo, keys):
    """Remember that this project was offered these rules (Adopt or Not now), so the card does not come back."""
    data = {}
    try:
        with open(_asked_path(lessons_dir), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    k = os.path.normcase(os.path.abspath(repo))
    data[k] = sorted(set(data.get(k, [])) | set(keys))
    os.makedirs(os.path.dirname(_asked_path(lessons_dir)), exist_ok=True)
    tmp = _asked_path(lessons_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, _asked_path(lessons_dir))
