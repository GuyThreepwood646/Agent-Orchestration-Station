"""Configuration: providers, orchestrator, task types, limits, batching.

Stored as JSON at <repo>/.aos/config.json. Missing keys are filled from DEFAULTS,
so an older file keeps working when new settings are added.
"""
import copy
import json
import os
import re
import threading

from . import funsheet

_SAVE_LOCK = threading.RLock()
# Settings revisions are "<this run>-<count>", so a page loaded before AOS restarted never matches.
_RUN = os.urandom(4).hex()

def _tt(default, cheap, mid, top, report=False, cpu=1, ram=1.0, about="", **extra):
    """A task type entry. A tier is a Claude model name, or a (provider, model) pair. extra: keys such
    as needs_service, max_running, report_commands and timeout_minutes (see the vgac type)."""
    pick = lambda m: {"provider": m[0], "model": m[1]} if isinstance(m, tuple) else {"provider": "claude", "model": m}
    tt = {"default_tier": default, "cpu": cpu, "ram_gb": ram, "vram_gb": 0, "about": about,
          "tiers": {"cheap": pick(cheap), "mid": pick(mid), "top": pick(top)}}
    if report:
        tt["produces"] = "report"
    tt.update(extra)
    return tt


# How a vgac session paces its builds. Earlier texts are kept so a saved brief that still has one is moved
# to the current one (Config, loaded_version < 7): version 5 and before built one at a time, version 6
# waited on all the builds inside the session.
VGAC_QUEUE_OLD = """- VGAC builds one asset at a time, about 15 to 30 minutes each. Wait for each build with the helper and
  fix failed checks as the skill says; do not start several at once.
"""
VGAC_QUEUE_V6 = """- VGAC has two graphics cards and queues jobs on each, so start every asset this item lists before waiting
  on any: one `vgac.py make` per asset, all of them up front (the approved list is your yes for all of them).
  Then wait on all their ids together (`vgac.py wait <id> <id> ...`) and fix failed checks as the skill says,
  while the others keep building. A build takes about 15 to 30 minutes, and several run at once.
"""
VGAC_QUEUE = """- VGAC has two graphics cards and queues jobs on each, so start every asset this item lists before waiting
  on any: one `vgac.py make` per asset, all of them up front (the approved list is your yes for all of them).
- Then do not wait for the builds yourself: end your turn with one line `VGAC_WAIT: <asset id> <asset id> ...`
  naming every build still running. AOS watches VGAC and continues this conversation when a build stops on
  a problem or all of them finish, with each build's state. A build takes about 15 to 30 minutes.
- When you are continued, fix the builds that stopped as the skill says, and end with `VGAC_WAIT:` again
  while any are still running. Write the report only when every build is finished.
"""
VGAC_QUEUE_PREVIOUS = (VGAC_QUEUE_OLD, VGAC_QUEUE_V6)
VGAC_ABOUT_OLD = ("New textured, rigged or animated 3D assets (creatures, characters, props, items, vehicles, "
                  "buildings, plants, textures) made with VGAC; one at a time")
VGAC_ABOUT = ("New textured, rigged or animated 3D assets (creatures, characters, props, items, vehicles, "
              "buildings, plants, textures) made with VGAC; each item queues all its assets at once")

# Planner notes: what the orchestrator should know to choose a task type and plan its items. A plan
# includes a type's notes only when the type is in use for the project (see plan_needs), so a project
# without Unity, Blender or VGAC pays nothing for them. Before task_types_version 9 this was guidance
# 10 of the plan brief.
VGAC_PLAN_NOTES = """a new look that is organic, textured, rigged or animated: creatures, characters, NPCs,
weapons, held items, props with character, vehicles, buildings, plants, tileable textures. One asset
list per item; it changes no repo files itself and reports what it made.
Chain 3D work: a vgac item makes a creature, then a unity-editor item wires its prefab into the game and
tests it (copy the asset names and what uses them into its description). When a plan has no such item, AOS
adds one after the vgac item reports. All of a game's assets go in its one VGAC project, sorted into the
game's own art folders: say in the vgac item what each asset is in the game, not where to put files.
While a mechanic is still changing, use Unity primitives or a Blender blockout; plan vgac work only
once the design is settled (each VGAC build takes 15 to 30 minutes of GPU time, one at a time)."""
# VGAC_PLAN_NOTES before task_types_version 24, when it did not say what VGAC is bad at.
VGAC_PLAN_NOTES_V23 = VGAC_PLAN_NOTES
VGAC_PLAN_NOTES = VGAC_PLAN_NOTES + """
Thin, folded or finely branching shapes (draped cloth, bonsai, chandeliers) often fail its mesh checks: plan
those as asset-3d."""
# VGAC_PLAN_NOTES before task_types_version 34, when it did not start from concept references or keep
# carried things off the body.
VGAC_PLAN_NOTES_V33 = VGAC_PLAN_NOTES
VGAC_PLAN_NOTES = VGAC_PLAN_NOTES + """
A vgac item depends on the concept item for its assets and starts each from the approved front picture.
Carried things VGAC does not recognise (anything but weapons, shields, bags, hats, helmets, crowns, lanterns,
torches) are their own prop_rigid assets that get a Grip socket in an asset-3d item, never painted into the
hand. Its finger bones are capped: first-person arms and hand close-ups are asset-3d."""
VGAC_PLAN_NOTES_V9 = """a new look that is organic, textured, rigged or animated: creatures, characters, NPCs,
weapons, held items, props with character, vehicles, buildings, plants, tileable textures. One asset
list per item; it changes no repo files itself and reports what it made.
Chain 3D work: a vgac item makes a creature, then a unity-scene or unity-editor item wires its prefab
into the game (copy the asset names and prefab paths into its description).
While a mechanic is still changing, use Unity primitives or a Blender blockout; plan vgac work only
once the design is settled (each VGAC build takes 15 to 30 minutes of GPU time, one at a time)."""
ASSET_3D_PLAN_NOTES_V23 = """Blender: geometry where the numbers are the spec (modular kit pieces on a
grid, greybox blockouts, collision meshes, simple geometric props) and edits to a mesh that exists
(pivot, scale, decimate, UVs), plus preview renders and icons."""
ASSET_3D_PLAN_NOTES = ASSET_3D_PLAN_NOTES_V23 + """ The pass_mark of a prop the player
sees asks for a preview render from the distance and eye height it is seen at in the game: a close-up hides
detail too small to read there."""
# ASSET_3D_PLAN_NOTES before task_types_version 34, when Blender was for measured geometry only.
ASSET_3D_PLAN_NOTES_V33 = ASSET_3D_PLAN_NOTES
ASSET_3D_PLAN_NOTES = ASSET_3D_PLAN_NOTES + """
Also real meshes with the blender-game-assets skill: first-person arms (finger bones, grip poses, hand
sockets), MPFB2 human bases, Grip sockets on held items, and clean-up of generated meshes (scale, facing,
triangle budget, sockets). The concept pictures they are checked against come from an art-2d item, not from
here. The description has a line `concept: docs/look/concept/<name>/` naming the concept folder. Never a character or hand from primitives: without references it reports them missing."""
# The version 34 text of the notes, kept so a saved copy of it is renewed by the 35 step.
ASSET_3D_PLAN_NOTES_V34 = ASSET_3D_PLAN_NOTES_V33 + """
Also real meshes with the blender-game-assets skill: first-person arms (finger bones, grip poses, hand
sockets), MPFB2 human bases, Grip sockets on held items, and clean-up of generated meshes (scale, facing,
triangle budget, sockets). And concept items: reference pictures with the comfyui-game-art skill (the
session asks for ComfyUI and a GPU). Never a character or hand from primitives: without references it
reports them missing."""
ASSET_3D_ABOUT_V33 = ("Measured or edited 3D geometry as Blender scripts (kit pieces, blockouts, collision meshes, "
                      "mesh fixes, renders), checked by a headless Blender render")
ASSET_3D_ABOUT_V34 = ("Headless Blender work: measured geometry (kit pieces, blockouts, collision), clean-up, rigging "
                      "and sockets on generated meshes, first-person arms with grip poses, and concept reference "
                      "pictures; checked by a headless Blender render")
ASSET_3D_ABOUT = ("Headless Blender work: measured geometry (kit pieces, blockouts, collision), clean-up, rigging "
                  "and sockets on generated meshes, first-person arms with grip poses; checked by a headless "
                  "Blender render")
# Added to the asset-3d planner notes while task_types.asset-3d.method_by_shape is on (off until the Blender
# trial). Nothing in AOS switches the method itself: the planner writes the fallback line into the item.
METHOD_BY_SHAPE_NOTE = """Choose by shape (this overrides other notes here on vgac or asset-3d): measured or
hard-edged shapes (a crate, a fence) are asset-3d, a Blender script; solid organic shapes (a tree, a rock) are vgac,
or asset-3d if this plan has no vgac type. Piles, netting, cloth and paper (a rope pile) get one retry, then another
method: the description of such an item has the line `fallback: if the one retry fails too, you may switch to <the
other method>`."""
# 2D art (task type art-2d): concept sheets, key art, icons and other pictures that are not a 3D model. Its items
# have no mesh rules: a picture is required, and the art bible and the approved direction pictures are the judge.
ART_2D_ABOUT = ("2D art that is not a 3D model: concept sheets, key art, icons and other pictures, each saved into "
                "the project and checked against the art bible and the approved direction")
ART_2D_PLAN_NOTES = """2D art: concept sheets, key art, icons and other pictures that are not a 3D model. Make each one as an
art-2d item, never as asset-3d (an asset-3d item is a mesh and gets the geometry gate). The pass mark names the
picture file it saves and what it shows. A concept sheet for a 3D asset is an art-2d item too, and the asset-3d
item that builds the model after it depends on it. Its description has a line `concept: docs/look/concept/<name>/`
naming the folder its pictures go in."""
# Before task_types_version 36, the art notes did not ask for a kind: line, which the owner's past verdicts are
# filtered by (aos/verdicts.py). The _V35 texts are renewed by the 36 step.
KIND_NOTE = """
Each item's description has a line `kind: <character|hands|item|prop|building|vehicle|plant>` for what it makes."""
VGAC_PLAN_NOTES_V35 = VGAC_PLAN_NOTES
VGAC_PLAN_NOTES = VGAC_PLAN_NOTES + KIND_NOTE
ASSET_3D_PLAN_NOTES_V35 = ASSET_3D_PLAN_NOTES
ASSET_3D_PLAN_NOTES = ASSET_3D_PLAN_NOTES + KIND_NOTE
ART_2D_PLAN_NOTES_V35 = ART_2D_PLAN_NOTES
ART_2D_PLAN_NOTES = ART_2D_PLAN_NOTES + """
Each item's description has a line `kind: <character|hands|item|prop|building|vehicle|plant>` for what it
pictures, or `kind: art-2d` for none of these (an icon, key art)."""
# Before task_types_version 24, debugging and ui had no notes. Before task_types_version 28, debugging had only
# the first sentence below: DEBUGGING_PLAN_NOTES_V27 is that text, and a stored copy of it is renewed by the 28 step.
DEBUGGING_PLAN_NOTES_V27 = """when the cause is unknown, ask for a logged reason on every silent early return on the
failing path, and the cause named from that log, before any fix."""
DEBUGGING_PLAN_NOTES = DEBUGGING_PLAN_NOTES_V27 + (
    " When the failing path needs a running app or engine, plan two items: this one adds the reading, a run item "
    "(depends_on it) produces it, and only then a bugfix.")
# The debugging brief (task_types_version 28): the cause is the deliverable, and a fix without a proven cause is
# not done. A brief the owner wrote stays; an empty one gets this.
DEBUGGING_BRIEF = """## How debugging work runs here
- The deliverable is the cause, proven, then the fix. A fix without a proven cause is not done.
- Proof is a reading: a log line, a failing test or a picture that shows the fault, and the same reading showing it gone or, when you cannot run it here, the exact reading the next run must show.
- If you cannot run the failing path here, do not guess a fix. Add the logging or the failing test that will name the cause on the next run, and report STATUS: complete with 'CAUSE: not proven; the next run of <what> will show <which line>'. That is a finished item of this type.
- Report: CAUSE: <one sentence> at file:line, the reading that proves it, why earlier fixes of this fault missed it (or 'none tried'), then the usual lines."""
UI_PLAN_NOTES = """for a text on screen, list every place it comes from and every state it shows in. A key or button
it names is read from the input bindings, never typed in."""
UNITY_SCENE_PLAN_NOTES = """Unity work an agent can do by editing text: C# (game code and editor
scripts), and small edits to scenes or assets in their text form. It cannot run Unity, so its pass_mark
must not need Unity to have run (no "the generator created X", no "the audit prints 0 problems").
So a story that adds an editor generator is two items: a unity-scene item that writes the code and the
generator, then a unity-editor item (depends_on it) that runs the generator and the audit and commits
what they make. Never ask a unity-scene item to run Unity."""
# Before task_types_version 37 the unity-scene notes did not say where new game logic goes.
UNITY_SCENE_PLAN_NOTES_V36 = UNITY_SCENE_PLAN_NOTES
# Route 1 (Phase D3): new game logic goes where `dotnet test` reaches it without Unity, so its checks need no Unity
# seat and can run first, or on another machine. Only the types that write Unity game code carry it.
UNITY_SCENE_PLAN_NOTES = UNITY_SCENE_PLAN_NOTES + """
New game logic (rules, numbers, state that is not drawing or input) goes in an assembly with No Engine
References, with `dotnet test` tests; its pass_mark names those tests. Existing code that uses Unity is not
moved unless the item asks for that move."""
UNITY_SCENE_BRIEF = """## Where game logic goes
- New game logic (rules, numbers, state, anything that is not drawing, input or scene wiring) goes in an assembly whose .asmdef has No Engine References ("noEngineReferences": true), so it builds and tests without Unity.
- Test it with `dotnet test`: plain NUnit tests in a test project beside it, no UnityEngine. A MonoBehaviour only passes input and Unity data in and shows the result.
- Do not move existing code that uses Unity into such an assembly unless your item asks for that move. Name it in your report as a candidate instead."""
UNITY_EDITOR_PLAN_NOTES = """anything that needs Unity itself to run: running editor generators and
menus, creating prefabs, ScriptableObject assets, Animator controllers, Addressables entries and
anything with Unity-made ids (NetworkObject hashes, guids), importing models, editor audits and EditMode
tests. One runs at a time in a persistent copy of the project. Its files list must
cover what the generators write (for example Assets/Game/Art/Fauna/**)."""

E2E_PLAN_NOTES = """end-to-end tests that drive the running app in a browser: write or fix them. One user flow
per item (sign in, add to cart, change a setting), with stable selectors (roles, labels, test ids) and no
fixed sleeps (wait for the element or the response). It runs against the worktree's own dev server and may
check a flow by hand with browse.py before it writes the test."""
MIGRATION_PLAN_NOTES = """database schema and data migrations. One migration per item, and the item's files claim the
migrations folder, because migration numbers and order collide when two are written at once (one runs at a
time). A data migration says in its description how it is undone."""
DEPENDENCY_PLAN_NOTES = """adding, upgrading or removing a package. One package, or one coordinated group (a framework
and its plugins), per item, and the description says why. The item claims the manifest and lockfiles, so
two never run at once. It may run only the package manager's lock-updating commands; the batch's tests
are what prove the change works, so do not ask it to run a long test suite itself."""

# The vgac brief before task_types_version 10, when a session chose or made the VGAC project itself and
# AOS watched only Assets/VGAC. A saved brief that still is this text moves to VGAC_BRIEF.
VGAC_BRIEF_V9 = """## How VGAC work runs here
- Use VGAC only through the vgac-unity-assets skill's helper (`python -X utf8 <skill dir>/scripts/vgac.py ...`).
  It is the one command you may run besides reading. You change no files in your worktree yourself.
- This item's description is the approved asset list: make exactly those assets, at the sizes, looks and
  moves it gives. Anything it leaves open, decide from the game's existing art and say what you chose.
- The game's VGAC project must be linked to the main project folder, {repo}, never to your worktree
  (`vgac.py projects`, then `project-unity`). Hand off then imports each asset there by itself; when the
  Unity Editor has it open, the import waits in Assets/VGAC/<Name>/_incoming/ until the Editor takes it.
- Do not wire assets into scenes, prefabs or code: a separate unity-scene item does that after you.
""" + VGAC_QUEUE + """- Report, per asset: what was made, its VGAC asset id, the prefab path under Assets, the Animator
  parameters and sockets it has, every check that failed and what you did, and what you did not verify.
  End with the list of new files under Assets that the user must commit (VGAC writes them into the main
  project directly).
"""
VGAC_BRIEF = """## How VGAC work runs here
- Use VGAC only through the vgac-unity-assets skill's helper (`python -X utf8 <skill dir>/scripts/vgac.py ...`).
  It is the one command you may run besides reading. You change no files in your worktree yourself.
- This item's description is the approved asset list: make exactly those assets, at the sizes, looks and
  moves it gives. Anything it leaves open, decide from the game's existing art and say what you chose.
- The game has one VGAC project, linked to the main project folder {repo} (never to your worktree), and
  every asset goes in it, in the folder for its kind: this session's part of the brief names the project
  and its folders, or asks you to set them up first. Hand off then imports each asset straight into the
  game's art folder; when the Unity Editor has the project open, the import waits in
  Assets/VGAC/<Name>/_incoming/ until the Editor takes it.
- Do not wire assets into scenes, prefabs or code: AOS adds an item that wires and tests them after you,
  unless the plan already has one.
""" + VGAC_QUEUE + """- Report, per asset: what was made, its VGAC asset id (the full id), its folder, the prefab path under
  Assets, the Animator parameters and sockets it has, every check that failed and what you did, and what
  you did not verify. AOS checks in the files VGAC wrote for these assets by itself.
"""

def helper_pattern(script):
    """A guard pattern for `python [-X utf8] <script's real path> <plain arguments>` and nothing else.
    The path is pinned to where AOS keeps the script (aos/ for look.py and unity_cmd.py, the trusted skill
    folders for vgac.py), and the line is anchored at both ends. The guard itself re-checks every helper
    call against the real files (guard.helper_paths), so a looser pattern saved in an older config, or a
    skill installed after this was built, is handled there."""
    from .guard import helper_paths
    paths = helper_paths(script, existing=False)
    alts = "|".join("[\\\\/]".join(re.escape(part) for part in re.split(r"[\\/]", p)) for p in paths) or "(?!)"
    arg = r"""(?:"(?:[^"$`\\]|\\[^"$`])*"|'[^']*'|[^\s"'$`&|;<>(){}@\\]+)"""
    return (r"""^\s*(?:&\s*)?(["']?)(?:py|python3?)(?:\.exe)?\1\s+(?:-X\s+utf8\s+)?(["']?)(?:""" + alts
            + r""")\2(?:\s+""" + arg + r""")*\s*$""")


