# Sources for the unity-engineer skill

What this is: the numbered source list every version, date, threshold, API signature and quote in this skill traces to.
When to read it: when you need to cite a fact, judge how far to trust it, or re-verify it (the "Re-verify via" notes say where).
Evidence quality: research date 2026-09-30. Fetched = page or raw file retrieved and read. Via search = only a search-engine snippet was seen (docs.unity3d.com, unity.com and discussions.unity.com were unreachable during research). Unverified = no source reachable; general knowledge that must be checked before it is stated as fact.

## Contents
- Release stream and support policy: S1–S20
- Licensing: S21–S25
- Packages: S26–S52
- Unity AI and MCP: S53–S56
- Command line and CI: S57–S67
- Platform requirements: S68–S74
- Mobile performance practice: S75–S76
- Project hygiene: S77–S80
- Editor scripting and runtime APIs: S81–S85
- Unverified general knowledge: S86–S89
- Counts by label

A note on dates from GitHub: the research tool mislabelled the year on some GitHub "releases" pages (it reported clearly-2026 releases as 2024). Dates from raw CHANGELOG.md files and from UnityCsReference commit listings are reliable; dates from releases pages are flagged below.

## Release stream and support policy

| # | Source | Supports | Date | Label |
|---|---|---|---|---|
| S1 | UnityCsReference commit listings per branch: https://github.com/Unity-Technologies/UnityCsReference/commits/6000.0 (and /6000.1 … /6000.7); raw probe of a `7000.0` branch | Exact f1 and patch dates for every 6000.x line; 6000.7 alphas/betas; no 7000.0 branch (HTTP 404) | read 2026-09-30 | Fetched |
| S2 | Business Wire, "Unity 6 Will Release Globally October 17, 2024": https://www.businesswire.com/news/home/20240919183808/en/Unity-6-Will-Release-Globally-October-17-2024-Unity-Announces-at-Annual-Unite-Developer-Conference | Unity 6.0 global release date | 2024-09-19 | Via search |
| S3 | Unity 6 support page: https://unity.com/releases/unity-6/support | "LTS releases are published once a year and are supported for two years"; 6.0 two-year LTS from 2024-10-17 plus an extra year for Enterprise/Industry | seen 2026-09-30 | Via search |
| S4 | Unity blog, "Unity 6.3 LTS is now available": https://unity.com/blog/unity-6-3-lts-is-now-available | 6.3 LTS public release 2025-12-04, supported until December 2027 | 2025-12 | Via search |
| S5 | CG Channel on 6.3 LTS: https://www.cgchannel.com/2025/12/unity-6-3-lts-is-out-see-5-key-features-for-cg-artists/ | Corroborates 6.3 LTS release | 2025-12 | Via search |
| S6 | "Unity 6.4 is now available": https://discussions.unity.com/t/unity-6-4-is-now-available/1713245 | Supported-release definition ("same level of support as an LTS … until the next release is published"); 6.4 features (ECS core packages, built-in Project Auditor, URP 2D C# passes, `SpriteAtlasManager.CreateSpriteAtlas`, Graph Toolkit module, Adaptive Performance Basic provider) | 2026-03 | Via search |
| S7 | "Unity 6.5 is now available": https://discussions.unity.com/t/unity-6-5-is-now-available/1723176 | 6.5 announced as a Supported release on 2026-06-15 | 2026-06 | Via search |
| S8 | Oceanview Games on dev.to: https://dev.to/oceanviewgames/unity-65-is-here-should-your-studio-upgrade-1hef | Claims 6.7 is the next LTS (late 2026) and Unity 7 arrives Q1 2027 with a December 2026 beta. Single third-party source | 2026-06 | Via search |
| S9 | Digital Production, Unity 2026 roadmap: https://digitalproduction.com/2025/11/26/unitys-2026-roadmap-coreclr-verified-packages-fewer-surprises/ | Roadmap themes: CoreCLR, verified packages, "stability before novelty" | 2025-11-26 | Via search |
| S10 | "New in Unity 6.0": https://docs.unity3d.com/6000.3/Documentation/Manual/WhatsNewUnity6.html | Build Profiles introduced in 6.0; `Awaitable`; UI Toolkit runtime changes | seen 2026-09-30 | Via search |
| S11 | Unity blog, Unity 6 UI Toolkit updates: https://unity.com/blog/unity-6-ui-toolkit-updates | Runtime data binding, TabView, ToggleButtonGroup, icon buttons | 2024 | Via search |
| S12 | Cysharp/UniTask discussion #627: https://github.com/Cysharp/UniTask/discussions/627 | `Awaitable` described as roughly a subset of UniTask | n/a | Via search |
| S13 | Metabula Games, mobile 3D optimisation in Unity 6: https://metabulagames.com/en/blog/mobile-3d-game-optimization-in-unity-6-in-2026-dots-gpu-resident-drawer-and-new/ | GPU Resident Drawer "can cut rendering CPU cost by up to 50% on object-dense scenes"; ASTC block-size guidance. Third-party claims | 2026 | Via search |
| S14 | Unity 6.1 blog: https://unity.com/blog/unity-6-1-is-now-available | 6.1 release, April 2025 | 2025-04 | Via search |
| S15 | Profiler settings in Build Profiles: https://docs.unity3d.com/6000.3/Documentation/Manual/profiler-build-settings-reference.html | Development Build, Deep Profiling Support, Autoconnect Profiler live in the Build Profiles window | seen 2026-09-30 | Via search |
| S16 | "Profile a Web build": https://docs.unity3d.com/6000.3/Documentation/Manual/web-profile.html | Web profiling via Build Profiles (Web, Development Build, Autoconnect Profiler) | seen 2026-09-30 | Via search |
| S17 | Deep profiling: https://docs.unity3d.com/6000.0/Documentation/Manual/profiler-deep-profiling.html | Deep Profiling instruments every script method and is heavy; Autoconnect bakes the Editor IP into the player | seen 2026-09-30 | Via search |
| S18 | CG Channel, Unity AI in 6.2: https://www.cgchannel.com/2025/08/unity-rolls-out-unity-ai-in-unity-6-2/ | Unity AI (Assistant, Generators, Inference Engine) introduced in 6.2, superseding Muse and Sentis | 2025-08 | Via search |
| S19 | "New in Unity 6.2": https://docs.unity3d.com/6000.2/Documentation/Manual/WhatsNewUnity62.html | 6.2 feature list | seen 2026-09-30 | Via search |
| S20 | CG Channel, Unity 6.4 and Unity Studio: https://www.cgchannel.com/2026/03/unity-releases-unity-6-4-and-unity-studio/ | Corroborates 6.4 features and the Unity Studio launch | 2026-03 | Via search |

