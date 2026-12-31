"""Project documents: the files that say what a project is, how it looks and how it is built, and which sessions
get them. The list is <repo>/.aos/project_docs.json, edited in Settings.

The planner gets the list with each document's headings, and names per work item the sections it must follow
("docs/prd.md#Checkout"). A session gets those sections, and the documents its task type is assigned; its
reviewer gets the same under "Judge against these". A task type with no document assigned and no section named
gets nothing. A Unity game's design brief and art bible keep their own settings and rules (aos/engine.py) and
are only shown in this list.

Top: plain functions on the list and on Markdown text (standard library only). Below: ProjectDocsMixin, the
engine's side.
"""
import json
import os
import re
import tempfile
import time

from . import gamefeel

DOCS_FILE = "project_docs.json"
GIVES = ("whole", "sections", "path")
# kind: (what it is, the task types that get it, how they get it, whether work is judged against it)
KINDS = {
    "product": ("what the product does and for whom",
                ("feature", "ui", "design", "e2e", "copy", "feature-review"), "sections", True),
    "experience": ("screens, flows and states",
                   ("ui", "design", "e2e", "visual-check", "feature-review"), "sections", True),
    "look": ("the UI guide: tokens, components, states",
             ("ui", "visual-check", "feature-review"), "whole", True),
    "architecture": ("how it is built and why",
                     ("feature", "refactor", "design", "migration", "dependency", "build-config"), "sections", True),
    "decisions": ("choices already made", ("design", "refactor", "dependency"), "path", False),
    "story": ("the story, its world and its voice", ("copy", "creative-writing", "storyboard"), "sections", True),
    "feel": ("measured timing and size targets for how actions and effects feel",
             tuple(t for t in gamefeel.TYPES if t != "research"), "sections", True),
}
UI_GUIDE = "docs/ui-guide.md"

READ_LIMIT = 400_000            # characters read from one document
WHOLE_LIMIT = 6000              # one whole document in a worker's brief; a reviewer gets half
SECTION_LIMIT = 3000            # one named section in a worker's brief; a reviewer gets half
TOTAL_LIMIT = 12000             # every document text of one brief together; a reviewer gets half
REFS_MAX = 8                    # sections one item may name
HEADINGS_LIMIT = 900            # characters of headings per document in a plan request
EXTRACT_LIMIT = 1500            # the start of the product document in a plan request

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$")
_NUMBER = re.compile(r"^(?:\d+(?:\.\d+)*[.):]?|[a-z][.)])\s+")


# ---------------------------------------------------------------- the list
def clean_path(path):
    """A repository path with forward slashes, or '' when it is empty, absolute, a pattern or leaves the
    repository."""
    p = str(path or "").strip().strip("`").replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    if not p or p.startswith("/") or ":" in p or any(c in p for c in "*?\n#") or ".." in p.split("/"):
        return ""
    return p.rstrip("/")


def entry(data, warnings):
    """One checked entry, or None with a line added to warnings. types [] and give '' mean the kind's default."""
    if not isinstance(data, dict):
        warnings.append("an entry is not an object; dropped")
        return None
    path = clean_path(data.get("path"))
    if not path:
        warnings.append(f"{str(data.get('path') or 'an entry')[:80]}: not a path inside the repository; dropped")
        return None
    kind = data.get("kind")
    if not isinstance(kind, str) or kind not in KINDS:
        warnings.append(f"{path}: unknown kind {str(kind)[:30]!r}; dropped")
        return None
    types = data.get("types")
    give = data.get("give") or ""
    if give and give not in GIVES:
        warnings.append(f"{path}: unknown give {str(give)[:30]!r}; the default for {kind} is used")
        give = ""
    judge = data.get("judge")
    return {"path": path, "kind": kind, "about": " ".join(str(data.get("about") or "").split())[:200],
            "types": [str(t).strip() for t in types if str(t).strip()] if isinstance(types, list) else [],
            "give": give, "judge": judge if isinstance(judge, bool) else KINDS[kind][3]}


def entries(data, warnings):
    """The checked entries of a list, the first kept when a path appears twice."""
    if not isinstance(data, list):
        warnings.append("not a list; nothing read")
        return []
    out, seen = [], set()
    for d in data:
        e = entry(d, warnings)
        if e and e["path"].lower() in seen:
            warnings.append(f"{e['path']} is listed twice; the first is kept")
        elif e:
            seen.add(e["path"].lower())
            out.append(e)
    return out


