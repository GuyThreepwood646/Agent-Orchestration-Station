# Mobile performance and platform deadlines (Unity)

What this is: the profiling toolset, a measure-first performance method, mobile asset and code practices, and the Google Play and Apple requirements with dates that gate shipping in 2026–2027.
When to read it: when a game stutters, overheats, runs out of memory or loads slowly on phones; before any store build; when a deadline question comes up ("will Play accept this build?").
Evidence quality: store requirements are Fetched from developer.android.com and developer.apple.com; tool versions are Fetched from the registry mirror; performance practices are a mix of one Fetched community guide and Via-search Unity/community pages; Unity-side minimums are Unverified. See sources.md.

## Contents
1. Measure first: the method
2. Profiling tools
3. Asset practice (textures, atlases, UI)
4. Code practice (allocations, GC, async)
5. Google Play requirements
6. Android 16 KB page sizes
7. Apple requirements
8. Unity settings to check before a store build
9. A 2026 mobile build matrix (inference)

## 1. Measure first: the method

Optimising without a device capture wastes time, because the Editor's CPU, GPU, memory and thermal profile are nothing like a phone's. The loop (inference; the tools are sourced below):
1. Reproduce on the lowest device tier the profile lists (profile "Engine and launch: sizes", or ask).
2. Capture with a Development Build and the Profiler connected (Autoconnect, or connect by IP). Keep Deep Profiling off for the first capture: it instruments every script method and distorts timings [S17].
3. Name the bottleneck: CPU main thread, render thread, GPU, memory, loading, or GC spikes.
4. Change one thing. Capture again with the same scenario. Compare the two captures in Profile Analyzer [S37].
5. Record before/after numbers in the deliverable; a claim without a capture is a guess.

## 2. Profiling tools

| Tool | Version / where | What it answers | Source |
|---|---|---|---|
| Profiler | Built in; build options in the Build Profiles window: Development Build, Deep Profiling Support, Autoconnect Profiler | Frame timings, markers, GC Alloc per frame | [S15] |
| Deep Profiling | Build Profiles → Development Build → Deep Profiling | Every script method instrumented; heavy, use for narrowing only | [S17] |
| Autoconnect Profiler | Build option | Bakes the Editor's IP into the player so it connects on launch | [S17] |
| Web build profiling | Build Profiles (Web target, Development Build, Autoconnect Profiler) | Profiling a Web player | [S16] |
| Memory Profiler | `com.unity.memoryprofiler` 1.1.12 stable; 1.2.0-pre.1 adds "Roots & Impact" | Snapshots: what holds memory and why | [S31] |
| Profile Analyzer | `com.unity.performance.profile-analyzer` 1.4.0 | Compare captures; 1.4.0 adds per-marker and per-frame GC allocation panels | [S37] |
| Project Auditor | `com.unity.project-auditor` 3.1.1; built into the Editor from 6.4 | Static analysis of code and settings | [S6][S38] |
| Frame Debugger | Built-in window | Draw-call by draw-call inspection | Unverified [S89] |
| Adaptive Performance | Basic provider extended to mobile in 6.4 | Thermal/performance scaling hooks | [S6] |

Memory captures can hold sensitive data; the standard Unity `.gitignore` excludes `MemoryCaptures/` and says it "could contain extremely sensitive data" [S77]. Do not attach captures to public issues.

## 3. Asset practice (textures, atlases, UI)

- Texture format: "For almost every mobile device today, format should be RGBA Compressed ASTC"; ETC2/ETC is the legacy fallback [S75].
- ASTC block size, third-party guidance for Unity 6 mobile: 6x6 or 8x8 for characters and key assets, 10x10 or 12x12 for large surfaces and skyboxes [S13]. Larger blocks mean smaller, blurrier textures; check on device at the target resolution.
- Turn Read/Write off unless code reads pixels (it keeps a CPU copy); use power-of-two sizes; drop mipmaps on 2D sprites and UI [S75].
- Pack sprites into a Sprite Atlas (or TexturePacker) to reduce draw calls [S75]. Unity 6.4 adds runtime atlas creation via `SpriteAtlasManager.CreateSpriteAtlas` [S6].
- uGUI Canvas: "group UI elements with the same material into single Canvas Renderers"; "packing your UI into atlases can help avoid Canvas rebuilds" [S76]. Split frequently changing elements (timers, scores) from static ones so a change does not rebuild the whole Canvas (inference, standard uGUI practice).
- Long lists: use recyclable scroll views; "avoid creating 9999 UI items, reuse them" [S75].
- GPU Resident Drawer (URP, Unity 6) reportedly "can cut rendering CPU cost by up to 50% on object-dense scenes" (third-party claim [S13]); verify with a capture before and after enabling.

## 4. Code practice (allocations, GC, async)

- Target "zero allocations per frame in your core game loop"; "every allocation in a frame-sensitive path is a future GC spike" [S76].
- The Profiler's GC Alloc column finds boxing, LINQ and lambda/closure allocations [S76]; Profile Analyzer 1.4 summarises them per marker [S37].
- Avoid string concatenation in per-frame paths; prefer structs for small data; consider incremental GC [S75].
- `Awaitable` (Unity 6) is pooled in the engine source (`ThreadLocal<ObjectPool<Awaitable>>`) and PlayerLoop-based [S85]; it is described as roughly a subset of UniTask [S12]. Measure before assuming it removes an allocation (surface in editor-scripting.md).
- IL2CPP: native-interop lifetime bugs can appear only in IL2CPP device builds (Firebase 13.17.0 fixed an IL2CPP-only iOS `SIGABRT`) [S51]. Test SDK upgrades on device.
- IL2CPP with managed code stripping for release builds is standard mobile practice (Unverified [S89]); stripping can remove reflection-only types, so run a device smoke test after changing the stripping level.

