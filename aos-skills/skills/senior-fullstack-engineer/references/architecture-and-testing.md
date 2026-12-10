# Architecture and testing
What it is: hexagonal (ports and adapters) layering enforced by assembly boundaries, dependency-injection options, test frameworks and naming, deterministic seams, fail-first practice, and CI for a game client.
When to read it: when tracing a story through the layers, deciding where new code goes, choosing a test level or framework, or touching CI.
Evidence quality: asmdef and clean-architecture facts Via search; VContainer, GameCI and UTF changelog Fetched; the layering rules, seam list and CI shape are Unverified synthesis [S48] and are defaults the project's architecture doc overrides.

## Contents
1. The dependency rule
2. Enforcing it (Unity section)
3. Ports, adapters and the composition root
4. Dependency injection options (Unity section)
5. Design data (ScriptableObjects, Unity section)
6. Which test level for which change
7. Test frameworks and naming
8. Determinism seams
9. Fail-first, done properly
10. CI (GameCI, Unity section)
11. Architecture drift you may find

## 1. The dependency rule
Dependencies point inward. The project's architecture doc (profile, "Source of truth: architecture doc") names the real layers; a common shape is:

| Layer | Holds | May depend on | Must not depend on |
|---|---|---|---|
| Domain | Rules, entities, value objects, pure calculations | nothing (or a tiny shared kernel) | engine, SDKs, I/O, clock, global RNG |
| Application | Use cases, orchestration, state machines, port interfaces | Domain | engine, SDKs |
| Infrastructure | Adapters: persistence, backend SDKs, networking, store | Application, Domain | Presentation |
| Presentation | Scenes, views, input, UI controllers | Application (and Domain types it displays) | Infrastructure internals (resolve ports instead) |
| Backend | Server functions, security rules | its own shared types | client code |

Why: pure Domain and Application code can be tested in plain .NET in seconds without an Editor, and a rules bug found there never needs a device to reproduce. The Domain "should have no references and be pure C#" [S14].

## 2. Enforcing it (Unity section)
- Put each layer in its own assembly definition. With "No Engine References", "Unity does not add references to UnityEditor or UnityEngine when it compiles the assembly." [S12] Once code is in an asmdef, consumers must reference the whole assembly, which forces deliberate dependency decisions [S13].
- A second, stronger guard some projects use: compile the Domain and Application sources into plain .NET test projects, so any engine `using` breaks `dotnet test` [S48]. If the project does this, a new Domain file may need adding to that project's source globs; check how siblings are included.
- A third guard: a grep in the gate for engine or SDK namespaces under the Domain folder. Look for one in the README or gate script before adding your own.

## 3. Ports, adapters and the composition root
Commonly recommended [S48, Unverified]:
- Ports are interfaces owned by the inner layer that needs them (for example a repository, clock, random source, purchase verifier or match transport).
- Adapters in Infrastructure wrap the SDK and translate its types and errors into the port's vocabulary, so Firebase or store exceptions never reach the Domain.
- Every port gets an in-memory or fake adapter for tests. If a story adds a port, it adds the fake too.
- Wiring happens in one place, the composition root (a DI scope, an installer, or a bootstrap scene). A static service locator is tolerable only at that boundary; `Locator.Get<T>()` scattered through gameplay code hides dependencies and defeats test seams. If the project already uses locators set by installers, follow that pattern for consistency [S43] and note the trade-off rather than refactoring inside a story.

Tracing a story end to end means walking this path for every AC: player input → Presentation handler → Application use case → Domain rule → port → adapter → backend (rules/function) → back through the adapter → Application state → Presentation view. Every hop is a place where a test belongs or a failure path exists.

## 4. Dependency injection options (Unity section)
- Unity has no official DI container [S16].
- VContainer: "5-10x faster than Zenject", zero GC allocation during resolve, Unity 2018.4+, UPM git URL pinned at `#1.19.0`; concepts `LifetimeScope`, `IContainerBuilder.Register()`/`RegisterEntryPoint()`, `IStartable`/`IAsyncStartable`, nested child scopes [S15].
- Extenject (the Zenject fork) is less actively maintained; VContainer has a smaller feature surface but is the maintained, performance-oriented choice; Reflex is another lightweight option [S16].
- A hand-written composition root with constructor injection is fine for small games. Do not introduce a container inside a feature story; that is an architecture decision for the project's architecture doc.

## 5. Design data (ScriptableObjects, Unity section)
Commonly recommended [S48, Unverified]: keep tuning and content data in ScriptableObjects or data files so designers can edit it, but do not let the Domain depend on `ScriptableObject`; map assets into plain domain records at load time in Presentation or Infrastructure. Where the project keeps tuning constants in code instead, follow it and hand balance questions to systems-balance-analyst.

## 6. Which test level for which change
| Change | Test level | Why |
|---|---|---|
| Rule, formula, scoring, state transition | Domain unit test, plain .NET | Fastest and deterministic; the spec lives here |
| Use case, orchestration, policy | Application unit test with fake ports | Proves flow and failure handling without I/O |
| Adapter to an SDK or backend | Integration test against an emulator or fake server | SDK behaviour is where surprises live |
| Security rules | Rules unit tests on the emulator (backend-firebase.md) | Rules are code; untested rules are open doors |
| Server function | Emulator test or unit test with mocked store APIs | Money and auth paths need failure cases |
| View, UI controller, serialized field | Engine EditMode smoke test | Catches missing references and null wiring |
| Scene key or build list | Registry test that every declared scene is in the build | A key with no scene is a runtime crash |
| Whole flow across scenes and services | PlayMode or device test, or a documented manual check | Only when a mocking seam exists; otherwise record it in the known-gaps file |