# Commands a vgac session may run although it changes no files itself: the VGAC skill's helper script.
VGAC_HELPER = helper_pattern("vgac.py")
# The only way a unity-editor session may start Unity: AOS's wrapper, which fixes the project folder.
UNITY_HELPER = helper_pattern("unity_cmd.py")
# AOS's look command: hands an image to a cheap vision model so it never enters the session's context.
# Report types that judge images may run it although they otherwise only read.
LOOK_HELPER = helper_pattern("look.py")
# AOS's browse command: drives a headless browser against the session's own local app only (aos/browse.py).
BROWSE_HELPER = helper_pattern("browse.py")
# AOS's orphan scan of a Unity project (aos/unity_orphans.py): reads files only.
ORPHANS_HELPER = helper_pattern("unity_orphans.py")
# Agents may not download browsers themselves: AOS installs Playwright's (Settings, Requirements).
PLAYWRIGHT_INSTALL_DENY = [r"npx\s+(-y\s+)?playwright\s+install", r"playwright\s+install",
                           r"(py|python3?)(\.exe)?\s+(-X\s+\S+\s+)?-m\s+playwright\s+install"]
# The dependency type may run only commands that change a package list and its lockfile, in the worktree.
# One pattern per command, anchored at both ends: package names and plain flags, no global installs
# (-g, --global, --location, --prefix), no URLs or paths as packages, no shell punctuation. Anything else
# stays refused, and the guard's deny list still applies on top (it wins where both match).
# This is not a sandbox: an implementer session is held back only by the deny list, like every implementer.
# The list limits what read-only roles may run and documents what the type is for.
_DEP_SEP = r"[ \t]+"
_DEP_BAD = r"(?:-[A-Za-z]*g[A-Za-z]*|--global\S*|--location\S*|--prefix\S*)(?=[ \t]|$)"
_DEP_WORD = r"[^\s\"'$`&|;<>(){}\\:]+"          # no shell punctuation, no colon (URLs, drive paths)
_DEP_NAME = r"(?![-./~])" + _DEP_WORD                # a package name: not a flag, not a path
_DEP_OPT = r"(?:" + _DEP_SEP + r"(?!" + _DEP_BAD + r")-" + _DEP_WORD + r")*"
_DEP_REST = r"(?:" + _DEP_SEP + r"(?!" + _DEP_BAD + r")" + _DEP_WORD + r")*"


def _dep(prog, verbs, packages=False):
    """`prog verb [flags] [names]`; packages: at least one package name is required (npm install)."""
    head = r"^[ \t]*" + prog + _DEP_SEP + r"(?:" + "|".join(verbs) + r")"
    if packages:
        return head + _DEP_OPT + _DEP_SEP + _DEP_NAME + _DEP_REST + r"[ \t]*$"
    return head + _DEP_REST + r"[ \t]*$"


DEPENDENCY_COMMANDS = [
    _dep("npm", ["install", "i"], packages=True), _dep("npm", ["uninstall"]),
    _dep("pnpm", ["add", "remove", "install"]), _dep("yarn", ["add", "remove", "install"]),
    _dep("uv", ["lock", "add", "remove"]), _dep("poetry", ["lock", "add", "remove"]),
    r"^[ \t]*pip-compile" + _DEP_REST + r"[ \t]*$",
]
# Task_types_version 18: the wrapper adds -quit to every non-test run, which ends Unity before a method
# that works over several frames (entering Play Mode to capture, say) gets to run. --no-quit keeps it up.
UNITY_NO_QUIT = """- The wrapper adds -quit, so Unity exits as soon as the method returns. For an -executeMethod that runs
  over several frames and calls EditorApplication.Exit itself (one that enters Play Mode to capture,
  say), add --no-quit. Unity then runs until the method exits it, at most 30 minutes (--timeout-min N
  to change that); after that the wrapper stops Unity and exits with code 124. Calling Unity.exe
  yourself stays refused, so this is the only way.
"""
UNITY_EDITOR_PICTURES = """- Unity runs with a graphics device here (no window opens), so an Editor method can take a picture:
  render a Camera into a RenderTexture, read it into a Texture2D and save it with EncodeToPNG under
  .aos-scratch, then check it with AOS's look command. ScreenCapture and the Game view need play mode,
  so use a camera. If the wrapper says Unity has no graphics device, rendering fails: say so and
  describe the result in text instead.
"""
UNITY_EDITOR_BRIEF = """## How Unity work runs here
- Your worktree is the Unity lane: one copy of the project that keeps its imported Library between items,
  so Unity starts in minutes, not hours. One unity-editor item runs at a time.
- Run Unity only like this (Unity.exe itself and the Unity MCP tools are refused):
    python -X utf8 "{unity_cmd}" -executeMethod Namespace.Class.Method
  It runs Unity headless on this lane's project, prints the error lines and the end of the log, and
  exits with Unity's code. A menu item runs through its static method ([MenuItem] methods are static).
  Add -runTests -testPlatform EditMode -testResults results.xml for tests.
- Do the work the description gives: run the generators and audits, fix what they report, and run them
  again until the pass mark holds. The files Unity writes (prefabs, .asset, .meta, scenes, Addressables)
  are your change: keep every one under Assets/ or ProjectSettings/ that the work needs; the coordinator
  commits them. Never hand-write files Unity serializes (prefabs, NetworkObject hashes, guids).
- Before you finish, run the item's audit or check one last time and quote its result line in your report.
"""
# The unity-editor brief before task_types_version 8, when Unity always ran with -nographics.
UNITY_EDITOR_BRIEF_OLD = UNITY_EDITOR_BRIEF
UNITY_EDITOR_BRIEF = UNITY_EDITOR_BRIEF + UNITY_EDITOR_PICTURES
# The unity-editor brief before task_types_version 15, when it said nothing about where evidence goes.
UNITY_EDITOR_BRIEF_V14 = UNITY_EDITOR_BRIEF
UNITY_EDITOR_BRIEF = UNITY_EDITOR_BRIEF + """- Evidence (renders, screenshots, audit output) goes in this session's evidence folder
  (.aos-scratch/evidence), never under Assets/ and never as a *.log file in the project (git ignores
  those, so they never reach review). AOS keeps that folder with the item and shows it to the reviewer.
  Save an audit's output there as a .txt file and name each file in your report.
"""
# Where the --no-quit bullet goes in the unity-editor brief (task_types_version 18), and in PLAY_BRIEF.
UNITY_NO_QUIT_AFTER = "  Add -runTests -testPlatform EditMode -testResults results.xml for tests.\n"
PLAY_NO_QUIT_AFTER = "  and probe methods. Unity runs with a graphics device, so cameras can render.\n"
UNITY_EDITOR_BRIEF = UNITY_EDITOR_BRIEF.replace(UNITY_NO_QUIT_AFTER, UNITY_NO_QUIT_AFTER + UNITY_NO_QUIT)
# Task_types_version 26: every wrapper call starts the editor again (about 40 s), so runs share one start.
UNITY_THEN = """- Combine the runs you need into one call with --then: `-executeMethod A.B.Check --then A.B.Capture` runs
  both in one Unity start, in order, stopping at the first failure. A method that calls EditorApplication.Exit
  goes last or in its own call. Wait on the wrapper; do not start Unity in the background and poll.
"""
UNITY_EDITOR_BRIEF = UNITY_EDITOR_BRIEF.replace(UNITY_NO_QUIT, UNITY_NO_QUIT + UNITY_THEN)

# Play checks: report types that run the built game in the Unity lane (shared with unity-editor, so the
# Library is imported once) and judge it as a player would. They change no files: what drives the game
# is the project's playtest kit, which ordinary items build and keep (GAME_PLAN_NOTES).
PLAY_BRIEF = """## How play checks run here
- Your worktree is the Unity lane, shared with unity-editor items (one item at a time). You read, run the
  game and report; you change no files yourself.
- Run Unity only like this (Unity.exe itself and the Unity MCP tools are refused):
    python -X utf8 "{unity_cmd}" -runTests -testPlatform PlayMode -testResults .aos-scratch/evidence/playmode.xml
  (add -testFilter <name> for one journey), or `-executeMethod Namespace.Class.Method` for the kit's capture
  and probe methods. Unity runs with a graphics device, so cameras can render.
- What you drive is the project's playtest kit: PlayMode journey tests that start from the boot scene and
  play through the core loop with simulated input, and a capture method that renders the player camera at
  named points into the folder in the environment variable AOS_SCRATCH. Find it first (the playtest profile
  from game-playtest-harness names it; otherwise search for the journeys and the capture method).
- If the kit is missing, or cannot reach a step you must check, that is your first finding: say exactly
  what it lacks (which journey, which capture point, which input), so an item can build it. Then go on by
  reading the scenes, prefabs and code, and label those findings as static.
- Capture only a rendered game. Games can take a minute or more to stream terrain, props, the player and
  the HUD, and a capture taken earlier shows a half-loaded scene (flat ground, no props, no player body)
  that looks like a finding but is not. The kit's capture must wait for the game's own ready signals
  (world spawned, no asset loads pending, player body and HUD present), then for the picture to settle
  (consecutive low-resolution frames barely change), with a timeout of about 3 minutes, and must log how
  long that took. Check the kit's log for that ready line before you judge a picture. If the kit has no
  such wait, that is your first finding; until an item adds one, take two captures of the same point
  some seconds apart and judge only when `look diff` finds them nearly the same. A game still not ready
  at the timeout is itself a finding: say which ready signal never came and after how long.
- Judge every picture with AOS's look command; never open one unless look says UNSURE.
- Read the game's design brief (in this brief, or the file the plan names) before you judge anything:
  pillars, core loop, tone and what fun means for this game are the yardstick, not your own taste.
"""
# PLAY_BRIEF before task_types_version 17, when it did not make captures wait for a rendered game.
PLAY_BRIEF_V16 = PLAY_BRIEF[:PLAY_BRIEF.index("- Capture only a rendered game.")] + \
    PLAY_BRIEF[PLAY_BRIEF.index("- Judge every picture with AOS's look command"):]
PLAY_BRIEF = PLAY_BRIEF.replace(PLAY_NO_QUIT_AFTER, PLAY_NO_QUIT_AFTER + UNITY_NO_QUIT)
# Before task_types_version 19, when the play checks also carried the game-playtest-harness skill.
PLAY_BRIEF_V18 = PLAY_BRIEF
PLAY_PITFALLS = """- When a run looks wrong (missing models or ground, a half-loaded scene, a compile or input error), read
  {aos_skills}/game-playtest-harness/references/engines.md section 11 before you call it a game bug.
"""
PLAY_BRIEF = PLAY_BRIEF.replace("- Judge every picture with AOS's look command", PLAY_PITFALLS + "- Judge every picture with AOS's look command")
# Before task_types_version 22, when captures went to the scratch folder, which goes with the session.
PLAY_BRIEF_V21 = PLAY_BRIEF
PLAY_BRIEF = PLAY_BRIEF.replace("the environment variable AOS_SCRATCH", "the environment variable AOS_EVIDENCE")
# Before task_types_version 23, when the kit rendered the player camera, which leaves out overlay UI.
PLAY_BRIEF_V22 = PLAY_BRIEF
PLAY_BRIEF = PLAY_BRIEF.replace("a capture method that renders the player camera at",
                                "a capture method that takes the finished frame at").replace(
    "- Judge every picture with AOS's look command",
    """- A kit that renders the camera to a texture leaves out the overlay UI: report "captures leave out the
  overlay UI" as a finding and go on. The finished frame comes from ScreenCapture.CaptureScreenshotAsTexture()
  after WaitForEndOfFrame (with -nographics that hangs).
- Judge every picture with AOS's look command""")
# Before task_types_version 24, when it said every end-of-frame capture works in batch mode.
PLAY_BRIEF_V23 = PLAY_BRIEF
PLAY_BRIEF = PLAY_BRIEF.replace(
    "- A kit that renders the camera to a texture leaves out the overlay UI: report",
    "- A kit that renders the camera to a texture and does not draw the overlay UI over it: report").replace(
    "  after WaitForEndOfFrame (with -nographics that hangs).\n",
    "  after WaitForEndOfFrame. With -nographics that hangs, and in some projects it never resumes in batch mode;\n"
    "  a camera render with the overlay UI drawn over it is then right, not a finding.\n"
    "- A burst shows motion, so it waits for the ready signals only, never for a settled picture.\n")
PLAY_BRIEF = PLAY_BRIEF.replace(UNITY_NO_QUIT, UNITY_NO_QUIT + UNITY_THEN)
# Task_types_version 33: a project can have several Unity lanes (tools.unity.lanes), so the lane texts no
# longer say one item runs at a time. Applied last, so the older brief texts above keep the old wording.
LANE_WORDING = [
    ("  so Unity starts in minutes, not hours. One unity-editor item runs at a time.",
     "  so Unity starts in minutes, not hours. A lane holds one item at a time."),
    ("shared with unity-editor items (one item at a time).", "shared with unity-editor items (one item per lane)."),
    ("tests. One runs at a time in a persistent copy of the project.",
     "tests. Each runs in a persistent copy of the project (a lane)."),
]


def lane_wording(text):
    for old, new in LANE_WORDING:
        text = text.replace(old, new)
    return text


UNITY_EDITOR_BRIEF = lane_wording(UNITY_EDITOR_BRIEF)
PLAY_BRIEF = lane_wording(PLAY_BRIEF)
UNITY_EDITOR_PLAN_NOTES = lane_wording(UNITY_EDITOR_PLAN_NOTES)
INTEGRATION_CHECK_BRIEF = """## What this check proves
Is what the wave built actually in the game? For every feature the item lists, find the route a player
takes to it from the boot scene (scene, menu, input, prefab, spawn) and prove it in PlayMode with the kit,
or show where the route breaks. Then run the orphan scan:
    python -X utf8 "{orphans}" <the Unity project folder>
It lists components no scene or prefab uses and classes only tests use. Judge each: dead, unfinished
wiring, or fine (and why). End the report with exactly these two lines:
ROUTES: <features reached>/<features listed>
ORPHANS: <orphans that are unfinished wiring>
"""
PLAYTEST_BRIEF = """## What this check proves
Is the game fun to play, as the design brief means fun? Play timed journeys with the kit as the
game-playtester skill says (first ten minutes, one whole core loop, a return session), as two or three
of its personas. Score what you saw, not what the code promises. Name the moments where a player would
stop, get lost, wait or feel nothing, and the smallest change that fixes each, ranked.
End the report with exactly these two lines:
LOOP: works | broken  (works: a player can go round the core loop from the boot scene unaided)
FUN: <0 to 10>  (against the design brief's fun bar; give the reason in the report)
"""
# Put before the report's last lines (task_types_version 23): the kit's telemetry and burst sheets are evidence.
PLAYTEST_KIT_BRIEF = """Before you end the report, read the kit's telemetry file and its burst sheets in the evidence
folder, and report what they show (time to first input, deaths, idle seconds, frames from input to response).
If the kit lacks the telemetry file, the burst captures or the input script, report that as a finding and do
not guess the numbers.
"""
PLAYTEST_END_LINES = "End the report with exactly these two lines:"
assert PLAYTEST_BRIEF.count(PLAYTEST_END_LINES) == 1
# The playtest brief from task_types_version 23 on: the kit text, then three last lines that say what the
# verdicts rest on (goalrun reads them). Stored briefs from before (PLAYTEST_BRIEF) move to it only when
# they were not edited.
PLAYTEST_KIT_TAIL = """End the report with exactly these three lines:
BASIS: played | partly played | code only  (code only: you ran no journey)
LOOP: works | broken  (works: a player can go round the core loop from the boot scene unaided)
FUN: <0 to 10>/10  (against the design brief's fun bar; name the evidence in the report)
Score FUN, always out of 10, only when BASIS is played or partly played; otherwise write FUN: not scored.
"""
_PLAYTEST_HEAD = PLAYTEST_BRIEF[:PLAYTEST_BRIEF.index(PLAYTEST_END_LINES)] + PLAYTEST_KIT_BRIEF
# Before task_types_version 27 (renewed by _renew_briefs, as SCENE_CHECK_BRIEF_V26 is).
PLAYTEST_BRIEF_KIT_V26 = _PLAYTEST_HEAD + PLAYTEST_KIT_TAIL
# Before task_types_version 30, when it asked for one fun score out of 10 (renewed by _renew_briefs too).
PLAYTEST_BRIEF_KIT_V29 = _PLAYTEST_HEAD + ("Score against the design brief's fun bar only. If you also use the kit's "
                                       "own checklist, report it in the body, never on the FUN line.\n") + PLAYTEST_KIT_TAIL
# {fun_sheet} is filled in when a session starts (Engine), so a stored brief always gets the current sheet.
PLAYTEST_BRIEF_KIT = """## What this check proves
Is this build ready for people to judge? Your review decides that; only a person's rating says it is fun. Play
timed journeys with the kit as the game-playtester skill says (first ten minutes, one whole core loop, a return
session), as two or three of its personas. Judge what you saw, not what the code promises.

### The fun sheet
{fun_sheet}

### The report
- Each question's level with its evidence, and why where it differs from its measure. Then the weakest two, what in the rules causes each, and a change that
  would fix the cause: a new goal, choice or action before polish.
- The moments where a player would stop, with their times.
- Measurements (times, counts, earnings) apart from your judgement of them. Say what the scripted player itself
  causes, such as perfect aim, waiting by script or a single seed.
- For each FEEL the item lists: `FEEL #<id>: keep | change | undo - <what you saw>`.
""" + PLAYTEST_KIT_BRIEF + """End the report with exactly these four lines:
BASIS: played | partly played | code only  (code only: you ran no journey)
LOOP: works | broken  (works: a player can go round the core loop from the boot scene unaided)
""" + funsheet.MEASURE_LINE + "\n" + funsheet.SHEET_LINE + """
In MEASURES give plain numbers and leave out what you did not measure; AOS works out an estimated score. <n> is 0 to 4, "not seen" or "not aimed for". With BASIS: code only, write FUN SHEET: not scored.
"""
# The scene-check brief before task_types_version 27, when its last line was a free form. Stored briefs
# that still hold it are renewed first (_renew_briefs), so the migrations below match the current text.
SCENE_CHECK_BRIEF_V26 = """## What this check proves
Does the game look right where the player sees it? Capture the scenes the item lists from the player
camera at the kit's capture points, with the player (or a player-sized capsule) in frame for scale.
Judge scale against the player, composition, readability of what matters, lighting and mood against the
art bible and the design brief's tone, with the art-director skill. Single-asset sheets do not count.
End the report with exactly this line:
SCENE: <problems a player would notice>
"""
SCENE_CHECK_BRIEF = """## What this check proves
Does the game look right where the player sees it? Capture the scenes the item lists from the player
camera at the kit's capture points, with the player (or a player-sized capsule) in frame for scale.
Judge scale against the player, composition, readability of what matters, lighting and mood against the
art bible and the design brief's tone, with the art-director skill. Single-asset sheets do not count.
End the report with exactly this line: `SCENE: PASS` or `SCENE: FAIL <n>` where n is the number of problems a player would notice; list them above it, numbered.
"""
PILLAR_REVIEW_BRIEF = """## What this check proves
Does the game still say what the design means it to say? Read the design brief, the GDD's pillars and
tone, the latest playtest and scene-check reports, and what changed since the last pillar review. For
each pillar: held, weakened or broken, with the evidence. Then the tone: where the game reads unlike the
design (copy, names, art, music, pacing). Rank the drifts by how much a player would feel them.
End the report with exactly this line:
DRIFT: <pillars weakened or broken>
"""
SECURITY_REVIEW_BRIEF = """## What this check proves
Read-only security review of what the wave added or changed. Do not fix anything. Take the item's files and
the wave's diff as the scope; read the code each entry point calls.
List every entry point the wave added or changed: each route, handler, form action, API call, upload,
webhook, message listener, background job and command-line argument that outside input can reach. For each:
- who may call it (anonymous, signed-in user, the owner of the record, an admin, another service), and the
  `file:line` where that is enforced, or "not enforced";
- what is checked: sign-in, role, that the record belongs to the caller, the size and type of an upload,
  the shape of the input, and where user text is shown to others (escaped?);
- what goes out: new calls to outside services and what data they send.
Raise a finding only with a `file:line` and the caller who can do what they should not. A guess without
both is not a finding: leave it out. Do not list style, performance or missing tests. Do not print a secret
you see: name the file, line and kind.
Report each finding on its own line as `FINDING: file:line, who can do what, what check is missing`.
End the report with exactly this line:
SECURITY: <n> findings
(n is the number of FINDING lines; write `SECURITY: 0 findings` when there are none).
"""
TRIAGE_BRIEF = """## What this check proves
Turn the wave's check reports into one fix list. The reports are files under {repo}/.aos/reports; the
item names the ones to merge. De-duplicate, rank by what a player feels
(a broken loop or an unreachable feature first, then fun, then looks, then polish), and give each fix
the task type that should do it and the files it touches. This list is what the next wave plans first.
If you need a ranking method or a fix-list layout, read {aos_skills}/release-triage/references/triage-models.md
or fix-plan-template.md; its store go/no-go gates are for a release check, not this list.
"""
# Before task_types_version 19, when triage ran with the release-triage skill.
TRIAGE_BRIEF_V18 = TRIAGE_BRIEF.replace(
    "Turn the wave's check reports into one fix list. The reports are files under {repo}/.aos/reports; the\n"
    "item names the ones to merge.",
    "Turn the wave's check reports into one fix list, with the release-triage skill. The reports are files\n"
    "under {repo}/.aos/reports; the item names the ones to merge.").replace(
    "If you need a ranking method or a fix-list layout, read {aos_skills}/release-triage/references/triage-models.md\n"
    "or fix-plan-template.md; its store go/no-go gates are for a release check, not this list.\n", "")

