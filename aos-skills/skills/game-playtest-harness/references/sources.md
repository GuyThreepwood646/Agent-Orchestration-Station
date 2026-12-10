# Sources
What this is: the numbered source list behind every tool name, flag, version, path and number in this skill.
When to read it: when you need to check a claim, judge how much to trust it, or cite it in a report.
Evidence quality: research gathered 2026-09-30. Fetched = primary page or source file read directly; Via search = only a search-engine summary was available (many vendor doc sites were unreachable); Unverified = plausible, no source found. "Community document" marks a fetched file that is someone's guide rather than official docs.

## Unity MCP servers

| # | Source | Supports | Date | Evidence |
|---|---|---|---|---|
| S1 | CoplayDev "MCP for Unity" README, https://raw.githubusercontent.com/CoplayDev/unity-mcp/main/README.md | v10.0.0, Unity 2021.3 LTS to 6.x, Python 3.10+ via uv, MIT, 47 tool entrypoints, install by git URL, "Configure All Detected Clients" | release 2026-06-30 | Fetched |
| S2 | CoplayDev tool sources, https://github.com/CoplayDev/unity-mcp/tree/main/Server/src/services/tools (incl. manage_editor.py) | tool names; `manage_editor` play/pause/stop; no screenshot in manage_editor | 2026 | Fetched |
| S3 | CoplayDev manage_scene reference, https://raw.githubusercontent.com/CoplayDev/unity-mcp/main/website/docs/reference/tools/core/manage_scene.md | load (additive), get_hierarchy paging, get_build_settings, validate; path relative to Assets/ or build_index | 2026 | Fetched |
| S4 | CoplayDev manage_camera reference, https://github.com/CoplayDev/unity-mcp/blob/main/website/docs/reference/tools/core/manage_camera.md | screenshot: no camera = ScreenCapture incl. Screen Space-Overlay UI; camera = excludes overlay; include_image, batch surround/orbit, scene_view, super size | 2026 | Fetched |
| S5 | CoplayDev ScreenshotUtility.cs, ManageUI.cs, ManageScene.cs, https://github.com/CoplayDev/unity-mcp/tree/main/MCPForUnity | ScreenCapture paths relative to project root (e.g. `Captures/`); WaitForEndOfFrame capture in play mode; camera fallback before 2022.1 | 2026 | Fetched |
| S6 | CoplayDev execute_code.py, https://raw.githubusercontent.com/CoplayDev/unity-mcp/main/Server/src/services/tools/execute_code.py | arbitrary C# in the Editor; Roslyn/CodeDom; safety checks "not a full sandbox"; no documented timeout | 2026 | Fetched |
| S7 | CoplayDev run_tests.py, https://raw.githubusercontent.com/CoplayDev/unity-mcp/main/Server/src/services/tools/run_tests.py | async job_id + get_test_job; EditMode/PlayMode; filters; init_timeout default 15000, 120000 recommended for PlayMode; clear_stuck after domain reload | 2026 | Fetched |
| S8 | IvanMurzak "AI Game Developer — Unity MCP" README, https://raw.githubusercontent.com/IvanMurzak/Unity-MCP/main/README.md | 70+ tools incl. editor-application-set-state, script-execute, screenshot-game-view, console-get-logs, tests-run; Editor and Runtime; project path cannot contain spaces | 2026 | Fetched |
| S9 | Unity blog "Unity AI MCP: how to get started", https://unity.com/blog/unity-ai-mcp-how-to-get-started ; https://unity.com/blog/mcp-servers-game-development | official MCP server inside com.unity.ai.assistant; Unity 6 (6000.0)+; Unity AI open beta 2026-05-04; exposes hierarchy, components, build settings, console | 2026 | Via search |
| S10 | Unity AI Assistant docs, https://docs.unity3d.com/Packages/com.unity.ai.assistant@2.20/manual/integration/unity-mcp-get-started.html and @2.18 unity-mcp-reference | settings page Edit > Project Settings > AI > Unity MCP Server; tools such as Unity.ManageScene. A single summary says the MCP server is deprecated in favour of a "Unity CLI": treat that part as Unverified | 2026 | Via search (deprecation: Unverified) |
| S11 | Other Unity MCP servers: FunplayAI, AnkleBreaker-Studio, mitchchristow; akiojin/unity-mcp-server (deprecated in favour of akiojin/unity-cli); CoderGamester/mcp-unity | existence and advertised scope only | 2026 | Via search |

