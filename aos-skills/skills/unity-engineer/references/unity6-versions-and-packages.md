# Unity 6 versions, packages, licensing, AI and MCP

What this is: the dated table of Unity 6 (6000.x) release lines and their support status, what each line changed, licensing, current first-party package versions and their Editor floors, deprecated packages, the Firebase Unity SDK, Unity AI, and community MCP servers.
When to read it: before recommending an Editor version or upgrade, judging whether a package in `Packages/manifest.json` is current, planning a package upgrade, or wiring an AI/MCP tool to the Editor.
Evidence quality: research date 2026-09-30. Versions and dates are Fetched from Unity's C# reference source and the registry mirror unless marked; support-policy and feature claims are Via search; see sources.md. These facts go stale in weeks: re-verify before you rely on them (section 8).

## Contents
1. Reading a Unity version string
2. Release lines, dates and status
3. Support policy and which line to pick
4. What changed per line (mobile and agent relevant)
5. Licensing
6. Package versions and Editor floors
7. Deprecated or restructured packages; Firebase Unity SDK
8. Unity AI and MCP servers
9. How to re-verify any row here

## 1. Reading a Unity version string

Unity 6 is the version stream `6000.<minor>.<patch><stage><n>`: "Unity 6.3" is `6000.3.x`, `f` marks a final release, `b` a beta, `a` an alpha [S1]. Read the exact Editor version from `ProjectSettings/ProjectVersion.txt` rather than assuming a minor from "Unity 6", because packages set floors on the minor and even on the patch (Generators requires `6000.0.60f1` [S46]; Assistant requires `6000.2.0b4` [S45]).

## 2. Release lines, dates and status

Dates are the f1 (first final) commit dates in Unity's C# reference repository [S1] unless noted.

| Line | Name | First final | Latest patch seen (date) | Status on 2026-09-30 |
|---|---|---|---|---|
| 6000.0 | Unity 6.0 LTS | Public release 2024-10-17 [S2] | 6000.0.84f1 (2026-09-16) [S1] | LTS; two years from 2024-10-17, plus one year for Enterprise/Industry [S3]. The two-year window ends around October 2026 (inference from S3). |
| 6000.1 | Unity 6.1 | 6000.1.0f1, 2025-04-23 | 6000.1.17f1 (2025-10-03) | Supported release; last patch about seven weeks after 6.2 shipped [S1][S6] |
| 6000.2 | Unity 6.2 | 6000.2.0f1, 2025-08-12 | 6000.2.15f1 (2025-12-03) | Supported release; last patch the day 6.3 shipped [S1] |
| 6000.3 | Unity 6.3 LTS | 6000.3.0f1, 2025-12-03 (public 2025-12-04 [S4]) | 6000.3.25f1 (2026-09-24) | LTS, supported until December 2027 [S4][S5] |
| 6000.4 | Unity 6.4 | 6000.4.0f1, 2026-03-18 | 6000.4.12f1 (2026-06-17) | Supported release; last patch two days after 6.5 shipped [S1][S6] |
| 6000.5 | Unity 6.5 | 6000.5.0f1, 2026-06-15 | 6000.5.11f1 (2026-09-02) | Supported release [S7]; expect patches to stop now that 6.6 is out (inference from the S6 policy and the S1 pattern) |
| 6000.6 | Unity 6.6 | 6000.6.0f1, 2026-08-31 | 6000.6.3f1 (2026-09-24) | Current Supported release [S1] |
| 6000.7 | Unity 6.7 | not released; 6000.7.0b2 on 2026-09-23 | beta | Reported by one third-party blog to become the next LTS in late 2026 [S8]; unconfirmed |
| 7000.x | Unity 7 | no `7000.0` branch in the reference repo on 2026-09-30 [S1] | n/a | Reported for Q1 2027 with a December 2026 beta [S8]; unconfirmed |

Patch cadence on the LTS lines is roughly every two weeks (6000.0.52f1 on 2025-07-02 to 6000.0.84f1 on 2026-09-16) [S1].

## 3. Support policy and which line to pick

Unity's policy, as quoted in search results: "LTS releases are published once a year and are supported for two years with bug fixes and critical platform updates" [S3]. A Supported (non-LTS) update "receives the same level of support as an LTS (including bug fixes and critical platform updates) until the next release is published" [S6]. The commit record matches this: 6.1, 6.2 and 6.4 each stopped patching at or shortly after the next line's release (6.1 had the longest tail, about seven weeks) [S1].