# Notes for the planner on audio items (the audio task type).
AUDIO_PLAN_NOTES = """Music and sound effects, saved into the project and wired to the event that plays them. The
pass_mark names each event, its file, loudness and loop points. One item per set of related sounds.
"""
# Notes for the planner on game projects (the game-unity pack's plan_notes).
GAME_PLAN_NOTES = """Build the core loop first. Until the playtest reports LOOP: works, plan only what makes the
loop playable end to end from the boot scene (the design brief names the loop), in the real scenes, with
placeholder art where art is not ready. Before breadth, one item each sets up what parallel items must share,
where the project lacks it: the UI tokens asset, the single Input Actions asset, and a one-page conventions
file (names, folders). Later items name and use them. Breadth (more systems, content, polish) comes after.
Every feature, unity-scene and unity-editor item that adds something a player uses says in its pass_mark
how a player reaches it from the boot scene: which scene, which input, and what they see (an item that cannot run
Unity shows it by reading the code, and the next play check confirms it in PlayMode). Depend on the item that wires
the route, or leave it to that item. One that adds
a player action also says what the player sees, hears and feels at once (within about 100 ms): a visible
reaction, and a sound or the named audio item. Unit tests
alone do not pass it: a service that nothing in the game calls is not done.
New game logic in feature, unity-scene and balance items goes in an assembly with No Engine References,
tested with `dotnet test`; say so in the item, and do not plan moves of existing Unity code unless the owner asks.
Only unity-editor and play-check items can run Unity: never put a run in another item's pass_mark, give it to one of those.
Plan fun, not only features. Eight questions (the fun sheet) judge play: a near goal, busy hands, real choices,
novelty before things go stale, payoff, mastery, rewards that change how you play, surprise.
- Before a new stretch of play (a new tier, mode or area, or ten more minutes of game), a design item answers them
  for it in one page, and the plan aims at the weakest two. None for bug fixes, wiring, polish or a small wave.
- An item that changes play has a pass_mark line `FEEL: <feeling> at <moment>; shown by <what a playtest would
  see>`. The next playtest says keep, change or undo; plan the changes and undos.
- For a big new idea (a new system or mode), a design item compares three different designs before one is built.
The playtest kit comes before the first play check: a unity-scene item writes PlayMode journey tests
that start from the boot scene and drive the loop with simulated input (input test fixtures), one of
which reads its input script from a file, and the journeys write a telemetry file (time to first input, deaths,
idle seconds, frames from input to response); and a capture method that takes the finished frame at named
points, as single pictures and as burst captures of moving moments (numbered frames, so `look sheet --frames`
can tile them). Capture with ScreenCapture.CaptureScreenshotAsTexture() after WaitForEndOfFrame, yielded by a
helper MonoBehaviour (a [UnityTest] cannot in batch mode), with the Game view at the target size; it needs
graphics, and a bare camera render would leave out the overlay UI. Give that wait a timeout: in some projects it
never resumes in batch mode, and the kit then renders the camera and draws the overlay UI over it. The
pictures, bursts and telemetry go into the AOS_EVIDENCE folder. When the world is random, captures start from one
fixed seed. A unity-editor item runs them once. Extend the kit whenever a new step joins the loop.
Its scripted players include a slow one, a distracted one and a sensible buyer, each on three seeds or more; none
waits by script while something could be done. Telemetry also logs idle stretches, goals reached, purchases, earnings and each first new thing.
A visual defect that two code fixes have missed gets one unity-editor item that captures it, looks, fixes the
code and captures it again.
Split gameplay work like screen work: the item that builds it, then a playtest item that depends on it.
Every item that adds a player action or screen says which sounds it needs; an audio item makes them.
Before the first item that builds a core action or a signature effect, when docs/feel/targets.md has no section
for it, plan two items and make that build depend on the second: a research item "Find reference clips for
<action>" (inputs: the games and links the owner named) whose report gives 3 to 5 clips, each with its link and
time range; then a design item "Measure feel targets for <action>", depending on it, that claims
docs/feel/targets.md, downloads only those seconds, measures them with ffmpeg and writes the section. Neither
waits for the owner.
Art that lands in a scene gets a scene-check item (in the scene, from the player camera, never sheets of
single assets). Any change to numbers (prices, yields, damage, timers, costs) gets a balance item; where the
rules run without the engine, it simulates price and pacing changes before they are built.
AOS adds an integration-check, a playtest and a triage item when a wave's work has settled, if the wave
planned none: you need not plan those, but plan the fixes their reports and the triage list ask for
before new work.
Characters, hands and held items are real meshes. Never build a humanoid, hand, first-person arm or grip from
engine primitives or C# mesh code (tubes, lofts, capsules), and never bake a grip into vertices. A primitive
or blockout stands in only while a mechanic still changes: it is named *_Placeholder, at the right size, and
the item says so. The real ones come from the 3D art pack (game-3d: concept references, then VGAC or Blender).
When that pack is off, plan the placeholder and say in the plan that the real models need game-3d turned on."""
# Notes for the planner on 3D art (the game-3d pack's plan_notes): the route from concept to a wired model.
GAME_3D_PLAN_NOTES = """Real 3D art is three items per asset or set of assets:
1. Concept: an art-2d item makes the references (pictures, never asset-3d) with the comfyui-game-art skill: for a character an A-pose
   front, side and back turnaround and a hand sheet, for a held item its picture, and sheet.md (height in heads
   and metres, triangle budget, each handle radius). They go in docs/look/concept/<asset>/ (or the folder the art
   bible names); the build and its review both compare with them.
2. Build, depending on the concept: humanoid characters, creatures and organic or detailed props as a vgac item
   from the front picture; first-person arms (an arms-only rig with three bones per finger, a hand socket, one
   grip pose per handle-radius class), MPFB2 humans, measured or hard-surface props, Grip sockets on held items
   and clean-up of any generated mesh as asset-3d items.
3. Wire: a unity-editor item imports it and attaches held items by lining up their Grip socket with
   Socket_Hand_R (Two Bone IK for an off hand), never with hand-set offsets."""
# The game's design brief: one page the planner and every session read (pillars, core loop, tone, the
# first ten minutes, the fun bar). Planned as a design item when the file is missing.
DESIGN_BRIEF_PLAN_NOTE = """This game has no design brief yet ({path}). Make the first item of this plan a design
item that writes it, one page from the game's own design documents (GDD, narrative design, pillars): the
pillars in a line each, the core loop in one paragraph, the tone with three examples of right and wrong,
what a player must feel in the first ten minutes, the fun bar (the score people must give it), and, for a game
that leaves some out on purpose, a line "Not aimed for:" naming them (of goal, hands, choice, novelty, payoff,
mastery, growth, surprise). Its files: that path. Every other item of the plan depends on it."""
# The same for the art bible, which only art work waits for.
ART_BIBLE_PLAN_NOTE = """This game has no art bible yet ({path}). Make the first art item of this plan write it,
one page: palette, shapes, lighting, camera, scale, UI tokens and references. Its files: that path. Every other
art item depends on it."""


