# Architecture and testing
What it is: hexagonal (ports and adapters) layering enforced by module boundaries, the composition root, test levels, test naming, deterministic seams, fail-first practice, and CI shape, for any stack.
When to read it: when tracing a story through the layers, deciding where new code goes, choosing a test level or framework, or touching CI.
Evidence quality: the layering rules, seam list and CI shape are Unverified synthesis [S48] and are defaults the project's architecture doc overrides. The Unity and .NET facts that were checked (assembly enforcement, DI containers, test frameworks, GameCI) moved to csharp-and-unity.md sections 10 to 13 with their original labels.

## Contents
1. The dependency rule
2. Enforcing it
3. Ports, adapters and the composition root
4. Design data
5. Which test level for which change
6. Test frameworks and naming
7. Determinism seams
8. Fail-first, done properly
9. CI shape
10. Architecture drift you may find

## 1. The dependency rule
Dependencies point inward. The project's architecture doc (profile, "Source of truth: architecture doc") names the real layers; a common shape is:

| Layer | Holds | May depend on | Must not depend on |
|---|---|---|---|
| Domain | Rules, entities, value objects, pure calculations | nothing (or a tiny shared kernel) | frameworks, engines, SDKs, I/O, clock, global RNG |
| Application | Use cases, orchestration, state machines, port interfaces | Domain | frameworks, SDKs |
| Infrastructure | Adapters: persistence, backend SDKs, networking, third-party services | Application, Domain | Presentation |
| Presentation | Screens, views, pages or scenes, input, UI controllers | Application (and Domain types it displays) | Infrastructure internals (resolve ports instead) |
| Backend | Server functions, access rules | its own shared types | client code |

Why: pure Domain and Application code can be tested in plain unit tests in seconds, without a browser, device or running app, and a rules bug found there never needs a device to reproduce. The Domain "should have no references and be pure C#" [S14].

## 2. Enforcing it
- Put each layer in its own module boundary (a package, project or assembly). Where the toolchain can forbid references to the framework or engine, turn that on so a violation fails the build. Unity's assembly setting is in csharp-and-unity.md section 10.
- A second guard: compile the Domain and Application sources into a test project that has no framework or engine references (for example a plain .NET test project), so any forbidden import breaks that build [S48]. If the project does this, a new Domain file may need adding to that project's source globs; check how siblings are included.
- A third guard: a grep in the gate for framework, engine or SDK namespaces under the Domain folder. Look for one in the README or gate script before adding your own.

## 3. Ports, adapters and the composition root
Commonly recommended [S48, Unverified]:
- Ports are interfaces owned by the inner layer that needs them (for example a repository, clock, random source, payment verifier or message transport).
- Adapters in Infrastructure wrap the SDK or service and translate its types and errors into the port's vocabulary, so SDK exceptions never reach the Domain.
- Every port gets an in-memory or fake adapter for tests. If a story adds a port, it adds the fake too.
- Wiring happens in one place, the composition root (a DI container scope, a startup module, or in a game a bootstrap scene or installer). A static service locator is tolerable only at that boundary; a locator call scattered through business code hides dependencies and defeats test seams. If the project already uses locators set by startup code, follow that pattern for consistency [S43] and note the trade-off rather than refactoring inside a story.
- A hand-written composition root with constructor injection is fine for small projects. Do not introduce a DI container inside a feature story; that is an architecture decision for the project's architecture doc. Container facts for Unity: csharp-and-unity.md section 11.

Tracing a story end to end means walking this path for every AC: input → Presentation handler → Application use case → Domain rule → port → adapter → backend (rules or function) → back through the adapter → Application state → Presentation view. Every hop is a place where a test belongs or a failure path exists.

## 4. Design data
Keep tuning and content data out of the Domain: load it into plain domain records at the edge (Presentation or Infrastructure). Where the project keeps tuning constants in code instead, follow it and hand balance questions to the owner of the numbers. Unity's ScriptableObject route is in csharp-and-unity.md section 11.