Re-verify via: S1 (open the branch commit list for the line you care about; the newest `6000.x.yf1` commit is the latest patch). Unity's own release pages if reachable.

## Licensing

| # | Source | Supports | Date | Label |
|---|---|---|---|---|
| S21 | Unity blog, "Unity is Canceling the Runtime Fee": https://unity.com/blog/unity-is-canceling-the-runtime-fee | Runtime Fee cancelled; Personal ceiling raised from $100,000 to $200,000; splash screen optional for Personal on Unity 6 | 2024-09 | Via search |
| S22 | Unity blog, terms update: https://unity.com/blog/terms-update-runtime-fee-cancellation | Terms after the cancellation | 2024-09 | Via search |
| S23 | CG Channel: https://www.cgchannel.com/2024/09/unity-scraps-controversial-runtime-fee-but-raises-prices/ | Pro +8% to $2,200/seat/year from 2025-01-01; Enterprise +25% | 2024-09 | Via search |
| S24 | Digital Trends: https://www.digitaltrends.com/gaming/unity-runtime-fee-cancellation-price-changes/ | Corroborates pricing changes | 2024-09 | Via search |
| S25 | Unity pricing updates: https://unity.com/products/pricing-updates | Pro band $200,001–$24,999,999 from 2025-01-01 | seen 2026-09-30 | Via search |

Gap: no reachable source on whether thresholds or prices changed again in 2026. Re-verify via: https://unity.com/products/pricing-updates and https://unity.com/pricing.

## Packages