# Placeholders available in provider command templates:
#   {model}       model name chosen for the session
#   {brief_file}  absolute path of the task brief written into the worktree
#   {conv}        conversation/session id to resume (orchestrator plans and chat)
DEFAULTS = {
    "base_branch": "main",
    # Local Mode: AOS never commits, merges, stashes or pushes in this repository. Accepted work lands as
    # unstaged changes in the checkout (see docs/workspaces.md).
    "local_mode": False,
    # Pushing the base branch and keeping it in step with a git remote (aos/gitsync.py). Off by default.
    #   name: the git remote to use (a name from `git remote`, never a URL)
    #   push: off | ask (a Needs you card after each landing) | auto (pushed right after each landing). Only the
    #     base branch, only as a fast-forward: never forced, never item branches, never tags
    #   sync: off | before-batch (fetch first; fast-forward the base to the remote's; hold when they diverged).
    #     Off by default even with push on: a person turns it on, so nothing is fetched unasked
    # Part of the trusted config (GATED): a cloned repository cannot turn pushing on. Off in Local Mode.
    "remote": {"name": "origin", "push": "off", "sync": "off"},
    # Where implementer worktrees go. Empty means "<repo parent>/<repo name>.worktrees".
    "worktree_root": "",
    # TEMPORARY (aos/slowlog.py): record what the PC is doing when making a worktree takes over 2 minutes.
    "slow_copy_log": True,
    # Run once per batch in the integration worktree. Empty means "no tests, merge directly".
    "test_command": "",
    # The old name of worktree_setup.install_command. Still read, so an older saved config works; a
    # config older than version 12 has it moved over once.
    "setup_command": "",
    # Preparing each new worktree (implementer, lane, integration) before its session or tests start.
    # All off by default. These are commands and paths, so the trust rule covers them (GATED).
    #   copy_files: git-ignored files or globs (repo-relative) copied from the main checkout, such as .env.local
    #   install_in: where the install runs: work (implementer worktrees), lane, integration. A setup_command
    #     moved here by the migration runs in the integration worktree only, as it always did
    #   install_command: AOS runs it (no shell) once per new worktree, and again when an install_when_changed
    #     file differs from the last install there; the session starts only after it succeeds
    #   cache_dir: shared package cache; empty = <worktree root>\_cache (on the project's drive)
    #   ports: a block AOS hands out from, per_worktree each, never shared; enabled turns it on (it is also on
    #     while env uses {port})
    #   env: extra environment per worktree; values may use {port} {port1}.. {worktree} {item} {repo}
    #   install_cpu, install_ram_gb: what the install reserves while it runs
    #   install_parallel: 1 = one install at a time; 2 = two at a time, only when the install command is pnpm or uv
    #     (their caches allow it)
    "worktree_setup": {
        "copy_files": [],
        "install_command": "",
        "install_in": ["work", "lane", "integration"],
        "install_when_changed": ["package-lock.json", "pnpm-lock.yaml", "yarn.lock", "requirements*.txt",
                                 "poetry.lock", "uv.lock"],
        "cache_dir": "",
        "ports": {"enabled": False, "start": 41000, "per_worktree": 1},
        "env": {},
        "install_cpu": 1,
        "install_ram_gb": 1.0,
        "install_parallel": 1,
    },
    # The project's dev server (web pack). AOS starts it in the worktree for the task types in for_types, after
    # the worktree is prepared, waits for url to answer, and stops it when the session ends. With for_batch
    # it also runs around the batch checks in the integration worktree. command: no shell; {port} is the
    # worktree's own port (setting a command turns worktree ports on). url: {port} too; any HTTP status counts
    # as up. A command is a command, so the trust rule covers it (GATED).
    "dev_server": {"command": "", "url": "http://127.0.0.1:{port}/", "start_timeout_s": 60,
                   "for_types": ["ui", "visual-check", "feature-review", "e2e"], "for_batch": False,
                   # Pages AOS pictures for Current look after a batch lands (aos/screens.py), as routes: "/settings".
                   "screens": []},
    "test_timeout_minutes": 30,
    # Tickets named in a goal (aos/trackers/jira.py): AOS fetches them and hands the planner a text file. Off until
    # Jira is set up in Settings (the site, email and token are app settings, not repo config).
    #   project_keys: a bare ABC-123 counts only when it starts with one of these; empty = full links only
    #   acceptance_field: the custom field with acceptance criteria, such as customfield_10035
    #   comments: newest comments included; children: most child issues listed for an epic
    #   budget_chars: most characters of ticket text in the plan prompt, across all tickets of one goal
    #   source: "api" (an API token, set in Settings) or "mcp" (Atlassian's MCP server, signed in with /mcp in
    #     Claude Code; aos/trackers/jira_mcp.py). mcp_server: its name in Claude Code. mcp_tools: the read tools a
    #     fetch session may call (a tool that could write is refused; the names are unverified against a live
    #     server). mcp_model: the model of the fetch session (set below to the cheapest Claude tier in use).
    "jira": {"enabled": True, "project_keys": [], "acceptance_field": "", "comments": 5, "children": 25,
             "budget_chars": 8000, "source": "api", "mcp_server": "atlassian",
             "mcp_tools": ["getAccessibleAtlassianResources", "getJiraIssue", "searchJiraIssuesUsingJql"],
             "mcp_model": "", "mcp_timeout_s": 120},
    # Other machines on this network that take seat-free jobs over SSH (Settings > Machines; aos/machines.py,
    # aos/remote.py). The machines themselves are one list for all of AOS, in the app settings (.aos-app.json).
    # machine_use: what this project sends to each machine by name: {"<name>": {"kinds": ["test", "blender-render"],
    #   "setup_command": "", "test_command": ""}} (setup and test command there; empty test_command = the same).
    #   A machine not named here takes nothing from this project. Unity never goes there.
    # test_reservation: what one test job of this project reserves on a machine (threads, RAM, VRAM); placement
    #   sends a job where live room less reservations fits it, with this PC's limits headroom.
    # machines: older per-project machine rows. On load they are merged into the app list (the same name or
    #   address is one machine) and give this project's kinds and commands until Settings are saved again.
    "machine_use": {},
    "test_reservation": {"cpu": 2, "ram_gb": 2.0, "vram_gb": 0.0},
    "machines": [],
    "providers": {
        "claude": {
            # agent: the CLI edits files itself. text: the app applies FILE blocks from the reply.
            "kind": "agent",
            "cmd": ["claude", "-p", "--model", "{model}", "--output-format", "stream-json",
                    "--verbose", "--permission-mode", "acceptEdits"],
            "plan_cmd": ["claude", "-p", "--model", "{model}", "--output-format", "json",
                         "--allowedTools", "Read,Glob,Grep"],
            "resume_args": ["--resume", "{conv}"],
            # How the CLI takes a reasoning-effort level (low, medium, high, xhigh, max), set per tier,
            # for the orchestrator and for the reviewer. [] means the CLI has no such setting.
            "effort_args": ["--effort", "{effort}"],
            # How the CLI takes a cap on agent turns, used for consults and chat. [] means no such setting.
            "max_turns_args": ["--max-turns", "{turns}"],
            # Hook format for AOS's guard: claude, agy, or "" for none.
            "hooks": "claude",
            # Implementer, report and reviewer sessions get their role card, rules and report format as the
            # system prompt (--append-system-prompt-file), which a compaction keeps. False: all on stdin.
            "rules_in_system_prompt": True,
            # Prompt-cache write lifetime for review sessions only (CLAUDE_CODE_PROMPT_CACHE_TTL): "" is the
            # CLI's default, "5m" or "1h". Implementers and the orchestrator never get it.
            "cache_ttl_review": "",
            # A43: per model, the token step where the price of a request rises (Haiku 5.5: 100,000). Empty:
            # nothing changes. A model with a step runs with auto-compaction at that window and resumes up to
            # 80,000 tokens per call.
            "price_step_tokens": {},
            # Claude Code has no command that lists models, so the Settings dropdown uses this list.
            "models_cmd": [],
            "models": ["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5", "claude-fable-5-2",
                       "claude-opus-5-5", "claude-sonnet-5-5", "opus", "sonnet", "haiku"],
            # stdin: the brief is piped in. arg: the command line points the CLI at {brief_file}.
            "prompt_via": "stdin",
            "local": False,
            "max_concurrent": 4,
        },
        "antigravity": {
            "kind": "agent",
            "cmd": ["agy", "--model", "{model}", "--mode", "accept-edits", "--output-format",
                    "stream-json", "-p=Read the task brief in {brief_file} and carry it out exactly."],
            "plan_cmd": ["agy", "--model", "{model}", "--mode", "plan", "--output-format", "json",
                         "-p=Read the request in {brief_file} and answer it exactly as it asks."],
            "resume_args": ["--conversation", "{conv}"],
            "hooks": "agy",
            # Dated list prices, USD per million tokens, used only to ESTIMATE a session's cost (the CLI reports
            # none): the estimate goes to sessions.cost_est, never to cost_usd, and "est" marks these rows as
            # shipped. A price you set here without "est" is treated as a real price and wins. Gemini cache-write
            # prices change on 2027-01-12, so the input price stands in for them.
            "prices_date": "2026-12-21",
            "prices": {"gemini-4-neon": {"input": 3.0, "output": 15.0, "cache_read": 0.15, "est": True},
                       "gemini-4-carbon": {"input": 4.0, "output": 20.0, "cache_read": 0.20, "est": True},
                       "gemini-4-hydrogen": {"input": 1.5, "output": 7.5, "cache_read": 0.075, "est": True}},
            "models_cmd": ["agy", "models"],
            "models": [],
            "prompt_via": "arg",
            "local": False,
            "max_concurrent": 3,
        },
        "chatgpt": {
            # OpenAI's Codex CLI (its installer or npm i -g @openai/codex, then `codex login` with a ChatGPT account or API key).
            # The brief is piped in ("-" reads stdin); --json prints JSON Lines events.
            "kind": "agent",
            # approval_policy=never: commands inside the sandbox run, and nothing waits for a person.
            "cmd": ["codex", "exec", "--json", "--model", "{model}", "--sandbox", "workspace-write",
                    "-c", "approval_policy=never", "--skip-git-repo-check", "-"],
            "plan_cmd": ["codex", "exec", "--json", "--model", "{model}", "--sandbox", "read-only",
                         "-c", "approval_policy=never", "--skip-git-repo-check", "-"],
            # Codex resumes with a subcommand (`codex exec resume <id>`), not a flag: each run starts fresh.
            "resume_args": [],
            "effort_args": ["-c", "model_reasoning_effort={effort}"],
            # The level Codex runs at when none is passed (stored as "medium (default)").
            "default_effort": "medium",
            # Dated list prices (see antigravity); an estimate only, for sessions.cost_est.
            "prices_date": "2026-12-21",
            "prices": {"gpt-6.3-astra": {"input": 8.0, "cache_read": 0.40, "output": 40.0, "est": True},
                       "gpt-6.2-sol": {"input": 2.0, "cache_read": 0.10, "output": 10.0, "est": True},
                       "gpt-6.1-terra": {"input": 1.0, "cache_read": 0.05, "output": 5.0, "est": True},
                       "gpt-6-luna": {"input": 0.10, "cache_read": 0.01, "output": 0.50, "est": True}},
            # Levels AOS offers; each model's own list (from `codex debug models`) narrows it. "ultra" is left
            # out: it hands work to sub-agents of its own, outside AOS's scheduling.
            "efforts": ["low", "medium", "high", "xhigh", "max"],
            # Codex hooks need trusting in its own UI first, so AOS's per-call guard is not attached;
            # its workspace-write sandbox keeps edits inside the worktree.
            "hooks": "",
            "models_cmd": ["codex", "debug", "models", "--bundled"],
            "models": [],
            "prompt_via": "stdin",
            "local": False,
            "max_concurrent": 3,
        },
        "ollama": {
            "kind": "text",
            "cmd": ["ollama", "run", "--nowordwrap", "--hidethinking", "{model}"],
            "plan_cmd": ["ollama", "run", "{model}"],
            "resume_args": [],
            "models_cmd": ["ollama", "list"],
            "models": [],
            "prompt_via": "stdin",
            "local": True,
            "max_concurrent": 2,
            # A local service: AOS never starts it on its own. Start it from the Machine panel;
            # until then, items routed to it wait.
            # check_port: where the running service listens (OLLAMA_HOST overrides it).
            "service": {"start": ["ollama", "serve"], "check_port": 11434, "host_env": "OLLAMA_HOST"},
        },
    },
    # The orchestrator plans, answers consults (an item stopped with a question, a used-up tier ladder, a
    # stuck review) and the chat, all in one conversation per chapter. max_turns: the most agent turns one
    # consult or chat answer may take, for CLIs that take a cap (Claude Code's --max-turns); 0 for no cap.
    # Plans have no cap. consult_model: blank keeps every consult in the chapter's conversation; a model
    # name (on the orchestrator's provider) runs the consults that need no plan history (a stuck review,
    # scope creep) as fresh calls on it.
    "orchestrator": {"provider": "claude", "model": "claude-opus-5-5", "max_turns": 15, "consult_model": ""},
    # When a new orchestrator takes over (a new chapter). mode: "epics" (a new chapter per epic you name),
    # "goals" (per goal you plan), "auto" (AOS decides), or "" (not asked yet: AOS decides and asks in Needs
    # you). trigger_weight: in auto mode, the merged-item weight that ends a chapter (an item counts 1, or
    # 2 when its type is in heavy_types or it took more than one round). cost_limit: input tokens of the
    # conversation's last call above which the chapter ends in any mode, since each call re-reads it all.
    "chapters": {"mode": "", "epic": "", "trigger_weight": 15, "heavy_types": [], "cost_limit": 300000},
    # Goals planned in waves (aos/goalrun.py). A plan that says its goal is not done becomes a run: once a
    # wave is merged, AOS plans the next by itself. enabled: off, a run stops after its current wave.
    # max_waves: the most waves one run plans. max_stalled_waves: waves in a row that merged nothing before
    # the run stops. max_spend_usd: the spend since the run started at which it stops (0: no limit, the
    # default; an option you set, never asked for at a run's start), and unpriced sessions count at their list price.
    # idle_plan_minutes: with Work without me on and no run going, how long the queue may sit empty before
    # AOS asks the orchestrator for the project's next work (0: never). idle_plan_limit: such plans in a
    # row that queue nothing before AOS stops asking and tells you. goal_check: one read-only review compares
    # the goal with what was merged before it counts as done. build_gate: "end" runs the project's tests once in a
    # built Windows player when a run is done (a failure becomes findings; "off", and any other value, does nothing).
    "goal_runs": {"enabled": True, "max_waves": 30, "max_stalled_waves": 2, "max_spend_usd": 0,
                  "idle_plan_minutes": 5, "idle_plan_limit": 2, "goal_check": True, "scene_fail_limit": 0,
                  "routes_gate": False, "build_gate": "off",
                  "web_gates": False},      # web_gates: the landing checks' findings go to the next wave's plan (off: shown, not planned)
    # plan_budgets: characters per section of the orchestrator's plan prompt (Engine._plan_parts). A section
    # over its budget is cut at a line, with a pointer to the file that holds the rest.
    "plan_budgets": {"reports": 6000, "dropped": 2000, "findings": 2500, "changes": 4000,
                     "existing": 3000, "training": 6000, "survey": 3000, "contracts": 2000,
                     "docs": 4000},
    # The curated records in .aos/records (aos/records.py). budgets: characters per file before the
    # orchestrator is asked to trim it. idle_curate_hours: accepted work waits this long for the next
    # orchestrator call to fold it in before AOS asks for a curation call of its own.
    "records": {"enabled": True, "budgets": {"rules": 8000, "knowledge": 8000, "lessons": 4000, "chapter": 3000},
                "idle_curate_hours": 6},
    # The agent behind Reports > "Draw inferences and suggest optimizations". It reads the usage data and
    # suggests cheaper or better models and effort per session type. same_as_orchestrator: use the
    # orchestrator's provider, model and effort (the default); otherwise the ones below. hours: how
    # far back the data it reads goes.
    # rework_days: how long after a merge a later fix still counts as rework of that merge. rework_types: task
    # types that count as rework (or any item naming the merged item as #id). reference_prices: USD per million
    # tokens {input, cache_read, cache_write, output} by "provider/model", "provider/*" or "*", used only to
    # estimate sessions a provider did not price.
    "optimizer": {"same_as_orchestrator": True, "provider": "claude", "model": "claude-opus-5-5", "hours": 720,
                  "rework_days": 7, "rework_types": ["bugfix", "debugging"], "reference_prices": {},
                  # auto: off by default. When on, the optimizer starts by itself after auto_after_items items
                  # have landed since its last analysis, and each suggestion becomes a card the owner applies or declines.
                  "auto": False, "auto_after_items": 100},
    # Reads each finished item's diff against its pass mark before it may merge. Reviewing needs
    # more than the cheapest tier (model-router skill, review-and-trials.md).
    "review": {"enabled": True, "provider": "claude", "model": "claude-sonnet-5-5",
               # Attempts at one tier before the next attempt moves up a tier (skill section 9).
               "max_rounds_per_tier": 3,
               # Only send-backs of these kinds (the reviewer's "kind") count toward that move: a bigger
               # model can fix them. spec and scope send-backs are about the item's definition, so they
               # stay on the tier and the orchestrator is consulted (spec: after spec_rounds of them;
               # scope: once); style counts once per tier. No kind counts. A tier never runs more than
               # twice max_rounds_per_tier rounds, whatever the kinds.
               "escalate_on": ["bug", "tests", "other"], "spec_rounds": 2,
               # A retry on the same tier (send-back, failed tests, a crash with work done, no change)
               # resumes the session's own conversation in its worktree, so it keeps what it tried and
               # why. It starts fresh instead after a round that changed nothing, on a move up a tier,
               # or once the conversation reads more than resume_limit tokens per call (0: no limit).
               "resume_retries": True, "resume_limit": 120000,
               # Reviews run in their own slots, so a wave of reviews never holds back implementers.
               "max_concurrent": 2,
               # A review costs more than a small cheap-tier item. Skip it for these task types when the
               # change is at most max_changed_lines, stayed inside its files, and its targeted check
               # passed (or it named none). Empty list: review everything.
               "skip_small": {"task_types": ["trivial", "docs", "copy"], "max_changed_lines": 40}},
    # Quality questions the reviewer of ui, bugfix and debugging items answers and AOS only records
    # (aos/quality_trial.py). False turns them off; the trial also stops by itself after 50 items a type.
    "quality_trial": {"enabled": True},
    # Each task type has a ladder of three tiers. Items start on the task type's default tier and
    # move up after repeated failures; the orchestrator must give a reason to start an item higher.
    # Resources are what one session of this type reserves; vram_gb 0 on ollama means "estimate".
    # A tier may also set max_budget_usd (blank by default: no cap), passed to Claude Code as --max-budget-usd.
    "task_types": {
        "feature":  {"default_tier": "cheap", "cpu": 1, "ram_gb": 1.0, "vram_gb": 0,
                     "about": "New behaviour across a few files",
                     "tiers": {"cheap": {"provider": "claude", "model": "claude-haiku-5-5"},
                               "mid": {"provider": "claude", "model": "claude-sonnet-5-5"},
                               "top": {"provider": "claude", "model": "claude-opus-5-5"}}},
        "bugfix":   {"default_tier": "cheap", "cpu": 1, "ram_gb": 1.0, "vram_gb": 0,
                     "about": "Fix a defect with a known reproduction",
                     "tiers": {"cheap": {"provider": "claude", "model": "claude-haiku-5-5"},
                               "mid": {"provider": "claude", "model": "claude-sonnet-5-5"},
                               "top": {"provider": "claude", "model": "claude-opus-5-5"}}},
        "tests":    {"default_tier": "cheap", "cpu": 1, "ram_gb": 1.0, "vram_gb": 0,
                     "about": "Write or extend automated tests",
                     "tiers": {"cheap": {"provider": "antigravity", "model": "gemini-4-neon-low"},
                               "mid": {"provider": "antigravity", "model": "gemini-4-neon-high"},
                               "top": {"provider": "claude", "model": "claude-opus-5-5"}}},
        "refactor": {"default_tier": "cheap", "cpu": 1, "ram_gb": 1.0, "vram_gb": 0,
                     "about": "Restructure code without changing behaviour",
                     "tiers": {"cheap": {"provider": "antigravity", "model": "gemini-4-carbon-low"},
                               "mid": {"provider": "claude", "model": "claude-sonnet-5-5"},
                               "top": {"provider": "claude", "model": "claude-opus-5-5"}}},
        "design":   {"default_tier": "mid", "cpu": 1, "ram_gb": 1.0, "vram_gb": 0,
                     "about": "Interfaces, designs and test oracles that later work is judged by",
                     "tiers": {"cheap": {"provider": "claude", "model": "claude-sonnet-5-5"},
                               "mid": {"provider": "claude", "model": "claude-opus-5-5"},
                               "top": {"provider": "claude", "model": "claude-opus-5-5"}}},
        "docs":     {"default_tier": "cheap", "cpu": 2, "ram_gb": 2.0, "vram_gb": 0,
                     "about": "Comments, READMEs, small text-only edits",
                     "tiers": {"cheap": {"provider": "claude", "model": "claude-haiku-5-5"},
                               "mid": {"provider": "claude", "model": "claude-sonnet-5-5"},
                               "top": {"provider": "claude", "model": "claude-opus-5-5"}}},
        "trivial":  {"default_tier": "cheap", "cpu": 2, "ram_gb": 2.0, "vram_gb": 0,
                     "about": "One-file mechanical change",
                     "tiers": {"cheap": {"provider": "claude", "model": "claude-haiku-5-5"},
                               "mid": {"provider": "claude", "model": "claude-sonnet-5-5"},
                               "top": {"provider": "claude", "model": "claude-opus-5-5"}}},
        # Report types read and report; they change no files and are never merged.
        "visual-check":     _tt("mid", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5", report=True,
                                about="Judge screenshots, renders or images against a written checklist; never by their maker",
                                report_commands=[LOOK_HELPER, BROWSE_HELPER]),
        "feature-review":   _tt("mid", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5", report=True,
                                about="Does a finished feature meet its design and player intent",
                                report_commands=[LOOK_HELPER, BROWSE_HELPER]),
        "code-review":      _tt("cheap", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", report=True,
                                about="Audit one small area for defects, with file:line citations"),
        "security-review":  _tt("mid", "claude-sonnet-5-5", "claude-sonnet-5-5", "claude-opus-5-5", report=True,
                                about="Read-only check of what a wave added: every entry point, who may call it "
                                      "and what is checked; findings with file:line and a named caller",
                                brief=SECURITY_REVIEW_BRIEF,
                                plan_notes="once at the end of a goal that adds sign-in, roles, payments, uploads, "
                                           "user content shown to others or a new outside call: depends on the "
                                           "items that built them and names their files."),
        "research":         _tt("cheap", "claude-haiku-5-5", ("antigravity", "gemini-4-neon-medium"), "claude-sonnet-5-5",
                                report=True, web=True, about="Look things up and report, with sources"),
        # The project survey (aos/survey.py): the agent changes no files; its final report is the PROJECT.md
        # text, which the engine checks and writes into .aos/records/PROJECT.md.
        "survey":           _tt("cheap", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", report=True,
                                about="Maps the project's layout, commands, conventions, guidance files and "
                                      "contracts into PROJECT.md"),
        "creative-writing": _tt("cheap", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5",
                                about="Story, dialogue, lore and other prose, in the project's voice"),
        "storyboard":       _tt("cheap", "claude-sonnet-5-6", ("antigravity", "gemini-4-neon-high"), "claude-opus-5-6",
                                about="Shot lists and boards; the mid tier can generate frame images"),
        # Music and sound effects. No GPU or service is granted by default: a session asks for one.
        "audio":            _tt("cheap", "claude-sonnet-5-6", "claude-opus-5-6", "claude-opus-5-6", max_running=1,
                                about="Music and sound effects, saved into the project and wired to the event "
                                      "that plays them",
                                plan_notes=AUDIO_PLAN_NOTES),
        "art-2d":           _tt("cheap", "claude-sonnet-5-6", "claude-opus-5-6", "claude-opus-5-6", cpu=1, ram=2.0,
                                about=ART_2D_ABOUT, plan_notes=ART_2D_PLAN_NOTES),
        "asset-3d":         _tt("cheap", "claude-sonnet-5-6", "claude-opus-5-6", "claude-opus-5-6", cpu=2, ram=4,
                                about=ASSET_3D_ABOUT,
                                plan_notes=ASSET_3D_PLAN_NOTES, plan_needs=["tool:blender"],
                                method_by_shape=False),
        # VGAC (Video Game Asset Creator) runs on this PC and imports what it makes into the Unity project
        # its game project is linked to, not into a worktree: so a vgac item changes no files itself and
        # reports what was made, and wiring it into the game is a separate unity-scene item.
        "vgac":             _tt("cheap", "claude-sonnet-5-6", "claude-opus-5-6", "claude-opus-5-6", report=True,
                                about=VGAC_ABOUT,
                                # The health URL comes from vgac.url (Settings); a url here overrides it.
                                needs_service={"name": "VGAC"},
                                max_running=2, max_pending_builds=6, report_commands=[VGAC_HELPER],
                                timeout_minutes=240,
                                brief=VGAC_BRIEF,
                                # VGAC imports into the Unity project, through the VGAC skill.
                                plan_notes=VGAC_PLAN_NOTES, plan_needs=["unity_project", "skill:vgac-unity-assets"]),
        "debugging":        _tt("mid", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5",
                                about="Find and fix the cause of a failure that is not yet understood",
                                brief=DEBUGGING_BRIEF, plan_notes=DEBUGGING_PLAN_NOTES),
        "ui":               _tt("mid", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5",
                                about="Screens and flows; follow with a visual-check item",
                                allow_commands=[BROWSE_HELPER], plan_notes=UI_PLAN_NOTES),
        # Software and web types. A migration runs alone because numbers and order collide across worktrees.
        "e2e":              _tt("cheap", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5",
                                about="Write or fix end-to-end tests that drive the running app in a browser; "
                                      "one user flow per item",
                                allow_commands=[BROWSE_HELPER], plan_notes=E2E_PLAN_NOTES),
        "migration":        _tt("mid", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5",
                                about="Database schema and data migrations; one migration per item",
                                max_running=1, plan_notes=MIGRATION_PLAN_NOTES),
        "dependency":       _tt("cheap", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5",
                                about="Add, upgrade or remove a package; the item claims the lockfiles it changes",
                                allow_commands=list(DEPENDENCY_COMMANDS), plan_notes=DEPENDENCY_PLAN_NOTES),
        "unity-scene":      _tt("cheap", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5",
                                about="Unity C# and text edits to scenes and assets that need no Unity run; "
                                      "compiled and checked later by the batch's headless Unity",
                                brief=UNITY_SCENE_BRIEF,
                                plan_notes=UNITY_SCENE_PLAN_NOTES, plan_needs=["unity_project"]),
        # Work that only Unity itself can do runs in a persistent copy of the project (a lane), so it
        # does not import the whole project from scratch for every item. tools.unity.lanes says how many
        # copies there are; each holds one item at a time. The session reserves little (cpu, ram): the agent
        # mostly waits, and each Unity run it starts reserves the tool's own cpu, ram and vram.
        "unity-editor":     _tt("cheap", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5", cpu=1, ram=2,
                                about="Work that needs Unity to run: editor generators and menus, prefabs and "
                                      "assets Unity must serialize, Addressables, imports, editor audits and tests",
                                lane=True, needs_tool="unity", allow_commands=[UNITY_HELPER],
                                timeout_minutes=180, brief=UNITY_EDITOR_BRIEF,
                                # Unity starts with a graphics device (still -batchmode, no window), so
                                # Editor code can render a camera to a picture. False: -nographics.
                                graphics=True,
                                plan_notes=UNITY_EDITOR_PLAN_NOTES, plan_needs=["unity_project"]),
        "build-config":     _tt("cheap", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5",
                                about="Build scripts, CI, packages and project settings"),
        "balance":          _tt("cheap", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5",
                                about="Numbers, tuning and simulations"),
        "copy":             _tt("cheap", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-sonnet-5-5",
                                about="UI text, labels and localization strings"),
        # Game checks (game-unity pack). The three that run the game share unity-editor's lane, so the
        # project's Library is imported once; they report and change no files.
        "integration-check": _tt("cheap", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5", report=True,
                                 cpu=1, ram=2,
                                 about="Is what was built reachable in the running game: walks each feature's route "
                                       "from the boot scene in PlayMode and scans for code nothing uses",
                                 lane="unity-editor", needs_tool="unity", graphics=True,
                                 report_commands=[UNITY_HELPER, LOOK_HELPER, ORPHANS_HELPER], timeout_minutes=180,
                                 brief=PLAY_BRIEF + INTEGRATION_CHECK_BRIEF, plan_needs=["unity_project"],
                                 plan_notes="proves what a wave built is in the game. List the features to reach in "
                                            "the description."),
        "playtest":         _tt("mid", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5", report=True,
                                cpu=1, ram=2,
                                about="Plays timed journeys through the built game and judges fun, pacing and "
                                      "feedback against the design brief",
                                lane="unity-editor", needs_tool="unity", graphics=True,
                                report_commands=[UNITY_HELPER, LOOK_HELPER], timeout_minutes=180,
                                brief=PLAY_BRIEF + PLAYTEST_BRIEF_KIT, plan_needs=["unity_project"],
                                plan_notes="after gameplay work: depends on the items it plays. Say which loop steps "
                                           "and journeys to play."),
        "scene-check":      _tt("mid", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5", report=True,
                                cpu=1, ram=2,
                                about="Judges scenes as the player sees them: scale against the player, composition, "
                                      "readability and mood",
                                lane="unity-editor", needs_tool="unity", graphics=True,
                                report_commands=[UNITY_HELPER, LOOK_HELPER], timeout_minutes=120,
                                brief=PLAY_BRIEF + SCENE_CHECK_BRIEF, plan_needs=["unity_project"],
                                plan_notes="after art or level work lands in a scene: name the scenes and places to "
                                           "capture."),
        "pillar-review":    _tt("mid", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5", report=True,
                                about="Checks the game against its pillars and tone from the play reports and changes",
                                brief=PILLAR_REVIEW_BRIEF,
                                plan_notes="once per epic, after its playtest and scene-check items."),
        "triage":           _tt("mid", "claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5", report=True,
                                about="Merges check reports into one ranked fix list for the next wave",
                                brief=TRIAGE_BRIEF,
                                plan_notes="after check items: depends on them and names their reports."),
    },
    # Bumped when default task types are added; older configs get the new types once.
    "task_types_version": 37,         # 37: unity-scene brief and notes put new game logic in engine-free assemblies with dotnet test. 36: art plan notes ask for a kind: line. 35: art-2d (2D concept sheets and pictures) is a task type; concept pictures are not asset-3d. 34: real meshes for characters, hands and held items (asset-3d and vgac notes, asset-3d skills). 33: several Unity lanes (tools.unity.lanes); lane types reserve cpu 1, ram 2 per session and lose max_running 1. 32: Opus and Sonnet back to 5.5 except the art types (ART_TYPES). 31: chapters.cost_limit went from 150000 to 300000. 30: the playtest fills in the fun sheet (aos/funsheet.py). 29: security-review report type; landing_checks and goal_runs.web_gates settings. 28: debugging has a brief (the cause first) and a plan note for Unity or app runs. 27: the scene check and playtest kit give fixed verdict lines. 26: lane briefs say to combine Unity runs with --then. 25: Opus and Sonnet 5.5 became 5.6. 24: bursts skip the settled picture; notes on props, VGAC, UI text, debugging
                                      # 22: play checks capture into the evidence folder
    # The game's one-page design brief (pillars, core loop, tone, first ten minutes, fun bar), relative to
    # the repository. While the game-unity pack is on, the planner and every session read it; when it is
    # missing, the next plan starts with a design item that writes it.
    "design_brief": "docs/design-brief.md",
    # The game's one-page art bible (palette, shapes, lighting, camera, scale, UI tokens, references),
    # relative to the repository. When it is missing, a plan's first art item writes it.
    "art_bible": "docs/art-bible.md",
    # Project packs (aos/packs.py): the kinds of work this project does. null = not chosen yet: AOS uses
    # what it detects from the files and asks once in Needs you. Otherwise a list of pack names;
    # "software" is always on. A task type whose packs are all off is left out of plans.
    "packs": None,
    # What detection suggested when this repository was first opened (shown in the Needs you card).
    "packs_suggested": None,
    # Which task types plans offer. A type is in use unless its plan_needs (or, without them, its
    # needs_tool) names something this project lacks: "unity_project" (a Unity project found or set),
    # "tool:<name>" (a tool under "tools" that is enabled and found), "skill:<name>" (that skill is on
    # the type). include forces types in, exclude forces them out (exclude wins).
    "plan_types": {"include": [], "exclude": []},
    # Task loadouts (aos/loadouts.py): named snapshots of the routing settings, and the one last applied or
    # saved ("" for none). Built-in loadouts are computed, never stored here.
    "loadouts": {},
    "loadout_active": "",
    # Headless tools that checks can call by name: a check starting with "unity" or "blender" runs
    # that program headless. exe empty means "find it". where: "batch" runs the tool only in the
    # integration worktree (Unity: each worktree is a separate project that would reimport everything);
    # "anywhere" also allows it in item checks. exclusive: one run at a time per project folder.
    "tools": {
        # editors_dir: the folder holding one subfolder per editor version (Unity Hub's install location),
        # searched before the Hub's default folders. Empty = only the defaults.
        "unity": {"enabled": True, "exe": "", "editors_dir": "", "project_path": "", "exclusive": True, "where": "batch",
                  "cpu": 4, "ram_gb": 8.0, "vram_gb": 2.0, "timeout_minutes": 45,
                  # Copy the main checkout's Library into the integration worktree once (can be many GB).
                  "seed_library": False,
                  # A batch check with -runTests is split across this many copies of the project,
                  # run at the same time (each copy keeps its own Library). 1 = no split.
                  "shards": 1,
                  # Unity lanes: copies of the project that unity-editor items and play checks run in at the
                  # same time, one item each (_lane-unity-editor, then _lane-unity-editor-2 ...). Each keeps
                  # its own Library: disk the size of one project copy, and one import the first time. 1 to 4.
                  "lanes": 1,
                  # Unity Editor instances AOS may have open on this computer at once: Unity Personal allows 3.
                  # Unity lane items, the copies of a sharded batch check and batch Unity runs share it.
                  "max_instances": 3,
                  # The Unity Accelerator (cache server) as host:port, such as 127.0.0.1:10080. Empty = off. When
                  # set, every Unity start AOS makes gets the cache-server arguments (aos/unity_runs.py).
                  "accelerator": "",
                  # The card Unity's graphics runs use (unity-editor items started with a graphics device):
                  # gpu_index is what Unity's -force-device-index takes, the card's place in Direct3D's
                  # adapter list, which is not nvidia-smi's order; gpu_uuid is the same card's nvidia-smi UUID,
                  # so AOS can find its index again if the list changes. None/empty: Unity picks the card
                  # driving the main monitor.
                  "gpu_index": None, "gpu_uuid": ""},
        "blender": {"enabled": True, "exe": "", "exclusive": False, "where": "anywhere",
                    "cpu": 2, "ram_gb": 4.0, "vram_gb": 2.0, "timeout_minutes": 15},
        # Not a program checks call. browsers_path: where AOS's own Playwright keeps its browsers, passed as
        # PLAYWRIGHT_BROWSERS_PATH. Empty = not chosen: AOS never falls back to Playwright's own folder
        # under %LOCALAPPDATA% (the C: drive).
        "playwright": {"enabled": False, "browsers_path": ""},
    },
    # AOS's look command (aos/look.py), which sessions use instead of opening screenshots themselves:
    # the vision model it calls, the long edge images are shrunk to first (pixels), and the command
    # that runs the model (empty: Claude Code, "claude -p"; a JSON list with {model}, prompt on stdin).
    # judge_model is for `look judge`, which weighs looks, not facts.
    # consistency_check: each new 3D model is shown to judge_model beside the last approved ones, and a
    # difference in style is a warning in the review tab (aos/consistency.py).
    # redirect_temp points each session's TEMP and TMP into its scratch folder, which is deleted after.
    "vision": {"model": "claude-haiku-5-5", "judge_model": "claude-sonnet-5-5", "max_edge": 1280, "cmd": [], "redirect_temp": True,
               "consistency_check": False},
    # Extra checks run once per batch after test_command, for example
    # "unity -runTests -testPlatform EditMode -testResults results.xml".
    "batch_checks": [],
    # Marks on checks, by command (a batch check or test_command): "fast" checks run first, so a cheap failure
    # (a dotnet test, a lint) stops the batch before any Unity run starts; the culprit search keeps the order.
    # "seat_free" says the check needs no Unity seat and no local tool, so it could run on another machine;
    # stored and shown only, nothing places it elsewhere yet.
    "batch_check_marks": {},
    # Run after every landing, beside the Current look pictures (aos/screens.py). commands: each is run in the
    # merged tree and a non-zero exit is a finding with the last lines of its output. Empty: nothing runs, and
    # AOS names no scanner. They are commands, so the trust rule covers them (GATED), as batch_checks is.
    "landing_checks": {"commands": []},
    # A52 upkeep: off, so nothing new runs and no card appears. On: the built-in checks run on their cadence (the full
    # test command weekly when nothing merged in the last day, and a model check against the lists in aos/models.py's
    # providers), then each owner check: name, command (run with no shell, like test_command) and days. Each result is
    # a Needs you card with "Plan this" and "Not now"; one open card per check. Commands are trusted (GATED).
    "upkeep": {"on": False, "checks": []},
    # A53 model trial: a model name in the tiers that has never run gets one card, "Try it" or "Not now". Only on Try it
    # does `share` (the fraction, by random draw) of the next `items` new items of one cheap, well-tested task type go to
    # that model, recorded apart; then the trial ends by itself. Nothing starts without the click and no setting changes.
    "model_trial": {"share": 0.1, "items": 30},
    # Checks run in an item's worktree after its session ends and before its targeted test, for example a build,
    # a typecheck or a lint: the same rules as the targeted test (allowed programs, no shell, the same timeout).
    # A real failure goes back to the same conversation with its output; a check that could not run is noted
    # for the reviewer. Empty: nothing runs. Proposed by the survey, applied when you approve it (GATED).
    "pre_review_checks": [],
    # Housekeeping, checked hourly. Finished work older than clear_after_days is cleared (hidden).
    # Cleared work older than delete_files_after_days loses its files (logs, prompts, evidence, any
    # worktree or branch left behind); older than delete_after_days its database rows go too, with
    # activity entries that old. The rows are small and feed Reports and the optimizer, so they are
    # kept longer than the files. 0 turns a step off.
    "housekeeping": {"clear_after_days": 7, "delete_files_after_days": 30, "delete_after_days": 120},
    # Working on its own. A failed attempt is retried up the tier ladder; a hiccup (app restart, a git
    # lock, a session that could not start) is retried on the same tier up to infra_retries times. When
    # the ladder is used up, a review and its implementer keep disagreeing, or an agent asks a question,
    # the orchestrator is consulted first (at most consults_per_item times per item); only what it
    # cannot settle comes to you. Once you have answered a question on an item, a new question on it
    # gets up to answered_question_consults more consults, so the orchestrator can settle a repeat from
    # your earlier answers.
    "autonomy": {"retry_failures": True, "infra_retries": 3, "consult_orchestrator": True,
                 "consults_per_item": 2, "answered_question_consults": 4,
                 # Minutes a queued item may be stuck (a dependency that can never finish) before AOS asks the
                 # orchestrator what to do about it. 0 turns the watchdog off.
                 "deadlock_minutes": 10},
    # Every session runs AOS's guard as a hook (Claude Code and Antigravity; Ollama's file blocks
    # get the same checks): it keeps the session to its role and worktree, refuses git commands that are
    # the coordinator's job, and restates the role after the CLI summarizes the conversation. Files
    # under "protect" are the coordinator's or the project's own guard rails, never a work item's.
    # A change to a protected file never merges on its own: the item waits for you to merge it anyway
    # or send it back (MCP servers, skills and agents included, since they take effect after a merge).
    "guard": {"enabled": True,
              # The most characters one Read may bring into the orchestrator's conversation, which every later
              # call reads again; a larger file is searched or read in parts. Logs, evidence and guidance.md
              # have a lower limit (guard.BULK_READ). 0: no limit.
              "orchestrator_read_chars": 20000,
              "protect": [".git", ".aos", ".agents/plugins/aos-guard", ".agents/hooks.json",
                          ".claude/settings.json", ".claude/settings.local.json", ".claude/hooks",
                          ".mcp.json", ".claude/skills", ".agents/skills", ".claude/agents"],
              # Files that tools rewrite on their own (Unity regenerates .vscode/settings.json for the
              # lane's solution). Before it commits a session's work, the coordinator puts these back as
              # they are on the base branch, unless the item claims them. Globs as in an item's files.
              "revert_generated": [".vscode/settings.json"],
              # Sessions may run shell commands, and the guard decides each one: implementers run
              # what their work needs in their worktree; the orchestrator, reviewers and reports run
              # read-only commands. Off: CLIs keep their own headless rules (most refuse every command).
              "shell": True,
              # With shell off: the commands sessions may still run without asking (Claude: commands
              # starting with an entry; Antigravity: exactly an entry). Read-only roles get only the
              # read-only ones. "Allow" on a refused command in Needs you adds to this list.
              "allow_commands": ["python", "py", "pytest", "dotnet", "node", "npm test", "npm run", "npx",
                                 "git log", "git show", "git diff", "git blame", "git status", "git ls-files",
                                 "git grep", "ls", "dir", "cat", "type", "head", "tail", "wc", "rg", "grep",
                                 "findstr", "find", "Get-Content", "Get-ChildItem", "Select-String",
                                 "Measure-Object", "Test-Path"],
              # Commands no session may run (regular expressions, matched at the start of each part
              # of a command line): installs, downloads, Unity (the coordinator runs it), system changes.
              "deny_commands": [r"(pip3?|py(thon3?)?\s+-m\s+pip)\s+install", r"npm\s+(i|install)\s+.*(-g|--global)",
                                r"(winget|choco|scoop)\b", r"(curl|wget|invoke-webrequest|iwr|invoke-restmethod|irm)\b",
                                r"(shutdown|restart-computer|stop-computer|format)\b", r"reg\s+(add|delete)",
                                r"(unity|unity\.exe|unity hub|unityhub)\b", r"(gh|ssh|scp)\b"]
                                + PLAYWRIGHT_INSTALL_DENY},
    # How agents write tests. The rules come from .aos/TESTING.md if the project has one,
    # else AOS's built-in rules. New test cases an item may add before the reviewer wants a
    # reason (a table of cases in one parameterized test counts once).
    "testing": {"policy_doc": "", "max_new_tests_per_item": 6},
    # A model-router skill folder: "aos:model-router" is the copy bundled in aos-skills/, a path another copy.
    # No prompt reads it (the planner's routing rules are in providers.PLAN_BRIEF); kept for existing configs.
    "skill_dir": "aos:model-router",
    # The project's orchestrator training document (skill template templates/training.md).
    # Empty means <repo>/.aos/TRAINING.md if it exists. Its "Briefs" section is pasted
    # into every implementer brief; the whole document goes to the orchestrator.
    "training_doc": "",
    # One row per session, shared with the model-router skill. Empty turns it off.
    "routing_log": "~/.claude/model-router/routing.log",
    # Targeted tests the orchestrator names for an item are run by the app in the item's worktree,
    # but only if the command starts with one of these. Empty means "the first word of test_command".
    "allowed_test_prefixes": [],
    "targeted_test_timeout_minutes": 10,
    "limits": {
        "max_sessions": 6,
        # Ready pool folders (_pool-<n>) kept in stock by making them in the background while work is queued or
        # running, so a start seldom waits for a full copy. 0 turns it off. Counts within max_sessions.
        "spare_folders": 2,
        "cpu_headroom_pct": 15,
        "ram_headroom_gb": 4.0,
        "vram_headroom_gb": 1.0,
        "session_timeout_minutes": 60,
        # A session still writing to its log at its limit gets this share of the limit once more (at least
        # 10 minutes). 0 turns that off: every session stops at its limit.
        "timeout_extend_pct": 50,
        # A local model that fits on no GPU may run split between GPU and system RAM (slower).
        "allow_cpu_offload": True,
    },
    "batch": {
        "auto": True,
        "min_items": 3,          # start a batch once this many items are ready...
        "max_wait_minutes": 20,  # ...or once the oldest ready item has waited this long
        "max_items": 8,
        # When a batch fails and the bisect blames an item that only ever failed with others merged, test it
        # once on its own to tell a single culprit from an interaction between items (recorded in the Reports
        # data, never changes what happens to the item). Costs one extra test run per such item.
        "probe_interactions": True,
        # When untracked files in the main checkout are in the way of a batch's merge, clear them and go on
        # instead of waiting for you: files the merge brings unchanged are deleted, others are stashed.
        "clear_untracked": False,
        # How often an item whose work conflicts with other merged work is redone with its branch kept and the
        # current code merged into it (counted over the item's chain). Past it the item stays "conflict".
        "conflict_rounds": 2,
        # A building item starts once each dependency left has passed review and waits for a batch, on those
        # branches merged into its worktree, instead of waiting for them to merge (earlystart.py). It lands with
        # them or after them; if one fails its batch, is sent back or replaced, the item starts again, with no
        # round used. Run and check types always wait for the merge. On by default: dependency waits were the
        # largest wait in the projects measured, and a restart costs only the dependent's own building time.
        "start_on_ready": True,
    },
    # Plans from the orchestrator land as "proposed" until approved, unless this is on.
    "auto_approve_plans": False,
    # VGAC work: check in the files each vgac item made by itself, and add an item that wires and tests
    # them in the game when the plan has none. The game's VGAC project itself is AOS state, not a setting.
    # url: where VGAC listens (the health check, and VGAC_URL for vgac sessions). exe: optional, VGAC's program;
    # when set, Settings offers Open VGAC, which starts it only when you press it.
    "vgac": {"auto_commit": True, "auto_wire": True, "url": "http://127.0.0.1:8765", "exe": ""},
    # Refuse to start an item whose claimed files overlap a running item's claims.
    "enforce_file_locks": True,
    # Claude Code sessions start with only the tools their role needs, no MCP servers or claude.ai
    # connectors (Gmail, Drive...) unless the task type names them in "mcp_servers", and, for work
    # sessions, the task type's own skills written into the brief instead of every installed skill listed.
    # A task type can set "tools" (a comma list of Claude Code tools) for its work sessions.
    "lean_sessions": True,
    # Which Claude Code settings a lean session loads. "project,local" leaves out your own user settings:
    # the plugins, hooks and personal CLAUDE.md you set up for yourself. Add "user" to keep them, or set
    # null to let Claude Code decide.
    "session_setting_sources": "project,local",
    # Researched recommendations on the Needs you cards that are a real decision (aos/adviser.py). Off, and
    # without a model, until one has passed the trial: switching it on asks for one. effort: left out, the CLI decides.
    "needs_advice": {"enabled": False, "provider": "claude", "model": "",
                     "per_day": 20},                 # sessions in any 24 hours; 0: no limit
    # The New project wizard (aos/wizard.py). web: the planner may search. max_spend_usd and max_turns cap the
    # planning sessions; max_spend_usd 0 means no limit, otherwise planning stops and asks at that spend.
    # stages: {stage: {"provider", "model", "effort"}}, empty takes the stage's default. auto_epics: once an epic
    # is finished the next one is written, approved and started by the orchestrator, the user there or not;
    # off, that happens only while Work without me is on (away_epics) and otherwise waits for the user.
    "planning": {"web": True, "critic": True, "away_epics": True, "auto_epics": True, "max_spend_usd": 0, "max_turns": 40,
                 "turn_timeout_minutes": 20, "stages": {}},
    # Concept pictures (aos/pictures.py). tool: "comfyui" draws them, "upload" waits for your own pictures.
    # url: the ComfyUI on this computer that draws them. gpu: the UUID (from nvidia-smi) of the card ComfyUI was
    # started on with --cuda-device; AOS does not start ComfyUI. Blender and other VRAM reservations then prefer
    # another card, and Ollama never goes there. Empty: AOS does not know, and picks cards by free memory.
    "pictures": {"tool": "comfyui", "url": "http://127.0.0.1:8189", "gpu": ""},
    # The UUID of the card Ollama runs on. AOS starts `ollama serve` with CUDA_VISIBLE_DEVICES set to it, and
    # Ollama sessions reserve VRAM only there. A UUID, not an index, because index order can change. Empty: no pin.
    "ollama_gpu": "",
}
# The built-in providers a saved config has been offered. A saved "providers" replaces the built-in list
# whole, so a provider added to AOS later is added on load unless its name is here: one the user took out
# stays out.
DEFAULTS["providers_known"] = sorted(DEFAULTS["providers"])
# The Jira MCP fetch session uses the cheapest Claude tier the task types already use.
DEFAULTS["jira"]["mcp_model"] = DEFAULTS["task_types"]["trivial"]["tiers"]["cheap"]["model"]