## 5. Google Play requirements

From developer.android.com, read 2026-09-30 [S68]:
- From **2026-08-31**, new apps and app updates must target **Android 16 (API 36)** or higher. Wear OS and Android Automotive: API 35+. Android TV and XR: API 34+.
- Existing apps must target API 35+ to remain available to new users on devices running newer Android versions.
- An extension to **2026-11-01** is available through forms in Play Console.
- Permanently private apps are exempt.

Unity exposes the target as an API-level enum (`AndroidApiLevelAuto = 0` plus explicit levels) [S71]. Unity 6's own minimum supported Android version and the bundled Gradle/AGP per patch are Unverified here [S89]; check Unity's Android requirements page for the exact Editor patch in `ProjectVersion.txt`.

## 6. Android 16 KB page sizes

From developer.android.com [S69]:
- "Starting February 1, 2027, if your app updates don't support 16 KB memory page sizes, you won't be able to release these updates" (apps targeting Android 15 / API 35+).
- Conflict to note: a May 2025 Android Developers Blog post was reported as setting **2025-11-01** for new apps and updates targeting Android 15+ [S70]. The current official page says 2027-02-01 for updates. Treat the current page as authoritative for updates; the 2025 date likely applied to new apps. State both if asked.
- Toolchain: AGP 8.5.1+ aligns and zipaligns by default; AGP 8.3–8.5 aligns but bundletool does not zipalign by default; AGP 8.0 or older needs workarounds. NDK r28+ aligns by default; r27 and lower need `-Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384`.
- Verify:
  - `zipalign -c -P 16 -v 4 app.apk`
  - `llvm-objdump -p lib.so | grep LOAD` and expect `align 2**14`
  - `bundletool dump config --bundle=x.aab | grep alignment` and expect `PAGE_ALIGNMENT_16K`
  - On a Pixel 8+ or a 16 KB emulator image, `adb shell getconf PAGE_SIZE` returns `16384`.
- Google links a Unity-specific section at developer.android.com/games/engines/unity/unity-on-android#16-kb-page-support [S69]; which Unity patches emit aligned libraries was not retrieved. Third-party native plugins (`.so` files in `Assets/Plugins/Android`) are the usual gap, because Unity cannot realign a prebuilt library; check each with `llvm-objdump` (inference).

## 7. Apple requirements

From developer.apple.com "Upcoming requirements", read 2026-09-30 [S72]:
- Since **2026-04-28**, apps uploaded to App Store Connect "must be built with Xcode 26 or later using an SDK for iOS 26, iPadOS 26, tvOS 26, visionOS 26, or watchOS 26".
- From **2026-09-09**, apps must target iOS 13 or later.
- Privacy manifests: required-reason API declarations since 2024-05-01. Every SDK in the build needs its reasons declared.
- Receipt validation: the SHA-1 intermediate expired 2025-01-24; use SHA-256 or StoreKit `AppTransaction`/`Transaction` APIs.
- Updated age-rating questions were due 2026-01-31.
- Xcode 26 requires macOS Sequoia 15.6 or later (Via search [S73]); CI Mac runners need that OS.

Unity side: set the deployment target through `PlayerSettings.iOS.targetOSVersionString` (the enum `targetOSVersion` is obsolete) [S74]. Which 6000.x patch first supports Xcode 26 is Unverified; Unity 6 has a Swift Xcode project type (Mobile Notifications 2.5.0 and Firebase 13.14.0 both mention it) [S39][S51].

## 8. Unity settings to check before a store build

| Check | Where | Why |
|---|---|---|
| Android target API | `PlayerSettings.Android.targetSdkVersion`; `ProjectSettings/ProjectSettings.asset` (search for `TargetSdk`) | Play rejects below API 36 after 2026-08-31 [S68] |
| 16 KB alignment | Gradle/AGP version in custom templates; each native `.so` | Updates blocked from 2027-02-01 [S69] |
| iOS deployment target | `PlayerSettings.iOS.targetOSVersionString` | iOS 13+ required from 2026-09-09 [S72][S74] |
| Xcode / macOS on the build machine | CI runner image | Xcode 26 on macOS 15.6+ [S72][S73] |
| Privacy manifest reasons | each SDK's privacy manifest | Upload rejection [S72] |
| Development Build off, Autoconnect off | the release Build Profile | Profiler hooks and the baked IP must not ship [S15][S17] |
| Scripting backend and stripping | Player settings | IL2CPP for release is standard (Unverified [S89]) |

## 9. A 2026 mobile build matrix (inference)

Composed from the facts above; confirm each value against the profile and the current store pages:
- Android: IL2CPP, ARM64 (add ARMv7 only if the device floor needs it), AAB, target API 36, AGP 8.5.1+ or NDK r28+ for 16 KB, every native plugin checked for 16 KB alignment.
- iOS: Xcode 26 on macOS 15.6+, deployment target 13 or higher (Unity 6 projects are commonly higher; check the Editor's minimum), privacy-manifest reasons for every SDK, StoreKit 2 or SHA-256 receipt handling.
