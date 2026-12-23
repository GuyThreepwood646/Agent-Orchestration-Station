"""Skills a task type's sessions should use, and how each CLI gets them.

A skill is a folder with a SKILL.md (the format Claude Code uses). AOS ships its own skills in
aos-skills/ (a Claude Code plugin), and also finds the user's skills (~/.claude/skills) and the
project's own (.claude/skills, .agents/skills). Of skills with the same name, the project's win, then
the bundled ones, then the user's. Each task type can name skills in Settings; every session for that
type is then pointed at them in the way its CLI can use:

  Claude Code   loads skills itself: the bundled plugin is passed with --plugin-dir, and the brief
                names each skill (aos-skills:<name> for bundled ones) and says to load it first.
  Antigravity   cannot see Claude's skill folders: AOS copies each skill into the session's
                worktree (git-ignored) and the brief says to read it.
  text mode     (Ollama) has no tools: the brief carries the skill's "Rules under AOS" section, or its
                text shortened when it has none.
"""
import os
import re
import shutil
import time

COPY_DIR = ".agents/plugins/aos-guard/skills"      # inside a worktree; git-ignored
BUNDLED_PLUGIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "aos-skills")
BUNDLED = os.path.join(BUNDLED_PLUGIN, "skills")
PLUGIN_NAME = "aos-skills"
_CACHE = {}


def _roots(repo):
    return [("user", os.path.join(os.path.expanduser("~"), ".claude", "skills")),
            ("aos", BUNDLED),
            ("project", os.path.join(repo, ".claude", "skills")),
            ("project", os.path.join(repo, ".agents", "skills"))]


def _description(path):
    try:
        text = open(path, encoding="utf-8", errors="replace").read(6000)
    except OSError:
        return ""
    m = re.search(r"^description:\s*(.+)$", text, re.M)
    return m.group(1).strip().strip('"').strip("'") if m else ""


def discover(repo, max_age=60):
    """{name: {"name", "description", "dir", "scope"}}; project skills win over bundled ones, and
    bundled ones over the user's, of the same name. Cached for a minute."""
    hit = _CACHE.get(repo)
    if hit and time.time() - hit[0] < max_age:
        return hit[1]
    found = {}
    for scope, root in _roots(repo):
        if not os.path.isdir(root):
            continue
        for name in sorted(os.listdir(root)):
            d = os.path.join(root, name)
            md = os.path.join(d, "SKILL.md")
            if os.path.isfile(md):
                found[name] = {"name": name, "description": _description(md), "dir": d, "scope": scope}
    _CACHE[repo] = (time.time(), found)
    return found


def suggested_for(task_type, installed, packs=None):
    """The installed skills the packs that are on suggest for a task type (aos/packs.py holds the lists).
    packs None: every pack counts."""
    from . import packs as packs_mod
    return [s for s in packs_mod.suggested(task_type, packs_mod.ORDER if packs is None else packs)
            if s in installed]


INLINE_CAP = 6000
# A skill's own brief for AOS sessions: craft points only, written for sessions that work under AOS's rules.
# When a SKILL.md has it, an inline or text-mode brief carries this section alone (and the file's path).
AOS_SECTION = "Rules under AOS"
AOS_SECTION_CAP = 1500
# What an inline brief keeps of a skill without that section, most valuable to a worker first: heading words
# for each rank. A heading takes the first rank it matches; one that matches none is only named. Ranks below
# WORKFLOW_RANK are the craft. Who else does what is left out: a session cannot hand work to another skill.
KEEP_RANKS = (
    ("definition of done", "what you do", "output"),                                  # the job
    ("how to think",),
    ("rules", "never", "always"),
    ("quality bar", "when you are done"),
    ("report", "limits to state"),
    ("workflow", "method", "read in this order", "how to find", "size limit"),
    ("when this applies", "references"),
)
JOB_RANK, WORKFLOW_RANK = 0, 5
# A kept "definition of done" heading is shown under this name: the item's pass mark, not the skill, says done.
DONE_HEADING = "What good looks like for this craft (the item's pass mark decides done)"


# Skills whose workflow section is mostly process a brief replaces (trackers and story records, report and plan
# files, the full gate, store gates, the skill's own scripts, hand-offs to other skills): a brief that adds the
# workflow to the AOS section (Haiku, local models) leaves theirs out.
WORKFLOW_SKIP = frozenset({"art-director", "game-playtest-harness", "release-triage", "senior-fullstack-engineer"})


def _rank(h):
    return next((i for i, words in enumerate(KEEP_RANKS) if any(w in h.lower() for w in words)), None)