## Unity Editor, tests, sizes, input

| # | Source | Supports | Date | Evidence |
|---|---|---|---|---|
| S12 | Unity Test Framework command-line reference (package docs mirror), https://raw.githubusercontent.com/needle-mirror/com.unity.test-framework/master/Documentation~/reference-command-line.md | `-runTests`, `-testPlatform`, `-testResults` (NUnit XML), `-testFilter`, `-testCategory`, `-assemblyNames`, `-runSynchronously` (EditMode only), `-randomOrderSeed`, `-playerHeartbeatTimeout` (default 10 min), `-retry`, `-repeat`, `-forgetProjectPath` | mirror of 1.4.x | Fetched |
| S13 | UTF CHANGELOG (mirror), https://raw.githubusercontent.com/needle-mirror/com.unity.test-framework/master/CHANGELOG.md | 1.4.6 dated 2025-02-03 is the latest on that branch | 2025 | Fetched |
| S14 | UTF 2.0 changelog, https://docs.unity3d.com/Packages/com.unity.test-framework@2.0/changelog/CHANGELOG.html | batchmode prints a settings summary; better exit logging | 2026 | Via search |
| S15 | Unity Manual, Editor command line arguments (2022.3), https://docs.unity3d.com/2022.3/Documentation/Manual/EditorCommandLineArguments.html | `-batchmode`, `-nographics` (no graphics device), `-executeMethod` | — | Via search |
| S16 | "Unity headless", https://partiallydisassembled.net/posts/unity-headless.html | no graphics device headless: framebuffer or texture read-back does not work | — | Via search |
| S17 | Unity Discussions, "unable to run PlayMode tests via command line more than once", https://discussions.unity.com/t/test-framework-unable-to-run-playmode-tests-via-command-line-more-than-once/890077 | PlayMode CLI runs can be flaky | — | Via search (user report) |
| S18 | Device Simulator docs (older standalone package mirror), https://raw.githubusercontent.com/needle-mirror/com.unity.device-simulator/master/Documentation~/index.md and DeviceSimulatorView.md | simulates Screen/SystemInfo, safe area, orientation, resolution; clicks become touches; not an accurate picture of performance; no platform #defines, no gyroscope, single touch; Safe Area toggle | older package | Fetched (index); Via search (view page) |
| S19 | Screen.safeArea, https://docs.unity3d.com/ScriptReference/Screen-safeArea.html ; What's new in Unity 6.6 | read-only pixel Rect, bottom-left origin (invert for UI Toolkit); Unity 6.6 adds a uGUI SafeArea component | 2026 | Via search |
| S20 | UnityCsReference PlayModeWindow.cs, https://github.com/Unity-Technologies/UnityCsReference/blob/master/Editor/Mono/PlayModeView/PlayModeWindow.cs ; Unity 2022.2.0b6 release notes | `PlayModeWindow.SetCustomRenderingResolution(uint,uint,string)`, `GetRenderingResolution`, `SetViewType(PlayModeViewTypes)`; API added in the 2022.2 cycle | — | Fetched (source); Via search (version) |
| S21 | UnityCsReference EditorApplication.bindings.cs and EditorSettings.bindings.cs | `EditorApplication.EnterPlaymode()/ExitPlaymode()/isPlaying`; `EditorSettings.enterPlayModeOptions` (DisableDomainReload, DisableSceneReload) | — | Fetched |
| S22 | Input System testing docs, https://raw.githubusercontent.com/Unity-Technologies/InputSystem/develop/Packages/com.unity.inputsystem/Documentation~/Testing.md and write-tests.md | `InputTestFixture`, `Press/Release/Set/Trigger`, generated input treated like real input | — | Fetched |
| S23 | GameCI unity-test-runner docs, https://raw.githubusercontent.com/game-ci/documentation/main/docs/03-github/03-test-runner.mdx | CI wrapper; testMode All/PlayMode/EditMode/Standalone; version auto-read from ProjectVersion.txt | — | Fetched (community document) |

## Godot, Unreal, web

