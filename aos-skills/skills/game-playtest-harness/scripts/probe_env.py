#!/usr/bin/env python3
"""Probe a game project and print what a playtest harness needs to know.

Usage: python3 probe_env.py [PROJECT_ROOT] [--json] [--no-skeleton] [--max-depth N]

Read-only. Detects the engine from project files (Unity ProjectSettings/ProjectVersion.txt,
Godot project.godot, Unreal *.uproject, web package.json), lists the drivers and tools it
can see (engine binaries on PATH, MCP server packages/configs, test frameworks), finds test
suites and planning docs, derives where the game keeps local state, and prints a
.claude/playtest-profile.md skeleton to stdout for a human to finish. Standard library only.
"""
import argparse
import json
import os
import re
import shutil
import signal
import sys

if hasattr(signal, "SIGPIPE"):
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # quiet exit when piped to head

SKIP_DIRS = {
    ".git", ".hg", ".svn", "Library", "Temp", "Obj", "obj", "bin", "Build", "Builds",
    "Logs", "UserSettings", "node_modules", ".godot", ".import", "Intermediate", "Saved",
    "DerivedDataCache", "Binaries", ".venv", "venv", "__pycache__", "dist", ".next",
    ".beads", "_Recovery", "MemoryCaptures",
}

UNITY_PACKAGES_OF_INTEREST = {
    "com.coplaydev.unity-mcp": "driver: MCP for Unity (CoplayDev)",
    "com.ivanmurzak.unity.mcp": "driver: AI Game Developer Unity-MCP (IvanMurzak)",
    "com.gamelovers.mcp-unity": "driver: mcp-unity (CoderGamester)",
    "com.unity.ai.assistant": "driver: Unity AI Assistant (ships Unity's MCP server in some versions)",
    "com.unity.test-framework": "tests: Unity Test Framework (NUnit EditMode/PlayMode)",
    "com.unity.inputsystem": "input: Input System (InputTestFixture available to tests)",
    "com.unity.device-simulator.devices": "sizes: extra Device Simulator device definitions",
    "com.unity.purchasing": "money: Unity IAP (Editor uses a fake store)",
    "com.unity.multiplayer.playmode": "multiplayer: Multiplayer Play Mode (virtual players)",
    "com.unity.netcode.gameobjects": "multiplayer: Netcode for GameObjects",
    "com.unity.localization": "text: Localization tables",
    "com.unity.addressables": "content: Addressables",
    "com.google.firebase.auth": "accounts: Firebase Auth (credentials persist in the OS store)",
    "com.google.firebase.database": "state: Firebase Realtime Database (LevelDB persistence)",
    "com.google.firebase.firestore": "state: Cloud Firestore",
}

WEB_DEPS_OF_INTEREST = {
    "phaser": "engine: Phaser", "three": "engine: three.js", "pixi.js": "engine: PixiJS",
    "@babylonjs/core": "engine: Babylon.js", "babylonjs": "engine: Babylon.js",
    "playcanvas": "engine: PlayCanvas", "excalibur": "engine: Excalibur",
    "@playwright/test": "driver: Playwright test runner", "playwright": "driver: Playwright",
    "puppeteer": "driver: Puppeteer", "cypress": "driver: Cypress",
    "vitest": "tests: Vitest", "jest": "tests: Jest", "mocha": "tests: Mocha",
}

BINARIES = [
    "unity", "Unity", "unity-editor", "unityhub", "godot", "godot4", "Godot",
    "UnrealEditor", "UnrealEditor-Cmd", "RunUAT.sh", "RunUAT.bat", "dotnet", "node",
    "npx", "pnpm", "uv", "python3", "adb", "xcrun", "firebase",
]

ENV_VARS = ["UNITY_PATH", "UNITY_EDITOR", "GODOT_PATH", "GODOT", "UE_ROOT", "UE5_ROOT",
            "ANDROID_HOME", "PLAYWRIGHT_BROWSERS_PATH"]