What that means for a shipping mobile game (inference from the policy above):
- Sit on an LTS line (6000.3.x as of this date) unless you need a feature that only a Supported line has, because a Supported line stops getting platform fixes within months and a store deadline (see mobile-performance.md) can land after that.
- If the project is on 6000.0, plan the move to 6000.3 now: its standard two-year window ends around October 2026 [S3].
- If the project is on a Supported line (6.4, 6.5), it is on a line that has stopped or will soon stop patching; either move forward to the current Supported line each cycle or step to the LTS. Say which, and why, in the upgrade plan.
- Community guidance also says "stay on LTS" for mobile [S75].

## 4. What changed per line (mobile and agent relevant)

| Line | Change | Source |
|---|---|---|
| 6.0 | Build Profiles: multiple saved build configurations per platform; CLI can select one (cli-and-ci.md) | [S10][S57] |
| 6.0 | UI Toolkit runtime data binding, TabView, ToggleButtonGroup, icon buttons | [S11] |
| 6.0 | `Awaitable` async type (PlayerLoop-based, pooled, CancellationToken aware); described as roughly a subset of UniTask | [S10][S12][S85] |
| 6.0 | GPU Resident Drawer (URP); a third-party claim says it "can cut rendering CPU cost by up to 50% on object-dense scenes" | [S13] (third-party) |
| 6.1 | Profiler build options (Development Build, Deep Profiling Support, Autoconnect Profiler) set in the Build Profiles window; Web builds profiled from there | [S14][S15][S16] |
| 6.2 | Unity AI: Assistant, Generators, Inference Engine (replacing Muse and Sentis) | [S18][S19][S53] |
| 6.4 | ECS packages (Entities, Collections, Mathematics, Entities Graphics) become Core packages shipped with the Editor; Project Auditor built into the Editor; URP 2D custom render passes in C#; runtime `SpriteAtlasManager.CreateSpriteAtlas`; Graph Toolkit built-in module; Adaptive Performance Basic provider on mobile/desktop/console | [S6][S20] |
| 6.5, 6.6 | Feature lists not retrieved (gap) | none |
| roadmap | CoreCLR, verified packages, "stability before novelty"; CoreCLR status per line not verified | [S9] |

## 5. Licensing

All Via search; re-verify on Unity's pricing pages before quoting to anyone making a purchase decision.
- The Runtime Fee was cancelled in September 2024 [S21][S22].
- Unity Personal is free; its revenue/funding ceiling doubled from $100,000 to $200,000 [S21].
- The "Made with Unity" splash screen is optional for Personal on Unity 6 [S21].
- Unity Pro rose 8% to $2,200 per seat per year from 2025-01-01, for the $200,001–$24,999,999 band; Enterprise rose 25% [S23][S24][S25].
- Gap: no source reached on 2026 changes to these numbers.

## 6. Package versions and Editor floors

Latest published versions on the registry mirror as of 2026-09-30 (Fetched) [S26–S46]. "Floor" is the `unity` field in the package's `package.json`.