S26–S46 are the needle-mirror GitHub mirrors of Unity's package registry: raw `package.json` and `CHANGELOG.md` at `https://github.com/needle-mirror/<package-id>`. They are reliable for published registry versions and exclude Editor-built-in packages (uGUI 2.0, UI Toolkit, the Device Simulator window). All Fetched 2026-09-30.

| # | Package id | Supports |
|---|---|---|
| S26 | com.unity.inputsystem | 1.20.0 (2026-07-21), 1.19.0 (2026-02-24), 1.18.0 (2026-01-14); `unity` 6000.0; fast-enter-playmode device-loss fix |
| S27 | com.unity.addressables | 4.1.0 (2026-08-26, Content Directory archive mode None/Uncompressed/LZ4); 4.0.0 (2026-07-17, `unity` 6000.0); 3.0.0 (2026-04-15); 2.11.1 (2026-04-23) |
| S28 | com.unity.localization | 1.5.13 (2026-09-02), 1.5.12 (2026-06-15); min 2019.4 |
| S29 | com.unity.test-framework | 1.4.6 (2025-02-03), 1.4.5 (2024-07-02); no 1.5/1.6 tags; 2.0.1-pre.18 and 2.0.1-exp.2 pre-release only |
| S30 | com.unity.test-framework `Documentation~/reference-command-line.md`: https://github.com/needle-mirror/com.unity.test-framework/blob/master/Documentation~/reference-command-line.md | Every UTF CLI argument and the exact quotes on NUnit XML and exit codes |
| S31 | com.unity.memoryprofiler | 1.1.12 stable (2026-03-10); 1.2.0-pre.1 (2026-08-27, "Roots & Impact" view); min 2022.3 |
| S32 | com.unity.purchasing | 5.4.3 (2026-09-03); 5.0.0 first released 2025-08-07; last 4.x 4.12.1 (2024-07-11); min 2022.3 |
| S33 | com.unity.services.authentication | 3.8.0 (2026-09-14, `IAuthenticationService.State`); min 2022.3 |
| S34 | com.unity.services.cloudsave | 3.4.1 (2026-06-10, min Editor 2022.3) |
| S35 | com.unity.remote-config-runtime | 4.0.4; min 2021.3 (`com.unity.remote-config` has no mirror) |
| S36 | com.unity.services.core | 1.18.0; min 2022.3 |
| S37 | com.unity.performance.profile-analyzer | 1.4.0 (2026-06-01, per-marker/per-frame GC allocation panels); min 2021.3 |
| S38 | com.unity.project-auditor | 3.1.1 (2026-09-22); min 6000.0 |
| S39 | com.unity.mobile.notifications | 2.5.0 (2026-09-21): "Unity 6.0 or later is required"; "[iOS] Package is now compatible with the Swift Xcode project" |
| S40 | com.unity.ai.inference | 2.6.1 (2026-04-02); min 6000.0; display name still "Sentis" |
| S41 | com.unity.device-simulator.devices | 1.0.1 (extra device definitions; 1.0.0 dated 2022-02-07) |
| S42 | com.unity.textmeshpro | Newest standalone tags 4.0.0-pre.2 (2021-11-20) and 3.2.0-pre.12 |
| S43 | com.unity.ugui (tags page) | Only 1.0.x tags, no 2.0.0 tag (consistent with uGUI 2.0 being Editor-built-in) |
| S44 | Unity-Technologies/Graphics `Packages/com.unity.render-pipelines.universal/package.json` on master: https://github.com/Unity-Technologies/Graphics | URP 17.6.0 on master |
| S45 | com.unity.ai.assistant CHANGELOG | 1.0.0-pre.12 (2025-08-12), `unity` 6000.2, `unityRelease` 0b4 |
| S46 | com.unity.ai.generators CHANGELOG | 1.7.0-pre.1 (2026-02-23); 1.6.0-pre.2 "Re-enabled Unity 6.0 support"; `unity` 6000.0, `unityRelease` 60f1 |

