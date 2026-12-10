# HTSM, oracles and session-based testing for game QA

What this is: the coverage guidewords (HTSM 6.3: project environment, SFDIPOT product elements, quality criteria, technique families), the FEW HICCUPPS oracles that make an observation a bug, and the SBTM charter/session/debrief wrapper, each translated into game terms.
When to read it: while building the coverage matrix and charters (workflow step 2), and whenever you are unsure whether something you saw is a bug.
Evidence quality: Bach's HTSM 6.3 PDF, Bolton's post and the SBTM paper were not fetchable; the lists come from fetched GitHub mirrors [S2][S3][S7][S11] and search summaries [S1][S5][S9]. Sub-item wording may differ slightly from the originals; the structure is consistent across all copies.

## Contents
1. HTSM in one paragraph
2. Project environment: the recon questions
3. Product elements (SFDIPOT) with game prompts
4. Quality criteria with game prompts
5. Technique families and where each pays off in games
6. The ISTQB CT-GaMe taxonomy as a cross-check
7. FEW HICCUPPS oracles
8. Session-based test management: charters, sessions, debriefs
9. Tester stances

---

## 1. HTSM in one paragraph

The Heuristic Test Strategy Model is "a set of guideword heuristics designed to help you think better about test strategy" with four areas: project environment, product elements, quality criteria and test techniques [S1]. The current version is 6.3 (2 December 2024), which the author says emphasises state-based testing and adds material on boundaries [S1]. The guidewords are prompts, not a checklist: each one should make you ask "what could go wrong here in this game?" and produce rows or columns for the matrix. SFDIPOT ("San Francisco Depot") grew from the older SFDPO list with Interfaces and Time added [S4].

## 2. Project environment: the recon questions

HTSM's project-environment factors are Mission, Information, Developer Relations, Test Team, Equipment & Tools, Schedule, Test Items and Deliverables [S2]. In a game QA pass, answer them from the playtest profile before planning:

| Factor | Question to answer | Where the answer usually is |
|---|---|---|
| Mission | Why this pass? Release candidate, one feature, regression after a fix, cert dry run? | The request; profile "Source of truth" |
| Information | Which specs, rules docs, tooltips and store copy make claims you can test? | Profile "Source of truth" (product docs, story bible, style guide) |
| Developer relations | Who fixes, and what report shape do they read? | Profile "Report conventions" |
| Test team | Which sibling audits run alongside (fun, narrative, art)? | Prior audits in the profile |
| Equipment & tools | How the build is driven, which sizes/devices, network simulator, sandbox store | Profile "Engine and launch"; game-playtest-harness |
| Schedule | Time-box for the pass; how many sessions fit | The request |
| Test items | Which build/commit; which modes are in scope | Profile "Modes and surfaces" |
| Deliverables | Report path and ID prefix | Profile "Report conventions" |

## 3. Product elements (SFDIPOT) with game prompts

Sub-items from the HTSM mirror [S2]; game prompts are this skill's translation.

| Element | HTSM sub-items [S2] | Game prompts |
|---|---|---|
| **S**tructure | code, hardware, non-executable files, collateral | Scenes/levels in the build list; asset references that can be missing; config and data tables; build size; dev-only menus or debug overlays leaking into release |
| **F**unction | application functions, calculations, time-related, transformations, startup/shutdown, multimedia, error handling, interactions, testability | Every rule and score calculation; turn order; win/lose conditions; boot and quit; audio/video playback; error dialogs; what the game does when a service is down |
| **D**ata | input, output, preset, persistent, sequences/combinations, cardinality, big/little, noise, lifecycle | Save files and player prefs; currency and inventory counts; names (empty, very long, unicode, markup); seeds; default settings; data created, migrated, deleted |
| **I**nterfaces | user, system, API/SDK, import/export | Every screen and control; OS back button and gestures; platform SDKs (store, auth, analytics, ads); cloud save; share sheets |
| **P**latform | external hardware, external software, internal components | Devices, aspect ratios, notches, controllers, GPU tiers; OS versions; engine version and packages; third-party services |
| **O**perations | users, environment, common use, disfavored use, extreme use | First-time player vs veteran; offline; low storage; the "wrong" way to play (spam taps, quit mid-turn); speedrun and exploit paths; very long sessions |
| **T**ime | input/output timing, fast/slow, changing rates, concurrency | Input during animations and transitions; frame-rate changes; timers and turn clocks expiring at the same moment as an action; network latency; two players acting at once |

