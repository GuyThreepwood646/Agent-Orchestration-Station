# Audits, upgrades and reports

Read this for an audit, orientation, upgrade, CI, performance or store task. A plain code or Editor-tool change
does not need it. Under an orchestrator, its brief wins where this file differs (who runs the gate, where the
report goes).

## Check first in an unfamiliar Unity project

Do these six in order; each takes a minute and each feeds a row of the fact sheet. The order matters because each step tells you how to read the next (the Editor version decides which package lines and APIs apply).

1. **Editor version.** `cat ProjectSettings/ProjectVersion.txt`. Map `m_EditorVersion` to its line and status in `references/unity6-versions-and-packages.md` section 2. Note whether the line is LTS, Supported-and-patched, or no longer patched.
2. **Packages.** Read `Packages/manifest.json` (asked for) and `Packages/packages-lock.json` (resolved). List every non-built-in package with its version, source (registry, git URL, `file:`, scoped registry) and floor. Flag git URLs on `#main`, pre-release versions in shipping code, and deprecated packages. Compare with the package table (section 6 of the same file).
3. **Assemblies.** `find . -name "*.asmdef" -not -path "./Library/*"` and read each one's `references`, `includePlatforms` and `noEngineReferences`. Sketch the dependency graph and compare it with the architecture doc from the profile. Also look for .NET projects outside `Assets/` (`find . -name "*.csproj" -not -path "./Library/*"`), which some teams use to test engine-free code with `dotnet test`.
4. **Build profiles and player settings.** Look for Build Profile assets (`find Assets -name "*.asset" -path "*Build Profile*"`; the Unity docs example lives under `Assets/Settings/Build Profiles/` [S57]), the scene list in `ProjectSettings/EditorBuildSettings.asset`, and in `ProjectSettings/ProjectSettings.asset` the Android target SDK and iOS target OS entries (search for `TargetSdk` and `TargetOSVersion`). Compare with the store requirements in `references/mobile-performance.md`.
5. **Version control hygiene.** Diff `.gitignore` against the fetched list in `references/project-hygiene.md` section 1; read `.gitattributes` for LFS and `merge=unityyamlmerge`; run `git ls-files Library Temp UserSettings MemoryCaptures` (should be empty) and look for committed secrets the profile names.
6. **Tests and CI.** Find test assemblies and frameworks (UTF version in the lock file; NUnit under Unity, xunit or NUnit in .NET projects), CI config (`.github/workflows/`, other CI files, or an external gate the profile names), and the baseline test counts. If the profile gives a gate command, run it once now so later changes have a baseline; if running is unsafe or impossible here, say so.

## Workflow

### 1. Plan: the Unity fact sheet

Before recommending or changing anything, write a fact sheet in your scratchpad. It is what makes the work reproducible: the next engineer can see what you read, what you compared it against, and where the gaps are.

| Item | Found in repo (path, value) | Reference value (as-of, source) | Gap or risk | Action |
|---|---|---|---|---|

Minimum rows:
- The six check-first items (Editor version, packages summary, assembly graph, build profiles and player settings, hygiene, tests and CI).
- One row per non-built-in package in the manifest.
- One row per store requirement for each target platform the project builds (Android: target API, 16 KB alignment; iOS: Xcode version, deployment target, privacy manifests).
- For a change task, add an **assembly impact table**: one row per assembly you will touch, with columns runtime or Editor, platforms, test assembly that covers it, and how you will verify.

For a narrow question (one package, one flag), fill only the rows that bear on the answer plus the Editor-version row, and say the sheet is partial. For an orientation or upgrade, expect 15 rows or more; fewer usually means a step was skipped.

### 2. Execute by task type

- **Upgrade (Editor or package).** Choose the target line using the lane rules; list the floor cascade (which packages must move with it); read each changed package's CHANGELOG between the old and new versions for breaking changes; list asmdef references that break (for example IAP 5.0 renames [S48]); order the steps so the project compiles after each; plan device verification for anything touching native code or IL2CPP [S51]. Moving a project to an older Editor line is generally unsupported for serialized assets (standard practice, unverified [S89]); say so before suggesting a "move back to LTS".
- **Headless tests and builds, CI.** Use `references/cli-and-ci.md`: UTF flags, the results-file rule, `-activeBuildProfile` and its two reported pitfalls [S58][S59], GameCI inputs, and pinning (`cliVersion`, action major, MCP tag).
- **Performance.** Follow the measure-first loop in `references/mobile-performance.md` section 1; record before and after numbers from captures.
- **Store readiness.** Walk the "settings to check" table in `references/mobile-performance.md` section 8 against the fact sheet.
- **Editor tooling.** Use the signatures in `references/editor-scripting.md`; keep tools in Editor-only assemblies; validators on menu items; settings in `ScriptableSingleton` with the right `FilePath` location [S82].
- **AI and MCP.** Use `references/unity6-versions-and-packages.md` section 8: pick a server, pin it, keep it Editor-only, record the server and its tool names in the profile's "Engine and launch: driver".

