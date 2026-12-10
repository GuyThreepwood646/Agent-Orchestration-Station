# Process and documentation for mechanics work
What it is: how a senior systems designer's work is shaped today (responsibilities, one-page designs, lean living docs), how to adopt a project's own document formats, and default shapes for one-pagers, change proposals, tuning proposals, design reviews and prototypes.
When to read it: at the start of any task (section 3, adopting the project's formats), and when you are about to write a one-pager, a change or tuning proposal, a design review, or a prototype plan.
Evidence quality: role and documentation claims are Via search [S1]–[S6], mostly from secondary sources; change-proposal and review practice is Unverified [S45][S46]; every template here is the skill's synthesis [S57] and yields to the project's own template.

## Contents
1. The role
2. Documentation layers
3. Adopting the project's formats (read first)
4. One-page design
5. Change proposal (default shape)
6. Tuning proposal (default shape)
7. Prototyping ladder
8. Design review hooks
9. Iteration cadence precedents

## 1. The role
Senior game and systems designer postings in 2025 describe end-to-end ownership of core systems: "designing, improving, and balancing core gameplay systems", "developing detailed documentation of game design specifications", and "writing and updating design documentation, running playtests, analyzing feedback and metrics, and iterating on systems" [S5][S6]. They add collaboration with art, engineering and production, and mentoring [S5].

What this skill takes from it: the designer's output is not ideas but documents other disciplines can act on (a spec an engineer can implement without asking, acceptance criteria QA can test, questions a balance analyst can simulate, observations a playtester can watch for), plus the judgement to change them when evidence arrives.

## 2. Documentation layers
The current consensus is to write the minimum that keeps everyone aligned [S4]:
- Stone Librande's "One-Page Designs" (GDC 2010) argued that long GDDs go unread and wikis "break the core relationships between elements"; a one-page design, modelled on blueprints, placemats, schematics and timelines, forces the designer to understand the system and communicates across disciplines better [S1][S2].
- There is no single correct GDD format; what matters is that people read and update it; teams commonly start from a one-page document and add detail as prototypes prove the game; a doc that is not kept current stops being read [S3][S44].
- Blog guidance suggests small teams of 2–6 people use a lean living GDD of 5–15 pages, and that "a 200-page GDD that nobody reads is worse than a 10-page document that everyone uses" [S4]. These are rules of thumb from secondary sources, not measured data.

The skill's layering [S57]:
1. **One-pager** per system: intent, the resource-flow diagram, the decisions it creates, how it connects to other systems. Reviewers read this.
2. **Spec** per mechanic (spec-template.md): rules, timing, numbers, edge cases, acceptance criteria, test scenarios. Engineers and QA build and test against this.
3. **Change or tuning proposal** per change to something already built or locked.
4. **Numbers live with the code or data** (constants, config assets, data tables), each with a comment saying why it has that value; the spec's numbers table points at them rather than duplicating values that will drift.

## 3. Adopting the project's formats (read first)
Projects that already ship have conventions, and a design in the wrong format gets rewritten or ignored. Before writing anything:
1. Read the profile (`.claude/playtest-profile.md`). From **Source of truth** take the product docs (PRD, epics, story files), the tone or story bible, the architecture doc, known gaps (deferred-work or equivalent) and prior audits. From **Report conventions** take the output folder, naming and ID prefix. From **Tests and gates** take the test frameworks and what "green" means.
2. The profile schema has no dedicated line for mechanics. Discover where mechanics live and propose a line under Source of truth such as `- mechanics: <where tuning constants, catalogs and locked specs live>`. Look for: constants files or classes with doc comments, catalog definitions (cards, perks, relics, bosses), data assets or tables, spec documents marked locked or frozen, reference-vector or golden-file tests, and seeded balance simulations inside the test suite.
3. Find the templates the project already uses and copy their shape exactly:
   - **Story or ticket files**: status field, user story, numbered acceptance criteria (often Given/When/Then), scope boundary, tasks, dev notes. Put mechanics AC in that numbered style so they drop straight in.
   - **Change proposals**: some projects use headings like Problem / Evidence / Options / Recommendation, or Problem / Evidence / Change / Architecture impact / Next phases. Use the project's headings in its order, and add any missing field from section 5 under the nearest heading instead of inventing new ones.
   - **Locked specs**: a spec with rules marked locked is a contract other work depends on. Do not edit it; write a change proposal that names the locked rule, why it must change, and what depends on it.
   - **Constants with doc comments**: if tuning values live in code with comments explaining them, your numbers table names each constant and your "reason" column becomes the comment text an engineer pastes in.
   - **Reference vectors and seeded sims**: if tests assert golden outputs or balance bands, write your test scenarios as new rows in that shape, and name any band a change is expected to move.
   - **Deferred or known-gaps file**: log design debts there in its format rather than leaving them in chat.
4. Respect scope rules. Many projects treat planning artifacts as the only source of scope. A mechanic idea outside them is a proposal, not a task; write it as one.
5. Player-facing text (names, descriptions, tooltips) follows the project's tone document. Draft it, mark it draft, and hand it to narrative-designer.

If the project has none of these, use the defaults below and say in the deliverable that they are defaults.

## 4. One-page design
Librande's specific layout rules were not confirmed [S1]; this shape is the skill's synthesis [S57]. One screen or one printed page, diagram first.
- Title, owner, date, status (draft / in review / approved / locked).
- Intent: target aesthetic(s) [S7] and the pillar served [S45], two sentences.
- Diagram: resources as boxes, flows as arrows, each loop marked + or −, brakes shown. Text or ASCII is fine.
- Player decisions: each decision point in one line with what makes it interesting.
- Connections: which other systems feed it or read from it.
- Numbers that matter: at most five, by name, pointing at the spec's table.
- Risks and the question the first prototype must answer.

## 5. Change proposal (default shape)
Studio practice for written proposals is commonly described but Unverified [S46]; this default is synthesis [S57]. Use the project's template when it has one (section 3).
- **Header**: date, author, scope (which systems and documents), status.
- **Problem**: what is wrong, stated as an observed dynamic or player behaviour, not as a solution.
- **Evidence**: where the problem was seen (playtest session, telemetry with n and segment, simulation run, audit finding ID), with its evidence level.
- **Options**: at least two, including "do nothing", each with its expected effect and cost.
- **Change** (or Recommendation): the rule and number changes, old → new, naming each constant or data entry.
- **Pillar and map check**: which map rows change, which loops change sign or speed, which decisions change verdict.
- **Architecture impact**: layers, data, save compatibility, networking or determinism, tests that must change. Ask senior-fullstack-engineer or unity-engineer when unsure.
- **Verification**: the simulation question for systems-balance-analyst, the playtest observation for game-playtester, the new or changed acceptance criteria.
- **Rollback**: how to revert, and the signal that would trigger it.
- **Next phases (not built)**: follow-ups deliberately left out.

## 6. Tuning proposal (default shape)
A tuning change is a small change proposal with stricter evidence. Mega Crit's caution that metrics mislead without care [S21] is why each field exists.
| Field | Content |
|---|---|
| Target | Constant or data entry, current value, file or asset |
| Motivating metric | Name, value, denominator, segment (difficulty, experience), n, date range |
| Qualitative signal | What players said or did that agrees (or disagrees) |
| Hypothesis | Why the number causes the behaviour, in one sentence |
| Change | Old → new. A large enough step to learn from; "double it or halve it" is commonly attributed to Meier [S49] |
| Predicted movement | Which metric moves which way, and roughly how far |
| Co-signal | The qualitative change that must accompany it, or the change is not working |
| Guardrails | Metrics that must not move (other items' pick rates, run length, win rate at other tiers) |
| Check | Sim request to systems-balance-analyst before shipping; playtest request to game-playtester after |
| Rollback | Revert condition |

## 7. Prototyping ladder
Fullerton's playcentric approach puts prototyping and playtesting at the centre of design [S9]. Pick the cheapest rung that answers the riskiest open question, and write that question down first, because a prototype without a question produces opinions, not decisions. The ladder is synthesis [S57].
| Rung | Good for | Not good for | Who runs it |
|---|---|---|---|
| Paper / hand-played | Decision interest, rule clarity, turn flow | Numbers under many trials, feel, timing | Designer, with real cards or tokens |
| Spreadsheet / hand calculation | Expected values, probabilities, cost curves, unlock timing | Emergent combos, player behaviour | Designer; systems-balance-analyst for anything stochastic |
| Simulation with the real rules | Dominant strategies, economy inflation, variance, win-rate bands | Comprehension, fun | systems-balance-analyst |
| Pure rules function with seeded tests | Rule correctness, edge cases, determinism | Fun, feel | senior-fullstack-engineer from your spec |
| Grey-box in engine | Feel, feedback readability, pacing | Final balance | Engineer build, game-playtest-harness to drive it |
| Playtest build | Fun, comprehension, "one more run" pull | Rare-event correctness | game-playtester |

Simulate questions about numbers over many trials; playtest questions about comprehension, tension, agency and fun. This split is commonly taught but Unverified [S56]; QA guidance agrees that fun is not unit-testable [S43].

## 8. Design review hooks
When you review a mechanic (yours or someone else's), or prepare one for review, check:
- Intent: is the target aesthetic and pillar stated [S7][S45]?
- Map: does the mechanic have a row with every column filled or marked unknown with an owner?
- Decisions: does each decision pass the audit (frameworks.md 12.1) [S12]?
- Loops: is each loop labelled, with a brake for every positive loop [S15][S17]?
- Variance: is there a budget with levers [S18]?
- Spec: are the acceptance criteria binary and each mapped to a test scenario [S42]?
- Locked rules: untouched, or covered by a change proposal?
- Evidence: are claims about players labelled as hypothesis until a playtest or telemetry supports them?

Verdicts: **Approve**, **Approve with changes** (list them), **Prototype first** (name the question and the rung), **Reject** (with the pillar or evidence it fails). A verdict without the reason cannot be acted on.

## 9. Iteration cadence precedents
Three well-documented modern games iterated in public with structured feedback. Use them to argue for an early, frequent loop, not as targets to copy.
- Slay the Spire: weekly Early Access updates, a metrics server, Discord and streamer observation [S21][S23].
- Balatro: about seven months of demo and beta, cutting or reworking any joker that was overpowered, untaken, too niche, or simply not good [S24].
- Hades: Early Access, which Kasavin said helped even the narrative [S30][S31].