TIERS = ("cheap", "mid", "top")


def planner_notes(tt):
    """What the planner reads about one task type: its built-in notes, then the lines the owner added from the
    optimizer's suggestions. The two are kept apart, so an update can change the built-in text."""
    added = tt.get("added_notes")
    lines = [tt.get("plan_notes") or "", *(added if isinstance(added, list) else [])]
    if tt.get("method_by_shape") is True:
        lines.append(METHOD_BY_SHAPE_NOTE)
    return "\n".join(t for t in (str(x).strip() for x in lines) if t)


def packs_normalize(names):
    from . import packs
    return packs.normalize(names)


def normalize_task_types(task_types):
    """Older configs gave a task type one provider and model. Turn that into a tier ladder: the old
    model becomes the cheap tier and the higher tiers come from the default type of the same name."""
    out = {}
    for name, tt in task_types.items():
        tt = copy.deepcopy(tt)
        if "tiers" not in tt:
            base = DEFAULTS["task_types"].get(name, DEFAULTS["task_types"]["feature"])
            tiers = copy.deepcopy(base["tiers"])
            if tt.get("provider") and tt.get("model"):
                tiers["cheap"] = {"provider": tt.pop("provider"), "model": tt.pop("model")}
            tt["tiers"] = tiers
            tt.setdefault("default_tier", "cheap")
        for t in TIERS:
            tt["tiers"].setdefault(t, tt["tiers"].get("cheap") or next(iter(tt["tiers"].values())))
        if tt.get("default_tier") not in TIERS:
            tt["default_tier"] = "cheap"
        # Older dashboards dropped "produces" on Save; restore it for the default report types unless
        # it was set on purpose (for example "produces": "code").
        base = DEFAULTS["task_types"].get(name, {})
        if "produces" in base and "produces" not in tt:
            tt["produces"] = base["produces"]
        out[name] = tt
    return out


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in ("task_types", "providers"):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