## 4. Quality criteria with game prompts

HTSM 6.3 criteria as restated by a fetched secondary source [S3]; prompts are this skill's.

| Criterion | Sub-criteria [S3] | Game prompts |
|---|---|---|
| Capability | Sufficiency, Correctness | Every rule implemented; every displayed number equals the applied number |
| Reliability | Robustness, Error Handling, Data Integrity, Safety | Crashes, hangs, soft-locks, save corruption, recovery after interruption |
| Usability | Learnability, Operability, Accessibility | Tutorial reaches every mechanic; controls reachable; GAG/XAG items (see game-test-types.md) |
| Charisma | Aesthetics, Uniqueness, Entrancement, Image | Note and hand off: this is game-playtester and art-director territory |
| Security | Authentication, Authorization, Privacy, Security Holes | Client-trusted currency, tampered saves, account switching, privacy disclosures |
| Scalability | Load Handling, Resource Efficiency | Max players, max inventory, long sessions, memory growth |
| Compatibility | Application, OS, Hardware, Backward, Product Footprint | Old saves on new builds; OS versions; controllers; install size |
| Performance | Response Time, Throughput, Efficiency | Load times, frame pacing, input latency, battery and heat |
| Installability | System Requirements, Configuration, Uninstallation, Upgrades/Patches, Administration | Fresh install, update over an old install, reinstall with cloud save |
| Development | Supportability, Testability, Maintainability, Portability, Localizability | Can a bug be reproduced (seeds, logs, rigged states)? Are strings externalised? |

## 5. Technique families and where each pays off in games

HTSM names nine general techniques [S2]:

| Technique | HTSM gloss [S2] | Best game use |
|---|---|---|
| Function testing | test what it can do | Each control and rule once, correct result |
| Domain testing | "analyze and test data boundaries and combinations" | Score targets, resource 0/1/max, player counts, settings pairwise |
| Stress testing | overwhelm the product | Tap spam, max entities, soak runs, low memory |
| Flow testing | "connected sequences without system resets" | Play a whole run or match without restarting; mode A then mode B without relaunch |
| Scenario testing | realistic stories | A returning player with an old save buys an item offline |
| Claims testing | verify every claim | Tooltips, store description, patch notes, rules doc |
| User testing | involve users | Hand off to game-playtester for feel; use for FTUE confusion |
| Risk testing | imagine a problem, then hunt it | Soft-locks, double grants, desyncs |
| Automatic checking | "employ tools for scaled validation and observation" | Rules vectors, save round-trips, pairwise settings (see game-test-types.md section 14) |

Because 6.3 emphasises state-based testing [S1], add an explicit state-transition pass for every state machine the game has (turn phases, match lifecycle, purchase flow, connection states). Method in game-test-types.md section 4.

## 6. The ISTQB CT-GaMe taxonomy as a cross-check

ISTQB's Certified Tester Game Testing syllabus v1.0.1 is the only formal game-testing syllabus found; its chapters are: specificity of game testing, game mechanics, graphics, sound, game levels, controllers, localisation [S15]. A fetched summary of the syllabus adds [S16]:
- Game-specific risks: fraudulent in-game gains, dependence on subjective player reception, multiplatform issues, difficulty predicting mechanic complexity.
- **Core mechanics** (the gameplay actions) versus **meta mechanics** (systems that encourage desired player behaviour: progression, rewards, economy). Scope charters by this split; meta mechanics are where double grants and dead-end progression hide.
- Graphics defects range "from visual tearing to incorrect hitbox detection"; sound defects include misplaced audio sources and sync failures; level testing covers geometry, objects, lighting, progression logic and balance; controller testing covers compatibility, ergonomics and platform-standard button mapping; localisation covers translation accuracy, date/currency formats and cultural sensitivity.
- Exhaustive combination testing is called impossible; the syllabus teaches prioritisation and defect grouping.

Use the chapter list as a sanity check on the matrix columns: if the game has sound and no column or charter touches sound, the plan has a hole.

## 7. FEW HICCUPPS oracles