| # | Source | Supports | Date | Label |
|---|---|---|---|---|
| S47 | UTF 2.0 changelog and what's new: https://docs.unity3d.com/Packages/com.unity.test-framework@2.0/changelog/CHANGELOG.html, https://docs.unity3d.com/Packages/com.unity.test-framework@2.0/manual/whats-new.html | `RequiresPlayModeAttribute`; UTF 1.x needs Edit Mode and Play Mode tests in separate assemblies | seen 2026-09-30 | Via search |
| S48 | IAP 5.0 changelog and announcement: https://docs.unity3d.com/Packages/com.unity.purchasing@5.0/changelog/CHANGELOG.html, https://discussions.unity.com/t/unity-iap-package-5-0-0-is-now-available/632966 | IAP 5 "major overhaul": `UnityEngine.Purchasing` → `Unity.Purchasing` assemblies, `StoreController.PurchaseProduct(string)`, Catalog lost Apple/Google config and export, compat callbacks for `IAPListener`/`CodelessIAPButton` | 2025-08 | Via search |
| S49 | com.unity.webrtc README: https://github.com/Unity-Technologies/com.unity.webrtc | Verbatim "com.unity.webrtc is deprecated."; points to Unity Render Streaming; repo not archived | read 2026-09-30 | Fetched |
| S50 | com.unity.webrtc releases: https://github.com/Unity-Technologies/com.unity.webrtc/releases | 3.0.0-pre.8 latest package release (Dec 2024); native-lib prerelease M116-20250805; a 3.0.0 final targeted for Sept 2025 never shipped | years as reported by the tool | Fetched |
| S51 | Firebase Unity SDK v13.17.0 and releases list: https://github.com/firebase/firebase-unity-sdk/releases/tag/v13.17.0 | C++ SDK 13.13.0, Android BoM 34.19.0, Apple SDK 12.19.0, EDM4U 1.2.189; IL2CPP iOS `SIGABRT` fix in Analytics `LogEvent`; v13.14.0 addressed the Swift Xcode project type | tool said 2024-09-17; almost certainly 2026-09-17 (year inferred) | Fetched |
| S52 | Firebase Unity SDK README: https://github.com/firebase/firebase-unity-sdk/blob/main/README.md | Build-from-source needs "Unity, version 2022 LTS or newer"; per-platform zips; Apache 2.0 | read 2026-09-30 | Fetched |

Re-verify via: `https://raw.githubusercontent.com/needle-mirror/<id>/master/CHANGELOG.md` (the top entry is the newest published version and date) and the project's own `Packages/packages-lock.json`.

## Unity AI and MCP

| # | Source | Supports | Date | Label |
|---|---|---|---|---|
| S53 | Unity AI menu docs https://docs.unity3d.com/6000.2/Documentation/Manual/ai-menu-access.html; 80.lv https://80.lv/articles/unity-goes-all-in-on-generative-ai-introducing-a-bunch-of-ai-features-in-6-2-update; "Unity AI's Open Beta Now Live for Unity 6" https://discussions.unity.com/t/unity-ai-s-open-beta-now-live-for-unity-6/1718560 | Assistant (replaces Muse Chat; "ask questions, generate code, batch rename assets, or place objects in a scene"), Generators (sprite, texture, sound, animation, material), Inference Engine | 2025-08 onward | Via search |
| S54 | Digital Production on Unity 6.2 AI terms: https://digitalproduction.com/2025/08/22/unity-6-2-welcomes-ai-but-pace-caution-user-liability-on-copyright/ | Reported: copyright liability for generated output sits with the user | 2025-08-22 | Via search |
| S55 | CoplayDev "MCP for Unity" README and raw `MCPForUnity/package.json`: https://github.com/CoplayDev/unity-mcp | `com.coplaydev.unity-mcp` 10.2.0 on main (v10.0.0 badge dated 2026-06-30); Unity 2021.3 → 6.x; Python 3.10+ via `uv`; git-URL and OpenUPM install; "Configure All Detected Clients"; 47 tool entrypoints; MIT; "not affiliated with Unity Technologies" | read 2026-09-30 | Fetched |
| S56 | Other community MCP servers: https://github.com/kitwright/unity-mcp, https://github.com/codergamester/mcp-unity, https://github.com/IvanMurzak/Unity-MCP, https://github.com/akiojin/unity-mcp-server, https://openupm.com/packages/com.coplaydev.unity-mcp/ | Alternatives exist; kitwright claims 274 tools; akiojin's server deprecated for akiojin/unity-cli; no official Unity MCP server found | seen 2026-09-30 | Via search |

