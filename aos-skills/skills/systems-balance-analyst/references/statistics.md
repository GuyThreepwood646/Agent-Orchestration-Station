# Statistics for balance claims

What it is: how many runs a claim needs, how to put an interval on a rate, how to compare two batches, the biases that make live data lie, and the published pick/win-rate thresholds with how solid each is.
When to read it: when sizing a batch, before writing any number into a finding, and whenever you read telemetry rather than simulation.
Evidence quality: the interval and sample-size tables were computed on 2026-09-30 with `scripts/winrate_ci.py` from standard formulas [S21]; worked examples that agree with them are Via search [S20]. Studio thresholds are Via search [S24]–[S28]; community thresholds are Fetched (secondary) heuristics [S8][S17].

## Contents
1. Why Wilson
2. Interval table
3. Runs needed for a target precision
4. Runs needed to detect a change
5. Comparing batches, many comparisons, continuous metrics
6. Bias: survivorship, selection, skill, popularity
7. Thresholds in use (with labels)
8. Telemetry: the minimum instrument set

---

## 1. Why Wilson

Win, clear and pick rates are binomial proportions. The textbook normal (Wald) interval `p ± 1.96·√(p(1−p)/n)` undercovers when n is small or p is near 0 or 1; the Wilson score interval avoids relying on asymptotic normality and has much better coverage there [S20]. Balance work lives at the extremes (a dead option picked 2% of the time, a tutorial cleared 98%), so use Wilson everywhere. Clopper–Pearson is a stricter alternative [S21].

```
Wilson (95%, z = 1.96):  centre = (p + z²/2n) / (1 + z²/n)
                         half   = z·√(p(1−p)/n + z²/4n²) / (1 + z²/n)
```

`scripts/winrate_ci.py K N` prints it; `montecarlo_skeleton.py` prints it for every boolean metric.

## 2. Interval table

95% Wilson interval at an observed 50% (the widest case) [S21, computed]:

| n | interval | half-width |
|---:|---|---:|
| 30 | 33.2% – 66.8% | ±16.8 pp |
| 50 | 36.6% – 63.4% | ±13.4 pp |
| 100 | 40.4% – 59.6% | ±9.6 pp |
| 200 | 43.1% – 56.9% | ±6.9 pp |
| 400 | 45.1% – 54.9% | ±4.9 pp |
| 1,000 | 46.9% – 53.1% | ±3.1 pp |
| 2,400 | 48.0% – 52.0% | ±2.0 pp |
| 5,000 | 48.6% – 51.4% | ±1.4 pp |
| 10,000 | 49.0% – 51.0% | ±1.0 pp |

Cross-checks from published worked examples [S20]: 55% over 200 games ≈ 48–62% (the script gives 48.1–61.7%), ~100 games ≈ ±9 pp, 2,845 games ≈ ±1.8 pp. They agree.

Reading it: a 55% win rate from 200 games does not show an edge, because the interval still contains 50%.

## 3. Runs needed for a target precision

[S21, computed; `winrate_ci.py --n-for 2pp --p 0.1` for other cases]

| half-width (95%) | at p = 50% (Wilson) | normal approximation | at p = 10% | at p = 5% |
|---|---:|---:|---:|---:|
| ±5 pp | 381 | 385 (often quoted as 384) | 141 | 82 |
| ±2 pp | 2,398 | 2,401 | 864 | 465 |
| ±1 pp | 9,600 | 9,604 | 3,461 | 1,829 |

p = 50% is the worst case, so plan with that column when you do not know the rate. Rates near 0 need fewer runs for the same *absolute* precision, but a pick rate of 5% ± 2 pp is still a wide *relative* range; to call something below a 5% floor you need its whole interval under 5%.

The community rule "1000+ iterations for significance" [S17] buys about ±3 pp at 50%. The reference harness's "approximately 30 seeds … near ±5 points" [S11] conflicts with the table (30 pass/fail runs ≈ ±17 pp); treat it as applying only when each seed contributes many outcomes or the metric is continuous and low-variance.

## 4. Runs needed to detect a change

To show a tuning change moved a rate, size for *detection* (two-sided α = 0.05, 80% power), not for precision. From a 50% baseline [S21, computed; `winrate_ci.py --detect 2pp --arms 2`]:

| true shift | one arm vs a fixed known value | per arm, baseline batch vs candidate batch |
|---|---:|---:|
| 10 pp | 194 | 388 |
| 5 pp | 783 | 1,565 |
| 2 pp | 4,904 | 9,806 |
| 1 pp | 19,620 | 39,240 |

The "one arm" column applies when comparing one measured rate with a fixed number ("is this matchup 50%?"). Comparing two simulated batches measures noise twice, so needs about twice as many per arm. The ~4,900 figure sometimes quoted for "detect 2 pp" is the one-arm case.

Paired seeds (same seed range in both arms, see simulation-workflow.md §5) cut the requirement, often a lot, because most runs end the same way in both arms and only the runs that flip carry information. With paired binary outcomes, count the flips: runs won only by the candidate (b) and only by the baseline (c); the change is (b − c)/n, and McNemar's test on b and c is the matching significance test [S21]. The skeleton's delta interval ignores pairing, so it is conservative.

## 5. Comparing batches, many comparisons, continuous metrics

