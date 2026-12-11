"""Project packs: which kinds of work a project does, so plans, skills and Settings fit it.

A pack names the task types it brings, the skills each type is suggested, and the Settings sections
that belong to it. A project turns on one or more packs (config "packs"); `software` is always on. A
type is in use when any pack that lists it is on, and a type no pack lists (one the user made) is
always in. Packs live here, not in the repo's config, so a repository cannot define one.

detect() looks at a repository's files and suggests packs. While config "packs" is null (not chosen
yet) the suggestion is used, and Needs you asks once.
"""
import json
import os
import time

SOFTWARE = "software"

# requirements: the programs a pack needs (phase 2 fills it in).
PACKS = {
    "software": {
        "label": "Software",
        "about": "Ordinary code: features, fixes, tests, refactors, screens, reviews and build files. Always on.",
        "types": ["feature", "bugfix", "tests", "refactor", "design", "docs", "trivial", "debugging",
                  "code-review", "research", "build-config", "ui", "visual-check", "feature-review"],
        "skills": {**{t: ["senior-fullstack-engineer"] for t in
                      ("feature", "bugfix", "refactor", "debugging", "tests", "code-review")},
                   "ui": ["senior-ux-engineer"]},
        "sections": [],
        "requirements": [],
    },
    "web": {
        "label": "Web",
        "about": "Web apps and sites: web skills for screens, visual checks and feature reviews.",
        "types": [],           # phase 5 adds e2e here
        # product-reviewer does not exist yet; suggested_for skips skills that are not installed.
        "skills": {"visual-check": ["senior-ux-engineer"], "feature-review": ["product-reviewer"]},
        "sections": [],
        "requirements": [],
    },
    "game-unity": {
        "label": "Game (Unity)",
        "about": "A Unity game: scene and editor work, balance, and playtest-style checks. Adds the Unity settings.",
        "types": ["unity-scene", "unity-editor", "balance"],
        "skills": {"unity-scene": ["unity-engineer"], "build-config": ["unity-engineer"],
                   "balance": ["systems-balance-analyst"], "design": ["game-mechanics-designer"],
                   "ui": ["senior-ux-engineer"], "visual-check": ["art-director"],
                   "feature-review": ["game-playtester"]},
        "sections": ["unity"],
        "requirements": [],
    },
    "game-3d": {
        "label": "3D art (Blender, VGAC)",
        "about": "Made 3D assets: Blender geometry and VGAC-made creatures and props. Adds the Blender and VGAC settings.",
        "types": ["asset-3d", "vgac"],
        "skills": {"vgac": ["vgac-unity-assets"]},
        "sections": ["blender", "vgac"],
        "requirements": [],
    },
    "narrative": {
        "label": "Story and text",
        "about": "Story, dialogue, shot lists and interface text.",
        "types": ["creative-writing", "storyboard", "copy"],
        "skills": {"creative-writing": ["narrative-designer"], "copy": ["narrative-designer"],
                   "storyboard": ["story-architect"]},
        "sections": [],
        "requirements": [],
    },
}
ORDER = list(PACKS)

WEB_FRAMEWORKS = {"react", "react-dom", "vue", "svelte", "next", "nuxt", "vite", "astro", "solid-js",
                  "@angular/core"}
WEB_SCOPES = ("@remix-run/", "@sveltejs/", "@astrojs/", "@vitejs/", "@nuxt/", "@angular/")
SKIP_DIRS = {"node_modules", ".git", "library", "temp", "obj", "build", "dist", "venv", "__pycache__"}


def normalize(names):
    """Known pack names in the standard order, with software always in."""
    want = {str(n) for n in (names or [])} | {SOFTWARE}
    return [p for p in ORDER if p in want]


def _skip(name):
    low = name.lower()
    return low in SKIP_DIRS or low.startswith(".") or low.endswith(".worktrees") or low == "worktrees"