An oracle is "the mechanism by which you recognise a problem" [S7]. Bach created HICCUPPS; Bolton added FEW in July 2012 [S5]. Oracles are "particularly useful when a specification is missing or contains inadequate information", and all oracles are heuristics [S6], so use more than one: any single oracle is biased [S7]. Agent-QA frameworks already require every filed bug to cite the oracle that makes the behaviour a failure rather than a surprise [S8]; this skill does the same.

| Letter | Oracle [S5][S7] | Ask | Game example |
|---|---|---|---|
| F | Familiarity | Is this a known bug pattern? | Double-grant on a double-tapped confirm |
| E | Explainability | Can I explain this behaviour to a player? | Score jumps with no visible reason |
| W | World | Is it consistent with the real world and genre knowledge? | Published tabletop rules for the game's card or board game; physics that contradict the art |
| H | History | Is it consistent with earlier builds? | Worked last build; prior audit marked it fixed |
| I | Image | Does it hurt the brand or cultural appropriateness? | Placeholder text, offensive auto-generated names |
| C | Comparable products | How do comparable games behave? | Every other game in the genre lets you pause here |
| C | Claims | Does it match docs, tooltips, store copy, specs? | Tooltip says x1.5, damage is x1.25 |
| U | User expectations | Would a reasonable player expect this? | Back button quits the whole match without a prompt |
| P | Product | Is it consistent with itself? | One screen rounds down, another rounds up |
| P | Purpose | Does it serve the product's goals? | A purchase flow that makes buying impossible |
| S | Statutes | Does it break a law or store rule? | Loot box without odds disclosure (platform-compliance.md) |
| S | Standards | Does it break a published standard? | Accessibility guideline, platform button mapping |

Rule: a finding with no oracle is not a bug yet. Log it as a Question (KIIQ below) and keep going.

## 8. Session-based test management: charters, sessions, debriefs

SBTM was developed in 2000 by Jonathan and James Bach to combine accountability with exploratory testing; its four elements are Charter, Time Box, Reviewable Result and Debriefing [S9][S10]. Exploratory testing is "simultaneous learning, test design, and test execution" [S14].

**Charter.** A one- to three-sentence mission that says what to test and what to look for without prescribing steps [S9]. Template, from Hendrickson's *Explore It!*: "Explore <target> with <resources> to discover <information>" [S12]. Game examples:
- Explore the pause menu with input during every transition animation to discover states with no active control.
- Explore save/resume with app kills at each turn phase to discover progress loss or duplicated rewards.
- Explore the shop with zero, exact-price and maximum currency to discover boundary errors in debit and grant.

**Time box.** Sources disagree: 60–90 minutes [S9] versus 45–60 minutes recommended [S11]. For an agent, a time box is better expressed as a budget of actions or tool calls; pick one and record it on the session sheet so sessions are comparable.

**Prep (TORCH)** [S11]: Time, Oracles, Risks, Consider (who/what/when/where/why/how questions), Heuristics. Write these at the top of the session notes.

**Session sheet.** Charter; start/end; build; area covered; notes; bugs; issues; the Task Breakdown split of time spent on Test / Bug investigation / Setup [S12]. A high setup share is itself a finding about testability.

**Finding buckets (KIIQ)** [S11]: Kudos (things that work well), Ideas, Issues, Questions. Only Issues with an oracle become bugs.

**Debrief (PROOF)** [S11]: Past (what happened), Results (what was achieved), Obstacles (what got in the way), Outlook (what remains), Feelings. Known failure modes [S13]: a one-line Past hides coverage gaps; a missing Outlook leaves the next session with no continuity. Always end with a recommended next charter, because it is the chain between sessions [S13].

**Convert step.** After the debrief: file bugs, promote interesting reproduced paths to automated regression, update the risk list [S68].

## 9. Tester stances

A game-QA agent brief worth keeping: "Test like a player, an adversary, and a speedrunner: follow the intended path, then actively try to break sequence, economy, and physics", and cover platforms, input devices, save states, localisation and interrupted-flow cases (alt-tab, suspend, disconnect) deliberately [S20]. Run each important surface under all three stances:
- **Player:** the intended path, reading every string and number.
- **Adversary:** wrong inputs, wrong order, too fast, too many, at the worst moment.
- **Speedrunner:** skip, sequence-break, exploit, repeat a reward loop.