CHECK_MARKS = ("fast", "seat_free")


def clean_check_marks(marks):
    """batch_check_marks as stored: command -> the known marks it has, in CHECK_MARKS order; others dropped."""
    out = {}
    for cmd, m in (marks.items() if isinstance(marks, dict) else ()):
        if isinstance(cmd, str) and cmd.strip() and isinstance(m, list):
            kept = [k for k in CHECK_MARKS if k in m]
            if kept:
                out[cmd.strip()] = kept
    return out


def batch_check_order(cfg):
    """The batch's checks in the order they run: the test command and batch_checks, those marked fast first,
    each group in its own order. One list for the whole batch and the culprit search alike."""
    checks = [c.strip() for c in [cfg["test_command"], *cfg["batch_checks"]] if (c or "").strip()]
    try:
        marks = cfg["batch_check_marks"] or {}
    except KeyError:
        marks = {}
    fast = [c for c in checks if "fast" in (marks.get(c) or [])]
    return fast + [c for c in checks if c not in fast]


class StaleConfig(ValueError):
    """The settings were changed (by another tab, the optimizer or AOS itself) after the page that is
    saving them loaded them; saving would quietly undo that change, such as a task type added since."""


# Keys a repo's own .aos/config.json could use to run commands, start work, read or write files outside
# the repo, or loosen the guard. A cloned repo may carry an attacker's config, so until the user trusts
# the exact file (aos/trust.py) these come from DEFAULTS and nothing starts.
GATED = ("providers", "test_command", "setup_command", "worktree_setup", "dev_server", "machines", "machine_use", "batch_checks", "batch_check_marks", "landing_checks", "upkeep", "pre_review_checks", "allowed_test_prefixes", "guard", "tools",
         "worktree_root", "routing_log", "skill_dir", "training_doc", "lean_sessions", "auto_approve_plans", "session_setting_sources", "local_mode", "remote", "needs_advice")
GATED_PARTS = {"batch": ("auto",), "vgac": ("url", "exe"), "vision": ("cmd", "consistency_check"), "testing": ("policy_doc",), "review": ("enabled",),
               "planning": ("web", "max_spend_usd", "max_turns", "stages")}
GATED_TYPE_KEYS = ("mcp_servers", "tools", "allow_commands", "report_commands", "graphics", "grants", "web")
EFFORTS = ("low", "medium", "high", "xhigh", "max")           # the same as providers.EFFORTS
UNTRUSTED = ("This repository's .aos/config.json is not trusted yet, so AOS uses its own defaults for its "
             "commands and starts nothing. Trust it, or use AOS's defaults, from Needs you first.")


def gate(data):
    """data with every gated key taken from DEFAULTS. A task type AOS does not know loses its gated keys."""
    out = copy.deepcopy(data)
    for k in GATED:
        out[k] = copy.deepcopy(DEFAULTS[k])
    for k, parts in GATED_PARTS.items():
        if not isinstance(out.get(k), dict):
            out[k] = copy.deepcopy(DEFAULTS[k])
        for p in parts:
            out[k][p] = copy.deepcopy(DEFAULTS[k][p])
    for name, tt in (out.get("task_types") or {}).items():
        base = DEFAULTS["task_types"].get(name, {})
        for p in GATED_TYPE_KEYS:
            if p in base:
                tt[p] = copy.deepcopy(base[p])
            else:
                tt.pop(p, None)
    return out


def differences(full, safe, prefix=""):
    """[{key, value}] for each value in full that safe does not have (value None: full leaves it out)."""
    if not (isinstance(full, dict) and isinstance(safe, dict)):
        return [] if full == safe else [{"key": prefix.rstrip("."), "value": full}]
    out = []
    for k, v in full.items():
        if k not in safe:
            out.append({"key": prefix + k, "value": v})
        elif v != safe[k]:
            out += differences(v, safe[k], prefix + k + ".")
    out += [{"key": prefix + k, "value": None} for k in safe if k not in full]
    return out


def _number(v, default, lo, hi, cast=float):
    """v as a number within [lo, hi], else default. Settings and repo files may hold anything."""
    if isinstance(v, bool):
        return default
    try:
        n = float(v)
    except (TypeError, ValueError):
        return default
    if n != n or n < lo or n > hi:
        return default
    return int(n) if cast is int else n


def _consult_to_orchestrator(loaded):
    """Consults and chat had a model of their own; they now run on the orchestrator, in its conversation.
    A saved turn cap for them moves to the orchestrator, before the defaults fill one in. Changes loaded."""
    co = loaded.get("consult") if isinstance(loaded, dict) else None
    orch = loaded.get("orchestrator") if isinstance(loaded, dict) else None
    if isinstance(co, dict) and "max_turns" in co and isinstance(orch, dict) and "max_turns" not in orch:
        orch["max_turns"] = co["max_turns"]
    return loaded


def tidy_routes(v):
    """dev_server.screens cleaned: at most 20 different routes, each a path on the project's own server."""
    out = []
    for r in v if isinstance(v, list) else []:
        r = r.strip() if isinstance(r, str) else ""
        if r.startswith("/") and not r.startswith("//") and "\\" not in r and r not in out:
            out.append(r)
    return out[:20]


def tidy(data):
    """Coerce the values the dashboard puts into its HTML to their types, keep effort levels to the known
    ones, and give an older protect list the protections added since. Changes data in place."""
    provs = data.get("providers")
    for name, p in (provs.items() if isinstance(provs, dict) else []):
        if not isinstance(p, dict):
            continue
        base = DEFAULTS["providers"].get(name, {})
        if "max_concurrent" in p:
            p["max_concurrent"] = _number(p["max_concurrent"], base.get("max_concurrent", 1), 1, 64, int)
        if "efforts" in p:
            p["efforts"] = [e for e in p["efforts"] if e in EFFORTS] if isinstance(p["efforts"], list) else list(EFFORTS)
    if isinstance(provs, dict) and isinstance(provs.get("claude"), dict):
        cp = provs["claude"]
        if "cache_ttl_review" in cp and cp["cache_ttl_review"] not in ("", "5m", "1h"):
            cp["cache_ttl_review"] = ""
        if "price_step_tokens" in cp:
            steps = cp["price_step_tokens"]
            cp["price_step_tokens"] = {str(m).strip(): int(_number(n, 0, 1, 10_000_000, int))
                                       for m, n in (steps.items() if isinstance(steps, dict) else [])
                                       if str(m).strip() and _number(n, 0, 1, 10_000_000, int)}
    for sect in ("orchestrator", "review", "optimizer", "needs_advice"):
        s = data.get(sect)
        if isinstance(s, dict) and "effort" in s and s["effort"] not in EFFORTS:
            s.pop("effort")
    data.pop("consult", None)            # see _consult_to_orchestrator
    if "loadouts" in data and not isinstance(data["loadouts"], dict):
        data["loadouts"] = {}
    if "loadout_active" in data and not isinstance(data["loadout_active"], str):
        data["loadout_active"] = ""
    ws = data.get("worktree_setup")
    if isinstance(ws, dict):
        base = DEFAULTS["worktree_setup"]
        for k in ("copy_files", "install_when_changed"):
            v = ws.get(k)
            ws[k] = [str(x).strip() for x in v if str(x).strip()] if isinstance(v, list) else list(base[k])
        v = ws.get("install_in")
        ws["install_in"] = [x for x in base["install_in"] if x in v] if isinstance(v, list) else list(base["install_in"])
        for k in ("install_command", "cache_dir"):
            ws[k] = ws[k].strip() if isinstance(ws.get(k), str) else base[k]
        if not isinstance(ws.get("env"), dict):
            ws["env"] = {}
        ws["env"] = {str(k): str(v) for k, v in ws["env"].items() if str(k).strip()}
        pt = ws.get("ports") if isinstance(ws.get("ports"), dict) else {}
        ws["ports"] = {"enabled": bool(pt.get("enabled", False)),
                       "start": _number(pt.get("start"), 41000, 1024, 65000, int),
                       "per_worktree": _number(pt.get("per_worktree"), 1, 1, 50, int)}
        ws["install_cpu"] = _number(ws.get("install_cpu"), 1, 0, 1024)
        ws["install_ram_gb"] = _number(ws.get("install_ram_gb"), 1.0, 0, 1024)
        ws["install_parallel"] = _number(ws.get("install_parallel"), 1, 1, 2, int)
    dv = data.get("dev_server")
    if isinstance(dv, dict):
        base = DEFAULTS["dev_server"]
        for k in ("command", "url"):
            dv[k] = dv[k].strip() if isinstance(dv.get(k), str) else base[k]
        dv["url"] = dv["url"] or base["url"]
        dv["start_timeout_s"] = _number(dv.get("start_timeout_s"), base["start_timeout_s"], 1, 3600, int)
        v = dv.get("for_types")
        dv["for_types"] = [str(x).strip() for x in v if str(x).strip()] if isinstance(v, list) else list(base["for_types"])
        dv["for_batch"] = bool(dv.get("for_batch", False))
        dv["screens"] = tidy_routes(dv.get("screens"))
        if dv["command"] and isinstance(ws, dict):
            ws["ports"]["enabled"] = True             # the server gets its own port from the worktree's ports
    rt = data.pop("remote_tests", None)                # the older single test machine: the first machines row
    if rt is not None and not data.get("machines"):
        from . import machines as _machines
        row = _machines.from_remote_tests(rt)
        if row:
            data["machines"] = [row]
    if "machines" in data:
        from . import machines as _machines
        data["machines"] = _machines.tidy(data.get("machines"))
    if "machine_use" in data or "test_reservation" in data:
        from . import machines as _machines
        data["machine_use"] = _machines.tidy_use(data.get("machine_use"))
        data["test_reservation"] = _machines.tidy_reservation(data.get("test_reservation"))
    na = data.get("needs_advice")
    if isinstance(na, dict):
        na["enabled"] = na.get("enabled") is True
        na["per_day"] = _number(na.get("per_day"), DEFAULTS["needs_advice"]["per_day"], 0, 1000, int)
    op = data.get("optimizer")
    if isinstance(op, dict):
        base = DEFAULTS["optimizer"]
        op["rework_days"] = _number(op.get("rework_days"), base["rework_days"], 1, 60)
        v = op.get("rework_types")
        op["rework_types"] = ([str(x).strip() for x in v if str(x).strip()] if isinstance(v, list)
                              else list(base["rework_types"]))
        rp = op.get("reference_prices")
        prices = {}
        for name, pr in (rp.items() if isinstance(rp, dict) else []):
            if not isinstance(pr, dict) or not str(name).strip():
                continue
            vals = {k: _number(pr.get(k), None, 0, 1_000_000) for k in ("input", "cache_read", "cache_write", "output")}
            if all(x is not None for x in vals.values()):
                prices[str(name).strip()] = vals
        op["reference_prices"] = prices
        op["auto"] = op.get("auto") is True
        op["auto_after_items"] = _number(op.get("auto_after_items"), base["auto_after_items"], 1, 100000, int)
    chs = data.get("chapters")
    if isinstance(chs, dict):
        if chs.get("mode") not in ("", "epics", "goals", "auto"):
            chs["mode"] = ""
        if "trigger_weight" in chs:
            chs["trigger_weight"] = _number(chs["trigger_weight"], 15, 1, 1000, int)
        if "cost_limit" in chs:
            chs["cost_limit"] = _number(chs["cost_limit"], 300000, 0, 10_000_000, int)
    gr = data.get("goal_runs")
    if isinstance(gr, dict):
        base = DEFAULTS["goal_runs"]
        gr["enabled"] = bool(gr.get("enabled", base["enabled"]))
        gr["goal_check"] = bool(gr.get("goal_check", base["goal_check"]))
        gr["max_waves"] = _number(gr.get("max_waves"), base["max_waves"], 1, 1000, int)
        gr["max_stalled_waves"] = _number(gr.get("max_stalled_waves"), base["max_stalled_waves"], 1, 100, int)
        gr["max_spend_usd"] = _number(gr.get("max_spend_usd"), base["max_spend_usd"], 0, 1_000_000, float)
        gr["idle_plan_minutes"] = _number(gr.get("idle_plan_minutes"), base["idle_plan_minutes"], 0, 1440, float)
        gr["idle_plan_limit"] = _number(gr.get("idle_plan_limit"), base["idle_plan_limit"], 1, 100, int)
        gr["scene_fail_limit"] = _number(gr.get("scene_fail_limit"), base["scene_fail_limit"], 0, 100, int)
        gr["routes_gate"] = bool(gr.get("routes_gate", base["routes_gate"]))
        gr["web_gates"] = bool(gr.get("web_gates", base["web_gates"]))
        gr["build_gate"] = "end" if gr.get("build_gate") == "end" else "off"
    if "batch_check_marks" in data:
        data["batch_check_marks"] = clean_check_marks(data.get("batch_check_marks"))
    lc = data.get("landing_checks")
    if isinstance(lc, dict):
        cmds = lc.get("commands")
        lc["commands"] = [c.strip() for c in cmds if isinstance(c, str) and c.strip()] if isinstance(cmds, list) else []
    up = data.get("upkeep")
    if isinstance(up, dict):
        up["on"] = up.get("on") is True
        rows = []
        for c in up.get("checks") if isinstance(up.get("checks"), list) else []:
            if not isinstance(c, dict):
                continue
            name, cmd = str(c.get("name") or "").strip(), str(c.get("command") or "").strip()
            if name and cmd and name not in ("optimizer", "tests", "models"):
                rows.append({"name": name, "command": cmd, "days": _number(c.get("days"), 7, 1, 365, int)})
        up["checks"] = rows
    mt = data.get("model_trial")
    if isinstance(mt, dict):
        base = DEFAULTS["model_trial"]
        mt["share"] = _number(mt.get("share"), base["share"], 0.0, 0.5, float)
        mt["items"] = _number(mt.get("items"), base["items"], 1, 1000, int)
    rec = data.get("records")
    if isinstance(rec, dict):
        if "idle_curate_hours" in rec:
            rec["idle_curate_hours"] = _number(rec["idle_curate_hours"], 6, 0.1, 720)
        b = rec.get("budgets")
        if isinstance(b, dict):
            for k, d in (("rules", 8000), ("knowledge", 8000), ("lessons", 4000), ("chapter", 3000)):
                if k in b:
                    b[k] = _number(b[k], d, 500, 200000, int)
    orch = data.get("orchestrator")
    if isinstance(orch, dict) and "max_turns" in orch:
        orch["max_turns"] = _number(orch["max_turns"], DEFAULTS["orchestrator"]["max_turns"], 0, 500, int)
    if "jira" in data:
        from .trackers.jira import normalize_project
        data["jira"] = normalize_project(data["jira"])
    pl = data.get("planning")
    if not isinstance(pl, dict):
        data["planning"] = copy.deepcopy(DEFAULTS["planning"])
    else:
        base = DEFAULTS["planning"]
        pl["max_spend_usd"] = _number(pl.get("max_spend_usd"), base["max_spend_usd"], 0, 1_000_000, float)
        pl["max_turns"] = _number(pl.get("max_turns"), base["max_turns"], 1, 500, int)
        pl["turn_timeout_minutes"] = _number(pl.get("turn_timeout_minutes"), base["turn_timeout_minutes"], 1, 1440, float)
        if not isinstance(pl.get("stages"), dict):
            pl["stages"] = {}
    lm = data.get("limits")
    if isinstance(lm, dict) and "spare_folders" in lm:
        lm["spare_folders"] = _number(lm["spare_folders"], DEFAULTS["limits"]["spare_folders"], 0, 64, int)
    bt = data.get("batch")
    if isinstance(bt, dict) and "conflict_rounds" in bt:
        bt["conflict_rounds"] = _number(bt["conflict_rounds"], DEFAULTS["batch"]["conflict_rounds"], 0, 20, int)
    rv = data.get("review")
    if isinstance(rv, dict) and "max_concurrent" in rv:
        rv["max_concurrent"] = _number(rv["max_concurrent"], DEFAULTS["review"]["max_concurrent"], 1, 64, int)
    if isinstance(rv, dict) and "resume_limit" in rv:
        rv["resume_limit"] = _number(rv["resume_limit"], DEFAULTS["review"]["resume_limit"], 0, 2000000, int)
    if isinstance(rv, dict) and "spec_rounds" in rv:
        rv["spec_rounds"] = _number(rv["spec_rounds"], DEFAULTS["review"]["spec_rounds"], 1, 20, int)
    if isinstance(rv, dict) and "escalate_on" in rv:
        eo = rv["escalate_on"]
        kinds = ("tests", "spec", "bug", "scope", "style", "other")
        rv["escalate_on"] = ([str(k).strip().lower() for k in eo if str(k).strip().lower() in kinds]
                             if isinstance(eo, list) else list(DEFAULTS["review"]["escalate_on"]))
    un = (data.get("tools") or {}).get("unity")
    if isinstance(un, dict) and "lanes" in un:
        un["lanes"] = _number(un["lanes"], 1, 1, 4, int)
    if isinstance(un, dict) and "max_instances" in un:
        un["max_instances"] = _number(un["max_instances"], 3, 1, 16, int)
    if isinstance(un, dict) and "accelerator" in un:
        un["accelerator"] = str(un["accelerator"] or "").strip()
    if isinstance(un, dict) and "gpu_index" in un:
        idx = un["gpu_index"]
        un["gpu_index"] = idx if isinstance(idx, int) and not isinstance(idx, bool) and 0 <= idx < 16 else None
        un["gpu_uuid"] = str(un.get("gpu_uuid") or "").strip() if un["gpu_index"] is not None else ""
    tts = data.get("task_types")
    for name, tt in (tts.items() if isinstance(tts, dict) else []):
        if not isinstance(tt, dict):
            continue
        base = DEFAULTS["task_types"].get(name, {})
        for k, d in (("cpu", 1), ("ram_gb", 1.0), ("vram_gb", 0)):
            if k in tt:
                tt[k] = _number(tt[k], base.get(k, d), 0, 1024)
                if isinstance(tt[k], float) and tt[k].is_integer() and isinstance(base.get(k, d), int):
                    tt[k] = int(tt[k])
        for tier in (tt.get("tiers") or {}).values():
            if isinstance(tier, dict) and "effort" in tier and tier["effort"] not in EFFORTS:
                tier.pop("effort")
            if isinstance(tier, dict) and "max_budget_usd" in tier:
                cap = _number(tier["max_budget_usd"], 0, 0, 1_000_000, float) if tier["max_budget_usd"] not in ("", None) else 0
                if cap > 0:
                    tier["max_budget_usd"] = cap
                else:
                    tier.pop("max_budget_usd")       # blank or 0: no cap
        if "grants" in tt:
            # Standing grants: the GPU and local services every item of this type may use from its first
            # attempt, so no session has to stop and ask for them. Only addresses on this PC count (engine).
            g = tt["grants"] if isinstance(tt["grants"], dict) else {}
            svc = g.get("services")
            tt["grants"] = {"gpu_gb": _number(g.get("gpu_gb", 0), 0, 0, 96),
                            "services": [u.strip() for u in svc if isinstance(u, str) and u.strip()][:5]
                            if isinstance(svc, list) else []}
    g = data.get("guard")
    if isinstance(g, dict) and "orchestrator_read_chars" in g:
        g["orchestrator_read_chars"] = _number(g["orchestrator_read_chars"], 20000, 0, 10_000_000, int)
    if isinstance(g, dict) and isinstance(g.get("protect"), list):
        g["protect"] += [p for p in DEFAULTS["guard"]["protect"] if p not in g["protect"]]
    return data