| Package | Id | Latest (date) | Floor | Notes |
|---|---|---|---|---|
| Input System | com.unity.inputsystem | 1.20.0 (2026-07-21) | 6000.0 | 1.19.0 2026-02-24; 1.18.0 2026-01-14. 1.20.0 fixes devices lost after a package upgrade with the Editor open (fast enter play mode) [S26] |
| Addressables | com.unity.addressables | 4.1.0 (2026-08-26) | 6000.0 (4.x) | 4.0.0 2026-07-17; 3.0.0 2026-04-15; 2.x still patched (2.11.1 2026-04-23). 4.1.0 adds Content Directory archive mode None/Uncompressed/LZ4 [S27] |
| Localization | com.unity.localization | 1.5.13 (2026-09-02) | 2019.4 | [S28] |
| Test Framework | com.unity.test-framework | 1.4.6 (2025-02-03) | 2019.4.1f1 | No 1.5/1.6; 2.0.1-pre.18 is pre-release only [S29]. UTF 2.0 adds `[RequiresPlayMode]` so Edit and Play Mode tests can share an assembly [S47] |
| Memory Profiler | com.unity.memoryprofiler | 1.1.12 stable (2026-03-10); 1.2.0-pre.1 (2026-08-27) | 2022.3 | pre adds a "Roots & Impact" view [S31] |
| In-App Purchasing | com.unity.purchasing | 5.4.3 (2026-09-03) | 2022.3 | 5.0.0 first shipped 2025-08-07; last 4.x is 4.12.1 (2024-07-11) [S32]. See section 7 for the 5.0 break |
| Authentication | com.unity.services.authentication | 3.8.0 (2026-09-14) | 2022.3 | adds `IAuthenticationService.State` (SignedOut/SigningIn/Authorized/Refreshing/Expired) [S33] |
| Cloud Save | com.unity.services.cloudsave | 3.4.1 (2026-06-10) | 2022.3 | [S34] |
| Remote Config | com.unity.remote-config-runtime | 4.0.4 | 2021.3 | the id is `-runtime` [S35] |
| Services Core | com.unity.services.core | 1.18.0 | 2022.3 | [S36] |
| Profile Analyzer | com.unity.performance.profile-analyzer | 1.4.0 (2026-06-01) | 2021.3 | adds GC-allocation panels per marker and per frame [S37] |
| Project Auditor | com.unity.project-auditor | 3.1.1 (2026-09-22) | 6000.0 | built into the Editor from 6.4 [S6][S38] |
| Mobile Notifications | com.unity.mobile.notifications | 2.5.0 (2026-09-21) | 6000.0 | "Unity 6.0 or later is required"; iOS Swift Xcode project compatible [S39] |
| Inference Engine | com.unity.ai.inference | 2.6.1 (2026-04-02) | 6000.0 | formerly Sentis; display name still "Sentis" [S40] |
| AI Assistant | com.unity.ai.assistant | 1.0.0-pre.12 (2025-08-12) on the mirror | 6000.2.0b4 | newer versions may ship through the Editor; check the lock file [S45] |
| AI Generators | com.unity.ai.generators | 1.7.0-pre.1 (2026-02-23) | 6000.0.60f1 | [S46] |
| Device Simulator devices | com.unity.device-simulator.devices | 1.0.1 | 2022.1 | extra device definitions only [S41] |
| TextMeshPro (standalone) | com.unity.textmeshpro | 4.0.0-pre.2 (2021-11-20), no newer | n/a | commonly reported as merged into built-in uGUI 2.0 on Unity 6 (Unverified [S87]); the mirror shows no uGUI 2.0 tag, consistent with a built-in package [S42][S43] |
| URP | com.unity.render-pipelines.universal | 17.6.0 on Graphics master | n/a | the 17.x ↔ 6.x minor mapping is Unverified [S44][S87] |
| UI Toolkit | built-in module | no package version | n/a | [S11] |

Inferences you can act on:
- Several first-party packages now require Unity 6.0 (Input System 1.18+, Addressables 4.x, Mobile Notifications 2.5, Project Auditor 3.x, Inference Engine 2.x). A project pinned to 2022.3 must stay on the older lines (for example Addressables 2.x, Input System 1.17 or earlier).
- UGS packages (Authentication, Cloud Save, Services Core) share a 2022.3 floor and are safe on any 6000.x.
- The project's truth is `Packages/manifest.json` (what was asked for) plus `Packages/packages-lock.json` (what resolved, including dependencies and built-ins). Compare against this table, not against memory.

## 7. Deprecated or restructured packages; Firebase Unity SDK

**WebRTC (`com.unity.webrtc`) is deprecated.** The README says, verbatim, "com.unity.webrtc is deprecated." and points to Unity Render Streaming; the repository is not archived [S49]. The last package release is 3.0.0-pre.8 (December 2024); a 3.0.0 final targeted for September 2025 never shipped; a native-library prerelease M116-20250805 exists [S50]. If a project depends on it, record the risk (no final release, no future platform fixes) and ask the owner whether to keep, vendor, or replace it; do not silently swap transports, because peer-to-peer networking choices are architecture decisions.

**IAP 5.0 is a breaking major** (Via search [S48]): assemblies renamed `UnityEngine.Purchasing` → `Unity.Purchasing` (asmdef references break), `StoreController.PurchaseProduct(string productId)` added, the IAP Catalog lost its Apple/Google configuration and Catalog Export, and backwards-compatible callbacks remain for `IAPListener`/`CodelessIAPButton`. Plan a 4.x → 5.x move as its own change with purchase-flow tests.