def load(path):
    """(entries, warnings). A missing file gives ([], [])."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return [], []
    except (OSError, ValueError) as e:
        return [], [f"cannot read {path}: {e}; no project documents used"]
    warnings = []
    return entries(data, warnings), warnings


def save(path, items):
    """Written beside the file and then swapped in, so a crash never leaves half a list."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".project-docs-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(items, indent=2, ensure_ascii=False) + "\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def types_of(doc):
    return doc["types"] or list(KINDS[doc["kind"]][1])


def give_of(doc):
    return doc["give"] or KINDS[doc["kind"]][2]


# ---------------------------------------------------------------- Markdown
def headings(text):
    """[(level, heading, first line, line after its section)]. A '#' line inside a code fence is not one."""
    lines, found, fence = text.split("\n"), [], ""
    for i, line in enumerate(lines):
        s = line.lstrip()
        if s.startswith(("```", "~~~")):
            fence = "" if fence == s[:3] else fence or s[:3]
            continue
        m = None if fence else _HEADING.match(line)
        if m:
            found.append((len(m.group(1)), m.group(2).strip(), i))
    out = []
    for n, (level, name, start) in enumerate(found):
        end = next((s for lv, _, s in found[n + 1:] if lv <= level), len(lines))
        out.append((level, name, start, end))
    return out


def _key(name):
    s = _NUMBER.sub("", re.sub(r"[`*_]", "", str(name)).strip().lower())
    return " ".join(re.sub(r"[^\w\s-]", " ", s).replace("-", " ").split())


def section(text, name):
    """(heading, section text) for a heading named as a planner writes it: case, numbering and punctuation do not
    matter, and a part of a heading will do when only one heading has it. ('', '') when there is no such one."""
    want, all_ = _key(name), headings(text)
    if not want:
        return "", ""
    hits = [h for h in all_ if _key(h[1]) == want]
    if not hits:
        hits = [h for h in all_ if want in _key(h[1])]
        if len(hits) != 1:
            return "", ""
    _, title, start, end = hits[0]
    return title, "\n".join(text.split("\n")[start:end]).strip()


def _cut(text, limit, path):
    """text cut at a line end, saying which file has the rest."""
    if len(text) <= limit:
        return text
    head = text[:limit]
    head = head[:head.rfind("\n")] if "\n" in head else head
    return head.rstrip() + f"\n... (cut here; read the rest in {path})"


def split_ref(ref):
    """("docs/prd.md", "Checkout") from "docs/prd.md#Checkout"."""
    path, _, name = str(ref or "").partition("#")
    return clean_path(path), name.strip()


# ---------------------------------------------------------------- texts
BUILD_HEAD = "## Project documents\nThey are settled. Keep to them; if your item contradicts one, say so in your report."
REPORT_HEAD = "## Judge against these project documents\nThey are settled: name each place where what you look at differs."
JUDGE_HEAD = ("## Judge against these\nThe project's own documents. A change that contradicts one is a finding, unless "
              "the item itself asks for it.")
LOOK_BUILD = ("Use the tokens and components it names: type no colour, size or font by hand where a token exists, and "
              "make no new component where a listed one fits. If you make a new shared component, name it in your "
              "report, and add it to the guide if that file is yours to change.")
LOOK_JUDGE = ("Check two facts: a colour, size or font typed by hand where a token exists, and a new component where a "
              "listed one fits. Each is a finding unless the report gives a sound reason.")
PLAN_HEAD = """## Project documents{where}
They settle what this product is, how it looks and how it is built. Plan to them; ask (rule 10) when the goal
contradicts one. Give every work item one more field, "docs": the sections it must follow, each as
"path#Heading" with a heading listed here ([] when none applies). AOS puts those sections in the
implementer's and the reviewer's brief, so do not copy them into the description. Where a document numbers its
requirements, name the ids an item serves in its description and put what they ask for in its pass mark."""
PLAN_LOOK = ("An item that makes a new shared component also claims {path}, to add it there; other items leave that "
             "file alone.")
CHECK_PRODUCT = """

The project's product documents: {paths}. Where the goal or an item names requirement ids or a section of one, read
it there, and say for each id: met, at file:line, or not met and what is missing."""

GUIDE_TITLE = "Write the UI guide from what the app does now"
GUIDE_TEXT = """Write {path}: a UI guide of one to two pages, from the interface this project already has. Read the
styles, the theme or token files, the shared components and the main screens. Change no screen, style or
component: this item adds one document. Sections, in this order, each with the files it is taken from:

1. Tokens: the file that holds them, and the colour, type, spacing and radius roles with when to use each. Name the
   roles and leave the values in the token file. If there is no token file, say so and list the values used most.
2. Components: every shared component, its file and when to use it.
3. Layout: the page structure, breakpoints and widths in use.
4. States: how loading, empty, error, disabled and no-permission are shown now.
5. Accessibility: what the code does for focus, contrast, labels and keyboard use.
6. Wording: tone, capitals and button labels as they are now.
7. Inconsistencies: where screens differ (for example several button styles), each with its files. List them; do
   not choose between them, and do not fix them."""
