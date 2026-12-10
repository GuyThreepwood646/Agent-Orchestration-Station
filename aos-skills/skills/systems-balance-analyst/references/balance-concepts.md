# Balance concepts

What it is: the vocabulary and analysis methods for classifying a game system and choosing how to test it (cost curves, payoff matrices, feedback loops, dominance, luck vs skill, difficulty curves).
When to read it: while building the plan matrix, to decide which metric and which diagnostic each system needs; and when writing a finding, to name the problem in terms a systems designer recognises.
Evidence quality: definitions are mostly Via search from Schreiber's course and the Schreiber/Romero book; operational thresholds come from community skills (Fetched secondary) and are heuristics, labelled as such. Source tags point into sources.md.

## Contents
1. Classify before you measure
2. Transitive systems and cost curves
3. Intransitive systems and payoff matrices
4. Situational balance
5. Dominant strategies and dead options
6. Feedback loops
7. Luck and skill
8. Difficulty curves, checks and adaptive difficulty
9. Anti-patterns and tuning philosophy

---

## 1. Classify before you measure

Schreiber's course and book give the working vocabulary most systems designers share [S1][S6] (the book has separate chapters on economic systems, analytics and statistics [S7]); using it makes a report legible to the humans who will act on it. The first decision for every system in scope is which kind it is, because each kind has a different definition of "balanced" and a different test:

| Kind | What "balanced" means | Primary test | Where |
|---|---|---|---|
| Transitive (A > B > C in raw power) | better things cost proportionally more | cost curve with outliers flagged | §2 |
| Intransitive (rock-paper-scissors) | each option is chosen at a sensible ratio; no option beats the field | payoff matrix, equilibrium mix, matchup band | §3 |
| Situational (value depends on context) | each option has contexts where it is the right pick | conditional metrics by context | §4 |
| Economy (resources flow in and out) | stock drifts inside a target band for every player profile | source/sink simulation | economy.md |
| Progression / difficulty (challenge over time) | clear rate and death points follow the intended curve | per-check clear rate by bot tier | §8 |
| Feedback loop (state feeds back into power) | leads are earned but not locked in early | lead-conversion and comeback rates | §6 |

Also note symmetry: symmetric games give every player identical resources and options; asymmetric games give different starts or abilities [S4]. Asymmetric games need per-side win rates, not just per-option ones.

Most real systems are mixtures (a shop is transitive in price, situational in value, and sits inside an economy). Test each face separately and say which one a finding is about.

## 2. Transitive systems and cost curves

Definition: "some things are just flat out better than others … balance is achieved by giving them different costs, so that the better things cost more and the weaker things cost less" [S2]. Examples: equipment tiers, levels, upgrade ladders.

