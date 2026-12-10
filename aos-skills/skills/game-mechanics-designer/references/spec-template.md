# Mechanics spec template (11 parts)
What it is: a fill-in template for a lean, living mechanics spec that engineers can implement and QA can test, with rules for binary acceptance criteria and test scenarios, a short worked example, and engine-labelled notes on where numbers live.
When to read it: when writing or reverse-engineering a spec (workflow mode A or D), or when checking someone else's spec before implementation.
Evidence quality: the eleven-part structure is Synthesis [S57], built from Adams & Dormans' rules/process/data definition [S17], Cook's feedback element [S13], and acceptance-criteria and QA guidance [S42][S43]. No studio-published template was reached. If the project has its own story or spec template, use its shape and fold these parts into it.

## Contents
1. Rules for the whole spec
2. The template
3. Writing acceptance criteria
4. Writing test scenarios
5. Worked example (fictional)
6. Reverse-engineering a spec from code
7. Engine notes (labelled per engine)

## 1. Rules for the whole spec
- Every part is filled or marked "N/A because ...". An empty part is indistinguishable from a forgotten one.
- Mechanics are "rules, processes, and data" [S17]; keep all three, and keep them apart: rules in part 3, process and timing in part 4, data in part 5.
- Numbers appear once, in part 5, by name. Prose refers to the name, so a retune changes one row.
- Defined terms are capitalised or code-formatted and defined on first use; two words for one thing is a bug report waiting to happen.
- Unknowns are written as open questions with an owner (part 11), not guessed.
- Keep it short enough that people read it and update it [S3]; split a spec that grows past what one reviewer reads in one sitting into one spec per mechanic under a shared one-pager.

## 2. The template
Copy from here.

```markdown
# <Mechanic name> — mechanics spec
Status: draft | in review | approved | locked      Owner: <name>      Updated: <date>
One-pager: <link>      Stories/tickets: <IDs from the project's tracker>

## 1. Intent and pillar link
Target aesthetic(s): <from MDA's eight>. Pillar served: <from the profile's product docs>.
The decision or feeling this creates, in two or three sentences. Why this amount of randomness (if any).

## 2. Player-facing summary
What the player sees and does, in the game's voice (draft; final copy from narrative-designer).
Name, one-line description, tooltip. Length limits from the project's UI rules.

## 3. Rules
Numbered, ordered, unambiguous statements using defined terms.
R1. ...
R2. ...
Defined terms: <Term>: <definition>.

## 4. State and timing
When it triggers; what it reads and writes; ordering relative to other systems (before/after scoring, start/end of turn);
what can interrupt it; whether it persists across save/load, disconnect/resume, and runs.

## 5. Numbers
| Name | Default | Range allowed | Unit | Lives in (constant / asset / table) | Why this value |
|---|---|---|---|---|---|

## 6. Edge cases and interactions
| Case | Expected behaviour | Rule |
|---|---|---|
Empty collections, zero and max values, ties, simultaneous triggers, stacking with itself and with each
interacting mechanic (list them from the mechanic map), AI/bot use, multiplayer authority, undo, save/load mid-effect.

## 7. Feedback and UX requirements
What the player must see, hear or read to learn the rule (Cook's feedback element): when it triggers, what changed, why.
Hand presentation detail to senior-ux-engineer; visuals to art-director.

## 8. Acceptance criteria
AC1 (deterministic): Given ..., when ..., then ... .
AC2 (deterministic): ...
AC3 (experiential, checked by game-playtester): In a session of <setup>, <observable behaviour> in at least <k> of <n> testers.

## 9. Test scenarios
| ID | Covers AC | Seed / setup | Steps | Expected | Automatable? |
|---|---|---|---|---|---|
Properties (hold for all inputs): P1. <invariant>, e.g. "score is never negative".

## 10. Telemetry hooks
Events and fields needed to answer the tuning questions (with denominators), for systems-balance-analyst.

## 11. Open questions, risks and rollback
| Question | Owner | Needed by |
|---|---|---|
Rollback: how to turn it off or revert, and what signal would trigger that.
```

## 3. Writing acceptance criteria
Guidance for QA-ready criteria: each should be "binary, specific, and map one-to-one to a test case QA can write and automate", and a good criterion doubles as the implementation instruction [S42]. Game QA covers "player experience plus spec compliance" [S43], so this skill writes two kinds:
- **Deterministic AC**: pass/fail from state alone, automatable. Use the project's format (often Given/When/Then, numbered). One behaviour per criterion; name the constants rather than repeating their values where the project keeps numbers in code, and state the concrete expected value for the default.
- **Experiential AC**: an observation a playtester can make, with the setup and a count threshold. The threshold is a design target you choose and label as such; it is not a sourced benchmark. Hand these to game-playtester.