DOC_PATTERNS = [
    (re.compile(r"prd", re.I), "product docs (PRD)"),
    (re.compile(r"epic", re.I), "product docs (epics)"),
    (re.compile(r"(^|[-_/])ux|experience|design\.md$", re.I), "UX / design"),
    (re.compile(r"style.?guide|art.?bible|design.?tokens", re.I), "style guide / tokens"),
    (re.compile(r"bible|lore|\btone\b|[-_]tone[-_.]|voice", re.I), "story bible / tone"),
    (re.compile(r"architect", re.I), "architecture"),
    (re.compile(r"deferred|known.?issues|known.?gaps", re.I), "known gaps"),
    (re.compile(r"audit|playtest", re.I), "prior audits"),
    (re.compile(r"sprint.?status|backlog", re.I), "status tracking"),
    (re.compile(r"gdd|game.?design", re.I), "game design doc"),
]


def walk(root, max_depth):
    root = os.path.abspath(root)
    base_depth = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, filenames in os.walk(root):
        depth = dirpath.count(os.sep) - base_depth
        dirnames[:] = [d for d in dirnames
                       if d in (".claude", ".github") or (d not in SKIP_DIRS and not d.startswith("."))]
        if depth >= max_depth:
            dirnames[:] = []
        yield dirpath, dirnames, filenames


