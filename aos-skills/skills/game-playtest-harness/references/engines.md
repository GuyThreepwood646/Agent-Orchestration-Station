# Driving the build: engine-by-engine
What this is: how an agent opens, sizes, plays, captures and tests a game in Unity, Godot, Unreal and web builds, with the tool names and flags that exist as of September 2026.
When to read it: at step 2 of the workflow (inventory drivers), and whenever a driver call fails or a capture looks wrong. Read only the section for the engine in the profile.
Evidence quality: mixed. Tool names and flags from fetched source files are stated plainly; vendor docs that could only be seen through search summaries are cited as such; Unverified items are labelled inline. Tool lists move fast: always confirm against the live tool list in your session.

## Contents
1. The six capabilities (any engine)
2. Unity: MCP servers
3. Unity: a live-Editor pass, step by step
4. Unity: command line (tests, builds, headless)
5. Unity: phone sizes, Device Simulator, safe area
6. Unity: input without a human
7. Godot 4
8. Unreal
9. Web builds (Playwright)
10. Anything else, or no driver at all
11. Unity: playtest kit pitfalls (field-tested)

---

## 1. The six capabilities (any engine)

A playtest pass needs six things from its driver. Map every tool you have to one of these before you start, because a gap in any one changes what evidence you can produce:

| Capability | Why it matters | If missing |
|---|---|---|
| Open a scene / level / URL | start from the entry the profile names, not wherever the Editor happens to be | ask the operator to open it; note it in the report header |
| Enter and exit play | the pass is about the running game, not the Editor | ask the operator; or run a build |
| Act (input, menu items, executed code) | reach states and press controls | static trace for anything you cannot reach |
| Capture the composited frame | a screenshot is the primary observation [S46][S47] | evidence tops out at "Verified in code" |
| Read the console / log | exceptions and warnings are findings the screen hides | ask the operator for the log file |
| Run tests asynchronously | baselines and regressions without blocking the session | CLI in a separate process, or skip with a reason |

Both community Unity servers below cover all six; the official Unity server was only confirmed (via search) for scene, hierarchy and console [S1][S8][S9].

## 2. Unity: MCP servers

| Server | Install | Scope | Notes |
|---|---|---|---|
| CoplayDev "MCP for Unity" | Package Manager, git URL `https://github.com/CoplayDev/unity-mcp.git?path=/MCPForUnity#main`, then Window > MCP for Unity > Configure All Detected Clients [S1] | v10.0.0 (2026-06-30); Unity 2021.3 LTS to 6.x; Python 3.10+ via `uv`; MIT; 47 tool entrypoints [S1] | tools listed below [S2]–[S7] |
| IvanMurzak "AI Game Developer — Unity MCP" | `openupm add com.ivanmurzak.unity.mcp`, the installer .unitypackage, or `unity-mcp-cli install-plugin <project>` [S8] | 70+ tools; can run inside the Editor or a runtime build [S8] | project path cannot contain spaces [S8] |
| Unity's own MCP server (inside `com.unity.ai.assistant`) | Unity 6 (6000.0)+ with the package; settings at Edit > Project Settings > AI > Unity MCP Server [S9][S10] | scene, GameObjects, component values, build settings, console [S9] | via search only; one summary says it is deprecated in favour of a "Unity CLI" [S10], which is Unverified. Confirm the live tool list |
| Others | FunplayAI, AnkleBreaker-Studio, mitchchristow, CoderGamester; akiojin's server is deprecated in favour of akiojin/unity-cli [S11] | advertised only | not evaluated |

Capability map for the two servers with fetched tool lists:

