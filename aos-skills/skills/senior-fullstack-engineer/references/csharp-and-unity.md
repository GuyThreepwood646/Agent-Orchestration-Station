# C# and Unity client practice
What it is: language and runtime facts for C#/.NET, Microsoft conventions, nullable practice, async on Unity's main thread, Awaitable, and allocation discipline.
When to read it: before writing or reviewing C# in a game client, and whenever a change adds `async`, a background thread, an SDK callback, or code in a per-frame path.
Evidence quality: .NET facts Fetched from dotnet/docs; Unity async facts Via search (Unity docs were blocked to the researcher); allocation advice and Unity's compiler level are Unverified and labelled.

## Contents
1. Language and runtime versions
2. Conventions (the project's style guide wins)
3. Nullable reference types
4. Async on the main thread (Unity section)
5. Awaitable vs UniTask (Unity section)
6. Allocation and hot paths (Unity section)
7. Jobs and Burst (Unity section)
8. Diff grep list
9. Other engines

## 1. Language and runtime versions
- C# 14 ships with .NET 10 and is the latest C# release (doc dated 2025-11-18). New features: extension members (extension properties, static extensions), the `field` keyword for property backing fields, implicit `Span<T>`/`ReadOnlySpan<T>` conversions, `nameof` on unbound generics, lambda parameter modifiers without explicit types, partial constructors and events, user-defined compound assignment, null-conditional assignment. C# 15 has no published features yet. [S1]
- .NET 10 released 2025-11-11 as LTS, supported to 2028-11-14. [S2]
- Unity (engine section): Unity compiles with its own bundled compiler and API profile, which lags .NET; Unity 6 is commonly reported as C# 9 with .NET Standard 2.1 / .NET Framework 4.8 profiles [S47, Unverified]. Check the project's actual language level (from the profile's "Engine and launch" section, the Unity version in `ProjectSettings/ProjectVersion.txt`, or any `csc.rsp`) before using a newer feature.
- Why this matters for a layered project: if the project also compiles its pure domain code in plain .NET test projects (a common way to keep the domain engine-free and fast to test), that code has to compile under both compilers. Write shared code to the lower of the two language levels; a C# 12+ feature that passes `dotnet test` can still break the Unity build. [S47, Unverified]

## 2. Conventions
The project's own style guide and `.editorconfig` beat everything here, and consistency with surrounding code beats personal preference [S43]. When nothing local applies, Microsoft's conventions are the default [S3]:
- `var` only when the type is obvious from the right-hand side; explicit types in `foreach`; implicit typing fine for LINQ results and `for` counters.
- String interpolation for short strings; `StringBuilder` when appending in loops; raw string literals over escape sequences.
- "Only catch exceptions that can be properly handled; avoid catching general exceptions." A bare `catch (Exception)` that logs and continues hides the bug the test should have caught.
- `using` directives outside the namespace; file-scoped namespaces (`namespace Game.Domain;`) where the compiler level allows.
- Four-space indent, Allman braces, one statement per line, `//` comments.
- Naming [S51, Unverified sub-page]: PascalCase for types, methods, properties and public members; `I` prefix on interfaces; camelCase locals and parameters; `_camelCase` private instance fields; `s_`/`t_` prefixes for static and thread-static fields. Many Unity codebases use different field conventions for serialized fields; follow the project.
- Comments explain why the code exists, not what it does [S44].

## 3. Nullable reference types
- Turn it on with `<Nullable>enable</Nullable>` in a csproj or `#nullable enable` per file; new .NET templates have it on since .NET 6 [S4].
- There are two separate switches, annotations (allow `T?`) and warnings (emit diagnostics), so a codebase can migrate gradually: warnings first, then annotations [S4].
- `!` only silences the compiler. "There's no runtime difference between a non-nullable reference type and a nullable reference type." [S4] So validate at trust boundaries (network payloads, deserialized saves, SDK results) with real checks, not `!`.
- Unity (engine section): Editor-generated projects have no csproj `<Nullable>` toggle; the usual route is `#nullable enable` per file or `-nullable:enable` in a `csc.rsp` [S47, Unverified]. Unity's overloaded `==` on `UnityEngine.Object` means a destroyed object compares equal to null while the C# reference is not null, so `?.` and `??` on Unity objects do not behave like a null check (widely known engine behaviour, not confirmed from Unity docs here) [S47, Unverified].

## 4. Async on the main thread (Unity section)
The single most common senior-level async bug in engine clients is a deadlock or a lost exception, and both come from the same few habits.
- Never block on a task: `.Result` and `.Wait()` on a single-threaded SynchronizationContext deadlock when the awaited continuation needs to post back to that same context. Always `await`. Use `ConfigureAwait(false)` in library code that does not need the main thread. [S5][S6]
- `async void` sends exceptions to the SynchronizationContext that was active at the start, and callers cannot observe completion [S5]. Keep `async void` to top-level event handlers, and wrap their body in a try/catch that logs, because nobody else will see the failure.
- `UnitySynchronizationContext` holds a lock on its queue while it runs messages, so a `lock()` in a main-thread continuation that waits on a thread which itself awaits back to the main thread deadlocks [S7]. Do not hold locks across awaits.
- SDK callbacks (Firebase, store, networking) may arrive on another thread. Marshal to the main thread before touching any Unity object or any Presentation state [S48, Unverified].
- Tie long-running async work to the lifetime of the object that started it (a `CancellationToken` cancelled on destroy or scene unload), because a continuation that resumes after its MonoBehaviour is destroyed is a classic source of `MissingReferenceException` [S48, Unverified].

## 5. Awaitable vs UniTask (Unity section)
- Unity 6 `Awaitable` APIs: `Awaitable.NextFrameAsync()`, `WaitForSecondsAsync()`, `BackgroundThreadAsync()`, `MainThreadAsync()` [S8].
- Continuation rule: "if the method is called from the main thread, it resumes on the main thread. Otherwise it resumes on a .NET ThreadPool thread." Switching back to the main thread resumes on the next Update. Background/main switching is for long-running background work and is "not suitable for taking advantage of multi-core CPUs within a single frame." [S8][S9]
- Community view: Awaitable covers the common cases in Unity 6; UniTask still offers richer cancellation, PlayerLoop timing and zero-allocation features [S10]. If the project already uses one, keep using it; do not introduce a second async library in a story.

## 6. Allocation and hot paths (Unity section)
All Unverified practitioner consensus [S48]; confirm with the profiler before optimizing.
- No LINQ, closures, boxing or string building in `Update`, `LateUpdate` or other per-frame paths.
- Cache component lookups instead of calling `GetComponent` per frame.
- Pool frequently created UI rows, cards, particles and projectiles.
- Use `Span<T>` / `stackalloc` only where profiling shows GC spikes.
- Turn-based and UI-heavy games rarely need more than this; do not add engine-level optimization to a story that did not ask for it.

## 7. Jobs and Burst (Unity section)
- Burst compiles only blittable/unmanaged code: no managed types, strings, exceptions or LINQ [S11].
- Jobs pay off for a large number of small computations; for a handful of iterations multithreading is pointless [S11].
- Burst can compile static code without the job system [S11].
- For deeper Unity performance facts, hand off to the unity-engineer skill.

## 8. Diff grep list
Run these over your own diff before handing to review; each hit needs a reason.
| Pattern | Why it matters |
|---|---|
| `.Result`, `.Wait()`, `GetAwaiter().GetResult()` | Main-thread deadlock [S5] |
| `async void` outside an event handler | Lost exceptions [S5] |
| `lock (` in code that awaits | Sync-context deadlock [S7] |
| `catch (Exception` with no rethrow | Swallowed failure [S3] |
| `!` null-forgiving on external data | Compile-time only [S4] |
| engine or SDK `using` in a domain file | Layer violation (see architecture-and-testing.md) |
| `new`, LINQ, `$"..."` inside `Update` | Per-frame allocation [S48] |
| `Random`, `DateTime.Now`, `Time.time` in domain logic | Non-deterministic tests; inject RNG and clock [S48] |

## 9. Other engines
The research covered C#/.NET and Unity only. For Godot (C# or GDScript), Unreal (C++) or web clients, the principles carry over (never block the main or game thread on I/O, marshal callbacks to it, keep rules code engine-free and deterministic), but take API facts from the project's own docs or the engine's documentation, not from this file.