Gap: Unity AI pricing (points/credits) and whether Unity shipped a first-party MCP server in 2026 were not found; absence is not proof.

## Command line and CI

| # | Source | Supports | Date | Label |
|---|---|---|---|---|
| S57 | "Build a player from the command line" (6000.4) https://docs.unity3d.com/6000.4/Documentation/Manual/build-command-line.html; custom build script https://docs.unity3d.com/6/Documentation/Manual/build-script-build.html | `-activeBuildProfile "<path>.asset"`, `-build`; the example command; "always specify the build profile or build target directly on the command line when running any custom script that triggers a build" | seen 2026-09-30 | Via search |
| S58 | "Using -activeBuildProfile exits batchmode run if the build profile is already set": https://discussions.unity.com/t/using-activebuildprofile-exits-batchmode-run-if-the-build-profile-is-already-set/1666758 | User-reported early exit | 2025 | Via search (user report) |
| S59 | "IN-154969 Platform defines not set when using -activeBuildProfile in batch mode": https://discussions.unity.com/t/in-154969-platform-defines-not-set-when-using-activebuildprofile-in-batch-mode/1737429 | User-reported missing scripting defines | 2026 | Via search (user report) |
| S60 | `BuildProfile.SetActiveBuildProfile` ScriptReference: https://docs.unity3d.com/6000.0/Documentation/ScriptReference/Build.Profile.BuildProfile.SetActiveBuildProfile.html | The API exists | seen 2026-09-30 | Via search |
| S61 | UnityCsReference `Editor/Mono/BuildProfile/BuildProfile.cs`: https://github.com/Unity-Technologies/UnityCsReference/blob/master/Editor/Mono/BuildProfile/BuildProfile.cs | `public static event Action<BuildProfile, BuildProfile> activeProfileChanged` | read 2026-09-30 | Fetched |
| S62 | UnityCsReference `Editor/Mono/EditorApplication.bindings.cs`: https://github.com/Unity-Technologies/UnityCsReference/blob/master/Editor/Mono/EditorApplication.bindings.cs | `EnterPlaymode()`, `ExitPlaymode()`, `isPlaying`, `isPlayingOrWillChangePlaymode` | read 2026-09-30 | Fetched |
| S63 | game-ci/unity-builder `action.yml` (main): https://github.com/game-ci/unity-builder/blob/main/action.yml | All inputs and outputs quoted in cli-and-ci.md | read 2026-09-30 | Fetched |
| S64 | game-ci/unity-test-runner `action.yml`: https://github.com/game-ci/unity-test-runner/blob/main/action.yml | All inputs and outputs quoted in cli-and-ci.md | read 2026-09-30 | Fetched |
| S65 | game-ci/unity-builder releases: https://github.com/game-ci/unity-builder/releases | v6.0.0 "Thin wrapper around game-ci/cli"; v5.0.1/v4.8.2 add `dockerShmSize` for Unity 6.6+ shared-memory failures; v5.0.0 Node.js 24 | tool reported 2024; must be 2026 (year flagged) | Fetched |
| S66 | game-ci/cli: https://github.com/game-ci/cli | Standalone plugin-based binary (Linux/macOS/Windows), Unity/Unreal/Godot; examples pin `v0.1.0` | read 2026-09-30 | Fetched |
| S67 | GameCI issues #674 and #737: https://github.com/game-ci/unity-builder/issues/674, https://github.com/game-ci/unity-builder/issues/737 | `-activeBuildProfile` support was tracked before `buildProfile` input landed | n/a | Via search |

## Platform requirements