| # | Source | Supports | Date | Evidence |
|---|---|---|---|---|
| S24 | Godot command-line tutorial (godot-docs source), https://raw.githubusercontent.com/godotengine/godot-docs/master/tutorials/editor/command_line_tutorial.rst | `--headless`, `--path`, `-s`, `--quit`, `--quit-after`, `--resolution`, `--position`, `--fixed-fps`, `--log-file`, `--print-fps`, `--export-release/debug`, scene as positional arg | 4.x | Fetched |
| S25 | GUT CLI source, https://raw.githubusercontent.com/bitwes/Gut/main/addons/gut/cli/gut_cli.gd | `-gdir`, `-gtest`, `-gselect`, `-gexit`, `-gjunit_xml_file`, `-gconfig` (.gutconfig.json) etc. | — | Fetched |
| S26 | GUT headless CI examples, https://saltares.com/run-automated-tests-for-your-godot-game-on-ci/ ; GUT issue #491 | `godot --headless -s res://addons/gut/gut_cmdln.gd -gdir=... -gexit`; a 9.0.1 headless failure | — | Via search |
| S27 | gdUnit4 README, https://raw.githubusercontent.com/godot-gdunit-labs/gdUnit4/master/README.md | v6.2.1 supports Godot 4.5 to 4.7.1; JUnit XML + HTML reports; gdunit4-action | 2026 | Fetched |
| S28 | gdUnit4 discussion #157, https://github.com/godot-gdunit-labs/gdUnit4/discussions/157 | headless needs `--headless --ignoreHeadlessMode`; headless off by default because of UI tests | — | Via search |
| S29 | Vollkorn-Games godot-mcp README, https://raw.githubusercontent.com/Vollkorn-Games/godot-mcp/main/README.md | run_project, run_interactive, send_input/key/mouse, send_key_sequence, game_screenshot, get_scene_tree, get_runtime_errors (4.5+), run_tests; MCP_READ_ONLY / MCP_EXCLUDE_TOOLS; GODOT_PATH | 2026 | Fetched |
| S30 | Other Godot MCPs: beckettlab, satelliteoflove, mkdevkit, mcanevet | existence and advertised scope only | 2026 | Via search |
| S31 | Epic forums, "Run automated testing from command line", https://forums.unrealengine.com/t/run-automated-testing-from-command-line/294995 | `-ExecCmds="Automation RunAll"`, `Automation Run <test>`, `Automation List` | — | Via search |
| S32 | Epic, Running Gauntlet tests, https://dev.epicgames.com/documentation/en-us/unreal-engine/running-gauntlet-tests-in-unreal-engine ; forum thread on functional tests via Gauntlet | `RunUAT RunUnreal`, `-test=UE.EditorAutomation / UE.TargetAutomation`, `-build`, `-platform`, `-device` | — | Via search |
| S33 | Daedalic ue4-test-automation README, https://github.com/DaedalicEntertainment/ue4-test-automation/blob/develop/README.md | a full Gauntlet invocation with JUnit report path (UE 4.23 to 4.27) | — | Fetched |
| S34 | Epic, Unreal MCP in Unreal Editor, https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor ; community flopperam, StraySpark, UE-MCP | an MCP server inside the Editor process over local HTTP | 2026 | Via search |
| S35 | "End-to-end testing for web games", https://barthpaleologue.github.io/Blog/posts/webgl-webgpu-playwright-setup/ ; createit.com headless WebGL post | WebGL is "just a canvas" to Playwright; wait for a custom ready flag before screenshots | — | Via search |
| S36 | testdino-hq playwright-skill canvas-and-webgl.md, https://raw.githubusercontent.com/testdino-hq/playwright-skill/main/core/canvas-and-webgl.md | click by canvas-relative position; wait on readiness not timeouts; setFixedTime, reducedMotion, route mocking; maxDiffPixelRatio about 0.01 (2D) and 0.02 (WebGL); GPU-capable or Docker-consistent runner | 2026 | Fetched (community document) |

## Persistence and accounts

