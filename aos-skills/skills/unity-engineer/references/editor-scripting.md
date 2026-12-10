# Unity Editor scripting and runtime async APIs

What this is: the exact Unity 6 signatures for menu items, settings singletons, the Play Mode view (Game view resolution) API, entering and leaving Play Mode, Enter Play Mode options, Build Profile scripting, and the `Awaitable` surface, plus composed recipes.
When to read it: when writing an Editor tool, a dev menu, an automated screenshot or resolution sweep, a build script, or async gameplay code.
Evidence quality: signatures are Fetched from Unity's C# reference source (UnityCsReference, master branch, 2026-09-30); "since version" notes are Via search; `EditorWindow` and `ScreenCapture` signatures are Unverified. Recipes are composed from these signatures and have not been compiled here. See sources.md.

## Contents
1. `MenuItem`
2. `EditorWindow` (Unverified signatures)
3. `ScriptableSingleton<T>` and `FilePath`
4. Play Mode views: `PlayModeWindow`
5. Entering and leaving Play Mode
6. Enter Play Mode options and domain reload
7. Build Profile scripting
8. `Awaitable` (runtime async)
9. Deprecated: old `Screen.SetResolution` overloads
10. Recipes

## 1. `MenuItem`

Constructors [S81]:
- `MenuItem(string itemName)`
- `MenuItem(string itemName, bool isValidateFunction)`
- `MenuItem(string itemName, bool isValidateFunction, int priority)`

Default priority is 1000 (10 for the legacy "GameObject/Create Other" menu) [S81]. A validate function is a second static method with the same path and `isValidateFunction: true`, returning `bool` to grey the item out; use it so a tool cannot run in the wrong state (for example, only in Play Mode).

```csharp
// Editor-only assembly or Editor/ folder
static class DevTools
{
    [MenuItem("Tools/Dev/Reset Local Save")]
    static void ResetSave() { /* project-specific: use the profile's reset recipe */ }

    [MenuItem("Tools/Dev/Reset Local Save", true)]
    static bool ResetSaveValidate() => !EditorApplication.isPlayingOrWillChangePlaymode;
}
```

## 2. `EditorWindow` (Unverified signatures)

Long-standing public API, not re-read from source this pass [S89]: derive from `EditorWindow`, open with `GetWindow<T>()`, build UI in `CreateGUI()` on `rootVisualElement` (UI Toolkit) or in `OnGUI()` (IMGUI). Prefer `CreateGUI` for new tools; UI Toolkit also drives runtime UI in Unity 6 [S11].

## 3. `ScriptableSingleton<T>` and `FilePath`

From source [S82]:
- `public class ScriptableSingleton<T> : ScriptableObject` with a static `instance`.
- `[FilePath(string relativePath, FilePathAttribute.Location location)]` where `Location` is `PreferencesFolder` or `ProjectFolder`.
- Calling `Save()` on a class without the attribute logs "Saving has no effect. Your class … is missing the FilePathAttribute" and nothing persists.

Use `ProjectFolder` for team-shared tool settings (commit the file) and `PreferencesFolder` for per-user settings (never in the repo). This is how an Editor tool remembers state across domain reloads without `EditorPrefs` strings.

```csharp
[FilePath("ProjectSettings/MyToolSettings.asset", FilePathAttribute.Location.ProjectFolder)]
class MyToolSettings : ScriptableSingleton<MyToolSettings>
{
    public int lastSizeIndex;
    public void Persist() => Save(true);   // parameter: see note below
}
```

The research recorded `Save()` by name only; the `bool` (save as text) parameter is from general knowledge (Unverified [S89]), so check the signature in your IDE if this does not compile.

## 4. Play Mode views: `PlayModeWindow`

A public API for the Game view and Simulator view, added in the 2022.2 cycle ("An API to access PlayMode Views (GameView and Simulator) was added", Via search [S84]). Signatures from source [S83], all static on `UnityEditor.PlayModeWindow`:

| Member | Use |
|---|---|
| `enum PlayModeViewTypes` | Game view vs Simulator (member names not extracted; check in your IDE) |
| `GetRenderingResolution(out uint width, out uint height)` | Read the current render size |
| `SetCustomRenderingResolution(uint width, uint height, string baseName)` | Set an exact size, for example a phone portrait resolution |
| `SetViewType(PlayModeViewTypes)` / `GetViewType()` | Switch between Game and Simulator |
| `SetPlayModeFocused(bool)` / `GetPlayModeFocused()` | Focus behaviour on entering Play Mode |

Because this is public, the old reflection hack on internal `GameViewSizes` is unnecessary on 2022.2+ and Unity 6 (inference from S83/S84). Reflection on internals breaks across patches; prefer this API.

The Device Simulator window (safe areas, notches, device profiles) is commonly described as built into the Editor since 2021.1 (Unverified [S87]); extra device definitions come from `com.unity.device-simulator.devices` 1.0.1 [S41].

## 5. Entering and leaving Play Mode

From source [S62]: `EditorApplication.EnterPlaymode()` (sets `isPlaying = true`), `EditorApplication.ExitPlaymode()`, `EditorApplication.isPlaying`, and `EditorApplication.isPlayingOrWillChangePlaymode` (true during the transition too; use it in validators and guards).

