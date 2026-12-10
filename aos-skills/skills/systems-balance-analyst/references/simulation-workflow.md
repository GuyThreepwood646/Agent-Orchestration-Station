# Simulation workflow

What it is: the step-by-step method for turning "is this balanced?" into seeded, replayable, parity-checked simulation runs with a PASS/FAIL scorecard and before/after delta tables; plus templates for the targets sheet, scorecard and delta table, and engine-named notes.
When to read it: before building or reusing a simulator, and again before proposing any tuning change.
Evidence quality: the phase structure is Fetched from one open-source harness [S11] and corroborated Via search by others [S12]; the "one change per iteration" loop is Fetched (secondary) [S8]. Engine notes are general practice, labelled per engine, and deliberately thin: defer to unity-engineer or game-playtest-harness for engine detail.

## Contents
1. The ten phases at a glance
2. Find the constants
3. Targets first
4. Choose the harness: reuse, drive, or port
5. Determinism, seeds and replay
6. Parity check
7. Bots
8. Batches and sample size
9. Scorecard and diagnostics
10. Tuning loop and delta tables
11. Port back and re-verify
12. Engine notes (Unity, Godot, Unreal, web)
13. Templates

---

## 1. The ten phases at a glance

Adapted from game-balance-sim [S11]: headless engine → parity → targets first → bot tiers → Monte Carlo batches → record and replay → scorecard → diagnostics → tuning loop via overrides → port back and prove parity. This skill reorders slightly (targets before any code) because targets decide what the harness must record.

## 2. Find the constants

The analysis is only as real as its numbers, and the numbers must be the ones the shipped game reads. Look, in order:
1. The playtest profile (`.claude/playtest-profile.md`). The schema has no dedicated balance line, so check *Source of truth* (design docs, architecture doc), *Modes and surfaces* (the file behind each mode) and *Tests and gates* (existing balance tests). If the profile names where constants live, use exactly that.
2. Design docs listed in the profile: they may state intended values and targets.
3. The code and data. Search for tuning tables and data assets: constant classes, config/JSON/CSV/YAML tables, engine data assets (ScriptableObjects, Godot Resources, Unreal DataTables), remote-config defaults, and magic numbers inside rules code.
4. Existing simulations. Many projects already run seeded balance sims inside their unit-test suites and assert bands on the output. Reuse and extend those before writing anything new; they already share the real rules.

Record every constant you use in a constants table (name, value, file and line or asset path, unit, who reads it). If the profile had no pointer, propose one line for it (for example under *Source of truth*: `- balance constants: <paths>`) and hand it to game-playtest-harness, which owns the profile.

## 3. Targets first

Write numeric targets before tuning anything. This is the most repeated rule across the practitioner sources [S11][S8]: without targets the scorecard has nothing to pass or fail, and every result can be rationalised after the fact.

Where targets come from, in priority order:
1. Design docs and story acceptance criteria (profile: *Source of truth*).
2. Bands already asserted in the project's balance tests.
3. The user.
4. Your proposal, marked **assumed** in the targets sheet and listed as an open question in the report. An assumed target can still produce findings, but label them as conditional on it.