| # | Source | Supports | Date | Evidence |
|---|---|---|---|---|
| S37 | Unity PlayerPrefs scripting reference, https://docs.unity3d.com/ScriptReference/PlayerPrefs.html | per-platform locations; WebGL IndexedDB up to 1 MB; unencrypted | — | Via search |
| S38 | Unity PlayerPrefs (6000.7) Windows Editor note, https://docs.unity.com/en-us/engine/6000.7/script-reference/unityengine/playerprefs | Editor play mode uses `HKCU\Software\Unity\UnityEditor\<Company>\<Product>` | 2026 | Via search |
| S39 | Application.persistentDataPath (6000.2), https://docs.unity3d.com/6000.2/Documentation/ScriptReference/Application-persistentDataPath.html | per-platform locations | — | Via search |
| S40 | Firebase Unity SDK readme and release notes, https://raw.githubusercontent.com/firebase/firebase-unity-sdk/main/docs/readme.md | 6.1.0 desktop Auth credentials persist; CurrentUser blocks until loaded; 9.2.0 Linux data-dir fix; desktop workflow covers Editor and standalone | — | Fetched |
| S41 | firebase-cpp-sdk secure storage sources: user_secure_windows_internal.cc, user_secure_darwin_internal.mm, user_secure_linux_internal.cc (https://github.com/firebase/firebase-cpp-sdk/tree/main/app/src/secure) | Windows Credential Manager target `<namespace>.firebase.<domain>/<app>[n]`; macOS Keychain; Linux libsecret with no fallback when no keyring | — | Fetched |
| S42 | firebase/quickstart-unity issue #928, https://github.com/firebase/quickstart-unity/issues/928 | two Editors on one Firebase project crash: shared LevelDB dir `%LOCALAPPDATA%\<project-id>.firebaseio.com`, "LOCK: file is in use by another process" | 2021-01-12 | Fetched |
| S43 | firebase/firebase-unity-sdk issue #1098, https://github.com/firebase/firebase-unity-sdk/issues/1098 | Auth persistence named from the auth URL; Auth Emulator URL colon breaks on Windows | — | Fetched |
| S44 | "Firebase behaviour in Unity", https://gametorrahod.com/firebase-behaviour-in-unity/ | macOS Database persistence under `~/Library/Application Support/<bundle id>` | — | Via search |
| S45 | Google Play Billing testing, https://developer.android.com/google/play/billing/test | license testers and manual sandbox scenarios (slow card approve/decline) | — | Fetched |

## Evidence and reporting practice

| # | Source | Supports | Date | Evidence |
|---|---|---|---|---|
| S46 | "AI for Games in the Foundation Model Era" survey, https://arxiv.org/pdf/2609.16679 | GUI-agent playtesters observe the rendered screen; PlaytestArena, Play2Code | 2026 | Via search |
| S47 | "Leveraging LLM Agents for Automated Video Game Testing", https://arxiv.org/pdf/2509.22170 | a screenshot-only agent can work across games without deep integration | 2025 | Via search |
| S48 | StraySpark, "AI-powered game QA and playtesting", https://www.strayspark.studio/blog/ai-game-qa-playtesting-agents-mcp | fix seeds for reproducibility; log the exact action sequence behind a failure | 2026 | Via search |
| S49 | Game bug-report practice: AndrewAltimit testing-qa.md, https://github.com/AndrewAltimit/Documentation/blob/main/github-pages/docs/gamedev/testing-qa.md ; kwg/sage-method playtester-handbook.md ; QATestLab fields | report fields (build, platform, minimal steps, expected vs actual, evidence, repro rate); repro rate as "X of Y attempts" | — | Fetched (community documents); QATestLab Via search |
| S50 | Severity vs priority: Marker.io, Bird Eats Bug (S1 Blocker to S5 Trivial) | severity is impact, priority is fix order; five-level scale | — | Via search |
| S51 | Session-based test management: Wikipedia "Session-based testing"; dialex/start-testing exploratory-tester.md | charter, time box, reviewable result, debrief; PROOF debrief | — | Via search; Fetched (community document) |

## Not sourced (authored from first principles or left open)
- The static code-trace fallback method: no external source discusses what an agent should do when nothing can run.
- Screenshot naming, capture cadence and the evidence-bundle layout: no source prescribes one; the conventions here are design choices.
- The coverage-matrix minimums in SKILL.md: house rules of this skill, not industry numbers.
- Unreal flags `-unattended`, `-nopause`, `-NullRHI`, and a headless-Chromium GL flag for WebGL: widely used, Unverified here.
- Godot `user://` per-OS paths and Unreal SaveGame locations: not researched; read the engine docs for the version in the profile.