**Cost-curve procedure** (operational version from a community skill derived from Schreiber [S8]; Schreiber's own step-by-step text was not retrievable):
1. Pick an anchor: the plainest option in the set, whose cost you trust. Everything else is priced relative to it.
2. List every attribute that gives benefit (damage, healing, card draw, duration, flexibility) and every attribute that is a cost or drawback (price, cooldown, slot, risk). Drawbacks are negative benefit.
3. Weight each attribute in a common unit ("value points"). Derive weights from options that differ in one attribute only; where none exist, state the weight as an assumption.
4. `total_value = Σ(attribute × weight)` for each option; plot actual cost against total value.
5. Fit the curve (linear, exponential, polynomial or logarithmic shapes are all in use [S4]) and compute `delta = actual_cost − expected_cost_at_that_value`.
6. Flag options whose |delta| exceeds 15% of expected cost [S8] (a community heuristic; tighten or loosen it and say so). Positive delta = overcosted (candidate dead option); negative = undercosted (candidate dominant option).
7. Confirm flagged options by simulation (§5), because the weights are guesses and the sim is the arbiter.

For upgrade ladders the usual principle is that cost grows faster than benefit, so each step is slightly less efficient than the last [S4] (the analyst's reading of Schreiber, not a quote). Check it by tabulating benefit per unit cost for each step; a step that is *more* efficient than the one before it is a spike worth reporting.

## 3. Intransitive systems and payoff matrices

Definition: "everything is better than something else and there is no single 'best' move"; balance "can't be a cost curve … instead it's a ratio of how often you choose each available option" [S3].

**Method.**
1. Build the payoff matrix: rows and columns are the options (characters, decks, stances), cells are the row option's win rate (or expected score) against the column option, each with its sample size and Wilson interval (statistics.md).
2. Check no row dominates: a row whose average payoff against the field is positive in a zero-sum matrix signals an option that beats the field; one community skill states the rule as "no row sums to positive" [S8].
3. Check each matchup against a band. A community heuristic puts healthy matchups between 40/60 and 60/40 and never worse than 30/70 [S17]. These are PvP heuristics; write your own band into the targets if the design wants hard counters.
4. Solve for the equilibrium mix (the ratio at which each option would be chosen by players who adapt). For small matrices a linear-programming solve or iterated best response is enough. An option with zero weight at equilibrium is dead; one with weight near 1 is dominant.
5. Compare the equilibrium mix with the observed pick mix (telemetry or bot choices). A large gap means either the matrix is wrong (small n, wrong bots) or players have not found the answer yet.

## 4. Situational balance

Some options are only good in some states (a card that is strong in a thin deck, a relic that pays off late). Schreiber and Romero give "Situational Balance" its own chapter [S6]. The test is conditional: measure the option's effect *within* each context (early vs late, deck size band, archetype), not averaged across all of them, because an average can hide an option that is useless in 90% of runs and broken in 10%. Report which contexts make the option right; if no context does, it is dead (§5).

## 5. Dominant strategies and dead options

Definitions: a dominant strategy is "strictly better than any other, independently from what other players do" [S9]; balance aims at "the preservation of game elements from irrelevance" [S9] and at "every player-facing option [being] a viable choice in some context" [S10].

Neither can be called from one number. Use three signals together; this triangulation is the skill's method, built from the sources cited:

| Signal | Dead option looks like | Dominant option looks like | Source |
|---|---|---|---|
| Pick / use rate (when offered) | very low | very high | community floors: < 5% dead, > 40% overpowered with 4+ options [S17] |
| Conditional win-rate delta (WR when taken − baseline WR, same skill tier) | ≤ 0 | clearly positive; one community skill uses > 5 pp over alternatives [S8] | [S8][S31] |
| Restricted play (forbid the option, or force it, and re-run bots) | forbidding changes nothing | forbidding drops the bot's win rate materially | [S13]; leave-one-out in [S11] |

Rules for calling it:
- Require the restricted-play result, because pick rate is "a popularity contest" [S31] and conditional win rate is biased by who picks and when (statistics.md §6). Restricted play is causal; the other two are correlational.
- Report every rate with its n and interval. An option picked in 40 runs cannot be called anything yet.
- A "content-use minimum" target in the scorecard makes dead options fail automatically [S11].
- Academic precedent for automating this: restricted play in AIIDE 2012 [S13], problematic-card detection in Dominion [S14], parameter search from simulated play [S15], RL-driven level balancing [S16].

Dominance can also live in a *policy* rather than an option: "always spend everything", "never reroll", "rush the boss". Test it by adding a bot that plays the degenerate policy and comparing its clear rate with your best bot. The toy in `scripts/montecarlo_skeleton.py` shows the pattern: sweeping its save-for-interest threshold from 0 to 20 moves the clear rate from about 90% to about 18%, so "never save" dominates and the interest lever is decorative (toy numbers, computed 2026-09-30, not a real game).

## 6. Feedback loops

Positive feedback: "the rich get richer" (Monopoly); negative feedback: rubber-banding that helps losing players catch up (Mario Kart's blue shell) [S4]. Academic framing: positive loops reinforce, negative loops balance [S5].

What to measure in a sim (method, no external thresholds):
- **Lead conversion**: P(win | ahead at checkpoint t) for several t. If an early lead converts at nearly 100%, the game is decided early and the remaining play is a formality.
- **Comeback rate**: share of wins by the side that trailed at the midpoint.
- **Lead changes per game**.
- **Snowball slope**: how fast the resource gap grows once opened.
Write targets for these in the plan; the design intent (tense to the end vs. reward early mastery) sets the band, not this skill.

## 7. Luck and skill

"Managing Luck and Skill" is a chapter of its own in Schreiber/Romero [S6]. In a simulation, skill expression is measurable as the spread between bot tiers: run a random-legal-move bot, a greedy bot and a planning bot on the same seeds. If the random bot clears nearly as often as the planner, decisions barely matter; if the planner clears nearly always and greedy nearly never, the game may demand more than the target player brings. The three-tier bot design (Greedy baseline, Planner upper bound, Reference heuristic "never fitted to targets") is from [S11]; the random tier is this skill's addition as a floor.

Also measure variance a player feels: the spread of outcomes for the *same* bot across seeds (P10/P50/P90 of score or run length). High spread with low tier gap reads as "luck decides"; low spread with high tier gap reads as "skill decides".

## 8. Difficulty curves, checks and adaptive difficulty

**Shapes.**
- Sawtooth: climb, relief, higher climb; dip when a new mechanic is introduced so it can be learned; the classic bug is difficulty outrunning learning, which reads as unfair rather than hard [S47].
- Spike: a sudden extreme challenge then a return to lower difficulty, e.g. a boss [S47].
- Inverse curve: roguelikes often start hard and mellow as players learn the rules and best items [S48]. A sim with fixed-skill bots cannot see learning, so say so when you report a flat or rising bot curve for such a game.

**Checks.** A "check" is a point designed to test whether the build has reached a threshold (a boss, an ante, a gate). For each check measure, per bot tier: clear rate given arrival, the distribution of death points across the whole run, and the resource state at arrival. One practitioner harness targets "clear rate per act (progressively harder)" and "fairness bands for same-slot bosses" with a dedicated boss calibrator [S11]: interchangeable bosses in the same slot should have clear rates inside a band of each other.

**Encounter-level targets from one indie project** (an example of the *kind* of target to write, not a norm) [S49]: survivability of 9–12 hits on floor 1 falling to 6–7 on floor 3; bosses sized for 60–90 s with a DPS cap so degenerate builds still take about 35 s; boss effective HP rising monotonically per floor; rarity DPS bands overlapping by 30%; an automated report flagging band violations.

**Run and session length.** For mobile rogue-lites, 2026 round-ups describe sessions of 5–15 minutes and runs of 10–20 minutes (Brotato ~20, Vampire Survivors ~30) [S50]; these are low-authority sources, so treat them as a sanity range and take the real target from the design docs (profile: Source of truth). Report run length as P10/P50/P90 per bot.

**Adaptive difficulty (DDA).** Research is dominated by AI methods (a 2024 review of 75 papers: 69.2% AI, 15.3% heuristics/parameter tweaks) [S44]. Industry patterns include Left 4 Dead's Director (adjusting enemies and supplies from player state; "Build up, Peak, and Relax" in L4D2) and Resident Evil 4 adjusting from recent deaths [S45]. A practitioner policy worth adopting as a default: prefer visible difficulty options and in-fiction self-selection; any hidden adjuster needs a written decision record, explicit floor and ceiling values in the balance model, and never runs in competitive modes [S46]. When a game has DDA, simulate with it both on and off; otherwise you are measuring the adjuster, not the design.

## 9. Anti-patterns and tuning philosophy

- Named anti-patterns from a community skill [S17]: nerf spiral, spreadsheet trap (trusting the model over play), false symmetry, complexity tax, meta ignorance, patch treadmill.
- Buff before nerf (attributed to Sirlin) and "keep numbers positive and add" (attributed to Garfield/Rosewater), both as cited in [S8]; primary sources not read.
- Change one thing at a time [S8]: two simultaneous changes make the delta table uninterpretable.
- Prefer widening sinks to cutting faucets when an economy inflates [S33] (economy.md), because players feel a cut faucet as a nerf.