| # | Source | Supports | Date | Label |
|---|---|---|---|---|
| S68 | Google Play target API requirements: https://developer.android.com/google/play/requirements/target-sdk | From 2026-08-31 new apps and updates target API 36; Wear OS/Automotive 35+; TV/XR 34+; existing apps API 35+ to stay visible to new users on newer devices; extension to 2026-11-01 | read 2026-09-30 | Fetched |
| S69 | Android 16 KB page sizes: https://developer.android.com/guide/practices/page-sizes | 2027-02-01 update cutoff for apps targeting API 35+; AGP/NDK alignment facts; linker flags; verification commands | read 2026-09-30 | Fetched |
| S70 | Android Developers Blog, May 2025: https://android-developers.googleblog.com/2025/05/prepare-play-apps-for-devices-with-16kb-page-size.html | Earlier-reported 2025-11-01 date for new apps and updates targeting Android 15+ (conflicts with S69 for updates) | 2025-05 | Via search |
| S71 | UnityCsReference `Editor/Mono/AndroidSdkVersions.cs`: https://github.com/Unity-Technologies/UnityCsReference/blob/master/Editor/Mono/AndroidSdkVersions.cs | `AndroidApiLevelAuto = 0` and explicit API-level enum values | read 2026-09-30 | Fetched |
| S72 | Apple, Upcoming requirements: https://developer.apple.com/news/upcoming-requirements/ | Xcode 26 / SDK 26 from 2026-04-28; iOS 13+ target from 2026-09-09; privacy required-reason APIs since 2024-05-01; SHA-1 receipt intermediate expired 2025-01-24; age-rating answers due 2026-01-31 | read 2026-09-30 | Fetched |
| S73 | Expo blog https://expo.dev/blog/app-store-connect-minimum-sdk-26; Medium checklist https://medium.com/@saianbusekar/xcode-26-becomes-mandatory-in-april-2026-requirements-submission-checklist-43a9a853105e | Xcode 26 needs macOS Sequoia 15.6 or later | 2026 | Via search |
| S74 | UnityCsReference `Editor/Mono/PlayerSettingsIOS.bindings.cs`: https://github.com/Unity-Technologies/UnityCsReference/blob/master/Editor/Mono/PlayerSettingsIOS.bindings.cs | `PlayerSettings.iOS.targetOSVersionString` (enum `targetOSVersion` obsolete) | read 2026-09-30 | Fetched |

Re-verify via: S68 and S72 directly (both fetchable); they change every year.

## Mobile performance practice

| # | Source | Supports | Date | Label |
|---|---|---|---|---|
| S75 | GuardianOfGods/unity-mobile-optimization: https://github.com/GuardianOfGods/unity-mobile-optimization | "For almost every mobile device today, format should be RGBA Compressed ASTC"; ETC2 fallback; Read/Write off; power-of-two; no mipmaps on 2D sprites; atlases; avoid string concatenation; incremental GC; recyclable scroll views; stay on LTS. Community guide | read 2026-09-30 | Fetched |
| S76 | Unity blog mobile optimisation https://unity.com/blog/games/optimize-your-mobile-game-performance-expert-tips-on-graphics-and-assets; dev.to checklist https://dev.to/oceanviewgames/mobile-game-optimization-a-unity-developers-checklist-dnk; Wayline https://www.wayline.io/blog/unity-mobile-game-optimization-checklist | Canvas grouping and atlases avoid rebuilds; "zero allocations per frame in your core game loop"; GC Alloc module finds boxing/LINQ/lambda allocations | 2024–2026 | Via search |

## Project hygiene

| # | Source | Supports | Date | Label |
|---|---|---|---|---|
| S77 | github/gitignore `Unity.gitignore`: https://github.com/github/gitignore/blob/main/Unity.gitignore | The full ignore list reproduced in project-hygiene.md | read 2026-09-30 | Fetched |
| S78 | Smart merge (6000.3) https://docs.unity3d.com/6000.3/Documentation/Manual/SmartMerge.html; "Configuring UnityYAMLMerge for git: the correct instructions" https://discussions.unity.com/t/configuring-unityyamlmerge-for-git-the-correct-instructions/1661546 | UnityYAMLMerge semantics, git config, `.gitattributes` mapping, Off/Premerge/Ask modes | seen 2026-09-30 | Via search |
| S79 | Domain Reloading manual (mirror): https://docs.unity.cn/Manual/DomainReloading.html | "resets all static fields and registered handlers each time you enter Play Mode"; enabled by default | seen 2026-09-30 | Via search |
| S80 | UnityCsReference `Editor/Mono/EditorSettings.bindings.cs`: https://github.com/Unity-Technologies/UnityCsReference/blob/master/Editor/Mono/EditorSettings.bindings.cs | `enterPlayModeOptionsEnabled`, `enterPlayModeOptions`, flag values | read 2026-09-30 | Fetched |