Weak versus strong:
| Weak | Why it fails | Strong |
|---|---|---|
| "Rerolls should feel fair" | Not binary; "fair" is not observable | "Given gold = 10 and REROLL_BASE_COST = 2, REROLL_COST_STEP = 1, when the player rerolls 3 times in one shop, then the charges are 2, 3, 4 and gold is 1" |
| "Handle ties correctly" | No expected result | "Given two triggers with equal priority, when both fire, then the one owned by the active player resolves first" |
| "The boss is challenging" | Not checkable | "Experiential: with the standard starter build, at least 3 of 5 first-time testers lose to the boss at least once and can name the rule that beat them" (target chosen by design) |

## 4. Writing test scenarios
Test cases carry preconditions, steps, expected results, priority and platform [S43]. For mechanics add:
- **Seeds**: every random input fixed, so the scenario is reproducible; name the seed or give the full initial state (deck order, offer list).
- **Golden values**: expected outputs as concrete values, computed by hand or by an independent path (not by running the implementation and copying its answer).
- **Boundaries**: at least one case at each end of every range in part 5.
- **Interactions**: at least one case per interacting mechanic listed in part 6.
- **Properties**: one or more invariants that must hold for all inputs, for property-based or randomized tests where the project supports them.
- **Translation to the project's tests**: write scenarios so each maps to one test (for example one row of a parameterized test) in the framework the profile names. Do not name a framework the project does not use.

## 5. Worked example (fictional)
Illustrative only; every number is a made-up default, not a recommendation.

Mechanic: **Shop reroll** in a fictional card rogue-lite.
- Intent: Challenge plus Expression [S7]; creates a spend-now versus save decision each shop visit [S12]. Randomness: the offer list is random and visible before the player decides; rerolling is the lever [S18].
- Rules: R1. A shop visit opens with OFFER_COUNT offers drawn from the unlocked pool without duplicates. R2. Rerolling replaces all unpurchased offers and costs REROLL_BASE_COST + REROLL_COST_STEP × (rerolls already made this visit). R3. The reroll cost resets at the next shop visit.
- Numbers: OFFER_COUNT 3 (range 2–5), REROLL_BASE_COST 2 (1–5), REROLL_COST_STEP 1 (0–3), each with a reason ("step > 0 so that rerolling is a decision, not a free search").
- Edge cases: fewer unlocked items than OFFER_COUNT (show what exists; no duplicates); gold exactly equal to the cost (allowed; gold becomes 0); an item that changes reroll cost (applies from the next reroll).
- AC1 (deterministic): Given seed 42, gold 10 and default numbers, when the player rerolls three times, then charges are 2, 3, 4, gold is 1, and offers match fixture `shop_seed42_rerolls`.
- AC2 (deterministic): Given a new shop visit after two rerolls in the previous one, when the player rerolls once, then the charge is 2.
- AC3 (experiential): In first-session play, at least 4 of 6 testers reroll at least once and can say why (design target).
- Property P1: gold is never negative after any reroll.
- Telemetry: rerolls per visit, gold before and after, offers shown versus bought (denominator: offers shown).

## 6. Reverse-engineering a spec from code
When mechanics exist only in code (mode D):
1. List every constant, catalog entry and data asset the mechanic reads; each becomes a part 5 row with its current value and location.
2. Fill "Why this value" from doc comments, commit messages or design docs. Where nothing says why, write "reason unknown" and add an open question for the owner, because an invented rationale will be defended later as if it were a decision.
3. Write rules as they are implemented, then list every place code, docs and player-facing text disagree. Each disagreement is a finding: decide with the owner which is right before anyone "fixes" either.
4. Derive test scenarios from existing tests first (golden files, reference vectors, seeded sims), then add the missing boundaries and interactions.

## 7. Engine notes (labelled per engine)
General engine knowledge, not from this skill's research sources; confirm specifics with unity-engineer (Unity) or the project's engine owner. The profile's engine line says which applies.
- **Unity**: tuning values commonly live in code constants, ScriptableObject assets, or JSON/CSV loaded at runtime. Pure rules code kept free of engine types can be tested outside the Editor, which makes deterministic AC cheap to automate.
- **Godot**: values commonly live in Resource files (.tres) or exported script variables; exported values can be edited in the inspector without code changes.
- **Unreal**: values commonly live in Data Tables, Data Assets or Curve Tables, editable without recompiling.
- **Web / custom**: JSON or TypeScript constant modules; keep rules functions pure so tests run without a browser.
Wherever numbers live, the spec's part 5 names the location, and the value's "why" goes in a comment or description field next to it.