| Capability | CoplayDev tool [S2]–[S7] | IvanMurzak tool [S8] |
|---|---|---|
| Open scene | `manage_scene` action `load` [S3] (path relative to `Assets/`, or `build_index`), `get_build_settings`, `get_hierarchy` (paged) | `scene-open`, `scene-get-data`, `scene-list-opened` |
| Play / pause / stop | `manage_editor` actions `play`, `pause`, `stop` | `editor-application-set-state` |
| Act | `execute_code` (C# method body, must `return`), `execute_menu_item`, `manage_gameobject`, `manage_ui` | `script-execute`, `reflection-method-call`, `gameobject-*` |
| Capture | `manage_camera` action `screenshot`: with no camera it uses ScreenCapture and includes Screen Space-Overlay canvases; naming a camera excludes them. `include_image=true` returns inline PNG; `screenshot_super_size`; `batch='surround'` for a 6-angle sheet; `capture_source='scene_view'` | `screenshot-game-view`, `screenshot-camera`, `screenshot-scene-view`, `screenshot-isolated` |
| Console | `read_console` | `console-get-logs`, `console-clear-logs` |
| Tests | `run_tests` returns a `job_id`; poll `get_test_job` (`wait_timeout` long-poll) | `tests-run` |

Things the tool docs say that change how you work:
- `execute_code` has safety checks that "block known dangerous patterns but is not a full sandbox", and no documented timeout [S6]. Treat every executed snippet as code running inside the owner's Editor with the owner's permissions: read-only queries and state setup only, never file deletion, never network calls, never an unbounded loop.
- `run_tests` in PlayMode needs a longer `init_timeout` (default 15000 ms; 120000 recommended) because of domain reload, and a domain reload can orphan a running job; `clear_stuck` clears it [S7]. So start the job, do other work, poll; never block the session on one call.
- Screenshots written by ScreenCapture take paths relative to the project root (for example `Captures/foo.png`) [S5]. That puts files inside the repo: copy them to your evidence folder and delete the originals, or point the capture at a git-ignored folder, so no stray images get committed.
- Composited captures use a `WaitForEndOfFrame` coroutine in play mode; before Unity 2022.1 the server falls back to camera rendering, which drops overlay UI [S5]. On an older Editor, verify overlays appear in your first capture before trusting the rest.

## 3. Unity: a live-Editor pass, step by step

1. **Inventory.** List the MCP tools in the session and fill the capability table above. If there are none, say so in one line and switch to static trace (section 10); do not pretend to have played.
2. **Check for another Editor.** Two Editors on one machine share PlayerPrefs, persistentDataPath and Firebase state (see persistence.md). Ask or check before you touch state.
3. **Open the entry scene from the profile** (`manage_scene load` / `scene-open`). Many projects register services in a bootstrap scene; starting elsewhere produces failures that are artefacts of your setup, not bugs.
4. **Set the size** (section 5) before the first capture, so every screenshot in the pass is comparable.
5. **Reset or seed state** with the profile's reset recipe (persistence.md), and write down exactly what you set.
6. **Enter play** (`manage_editor play` / `editor-application-set-state`, or `EditorApplication.EnterPlaymode()` from executed code [S21]).
7. **Loop:** act, wait for the frame to settle, capture, read the console, log the step (report-format.md, play log). One action per step keeps the trace replayable [S48].
8. **Exit play** at the end and confirm nothing in the scene was saved. Play-mode changes are discarded; Editor-mode edits are not, so revert any accidental change with version control and say so in the report.

Enter Play Mode options (`EditorSettings.enterPlayModeOptions`: `DisableDomainReload`, `DisableSceneReload`) make entering play faster but keep static state alive between runs [S21]. If the profile says they are on, a "fresh start" is not fresh: reset statics or restart the domain before a first-run check.

## 4. Unity: command line (tests, builds, headless)

Test run (Unity Test Framework CLI) [S12]:
```
<Unity> -runTests -batchmode -projectPath <project> -testPlatform EditMode -testResults <out.xml>
```
| Flag | Meaning [S12] |
|---|---|
| `-testPlatform` | `EditMode`, `PlayMode`, or a BuildTarget name for a player |
| `-testResults` | output path; NUnit XML (defaults to the project root) |
| `-testFilter` | semicolon list or regex of full test names; `!` negates |
| `-testCategory` | semicolon list or regex; `!` negates |
| `-assemblyNames` | limit to test assemblies |
| `-runSynchronously` | one Editor update; EditMode only |
| `-randomOrderSeed` | non-zero seed to shuffle order (record it) |
| `-playerHeartbeatTimeout` | seconds to wait for a player; default 10 minutes |
| `-retry`, `-repeat` | rerun counts |
| `-forgetProjectPath` | do not add the project to Hub history |

- UTF 1.4.6 (2025-02-03) is the latest 1.x on the package mirror [S13]; UTF 2.0 prints a settings summary in batchmode and logs exit better [S14]. Read the version from the project's package manifest rather than assuming.
- `-batchmode` suppresses pop-ups and needs no human; `-nographics` starts no graphics device [S15]. Without a graphics device, framebuffer or texture read-back does not work [S16], so a headless run can test logic but cannot take screenshots. A visual pass needs a live Editor or a run without `-nographics`.
- PlayMode from the CLI has user reports of failing on the second run [S17]; if it misbehaves, run PlayMode through the live Editor's MCP test tool instead and say which route you used.
- Builds: `-batchmode -quit -projectPath <p> -executeMethod Namespace.Class.Method -logFile <path>` [S15]. Build only if the profile says the pass needs a build; builds are slow and may change platform settings.
- A batch-mode instance generally cannot open a project that is already open in another Editor (Unverified in this research). Check the profile's gate section: projects often route tests through a live Editor when it is open and the CLI when it is closed. Some projects wrap this in their own "Unity CLI" command; use the exact command the profile gives.
- GameCI's `unity-test-runner` wraps the same CLI for GitHub Actions and reads the Unity version from `ProjectSettings/ProjectVersion.txt` [S23].

**Build proof (before judging).** An exit code of 0 and an open game do not show you are looking at the new build. First find a log line, version string or visible change that only this item's code produces, and quote it in the report header. If you find none, write "build not proven new" and lower the evidence level of what you saw to "Likely".

## 5. Unity: phone sizes, Device Simulator, safe area

- **Set the Game view resolution from code:** `UnityEditor.PlayModeWindow.SetCustomRenderingResolution(width, height, "name")`, read it back with `GetRenderingResolution(out w, out h)`, and switch between Game view and Simulator with `SetViewType(PlayModeViewTypes...)` [S20]. The API arrived in the 2022.2 cycle [S20]; on older Editors use the project's own helper (profile, "sizes") or ask the operator to pick the size by hand. Run it through `execute_code` / `script-execute`, then read it back and put the actual numbers in the report header.
- **Device Simulator** (the Game view's Simulator mode) simulates `Screen` and `SystemInfo`, the safe area, orientation and resolution; mouse clicks become touches [S18]. It "does not provide an accurate representation of how your application will run on a device": no performance fidelity, no platform `#define`s such as `UNITY_IOS`, no gyroscope, single touch only [S18]. So a notch or safe-area finding seen in the Simulator is real layout evidence, but a performance, multi-touch or platform-code finding needs a device and gets the "Needs device check" label.
- The plain Game view has no notch; use Simulator with its Safe Area toggle for inset checks [S18].
- `Screen.safeArea` is a read-only `Rect` in device pixels with a bottom-left origin; UI Toolkit (top-left origin) must invert it [S19]. Unity 6.6 adds a uGUI SafeArea component [S19]. When a layout looks wrong, log `Screen.safeArea` and `Screen.width/height` from executed code alongside the screenshot so the developer can see the numbers the UI was given.
- Sizes to test come from the profile. If the profile is silent, pick one small phone, one tall notched phone, one tablet and one landscape size, and state them; do not invent device market-share claims to justify them.

## 6. Unity: input without a human

Three routes, in order of preference:
1. **The project's own dev hooks** (debug menus, rigged scenarios, cheat commands) from the profile. They exist to reach states fast and the team trusts them.
2. **Executed code** that invokes the same handler a tap would (for example a uGUI button's click event) or a menu item (`execute_menu_item`). Fast and reliable, but it bypasses raycasting, so it will "press" a button that a player cannot see or reach because something covers it. For any check about whether a player *can* use a control, confirm in the screenshot that the control is visible and unobstructed, and say in the finding that input was code-driven.
3. **Simulated device input.** The Input System's `InputTestFixture` drives input from code without physical devices, and "generated input in tests is treated the same as input from platform backends" [S22]. That belongs in a PlayMode test the team can keep, which is the right home for any path worth re-running.

## 7. Godot 4

One binary is editor, game and headless runner, so the harness only needs its path (`GODOT_PATH`) [S29].

| Flag [S24] | Use |
|---|---|
| `--path <dir>` | project folder (must contain project.godot) |
| `--headless` | no display, dummy audio: for tests and servers, not screenshots |
| `-s <script>` | run a script (test runners) |
| `<scene.tscn>` (positional) | run a specific scene |
| `--resolution WxH`, `--position X,Y`, `-w` | window size and placement for visual passes |
| `--fixed-fps <n>` | deterministic frame pacing |
| `--quit`, `--quit-after <n>` | exit after the first or nth iteration |
| `--log-file <path>`, `-v`, `--print-fps` | evidence |
| `--export-release/--export-debug <preset> <path>` | builds |

Test runners:
- GUT: `godot --headless -s res://addons/gut/gut_cmdln.gd -gdir=res://test -gjunit_xml_file=<out.xml> -gexit` [S25][S26]. Options include `-gtest`, `-gselect`, `-gconfig` (default `res://.gutconfig.json`) [S25]. A GUT 9.0.1 headless failure was reported [S26]; record the GUT version.
- gdUnit4: v6.2.1 supports Godot 4.5 to 4.7.1 and writes JUnit XML and HTML [S27]. Headless needs `--headless --ignoreHeadlessMode`, because headless is off by default to protect UI tests [S28].

MCP drivers: Vollkorn-Games/godot-mcp exposes `run_project`, `stop_project`, `run_interactive` (TCP input injection), `send_input`, `send_key`, `send_mouse_click/drag`, `send_key_sequence` (keys, waits, screenshots and signal monitoring in one call), `game_screenshot`, `get_scene_tree`, `game_state`, `get_debug_output`, `get_runtime_errors` (Godot 4.5+ backtraces) and `run_tests` (GUT headless); it can be limited with `MCP_READ_ONLY`, `MCP_TOOLSETS`, `MCP_EXCLUDE_TOOLS` [S29]. Setting `MCP_READ_ONLY` for an audit pass is a cheap safety win. Other Godot MCP servers exist (beckettlab, satelliteoflove, mkdevkit) [S30].

## 8. Unreal

- Command-line automation: `UnrealEditor <Project>.uproject -Game -ExecCmds="Automation RunTests <filter>;Quit"`; `Automation RunAll` runs everything and `Automation List` lists tests [S31]. Flags such as `-unattended -nopause -NullRHI -log` are widely used with this but Unverified here; `-NullRHI` (no rendering) would rule out screenshots in the same way `-nographics` does in Unity.
- Gauntlet (CI-grade, runs on editor, client or device): `RunUAT RunUnreal -project=<uproject> -platform=Win64 -configuration=Development -build=<local|editor|path> -test=UE.EditorAutomation` (or `UE.TargetAutomation` with `-runtest=<name>` and `-device=<ip>:<platform>`) [S32]. A full example with a JUnit report path is in Daedalic's plugin README [S33].
- Epic documents an MCP server embedded in the Unreal Editor over local HTTP (actors, lighting, materials, Slate widgets) [S34]; community servers also exist [S34]. Confirm whether your server exposes play-in-editor control and viewport capture before planning a visual pass.

## 9. Web builds (Playwright)

- A WebGL or WebGPU game is "just a canvas" to Playwright: there are no DOM children to click [S35]. Click by position relative to the canvas: `canvas.click({ position: { x, y } })` [S36]. Record the canvas size with every coordinate, because positions break when the viewport changes.
- Wait for a real readiness signal (a flag the game sets, `page.waitForFunction`), never a fixed timeout [S35][S36]. If the game exposes none, that is worth a finding for the engineers: it makes every automated check flaky.
- For repeatable captures: freeze time with `page.clock.setFixedTime`, set `page.emulateMedia({ reducedMotion: 'reduce' })`, mock network data with `page.route`, and run in a fixed environment such as the Playwright Docker image [S36]. Pixel comparisons need tolerance: about `maxDiffPixelRatio` 0.01 for 2D canvas and 0.02 for WebGL [S36].
- Headless Chromium needs a GL backend for WebGL; which flag works depends on the runner (Unverified). Prefer a GPU-capable or containerised runner [S36].
- Unity WebGL PlayerPrefs live in IndexedDB with a 1 MB cap [S37]; see persistence.md for clean-slate handling.

## 10. Anything else, or no driver at all

- If the engine is not listed, find the equivalents of the six capabilities in section 1 from the project's README and scripts; OS-level screenshots of a windowed build are a valid capture method.
- If nothing can run (no Editor, no driver, no build, a cloud container without the engine), switch to the static code-trace fallback in SKILL.md. Say so in the first line of the report and cap every finding's evidence level at "Verified in code". A static pass that claims to have seen a screen damages trust in every later report.

## 11. Unity: playtest kit pitfalls (field-tested)

Each of these cost a real kit hours; check them before trusting a run, and before calling what a capture shows a bug.

| Symptom | Cause | Fix |
|---|---|---|
| No player model, flat grey ground, missing props or sounds, Addressables "Key exists as Type=DefaultAsset" | The checkout holds Git LFS pointer files, not the assets (worktrees made with LFS smudging off) | `git lfs ls-files` lines with ` - ` are pointers; `git lfs checkout` fills them from the local store. AOS does this in its own worktrees and names any it could not fill |
| The capture shows a half-loaded scene | Captured before the game finished streaming | Wait for the game's own ready signals, then for consecutive low-resolution frames to settle; time out at about 3 min and report the signal that never came |
| A "not ready" count that only grows | A running total used as a ready signal | Use signals that go from false to true (world spawned, loads pending = 0, player renderer enabled) |
| Every capture point waits out its full timeout | No fail-fast | After the first timeout, skip the rest as "skipped: game never became ready" |
| Blurry HUD text | Batch runs default to a 640x480 screen | Render at the target size (for example 1920x1080) into a RenderTexture |
| Second run fails to host, or two runs share one game | Networked games use one default port (for example 7777) | Pick a free port per run before New Game, and log it |
| CS0012 on journeys deriving `InputTestFixture` | Journeys in Assembly-CSharp cannot reference `Unity.InputSystem.TestFramework` (autoReferenced false) | Keep the fixture in a small test asmdef and have journeys hold an instance instead of deriving from it; the manifest needs `"testables": ["com.unity.inputsystem"]` |
| Kit compiles in `dotnet test`, fails in Unity | A plain .NET build of the scripts ignores asmdef boundaries, Unity-only types and `internal` across assemblies | Prove compilation in Unity (`-batchmode -quit`) before running journeys; under AOS, a Unity compile batch check does this |
| A capture method does nothing | The runner added `-quit`, so Unity exited when the method returned, before Play Mode | Run without `-quit` and have the method call `EditorApplication.Exit` when done (AOS: `--no-quit`) |
