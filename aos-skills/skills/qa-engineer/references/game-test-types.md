# Game-specific test types: what to hunt and how

What this is: the game-QA layer on top of generic testing: soft-locks, save/load and interruption, state machines, boundaries, pairwise settings, rules correctness, soak and performance, netcode latency presets, monetization and receipts, accessibility, localization, cheating, and how to turn findings into automated checks.
When to read it: when choosing matrix columns and writing charters (workflow step 2), when a charter needs concrete parameters, and at step 5 when proposing automation.
Evidence quality: platform numbers (Play Billing, Unity netcode presets, PICT, Unity Test Framework, Input System) are Fetched from official docs or their GitHub sources; soft-lock, save/load and interruption lists are Via search from QA vendors or fetched from practitioner mirrors, because no primary standard exists for them. See sources.md.

## Contents
1. Soft-locks and dead ends
2. Save, load and persistence
3. Interruption testing
4. State-machine testing
5. Boundaries and equivalence classes
6. Pairwise settings with PICT
7. Rules and mechanics correctness
8. Soak and performance
9. Netcode under latency, jitter and loss
10. Monetization, purchases and receipts
11. Accessibility pass
12. Localization pass
13. Cheating and trust boundaries
14. Turning findings into automated checks

---

## 1. Soft-locks and dead ends

A soft-lock is a state where the game keeps running but the player has no way to progress or leave. Vendor checklists class a soft-lock with no way out as S1 blocker/critical [S17]; practitioner guides list "soft locks trapping players" as a core functional category [S19].

Hunt heuristics (this skill's):
- For every state in every state machine: is there at least one legal action, and is a control for it visible and reachable? A legal action with no visible control is a soft-lock for a player.
- Every screen, overlay and modal: is there a back/exit path? Try the OS back button, Escape, and the pause button on each.
- Zero-resource states: zero currency, zero cards/ammo/lives, empty deck, full inventory. Does the game still offer a way forward?
- Input during transitions: tap, pause, back and double-tap while every animation, fade, scene load and reward sequence plays.
- Modal stacks: open a dialog, then trigger something that opens another. Can both close? Is input underneath blocked, and unblocked afterwards?
- Timers: a turn timer or cooldown that expires at the same moment the player acts.
- Interruption then resume (section 3): the classic soft-lock is a "continue" button that is not restored after a resume.
- Soft-locks can depend on hardware configuration [S18]; if the profile lists several sizes or devices, repeat the worst candidates on each.

## 2. Save, load and persistence

Checklist items from vendors and practitioners: save integrity when the game exits unexpectedly or during critical moments; creating and deleting multiple save files without overwriting or losing progress [S17]; save/load round-trip validation [S19]; console-style save rules covering corruption, full storage and user switching [S22].

Charter set:
- Round trip at every phase: save (or let autosave fire), kill, relaunch, compare every visible value with what was on screen before.
- Kill during the save itself; kill between "reward shown" and "reward persisted". Look for loss and for duplication.
- Fresh device versus veteran: use the profile's "Rigging and state" section (persistence keys, reset recipe) to create both, because many bugs only appear on the first launch or only with an old save.
- Version migration: an old save on the new build (if the profile or history provides old saves).
- Two accounts on one device; sign-out mid-session; the same account on two devices (cloud save conflict).
- Storage full; save when offline then reconnect.
- One-time flags (tutorial seen, story beat shown, first-purchase bonus) across reinstall, account switch and a second playthrough.

## 3. Interruption testing

Mobile interruption cases: incoming calls, notifications, background/foreground changes, app termination, screen locks, Wi-Fi/cellular switching, network loss, low battery or storage; "the key result is whether the player returns to the correct game state" [S18]. Desktop and general: alt-tab, suspend, disconnect [S20]. Console themes (section 3 of platform-compliance.md): suspend/resume, controller disconnect, user switching, connectivity loss, storage full [S22][S45].

Matrix it: rows are the game's phases (from the profile's modes), columns are interruption kinds. When the harness cannot reproduce a real interruption (for example, an Editor cannot receive a phone call), use the nearest simulation the harness documents (stopping and restarting play, domain reload, killing the process) and label the evidence level honestly; see game-playtest-harness.

