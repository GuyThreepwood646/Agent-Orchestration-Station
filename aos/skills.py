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
  text mode     (Ollama) has no tools: the brief carries the skill's text, shortened.
"""
import os
import re
import shutil
import time

from .policy import sections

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
KEEP_HEADINGS = ("rules", "never", "always", "not your job", "definition of done", "quality bar", "report",
                 "when this applies", "workflow", "references")


def inline_text(text, folder):
    """The part of a SKILL.md an inline brief pastes. Keeps the text above the first '## ' heading and the
    sections whose heading matches KEEP_HEADINGS, cut at INLINE_CAP characters. Then one line names the
    other headings and the file to read for them. A file with no '## ' headings is cut at INLINE_CAP."""
    path = f"{folder}/SKILL.md"
    secs = sections(text)
    if not secs:
        if len(text) <= INLINE_CAP:
            return text
        return text[:INLINE_CAP] + f"\n...(shortened; the rest is in {path})"
    head = re.split(r"^## ", text, maxsplit=1, flags=re.M)[0].strip()
    keep = [h for h in secs if any(k in h.lower() for k in KEEP_HEADINGS)]
    body = "\n\n".join(p for p in [head] + [f"## {h}\n{secs[h]}" for h in keep] if p).strip()
    if len(body) > INLINE_CAP:
        body = body[:INLINE_CAP] + f"\n...(shortened; the rest is in {path})"
    other = [h for h in secs if h not in keep]
    if not other:
        return body
    return body + f"\n\nOther sections of this skill (read {path} when the task needs them): " + ", ".join(other)


def brief_section(names, repo, worktree, hooks_kind, text_mode, inline=False):
    """The '## Skills' part of a brief, plus copying skills into the worktree for Antigravity.
    inline: a Claude Code session started without skills (lean_sessions) gets each SKILL.md cut down by
    inline_text, with its folder, so it reads the files the skill points to from there.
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
            lines.append(f"\n### Skill: {s['name']}\nIts folder is {folder}: paths in it such as scripts/ or "
                         f"references/ are under that folder (the skill dir).\n\n{inline_text(body, folder)}")
        elif text_mode:
            body = open(os.path.join(s["dir"], "SKILL.md"), encoding="utf-8", errors="replace").read()
            body = re.sub(r"^---.*?---\s*", "", body, flags=re.S)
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