Entering Play Mode is asynchronous from a script's point of view: the call requests the change, and with domain reload on, your Editor script's static state is reset on the way in. Chain follow-up work through `EditorApplication.playModeStateChanged` or a `ScriptableSingleton` flag rather than a local variable (inference; `playModeStateChanged` is standard API, Unverified [S89]).

## 6. Enter Play Mode options and domain reload

From source [S80]: `EditorSettings.enterPlayModeOptionsEnabled` (bool) and `EditorSettings.enterPlayModeOptions` (flags):

| Flag | Value |
|---|---|
| `None` | `0` |
| `DisableDomainReload` | `1 << 0` |
| `DisableSceneReload` | `1 << 1` |
| `DisableSceneBackupUnlessDirty` | `1 << 2` |

Domain reload "resets all static fields and registered handlers each time you enter Play Mode" and is on by default (Via search [S79]). Turning it off speeds iteration but keeps statics alive between sessions; see project-hygiene.md section 8 for the reset pattern. Do not change this setting in a shared project without the owner's agreement, because it changes behaviour for every developer and test.

## 7. Build Profile scripting

- `UnityEditor.Build.Profile.BuildProfile.SetActiveBuildProfile(...)` switches the active profile (Via search [S60]).
- `public static event Action<BuildProfile, BuildProfile> activeProfileChanged` fires on a switch (Fetched [S61]).
- From the command line, prefer `-activeBuildProfile` and read cli-and-ci.md section 5 for the batch-mode pitfalls [S57][S58][S59].

## 8. `Awaitable` (runtime async)

Surface from source [S85]:

| Member | Returns / notes |
|---|---|
| `Awaitable.NextFrameAsync(CancellationToken)` | resumes next frame |
| `Awaitable.WaitForSecondsAsync(float, CancellationToken)` | scaled-time delay |
| `Awaitable.FixedUpdateAsync(CancellationToken)` | resumes at the next FixedUpdate |
| `Awaitable.EndOfFrameAsync(CancellationToken)` | resumes at end of frame |
| `Awaitable.MainThreadAsync()` | `MainThreadAwaitable`: hop back to the main thread |
| `Awaitable.BackgroundThreadAsync()` | `BackgroundThreadAwaitable`: hop to a thread-pool thread |
| `Awaitable.FromAsyncOperation(AsyncOperation, CancellationToken)` and `GetAwaiter(this AsyncOperation)` | await scene loads, asset bundle requests |
| `GetAwaiter` on `UnityEvent` / `UnityEvent<T…>` | await the next invocation |
| `AwaitableCompletionSource`, `AwaitableCompletionSource<T>` | build your own awaitable |

Implementation notes from the same source: `Awaitable` instances are pooled (`ThreadLocal<ObjectPool<Awaitable>>`) and a `CancellationToken` registration calls `Cancel()` [S85]. Consequences (inference): do not await the same `Awaitable` twice or keep it after completion, because the pooled object may already be reused; pass a token tied to the owning object's lifetime (for example `destroyCancellationToken` on a MonoBehaviour, Unverified name [S89]) so awaits stop when the object dies; touch Unity objects only after `MainThreadAsync()`.

Some teams use UniTask instead; `Awaitable` is described as roughly a subset of it [S12]. Follow the project's existing choice rather than mixing both in one layer.

## 9. Deprecated: old `Screen.SetResolution` overloads

`Screen.SetResolution(int, int, bool, int)` and `(int, int, FullScreenMode, int)` are deprecated in favour of `Screen.SetResolution(int, int, FullScreenMode, RefreshRate)` (Via search [S84]).

## 10. Recipes

**Resolution sweep for layout screenshots** (composed from S62, S83; `ScreenCapture` is Unverified [S89]). The sizes list comes from the profile's "Engine and launch: sizes", never from this file:
1. `PlayModeWindow.SetCustomRenderingResolution(w, h, name)` for the first size.
2. `EditorApplication.EnterPlaymode()` and wait for `playModeStateChanged` to report entered.
3. Wait at least one frame (and any intro animation), then `ScreenCapture.CaptureScreenshot(path)`.
4. Change the resolution and repeat; layouts that react to size (safe area, orientation) may need another frame after each change.
5. `EditorApplication.ExitPlaymode()`.
An MCP server can run the same steps from an agent (unity6-versions-and-packages.md section 8); the game-playtest-harness skill owns driving a full play session.

**Editor tool that must not ship** (Unverified folder rules [S86]): put it in an Editor-only asmdef; register a `MenuItem` with a validator; store settings in a `ScriptableSingleton` with `PreferencesFolder` if per-user; if it writes assets, say so in the menu name and add it to the profile's "do-not-run" list when it overwrites shipped content.

**Build script** (composed from S57, S61): a static method invoked by `-executeMethod`, which logs the active profile and platform defines at the start (to catch the IN-154969 case [S59]), builds, and exits with `EditorApplication.Exit(code)` when the pipeline uses `manualExit` [S63].