## 4. State-machine testing

HTSM 6.3 was revised to emphasise state-based testing [S1]; flow testing means "connected sequences without system resets" [S2].

Method:
1. Enumerate each state machine: turn phases, match lifecycle, menu navigation graph, purchase flow, connection states, tutorial steps. Read the code or docs for the state list rather than inferring it from the screen.
2. Build a state × event table. Events include every player intent, timer expiry, network message, pause/resume and app kill.
3. Test every legal transition once and every illegal one at least once: out-of-order intents, intents for the wrong player or seat, double submit, intent during a transition, intent after game over.
4. Test flows that chain states without resetting: a whole match, then a second match without relaunch, then a different mode. Static state left over from the previous flow is a common cause of wrong-branch bugs.
5. For every terminal state, check it is reached exactly once (end-of-game handlers that fire twice produce double rewards and double stats).

## 5. Boundaries and equivalence classes

Domain testing: "analyze and test data boundaries and combinations" [S2]. Pick values at, just below and just above each boundary, plus one representative per equivalence class. Game boundary kinds:

| Kind | Values to try |
|---|---|
| Win/score targets | target - 1, target, target + 1; overshoot by a large amount |
| Resources | 0, 1, exact price, price - 1, maximum, maximum + 1 (overflow) |
| Health/damage | 1 HP, 0 HP, overkill, simultaneous death of both sides |
| Levels and caps | level 1, cap - 1, cap, attempt beyond cap |
| Player counts | minimum, maximum, and each count in between if rules change per count |
| Collections | empty, one, full, full + 1 (offer pools smaller than the number of offers) |
| Time | timer at 0, timer expiring on the same frame as input, very long idle |
| Text | empty name, 1 character, maximum length, maximum + 1, emoji, right-to-left, markup or rich-text tags, zero-width characters |
| Progression indices | first and last level/stage/circuit; "next" after the last |

Take the actual boundary values from the profile's source-of-truth docs or from the code constants; the matrix should name them.

## 6. Pairwise settings with PICT

When settings multiply (mode × player count × difficulty × rules variant × platform), full factorial is infeasible and the CT-GaMe syllabus itself calls exhaustive combination testing impossible [S16]. Microsoft PICT generates pairwise test configurations covering every pair of parameter values rather than every combination; the model file is one `Parameter: value, value, ...` line per parameter, with constraints documented in `doc/pict.md` [S48].

Example model (generic):
```
Mode:        Solo, Online, Tutorial
Players:     2, 3, 4
Difficulty:  Easy, Normal, Hard
Variant:     Standard, House
Orientation: Portrait, Landscape
IF [Mode] = "Tutorial" THEN [Players] = 2;
```
Run `pict model.txt` to get rows; each row is a test configuration. Use the rows as matrix rows for a settings charter, and as parameters for a data-driven automated test. If PICT is not installed, the same idea can be done by hand for 3–4 parameters: make sure every pair of values appears in at least one row.

## 7. Rules and mechanics correctness

- Separate core mechanics (actions) from meta mechanics (progression, rewards, economy) when scoping [S16].
- Whenever a number is on screen, compute it yourself from the inputs and the rules source, and compare. "Displayed number equals applied number" catches a large class of bugs: tooltip versus engine, preview versus result, bar delta versus damage log.
- Claims testing: collect every claim (tooltips, rules screens, store copy, patch notes, specs) and test each one.
- If the project keeps reference vectors or canonical examples (profile "Source of truth" or "Tests and gates"), check which cases are missing and propose them.
- Look for order-of-operations and stacking effects: two modifiers applied in the other order, the same effect twice, an effect that redirects points or damage to another player.

## 8. Soak and performance

Practitioner guides list soak tests as "24–72 hour stability runs" and name memory leaks that crash after extended play [S19]; pre-launch QA looks for freezes after extended sessions and crashes during transitions [S18]. An agent session usually cannot run 24 hours; run the longest loop the time box allows (for example, N full matches or runs back to back without relaunch), record memory and error counts at the start, middle and end, and report the soak as partial with its actual duration.