## 5. Which test level for which change
| Change | Test level | Why |
|---|---|---|
| Rule, formula, scoring, state transition | Domain unit test, no framework | Fastest and deterministic; the spec lives here |
| Use case, orchestration, policy | Application unit test with fake ports | Proves flow and failure handling without I/O |
| Adapter to an SDK or service | Integration test against an emulator or fake server | SDK behaviour is where surprises live |
| Access rules | Rules tests on an emulator or test harness (backend-firebase.md section 4 for Firebase) | Rules are code; untested rules are open doors |
| Server function | Emulator test or unit test with mocked store APIs | Money and auth paths need failure cases |
| View, UI controller, bound control | Component or UI smoke test | Catches missing references and null wiring |
| Wiring key, route or registration | Registry test that every declared key resolves to a target | A key with no target is a runtime crash (games: game-client.md section 1) |
| Whole flow across screens and services | End-to-end test or device test, or a documented manual check | Only when a mocking seam exists; otherwise record it in the known-gaps file |

"Tests should be added in the same CL as the production code unless the CL is handling an emergency." [S44]

## 6. Test frameworks and naming
Read the project's test policy first (profile "Tests and gates", CLAUDE.md or AGENTS.md). Some projects run two frameworks side by side, and mixing them is the fastest way to break the build. Framework names per stack: csharp-and-unity.md section 12 for .NET and Unity.
- Copy a sibling test file from the same folder for usings, namespace and base classes; never add a package just to make a test compile.
- Naming: pick one convention per repo and follow it. `Method_Condition_Result` is common; mirror namespaces in folders [S48].

## 7. Determinism seams
Commonly recommended [S48, Unverified]:
- Every random draw in rules code goes through an injected random source seeded per test; log the seed in the failure message so a failing simulation is replayable.
- Time comes from an injected clock; no ambient clock (`DateTime.Now`, `Date.now()`, an engine's frame time) in Domain code.
- Invariant-style tests (a total never exceeds its cap, a deck is always conserved) suit property-based testing (for example FsCheck for xunit) or seeded simulation loops over thousands of runs.
- If the project runs seeded simulations inside its test suite and asserts bands, a rule change that moves a band is a design question: stop and ask the owner of the numbers rather than widening the band (games: game-client.md section 2).

## 8. Fail-first, done properly
Where the project's policy asks for a failing test first (look for "fail-first", "red/green" or TDD in CLAUDE.md, the story template or the tasks file):
1. Write the test against the AC, not against your planned implementation.
2. Run it and see it fail for the right reason: an assertion on the behaviour, not a compile error or a null reference in the test's own setup. A test that fails for the wrong reason proves nothing.
3. Record the failing assertion and output in the story record if the project asks (some projects annotate regression tests with a `fail-first` comment).
4. Implement until it passes, then run the whole suite.
For regressions, the failing test reproduces the bug first. For pure wiring (a missing reference, a route entry, a bound control) the "test" is usually a component or registry test that fails while the reference is missing.

## 9. CI shape
- Commonly used shape [S48, Unverified]: a fast job runs the plain unit tests with no special licence or heavy setup; heavier jobs (engine tests, browser tests, device builds) run only when their inputs change.
- Engine- and tool-specific CI details (Unity: csharp-and-unity.md section 13) belong to the project's stack, and the project's own CI config beats this shape.
- Some projects run their gate outside the repo (an orchestrator script or a separate pipeline). Find it from the profile's "gate" line before assuming GitHub Actions.
- CI secrets (licences, signing keys, service accounts) live in the CI provider's secret store, never in the repo.

## 10. Architecture drift you may find
Real projects drift: a view layer importing storage code, service locators reached from business code, a Domain type with a framework attribute. When a story brushes against drift, do not fix it silently inside the story (scope creep that reviewers cannot see). Leave it no worse, mention it in the handoff note, and propose a separate item in the project's deferred-work file.
