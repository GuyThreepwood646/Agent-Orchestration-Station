# Unity project hygiene: git, merge, assemblies, serialization

What this is: the canonical Unity `.gitignore` (full list), scene/prefab merging with UnityYAMLMerge, Git LFS, assembly-definition layering, Editor-only code rules, serialization pitfalls, and domain-reload static state.
When to read it: when auditing a repo's version-control setup, resolving scene or prefab merge conflicts, adding or reorganising assemblies, or writing code that must stay out of the player build.
Evidence quality: the `.gitignore` is Fetched; UnityYAMLMerge and domain reload are Via search; asmdef, Editor-folder, LFS and serialization rules are standard practice but Unverified (the Unity manual was unreachable) and are labelled so. See sources.md.

## Contents
1. `.gitignore`: the fetched canonical list
2. What the ignore list implies
3. Text serialization, meta files, and Git LFS (Unverified)
4. Merging scenes and prefabs: UnityYAMLMerge
5. Assembly definitions and layering (Unverified rules)
6. Editor-only code (Unverified rules)
7. Serialization pitfalls (Unverified rules)
8. Domain reload and static state
9. Hygiene audit checklist

## 1. `.gitignore`: the fetched canonical list

GitHub's `Unity.gitignore`, read 2026-09-30 [S77]. Compare a project's `.gitignore` against it line by line.

| Group | Patterns |
|---|---|
| Generated Editor state | `.utmp/`, `/[Ll]ibrary/`, `/[Tt]emp/`, `/[Oo]bj/`, `/[Ll]ogs/`, `/[Uu]ser[Ss]ettings/` |
| Build output | `/[Bb]uild/`, `/[Bb]uilds/`, `*.apk`, `*.aab`, `*.unitypackage`, `*.unitypackage.meta`, `*.app` |
| Captures | `/[Mm]emoryCaptures/` ("could contain extremely sensitive data"), `/[Rr]ecordings/` |
| IDE and project files | `/[Aa]ssets/Plugins/Editor/JetBrains*`, `*.DotSettings.user`, `.vs/`, `.gradle/`, `ExportedObj/`, `.consulo/`, `*.csproj`, `*.unityproj`, `*.sln`, `*.slnx`, `*.suo`, `*.tmp`, `*.user`, `*.userprefs`, `*.pidb`, `*.booproj`, `*.svd`, `*.pdb`, `*.mdb`, `*.opendb`, `*.VC.db` |
| Debug symbols' meta | `*.pidb.meta`, `*.pdb.meta`, `*.mdb.meta` |
| Crash and logs | `*.log`, `sysinfo.txt`, `mono_crash.*` |
| Other | `*.blend1`, plus a rule for Crashlytics' generated file |

Adjustments that often apply (inference; confirm with the owner):
- `*.csproj` and `*.sln` are ignored because Unity regenerates them. If the repo keeps hand-written .NET projects outside `Assets/` (for example test projects run with `dotnet test`), scope the ignore rule to the root or un-ignore those paths, or they will silently never be committed.
- Add the project's secret and per-developer config files, and any AI-tool state folders the team keeps local; the profile's "Engine and launch: accounts" and the project's contributor rules say which. A pattern in `.gitignore` does not remove an already-committed file; check `git ls-files` for anything that should not be there.

## 2. What the ignore list implies

- `Library/` and `UserSettings/` are per-machine, so editor state such as the active Build Profile and platform is not shared. CI and teammates must name the profile or target explicitly [S57][S77].
- `ProjectSettings/` and `Packages/manifest.json` + `packages-lock.json` are not ignored and should be committed: CI reads the Editor version from `ProjectSettings/ProjectVersion.txt` [S63] and the lock file pins resolved packages.
- Every asset has a `.meta` file holding its GUID; commit metas with their assets (Unverified as a manual citation [S86], but a missing meta breaks every reference to the asset).

## 3. Text serialization, meta files, and Git LFS (Unverified)

Standard practice, no reachable manual page [S86]:
- Asset Serialization Mode: Force Text, so scenes, prefabs and assets diff and merge as YAML. Check Project Settings > Editor.
- Version Control mode: Visible Meta Files.
- Git LFS for large binaries (PSD, FBX, WAV, large PNG/EXR, video), tracked in `.gitattributes`. Check with `git lfs ls-files` and `git check-attr -a <file>`. CI checkout needs `lfs: true`, and GameCI has a `localCacheLfs` input [S63].
- Do not put YAML assets (`.unity`, `.prefab`, `.asset`, `.mat`) in LFS; they need text merging (section 4).

## 4. Merging scenes and prefabs: UnityYAMLMerge

UnityYAMLMerge "merges scene and prefab files in a semantically correct way" (Via search [S78]). The configuration reported in Unity's docs and forum:

```ini
# .git/config or ~/.gitconfig
[merge]
    tool = unityyamlmerge
[mergetool "unityyamlmerge"]
    trustExitCode = false
    cmd = '<path to UnityYAMLMerge>' merge -p "$BASE" "$REMOTE" "$LOCAL" "$MERGED"
```

```gitattributes
*.unity      merge=unityyamlmerge eol=lf
*.prefab     merge=unityyamlmerge eol=lf
*.asset      merge=unityyamlmerge eol=lf
*.meta       merge=unityyamlmerge eol=lf
*.mat        merge=unityyamlmerge eol=lf
*.anim       merge=unityyamlmerge eol=lf
*.controller merge=unityyamlmerge eol=lf
```