def _walk(root, depth):
    """(dir, relative depth, dirnames, filenames) down to depth, without the folders that are not source."""
    for cur, dirs, files in os.walk(root):
        d = 0 if os.path.normpath(cur) == os.path.normpath(root) else \
            len(os.path.relpath(cur, root).replace("\\", "/").split("/"))
        dirs[:] = [x for x in dirs if not _skip(x)] if d < depth else []
        yield cur, d, files


def _names_web_framework(pkg_path):
    try:
        with open(pkg_path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        deps = data.get(key)
        for name in (deps if isinstance(deps, dict) else {}):
            if name in WEB_FRAMEWORKS or name.startswith(WEB_SCOPES):
                return True
    return False


_CACHE = {}


def detect(repo, vgac=False, fresh=False, max_age=30):
    """The packs this repository looks like it needs, in standard order. vgac: a VGAC project is pinned
    to the game. Cached for max_age seconds (the dashboard asks every poll); fresh skips the cache."""
    key = (os.path.abspath(repo), bool(vgac))
    hit = _CACHE.get(key)
    if hit and not fresh and time.time() - hit[0] < max_age:
        return list(hit[1])
    from . import tools
    found = {SOFTWARE}
    if tools.find_unity_project(repo) is not None:
        found.add("game-unity")
    if vgac or any(f.lower().endswith(".blend") for _, d, files in _walk(repo, 3) for f in files):
        found.add("game-3d")
    web = False
    for cur, d, files in _walk(repo, 1):
        if "package.json" in files and _names_web_framework(os.path.join(cur, "package.json")):
            web = True
        if d == 0 and "index.html" in files:
            web = True
    if os.path.isfile(os.path.join(repo, "public", "index.html")):
        web = True
    if web:
        found.add("web")
    out = normalize(found)
    _CACHE[key] = (time.time(), out)
    return list(out)


def kind(packs):
    """A short phrase for 'This looks like <kind>' from a pack list."""
    names = []
    if "game-unity" in packs:
        names.append("a Unity game")
    if "web" in packs:
        names.append("a web app")
    if "game-3d" in packs and "game-unity" not in packs:
        names.append("a project with 3D art")
    return " with ".join(names) if names else "a software project"


def types_of(pack):
    return list(PACKS[pack]["types"])


def packs_of(task_type):
    return [p for p in ORDER if task_type in PACKS[p]["types"]]


def gate(task_type, active):
    """'' when plans may offer this type with these packs on; else why not. A type no pack lists is in."""
    owners = packs_of(task_type)
    if not owners or any(p in active for p in owners):
        return ""
    names = " or ".join(owners)
    return f"the {names} pack is off"


def suggested(task_type, active):
    """Skills suggested for a type by the packs that are on: the union, in pack order, no repeats."""
    out = []
    for p in ORDER:
        if p in active:
            for s in PACKS[p]["skills"].get(task_type, []):
                if s not in out:
                    out.append(s)
    return out


def sections_hidden(active):
    """Settings sections whose pack is off: {'unity', 'blender', 'vgac'} minus those a pack in use owns."""
    every = {s for p in PACKS.values() for s in p["sections"]}
    shown = {s for p in ORDER if p in active for s in PACKS[p]["sections"]}
    return sorted(every - shown)


def describe(chosen, active, suggestion):
    """What the dashboard shows: every pack with its about line, and which are on or suggested."""
    return {"chosen": chosen, "active": list(active), "suggested": list(suggestion),
            "hidden_sections": sections_hidden(active),
            "packs": [{"name": p, "label": PACKS[p]["label"], "about": PACKS[p]["about"],
                       "always": p == SOFTWARE, "types": PACKS[p]["types"], "sections": PACKS[p]["sections"],
                       "requirements": PACKS[p]["requirements"]} for p in ORDER],
            "type_packs": {t: packs_of(t) for p in ORDER for t in PACKS[p]["types"]}}