def _shown(h):
    return DONE_HEADING if "definition of done" in h.lower() else h


def aos_section(text):
    """The skill's 'Rules under AOS' section, or '' when it has none."""
    return _split_sections(text)[1].get(AOS_SECTION, "")


def _split_sections(text):
    """(text above the first '## ' heading, {heading: body}). A '## ' line inside a ``` block is part of
    its section, so a skill can show the format it wants without that format splitting it up."""
    head, secs, cur, fenced = [], {}, None, False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if not fenced and line.startswith("## "):
            cur = line[3:].strip()
            secs[cur] = []
        else:
            (head if cur is None else secs[cur]).append(line)
    return "\n".join(head).strip(), {h: "\n".join(b).strip() for h, b in secs.items()}


def _fit(body, limit):
    """body cut to at most limit characters between paragraphs, list items or '###' parts, never inside a
    ``` block. '' when not even the first of them fits."""
    if len(body) <= limit:
        return body
    lines, fenced, ends = body.split("\n"), False, []
    for i, line in enumerate(lines):
        if not fenced and i and (not line.strip() or re.match(r"(- |\d+\. |### |```|\|)", line)
                                 and not (line.startswith("|") and lines[i - 1].startswith("|"))):
            ends.append(i)
        if line.lstrip().startswith("```"):
            fenced = not fenced
    best = ""
    for i in ends:
        part = "\n".join(lines[:i]).rstrip()
        if len(part) > limit:
            break
        best = part
    # A lone '### ' line or a lead-in ending in ':' says nothing without what follows it.
    while best and (best.rsplit("\n", 1)[-1].startswith("### ") or best.endswith(":")):
        best = best.rsplit("\n", 1)[0].rstrip() if "\n" in best else ""
    return best