Performance numbers to compare against are platform rules, in platform-compliance.md (Android core app quality: frames every 16 ms and feedback if loading takes more than two seconds [S39]; Play games guidelines FPS targets [S40]). Apple asks that apps not "rapidly drain battery, generate excessive heat, or put unnecessary strain on device resources" [S24]. Record measured values in a table; do not guess them.

## 9. Netcode under latency, jitter and loss

Engine-specific: Unity (Netcode for GameObjects / Unity Transport). The principles transfer to any engine.

Unity's multiplayer docs recommend test values of 100–150 ms latency with 5–10% packet loss for desktop and 200–300 ms with 5–10% loss for mobile, and say to "test at 100ms, 200ms, 500ms, even 1000ms and potentially higher to make sure that we don't have weird race conditions"; testing "purely with added delay and no packet loss and jitter is unrealistic"; jitter exposes interpolation and buffering weaknesses and packet loss exposes unreliable-messaging logic [S49]. A Unity forum answer instead suggests a 50 ms / 10 ms jitter desktop baseline, doubled for mobile [S51]; the two sources disagree, so use the official docs' values for the grid and treat the forum values as an extra low-latency row.

Unity Network Simulator (requires Netcode for GameObjects 1.1.0+, Unity Transport 2.0.0+, Multiplayer Tools 1.1.0+, Unity 2022.2+) exposes packet delay, jitter, loss percentage and loss interval, plus disconnect, lag spike and scripted scenarios; presets [S50]:

| Preset | Delay (ms) | Jitter (ms) | Loss |
|---|---|---|---|
| Home Fiber | 10 | 1 | 0% |
| Home Broadband | 32 | 12 | 2% |
| Congested | 50 | 50 | 1% |
| Home Satellite | 100 | 10 | 0% |
| Mobile 5G | 30 | 20 | 4% |
| Mobile 3G | 360 | 30 | 7% |
| Mobile 2G | 520 | 50 | 7% |

OS-level tools named by the same docs: Clumsy (Windows), Network Link Conditioner (macOS/iOS), dummynet/dnctl/pfctl (macOS) [S49].

Charters: disconnect mid-turn and reconnect; host leaves (host migration or clean end); both players act at the same instant; lag spike during a scoring or reward sequence; reconnect after the other side has advanced; mismatched builds. Check for desync by comparing the full visible state on both clients after each step.

## 10. Monetization, purchases and receipts

Never use real money. The profile's "Engine and launch > money" line says how purchases behave in the test build; if it is empty, stop and ask before touching any store flow.

**Google Play Billing testing** [S33]:
- License testers get test instruments: always approves, always declines, slow card that approves or declines after a few minutes, and approves then charges back.
- Test purchases must be acknowledged within 3 minutes (one-time) or 5 minutes (subscriptions) or they are refunded automatically. An unacknowledged grant that silently refunds is a classic bug.
- Accelerated renewals: 1 week and 1 month renew every 5 minutes, 3 months every 10, 6 months every 15, 1 year every 30, at most 6 renewals; account hold 10 minutes, free trial 3, grace period 5.
- Play Billing Lab can change country and accelerate subscription state transitions.
- Occasionally test with a non-license-tester account so the app does not depend on test-only behaviour.
- Documented manual scenarios: declined slow card, then restart, then verify nothing was granted; approved slow card, then wait, then verify the grant.

**Apple** [S29][S30][S31][S32]:
- The sandbox supports Sandbox Apple Accounts, accelerated renewals, interrupted purchases, Ask to Buy, refunds, billing retry and Family Sharing [S29].
- StoreKit Testing in Xcode tests locally from a configuration file with simulated failures, refunds, interrupted purchases, Ask to Buy and adjustable renewal rates, without the sandbox [S30].
- The App Store Server API returns JWS-signed transactions and the legacy `verifyReceipt` endpoint is deprecated in its favour [S31]; forum and vendor summaries say verifyReceipt keeps working until an end-of-life date that has not been announced [S32]. A server that still calls verifyReceipt is a risk to note, not a current failure.