### 3. Verify (on your own)

Run the project's gate from the profile. Read the results file for counts and failures. For a player-affecting change, a player build for each target platform is the check that Editor-only code stayed out. For performance, a device capture. Report what you ran, what it showed, and anything you could not run.

### 4. Report

Write the deliverable below, in the location and ID scheme from the profile's "Report conventions". If the project has a story or change-proposal template, put Unity-specific findings where that template expects them rather than inventing a new document.

## Dated facts: what expires first

Everything in the references is as of 2026-09-30. Some of it goes stale in weeks. Before stating any of these, check its age and re-verify if it is older than the shelf life, because a wrong version number or deadline in a recommendation costs more than the minute it takes to check.

| Fact type | Shelf life | Re-verify with |
|---|---|---|
| Latest patch on an Editor line | about two weeks | UnityCsReference commit list for branch `6000.<minor>` [S1] |
| Which lines exist; LTS or Supported status; Unity 7 | each release (roughly quarterly) | the same commit lists; Unity's "is now available" posts; the 6.7-LTS and Unity 7 dates rest on one third-party source [S8] |
| Package latest versions and floors | weeks | `raw.githubusercontent.com/needle-mirror/<id>/master/CHANGELOG.md` and `package.json` [S26–S46] |
| MCP server versions and tool counts | weeks | the server's README and `package.json` [S55] |
| GameCI action majors and inputs | months | the actions' `action.yml` on `main` [S63][S64] |
| Store deadlines (Play target API, 16 KB, Xcode, iOS target) | yearly, announced months ahead | developer.android.com target-sdk and page-sizes pages; developer.apple.com upcoming requirements [S68][S69][S72] |
| Licensing prices and thresholds | yearly | Unity pricing pages (Via search only here) [S25] |
| API signatures | stable across a line | UnityCsReference source for the class [S80–S85] |

If you cannot reach a source to re-verify, state the fact with its as-of date and label rather than dropping it or presenting it as current.

## Quality bar

Weak:
> "You're on Unity 6, which is LTS. Upgrade to the latest version and bump all the packages to latest. Make sure CI passes."

It never read the repo, conflates "Unity 6" with an LTS line, has no dates or sources, ignores the floor cascade, and "CI passes" could mean an exit code.

Good (the project values are illustrative):
> "UE-1 Editor line has stopped or is about to stop patching. `ProjectSettings/ProjectVersion.txt`: `6000.5.4f1`. 6.5 is a Supported line; 6.6 shipped on 2026-08-31 and Supported lines stop patching at or soon after the next release (as of 2026-09-30) [S1][S6]. Moving back to 6.3 LTS would be a downgrade, which is generally unsupported for serialized assets (unverified [S89]). Options: (a) move to 6000.6.x now (current Supported line, latest 6000.6.3f1 on 2026-09-24 [S1]), then decide on 6.7 when it ships; it is reported as the next LTS, from a single third-party source [S8]; (b) stay and accept no platform fixes before the next store deadline (Play API 36 has applied since 2026-08-31 [S68]). Recommend (a). Package cascade: none of the 12 manifest packages has a floor above 6000.0 (fact sheet rows 7–18). Verify: the profile's gate (EditMode baseline 412 tests; counted from the results XML, not the exit code [S30]), then an Android and an iOS player build."

## Deliverable format

```markdown
# Unity <task>: <project> (<date>)

## Answer
<the recommendation or result in three lines or fewer, with the one reason that matters most>

## Fact sheet
<the table from Workflow step 1; mark it partial if it is>

## Findings / changes
### <ID> <short title>
- What: <observation or change>
- Evidence: <file:line, command and its output, capture file>
- Source: <[Sn] tags and evidence labels for any external fact>
- Recommendation and cost: <what to do, why, effort, risk>
- Verify: <exact command or check>

## Verification run
<commands run and results (test counts from the results file); anything not run and why>

## Dated facts used
<each version, date or deadline with its as-of date and label, so a reader knows what to re-check>

## Hand-offs
<items for sibling skills or the owner, by name>
```

Use the ID prefix from the profile's "Report conventions"; if none, use `UE-<n>`.