## Editor scripting and runtime APIs

| # | Source | Supports | Date | Label |
|---|---|---|---|---|
| S81 | UnityCsReference `Editor/Mono/MenuItem.cs`: https://github.com/Unity-Technologies/UnityCsReference/blob/master/Editor/Mono/MenuItem.cs | Constructors; default priority 1000 | read 2026-09-30 | Fetched |
| S82 | UnityCsReference `Editor/Mono/ScriptableSingleton.cs`: https://github.com/Unity-Technologies/UnityCsReference/blob/master/Editor/Mono/ScriptableSingleton.cs | `ScriptableSingleton<T>`, `FilePathAttribute`, `Location`, the "Saving has no effect" log | read 2026-09-30 | Fetched |
| S83 | UnityCsReference `Editor/Mono/PlayModeView/PlayModeWindow.cs`: https://github.com/Unity-Technologies/UnityCsReference/blob/master/Editor/Mono/PlayModeView/PlayModeWindow.cs | `PlayModeWindow` static API | read 2026-09-30 | Fetched |
| S84 | Unity 2022.2.0b6 release notes: https://unity.com/releases/editor/beta/2022.2.0b6 | "An API to access PlayMode Views (GameView and Simulator) was added"; old `Screen.SetResolution` overloads deprecated for the `RefreshRate` one | 2022 | Via search |
| S85 | UnityCsReference `Runtime/Export/Scripting/Awaitable.*.cs`: https://github.com/Unity-Technologies/UnityCsReference/tree/master/Runtime/Export/Scripting | The `Awaitable` surface listed in editor-scripting.md; pooling; cancellation wiring | read 2026-09-30 | Fetched |

## Unverified general knowledge

No source was reachable for these. The skill states them as "standard practice (Unverified)" or "commonly reported"; check the Unity manual before asserting them in a deliverable.

| # | Topic | Claim |
|---|---|---|
| S86 | Project structure | Asset Serialization Force Text and Visible Meta Files; Git LFS for binaries; `Editor/` folders compile into Editor-only assemblies; `#if UNITY_EDITOR` guards; asmdef `includePlatforms: ["Editor"]` and `noEngineReferences`; `[SerializeField] private` over public fields; `[FormerlySerializedAs]` on renames; ScriptableObjects for shared config |
| S87 | Built-in packages | TMP merged into `com.unity.ugui` 2.0 in Unity 6; the Device Simulator window built into the Editor since 2021.1; URP 17.x ↔ Unity 6.x minor mapping |
| S88 | CLI and CI | `-logFile -` writing the log to stdout; flags `-buildTarget`, `-username/-password/-serial`, `-accept-apiupdate`, `-disable-assembly-updater`; GameCI secret names `UNITY_LICENSE`, `UNITY_EMAIL`, `UNITY_PASSWORD`, `UNITY_SERIAL` |
| S89 | APIs and platform | `EditorWindow.GetWindow<T>()`/`CreateGUI`/`rootVisualElement`; `ScreenCapture.CaptureScreenshot(string, int)` and `CaptureScreenshotAsTexture`; `EditorApplication.playModeStateChanged`; `MonoBehaviour.destroyCancellationToken`; the `bool` parameter of `ScriptableSingleton.Save`; Frame Debugger window; static reset via `[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]`; IL2CPP with managed code stripping for mobile release builds; Unity 6 minimum Android API level; bundled Gradle/AGP per Unity patch; opening a project in an older Editor line being unsupported for serialized assets |

## Counts by label
- Fetched: 45 (S1, S26–S46, S49–S52, S55, S61–S66, S68, S69, S71, S72, S74, S75, S77, S80–S83, S85)
- Via search: 40 (S2–S25, S47, S48, S53, S54, S56–S60, S67, S70, S73, S76, S78, S79, S84)
- Unverified: 4 grouped entries (S86–S89)