**Checks for any store** (this skill's list):
- Grant exactly once: double-tap buy, kill during purchase, relaunch, restore. Count the currency or entitlement before and after.
- Nothing granted on decline, cancel or pending; a pending purchase that later approves is granted after relaunch.
- Refund or chargeback revokes where the design says it should.
- Restore purchases works on a fresh install and on a second device.
- Buying something already owned; equipping something not owned; buying with insufficient soft currency.
- Price shown is the store's localized price, not a hard-coded string.
- Randomized paid items disclose odds before purchase (Apple 3.1.1 [S24]; Google Play policy [S34]).
- The store description and screenshots say which items need extra purchases (Apple 2.3.2 [S24]).
- Server-side validation exists where the design says wallets or entitlements are server-owned; a client that can grant itself currency is a security finding (section 13).

## 11. Accessibility pass

QA runs a walkthrough; the exact numbers (contrast ratios, target sizes, text floors) are owned by art-director and senior-ux-engineer, so cite their standards rather than inventing thresholds.

- Game Accessibility Guidelines (GAG): tiered Basic / Intermediate / Advanced across motor, cognitive, vision, hearing, speech and general [S52]. Basic-tier items quoted by third parties include: allow controls to be remapped/reconfigured; ensure no essential information is conveyed by a fixed colour alone; ensure no essential information is conveyed by sounds alone; offer a wide choice of difficulty levels; ensure that all settings are saved/remembered; provide high contrast between text/UI and background; ensure all areas of the UI can be accessed using the same input method as the gameplay [S53].
- Xbox Accessibility Guidelines v3.2 (June 2023, latest version confirmed in research) has 23 guidelines: 101 text display, 102 contrast, 103 additional channels for visual and audio cues, 104 subtitles and captions, 105 audio accessibility, 106 screen narration, 107 input, 108 game difficulty options, 109 objective clarity, 110 haptic feedback, 111 audio description, 112 UI navigation, 113 UI focus handling, 114 UI context, 115 error messages and destructive actions, 116 time limits, 117 visual distractions and motion settings, 118 photosensitivity, 119 speech-to-text/text-to-speech chat, 120 communication experiences, 121 accessible feature documentation, 122 accessible customer support, 123 mental health best practices [S54]. XAG "can serve as a checklist for test teams" but is not meant to validate legal or compliance requirements [S54]; version 3.0 was released 9 May 2022 [S55].
- QA-shaped checks: every setting persists across relaunch; colour-only and sound-only signals; time limits that cannot be extended; destructive actions without confirmation (XAG 115); focus order and focus visibility with a controller or keyboard (XAG 112–113).

## 12. Localization pass

CT-GaMe localisation defect classes: translation accuracy, format compliance (dates, currencies) and cultural sensitivity [S16]. Console cert reviews check text rendering across character sets [S45].

Checks: every locale the profile lists at the smallest supported size (truncation, overflow, overlap); missing-glyph boxes for non-Latin scripts; hard-coded strings that do not change with the locale; number, date and currency formats; string concatenation that breaks grammar; store metadata in each locale. If the project has no localization, record the column as n/a with the reason, because the absence is itself useful to release-triage.

## 13. Cheating and trust boundaries

CT-GaMe lists fraudulent in-game gains as a game-specific risk [S16]. Checks: which values does the client decide that the server should (currency, rewards, match results)? Can a save file or local preference be edited to grant items? Can a display name inject markup (rich-text tags) or impersonate another player? Are replayed or duplicated network messages rejected? Log what you find; the fix design belongs to senior-fullstack-engineer.

## 14. Turning findings into automated checks

HTSM treats automatic checking as one technique among nine [S2]; the SBTM convert step promotes interesting reproduced paths to automated regression [S68]. No authoritative source ranks what to automate in games; the split below is this skill's inference from those two ideas and from tooling limits.

**Automate** (deterministic, cheap to assert, likely to regress): rules and scoring; state-machine transitions, including the illegal ones you found; save/load round-trip and migration; boundary values from section 5; pairwise settings rows from section 6; input-binding tests; purchase entitlement state machine against a fake or sandbox store; build-list and scene-registry invariants; a web-build smoke test that loads and reaches the main menu.

**Keep exploratory** (judgement or environment dependent): soft-lock hunting, device interruptions, netcode under presets, localization layout, accessibility walkthroughs, store-review dry runs, long soak.

**How to write a proposal.** For each automatable finding, give: the test level (pure logic unit, engine edit-mode, engine play-mode, end-to-end); the file it belongs next to (copy a sibling test in the same folder); a name in the project's convention; the fail-first assertion that fails on the current build and passes after the fix; and which suite and gate from the profile's "Tests and gates" would run it. Use only the test frameworks the project already has, because adding a framework or package to make a test compile creates a second problem; if no suitable suite exists, say so and hand the gap to senior-fullstack-engineer.

### Engine-specific: Unity
- Unity Test Framework 1.4.6 (Unity 2019.4+) runs Edit Mode and Play Mode tests [S60]. Edit Mode tests run only in the Editor; Play Mode tests run as coroutines when marked `[UnityTest]`, in the Editor or in a player; prefer NUnit `[Test]` over `[UnityTest]` unless frames must pass [S61].
- CLI: `-runTests`, `-batchmode`, `-testPlatform` (EditMode, PlayMode or a build target), `-testResults` (NUnit XML), `-testFilter`, `-testCategory`, `-assemblyNames`; there is no common definition for exit codes, so read the XML [S62]. Detailed CLI and CI practice belongs to unity-engineer.
- Input System tests: `InputTestFixture` gives each test a blank Input System; add devices with `InputSystem.AddDevice<T>()` and drive them with `Press`, `Release`, `PressAndRelease`, `Set` and `Trigger`; override the fixture's `Setup()`/`TearDown()` rather than using NUnit `[SetUp]`/`[TearDown]` in a subclass; register custom layouts manually; the test assembly references `Unity.InputSystem` and `Unity.InputSystem.TestFramework` [S63]. Inside `[UnityTest]`, these calls are processed on the player loop, not immediately [S64].
- GameCI `game-ci/unity-test-runner@v4`: `testMode` All (default, runs PlayMode and EditMode), PlayMode, EditMode or Standalone (explicit only); `githubToken` adds PR check runs [S65].

### Engine-specific: web builds (Playwright)
To Playwright a WebGL game is just a canvas with no specific support [S67]. Click by position relative to the canvas; wait on an explicit readiness signal rather than a fixed timeout; screenshot comparison tolerances of about `maxDiffPixelRatio` 0.01 for 2D canvas and 0.02 for WebGL, because pixel assertions are unreliable [S66].

### Other engines
Godot and Unreal automation entry points are in game-playtest-harness (engines reference). The proposal shape above is the same.

---

## 15. Game-only guidance moved from SKILL.md

Read this section when the project is a game. It holds the parts of the QA role that only apply to games; SKILL.md keeps the general method.

### Genre expertise
Before you test, read the rules source the profile names until you can compute any score, damage or reward by hand. Most wrong-number bugs are visible only to someone who knows the right number.

### Playtest profile and harness
Read in this order when a game playtest profile exists:
1. **game-playtest-harness** (SKILL.md, then its references as it directs). It tells you how to reach and drive the build, and how evidence is labelled.
2. **The playtest profile** (`.claude/playtest-profile.md`). Sections this skill leans on:
   - *Modes and surfaces*: the game map. These become the rows of your matrix.
   - *Engine and launch*: driver, sizes, accounts and **money** (how purchases behave in the test build). If the money line is empty, do not touch any store flow until someone fills it in. A QA pass must never spend real money.
   - *Rigging and state*: rigged scenarios, persistence keys and the reset recipe, needed for fresh-device versus veteran states and short repro paths.
   - *Tests and gates*: the suites and frameworks that exist. Automation proposals must fit these.
   - *Source of truth*: rules docs, specs, tooltips, style guide, known-gaps file and prior audits. These are your Claims and History oracles and the IDs you must re-verify.
   - *Report conventions*: report folder and naming, ID prefix, severity vocabulary.
   If a section is empty, discover it (the harness explains how) or ask. Never guess a project fact.
Do not restate harness rules here; load the harness first.

Report shell (header, evidence levels, verdicts on prior audits, coverage section) comes from game-playtest-harness. The report folder and naming come from the profile.

### Game matrix columns
Add sound, controllers, netcode or monetization columns when the game has them. Use the ISTQB CT-GaMe chapters (mechanics, graphics, sound, levels, controllers, localization) to check the matrix has no missing column. Split mechanics into core (actions) and meta (progression, rewards, economy), because meta mechanics hide the double grants and dead ends [S16].

### Game risk classes
- Soft-locks with no way out are blockers [S17].
- Save integrity under unexpected exit and interruption-then-resume are standard game QA categories [S17][S18][S19].
- Settings combinations call for pairwise rather than full-factorial coverage [S48].
- Netcode needs latency, jitter and loss together [S49].
- Purchases need sandbox scenarios such as the acknowledgement window and declined slow cards [S33][S29].
- Store rules turn some defects into release blockers [S24][S36].

### Game automation tools
Engine-labelled facts: Unity Test Framework for Edit Mode and Play Mode tests [S60][S61][S62]; Unity Input System test fixtures [S63][S64]; GameCI test runner [S65]; Playwright for web builds of a game (see web-test-types.md section 12, and canvas or WebGL notes [S66][S67]). If none of these fits the project, say so and hand it to senior-fullstack-engineer or unity-engineer.

### Game handoffs
Log these in the "Handed off" appendix:
- whether it is fun, well paced or satisfying: **game-playtester**;
- whether numbers are balanced or an economy is exploitable by design: **systems-balance-analyst** (a displayed number that disagrees with the spec or the engine is still yours);
- tone, voice and quality of writing: **narrative-designer** (missing, placeholder, truncated or untranslated text is still yours);
- exact visual and contrast standards: **art-director**;
- whether a mechanic is well designed: **game-mechanics-designer**;
- engine configuration: **unity-engineer**.

### Game compliance
When a store or console release is in the mission, run the pre-submission dry run in `platform-compliance.md` section 5 and log each violation with its rule and a cert-blocker flag.

### Game example of a good finding
"QA-12 (S1) Pausing during the level-complete fanfare leaves no active control (soft-lock). Repro 5/5 on build 3f9c2a1, 390x844, guest account, from a fresh install: finish level 1, press Pause while the fanfare plays, press Resume. Expected: the results panel with Continue (flow doc). Actual: no panel, input and OS back do nothing. Oracle: Product (every other end-of-level path shows the panel) and Claims (flow doc). Evidence: two screenshots, console clean. Isolation: pausing before or after the fanfare works (0/5). Sibling: boss-defeat fanfare has the same bug (QA-13). Automation: play-mode test next to the results-flow tests, fail-first 'after pause and resume the results panel is active within 3 s'."

## 16. Game prompts moved from htsm-and-oracles.md and bug-report-template.md

Read this section when the project is a game. The general references now carry web and service examples; these are the game versions, kept so nothing is lost.

### SFDIPOT game prompts (HTSM element to game prompt)
- **Structure:** scenes and levels in the build list; asset references that can be missing; config and data tables; build size; dev-only menus or debug overlays leaking into release.
- **Function:** every rule and score calculation; turn order; win and lose conditions; boot and quit; audio and video playback; error dialogs; what the game does when a service is down.
- **Data:** save files and player prefs; currency and inventory counts; names (empty, very long, unicode, markup); seeds; default settings; data created, migrated and deleted.
- **Interfaces:** every screen and control; OS back button and gestures; platform SDKs (store, auth, analytics, ads); cloud save; share sheets.
- **Platform:** devices, aspect ratios, notches, controllers, GPU tiers; OS versions; engine version and packages; third-party services.
- **Operations:** first-time player versus veteran; offline; low storage; the wrong way to play (spam taps, quit mid-turn); speedrun and exploit paths; very long sessions.
- **Time:** input during animations and transitions; frame-rate changes; turn clocks expiring at the same moment as an action; network latency; two players acting at once.

### Quality criteria game prompts
- **Capability:** every rule implemented; every displayed number equals the applied number.
- **Reliability:** crashes, hangs, soft-locks, save corruption, recovery after interruption.
- **Usability:** tutorial reaches every mechanic; controls reachable; GAG/XAG items (sections 11 and this file's references).
- **Charisma:** note and hand off to game-playtester and art-director.
- **Security:** client-trusted currency, tampered saves, account switching, privacy disclosures.
- **Scalability:** max players, max inventory, long sessions, memory growth.
- **Compatibility:** old saves on new builds; OS versions; controllers; install size.
- **Performance:** load times, frame pacing, input latency, battery and heat.
- **Installability:** fresh install, update over an old install, reinstall with cloud save.
- **Development:** can a bug be reproduced (seeds, logs, rigged states)? Are strings externalised?

### Technique game uses
- Function: each control and rule once, correct result.
- Domain: score targets, resource 0/1/max, player counts, settings pairwise.
- Stress: tap spam, max entities, soak runs, low memory.
- Flow: play a whole run or match without restarting; mode A then mode B without relaunch.
- Scenario: a returning player with an old save buys an item offline.
- Claims: tooltips, store description, patch notes, rules doc.
- User: hand off to game-playtester for feel; use for FTUE confusion.
- Risk: soft-locks, double grants, desyncs.
- Automatic checking: rules vectors, save round-trips, pairwise settings (section 14).
- State-transition pass: turn phases, match lifecycle, purchase flow, connection states (section 4).

### ISTQB CT-GaMe cross-check
ISTQB's Certified Tester Game Testing syllabus v1.0.1 is the only formal game-testing syllabus found; its chapters are: specificity of game testing, game mechanics, graphics, sound, game levels, controllers, localisation [S15]. A fetched summary adds [S16]:
- Game-specific risks: fraudulent in-game gains, dependence on subjective player reception, multiplatform issues, difficulty predicting mechanic complexity.
- Core mechanics (the gameplay actions) versus meta mechanics (progression, rewards, economy). Scope charters by this split; meta mechanics are where double grants and dead-end progression hide.
- Graphics defects range from visual tearing to incorrect hitbox detection; sound defects include misplaced audio sources and sync failures; level testing covers geometry, objects, lighting, progression logic and balance; controller testing covers compatibility, ergonomics and button mapping; localisation covers translation, date and currency formats and cultural sensitivity.
- Exhaustive combination testing is impossible; the syllabus teaches prioritisation and defect grouping.
If the game has sound and no column or charter touches sound, the plan has a hole.

### FEW HICCUPPS game examples
- Familiarity: double-grant on a double-tapped confirm.
- Explainability: score jumps with no visible reason.
- World: published tabletop rules for the game's card or board game; physics that contradict the art.
- History: worked last build; prior audit marked it fixed.
- Image: placeholder text, offensive auto-generated names.
- Comparable products: every other game in the genre lets you pause here.
- Claims: tooltip says x1.5, damage is x1.25.
- User expectations: back button quits the whole match without a prompt.
- Product: one screen rounds down, another rounds up.
- Purpose: a purchase flow that makes buying impossible.
- Statutes: loot box without odds disclosure (platform-compliance.md).
- Standards: accessibility guideline, platform button mapping.

### Game charters
- Explore the pause menu with input during every transition animation to discover states with no active control.
- Explore save/resume with app kills at each turn phase to discover progress loss or duplicated rewards.
- Explore the shop with zero, exact-price and maximum currency to discover boundary errors in debit and grant.

### Tester stance brief (game)
"Test like a player, an adversary, and a speedrunner: follow the intended path, then actively try to break sequence, economy, and physics", and cover platforms, input devices, save states, localisation and interrupted-flow cases (alt-tab, suspend, disconnect) deliberately [S20].
- Speedrunner: skip, sequence-break, exploit, repeat a reward loop.

### Game bug-report anchors and fields
- Rubric anchors (S1 Blocker): crash; hang; soft-lock; save loss or corruption; purchase charged but not granted, or granted twice; security hole in currency or accounts; store-policy violation.
- Rubric anchors (S2 Major): wrong score, damage, rule or winner; reward not given; mode unreachable; desync in multiplayer.
- Title example: "Build 4471, PS5: crash when dodging during the boss intro cutscene, 10/10, dump and video attached" [S19].
- Preconditions: save, seed, rigged scenario from the profile, settings, network preset. Reset recipe from the profile.
- Evidence level: as defined by game-playtest-harness; in-game reporters that capture build, log, screenshot and save [S19].
- Cert blocker: see platform-compliance.md.
- Game example finding: the QA-12 fanfare example in section 15.