def read(path, limit=400_000):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def rel(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def detect_unity(root, info):
    pv = os.path.join(root, "ProjectSettings", "ProjectVersion.txt")
    if not os.path.isfile(pv):
        return False
    m = re.search(r"m_EditorVersion:\s*(\S+)", read(pv))
    info["engines"].append({"engine": "unity", "version": m.group(1) if m else "unknown",
                            "evidence": "ProjectSettings/ProjectVersion.txt"})
    ps = read(os.path.join(root, "ProjectSettings", "ProjectSettings.asset"))
    ident = {}
    for key in ("companyName", "productName"):
        mm = re.search(r"^\s*%s:\s*(.*)$" % key, ps, re.M)
        if mm:
            ident[key] = mm.group(1).strip()
    mm = re.search(r"applicationIdentifier:\s*\n((?:\s+\S+:\s*\S*\n)+)", ps)
    if mm:
        ids = dict(re.findall(r"(\S+):\s*(\S*)", mm.group(1)))
        ident["applicationIdentifier"] = {k: v for k, v in ids.items() if v}
    info["unity_identity"] = ident
    manifest = os.path.join(root, "Packages", "manifest.json")
    try:
        deps = json.loads(read(manifest)).get("dependencies", {})
    except (ValueError, AttributeError):
        deps = {}
    for name, ver in sorted(deps.items()):
        if name in UNITY_PACKAGES_OF_INTEREST:
            info["packages"].append({"name": name, "version": ver, "meaning": UNITY_PACKAGES_OF_INTEREST[name]})
        elif "mcp" in name.lower():
            info["packages"].append({"name": name, "version": ver, "meaning": "driver: an MCP bridge package"})
    # Firebase shipped as plugins/dlls rather than UPM packages
    fb = os.path.join(root, "Assets", "Firebase")
    if os.path.isdir(fb):
        info["packages"].append({"name": "Assets/Firebase", "version": "(plugin folder)",
                                 "meaning": "accounts/state: Firebase Unity SDK installed as plugins"})
    ebs = read(os.path.join(root, "ProjectSettings", "EditorBuildSettings.asset"))
    scenes = re.findall(r"enabled:\s*(\d)\s*\n\s*path:\s*(\S+)", ebs)
    info["scenes"] = [{"path": p, "enabled": e == "1"} for e, p in scenes]
    return True


def detect_godot(root, info):
    pg = os.path.join(root, "project.godot")
    if not os.path.isfile(pg):
        return False
    text = read(pg)
    feats = re.search(r'config/features\s*=\s*PackedStringArray\(([^)]*)\)', text)
    name = re.search(r'config/name\s*=\s*"([^"]*)"', text)
    main = re.search(r'run/main_scene\s*=\s*"([^"]*)"', text)
    ver = "unknown"
    if feats:
        vs = re.findall(r'"(\d+\.\d+)"', feats.group(1))
        ver = vs[0] if vs else ver
    info["engines"].append({"engine": "godot", "version": ver, "evidence": "project.godot"})
    if name:
        info["godot_identity"] = {"config/name": name.group(1)}
    if main:
        info["scenes"] = [{"path": main.group(1), "enabled": True, "note": "run/main_scene"}]
    for addon, meaning in (("gut", "tests: GUT (gut_cmdln.gd)"), ("gdUnit4", "tests: gdUnit4"),
                           ("godot_mcp", "driver: Godot MCP addon")):
        if os.path.isdir(os.path.join(root, "addons", addon)):
            info["packages"].append({"name": "addons/" + addon, "version": "", "meaning": meaning})
            if addon == "gut":
                info["suites"].append({"kind": "godot GUT", "where": "addons/gut",
                                       "command": "godot --headless --path . -s res://addons/gut/gut_cmdln.gd "
                                                  "-gdir=res://test -gjunit_xml_file=<out.xml> -gexit"})
            elif addon == "gdUnit4":
                info["suites"].append({"kind": "godot gdUnit4", "where": "addons/gdUnit4",
                                       "command": "gdUnit4 CLI with --headless --ignoreHeadlessMode (see engines reference)"})
    return True


def detect_unreal(root, info):
    found = False
    for f in os.listdir(root):
        if f.endswith(".uproject"):
            found = True
            try:
                data = json.loads(read(os.path.join(root, f)))
            except ValueError:
                data = {}
            info["engines"].append({"engine": "unreal", "version": data.get("EngineAssociation", "unknown"),
                                    "evidence": f})
            for p in data.get("Plugins", []) or []:
                if p.get("Enabled"):
                    n = p.get("Name", "")
                    meaning = "driver: MCP plugin" if "mcp" in n.lower() else "plugin"
                    if "test" in n.lower() or "gauntlet" in n.lower() or "automation" in n.lower():
                        meaning = "tests: automation plugin"
                    info["packages"].append({"name": n, "version": "", "meaning": meaning})
            info["suites"].append({"kind": "unreal automation", "where": f,
                                   "command": 'UnrealEditor "%s" -Game -ExecCmds="Automation RunTests <filter>;Quit"' % f})
    return found


def detect_web(root, info):
    pj = os.path.join(root, "package.json")
    if not os.path.isfile(pj):
        return False
    try:
        data = json.loads(read(pj))
    except ValueError:
        return False
    deps = {}
    for k in ("dependencies", "devDependencies"):
        deps.update(data.get(k, {}) or {})
    engine_hits = [n for n in deps if WEB_DEPS_OF_INTEREST.get(n, "").startswith("engine:")]
    for n in sorted(deps):
        if n in WEB_DEPS_OF_INTEREST:
            info["packages"].append({"name": n, "version": deps[n], "meaning": WEB_DEPS_OF_INTEREST[n]})
    scripts = data.get("scripts", {}) or {}
    for k, v in scripts.items():
        if re.search(r"test|e2e|dev|start|serve|preview", k):
            info["suites"].append({"kind": "npm script", "where": "package.json", "command": "npm run " + k,
                                   "detail": v})
    if engine_hits or any(WEB_DEPS_OF_INTEREST.get(n, "").startswith("driver:") for n in deps):
        info["engines"].append({"engine": "web", "version": ", ".join(engine_hits) or "unknown",
                                "evidence": "package.json"})
        return True
    info["notes"].append("package.json present but no known game engine dependency; may be tooling only.")
    return False


def find_suites_and_docs(root, info, max_depth):
    for dirpath, _dirs, files in walk(root, max_depth):
        for f in files:
            full = os.path.join(dirpath, f)
            r = rel(root, full)
            low = f.lower()
            if low.endswith(".csproj"):
                text = read(full, 60_000)
                fw = [n for n in ("xunit", "nunit", "mstest") if re.search(n, text, re.I)]
                if fw:
                    info["suites"].append({"kind": "dotnet " + "/".join(fw), "where": r,
                                           "command": "dotnet test " + r})
            elif low.endswith(".asmdef"):
                text = read(full, 20_000)
                if "UNITY_INCLUDE_TESTS" in text or "TestRunner" in text or "nunit.framework" in text:
                    plat = "EditMode" if re.search(r'"includePlatforms"\s*:\s*\[\s*"Editor"', text) else "PlayMode or EditMode"
                    info["suites"].append({"kind": "unity test assembly (%s)" % plat, "where": r,
                                           "command": "Unity -runTests -batchmode -projectPath . -testPlatform %s -testResults <out.xml>"
                                           % ("EditMode" if plat == "EditMode" else "<EditMode|PlayMode>")})
            elif low in ("playwright.config.ts", "playwright.config.js", "playwright.config.mjs"):
                info["suites"].append({"kind": "playwright", "where": r, "command": "npx playwright test"})
            elif low == ".gutconfig.json" and not any(x["kind"] == "godot GUT" for x in info["suites"]):
                info["suites"].append({"kind": "godot GUT", "where": r,
                                       "command": "godot --headless -s res://addons/gut/gut_cmdln.gd -gexit"})
            elif low in ("pytest.ini", "conftest.py") or (low == "pyproject.toml" and "pytest" in read(full, 30_000)):
                info["suites"].append({"kind": "pytest", "where": r, "command": "python3 -m pytest"})
            elif low == "playtest-profile.md":
                info["profile"] = r
            elif low in (".mcp.json",) or (low == "settings.json" and ".claude" in r):
                try:
                    servers = json.loads(read(full)).get("mcpServers", {})
                    for s in servers:
                        info["mcp_servers"].append({"name": s, "config": r})
                except (ValueError, AttributeError):
                    pass
            is_doc = low.endswith(".md") or (low.endswith((".yaml", ".yml")) and "status" in low)
            if is_doc and not f.startswith(".") and "/skills/" not in "/" + r:
                for rx, label in DOC_PATTERNS:
                    if rx.search(r):
                        info["docs"].setdefault(label, [])
                        if len(info["docs"][label]) < 8:
                            info["docs"][label].append(r)
                        break
            if low in ("claude.md", "agents.md", "readme.md") and dirpath == root:
                info["agent_docs"].append(r)


def detect_tools(info):
    for b in BINARIES:
        p = shutil.which(b)
        if p:
            info["tools"].append({"name": b, "path": p})
    for v in ENV_VARS:
        if os.environ.get(v):
            info["tools"].append({"name": "$" + v, "path": os.environ[v]})
    home_cfg = os.path.expanduser("~/.claude.json")
    if os.path.isfile(home_cfg):
        try:
            data = json.loads(read(home_cfg, 5_000_000))
            names = set((data.get("mcpServers") or {}).keys())
            for proj in (data.get("projects") or {}).values():
                names.update((proj.get("mcpServers") or {}).keys())
            for n in sorted(names):
                info["mcp_servers"].append({"name": n, "config": "~/.claude.json"})
        except (ValueError, AttributeError):
            pass


def persistence_hints(info):
    hints = []
    ident = info.get("unity_identity") or {}
    c, p = ident.get("companyName", "<Company>"), ident.get("productName", "<Product>")
    ids = ident.get("applicationIdentifier") or {}
    bundle = next(iter(ids.values()), "<bundle id>")
    if any(e["engine"] == "unity" for e in info["engines"]):
        hints += [
            "PlayerPrefs, Windows Editor: HKCU\\Software\\Unity\\UnityEditor\\%s\\%s" % (c, p),
            "PlayerPrefs, Windows Player: HKCU\\Software\\%s\\%s" % (c, p),
            "PlayerPrefs, macOS: ~/Library/Preferences/%s.plist (bundle id; check Editor naming)" % bundle,
            "PlayerPrefs, Linux: ~/.config/unity3d/%s/%s" % (c, p),
            "persistentDataPath, Windows: %%userprofile%%\\AppData\\LocalLow\\%s\\%s" % (c, p),
            "persistentDataPath, macOS Editor: ~/Library/Application Support/%s/%s" % (c, p),
        ]
        if any("firebase" in x["name"].lower() or "Firebase" in x["name"] for x in info["packages"]):
            hints += [
                "Firebase Auth (desktop/Editor): OS credential store, Windows target like %s.firebase.auth/<app>[n]; "
                "macOS Keychain; Linux libsecret. Clearing PlayerPrefs does NOT sign the user out." % bundle,
                "Firebase Database/Firestore persistence: LevelDB dir with a LOCK file shared by every Editor on the "
                "same Firebase project; two Editors at once can crash the second.",
            ]
        hints.append("All of the above are keyed by company/product/bundle id, not project path: two Editors or an "
                     "Editor plus a desktop build share them.")
    if any(e["engine"] == "godot" for e in info["engines"]):
        hints.append("Godot: saves live under user:// (per-OS location: see the Godot docs for your version).")
    if any(e["engine"] == "web" for e in info["engines"]):
        hints.append("Web: localStorage / IndexedDB per origin; a fresh browser context gives a clean slate.")
    if any(e["engine"] == "unreal" for e in info["engines"]):
        hints.append("Unreal: SaveGame slots and config under the project's Saved/ folder in the Editor; "
                     "check the profile for packaged-build locations.")
    info["persistence"] = hints


def skeleton(info, root):
    eng = info["engines"][0] if info["engines"] else {"engine": "other", "version": "unknown"}
    name = (info.get("unity_identity") or {}).get("productName") or \
        (info.get("godot_identity") or {}).get("config/name") or os.path.basename(os.path.abspath(root))
    drivers = [x["meaning"].split(": ", 1)[1] for x in info["packages"] if x["meaning"].startswith("driver")]
    drivers += ["MCP server '%s' (%s)" % (m["name"], m["config"]) for m in info["mcp_servers"]]
    entry = next((s["path"] for s in info.get("scenes", []) if s.get("enabled")), "")
    lines = [
        "# Playtest profile: %s" % name,
        "profile-version: 1",
        "<!-- Skeleton printed by probe_env.py. Every line marked TODO needs a human or a discovery pass. -->",
        "",
        "## Engine and launch",
        "- engine: %s (%s)" % (eng["engine"], eng["version"]),
        "- driver: %s" % ("; ".join(drivers) if drivers else "TODO (no driver detected: static trace only until one is set up)"),
        "- entry: %s  TODO confirm why this is the start scene/level/URL" % (entry or "TODO"),
        "- sizes: TODO phone/tablet resolutions and the method to set them (helper, PlayModeWindow API, Device Simulator, --resolution, viewport)",
        "- accounts: TODO test sign-in method; environments that must never be touched",
        "- money: %s" % ("Unity IAP detected: Editor fake store; TODO sandbox rules for device builds"
                         if any(x["name"] == "com.unity.purchasing" for x in info["packages"]) else "TODO how purchases behave in test builds; never real money"),
        "",
        "## Rigging and state",
        "- rigged scenarios: TODO (dev menus, debug scenes, seeds, cheat commands)",
        "- persistence keys: TODO key prefixes for fresh-device vs veteran",
    ]
    for h in info["persistence"]:
        lines.append("  - %s" % h)
    lines += [
        "- reset recipe: TODO exact steps for a clean slate (prefs, save files, auth sign-out, caches)",
        "",
        "## Tests and gates",
    ]
    if info["suites"]:
        for s in info["suites"][:20]:
            lines.append("- suite: `%s`  (%s; %s)  baseline count: TODO" % (s["command"], s["kind"], s["where"]))
    else:
        lines.append("- suites: TODO none detected")
    lines += [
        "- gate: TODO what must be green before 'done'",
        "- do-not-run: TODO generators or scripts that overwrite assets",
        "",
        "## Source of truth",
    ]
    for label in ("product docs (PRD)", "product docs (epics)", "game design doc", "UX / design",
                  "story bible / tone", "style guide / tokens", "architecture", "known gaps",
                  "prior audits", "status tracking"):
        vals = info["docs"].get(label)
        lines.append("- %s: %s" % (label, ", ".join(vals) if vals else "TODO"))
    if info["agent_docs"]:
        lines.append("- agent rules: %s (read before acting)" % ", ".join(info["agent_docs"]))
    lines += [
        "",
        "## Report conventions",
        "- report folder and naming: TODO (default: <docs folder>/<role>-audit-<YYYY-MM-DD>.md)",
        "- ID prefixes per role: TODO",
        "- severity vocabulary: TODO (default: S1-S4 from the harness report-format reference)",
        "",
        "## Modes and surfaces",
    ]
    if info.get("scenes"):
        for s in info["scenes"][:40]:
            lines.append("- %s%s: TODO what the player does here" % (s["path"], "" if s.get("enabled", True) else " (disabled in build)"))
    else:
        lines.append("- TODO one line per mode/screen with the file behind it")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root", nargs="?", default=".", help="project root (default: current directory)")
    ap.add_argument("--json", action="store_true", help="print the findings as JSON instead of text")
    ap.add_argument("--no-skeleton", action="store_true", help="omit the profile skeleton")
    ap.add_argument("--max-depth", type=int, default=7, help="directory depth for the file scan (default 7)")
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print("not a directory: %s" % root, file=sys.stderr)
        return 2
    info = {"root": root, "engines": [], "packages": [], "tools": [], "mcp_servers": [], "suites": [],
            "docs": {}, "agent_docs": [], "notes": [], "profile": None}
    for fn in (detect_unity, detect_godot, detect_unreal, detect_web):
        try:
            fn(root, info)
        except OSError as exc:
            info["notes"].append("%s failed: %s" % (fn.__name__, exc))
    find_suites_and_docs(root, info, args.max_depth)
    detect_tools(info)
    persistence_hints(info)
    if args.json:
        print(json.dumps(info, indent=2))
        return 0
    print("== probe_env: %s" % root)
    print("profile: %s" % (info["profile"] or "none found (expected .claude/playtest-profile.md)"))
    print("\n-- engine")
    for e in info["engines"] or [{"engine": "not detected", "version": "", "evidence": ""}]:
        print("  %s %s  [%s]" % (e["engine"], e["version"], e["evidence"]))
    print("\n-- packages / plugins that matter")
    for p in info["packages"] or [{"name": "(none)", "version": "", "meaning": ""}]:
        print("  %-40s %-20s %s" % (p["name"], p["version"], p["meaning"]))
    print("\n-- tools on PATH / env")
    for t in info["tools"] or [{"name": "(none)", "path": ""}]:
        print("  %-18s %s" % (t["name"], t["path"]))
    print("\n-- MCP servers configured (names only; confirm the live tool list in-session)")
    for m in info["mcp_servers"] or [{"name": "(none found in project or ~/.claude.json)", "config": ""}]:
        print("  %s  %s" % (m["name"], m["config"]))
    print("\n-- test suites")
    for s in info["suites"] or [{"kind": "(none)", "where": "", "command": ""}]:
        print("  %-34s %s\n      %s" % (s["kind"], s["where"], s["command"]))
    print("\n-- docs")
    for k, v in sorted(info["docs"].items()):
        print("  %s: %s" % (k, ", ".join(v)))
    if info["agent_docs"]:
        print("  agent rules: %s" % ", ".join(info["agent_docs"]))
    print("\n-- local state (where fresh-device vs veteran lives)")
    for h in info["persistence"] or ["(engine unknown)"]:
        print("  " + h)
    for n in info["notes"]:
        print("note: " + n)
    if not args.no_skeleton:
        print("\n-- profile skeleton (save as .claude/playtest-profile.md after filling the TODOs)\n")
        print(skeleton(info, root))
    return 0


if __name__ == "__main__":
    sys.exit(main())
