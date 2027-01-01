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
import re
import time

SOFTWARE = "software"

# A requirement is a program a pack needs, with how AOS finds it and how the user gets it. Keys:
#   name, label, why     what it is and why the pack wants it
#   find                 {"kind": "provider", "provider": name}  the provider's own command on PATH
#                        {"kind": "command", "cmd": "node", "version": ["--version"]}  a command on PATH
#                        {"kind": "module", "module": "playwright"}  importable in AOS's own interpreter
#                        {"kind": "browsers"}  a Chromium build under tools.playwright.browsers_path
#                        {"kind": "service", "url_key": "vgac.url", "path": "/api/health"}  a URL that answers
#                        {"kind": "tool", "tool": "unity"}  an existing tool of Settings, by its exe
#                        {"kind": "accelerator"}  tools.unity.accelerator answers, and what the project's settings say
#   link, command, after the download page, text to copy, and the step after installing
#   holds                task types (and checks) that wait without it; optional: work goes on without it
#   install              "playwright" for AOS's own extras: an Install button that asks for the folder first
#   locate               [{"key": "tools.unity.exe", "label": ..., "kind": "file"|"folder"}] the settings that
#                        say where it lives, for the Change and Browse buttons
#   when                 {"file": "package.json"}: only when the repo has that file (root or one level down)
#   open                 {"key": "vgac.exe", "label": "Open VGAC"}: a program the user may start from here
# Links are official download pages. A link left empty is shown without one rather than guessed.
CLAUDE_DOCS = "https://code.claude.com/docs/en/setup"
PLAYWRIGHT_DOCS = "https://playwright.dev/python/docs/intro"


def _req(name, label, why, find, link="", command="", after="", holds=(), optional=False, install="",
         locate=(), when=None, open=None):
    return {"name": name, "label": label, "why": why, "find": find, "link": link, "command": command,
            "after": after, "holds": list(holds), "optional": optional, "install": install,
            "locate": list(locate), "when": when, "open": open}


# One per agent CLI: shown only while the configured orchestrator, reviewer or a tier of a task type in use
# runs on that provider (requirements.status). The command checked is the provider's own cmd[0].
PROVIDER_REQUIREMENTS = {
    "claude": _req("claude-code", "Claude Code",
                   "Runs the orchestrator, the reviewer and the work sessions that are set to the claude provider.",
                   {"kind": "provider", "provider": "claude"}, link=CLAUDE_DOCS,
                   command="irm https://claude.ai/install.ps1 | iex",
                   after="Open a new terminal and run claude auth login to sign in, then press Check again.",
                   holds=["every task type set to a claude tier"]),
    "antigravity": _req("antigravity", "Antigravity",
                        "Runs the roles and tiers that are set to the antigravity provider (the agy command).",
                        {"kind": "provider", "provider": "antigravity"},
                        link="https://antigravity.google/download/",
                        after="Sign in with agy login, then press Check again.",
                        holds=["every task type set to an antigravity tier"]),
    "chatgpt": _req("codex-cli", "Codex CLI",
                    "Runs the roles and tiers that are set to the chatgpt provider (the codex command).",
                    {"kind": "provider", "provider": "chatgpt"}, link="https://github.com/openai/codex",
                    command="irm https://chatgpt.com/codex/install.ps1 | iex",
                    after="Sign in with codex login, then press Check again.",
                    holds=["every task type set to a chatgpt tier"]),
    "ollama": _req("ollama", "Ollama",
                   "Runs the local models that tiers set to the ollama provider use.",
                   {"kind": "provider", "provider": "ollama"}, link="https://ollama.com/download",
                   after="Start it from the Machine panel (AOS never starts it by itself), then press Check again.",
                   holds=["every task type set to an ollama tier"]),
}

WEB_PLAN_NOTES = """Split a screen change into a ui item and a visual-check item that depends on it, so the
screen is judged in a browser by another session than the one that built it. Put user-flow tests in e2e
items, one flow each. Route a package change to a dependency item and a schema change to a migration item
instead of folding them into a feature.
An item that adds sign-in, roles, payments, uploads, user content shown to other users or a new call to an
outside service says in its pass_mark who may do the action and what proves that others cannot."""
# Added to the web note only when the project has that task type (plan_notes_text).
SECURITY_REVIEW_NOTE = """A goal with any of these ends with one security-review item that depends on the items
that built them."""
SECURITY_REVIEW_TYPE = "security-review"

from .config import GAME_3D_PLAN_NOTES, GAME_PLAN_NOTES  # noqa: E402  (config does not import packs at module level)