**Firebase Unity SDK.** Latest release v13.17.0: Firebase C++ SDK 13.13.0, Android BoM 34.19.0, Firebase Apple SDK 12.19.0, EDM4U 1.2.189; it fixes an Analytics `SIGABRT` (`std::bad_alloc`) crash under IL2CPP on iOS during `LogEvent` [S51]. The page showed 2024-09-17; given the BoM and C++ versions it is almost certainly 2026-09-17 (year inferred). v13.14.0 addressed the Swift Xcode project type [S51]. The build-from-source README requires "Unity, version 2022 LTS or newer"; distribution is per-platform zips; Apache 2.0 [S52]. The official supported-Unity page was unreachable. The IL2CPP fix is a reminder that native-interop lifetime bugs often appear only in IL2CPP device builds, so test SDK upgrades on device, not only in the Editor.

## 8. Unity AI and MCP servers

**Unity AI** (from 6.2) has three parts [S18][S53]:
- Assistant (`com.unity.ai.assistant`; replaces Muse Chat): project-aware; can "ask questions, generate code, batch rename assets, or place objects in a scene". Needs Editor 6000.2.0b4+ and a signed-in Unity account [S45][S53].
- Generators (`com.unity.ai.generators`): sprite, texture, sound, animation and material generators using third-party models [S46][S53].
- Inference Engine (`com.unity.ai.inference`, formerly Sentis): run ML models in the player [S40].
- Reported: Unity 6.2's AI terms place copyright liability for generated output on the user [S54]. Flag this before generated assets ship.
- Pricing (points or credits, which tiers) was not found.

Treat Unity AI as interactive tooling for a human in the Editor, not as an automation path for an agent (inference).

**MCP servers** are the automation path for an agent driving a live Editor (run tests, inspect or edit scenes, read the console). No official Unity Technologies MCP server was found as of the research date [S56]. The leading community server:

| Field | CoplayDev "MCP for Unity" [S55] |
|---|---|
| Package id | `com.coplaydev.unity-mcp` (10.2.0 on `main`; v10.0.0 badge dated 2026-06-30) |
| Editor range | Unity 2021.3 LTS → 6.x (`unity` 2021.3) |
| Runtime needs | Python 3.10+ via `uv` |
| Install | Package Manager git URL `https://github.com/CoplayDev/unity-mcp.git?path=/MCPForUnity#main` (pin a tag such as `#v10.0.0` for reproducibility) or `openupm add com.coplaydev.unity-mcp` |
| Client setup | `Window → MCP for Unity → Configure All Detected Clients`; lists Claude Desktop and Code, Cursor, VS Code, Windsurf, Cline, Gemini CLI |
| Scope | "47 focused MCP tool entrypoints": scene and GameObject edits, scripts, assets, tests, profiling, builds |
| License / affiliation | MIT; "not affiliated with Unity Technologies" |

Alternatives (Via search [S56]): kitwright/unity-mcp (claims 274 tools), CoderGamester/mcp-unity (Node.js bridge), IvanMurzak/Unity-MCP; akiojin/unity-mcp-server is deprecated in favour of akiojin/unity-cli.

Practice (inference): pin the MCP package to a tag in the manifest, because `#main` changes under you; keep it out of player builds (it is Editor tooling); and record in the profile which server and tool names the project uses, because tool names differ across servers. The game-playtest-harness skill covers driving the Editor through MCP for play sessions.

## 9. How to re-verify any row here

| Fact type | Fastest check | Why this source |
|---|---|---|
| Latest patch on a line | `https://github.com/Unity-Technologies/UnityCsReference/commits/6000.<minor>` | Unity's own commits carry the exact version tag and date [S1] |
| A new line or Unity 7 | probe `https://raw.githubusercontent.com/Unity-Technologies/UnityCsReference/7000.0/README.md` (404 means no branch yet) | same repo [S1] |
| LTS or Supported status | Unity's release and support pages if reachable; otherwise the "is now available" announcement for that line | policy lives there [S3][S6] |
| Package latest and floor | `https://raw.githubusercontent.com/needle-mirror/<id>/master/CHANGELOG.md` and `package.json` | mirrors the registry, dates are reliable [S26–S46] |
| What the project actually uses | `Packages/packages-lock.json` | resolved versions including dependencies |
| WebRTC, Firebase, MCP | the GitHub README and releases pages above; treat years on releases pages with care | [S49–S52][S55] |
| Pricing | Unity's pricing pages | Via search only here [S25] |