"Tests should be added in the same CL as the production code unless the CL is handling an emergency." [S44]

## 7. Test frameworks and naming
Read the project's test policy first (profile "Tests and gates", CLAUDE.md or AGENTS.md). Many Unity projects run two frameworks side by side, and mixing them is the fastest way to break the build.

| | xunit (plain .NET projects) | NUnit (Unity Test Framework) |
|---|---|---|
| Test attribute | `[Fact]`, `[Theory]` + `[InlineData]` | `[Test]`, `[TestCase]` |
| Setup/teardown | constructor / `IDisposable` | `[SetUp]` / `[TearDown]` |
| Assert | `Assert.Equal(expected, actual)` | `Assert.AreEqual(expected, actual)` or `Assert.That(...)` |
(Attribute names are standard framework facts, not re-fetched [S48, Unverified].)

- Copy a sibling test file from the same folder for usings, namespace and base classes; never add a package just to make a test compile.
- Unity Test Framework 2.0 "removes the previous requirement to keep Edit Mode and Play Mode tests in separate assemblies by introducing the RequiresPlayModeAttribute"; Editor-only assemblies default to Edit Mode and `[RequiresPlayMode(false)]` exempts a test [S17]. The 1.x line tops out at 1.4.6 (2025-02-03), which fixed async EditMode tests and made timeouts apply to the test method only [S18]. Check which line the project's manifest pins before using 2.0 attributes.
- Naming: pick one convention per repo and follow it. `Method_Condition_Result` is common; mirror namespaces in folders [S48].

## 8. Determinism seams
Commonly recommended [S48, Unverified]:
- Every random draw in rules code goes through an injected random source seeded per test; log the seed in the failure message so a failing simulation is replayable.
- Time comes from an injected clock; no `DateTime.Now` or engine time in Domain code.
- Invariant-style tests (a total never exceeds its cap, a deck is always conserved) suit property-based testing (FsCheck for xunit) or seeded simulation loops over thousands of games.
- If the project runs seeded simulations inside its test suite and asserts bands (win rates, lengths), a rule change that moves a band is a design question: stop and hand it to systems-balance-analyst rather than widening the band.

## 9. Fail-first, done properly
Where the project's policy asks for a failing test first (look for "fail-first", "red/green" or TDD in CLAUDE.md, the story template or the tasks file):
1. Write the test against the AC, not against your planned implementation.
2. Run it and see it fail for the right reason: an assertion on the behaviour, not a compile error or a null reference in the test's own setup. A test that fails for the wrong reason proves nothing.
3. Record the failing assertion and output in the story record if the project asks (some projects annotate regression tests with a `fail-first` comment).
4. Implement until it passes, then run the whole suite.
For regressions, the failing test reproduces the bug first. For pure wiring (a serialized field, a scene entry) the "test" is usually an EditMode or registry test that fails while the reference is missing.

## 10. CI (GameCI, Unity section)
- Shape commonly used [S48, Unverified]: job 1 runs `dotnet test` on the plain .NET projects (fast, no licence); job 2 runs Unity EditMode tests only when engine assets or packages changed; PlayMode waits for mocking seams.
- `game-ci/unity-test-runner` inputs: `unityVersion` (default `auto`, read from `ProjectSettings/ProjectVersion.txt`), `testMode` (default `all`), `projectPath`, `githubToken` (creates a check run named by `checkName`, default `Test Results`), `coverageEnabled` (default true), `coverageOptions`, `artifactsPath` (default `artifacts`), `packageMode`, `unityLicensingServer`, `containerRegistryRepository` (`unityci/editor`), `containerRegistryImageVersion` (`3`); runs on node24 [S19].
- Releases: v4.4.0 delegates to `game-ci/cli`; v4.3.2 passes `--shm-size=1025m` because newer editors ask for 1 GiB shared memory and fail against Docker's 64m default, which shows up misreported as a licence failure; v5.0.0-beta.1 is a thin wrapper over `game-ci/cli` [S20]. The release dates on that page look inconsistent; check it before pinning.
- `game-ci/unity-builder`: `targetPlatform` required; `versioning` default `Semantic`; Android signing via `androidKeystoreName`, `androidKeystoreBase64`, `androidKeystorePass`, `androidKeyaliasName`, `androidKeyaliasPass`; `androidExportType` of `androidPackage`, `androidAppBundle` or `androidStudioProject`; `allowDirtyBuild` [S21].
- Licensing secrets: Personal uses `UNITY_LICENSE` (the contents of `Unity_lic.ulf`), `UNITY_EMAIL`, `UNITY_PASSWORD`; Pro/Plus uses `UNITY_SERIAL`, `UNITY_EMAIL`, `UNITY_PASSWORD`; floating licences via `unityLicensingServer` [S22]. These live in CI secrets, never in the repo.
- Some projects run their gate outside the repo (an orchestrator script or a separate pipeline). Find it from the profile's "gate" line before assuming GitHub Actions.

## 11. Architecture drift you may find
Real projects drift: a Presentation assembly that references Infrastructure, locators reached from gameplay code, a Domain type with an engine attribute. When a story brushes against drift, do not fix it silently inside the story (scope creep that reviewers cannot see). Leave it no worse, mention it in the handoff note, and propose a separate item in the project's deferred-work file.