PACKS = {
    "software": {
        "label": "Software",
        "about": "Ordinary code: features, fixes, tests, refactors, screens, reviews and build files. Always on.",
        "types": ["feature", "bugfix", "tests", "refactor", "design", "docs", "trivial", "debugging",
                  "code-review", "research", "build-config", "ui", "visual-check", "feature-review", "migration",
                  "dependency", "survey", "security-review"],
        "skills": {**{t: ["senior-fullstack-engineer"] for t in
                      ("feature", "bugfix", "refactor", "debugging", "tests", "code-review", "migration",
                       "dependency")},
                   "ui": ["senior-ux-engineer"], "survey": ["project-survey"]},
        "sections": [],
        "requirements": list(PROVIDER_REQUIREMENTS.values()),
    },
    "web": {
        "label": "Web",
        "about": "Web apps and sites: web skills for screens, visual checks and feature reviews.",
        "types": ["e2e"],
        "skills": {"visual-check": ["senior-ux-engineer"], "feature-review": ["product-reviewer"],
                   "e2e": ["qa-engineer"]},
        # Added to the orchestrator's brief while this pack is on (Engine._plan_body).
        "plan_notes": WEB_PLAN_NOTES,
        "sections": ["web"],
        "requirements": [
            _req("node", "Node.js and npm",
                 "Installs and runs this project's own packages, dev server and tests (it has a package.json).",
                 {"kind": "command", "cmd": "node", "version": ["--version"]},
                 link="https://nodejs.org/en/download", command="winget install OpenJS.NodeJS.LTS",
                 after="Open a new terminal so PATH updates, then press Check again.",
                 holds=["install and dev-server steps", "web checks"], when={"file": "package.json"}),
            _req("playwright-python", "Playwright for AOS",
                 "Lets AOS take screenshots of your app for visual checks. It lives in AOS's own Python, not your project.",
                 {"kind": "module", "module": "playwright"}, link=PLAYWRIGHT_DOCS,
                 command="python -m pip install playwright",
                 after="Then install a browser (Playwright Chromium) and press Check again.",
                 holds=["visual-check screenshots (the browser tool)"], optional=True, install="playwright"),
            _req("playwright-chromium", "Playwright Chromium",
                 "The browser AOS's Playwright drives. About 1 GB (Chromium, its headless build and ffmpeg), kept in the folder you choose, never on C: unasked.",
                 {"kind": "browsers"}, link=PLAYWRIGHT_DOCS,
                 command="python -m playwright install chromium",
                 after="Set PLAYWRIGHT_BROWSERS_PATH to your browsers folder first. Then press Check again.",
                 holds=["visual-check screenshots (the browser tool)"], optional=True, install="playwright",
                 locate=[{"key": "tools.playwright.browsers_path", "label": "Browsers folder", "kind": "folder"}]),
        ],
    },
    "game-unity": {
        "label": "Game (Unity)",
        "about": "A Unity game: scene and editor work, balance, and playtest-style checks. Adds the Unity settings.",
        "types": ["unity-scene", "unity-editor", "balance", "audio", "integration-check", "playtest", "scene-check",
                  "pillar-review", "triage"],
        "skills": {"unity-scene": ["unity-engineer"], "unity-editor": ["unity-engineer"],
                   "audio": ["comfyui-game-music"],
                   "build-config": ["unity-engineer"],
                   "balance": ["systems-balance-analyst"], "design": ["game-mechanics-designer"],
                   "ui": ["senior-ux-engineer"], "visual-check": ["art-director"],
                   "feature-review": ["game-playtester"],
                   # The play checks' own briefs carry the method (PLAY_BRIEF and the check's brief); the harness,
                   # QA and release-triage skills stay on demand through the reference files those briefs name.
                   "playtest": ["game-playtester"],
                   "scene-check": ["art-director"],
                   "pillar-review": ["game-mechanics-designer"]},
        # Added to the orchestrator's brief while this pack is on (Engine._plan_body).
        "plan_notes": GAME_PLAN_NOTES,
        # Files its tools write by themselves, put back like guard.revert_generated while the pack is on
        # (Engine._generated_globs). Unity names a solution file after the folder it is opened in.
        "generated": ["**/*.slnx"],
        "sections": ["unity"],
        "requirements": [
            _req("unity-editor", "Unity Editor",
                 "Compiles and tests the game headless, and runs editor work. It must be the version in ProjectSettings/ProjectVersion.txt.",
                 {"kind": "tool", "tool": "unity"}, link="https://unity.com/download",
                 after="Install the project's version in Unity Hub (Hub's Preferences set which drive editors go on), "
                       "then point AOS at the editors folder or the Unity.exe and press Check again.",
                 holds=["unity-editor", "batch checks that start with unity"],
                 locate=[{"key": "tools.unity.editors_dir", "label": "Editors folder", "kind": "folder"},
                         {"key": "tools.unity.exe", "label": "Unity.exe", "kind": "file"}]),
            _req("unity-accelerator", "Unity Accelerator",
                 "A cache of imported assets that Unity lanes, test shards and batch checks share, so each copy of "
                 "the project does not import everything again. Optional: AOS works without it.",
                 {"kind": "accelerator"},
                 link="https://docs.unity.com/en-us/engine/current/manual/assets-and-media/importing-caching-assets/unity-accelerator",
                 after="Install and start the Accelerator, put its address (host:port, port 10080 by default) here, "
                       "then press Check again. Turn on Cache Import Results in the project's Editor settings too: "
                       "from Unity 6.5 a new project has it off.",
                 optional=True,
                 locate=[{"key": "tools.unity.accelerator", "label": "Accelerator address", "kind": "text"}]),
        ],
    },
    "game-3d": {
        "label": "3D art (Blender, VGAC)",
        "about": "Real 3D models: concept references, VGAC-made characters, creatures and props, Blender clean-up, "
                 "rigs, first-person arms and grips. Adds the Blender and VGAC settings.",
        "types": ["asset-3d", "vgac", "art-2d"],
        # comfyui-game-art draws the concept references (a skill installed for the user, not bundled).
        "skills": {"vgac": ["vgac-unity-assets"], "asset-3d": ["blender-game-assets", "comfyui-game-art"],
                   # 3D characters, hands and held items: the geometry gate, the review set and the critic.
                   "visual-check": ["asset-review-3d"], "scene-check": ["asset-review-3d"]},
        "plan_notes": GAME_3D_PLAN_NOTES,
        "sections": ["blender", "vgac"],
        "requirements": [
            _req("blender", "Blender",
                 "Builds and renders 3D geometry headless for asset-3d items.",
                 {"kind": "tool", "tool": "blender"}, link="https://www.blender.org/download/",
                 after="Install it anywhere (or unpack the portable zip), then choose blender.exe here and press Check again.",
                 holds=["asset-3d"],
                 locate=[{"key": "tools.blender.exe", "label": "blender.exe", "kind": "file"}]),
            _req("vgac", "VGAC",
                 "Makes the game's creatures and props. It runs on this PC and AOS talks to its health URL.",
                 {"kind": "service", "url_key": "vgac.url", "path": "/api/health"},
                 after="Start VGAC, or set its program here so AOS can open it for you, then press Check again.",
                 holds=["vgac"],
                 locate=[{"key": "vgac.url", "label": "VGAC address", "kind": "text"},
                         {"key": "vgac.exe", "label": "VGAC program", "kind": "file"}],
                 open={"key": "vgac.exe", "label": "Open VGAC"}),
        ],
    },
    "narrative": {
        "label": "Story and text",
        "about": "Story, dialogue, shot lists and interface text.",
        "types": ["creative-writing", "storyboard", "copy"],
        "skills": {"creative-writing": ["narrative-designer"], "copy": ["narrative-designer"],
                   "storyboard": ["narrative-designer"]},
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


def is_3d_unity(project):
    """A Unity project set up for 3D: EditorSettings' default behaviour mode is 0 (3D), not 1 (2D). Unknown
    (no EditorSettings, as in a bare repo) counts as not 3D."""
    try:
        with open(os.path.join(project, "ProjectSettings", "EditorSettings.asset"), encoding="utf-8",
                  errors="replace") as f:
            m = re.search(r"m_DefaultBehaviorMode:\s*(\d+)", f.read())
    except OSError:
        return False
    return bool(m) and m.group(1) == "0"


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
    unity = tools.find_unity_project(repo)
    if unity is not None:
        found.add("game-unity")
        if is_3d_unity(os.path.join(repo, unity)):
            found.add("game-3d")        # a 3D game needs real models: suggest the 3D art pack with it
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


def plan_notes_text(name, task_types):
    """The planner note of one pack, stripped. The web note also tells the planner to end a goal with a
    security-review item, but only when the project's task types (a dict or a list of names) include that type."""
    body = (PACKS[name].get("plan_notes") or "").strip()
    if body and name == "web" and SECURITY_REVIEW_TYPE in task_types:
        body += "\n" + SECURITY_REVIEW_NOTE
    return body


def generated(active):
    """Globs of the files the tools of the packs in use rewrite by themselves."""
    return [g for p in ORDER if p in active for g in PACKS[p].get("generated", [])]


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
