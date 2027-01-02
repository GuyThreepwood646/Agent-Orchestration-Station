# Game development: screenshots, Unity, Blender and VGAC

Checking pictures cheaply, running Unity and Blender headless, and making 3D assets with the Video Game Asset Creator.

Back to the [README](../README.md).

This guide covers the two game packs, `game-unity` (Game (Unity) in Settings) and `game-3d` (3D art
(Blender, VGAC)). Packs are explained in [Web apps and software projects](web-and-software.md#packs-and-detection).
AOS turns them on when it finds a Unity project (`ProjectVersion.txt`), `.blend` files or a VGAC project
linked to the game, and asks once in Needs you. A Unity project set up for 3D (`m_DefaultBehaviorMode: 0` in
`ProjectSettings/EditorSettings.asset`) is offered `game-3d` along with `game-unity`, because a 3D game needs real
models.

**Turning on 3D art for a project that chose its packs already:** Settings, **Project**, **Packs**: tick
**3D art (Blender, VGAC)**. Or add `"game-3d"` to `"packs"` in `.aos/config.json` (for example
`["software", "game-unity", "game-3d"]`). Then set `tools.blender.exe` if the newest Blender is not the one to use
(MPFB2 needs Blender 4.2 or newer), and start VGAC. You can change them any time in the **Packs** row of
Settings. While a pack is off, its task types leave plans and its settings sections are hidden:
Unity under Game (Unity); Blender and VGAC under 3D art. The look command below is not game-only: any
project can use it, and [browse.py](web-and-software.md#screenshots-of-the-running-app-browsepy) makes pictures for it.

## Where the programs live

Each program is yours to install anywhere; AOS only needs to know where. Settings, Requirements shows each
one as found or missing, with its download link and a Browse button.

- **Unity.** `tools.unity.exe` is the `Unity.exe` to use (empty: find the editor matching the project's
  `ProjectVersion.txt`). `tools.unity.editors_dir` is the folder holding one subfolder per editor version,
  which is where Unity Hub installs editors; Hub's Preferences let you put it on any drive. AOS searches
  that folder before Hub's default folders. Settings labels: **Editors folder** and **Unity.exe**.
- **Blender.** `tools.blender.exe`, the `blender.exe` of an installation or an unpacked portable zip (empty:
  find the newest under `C:\Program Files\Blender Foundation`, or `blender` on the PATH). asset-3d sessions get
  it as `AOS_BLENDER_EXE`.
- **VGAC.** `vgac.url` is the address VGAC listens on, default `http://127.0.0.1:8765`; AOS checks
  `<address>/api/health` and gives the address to vgac sessions as `VGAC_URL`. `vgac.exe` is optional: the
  VGAC program, which makes an **Open VGAC** button appear when VGAC is not running. AOS starts it only when
  you press the button. Settings labels: **VGAC address** and **VGAC program**.

The `vgac` and `tools` settings are command settings, so a repository's own copy is ignored until you trust
it ([Safety](safety.md#trusting-a-repositorys-config)).

## Screenshots and the look command

An image a session opens stays in its conversation and is read again on every later step, so a long
visual pass full of screenshots is the most expensive kind of session. AOS keeps images out of sessions:

- **A scratch folder per session**, `<worktree>\.aos-scratch\` (git-ignored, never committed). Sessions
  save screenshots, renders, long logs and dumps there, and their `TEMP` and `TMP` point inside it
  (`vision.redirect_temp`). It is emptied when a session starts and deleted when it ends; an item that
  waits on your answer keeps it for the resumed session.
- **Evidence is kept.** Images a session puts in `.aos-scratch\evidence\` move to
  `.aos\evidence\item<id>\` when it ends, and report text pointing at them is rewritten to the new path.
  Pictures left at the top of `.aos-scratch` (an older capture kit) are kept too: the newest 40, up to
  10 MB each.
  They are deleted with the item (housekeeping). When a picture's name is used again, the earlier one moves to
  an `older` folder beside it instead of being overwritten.
- **You can see them.** A session's **Log** shows each picture under the step that made or checked it, with the
  look command's verdicts; pictures no step names (a Unity run's captures, for example) come first. A work item's
  **Screenshots** button shows the pictures of every attempt, and a Needs you card that asks you to judge an
  item's work shows the newest ones. They are sent to your browser only, so they cost no tokens. The Work tab's
  [Current look](web-and-software.md#current-look) panel keeps the newest picture of each screen from play checks.
- **The look command**, `aos\look.py`, which every brief explains. The session never opens the image:
  - `look.py check <image> --check "..." [--check "..."]` sends a shrunk copy to a cheap vision model in a
    separate one-off call and prints one PASS, FAIL or UNSURE line per check (exit 1 if any is not PASS).
  - `look.py ask <image> "<question>"` gives a short answer.
  - `look.py diff <image> <baseline>` compares pixels with no model: the share of changed pixels, the
    changed areas and a marked copy (default tolerance 0.1%; raise `--tolerance` for animated scenes).
  - `look.py sheet <images...>` tiles pictures, numbered and named, into one in the evidence folder, with no
    model; `--frames` orders a burst by the number in each name and samples it past 48 tiles.
  - `look.py contrast [image] <text> <background>` gives the measured contrast ratio of points, regions or
    colours, with no model.
  - `look.py judge <image> [--rubric <file or name>] [--rubric-text "<rows>"] [--ref <image>...] [--model <model>]`
    scores how a picture looks, row by row, on a stronger model (`AOS_LOOK_JUDGE_MODEL`, default Sonnet) and ends
    with a PASS, FAIL or UNSURE verdict. `--rubric` also takes a built-in name (`general`, `character`, `hands`,
    `item`) and `--rubric-text` the rows inline, so a reviewer that may not write files can still judge; the
    `character` and `hands` rubrics need `--ref`.
  - `look.py geom`, `views`, `critic` and `crop` audit 3D assets: see
    [Auditing 3D characters, hands and held items](#auditing-3d-characters-hands-and-held-items).
  - `look.py colors <files or folders> [--tokens <file>]` lists every colour literal with its count and where it is,
    as a table capped at 40 colours, with no model and no writes; `--tokens` marks the colours of a token file and
    names the nearest token for the rest.
  - `look.py shrink <image>` makes a small copy, for the rare case the session must open it itself.
  - `look.py diff ... --out <file>` writes its marked picture only inside the evidence folder (or the scratch folder
    when there is no evidence folder), the same place `sheet` writes; a path outside it is refused.

The vision call is Claude Code started lean (only the Read tool, no MCP servers, skills or settings) on
`vision.model` (default `claude-haiku-5-5`), with images shrunk to `vision.max_edge` pixels (default
1280). Measured: about 2.5-3.5k tokens and $0.0006-0.0009 list price per call, against about 2,700
tokens for one 1920x1080 screenshot opened in a session and then carried on every later step.

Look calls use tokens, so the dashboard counts them. Each call is written to `.aos\logs\look.log` and
read into the state every 30 seconds and when a session ends, tied to the session that made it and that
session's item. A call's tokens and list price count toward its item and task type (item tokens, cost
per merge, escalations, Reports), because they are part of what the work cost. Where spend is broken down
by who spent it, they are their own **Vision** group ("Look (vision)" in the by-type table, a "look
(vision)" row in Token use), so the vision model's tokens are never mixed into the session's model. A
session's Tokens and List price cells show its look calls as "+<tokens> look" and "+$<cost>". `vision.cmd` replaces the command
(a JSON list with `{model}`; the prompt goes on stdin; it must print Claude's `--output-format json`).
Sessions on every provider can use it, since it runs as a command.

## 3D assets: VGAC, Blender or Unity

Characters, hands, first-person arms and held items are real meshes. Engine primitives (cubes, capsules,
tubes, lofts in C#) stand in only while a mechanic still changes, named `*_Placeholder` at the right size, and
never as the finished character. The planner notes of `game-unity` say this to every game plan; when `game-3d`
is off, the plan keeps the placeholder and says that the real models need the pack.

Four task types make or use 3D work. The orchestrator picks by what an item delivers:

| Task type | For | Examples |
|---|---|---|
| `vgac` | A new look that is organic, textured, rigged or animated, made with the Video Game Asset Creator from an approved concept picture | humanoid characters, creatures, NPCs, weapons, held items, props with character, vehicles, buildings, plants, tileable textures |
| `asset-3d` | Headless Blender work, and the concept references | concept turnarounds and hand sheets (comfyui-game-art skill), first-person arms with finger bones and grip poses, MPFB2 human bases, Grip sockets, clean-up of generated meshes, kit pieces, blockouts, collision, renders |
| `unity-scene` | Unity work done by editing text; it cannot run Unity | game code, editor scripts and generators, small text edits to scenes and assets |
| `unity-editor` | Work that needs Unity itself to run | running generators and menus, prefabs and assets Unity must create, Addressables, imports, editor audits and EditMode tests |

### The route from concept to the game

1. **Concept.** An `asset-3d` item draws the references with the comfyui-game-art skill on the local
   ComfyUI. It asks for ComfyUI and a GPU with `NEEDS_SERVICE` and `NEEDS_GPU`, and AOS grants them. For a
   character, that means an A-pose front, side and back turnaround on plain grey plus a hand sheet. For a
   held item it is its picture. With them goes `sheet.md`: height in heads and metres, triangle budget and
   each handle radius. They go in `docs/look/concept/<asset>/`, or the folder the art bible names. The build
   uses them, and so does the review (`look --ref`).
2. **Build**, depending on the concept item:
   - Humanoid characters, creatures, and organic or detailed props: a `vgac` item started from the approved
     front picture (`make --image`). VGAC draws the other sides, builds the mesh with Pixal3D or TRELLIS.2,
     and rigs it as a Unity Humanoid with Mixamo bones and sockets.
   - First-person arms, MPFB2 humans, measured or hard-surface props, Grip sockets on held items and
     clean-up of any generated mesh: `asset-3d` items with the bundled `blender-game-assets` skill. Its
     `bgame.py` runs headless in Blender 3.4 or newer.
3. **Wire.** A `unity-editor` item imports the model and attaches each held item by lining up its `Grip`
   socket with `Socket_Hand_R`. An off hand uses Animation Rigging's Two Bone IK. Hand-set offsets are not
   used.

**First-person arms** are their own asset, because VGAC caps finger bones. The asset is an arms-only Generic
rig parented to the camera, with three bones per finger (Mixamo names) and `Socket_Hand_R` and `Socket_Hand_L`
at the grip centre. It has one grip pose per handle-radius class: `Grip_Pinch` (up to 6 mm), `Grip_Precision`
(up to 10 mm), `Grip_Tool` (up to 16 mm), `Grip_Wide` (up to 25 mm), `Grip_Palm` and `Grip_Open`. Sockets and
`Grip` empties share VGAC's axes: in Unity, +Z along the handle and +Y up. The skill's
`references/first-person-arms.md` has the Unity attach code and the IK set-up.

**Free tools only.** VGAC's models (TRELLIS.2, Pixal3D: MIT) and its rigger run locally. The Hunyuan3D builder
adds licence conditions, and its licence excludes the EU, UK and South Korea. MPFB2's MakeHuman assets are
CC0. Mixamo has no API and is not used.

A creature is two items: a `vgac` item that makes it, then a `unity-editor` item that depends on it,
wires the prefab into the game and tests it. When the plan has no such item, AOS adds one (below). VGAC
builds take 15 to 30 minutes of GPU time per asset, so the orchestrator plans them once the design settles.

How a `vgac` item runs:

- It waits until VGAC answers at `vgac.url` (default `http://127.0.0.1:8765`; "VGAC is not running: open it"). Its time limit
  is 4 hours, not the usual hour.
- The session uses the bundled `vgac-unity-assets` skill. It may run that skill's helper script and
  nothing else beyond reading; it changes no file in its worktree.
- The session queues every asset in the item at once, then ends its turn with
  `VGAC_WAIT: <asset ids>`. The item shows as waiting for VGAC builds without holding a session.
- AOS checks VGAC every minute and continues the same conversation when a build stops on a problem,
  when all of them finish, or after 6 hours. A build that needs you in the VGAC window shows in Needs
  you.
- Two vgac items run at a time (`max_running`), and a new one waits while waiting items already have
  6 builds in VGAC (`max_pending_builds`).

**One VGAC project per game.** Every asset of the game is made in the same VGAC project, so the look,
platform and Unity folders stay the same for all of them. AOS keeps that project (Settings, **VGAC
project**) and gives its id to every vgac session; the helper then uses it, refuses any other, and refuses
to make projects or change their Unity settings. Under a pinned project that sorts by folder, every
asset needs `--folder`.

- Before a project is pinned, the first vgac item sets one up and the other vgac items wait for it. Its
  brief lists the VGAC projects already linked to the game and the game's own art folders. It reuses a
  linked project that fits, or makes one with the look and platform the item's description and the game's
  notes and art give; when they do not settle the look, it asks you (a question in Needs you). It writes
  `VGAC_PROJECT: <id>` and one `VGAC_FOLDER: <name> = <what goes in it>` line per folder, and AOS pins it.
  To choose it yourself, paste the project id in Settings and press **Use this project**; clearing it lets
  the next vgac item set one up again.
- The project is linked to the main project folder, never a worktree. A pinned project that VGAC shows as
  unlinked is linked again before the next item; one linked to another game holds vgac items, saying why.
  So does a Unity folder that git ignores, since nothing made there could be checked in.
- Assets land in the game's own art folder, sorted: the project's Unity folder is that art folder (for
  example `Assets/Game/Art`) with by-folder on, and its folders are named like the game's category folders
  (`Fauna`, `Props`, ...). A session gives every asset its folder (`vgac.py make --folder Fauna ...`), so
  it lands at `Assets/Game/Art/Fauna/<Name>_<id8>/`, where the game uses it. Nothing is moved or copied
  afterwards, which is what would make duplicates. With the Unity Editor open, the import waits in
  `Assets/VGAC/<Name>/_incoming/` until the Editor takes it.

**Nothing is left unclaimed.**

- AOS notes what was uncommitted where VGAC writes (the project's Unity folder, `Assets/VGAC`, and the
  importer's `Assets/Editor/VgacImport.cs`, `Assets/Editor/VgacSpringCheck.cs`, `Assets/VgacScripts` and
  `Assets/VgacShaders`) in the main
  checkout when the session starts, and compares when it reports. Of the new or changed paths, the item
  claims the folders of the assets it named (by the 8 characters of the id in the folder name), the
  importer's files, new files under `Assets/VGAC`, and the folder `.meta` files above them; another item's assets and your own files stay
  out. If the app restarted mid-session, the paths the report names are used instead. Files an earlier,
  failed attempt at the same item left there count too.
- The claimed files are checked in to the base branch by themselves when the item reports (setting **Check
  in by itself**), and again when the Unity Editor imports more later (a `.meta`, an `_incoming` import).
  It skips while a batch merges, waits while the Editor has not imported yet, and falls back to the notice
  below when the main checkout is on another branch or has other staged changes.
- AOS then adds a `unity-editor` item, **Wire and test the VGAC assets from #N** (setting **Add a
  wire-and-test item**), unless some item already depends on the vgac item. It depends on the vgac item,
  carries its description and report, and asks for a game prefab around each VGAC prefab, hooking it into
  what uses it, and a check in Unity with a picture. It is proposed for your approval like a plan's items
  (queued at once with auto-approve).
- Files where VGAC writes that no item claimed show in Needs you (from VGAC, listed by folder), while no
  vgac item is running or waiting. Its buttons: **Plan an item to adopt them** (the orchestrator plans it,
  with anything you type in the box), **Tell the orchestrator** (sends what you typed), and **Stash them**
  (a git stash, so `git stash pop` brings them back).
- An item that depends on a `vgac` item does not start until those files are on the base branch, because
  its worktree is cut from it. It shows "waiting for VGAC files from #N to be committed to main: ...".
  While it waits, each check looks again in the asset's folders: files that appeared or changed since the
  report join the list. Files that were already uncommitted there before the session started, and have not
  changed since, stay out.
- When they cannot be checked in by themselves, Needs you lists the files with a **Commit them** button
  (and Telegram sends the same notice with a Commit button, or reply `commit`). It commits exactly those
  files to the base branch in the main checkout and nothing else. Committing them yourself works just as
  well: the dependent item starts once the files on the base branch match the ones on disk.

## Auditing 3D characters, hands and held items

Vision models forgive primitive-built "balloon" characters and miscount fingers, so a 3D asset is audited in three
steps, cheapest and most certain first. Each is a look command (`python -X utf8 <AOS>\aos\look.py ...`).

1. **The geometry gate**, `look geom <file> --type character|hands|item`, measures the mesh with no model, in
   under a second for a game asset. It reads `.glb`, `.gltf` and `.obj` itself and converts `.fbx`, `.blend`,
   `.dae`, `.ply` and `.stl` with headless Blender first. It checks:
   - scale in metres (height within the type's range; a centimetre export is caught),
   - the triangle budget and the number of separate pieces,
   - primitive assembly: pieces that are spheres, eggs, capsules or bent tubes (rings of equal hop distance fitted
     with ellipses; code-built shapes measure 0) making up most of the asset,
   - a skinned skeleton with enough joints and finger bones per hand, named by finger and side,
   - a hand socket (characters, hands) and a grip socket (items),
   - head units against the style sheet's target,
   - for a held pairing (`--item <file>`, placed at the hand socket by its grip socket, or `--held <regex>` for an
     item posed in the same file): the palm-to-handle gap, how deep the handle goes into the hand, and how far
     round the handle the hand touches,
   - the Khronos glTF validator, when `gltf_validator` is on the PATH (free).

   A hard failure prints `GEOM: FAIL - <checks>` with a fix for each, exits 1, and ends the audit: no vision
   call is made. The thresholds are named defaults in `aos\geom.py` (`THRESHOLDS`, `GRIP`); a style sheet
   (`--style`, JSON or `name: value` lines such as `head_units: 6` or `fingers: 4`) and `--set name=value`
   override them.
2. **The review set**, `look views <file> --type <type> [--ref <picture>] [--prev <previous best>] [--game-shot
   <capture>]`, renders with headless Blender (Workbench, no GPU needed, a few seconds) into
   `<evidence>\<name>-review\`: six neutral views on mid grey (front, back, left, right and two three-quarter
   views), crops of each hand and the face at full size (1024 px, never shrunk; framed on the hand and head bones,
   or on the ends of the bounding box), a solid black silhouette, `sheet.png` of the views and `panel.png` side by
   side with the reference, the previous best and the in-game view. `manifest.json` names every file.
3. **The critic**, `look critic --views <folder> --type <type> --ref <picture> [--prev <previous best>] [--held]
   [--mesh <file>] [--expect "<what it should be>"]`, is a separate one-off call with fresh context, never the
   maker. With `--mesh` it runs the gate first and stops there on a hard failure. Then: a blind "what is this?"
   look with no hints; a call that lists defects first and then answers a built-in counted checklist (fingers per
   hand, knuckle bends, palm, thumb, primitive-looking parts, seams, joints, head units, silhouette, and for a held
   item wrap, gap and penetration), in neutral wording, from the views, the full-size crops, the silhouette and the
   reference; then pairwise comparison with the reference and with the previous best, each asked twice with the
   order swapped (agreement in both orders counts, else "similar"). The code, not the model, decides each checklist
   row from the answer and has the last word: it ends with `CRITIC: pass|repair|regenerate|replace_with_library`
   and exits 0 only on pass. `--json` prints the structured result: `decision`, `defects` (region, severity,
   evidence view, description, suggested fix), `checklist`, `compared_to_reference`, `compared_to_previous`.
   `--ref` is required for characters and hands. `--model` overrides `vision.judge_model` for one call; the
   strongest vision model you allow is the better critic, since the judge model matters more than the prompt.

**Reference and style sheet.** The concept item of an asset puts its turnaround in `docs/look/concept/<asset>/`
(`front.png`, `side.png`, `back.png`, and `hands.png` for hands and first-person arms) with a `sheet.md` of head
units, height and triangle budget, unless the art bible names another folder. Give `front.png` (or `hands.png`) as
`--ref` and `sheet.md` as `--style`: the gate reads lines such as `- Head units: 4.5` or `- Triangle budget: 20000`
as they are written.

`look crop <shot> x,y,w,h --name <name>` cuts a region of a capture at full resolution into the evidence folder, for
hand and face crops of engine captures.

**Engine captures.** For a character or hand built or posed in the engine, a capture test produces the same set:
six neutral views of the asset alone on a grey background with flat light, the in-game camera view, a crop of each
hand and the face at full resolution (or `look crop` on a 2560x1440 capture), and a black silhouette (an unlit black
material on a white background). To run the gate on a mesh built in code (such as one from `ShapeBuilder`), the
capture test also exports it in metres: bake each `SkinnedMeshRenderer` (`BakeMesh`) or take each `MeshFilter`'s
mesh, transform the vertices to world space and write an OBJ (`v x y z` lines, an `o <name>` line per part and
`f a b c` lines, 1-based). Write the skeleton and sockets beside it as `<name>.rig.json`:
`{"bones": {"LeftHandIndex1": [x, y, z], ...}, "sockets": {"hand_R_socket": [x, y, z]}}`. For a skinned
character, the glTFast package's exporter (free) writes a GLB that keeps the skeleton. Export a held item posed in
the hand into the same file and use `--held <the item's name>`.

**Rules AOS applies to these assets** (items of type `asset-3d` or `vgac`, and items whose title or description names
a character, hands, arms, a glove, a held item or a creature):
- The maker's brief carries the three steps and asks for the last `GEOM` and `CRITIC` lines in its report, with a
  `METHOD: <how it was built>` line. The maker's own reading of a picture is never approval.
- A failing `GEOM` line, a `CRITIC` line other than pass, or a judge `VERDICT: FAIL` in the maker's report cannot be
  downgraded: when the reviewer accepts past one, AOS turns the accept into a send-back with those lines as findings.
- Integration-check screenshots prove a route, never a look; that check's brief says so.
- After two failed rounds with the same method, the next attempt's brief says to switch method (regenerate by a
  different route, or adapt a library or base asset), and an attempt that names the same method again is sent back.
- Visual and scene checks of such items get the `asset-review-3d` skill (the 3D art pack also suggests it for
  `visual-check` and `scene-check`).

## Work that needs Unity to run (`unity-editor`)

Ordinary sessions cannot start Unity: each works in its own copy of the project, where Unity would
import everything from scratch, and Unity locks the folder it opens. Work that only Unity can do goes
to the `unity-editor` type instead, and the orchestrator splits stories that way: a `unity-scene` item
writes the code and the editor generator, then a `unity-editor` item that depends on it runs the
generator and the audit and commits what they make.

- **The lanes.** `unity-editor` items, and the game checks that run the game, share persistent copies of
  the project: `<worktrees>/_lane-unity-editor`, and `_lane-unity-editor-2` and on when Settings, Unity,
  Unity lanes (`tools.unity.lanes`, 1 to 4) is above 1. A task type's `lane` names the lane it uses. Unity
  Personal allows three Editor instances on one computer, so running lane items, sharded batch checks and
  batch Unity runs share `tools.unity.max_instances` (3): a lane item over it waits, a batch Unity run waits
  for a free instance (and gets the last one before a new lane item), and a sharded check runs fewer copies. Each copy
  is switched to an item's branch and cleaned, but keeps its Library, so Unity imports only what changed. On
  its first run a copy takes its Library from the first lane, or else from the main checkout, unless Unity has
  that project open. Each copy holds one item at a time: while it runs, is in review or waits for your
  answer, and an answered item goes back to its own copy. Each copy costs disk the size of one project and,
  while Unity runs, the Unity run's reservation (`tools.unity.cpu`, `ram_gb`, `vram_gb`); the session itself
  reserves little. Items whose files overlap still take turns.
- **Starting Unity.** The session may run Unity only through AOS's wrapper:
  `python -X utf8 <AOS>/aos/unity_cmd.py -executeMethod Namespace.Class.Method`. The wrapper runs Unity
  headless on the lane's project (it ignores any `-projectPath` the session gives), prints the error
  lines and the end of the log, saves the full log in `.aos/logs`, and returns Unity's exit code.
  Unity.exe itself and the Unity MCP tools stay refused, so nothing touches the project you have open.
  The wrapper adds `-quit` to every run but `-runTests`, so Unity exits once the method returns. A
  method that works over several frames and calls `EditorApplication.Exit` itself (one that enters Play
  Mode to capture, say) runs with `--no-quit`: Unity stays up until the method exits it, at most 30
  minutes (`--timeout-min N` changes that, never past the task type's own limit). Past the limit the
  wrapper kills Unity and its helper processes and returns 124, so a hung method cannot hold the lane.
  A repeat of the session's own last run is answered from its saved result without starting Unity when nothing in
  Assets, Packages or ProjectSettings changed and the last two runs (the first repeat always runs) ended with the same
  code. The answer says Unity was not started; `--force` runs it. An edit, a crash or a timeout always runs.
  **A passing test run is shared between sessions.** When a `-runTests` run passes, the wrapper keeps its result file,
  its log and the files it wrote to the session's evidence and scratch folders in `.aos/unity-results`. A later session
  that asks for the same tests gets copies, at its own `-testResults` path and in its own evidence folder, and Unity is
  not started; the output says so, with the session that ran it, when, and the test counts. Everything known to decide
  the result must be the same: the content of Assets, Packages and ProjectSettings (compared as git would store it, so
  testing uncommitted work, committing it and checking it out elsewhere still match), the arguments, the files that
  arguments and environment variables name, the environment variables (all but a short list of per-session ones in
  `aos/unity_results.py`), the graphics setting and the Unity build. Unity always runs when anything cannot be compared:
  the project is not in git, holds links or takes a package from a folder outside Packages. Failures, crashes,
  timeouts, runs without `-testResults`, and `-executeMethod`, `--then` and `--no-quit` runs are never shared, and a
  failure removes an earlier pass of the same content. A pass during which the project's files changed (Unity writing
  the `.meta` files of new scripts, say) is not kept either; the output names the first files that changed.
  Entries go after 7 days, or oldest first above 3 GB together;
  the folder may be deleted at any time. The wrapper cannot see other things a test reads (a file outside those folders,
  a server, saved player data, the date): use `--force` when one of them changed.
  **Several methods in one start.** Every call starts the editor again (about 40 seconds before the method
  runs), so the sessions are told to combine the runs they need: `-executeMethod A.B.Check --then A.B.Capture
  --then A.B.Run` runs the methods in order in one start and stops at the first failure; the exit code is
  that failure's and the output lists each method as ok, FAILED or not run. Unity runs one `-executeMethod`
  per start, so for such a call the wrapper puts a small Editor script, `AosThenRunner`, in `Assets/_AosThen`
  for the length of the run; it calls each method by name and is removed, with its `.meta` files, when the
  run ends (a leftover from a killed wrapper goes at the next run). The folder is also listed in the
  project's `.git/info/exclude`, so it never reaches a commit. Each method must finish inside its own call;
  one that works over several frames, or calls `EditorApplication.Exit` (which ends Unity, so it goes last
  or alone), goes in its own call. If Unity exits with code 0 before every method is ok, the wrapper returns 3
  and names the method that ended Unity and those that did not run; that code is also the saved result.
  `--no-quit` and `-runTests` are refused with `--then`. A combined call has its own saved result, as above. Sessions are told to wait on the wrapper and
  not to start Unity in the background and poll.
  Unity starts with a graphics device (still batch mode, no window), so Editor code can render
  pictures to check with the look command; set the task type's `graphics` to false for `-nographics`.
- It waits while Unity is not installed or its path is not set, and has a 3 hour time limit.

## Game checks: did it get built, is it fun, does it look right

Unit tests prove the parts; they do not prove a player can reach them, that the game is fun, or that it
looks right from the player's camera. With the Game (Unity) pack on, plans and goal runs check the game
itself.

- **The design brief.** `design_brief` (default `docs/design-brief.md`) is one page: the pillars, the core
  loop, the tone, what a player must feel in the first ten minutes, and the fun bar. The planner and every
  session read it. When the file is missing, the next plan starts with a `design` item that writes it from
  the game's own design documents.
- **The art bible.** `art_bible` (default `docs/art-bible.md`) is one page: palette, shapes, lighting, camera,
  scale, UI tokens and references. When it is missing, a plan's first art item writes it. It goes to
  the ui, unity-scene, asset-3d, vgac, storyboard, visual-check, scene-check and art-2d types (a type's own
  `art_bible` setting overrides this); other types get nothing. A reviewer of one of those items gets it, and the
  design brief, under "Judge against these", the same sections as the implementer. `look judge` runs once per attempt on
  the final picture, not in a loop.
- **Sections by type.** A session gets the `## ` sections of the two documents its type can use, each whole.
  Headings are matched by name, whatever their number or case.

  | Document | Type | Sections |
  |---|---|---|
  | design brief | feature, balance | pillars, core loop |
  | design brief | ui, unity-scene, storyboard | pillars, core loop, tone |
  | design brief | copy, creative-writing | pillars, tone, first ten minutes |
  | design brief | asset-3d, vgac | pillars, tone |
  | design brief | every other type that gets it | all |
  | art bible | ui | palette, shapes, UI tokens |
  | art bible | asset-3d, vgac | palette, shapes, materials, lighting, camera, scale |
  | art bible | art-2d | palette, shapes, materials, UI tokens |
  | art bible | every other type that gets it | all but references |

  A heading that is none of these names is the project's own and always goes. If none of a type's sections is
  found, it gets them all. Above 8,000 characters, whole sections are dropped from the end. A line names what
  was left out and the file. A type switched on only by its own `design_brief` or `art_bible` setting gets
  everything. The planner reads the documents as before.
- **Planning rules for games.** The core loop is made playable from the boot scene before breadth; every
  item that adds something a player uses says in its pass mark how a player reaches it in PlayMode, and one that
  adds a player action says what the player sees, hears and feels at once (within about 100 ms); numbers
  get `balance` items; art in a scene gets a `scene-check`. Before a new stretch of play, a `design` item answers
  the fun sheet for it. An item that changes play says what it should feel like (`FEEL:` in its pass mark), and the
  next playtest answers keep, change or undo. A big new idea gets three designs compared first.
- **Audio.** The `audio` type (game-unity pack) makes music and sound effects saved into the project and wired
  to the event that plays them. It starts on Sonnet, the `comfyui-game-music` skill is suggested where it is
  installed, and no GPU or service is granted by default: a session asks for one. Its pass mark names each
  event, file, loudness and loop points. Foundations (UI tokens, the Input Actions asset, a conventions file)
  are planned as one item each before breadth, and every item that adds a player action or screen says which
  sounds it needs.
- **The playtest kit.** The checks drive the game through the project's own kit, built by ordinary items
  and kept in the repository: PlayMode journey tests that start from the boot scene and play the loop with
  simulated input, one of which reads its input script from a file; the journeys also write a telemetry file
  (time to first input, deaths, idle seconds, frames from input to response). A capture method takes the
  finished frame (`ScreenCapture.CaptureScreenshotAsTexture()` after `WaitForEndOfFrame`, in a graphics session;
  where that never resumes in batch mode, a camera render with the overlay UI drawn over it; a kit that leaves
  the overlay UI out is a finding) at named points, as single pictures and as burst captures of moving moments (numbered frames,
  for `look sheet --frames`). Pictures, bursts and telemetry go into the evidence folder. The playtest reads the
  telemetry and the sheets; a kit without them is a finding, not a guess.
  A burst waits for the game's ready signals only, never for a settled picture. When the world is random, every
  journey and capture starts from one fixed seed.
  Add the journeys to `batch_checks` (`unity -runTests -testPlatform PlayMode ...`) so a
  batch that breaks the loop fails. Batch checks run in the Editor; nothing builds a player unless you turn on
  the build gate (next item).
- **The player build gate.** `goal_runs.build_gate` is `off` by default, and any value other than `end` reads
  as `off`: nothing changes. With `end`, once when a goal run is done AOS runs
  `unity -runTests -testPlatform StandaloneWindows64` in a worktree of its own (`_player`, beside the other
  worktrees) at the base branch's head, through the same Unity lane, trust rule and timeout as any batch check.
  Its first run imports the whole project and takes disk space for a second Library; the worktree is kept so
  later runs are faster. It runs on a thread of its own so the end of the run waits for nothing. A restart
  of AOS does not run it again. Three outcomes: the player did not compile or a test failed, which becomes
  findings (the first errors, source "player build") for the next wave or run; Unity could not run (licence,
  an Editor open on the project, lane busy, timeout), which is one note in the log and on the run and says
  nothing about the game; or it passed, one line on the run. Journey code that calls `UnityEditor` outside
  `#if UNITY_EDITOR` will not compile into a player: that is a finding the gate exists to produce. A full
  player run can hold the Unity lane for tens of minutes.
- **Compile in Unity before merging.** A `test_command` that builds the scripts as a plain .NET project
  never sees Unity's own assemblies, Unity-only types or `internal` members across asmdefs, so code that
  does not compile in Unity can merge. When a trusted Unity project has no batch check that runs Unity,
  Project setup (Settings > Testing, and Needs you) offers **Add unity -quit**: it puts `unity -quit` first in `batch_checks` and turns
  on `tools.unity.seed_library`, so the integration worktree copies the main checkout's Library once
  instead of reimporting everything. **Not now** hides the offer. To let other machines take the tests too,
  add a plain .NET test project for the engine-free code and make it the test command: Project setup finds it.
- **Real assets, not Git LFS pointers.** A worktree that holds LFS pointer files looks like a broken game:
  no models, flat grey ground, missing sounds. AOS fills pointer files from the local LFS store
  (`git lfs checkout`, no download) in every new session worktree and once per batch in the integration
  worktree, and names in the session's brief any it could not fill, so nobody judges or "fixes" them.
- **Pass marks that hold.** When the planner leaves it out, AOS adds to the pass mark of each feature,
  unity-scene, unity-editor and ui item the requirement to show in PlayMode how a player reaches what it adds
  (or say what is missing), and to each playtest-kit item the kit requirements below. The reviewer judges an
  item by its pass mark, so neither depends on a session remembering the planning notes.
- **Kit requirements go where the kit is built.** The game planning notes tell the planner to copy the kit's
  requirements into the pass mark of each item that builds or extends the kit: it compiles in Unity, journeys
  hold the Input System test fixture instead of deriving from it, networked runs take a free port, and
  captures are at the target resolution, wait for a rendered game and fail fast. Only that session and its
  reviewer see them, and the review holds them. Other sessions carry none of it.
- **Kit pitfalls, on demand.** The playtest harness skill's `references/engines.md` section 11 lists the
  traps that make a working game look broken in a kit run, with the fix for each. Play checks read it when a
  run looks wrong; it is not in any brief.
- **Capture only a rendered game.** A game can take a minute or more to stream its world, the player and
  the HUD, and a capture taken before then shows a half-loaded scene that looks like a bug. The kit's
  capture waits for the game's own ready signals (world spawned, no asset loads pending, player body and
  HUD present), then for the picture to settle, with a timeout of about 3 minutes, and logs how long it
  took. Checks judge a picture only after that ready line. A kit without the wait is itself a finding, and
  until it gets one, checks take two captures some seconds apart and judge only when `look diff` finds
  them nearly the same. A game still not ready at the timeout is reported as a finding.
- **The check types.** They report and change no files.

| Type | What it does | Ends with |
|---|---|---|
| `integration-check` | Walks each feature's route from the boot scene in PlayMode, and runs the orphan scan (`aos/unity_orphans.py`): components on no scene or prefab, classes only tests use | `ROUTES: a/b`, `ORPHANS: n` |
| `playtest` | Plays timed journeys as two or three personas, reads the kit's telemetry and burst sheets, and fills in the fun sheet | `BASIS: played`, `partly played` or `code only`, `LOOP: works` or `broken`, `FUN SHEET:` with a level for each question |
| `scene-check` | Judges scenes from the player camera with the player in frame: scale, composition, readability, mood | `SCENE: n` |
| `pillar-review` | Reads the play reports and changes against the pillars and tone; text only | `DRIFT: n` |
| `triage` | Merges the check reports into one ranked fix list for the next wave | |

  `integration-check`, `playtest` and `scene-check` run in the Unity lane, shared with `unity-editor`
  (one item at a time, one Library), through the same wrapper with PlayMode tests and `-executeMethod`.
- **The fun sheet.** One set of eight questions is used to plan play and to review it: goal, busy hands, choice,
  novelty, payoff, mastery, growth and surprise. The playtest gives each a level from 0 to 4 with its evidence, or
  "not seen"; there is no average. The text is in `aos/funsheet.py`, and the game skills read it from
  `aos-skills/skills/game-playtester/references/fun-sheet.md`. A line `Not aimed for: mastery because ...` in the
  design brief leaves a question out.
- **Genre profiles.** What a game is judged by depends on its genre. `aos/fun_profiles/general.json` holds the defaults: each
  question's weight and floor, whether it is one of the core ones, each measure's values and whose number counts, and
  how long and as whom to play. A genre (`tending`, `action`, `card`, `puzzle`, `roguelite`) or a trait (`calm`, `co-op`) holds only what differs, with its reason and
  source. The design brief picks them with `Genre: tending` and `Traits: calm`, and sets `Session length: 40 minutes`.
  The order is general, genre, traits, then the design brief's own lines, value by value; two traits that set the same
  value give the harder one. The brief can change one value with `Measure idle_share: 75, 55, 35, 20 because ...` or
  `Question mastery: floor 3 because ...`; a line without a reason is left out. Without a genre, or with one that has no
  profile, the general one is used and every result says so. A card in Needs you then asks for the genre, once: it
  proposes one from words in the brief, and you can take it, choose another or keep the general one. For a genre
  without a profile it offers to have one drafted, with sources, in the project's `docs/fun-profiles/`. A draft is used only once you accept
  what it changes. Every value in use, and where it comes from, is in `.aos/fun-criteria.md`.
- **Blind comparison.** When a playtest and the one before it both kept written evidence, one `feature-review` item
  gets the two as A and B, in random order and without item or wave numbers, and says which is more fun and why. The
  answer goes to the next plan. It decides nothing.
- **The estimated score.** AOS works out a number from the sheet: "Estimated fun 5.7, 4.5 to 6.1 depending on
  what the review could not see (an estimate, not a rating by people)", with the two weakest questions. Most questions have a measure, such as the longest idle
  stretch, whose value suggests the level; the review may raise a level by at most 1 above it. The values are AOS's
  starting judgements. Each measure says whose number it is: the sensible player's, from the middle one of its seeds,
  unless it says otherwise. The criteria are fixed when the first goal run of
  the game starts. A later change in the brief or in a profile becomes a card in Needs you; AOS uses it only once you
  accept it, and logs that. Ratings and gains under other criteria are not compared. The number is halfway between the average level (goal, hands and payoff usually count double) and the average
  of the two weakest, capped at 3, 5 or 7 when one of those three is at level 0, 1 or 2. The range counts what nobody
  saw as 0 and as 4. It decides nothing. It is in the event log, and folded on the rating card so that it does not
  lead your score. AOS keeps your scores beside it and shows how far off it was; after five it may ask to correct it.
- **Ready for people.** By the general profile, a build is ready when the playtest played it and its loop works, goal,
  hands and payoff are 3 or more, every other question is 2 or more, and at most two of those others were not seen. If it is not ready, the next
  wave aims at the weakest two. A sheet that is missing or incomplete never counts as ready and plans no wave.
- **Who says it is fun.** Only your rating does. When all of a goal is built, its run ends as "ready for people" and
  waits for nothing. With Work without me on, the next epic goes on as the project's own plan allows. If two playtests
  in a row bring no real gain (at least two levels, or a ready build), AOS plans no more changes for fun, asks you to
  play, and starts no new epic unattended after that run until you answer.
- **Older reports.** `FUN: n/10` still counts for projects whose edited playtest brief asks for it: at or above the
  bar means ready for people. An unedited brief is updated by itself.
- **Wave gates.** In a goal run, once a wave that merged work has settled, AOS adds an `integration-check`,
  a `playtest` and a `triage` item (those the wave did not plan) and the wave waits for them. The next
  wave's plan gets their verdicts and is told to plan the triage list's must-fix items first. A core loop
  broken two waves running, or a fun score that falls by `goal_runs.fun_drop_stop`, stops the run and asks
  you. A playtest whose `BASIS` is `code only` counts as none: its LOOP and FUN are not used, and the wave says
  why. `fun_drop_stop` compares only the older `FUN: n/10` scores. `goal_runs.game_gates` false turns the gates off.
- **Your score.** At the end of a goal run, at most once a day while one goes on, and when its playtests stop bringing a
  gain, Needs you shows "Play it and rate it": what was built, what is still open and how to run it. It asks whether you
  wanted to keep going, where you got bored, what you wanted next, and a score from 0 to 10; only the score is required.
  Not now closes the card until the next occasion. Work without me never answers it, and a run never waits for it. What
  you write becomes findings for the next plan, and the Orchestrator's chat gets it in full. On a run that is ready for
  people, a score at the design brief's fun bar or above meets the goal, unless you did not want to keep going. A lower
  one opens the "not met" card with your words. A rating the review did not expect is told to the project's later
  playtests (the last three).

The orphan scan also runs by hand: `python -X utf8 aos/unity_orphans.py <Unity project folder>`.

## Headless Unity and Blender

A targeted check or a batch check that starts with `unity` or `blender` runs that program headless:

- `unity -executeMethod Build.Check` becomes `Unity.exe -batchmode -nographics -projectPath <worktree project> -logFile - ... -quit`
  (`-quit` is added unless the command uses `-runTests`, which quits by itself).
- `blender scenes/rock.blend -P checks/rock.py` becomes `blender.exe -b --python-exit-code 1 ...`, so a
  failing script fails the check.

The program is found automatically (the Unity editor matching the project's `ProjectVersion.txt`, the
newest Blender), or set in Settings. While a tool runs, the app reserves its CPU, RAM and VRAM
(`tools.<name>`), so it does not start sessions into a machine that a Unity import is filling.

Unity is special: it locks its project folder, and each worktree is a separate project that would
import everything from scratch. So by default (`tools.unity.where: "batch"`) Unity runs only in the
integration worktree, one run at a time per project folder, and that worktree keeps its Library
between batches. Add Unity checks under "Batch checks" in Settings.

Unity Personal allows one computer and three Editor instances, so Unity checks cannot spread. Game logic that
needs no engine can: unity-scene items put new game logic in an assembly with No Engine References and test it
with `dotnet test`, and leave existing Unity code where it is unless an item asks to move it. Add that test as a
batch check marked fast (`[fast, seat-free] dotnet test Logic.Tests` in Settings): it runs before the Unity checks,
and when it fails the batch stops before any Unity run starts. Seat-free says it needs no Unity and no local tool,
for running on another machine later; today it runs here. "Copy Library once" seeds the
integration worktree from the main checkout's Library to skip the first import (it can be many GB).