GUIDE_PASS = """1. {path} exists with the seven sections in order.
2. Every token file and shared component it names exists at the path given.
3. Each inconsistency names the files that differ, and none is presented as settled.
4. No other file is changed."""


class ProjectDocsMixin:
    """Engine methods for project documents."""

    # ---------------------------------------------------------------- the list
    def project_docs_path(self):
        return os.path.join(self.cfg.dir, DOCS_FILE)

    def project_docs_loaded(self):
        """(entries, warnings), read again only when the file changed."""
        try:
            st = os.stat(self.project_docs_path())
        except OSError:
            return [], []
        key = (st.st_mtime_ns, st.st_size)
        hit = self.__dict__.get("_project_docs_cache")
        if not hit or hit[0] != key:
            hit = (key, load(self.project_docs_path()))
            self.__dict__["_project_docs_cache"] = hit
        return hit[1]

    def _game_docs(self):
        """{lowercase path: setting} of the Unity game documents, which have their own rules. {} for no game."""
        if "game-unity" not in self.packs_active():
            return {}
        return {clean_path(self.cfg.data.get(k)).lower(): k for k in ("design_brief", "art_bible")
                if clean_path(self.cfg.data.get(k))}

    def project_docs(self):
        """The entries that apply here: a Unity game's brief and bible are left to their own settings. A game that
        has docs/feel/targets.md gets it listed without being asked."""
        game = self._game_docs()
        out = [d for d in self.project_docs_loaded()[0] if d["path"].lower() not in game]
        if (set(gamefeel.PACKS) & set(self.packs_active()) and all(d["path"].lower() != gamefeel.DOC for d in out)
                and os.path.isfile(os.path.join(self.repo, *gamefeel.DOC.split("/")))):
            out.append(entry({"path": gamefeel.DOC, "kind": "feel"}, []))
        return out

    def _project_docs_save(self, items):
        save(self.project_docs_path(), items)
        self.__dict__.pop("_project_docs_cache", None)

    def project_doc_text(self, doc):
        """The document's text from the checkout, or '' when it is missing, empty or outside the repository."""
        root = os.path.realpath(self.repo)
        path = os.path.realpath(os.path.join(root, *doc["path"].split("/")))
        if not path.startswith(root + os.sep):          # a link that leads out of the repository
            return ""
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return f.read(READ_LIMIT).strip()
        except OSError:
            return ""

    def project_doc_set(self, data, old=None):
        """Add a document, or edit the one at the path old."""
        self._need_trust()
        warnings = []
        e = entry(data, warnings)
        if e is None or warnings:
            raise ValueError("; ".join(warnings) or "not a project document")
        if e["path"].lower() in self._game_docs():
            raise ValueError(f"{e['path']} is already used as this game's {self._game_docs()[e['path'].lower()]}")
        unknown = [t for t in e["types"] if t not in self.cfg["task_types"]]
        if unknown:
            raise ValueError("unknown task type: " + ", ".join(unknown))
        items = list(self.project_docs_loaded()[0])
        old = clean_path(old).lower()
        if any(d["path"].lower() == e["path"].lower() != old for d in items):
            raise ValueError(f"{e['path']} is already listed")
        if any(d["path"].lower() == old for d in items):
            items = [e if d["path"].lower() == old else d for d in items]
        else:
            items.append(e)
        self._project_docs_save(items)
        self.log("project docs", f"{e['path']} saved as {e['kind']}")
        return e

    def project_doc_remove(self, path):
        """Take a document off the list. The file itself is left alone."""
        self._need_trust()
        want, items = clean_path(path).lower(), self.project_docs_loaded()[0]
        keep = [d for d in items if d["path"].lower() != want]
        if len(keep) == len(items):
            raise ValueError("no such project document")
        self._project_docs_save(keep)
        self.log("project docs", f"{path} taken off the list")
        return {"ok": True}

    def project_docs_new(self, suggested):
        """Of the survey's suggestions, those that exist here and are not listed yet."""
        have = {d["path"].lower() for d in self.project_docs_loaded()[0]} | set(self._game_docs())
        return [d for d in entries(suggested or [], []) if d["path"].lower() not in have and self.project_doc_text(d)]

    # ---------------------------------------------------------------- which sections an item names
    def _docs_key(self, item):
        return f"docs:{self._root(item)['id']}"          # every later attempt keeps the first one's sections

    def item_docs(self, item):
        try:
            refs = json.loads(self.store.kv_get(self._docs_key(item)) or "[]")
        except ValueError:
            return []
        return [r for r in refs if isinstance(r, str)] if isinstance(refs, list) else []

    def take_item_docs(self, iid, refs):
        """Keep the sections a plan names for its item. One that names no listed document is dropped and logged."""
        if not isinstance(refs, list):
            return
        known = {d["path"].lower(): d["path"] for d in self.project_docs()}
        keep, lost = [], []
        for r in refs:
            path, name = split_ref(r)
            if path.lower() in known:
                ref = known[path.lower()] + (f"#{name[:120]}" if name else "")
                if ref not in keep:
                    keep.append(ref)
            else:
                lost.append(str(r)[:80])
        if lost and known:
            self.log("project docs", f"#{iid}: not a project document, left out: {', '.join(lost[:5])}")
        if keep:
            self.store.kv_set(f"docs:{iid}", json.dumps(keep[:REFS_MAX]))

    def copy_item_docs(self, item, iid):
        """A part of a split item follows the same sections."""
        refs = self.item_docs(item)
        if refs:
            self.store.kv_set(f"docs:{iid}", json.dumps(refs))

    # ---------------------------------------------------------------- briefs
    def docs_parts(self, item, role):
        """(shared, own) for a session's brief. role: "build", "report" or "judge" (the item's reviewer). shared
        holds the documents its task type gets whole, the same text for every item of the type; own holds the
        sections this item names, and the paths of the rest. ("", "") when none applies."""
        judge, half = role == "judge", 2 if role == "judge" else 1
        named = {}
        for r in self.item_docs(item):
            path, name = split_ref(r)
            named.setdefault(path.lower(), []).append(name)
        whole, own, room = [], [], TOTAL_LIMIT // half
        look = LOOK_JUDGE if role != "build" else LOOK_BUILD

        def add(to, text, limit, path):
            nonlocal room
            text = _cut(text, min(limit // half, room), path)
            room -= len(text)
            to.append(text)

        for doc in self.project_docs():
            mine, names = item["task_type"] in types_of(doc), named.get(doc["path"].lower())
            if doc["kind"] == "feel":                    # by type, only the items about feel
                mine = mine and gamefeel.is_feel(item.get("title"), item.get("description"))
            if not (mine or names) or (judge and not doc["judge"]):
                continue
            text = self.project_doc_text(doc)
            if not text:
                continue                                 # not written yet: Settings shows it as missing
            what = f"{doc['path']} ({doc['about'] or KINDS[doc['kind']][0]})"
            if mine and give_of(doc) == "whole" and room > 500:
                add(whole, f"### {what}\n" + (look + "\n\n" if doc["kind"] == "look" else "") + text,
                    WHOLE_LIMIT, doc["path"])
                if len(text) <= WHOLE_LIMIT // half or not any(names or []):
                    continue                             # a named section past the cut still goes in below
            lost = []
            for name in names or []:
                title, body = section(text, name) if name else ("", "")
                if not body:
                    lost.append(name)
                elif room > 500:
                    add(own, f"### {doc['path']}, section \"{title}\"\n{body}", SECTION_LIMIT, doc["path"])
                else:
                    own.append(f"- Read section \"{title}\" of {doc['path']}: it governs this item.")
            lost = [x for x in lost if x]
            if lost:
                own.append(f"- Read {what}: this item names " + ", ".join(f'"{x}"' for x in lost)
                           + " in it, which is not one of its headings.")
            elif not names or not any(names):
                own.append(f"- {what}: read the part your item concerns before you start.")
        head = JUDGE_HEAD if judge else REPORT_HEAD if role == "report" else BUILD_HEAD
        own_head = "## Project documents for this item" if whole else head
        return (head + "\n\n" + "\n\n".join(whole) if whole else "",
                own_head + "\n\n" + "\n\n".join(own) if own else "")

    def docs_given(self, task_type):
        """Lowercase paths of the documents a task type gets by itself, so the survey does not list them again."""
        return {d["path"].lower() for d in self.project_docs() if task_type in types_of(d)}

    # ---------------------------------------------------------------- the planner and the goal check
    def docs_plan_text(self):
        """For a plan request: each member's documents with their headings, and the start of the product
        document, cut to plan_budgets.docs. "" when no document is listed and written."""
        out = []
        for role, eng in self.workspace_members():
            docs = [(d, t) for d, t in ((d, eng.project_doc_text(d)) for d in eng.project_docs()) if t]
            if not docs:
                continue
            lines = [PLAN_HEAD.format(where=f" of the member {role} ({eng.repo})" if role else "")]
            look = next((d for d, _ in docs if d["kind"] == "look"), None)
            if look:
                lines.append(PLAN_LOOK.format(path=look["path"]))
            for d, text in docs:
                names = [h[1] for h in headings(text) if h[0] <= 3]
                heads = "; ".join(names)
                if len(heads) > HEADINGS_LIMIT:
                    heads = heads[:HEADINGS_LIMIT].rsplit("; ", 1)[0] + "; ... (more in the file)"
                lines.append(f"- {d['path']} ({d['kind']}): {d['about'] or KINDS[d['kind']][0]}. "
                             + (f"Headings: {heads}" if heads else "It has no headings: name the path alone."))
            for d, text in docs:
                if d["kind"] == "product":
                    lines.append(f"\n### The start of {d['path']}\n" + _cut(text, EXTRACT_LIMIT, d["path"]))
            budget = int((self.cfg.data.get("plan_budgets") or {}).get("docs") or 4000)
            out.append(_cut("\n".join(lines), budget, "the files themselves"))
        return "\n\n".join(out)

    def docs_check_text(self):
        """What the goal check is told about the product documents. "" when there are none."""
        paths = [f"{d['path']}" if eng is self else os.path.join(eng.repo, *d["path"].split("/"))
                 for _, eng in self.workspace_members() for d in eng.project_docs()
                 if d["kind"] == "product" and eng.project_doc_text(d)]
        return CHECK_PRODUCT.format(paths=", ".join(paths)) if paths else ""

    # ---------------------------------------------------------------- the UI guide
    def ui_guide_run(self):
        """Queue the item that writes the UI guide from the app as it is, and list the guide."""
        self._need_trust()
        if any(d["kind"] == "look" for d in self.project_docs()):
            raise ValueError("this project already lists a UI guide")
        if os.path.exists(os.path.join(self.repo, *UI_GUIDE.split("/"))):
            self.project_doc_set({"path": UI_GUIDE, "kind": "look"})
            return {"id": None, "listed": UI_GUIDE}      # written already: it only had to be listed
        kind = "ui" if "ui" in self.cfg["task_types"] else "docs"
        iid = self.create_item(GUIDE_TITLE, GUIDE_TEXT.format(path=UI_GUIDE), kind, [UI_GUIDE],
                               pass_mark=GUIDE_PASS.format(path=UI_GUIDE), notes="You asked for a UI guide.")
        self.project_doc_set({"path": UI_GUIDE, "kind": "look"})
        return {"id": iid, "listed": UI_GUIDE}

    def ui_guide_dismiss(self):
        self.store.kv_set("project_docs:guide_hidden", "1")
        return {"ok": True}

    def project_docs_needs(self):
        """The one-time offer to write a UI guide: a surveyed web project that lists none."""
        if (not self.cfg.trusted or self.store.kv_get("project_docs:guide_hidden")
                or "web" not in self.packs_active() or self.survey_parsed() is None):
            return []
        if any(d["kind"] == "look" for d in self.project_docs()):
            return []
        if any(d["kind"] == "look" for s in self.survey_settings_diff() if s["key"] == "project_docs" for d in s["set"]):
            return []                                    # the survey found one: that card comes first
        return [{"who": "project documents", "key": "uiguide", "kind": "ui_guide", "ts": time.time(),
                 "acts": [{"id": "write", "label": "Write it"}, {"id": "dismiss", "label": "Not now"}],
                 "act": "ui_guide_run", "decline": "ui_guide_dismiss",
                 "text": "This project has no UI guide, so each session chooses its own colours, sizes and components. "
                         f"One item can write {UI_GUIDE} from what the app does now and list where screens differ. It "
                         "changes no screen. Later UI work is briefed with the guide and reviewed against it."}]

    def project_docs_status(self):
        """For the dashboard."""
        items, warnings = self.project_docs_loaded()
        game = self._game_docs()

        def exists(path):
            return os.path.isfile(os.path.join(self.repo, *path.split("/")))
        return {"items": [dict(d, exists=exists(d["path"])) for d in items if d["path"].lower() not in game],
                "game": [{"path": clean_path(self.cfg.data.get(k)), "setting": k,
                          "exists": exists(clean_path(self.cfg.data.get(k)))} for k in game.values()],
                "kinds": {k: {"about": v[0], "types": list(v[1]), "give": v[2], "judge": v[3]} for k, v in KINDS.items()},
                "warnings": warnings}