def inline_text(text, folder, workflow=False):
    """The part of a SKILL.md an inline brief pastes. A skill with a 'Rules under AOS' section: that section
    alone, and a line naming the file; workflow (Haiku, local models): its first workflow section follows the
    section, cut to keep the whole within INLINE_CAP, unless the skill is in WORKFLOW_SKIP. Otherwise the text above the first '## ' heading, then sections by
    their value to a worker (KEEP_RANKS), at most INLINE_CAP characters. The job goes in whole; the other
    craft sections share what is left, the long ones cut, so none of them is pushed out; then the workflow and
    references take what remains. The last lines name what was cut and left out and the file to read for it.
    A file with no '## ' headings is cut at INLINE_CAP."""
    path = f"{folder}/SKILL.md"
    head, secs = _split_sections(text)
    if secs.get(AOS_SECTION):
        out = f"## {AOS_SECTION}\n{secs[AOS_SECTION]}"
        tail = f"\n\nThe whole skill, with its workflow and references, is in {path}."
        wf = next((h for h in secs if _rank(h) == WORKFLOW_RANK), None)
        if workflow and wf and folder.rstrip("/").rsplit("/", 1)[-1] not in WORKFLOW_SKIP:
            title = f"\n\n## {wf}\n"
            body = _fit(secs[wf], INLINE_CAP - len(out) - len(tail) - len(title))
            if body:
                out += title + body
                if body != secs[wf]:
                    tail = f"\n\nThe rest of its workflow, and the whole skill with its references, is in {path}."
        return out + tail
    if not secs:
        if len(text) <= INLINE_CAP:
            return text
        return text[:INLINE_CAP] + f"\n...(shortened; the rest is in {path})"
    head = _fit(head, INLINE_CAP)
    ranks = {h: _rank(h) for h in secs if _rank(h) is not None}
    order = sorted(ranks, key=ranks.get)        # stable: file order within a rank
    kept, room = {}, INLINE_CAP - len(head)

    def take(h, limit):
        nonlocal room
        title = f"\n\n## {h}\n"
        body = _fit(secs[h], min(limit, room) - len(title))
        if body:
            kept[h] = body
            room -= len(title) + len(body)

    for h in order:
        if ranks[h] == JOB_RANK:
            take(h, room)
    # Shortest first: what a short section does not need of its share goes to the longer ones.
    craft = sorted((h for h in order if JOB_RANK < ranks[h] < WORKFLOW_RANK), key=lambda h: len(secs[h]))
    for n, h in enumerate(craft):
        take(h, room // (len(craft) - n))
    for h in order:
        if ranks[h] >= WORKFLOW_RANK:
            take(h, room)
    body = "\n\n".join(p for p in [head] + [f"## {_shown(h)}\n{kept[h]}" for h in order if h in kept] if p).strip()
    short = [_shown(h) for h in order if h in kept and kept[h] != secs[h]]
    other = [h for h in secs if h not in kept]
    if short:
        body += f"\n\nCut short above (the rest is in {path}): " + ", ".join(short)
    if other:
        body += f"\n\nOther sections of this skill (read {path} when the task needs them): " + ", ".join(other)
    return body


def _for_type(body, task_type):
    """body with the 'Rules under AOS' bullets written for other task types left out. Such a bullet starts with
    AOS task types and a colon ("- bugfix, debugging: ..."); its indented lines go with it. A task type AOS does
    not ship keeps every bullet, as does no task type."""
    from .config import DEFAULTS
    known = DEFAULTS["task_types"]
    if task_type not in known:
        return body
    out, inside, dropping = [], False, False
    for line in body.split("\n"):
        if line.startswith("## "):
            inside, dropping = line[3:].strip() == AOS_SECTION, False
        elif inside and not (dropping and line[:1] in (" ", "\t")):
            m = re.match(r"- ([a-z0-9-]+(?:, *[a-z0-9-]+)*):", line)
            names = [n.strip() for n in m.group(1).split(",")] if m else []
            dropping = bool(names) and all(n in known for n in names) and task_type not in names
        if not dropping:
            out.append(line)
    return "\n".join(out)


def brief_section(names, repo, worktree, hooks_kind, text_mode, inline=False, workflow=False, task_type=None):
    """The '## Skills' part of a brief, plus copying skills into the worktree for Antigravity.
    inline: a Claude Code session started without skills (lean_sessions) gets each SKILL.md cut down by
    inline_text, with its folder, so it reads the files the skill points to from there. workflow: a Haiku
    session, which also gets the skill's workflow section (inline_text); text mode (local models) always does.
    task_type: a bundled skill pasted here loses the rules written only for other task types (_for_type).
    Returns '' when the task type names no skills that exist."""
    found = discover(repo)
    use = [found[n] for n in names if n in found]
    missing = [n for n in names if n not in found]
    if not use:
        return ""
    lines = ["## Skills for this work",
             "These skills hold the practice this kind of work should follow. Use them before you start.",
             "Where a skill's own workflow differs from this brief (running the full gate, committing, updating "
             "story or status records, writing report files, drafting a profile), this brief wins: take the "
             "skill's craft, not its process."]
    for s in use:
        desc = s["description"][:300]
        if inline and hooks_kind == "claude" and not text_mode:
            body = open(os.path.join(s["dir"], "SKILL.md"), encoding="utf-8", errors="replace").read()
            body = re.sub(r"^---.*?---\s*", "", body, flags=re.S)
            folder = s["dir"].replace("\\", "/")
            if s["scope"] == "aos":
                body = _for_type(body, task_type)
            lines.append(f"\n### Skill: {s['name']}\nIts folder is {folder}: paths in it such as scripts/ or "
                         f"references/ are under that folder (the skill dir).\n\n{inline_text(body, folder, workflow)}")
        elif text_mode:
            body = open(os.path.join(s["dir"], "SKILL.md"), encoding="utf-8", errors="replace").read()
            body = re.sub(r"^---.*?---\s*", "", body, flags=re.S)
            if aos_section(body):
                if s["scope"] == "aos":
                    body = _for_type(body, task_type)
                folder = s["dir"].replace("\\", "/")
                lines.append(f"\n### Skill: {s['name']}\n{inline_text(body, folder, workflow=True)}")
                continue
            lines.append(f"\n### Skill: {s['name']}\n{body[:6000]}" + ("\n...(shortened)" if len(body) > 6000 else ""))
        elif hooks_kind == "claude":
            ref = f"{PLUGIN_NAME}:{s['name']}" if s["scope"] == "aos" else s["name"]
            lines.append(f"- `{ref}`: load it with the Skill tool first and follow it. {desc}")
        else:
            dst = os.path.join(worktree, *COPY_DIR.split("/"), s["name"])
            if not os.path.isdir(dst):
                shutil.copytree(s["dir"], dst, ignore=shutil.ignore_patterns(".git", "__pycache__"))
            plug = os.path.join(worktree, *COPY_DIR.split("/")[:-1], "plugin.json")
            if not os.path.isfile(plug):
                with open(plug, "w", encoding="utf-8") as f:
                    f.write('{"name": "aos-guard"}')
            lines.append(f"- `{s['name']}`: read {COPY_DIR}/{s['name']}/SKILL.md first (and the files it points "
                         f"to as you need them) and follow it. {desc}")
    if missing:
        lines.append(f"(Not installed, skipped: {', '.join(missing)}.)")
    return "\n".join(lines)