- The `.gitattributes` mapping of `.meta .unity .prefab .asset .mat .anim .controller` to `merge=unityyamlmerge` is from the search results [S78]; the `eol=lf` suffix is common practice (Unverified [S86]).
- Invoke with `git mergetool --tool=unityyamlmerge` [S78]. The tool lives inside the Editor install (`Editor/Data/Tools/UnityYAMLMerge` on most platforms; Unverified path).
- The Editor's own smart-merge setting has modes Off, Premerge and Ask (default) [S78].
- Prevention beats merging: split large scenes into prefabs or additive scenes so two people rarely edit one file (inference).

## 5. Assembly definitions and layering (Unverified rules)

Standard practice [S86], worth enforcing because asmdef references are the only compile-time guard on architecture in a Unity project:
- One `.asmdef` per layer or feature. A reference from assembly A to B is a dependency; circular references fail to compile.
- Engine-free layers (domain rules, pure logic) set `noEngineReferences: true` so a `using UnityEngine;` fails to compile. Some projects additionally compile those sources in a plain .NET test project, which fails if any engine type leaks in.
- Editor tooling goes in assemblies with `includePlatforms: ["Editor"]` (or under an `Editor/` folder, see section 6).
- Tests: UTF 1.x needs separate Edit Mode and Play Mode test assemblies; UTF 2.0's `[RequiresPlayMode]` relaxes this (Via search [S47]).
- Renamed package assemblies break references: IAP 5.0 renamed `UnityEngine.Purchasing` → `Unity.Purchasing` (Via search [S48]). After a package major upgrade, grep asmdefs for the old names.

Read the project's architecture doc (profile "Source of truth") for its layer rules and known drift before adding a reference; a new reference that crosses a layer the doc forbids is a design change, not a fix.

## 6. Editor-only code (Unverified rules)

Standard practice [S86]:
- Scripts in any folder named `Editor` (outside an asmdef) compile into an Editor-only assembly and never reach the player.
- Inside an asmdef, the `Editor` folder name has no special effect; the asmdef's platforms decide. Put Editor tooling in its own Editor-only asmdef.
- Runtime scripts that need Editor APIs wrap them in `#if UNITY_EDITOR … #endif`, otherwise the player build fails on `UnityEditor` references. A player build (not just Editor compile) is the test for this.
- Dev-only menus and debug panels that must never ship go behind a define or in Editor assemblies; list them in the profile's "do-not-run" if they overwrite assets.

## 7. Serialization pitfalls (Unverified rules)

Standard practice [S86]:
- Prefer `[SerializeField] private` over public fields: the Inspector still sees it, other code cannot write it.
- Renaming a serialized field silently drops its saved values in every scene and prefab. Add `[FormerlySerializedAs("oldName")]` on the renamed field, open and save affected assets, then remove it later.
- Moving or renaming a script keeps its GUID only if the `.meta` moves with it; do moves inside the Editor or with `git mv` of both files.
- ScriptableObjects suit shared config and data; they are assets, so edits made in Play Mode persist (unlike scene objects). Clone at runtime if code mutates them.
- A serialized field added by code does nothing until someone assigns it in a scene or prefab. If the project's done rule needs scenes wired, say so in the hand-off rather than calling the story done.

## 8. Domain reload and static state

"Domain Reloading resets scripting state and is enabled by default … resets all static fields and registered handlers each time you enter Play Mode" (Via search [S79]). It can be turned off for faster iteration via Enter Play Mode Options; the API is `EditorSettings.enterPlayModeOptionsEnabled` plus `EditorSettings.enterPlayModeOptions` with flags `None = 0`, `DisableDomainReload = 1 << 0`, `DisableSceneReload = 1 << 1`, `DisableSceneBackupUnlessDirty = 1 << 2` (Fetched [S80]).

With domain reload off, statics (service locators, singletons, event subscriptions) survive between Play sessions and cause "works the first time only" bugs. Reset them explicitly, commonly with `[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]` (Unverified [S89]). Input System 1.20.0 fixed devices lost after a package upgrade "related to the recent fast enter playmode change" [S26], which shows the setting touches packages too.

## 9. Hygiene audit checklist

| # | Check | How | Good looks like |
|---|---|---|---|
| H1 | Ignore list | diff `.gitignore` against section 1 | All generated folders ignored; project exceptions deliberate |
| H2 | Nothing generated or secret committed | `git ls-files Library Temp Logs UserSettings MemoryCaptures` and the profile's secret names | Empty |
| H3 | Meta files | `git ls-files Assets` compared with `*.meta` pairs | Every asset has a committed meta |
| H4 | Text serialization | Project Settings > Editor | Force Text, Visible Meta Files |
| H5 | LFS | `.gitattributes`, `git lfs ls-files` | Binaries in LFS, YAML not in LFS |
| H6 | YAML merge | `.gitattributes`, git config | `merge=unityyamlmerge` for scene/prefab/asset types |
| H7 | Editor version pinned | `ProjectSettings/ProjectVersion.txt` committed | Matches the team's Editor and CI |
| H8 | Packages pinned | `manifest.json` + `packages-lock.json` committed; git-URL packages pinned to a tag or hash | No `#main` in shipping dependencies |
| H9 | Assembly graph | list asmdefs and references | Matches the architecture doc; engine-free layers have `noEngineReferences` |
| H10 | Editor code isolation | grep `using UnityEditor` outside Editor assemblies | Every hit guarded by `#if UNITY_EDITOR` |
| H11 | Tests split | test asmdefs and platforms | Edit/Play Mode split matches the UTF version |
| H12 | Enter Play Mode options | Project Settings > Editor; statics reset | If domain reload is off, statics reset explicitly |