CLAUDE_MODELS_V24 = {"claude-opus-5-5": "claude-opus-5-6", "claude-sonnet-5-5": "claude-sonnet-5-6"}


def _newer_claude_models(data):
    """Move a config saved before task_types_version 25 to the 5.6 models, in place: every model set for the
    claude provider and the picture judge. Its Settings list gains 5.6 and keeps 5.5. Other providers' models are left alone."""
    def walk(o):
        if isinstance(o, list):
            for x in o:
                walk(x)
        elif isinstance(o, dict):
            if o.get("provider") == "claude" and isinstance(o.get("model"), str):
                o["model"] = CLAUDE_MODELS_V24.get(o["model"], o["model"])
            for x in o.values():
                walk(x)
    walk(data)
    claude = (data.get("providers") or {}).get("claude")
    if isinstance(claude, dict) and isinstance(claude.get("models"), list):
        claude["models"] = list(dict.fromkeys(
            x for m in claude["models"] for x in (CLAUDE_MODELS_V24.get(m, m), m)))
    vision = data.get("vision")
    if isinstance(vision, dict):
        for k in ("model", "judge_model"):
            if isinstance(vision.get(k), str):
                vision[k] = CLAUDE_MODELS_V24.get(vision[k], vision[k])


# Task types that make art, 3D assets or music: they keep Opus and Sonnet 5.6 (task_types_version 32).
ART_TYPES = ("storyboard", "audio", "asset-3d", "vgac", "art-2d")
CLAUDE_MODELS_V31 = {v: k for k, v in CLAUDE_MODELS_V24.items()}


def _art_only_newer_models(data):
    """task_types_version 32: Opus and Sonnet 5.6 go back to 5.5 everywhere in a saved config (the orchestrator,
    reviewer, optimizer, planning stages, the picture judge, task types and saved loadouts) except the tiers of
    ART_TYPES. The Settings list already holds both versions and is left as it is (a changed list is a gated key)."""
    def walk(o, key=None):
        if isinstance(o, list):
            for x in o:
                walk(x)
        elif isinstance(o, dict):
            if o.get("provider") == "claude" and isinstance(o.get("model"), str):
                o["model"] = CLAUDE_MODELS_V31.get(o["model"], o["model"])
            for k, x in o.items():
                if key == "task_types" and k in ART_TYPES:
                    continue
                walk(x, k)
    walk(data)
    vision = data.get("vision")
    if isinstance(vision, dict) and isinstance(vision.get("judge_model"), str):
        vision["judge_model"] = CLAUDE_MODELS_V31.get(vision["judge_model"], vision["judge_model"])


def _renew_briefs(data, version):
    """task_types_version 27: the scene check gives a fixed verdict line. 30: the playtest fills in the fun sheet.
    Each old block that a stored brief holds is swapped for the new one, and text the owner added around it stays;
    a brief whose block the owner edited stays as it is (its FUN line is still read). Done first, so the
    migrations below match the briefs as they match the current text."""
    blocks = [(PLAYTEST_BRIEF_KIT_V26, PLAYTEST_BRIEF_KIT), (PLAYTEST_BRIEF_KIT_V29, PLAYTEST_BRIEF_KIT)]
    if version < 27:
        blocks.append((SCENE_CHECK_BRIEF_V26, SCENE_CHECK_BRIEF))
    for tt in (data.get("task_types") or {}).values():
        br = tt.get("brief") if isinstance(tt, dict) else None
        if isinstance(br, str):
            for old, new in blocks:
                br = br.replace(old, new)
            tt["brief"] = br


LANE_TYPES = ("unity-editor", "integration-check", "playtest", "scene-check")


def _lanes_migration(data):
    """task_types_version 33: the lane types run one item per lane, not one in all, so a max_running of 1 goes
    (the lane count decides); a session reservation still at the old shipped cpu 4, ram 8 drops to cpu 1,
    ram 2 (the Unity run reserves its own); the lane texts stop saying one runs at a time. Values the owner
    changed stay."""
    for name in LANE_TYPES:
        tt = (data.get("task_types") or {}).get(name)
        if not isinstance(tt, dict):
            continue
        if tt.get("max_running") == 1:
            tt.pop("max_running")
        if tt.get("cpu") == 4 and tt.get("ram_gb") in (8, 8.0):
            tt["cpu"], tt["ram_gb"] = 1, 2.0
        for key in ("brief", "plan_notes"):
            if isinstance(tt.get(key), str):
                tt[key] = lane_wording(tt[key])


def _art_2d_migration(data):
    """task_types_version 35: the art-2d type is added to a saved config, and the asset-3d notes and about line still
    at their version 34 text get the new text (the owner's own stay)."""
    tts = data.setdefault("task_types", {})
    if "art-2d" not in tts:
        tts["art-2d"] = copy.deepcopy(DEFAULTS["task_types"]["art-2d"])
    a3 = tts.get("asset-3d")
    if isinstance(a3, dict):
        if a3.get("plan_notes") == ASSET_3D_PLAN_NOTES_V34:
            a3["plan_notes"] = ASSET_3D_PLAN_NOTES
        if a3.get("about") == ASSET_3D_ABOUT_V34:
            a3["about"] = ASSET_3D_ABOUT


def _kind_note_migration(data):
    """task_types_version 36: the art types' notes still at their version 35 text ask for a kind: line."""
    tts = data.get("task_types") or {}
    for name, old, new in (("asset-3d", ASSET_3D_PLAN_NOTES_V35, ASSET_3D_PLAN_NOTES),
                           ("vgac", VGAC_PLAN_NOTES_V35, VGAC_PLAN_NOTES),
                           ("art-2d", ART_2D_PLAN_NOTES_V35, ART_2D_PLAN_NOTES)):
        tt = tts.get(name)
        if isinstance(tt, dict) and tt.get("plan_notes") == old:
            tt["plan_notes"] = new


def _real_mesh_migration(data, installed):
    """task_types_version 34: characters, hands and held items become real meshes. The asset-3d and vgac notes
    and the asset-3d about line still at their built-in text get the new text (the owner's own stay), and an
    asset-3d with no skills gets the ones the packs suggest (blender-game-assets, comfyui-game-art) that are
    installed here, as _fill_skills does when packs change."""
    from . import skills
    tts = data.get("task_types") or {}
    for name, key, old, new in (("asset-3d", "plan_notes", ASSET_3D_PLAN_NOTES_V33, ASSET_3D_PLAN_NOTES),
                                ("asset-3d", "about", ASSET_3D_ABOUT_V33, ASSET_3D_ABOUT),
                                ("vgac", "plan_notes", VGAC_PLAN_NOTES_V33, VGAC_PLAN_NOTES)):
        tt = tts.get(name)
        if isinstance(tt, dict) and tt.get(key) == old:
            tt[key] = new
    a3 = tts.get("asset-3d")
    if isinstance(a3, dict) and not a3.get("skills"):
        a3["skills"] = skills.suggested_for("asset-3d", installed)