- **Difference of two rates**: report the delta with its own interval (Newcombe's method, used by `montecarlo_skeleton.py --baseline`), not two overlapping intervals. Two 95% intervals can overlap while the difference is still clear of zero.
- **Many comparisons**: checking 60 cards at 95% flags about 3 by chance alone (5% of 60). Either tighten the level (Bonferroni: 0.05 / number of comparisons) or re-run the flagged ones on a fresh seed block and keep only the ones that replicate. Say which you did.
- **Continuous metrics** (run length, gold, damage): report mean with a 95% interval (mean ± 1.96·sd/√n for large n; around n = 20 the normal assumption is borderline [S22]) and P10/P50/P90. Percentiles matter more than means for pacing, because a long tail of 40-minute runs is the complaint even when the mean is fine.
- **Mixed populations**: never pool bot tiers, skill tiers or modes before computing a rate. Pooling can reverse a comparison (Simpson's paradox) [S21]. Report per segment, then pooled if useful.

## 6. Bias: survivorship, selection, skill, popularity

Simulation avoids most of these; telemetry and community data have all of them. Name the collection mechanism in every report.

- **Survivorship**: an option that only appears late is only seen by runs that got there, so its "win rate when taken" is inflated by the survival it did not cause. Compare against the baseline win rate *of runs that reached the same point*, not the global one.
- **Selection by the player**: options are picked in states where they are good. The community example: a card with 11% pick rate and 63% win rate looks elite because it is taken in favourable states, while a 51%-pick card sits at 50% against a 49.5% rarity average [S31]. "Pick rate is just the result of a popularity contest" [S31]. The fix is restricted play in simulation (balance-concepts.md §5) or at least a per-card delta (win rate with the card minus overall win rate [S31]) computed within one skill tier.
- **Skill bias**: options favoured by skilled players show inflated win rates even when their intrinsic effect is average; naive conditional win rates differ materially from skill-adjusted ones [S23]. Segment by skill tier or rating before comparing.
- **Self-selected uploads**: community-uploaded run data "can't really extrapolate across users due to … selection bias, both in terms of which users upload and which data is submitted and when" [S30]. Prefer full-population logs; Mega Crit used data "from every run" in early access [S29].
- **Ban / avoid selection**: a heavily banned option's observed win rate comes from the games where opponents allowed it. Riot conditions its win-rate threshold on ban rate for this reason [S24].
- **Small tiers**: top-tier populations are small. Riot widened its Elite bucket from the top 0.1% to the top 0.5% "to provide enough matches for reliable win rate numbers" [S24].

## 7. Thresholds in use (with labels)

These are thresholds other teams use for *their* games. Adopt one only by writing it into your targets sheet with its source; for PvE and single-player games most do not transfer directly.

| Threshold | Context | Source | Label |
|---|---|---|---|
| WR > 54.5% at below-average ban rate (~7%) = overpowered; 52.5% at 5× average ban rate | League of Legends, Average play (below top 10%) | [S24] | Via search |
| WR > 54% below average ban rate, or ban rate ≥ 45% = overpowered; pick + ban < 5% = underpowered | LoL, Skilled play (top 10%) | [S24] | Via search |
| Elite judged by win rate as a function of ban rate; Professional mainly by pick rate | LoL | [S24] | Via search |
| Use rate + win rate read across top-200 and ranked; 53% top-200 / 31% ranked use prompted nerfs; 11% use and 55% WR not nerfed "due to contextual factors" | Clash Royale, 2026 | [S25] | Via search |
| Meta health judged mainly by deck diversity and population share, not a WR line | Hearthstone | [S26] | Via search |
| Tier-1 decks around 53.9%–56.4% WR | Hearthstone, third-party data, Aug 2026 | [S28] | Via search |
| Pick rate < 5% suggests dead; > 40% suggests overpowered (with 4+ options) | community skill heuristic | [S17] | Fetched (secondary) |
| Matchups healthy between 40/60 and 60/40, never worse than 30/70; faction WR 45–55% | community skill heuristic | [S17] | Fetched (secondary) |
| Dominant = > 5% WR advantage over alternatives at comparable skill | community skill heuristic | [S8] | Fetched (secondary) |
| Cost outlier = |actual − expected cost| > 15% of expected | community skill heuristic | [S8] | Fetched (secondary) |
| Efficiency variance > 30–40% without compensating factors indicates imbalance | community skill heuristic | [S17] | Fetched (secondary) |

Pattern worth copying from the studio rows: none of them reads win rate alone. Each pairs it with pick, ban or population share and a skill segment.

## 8. Telemetry: the minimum instrument set

What the studios above converge on (this skill's synthesis of [S24]–[S31]). Blizzard also describes using continuously generated Arena match data to adjust how often cards are offered [S27]: offer rates are a lever only if offers are logged.
- Per option: offered count, pick/use rate, win rate with n, ban/avoid rate where the game has one.
- Segmentation: skill tier or rating, mode, platform, content version (patch).
- PvE / rogue-lite: the check or floor where each run ends, run length, resources at each check, and choices offered vs taken (so pick rate has a denominator).
- Encounter layer: time to kill, damage taken per encounter [S49].
- Economy: currency earned and spent by source and sink per session (economy.md).

Every event needs the build or content version and a stable anonymous player id, because balance comparisons across patches and cohorts are impossible without them. Consent, privacy and store rules for analytics belong to the engineers and to qa-engineer's compliance checks; this skill only specifies what is needed and why.
