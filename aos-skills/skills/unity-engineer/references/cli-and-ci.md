# Unity command line and CI

What this is: the Unity Test Framework command-line arguments, batch-mode build commands with Build Profiles, known batch-mode pitfalls, and the GameCI GitHub Actions inputs, with a composed CI skeleton.
When to read it: when running tests or builds headless, writing or debugging a CI pipeline, or explaining why a CI run passed or failed.
Evidence quality: UTF arguments and GameCI inputs are Fetched from the package docs and `action.yml` files; Build Profiles CLI and the pitfalls are Via search (Unity docs and user reports); several common flags are Unverified and marked. See sources.md.

## Contents
1. The base batch-mode invocation
2. Running tests: UTF arguments
3. Reading results: why the exit code is not the verdict
4. Building with Build Profiles
5. Batch-mode pitfalls
6. GameCI actions: inputs that matter
7. A composed CI skeleton
8. Project-specific gates

## 1. The base batch-mode invocation

Headless runs combine `-batchmode` (no user input; UTF docs: "Use the `-batchmode` option when running tests on the command line to remove the need for manual user inputs" [S30]) with `-projectPath <path>`, `-logFile <file>` (a `-` is commonly used to send the log to stdout in CI; Unverified [S88]), and either a test run or `-executeMethod Namespace.Class.Method` [S30][S57]. `-nographics` skips GPU initialisation; GameCI launches without it only when `enableGpu` is set [S63], which is a hint that some rendering-dependent work (screenshots, some shader or lighting steps) needs a GPU. `-quit` exits when the method returns; omit it only when your method calls `EditorApplication.Exit(code)` itself (GameCI's `manualExit`) [S63].

Unverified flags you will see in the wild (check the Unity manual before depending on them) [S88]: `-buildTarget <name>`, `-username/-password/-serial` (license activation), `-accept-apiupdate`, `-disable-assembly-updater`.

## 2. Running tests: UTF arguments

From the Test Framework's own command-line reference [S30]:

| Argument | What it does |
|---|---|
| `-runTests` | Run tests, then exit |
| `-testPlatform` | `EditMode`, `PlayMode`, or any `BuildTarget` value (runs in a player). Defaults to EditMode when omitted |
| `-testResults <path>` | Results file. "Test results follow the XML format as defined by NUnit" |
| `-testFilter` | Full names or regex; `!` negates; parameterised form `"ClassName\.MethodName\(Param1,Param2\)"` |
| `-testCategory` | Semicolon list or regex; `!` negates |
| `-assemblyNames` | Limit to named test assemblies |
| `-testSettingsFile` | A `TestSettings.json` |
| `-orderedTestListFile` | Run in a given order |
| `-randomOrderSeed` | Shuffle with a seed (reproduce order-dependence bugs) |
| `-retry`, `-repeat` | Retry failures; repeat runs (flakiness hunting) |
| `-playerHeartbeatTimeout` | Player-test heartbeat, default 10 minutes |
| `-runSynchronously` | EditMode only; runs in one frame and filters out `[UnityTest]`, `[UnitySetUp]`, `[UnityTearDown]` |
| `-forgetProjectPath` | Do not add the project to the Hub's recent list |

The docs' example: `Unity.exe -runTests -batchmode -projectPath PATH -testResults C:\temp\results.xml -testPlatform PS4` [S30].

A composed EditMode run (inference from the arguments above):

```bash
"$UNITY" -batchmode -nographics -projectPath . -logFile - \
  -runTests -testPlatform EditMode -testResults artifacts/editmode.xml
```

Test Framework version matters: 1.4.6 is the current stable (2025-02-03); 2.0 is pre-release only [S29]. Under UTF 1.x, Edit Mode and Play Mode tests need separate assemblies; UTF 2.0's `[RequiresPlayMode]` relaxes that [S47]. Do not move to a pre-release UTF to get that convenience without the owner agreeing, because the CI gate depends on it.

## 3. Reading results: why the exit code is not the verdict

The UTF reference says: "There is currently no common definition for exit codes reported by individual Unity components under test" [S30]. So a zero exit does not prove tests ran and passed (a compile error, a missing assembly filter or an early batch-mode exit can all end quietly). Treat the run as green only when:
1. the results XML exists and was written by this run,
2. its totals show the expected number of tests (compare against the baseline count in the profile's "Tests and gates"), and
3. failed and inconclusive counts are zero, or match known, recorded exceptions.

Also scan the log for `error CS` lines, since a script compile error can stop the run before any test executes (inference, general practice).

## 4. Building with Build Profiles

Unity 6 Build Profiles are saved assets; the CLI selects one with `-activeBuildProfile` (Via search [S57]):

```bash
Unity -batchmode -projectPath "~/UnityProjects/CLIBuildExample" \
  -activeBuildProfile "Assets/Settings/Build Profiles/MyWeb - Desktop - Development.asset" \
  -executeMethod BuildScript.BuildPlayerAndBundles \
  -logFile "~/logs/buildlog.txt" -quit
```

- "the `-activeBuildProfile` argument is used to specify a saved build profile, and the `-build` argument is used to trigger the build" [S57].
- "To set a build profile that targets a non-active platform in batch mode, use the activeBuildProfile command-line argument" [S57].
- "always specify the build profile or build target directly on the command line when running any custom script that triggers a build" [S57]. The reason: the active profile and platform are per-machine state (`Library/`, `UserSettings/` are git-ignored [S77]), so CI never inherits what a developer last clicked.
- Scripting: `UnityEditor.Build.Profile.BuildProfile.SetActiveBuildProfile` [S60] and the `activeProfileChanged` event (`Action<BuildProfile, BuildProfile>`) [S61].

## 5. Batch-mode pitfalls

| Symptom | Likely cause | What to do | Source |
|---|---|---|---|
| Batch run exits early, no build | `-activeBuildProfile` given for a profile that is already active | Check the log for the early exit; retry with the profile not pre-activated or switch via `-executeMethod` calling `SetActiveBuildProfile` | [S58] user report |
| Code under a platform `#if` missing in a CI build | Platform scripting defines not set with `-activeBuildProfile` in batch mode (IN-154969) | Verify defines in the log; set them explicitly in the build method or the profile | [S59] user report |
| Tests "pass" but none ran | Compile error, bad filter, or early exit; exit code carries no contract | Apply section 3 | [S30] |
| Unity 6.6+ builds fail in Docker | Insufficient shared memory | GameCI v5.0.1 / v4.8.2 add `dockerShmSize` | [S65] |
| Coverage run crashes | Some Unity versions crash with code coverage on | Set `coverageEnabled: false` in unity-test-runner | [S64] |
| Wrong Editor version in CI | CI reads `ProjectSettings/ProjectVersion.txt` | Keep that file committed and correct | [S63] |
| Player tests time out | Device/player slow to report | Raise `-playerHeartbeatTimeout` (default 10 min) | [S30] |
| Code passes `dotnet test` but does not compile in Unity | A plain .NET project over the scripts ignores asmdef boundaries, Unity-only types (`UnityEngine.Cursor` vs UI Toolkit's) and `internal` across assemblies | Gate merges on a Unity compile (`-batchmode -quit -projectPath <p>`, non-zero on compile errors) as well as the fast .NET tests | field report |
| Models, textures or audio missing in a CI or worktree checkout | Git LFS pointer files checked out instead of content (smudge skipped) | `git lfs ls-files` (` - ` marks a pointer), then `git lfs checkout` or `git lfs pull` | field report |

## 6. GameCI actions: inputs that matter

GameCI's `unity-builder` v6 is a "Thin wrapper around game-ci/cli" [S65]; the CLI is a standalone binary for Linux/macOS/Windows supporting Unity, Unreal and Godot, with examples pinning `v0.1.0` [S66]. The release page's years were mislabelled by the research tool; the Unity 6.6 fix places v5/v6 in 2026 [S65].

**unity-builder `action.yml`** (Fetched [S63]):

| Input | Meaning (quoted where quoted) |
|---|---|
| `targetPlatform` | Required |
| `unityVersion` | Default `auto` from `ProjectVersion.txt`; "A value other than 'auto' is currently ignored - the underlying game-ci CLI always detects the version" |
| `cliVersion` | "Release tag of the game-ci/cli binary … pin this for reproducible builds" |
| `buildProfile` | "Path to the build profile to activate, relative to the project root" |
| `buildMethod` | "Path to a Namespace.Class.StaticMethod" |
| `manualExit` | "Suppresses `-quit`. Exit your build method using `EditorApplication.Exit(0)`" |
| `enableGpu` | "Launches unity without specifying `-nographics`" |
| `androidExportType`, `androidTargetSdkVersion`, `androidSymbolType`, `androidVersionCode` | Android output controls |
| `androidKeystoreName/Pass`, `androidKeyaliasName/Pass` | Signing (secrets) |
| `unityLicensingServer`, `skipActivation` | Licensing |
| `allowDirtyBuild`, `localCacheLibrary`, `localCacheLfs` | Workspace and caching |
| outputs | `buildVersion`, `androidVersionCode`, `engineExitCode` |

**unity-test-runner `action.yml`** (Fetched [S64]):

| Input | Meaning |
|---|---|
| `unityVersion` | `auto`; an explicit value is passed to the CLI as `--engineVersion` |
| `cliVersion` | Pin the CLI |
| `testMode` | Default `all` |
| `coverageEnabled` | Default true; set false if your Unity version crashes with coverage (omits `-enableCodeCoverage`, `-coverageOptions`, `-coverageResultsPath`) |
| `coverageOptions` | Default `generateAdditionalMetrics;generateHtmlReport;generateBadgeReport;dontClear` |
| `artifactsPath` | Default `artifacts` |
| `packageMode`, `checkName`, `githubToken` | Package testing; check-run name; token for the check |
| outputs | `artifactsPath`, `coveragePath` |

`buildProfile` support was tracked in GameCI issues #674 and #737 before the input existed [S67]. License secret names (`UNITY_LICENSE`, `UNITY_EMAIL`, `UNITY_PASSWORD`, `UNITY_SERIAL`) are commonly used but Unverified here [S88]; read the GameCI docs for the activation method your license type needs.

## 7. A composed CI skeleton

Composed from the inputs above (not copied from GameCI docs; the action major versions and secret names are placeholders to fill from their current docs):

```yaml
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { lfs: true }            # if the repo uses Git LFS
      - uses: game-ci/unity-test-runner@<pinned-major>
        with:
          cliVersion: <pinned-cli-tag>  # reproducible
          testMode: editmode
          coverageEnabled: false        # turn on only if your Unity version is stable with it
        env: { <license secrets per GameCI docs> }
      - uses: actions/upload-artifact@v4
        if: always()
        with: { name: test-results, path: artifacts }
  build-android:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { lfs: true }
      - uses: game-ci/unity-builder@<pinned-major>
        with:
          targetPlatform: Android
          buildProfile: <path to .asset relative to project root>
          androidExportType: androidAppBundle   # check the accepted values in action.yml
          androidTargetSdkVersion: <per current Play requirement>
        env: { <license and keystore secrets> }
```

Why each choice: pinning `cliVersion` and the action major makes a red build mean a code change, not a tool change [S63]; `if: always()` keeps the results XML when tests fail, which is the evidence you need (section 3); the build job names the profile explicitly because CI has no active profile of its own [S57].

## 8. Project-specific gates

Many projects run Unity through their own gate script, an orchestrator, or a mix of frameworks (for example plain `dotnet test` projects for engine-free layers alongside Unity EditMode tests). Read the profile's "Tests and gates" (suites, gate, do-not-run) and use its commands and baseline counts, because the project's gate is what decides "done", not a generic command from this file. If the profile is missing, discover suites (`*.csproj` outside `Assets/`, test asmdefs, CI config) and propose the section.