class Config:
    def __init__(self, repo):
        self._saves = 0
        self.repo = os.path.abspath(repo)
        self.dir = os.path.join(self.repo, ".aos")
        self.path = os.path.join(self.dir, "config.json")
        os.makedirs(self.dir, exist_ok=True)
        self.trusted = False
        self._stat = None              # (mtime, size) of config.json when AOS last read or wrote it
        # trusted, sha (of the file as it is), reason (new: never trusted, changed: changed since it was
        # trusted, tracked: git tracks files under .aos), changes (what the gate holds back) and tracked.
        self.trust_info = {}
        with _SAVE_LOCK:
            self._load()

    def _load(self):
        from . import trust
        self._saves += 1               # a new revision: a page holding the old settings must reload them
        tracked = trust.aos_tracked(self.repo)
        if not os.path.exists(self.path):
            # AOS writes this config itself: trusted, unless .aos came with a clone (then it asks first).
            self.data = tidy(copy.deepcopy(DEFAULTS))
            from . import packs
            self.data["packs_suggested"] = packs.detect(self.repo, fresh=True)
            self._seed_skills()
            self._decide(None, tracked)
            self._write(record=self.trusted)
            return
        with open(self.path, "rb") as f:
            raw = f.read()
        self._stat = self._file_stat()
        loaded = json.loads(raw.decode("utf-8-sig"))
        self.data = _merge(DEFAULTS, _consult_to_orchestrator(loaded))
        self._add_new_providers(loaded)
        loaded_version = loaded.get("task_types_version", 1)
        if loaded_version < DEFAULTS["task_types_version"]:
            from . import skills
            installed = skills.discover(self.repo)
            if loaded_version < 30:         # the scene check's fixed line; the playtest's fun sheet
                _renew_briefs(self.data, loaded_version)
            moved = self._migrated_packs() if loaded_version < 11 and self.data.get("packs") is None else None
            for name, tt in DEFAULTS["task_types"].items():
                if name not in self.data["task_types"]:
                    self.data["task_types"][name] = copy.deepcopy(tt)
                    if self.data.get("skills_seeded"):          # a type added later gets its skills now
                        # A type added by an upgrade keeps getting its skills whatever the packs: the
                        # packs decide whether plans offer it, not whether it is set up.
                        self.data["task_types"][name]["skills"] = skills.suggested_for(name, installed)
            a3 = self.data["task_types"].get("asset-3d") or {}
            if loaded_version < 3 and a3.get("skills") == ["vgac-unity-assets"]:
                a3["skills"] = []           # an earlier default: VGAC work is now its own type
            if loaded_version < 5:          # image-judging reports may run the look command
                for name in ("visual-check", "feature-review"):
                    tt = self.data["task_types"].get(name)
                    if tt is not None and LOOK_HELPER not in (tt.get("report_commands") or []):
                        tt["report_commands"] = (tt.get("report_commands") or []) + [LOOK_HELPER]
            vg = self.data["task_types"].get("vgac")
            if loaded_version < 7 and vg is not None:   # VGAC queues on both cards, and AOS does the waiting
                for old in VGAC_QUEUE_PREVIOUS:
                    if old in (vg.get("brief") or ""):
                        vg["brief"] = vg["brief"].replace(old, VGAC_QUEUE)
                vg.setdefault("max_pending_builds", 6)
                if vg.get("about") == VGAC_ABOUT_OLD:
                    vg["about"] = VGAC_ABOUT
                if vg.get("max_running") == 1:
                    vg["max_running"] = 2
            ue = self.data["task_types"].get("unity-editor")
            if loaded_version < 8 and ue is not None:   # the Unity lane can render pictures
                ue.setdefault("graphics", True)
                if ue.get("brief") == UNITY_EDITOR_BRIEF_OLD:
                    ue["brief"] = UNITY_EDITOR_BRIEF
            if loaded_version < 9:          # the plan brief's 3D guidance moved onto the types it is about
                for name, base in DEFAULTS["task_types"].items():
                    tt = self.data["task_types"].get(name)
                    if tt is not None:
                        for k in ("plan_notes", "plan_needs"):
                            if k in base:
                                tt.setdefault(k, copy.deepcopy(base[k]))
            if loaded_version < 10 and vg is not None:  # one VGAC project per game, sorted into its folders
                if vg.get("brief") == VGAC_BRIEF_V9:
                    vg["brief"] = VGAC_BRIEF
                if vg.get("plan_notes") == VGAC_PLAN_NOTES_V9:
                    vg["plan_notes"] = VGAC_PLAN_NOTES
            ws = self.data.get("worktree_setup")
            if loaded_version < 12 and isinstance(ws, dict) and (self.data.get("setup_command") or "").strip() \
                    and not str(ws.get("install_command") or "").strip():
                from . import wtsetup
                # setup_command became install_command. One that needs a shell (&&, |) stays as it is: the
                # install runs without a shell, so the batch keeps running that one as before.
                if not wtsetup.command_needs_shell(self.data["setup_command"]):
                    ws["install_command"] = self.data["setup_command"].strip()
                    ws["install_in"] = ["integration"]            # where setup_command always ran
            if loaded_version < 13:         # browse.py for web checks; agents may not download browsers
                for name, key in (("visual-check", "report_commands"), ("feature-review", "report_commands"),
                                  ("ui", "allow_commands")):
                    tt = self.data["task_types"].get(name)
                    if tt is not None and BROWSE_HELPER not in (tt.get(key) or []):
                        tt[key] = (tt.get(key) or []) + [BROWSE_HELPER]
                g = self.data.get("guard")
                if isinstance(g, dict) and isinstance(g.get("deny_commands"), list):
                    g["deny_commands"] += [d for d in PLAYWRIGHT_INSTALL_DENY if d not in g["deny_commands"]]
            if loaded_version < 14:         # e2e joins the types that get the dev server
                dv = self.data.get("dev_server")
                if isinstance(dv, dict) and isinstance(dv.get("for_types"), list) and "e2e" not in dv["for_types"]:
                    dv["for_types"].append("e2e")
            if loaded_version < 15 and ue is not None and ue.get("brief") == UNITY_EDITOR_BRIEF_V14:
                ue["brief"] = UNITY_EDITOR_BRIEF        # say where evidence goes, so the reviewer sees it
            if loaded_version < 16 and ue is not None and not ue.get("skills") and "unity-engineer" in installed:
                ue["skills"] = ["unity-engineer"]       # Unity work had no Unity skill before
            if loaded_version < 16:         # story-architect became part of narrative-designer
                for tt in self.data["task_types"].values():
                    sk = tt.get("skills")
                    if isinstance(sk, list) and "story-architect" in sk:
                        sk[:] = list(dict.fromkeys("narrative-designer" if x == "story-architect" else x for x in sk))
            if loaded_version < 17:         # play checks capture only once the game has rendered
                for name, rest in (("integration-check", INTEGRATION_CHECK_BRIEF), ("playtest", PLAYTEST_BRIEF),
                                   ("scene-check", SCENE_CHECK_BRIEF)):
                    tt = self.data["task_types"].get(name)
                    if tt is not None and tt.get("brief") == PLAY_BRIEF_V16 + rest:
                        tt["brief"] = PLAY_BRIEF + rest
            if loaded_version < 18:         # Unity runs may skip -quit for methods that exit Unity themselves
                for tt in self.data["task_types"].values():
                    br = tt.get("brief") if isinstance(tt, dict) else None
                    if not isinstance(br, str) or "--no-quit" in br:
                        continue
                    for after in (UNITY_NO_QUIT_AFTER, PLAY_NO_QUIT_AFTER):
                        if br.count(after) == 1:
                            tt["brief"] = br.replace(after, after + UNITY_NO_QUIT)
                            break
            if loaded_version < 19:         # each check carries only the skills its own work uses
                for name, drop in (("integration-check", ("qa-engineer", "game-playtest-harness")),
                                   ("playtest", ("game-playtest-harness",)), ("scene-check", ("game-playtest-harness",)),
                                   ("pillar-review", ("narrative-designer",)), ("triage", ("release-triage",))):
                    tt = self.data["task_types"].get(name)
                    sk = tt.get("skills") if isinstance(tt, dict) else None
                    if isinstance(sk, list):
                        sk[:] = [x for x in sk if x not in drop]
                for name, rest in (("integration-check", INTEGRATION_CHECK_BRIEF), ("playtest", PLAYTEST_BRIEF),
                                   ("scene-check", SCENE_CHECK_BRIEF)):
                    tt = self.data["task_types"].get(name)
                    if tt is not None and tt.get("brief") == PLAY_BRIEF_V18 + rest:
                        tt["brief"] = PLAY_BRIEF + rest
                tt = self.data["task_types"].get("triage")
                if tt is not None and tt.get("brief") == TRIAGE_BRIEF_V18:
                    tt["brief"] = TRIAGE_BRIEF
            if loaded_version < 20:         # the rules budget default went from 12000 to 8000
                bud = (self.data.get("records") or {}).get("budgets")
                if isinstance(bud, dict) and bud.get("rules") == 12000:
                    bud["rules"] = DEFAULTS["records"]["budgets"]["rules"]
            if loaded_version < 22:         # captures go where they are kept
                for name, rest in (("integration-check", INTEGRATION_CHECK_BRIEF), ("playtest", PLAYTEST_BRIEF),
                                   ("scene-check", SCENE_CHECK_BRIEF)):
                    tt = self.data["task_types"].get(name)
                    if tt is not None and tt.get("brief") == PLAY_BRIEF_V21 + rest:
                        tt["brief"] = PLAY_BRIEF + rest
            if loaded_version < 23:         # finished-frame captures; the playtest reads the kit and says its basis
                for name, rest, new in (("integration-check", INTEGRATION_CHECK_BRIEF, INTEGRATION_CHECK_BRIEF),
                                        ("playtest", PLAYTEST_BRIEF, PLAYTEST_BRIEF_KIT),
                                        ("scene-check", SCENE_CHECK_BRIEF, SCENE_CHECK_BRIEF)):
                    tt = self.data["task_types"].get(name)
                    # PLAY_BRIEF + rest: what the steps above just wrote.
                    if tt is not None and tt.get("brief") in (PLAY_BRIEF_V22 + rest, PLAY_BRIEF + rest):
                        tt["brief"] = PLAY_BRIEF + new
            if loaded_version < 24:         # lessons from a long game run; text the owner changed stays
                for name, new in (("integration-check", INTEGRATION_CHECK_BRIEF), ("playtest", PLAYTEST_BRIEF_KIT),
                                  ("scene-check", SCENE_CHECK_BRIEF)):
                    tt = self.data["task_types"].get(name)
                    if tt is not None and tt.get("brief") == PLAY_BRIEF_V23 + new:
                        tt["brief"] = PLAY_BRIEF + new
                for name, old, new in (("asset-3d", ASSET_3D_PLAN_NOTES_V23, ASSET_3D_PLAN_NOTES),
                                       ("vgac", VGAC_PLAN_NOTES_V23, VGAC_PLAN_NOTES),
                                       ("debugging", None, DEBUGGING_PLAN_NOTES), ("ui", None, UI_PLAN_NOTES)):
                    tt = self.data["task_types"].get(name)
                    if tt is not None and tt.get("plan_notes") == old:
                        tt["plan_notes"] = new
            if loaded_version < 25:         # Opus and Sonnet 5.5 became 5.6; effort levels stay as set
                _newer_claude_models(self.data)
            if loaded_version < 26:         # one Unity start for several methods
                for name, tt in self.data["task_types"].items():
                    br = tt.get("brief") if isinstance(tt, dict) else None
                    # Only a brief that is still the built-in text (the default, without --then) gets the line;
                    # a brief the owner edited stays as it is.
                    stock = (DEFAULTS["task_types"].get(name) or {}).get("brief")
                    if (isinstance(br, str) and isinstance(stock, str) and "--then" not in br
                            and br.count(UNITY_NO_QUIT) == 1 and br == stock.replace(UNITY_NO_QUIT + UNITY_THEN, UNITY_NO_QUIT)):
                        tt["brief"] = br.replace(UNITY_NO_QUIT, UNITY_NO_QUIT + UNITY_THEN)
            if loaded_version < 28:         # debugging: the cause first (an empty brief only; the owner's stays)
                tt = self.data["task_types"].get("debugging")
                if isinstance(tt, dict):
                    if not tt.get("brief"):
                        tt["brief"] = DEBUGGING_BRIEF
                    if tt.get("plan_notes") == DEBUGGING_PLAN_NOTES_V27:
                        tt["plan_notes"] = DEBUGGING_PLAN_NOTES
            if moved is not None:
                self.data["packs"] = moved
                self.data["packs_suggested"] = moved
            if loaded_version < 31:         # a plan alone can read 100,000 tokens, so 150000 changed hands too often
                chs = self.data.get("chapters")
                if isinstance(chs, dict) and chs.get("cost_limit") == 150000:
                    chs["cost_limit"] = 300000
            if loaded_version < 32:         # Opus and Sonnet back to 5.5, except the art types
                _art_only_newer_models(self.data)
            if loaded_version < 33:         # several Unity lanes
                _lanes_migration(self.data)
            if loaded_version < 34:         # real meshes: built-in notes renewed, Blender skills for asset-3d
                _real_mesh_migration(self.data, installed)
            if loaded_version < 35:         # art-2d added; concept pictures are art-2d items
                _art_2d_migration(self.data)
            if loaded_version < 36:         # art plan notes ask for a kind: line
                _kind_note_migration(self.data)
            if loaded_version < 37:         # unity-scene: new game logic engine-free, with dotnet test
                tt = self.data["task_types"].get("unity-scene")
                if isinstance(tt, dict):
                    if not tt.get("brief"):
                        tt["brief"] = UNITY_SCENE_BRIEF
                    if tt.get("plan_notes") == UNITY_SCENE_PLAN_NOTES_V36:
                        tt["plan_notes"] = UNITY_SCENE_PLAN_NOTES
            self.data["task_types_version"] = DEFAULTS["task_types_version"]
        self.data["task_types"] = normalize_task_types(self.data["task_types"])
        tidy(self.data)
        changed = self._seed_skills() or loaded_version < DEFAULTS["task_types_version"]
        self._decide(trust.digest(raw), tracked)
        if changed and self.trusted:
            self._write(record=True)

    def _add_new_providers(self, loaded):
        """Add the built-in providers a saved config has not been offered yet (see providers_known). Only
        in memory: loading never rewrites the repo's file; the next save from Settings keeps them."""
        provs = self.data.get("providers")
        if not isinstance(provs, dict):
            return
        known = loaded.get("providers_known")
        known = set(known) if isinstance(known, list) else set()
        for name, base in DEFAULTS["providers"].items():
            if name not in provs and name not in known:
                provs[name] = copy.deepcopy(base)

    def _migrated_packs(self):
        """The packs an existing project gets, so every task type it had stays in plans: software and
        narrative, game-unity and game-3d when a Unity project is found or set, game-3d too when Blender
        files or a pinned VGAC project show it, and web when detection says so."""
        from . import packs, tools
        unity = bool((self.data.get("tools", {}).get("unity") or {}).get("project_path")) or \
            tools.find_unity_project(self.repo) is not None
        seen = packs.detect(self.repo, fresh=True)
        want = {"software", "narrative"}
        if unity:
            want |= {"game-unity", "game-3d"}
        want |= {p for p in seen if p in ("web", "game-3d")}
        return packs.normalize(want)

    def packs_active(self, vgac=False):
        """The packs in use: the chosen ones, or while none were chosen what detection finds (and a Unity
        project set in Settings). Software is always in. vgac: a VGAC project is pinned to the game."""
        from . import packs
        chosen = self.data.get("packs")
        if isinstance(chosen, list):
            return packs.normalize(chosen)
        found = packs.detect(self.repo, vgac=vgac)
        if (self.data.get("tools", {}).get("unity") or {}).get("project_path"):
            found = packs.normalize(found + ["game-unity"])
        return found

    def _fill_skills(self, active):
        """After packs change: give a task type the skills the packs now suggest, only where its skills
        list is empty. A list the user set is never touched."""
        from . import skills
        installed = skills.discover(self.repo)
        for name, tt in self.data["task_types"].items():
            if not tt.get("skills"):
                tt["skills"] = skills.suggested_for(name, installed, active)

    def _decide(self, sha, tracked):
        """Trusted when the user trusted these exact bytes, when AOS is writing a new config, or when the
        file asks for nothing beyond AOS's defaults. Not trusted: the gated keys come from DEFAULTS."""
        from . import trust
        safe = gate(self.data)
        changes = differences(self.data, safe)
        rec = trust.recorded(self.repo) if sha else None
        if sha is None:
            trusted = not tracked
        else:
            trusted = rec == sha or (not changes and not tracked)
        reason = "" if trusted else ("tracked" if tracked and (rec == sha or not changes) else
                                     "changed" if rec else "new")
        self.trusted = trusted
        self.trust_info = {"trusted": trusted, "sha": sha, "reason": reason, "changes": changes if not trusted else [],
                           "tracked": tracked}
        if not trusted:
            self.data = safe

    def _file_stat(self):
        try:
            st = os.stat(self.path)
            return st.st_mtime_ns, st.st_size
        except OSError:
            return None

    def recheck(self):
        """Notice a change to config.json made outside AOS while it runs (a hand edit, a git pull). Cheap:
        the file is hashed only when its size or time changed. A file that is neither what AOS last read or
        wrote nor a trusted one is loaded again under the usual rules, so its gated keys drop to DEFAULTS
        and nothing starts until the user trusts it. Returns True when the trust state changed."""
        from . import trust
        if self._file_stat() == getattr(self, "_stat", None):
            return False                                # the usual case: no lock, no read
        with _SAVE_LOCK:                                # AOS's own writes hold it, so they are never "outside"
            st = self._file_stat()
            if st is None or st == self._stat:
                return False
            try:
                with open(self.path, "rb") as f:
                    sha = trust.digest(f.read())
            except OSError:
                return False
            self._stat = st
            if sha == self.trust_info.get("sha"):
                return False                            # touched, not changed
            was = self.trusted
            try:
                self._load()
            except ValueError:                          # not JSON (yet): keep nothing from it
                self.data, self.trusted = gate(self.data), False
                self.trust_info = dict(self.trust_info, trusted=False, sha=sha, reason="changed", changes=[])
            return was != self.trusted

    def accept_trust(self, sha, use_defaults=False):
        """The user trusts the config they were shown (sha), or (use_defaults) replaces its gated keys
        with AOS's defaults, keeping the file as it was in BACKUP_NAME (trust_info["backup"]). Refused if
        the file changed since it was shown."""
        from . import trust
        with _SAVE_LOCK:
            try:
                with open(self.path, "rb") as f:
                    original = f.read()
                current = trust.digest(original)
            except OSError:
                original, current = None, None
            if not sha or current != sha:
                raise ValueError("this repository's AOS config changed since it was shown; look at it again")
            if use_defaults:
                backup = self._keep_copy(original)
                self.data = gate(self.data)
                self.trusted = True
                self.trust_info = dict(self.trust_info, trusted=True, reason="", changes=[], backup=backup)
                self._write(record=True)
                return
            trust.record(self.repo, sha)
            self._load()

    BACKUP_NAME = "config.json.before-defaults"

    LOADOUT_BACKUP_NAME = "config.json.before-loadout"

    def _keep_copy(self, data, name=BACKUP_NAME):
        """Write data to .aos/<name>, or a timestamped name if that is taken. Returns the path relative to
        the repo."""
        import time
        path = os.path.join(self.dir, name)
        if os.path.exists(path):
            stamp, n = time.strftime("%Y%m%d-%H%M%S"), 1
            path = os.path.join(self.dir, f"{name}-{stamp}")
            while os.path.exists(path):
                n += 1
                path = os.path.join(self.dir, f"{name}-{stamp}-{n}")
        with open(path, "xb") as f:
            f.write(data)
        return os.path.relpath(path, self.repo).replace("\\", "/")

    def _seed_skills(self):
        """Once per repo: give each task type the suggested skills that are installed. After that the
        Skills column in Settings is the user's to change."""
        if self.data.get("skills_seeded"):
            return False
        from . import skills
        installed = skills.discover(self.repo)
        active = self.packs_active()
        for name, tt in self.data["task_types"].items():
            if "skills" not in tt:
                tt["skills"] = skills.suggested_for(name, installed, active)
        self.data["skills_seeded"] = True
        return True

    def __getitem__(self, k):
        return self.data[k]

    @property
    def rev(self):
        """Changes on every save; the dashboard sends back the one its Settings form was loaded at."""
        return f"{_RUN}-{self._saves}"

    def update(self, new, base_rev=None):
        if not self.trusted:
            raise ValueError(UNTRUSTED)
        # Build the whole new config first, then swap it in: other threads see the old or the new one,
        # never half of each. With base_rev, refuse if the settings changed since that revision.
        data = _merge(DEFAULTS, new)
        data["task_types"] = normalize_task_types(data["task_types"])
        tidy(data)
        with _SAVE_LOCK:
            if base_rev is not None and base_rev != self.rev:
                raise StaleConfig("The settings changed after this page loaded them (another tab, the optimizer "
                                  "or AOS saved since), so saving would undo that change. Press Reload, "
                                  "redo your edit and save again.")
            before = self.packs_active()
            self.data = data
            if isinstance(data.get("packs"), list):
                data["packs"] = packs_normalize(data["packs"])
            else:
                data["packs"] = None
            if self.packs_active() != before:
                self._fill_skills(self.packs_active())
            self.save()

    # ------------------------------------------------------------------ task loadouts (aos/loadouts.py)
    def _check_loadout_call(self, base_rev):
        """Every loadout action: notice an outside edit, then refuse an untrusted or stale config."""
        self.recheck()
        if not self.trusted:
            raise ValueError(UNTRUSTED)
        if base_rev is not None and base_rev != self.rev:
            raise StaleConfig("The settings changed after this page loaded them (another tab, the optimizer "
                              "or AOS saved since). Press Reload and try again.")

    def _stored_loadout(self, name):
        from . import loadouts
        if isinstance(name, str) and loadouts.builtin(name):
            raise ValueError("built-in loadouts are read-only: save it under a new name instead")
        if not isinstance(name, str) or not isinstance(self.data["loadouts"].get(name), dict):
            raise ValueError(f"there is no loadout named '{name}'")
        return self.data["loadouts"][name]

    def _loadout_settings(self, name):
        from . import loadouts
        built = loadouts.builtin(name) if isinstance(name, str) else None
        return built[1] if built else self._stored_loadout(name).get("settings")

    def _resolve(self, settings):
        """loadouts.apply against this config: (new data, changes, warnings)."""
        from . import loadouts, skills
        return loadouts.apply(self.data, settings, skills.discover(self.repo), self.data["providers"])

    @staticmethod
    def _loadout_entry(about, settings):
        import time
        return {"about": about, "saved": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "settings": settings}

    def _store_loadout(self, name, about, settings, overwrite, active, base_rev):
        from . import loadouts
        data = copy.deepcopy(self.data)
        old = loadouts.same_name(data["loadouts"], name)
        if old is not None:
            if not overwrite:
                raise ValueError(f"a loadout named '{old}' already exists")
            del data["loadouts"][old]
            if data["loadout_active"] == old:
                data["loadout_active"] = name
        data["loadouts"][name] = self._loadout_entry(about, settings)
        if active:
            data["loadout_active"] = name
        self.update(data, base_rev=base_rev)

    def loadout_save(self, name, about="", overwrite=False, base_rev=None):
        from . import loadouts
        with _SAVE_LOCK:
            self._check_loadout_call(base_rev)
            name = loadouts.check_name(name)
            about = about.strip()[:loadouts.MAX_ABOUT] if isinstance(about, str) else ""
            self._store_loadout(name, about, loadouts.capture(self.data), overwrite, True, base_rev)
            return {"name": name}

    def _offered(self, settings, catalog):
        """The model lists of the providers settings name, asked before the save lock is taken: a CLI can be slow."""
        if catalog is None or not self.trusted:
            return None
        from . import loadouts
        named = [r.get("provider") for _, r in loadouts._routes(settings) if isinstance(r, dict)]
        return catalog({n: p for n, p in self.data["providers"].items() if n in named})

    def loadout_import(self, loadout, name=None, overwrite=False, base_rev=None, catalog=None):
        from . import loadouts
        raw = loadout.get("settings") if isinstance(loadout, dict) else None
        offered = self._offered(raw, catalog)
        with _SAVE_LOCK:
            self._check_loadout_call(base_rev)
            name, about, settings, ignored = loadouts.parse_import(loadout, name)
            warnings = loadouts.check(raw, self.data, offered)
            warnings += [f"ignored: {p} (a loadout does not hold it)" for p in ignored]
            warnings += self._resolve(settings)[2]
            self._store_loadout(name, about, settings, overwrite, False, base_rev)
            return {"name": name, "warnings": warnings}

    def loadout_apply(self, name, dry_run=False, base_rev=None, catalog=None):
        """{changes, warnings, backup, previous}. previous: the loadout the choices it replaces are kept under, ""
        when nothing changes or a loadout already holds them. A dry run writes nothing; backup is then ""."""
        from . import loadouts
        built = loadouts.builtin(name) if isinstance(name, str) else None
        # The user's own loadouts were checked on import, or saved from settings in use here: going back always works.
        offered = self._offered(built[1], catalog) if built else None
        with _SAVE_LOCK:
            self._check_loadout_call(base_rev)
            new, changes, warnings = self._resolve(self._loadout_settings(name))
            if built:
                warnings = loadouts.check(built[1], self.data, offered) + warnings
            keep = loadouts.before_apply(self.data, name) if changes else None
            backup = ""
            if not dry_run:
                try:
                    with open(self.path, "rb") as f:
                        original = f.read()
                except FileNotFoundError:
                    original = None
                if original is not None:
                    backup = self._keep_copy(original, self.LOADOUT_BACKUP_NAME)
                new["loadout_active"] = name
                if keep:
                    new["loadouts"] = dict(new.get("loadouts") or {}, **{keep[0]: self._loadout_entry(
                        f"The choices in use before {name} was applied", keep[1])})
                self.update(copy.deepcopy(new), base_rev=base_rev)
            return {"changes": copy.deepcopy(changes), "warnings": warnings, "backup": backup,
                    "previous": keep[0] if keep else ""}

    def loadout_rename(self, name, new_name, base_rev=None):
        from . import loadouts
        with _SAVE_LOCK:
            self._check_loadout_call(base_rev)
            self._stored_loadout(name)
            new_name = loadouts.check_name(new_name)
            data = copy.deepcopy(self.data)
            clash = loadouts.same_name(data["loadouts"], new_name)
            if clash is not None and clash != name:
                raise ValueError(f"a loadout named '{clash}' already exists")
            data["loadouts"][new_name] = data["loadouts"].pop(name)
            if data["loadout_active"] == name:
                data["loadout_active"] = new_name
            self.update(data, base_rev=base_rev)

    def loadout_delete(self, name, base_rev=None):
        with _SAVE_LOCK:
            self._check_loadout_call(base_rev)
            self._stored_loadout(name)
            data = copy.deepcopy(self.data)
            del data["loadouts"][name]
            if data["loadout_active"] == name:
                data["loadout_active"] = ""
            self.update(data, base_rev=base_rev)

    def loadout_state(self):
        """What the dashboard shows. Modified: applying the active loadout again would change something, so
        types it does not mention and parts this project cannot use never count."""
        from . import loadouts
        data = self.data
        active = data.get("loadout_active") or ""
        try:
            modified = bool(active) and bool(self._resolve(self._loadout_settings(active))[1])
        except ValueError:                          # the active one is gone (a hand edit)
            active, modified = "", False
        return {"loadouts": loadouts.listing(data.get("loadouts") or {}), "loadout_active": active,
                "loadout_modified": modified}

    def route(self, task_type, tier=None):
        """(provider, model, tier) for a task type on a tier; the task type's default tier if none."""
        tt = self.data["task_types"][task_type]
        tier = tier if tier in TIERS else tt["default_tier"]
        r = tt["tiers"][tier]
        return r["provider"], r["model"], tier

    def save(self):
        """AOS's own save: the user's change from the dashboard, or one they asked for. The new file is
        recorded as trusted, so the user's edits never ask for trust again."""
        with _SAVE_LOCK:
            if not self.trusted:
                raise ValueError(UNTRUSTED)
            self._write(record=True)

    def _write(self, record):
        from . import trust
        with _SAVE_LOCK:
            raw = json.dumps(self.data, indent=2).encode("utf-8")
            tmp = self.path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(raw)
            os.replace(tmp, self.path)
            self._stat = self._file_stat()
            self._saves += 1
            self.trust_info["sha"] = trust.digest(raw)
            if record:
                trust.record(self.repo, self.trust_info["sha"])

    @property
    def worktree_root(self):
        root = self.data.get("worktree_root") or os.path.join(
            os.path.dirname(self.repo), os.path.basename(self.repo) + ".worktrees")
        os.makedirs(root, exist_ok=True)
        return root