Target families to cover (from [S11] plus this skill's economy and pacing additions): clear rate per act or check (progressively harder), fairness band for interchangeable content in the same slot, build or archetype spread, resource-use range, content-use minimum, economy drift band per player profile, run/session length percentiles, and luck/skill spread between bot tiers.

## 4. Choose the harness: reuse, drive, or port

Best to worst, because every step down adds a copy of the rules that can drift from the game [S18]:
1. **Reuse**: an existing seeded sim or test that already calls the real rules.
2. **Drive**: a headless runner that calls the *same* rules code the game ships. One repo describes a CLI that plays N runs "using the exact same core simulation that the browser build runs" [S12]. When rules live in an engine-free layer (a pure `(state, action) -> state` reducer with randomness from a seeded RNG stored in state [S12]), this is cheap and parity holds by construction; you only need the replay check in §5.
3. **Port**: re-implement the rules in a script (for example `scripts/montecarlo_skeleton.py`'s `play_one`). Only when the rules are entangled with engine code or too slow to drive. A port makes the parity check in §6 mandatory before any number is reported.

A port can still be the right *first* step for a quick directional answer ("is this curve an order of magnitude off?"). Say in the report that it is a port and that parity was not proven, and do not recommend exact constants from it.

## 5. Determinism, seeds and replay

- Every run takes one seed; derive it as `base_seed + run_index` so the same run index in a baseline and a candidate batch sees the same draws until the tuning change makes them diverge (common random numbers). That pairing makes comparisons sharper than independent seeds.
- Give each run its own RNG instance. A shared global RNG makes run 500 depend on runs 1–499, so it cannot be replayed alone.
- Log per run: seed, config hash, bot id, and enough of the action log to replay.
- Replay check: re-run a sample of logged runs from seed + actions and diff the final state; reject the batch if any fails to reproduce. The reference harness replayed 720 of 720 runs exactly before accepting results [S11].
- Hidden nondeterminism to hunt: unordered map/set iteration, wall-clock time, frame-time-dependent logic, floating-point differences across platforms, threads, and any `Random` created without the seed.

## 6. Parity check

Parity means the simulator and the shipped game produce the same state for the same inputs. The reference harness plays the same actions through both runtimes and compares state after every action [S11].
- If the harness drives the real rules (§4.2), parity is by construction; still replay a handful of recorded real-game sessions if the game can export them.
- If it is a port, build a parity set: at least a few dozen seeds plus hand-checked scenarios covering every rule branch that matters to the targets (edge scoring, ties, caps, overflow). Diff state action by action; a single mismatch blocks the batch.
- Record the parity result in the report ("replayed 200/200; 14 hand scenarios match") because a reader will ask.

## 7. Bots

One policy's blind spots masquerade as balance problems, so use at least two, preferably three or four [S11]:
- **Random legal** (this skill's floor): measures how much decisions matter.
- **Greedy**: takes the locally best option; the baseline.
- **Planner**: search or lookahead; the upper bound on what the rules allow.
- **Reference heuristic**: a plausible human-like policy, "never fitted to targets" [S11]; tuning the bot until targets pass defeats the exercise.
- **Degenerate-policy bots** as needed: always-spend, never-reroll, rush, turtle. These are how policy-level dominance is found (balance-concepts.md §5).
If the project already has bot personas (profile: *Modes and surfaces* or existing tests), reuse them and name them in the report.

## 8. Batches and sample size

Plan n per cell from the precision you need, not from habit (statistics.md has the tables; `scripts/winrate_ci.py --n-for 2pp` computes it). Working ladder:
- Coarse sweep across many settings: a few hundred runs per cell is enough to spot order-of-magnitude problems (±5 pp needs about 385 runs at 50%).
- A single win or clear rate you will report: ~400 for ±5 pp, ~2,400 for ±2 pp, ~9,600 for ±1 pp (95% Wilson, worst case p = 50%).
- Confirming that a tuning change moved a rate by 2 pp: roughly 9,800 runs per arm with independent seeds (fewer with paired seeds).
- Note the conflict: the reference harness says "approximately 30 seeds" keep sampling error "near ±5 points" [S11]; for a single pass/fail outcome, 30 runs gives about ±17 pp (statistics.md §2). Its figure can only hold if each seed yields many outcomes or the metric is low-variance. Size by the formula.
The batch grid is levels/checks × seeds × bots (the demo: 3 × 60 × 4 = 720 runs [S11]). Keep batch size, seed range and bots in the report header.

## 9. Scorecard and diagnostics

**Scorecard**: one row per target, PASS/FAIL/INCONCLUSIVE against the band, with the measured value, its interval and n [S11]. INCONCLUSIVE means the interval straddles the band edge; the fix is more runs, not a verdict.

**Diagnostics** (run for every FAIL and every option set; the list follows [S11]):
- Item/option strength: pick rate when offered, conditional win-rate delta, with n.
- Build combinations: pairs or sets that co-occur in winning runs far more than chance.
- Leave-one-out / restricted play: forbid each option in turn and re-run [S11][S13].
- Check (boss) calibrator: clear rate per check per bot, death-point histogram, fairness across same-slot content.
- Cost curve (balance-concepts.md §2) and payoff matrix (§3) where the system is transitive or intransitive.
- Economy drift per profile (economy.md).
- Lever binding: confirm each constant you might tune actually binds in typical runs. A cap never reached or a threshold never crossed produces a zero delta however you change it (the skeleton's toy interest cap is an example).

## 10. Tuning loop and delta tables

Loop (after [S8]; overrides after [S11]):
1. Start from a FAIL or a diagnostic, and state the symptom and the hypothesised cause.
2. Make **one** isolated change, applied as an override file (`--config` / `--set` in the skeleton) rather than a code edit, so no fork of the rules exists [S11].
3. Re-run the full scorecard on the same seeds, not just the metric you meant to move; balance changes leak.
4. Write the delta table. Accept the change only if the targeted metric moves into band with an interval that excludes zero and no other target falls out of band.
5. Record the change, prediction and result in a change log, including rejected changes, because a rejected change is evidence too (practitioners keep predicted drift and rationale in a changelog [S33]).
6. Repeat. For several candidate changes, sweep one lever at a time over a small grid first (sensitivity), then combine only the winners and re-run.

**Delta table columns**: metric, target band, baseline value [CI], candidate value [CI], delta [CI of delta], verdict (fixed / improved / unchanged / regressed), n per arm, seeds, bots. Never report a point estimate alone. `montecarlo_skeleton.py --baseline base.csv` prints this table (its delta interval assumes independent samples, so it is conservative when seeds are paired).

## 11. Port back and re-verify

Final numbers go back into the game's own constants (wherever §2 found them), then a verification batch runs through the real rules to confirm the scorecard still passes [S11]. If the project's tests assert balance bands, run them (profile: *Tests and gates*). If a band test now fails, decide whether the band or the constant is wrong and say which in the report; do not widen a band just to go green. Implementing constant changes in shipped code is normally the engineer's job (senior-fullstack-engineer, unity-engineer); hand them the constants table diff and the verification command.

## 12. Engine notes

These are general practice, not verified per version; confirm with unity-engineer or game-playtest-harness before relying on them.
- **Unity (C#)**: rules kept in an assembly with no engine references can be compiled into a plain .NET test project and driven headlessly by the unit-test runner, which is where existing seeded sims often live. Rules inside MonoBehaviours cannot be driven that way; fall back to a port plus parity, or to EditMode tests via the Unity CLI (see unity-engineer).
- **Godot**: scripts can run without a window using the engine's headless mode; drive the rules scene or autoload from a script that loops seeds and writes CSV.
- **Unreal**: commandlets or automation tests run without rendering; keep the sim in a module the commandlet can load.
- **Web / JS / TS**: a Node CLI importing the same rules module the browser bundle uses gives parity by construction [S12].
- **Any engine**: if a native harness is easiest, have it write one CSV row per run with a `seed` column and metric columns, then use `montecarlo_skeleton.py --summarize` for the statistics.

## 13. Templates

**Targets sheet** (the heart of the plan; see SKILL.md for minimums)

```markdown
| ID | System | Kind | Metric | Target band | Target source | Data | Bots / segment | n needed | Result [95% CI] (n) | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| T01 | Act 1 boss | check | clear rate given arrival | 70–85% | design doc §x | sim | greedy, planner | 400 | | |
| T02 | Relic pool | transitive | pick rate when offered, each relic | ≥ 5% | assumed [S17] | sim | planner | 400/relic | | |
| T03 | Shop gold | economy | net drift per run, median profile | −5..+5 | assumed | sim | ref, 3 profiles | 400 | | |
```

**Constants table**

```markdown
| Constant | Value | Where (path:line or asset) | Unit | Read by | Tuned? |
```

**Scorecard**

```markdown
| Target | Band | Measured [95% CI] | n | Bots | PASS / FAIL / INCONCLUSIVE |
```

**Delta table**

```markdown
Change C03: relic "X" cost 120 -> 160 (one change). Seeds 1–4000, bots greedy+planner, n = 4,000 per arm.
| Metric | Band | Baseline [CI] | Candidate [CI] | Delta [CI] | Verdict |
```

**Change log**

```markdown
| # | Change | Hypothesis | Predicted effect | Observed delta [CI] | Kept? | Side effects |
```
