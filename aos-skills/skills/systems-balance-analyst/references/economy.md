# Economy analysis

What it is: how to model and test a game economy (in-run currency, meta-progression currency, items): sources and sinks, the health metrics and their working definitions, interest and spend-vs-save mechanics, pricing curves, and a checklist of sink types.
When to read it: whenever a system in scope earns, holds, spends or destroys a resource, including a rogue-lite shop inside a single run.
Evidence quality: definitions and metric names are Via search [S32]–[S39]; the practitioner invariants and simulation recipe are Fetched (secondary) [S33]; Balatro's interest numbers are Via search [S41]; no source published target values for inflation, velocity or days-on-hand, so bands here are for you to set, not to copy. The sink checklist is this skill's working list, not Lehdonvirta's (his lists were not retrieved [S38]).

## Contents
1. The model
2. Invariants
3. Health metrics (working definitions)
4. Simulating an economy: engagement profiles
5. Interest and spend-vs-save
6. Pricing curves and purchases
7. Run economies vs persistent economies
8. Sink checklist
9. What to put in the report

---

## 1. The model

A sink is a way the game removes currency, resources or goods permanently, used with sources to combat inflation [S35]. Sources are also called faucets. The bookkeeping identity [S4]:

```
stock[t+1] = stock[t] + Σ sources(t) − Σ sinks(t)
Total = Starting + Σ Sources − Σ Sinks  (over any period)
```

- Sources > sinks over time → inflation; sinks > sources → deflation, which excludes new players who cannot keep up [S8].
- A stable economy has sources ≈ sinks; "controlled inflation" (sources slightly above sinks) is a deliberate choice some designs make [S4].
- Passive sources (idle or offline income) raise supply while players are away and are a common inflation driver [S36].
- Inflation management means adding sinks to counter new generation so new sources can be added "without devaluing that currency" [S32].

Model the economy as a discrete-time state machine per player (per turn, round, session or day, whichever the game's rhythm is) and draw the value chain: every source, every sink, every conversion between resources. Daniel Cook's "value chains" idea, as cited by [S33], treats a source with no downstream sink as a design defect. Machinations is the standard diagram-and-simulate tool for this; its free Community tier covers individuals and studios under US$100k revenue or funding [S19]. A spreadsheet or the skeleton script works too.

## 2. Invariants

From a practitioner recipe [S33] (Fetched secondary); check each and report violations as findings:
- Every source has at least one reachable sink.
- No strictly dominant purchase (an item that is always right to buy regardless of state).
- One source of truth for economy numbers (a spreadsheet or data file), with game configs exported from it and never hand-edited.
- When drift is positive, prefer adding or widening sinks over cutting sources, because a cut source reads to players as a nerf.
- Keep a change log of predicted drift and rationale for every economy change; roll out risky changes to a segment first via remote config where the game has one.

## 3. Health metrics (working definitions)

Unity's economy guide lists these as the combined health metrics: inflation rate, currency velocity, sink-to-faucet ratio, days-of-currency-on-hand, payer conversion rate, ARPPU [S34]. It does not publish targets, and the definitions below are this skill's working ones; state them in your report so the numbers can be reproduced.

| Metric | Working definition | Reads as |
|---|---|---|
| Net drift | earned − spent per player per session (or per run) [S33] | the headline number; sign and size vs the target band |
| Sink-to-faucet ratio | total removed ÷ total created over a period | 1.0 steady; < 1 inflating; > 1 deflating |
| Inflation rate | period-over-period change in median currency held at equal progression | whether players are getting richer faster than the game expects |
| Currency velocity | amount spent in a period ÷ average amount held | low velocity = hoarding (nothing worth buying, or saving is rewarded) |
| Days (or sessions) of currency on hand | amount held ÷ average spend per day (or session) | how long a player could go without earning |
| Holdings by percentile | P10/P50/P90/P99 currency held by cohort [S33] | whether the top end is running away from everyone else |
| Sink participation | share of players who used each sink in the period [S33] | dead sinks, and sinks that only whales use |
| Payer conversion, ARPPU | share of players who pay; revenue per paying user [S34] | only for games with real-money purchases; flag and hand monetisation design to game-mechanics-designer |

For a premium or single-player game, drop the monetisation rows and keep the rest.

## 4. Simulating an economy: engagement profiles

Recipe from [S33] (which cites Adams & Dormans, *Game Mechanics: Advanced Game Design*, ch. 5): simulate low, median and high engagement profiles for a fixed number of sessions, record net currency drift for each, and tune until drift sits in the target band for all three. A change that fixes the median player and breaks the high-engagement one is not a fix.

Add to that for in-run economies:
- Run the economy through the bot tiers too (random, greedy, planner, degenerate always-spend and always-save), because the policy decides how much currency sits idle.
- Record holdings at each shop or spend point, what was affordable, what was bought, and what was never bought across all runs (dead purchases).
- Record the income split by source, so a tuning change can target one source.

## 5. Interest and spend-vs-save

Interest on held currency builds a spend-vs-save decision directly into the economy. It is rare: one design commentary calls it "exceedingly rare … even in the strategy genre", with Auto Chess the other notable precedent, and describes Balatro's money as "a passive scaling engine" [S42].

Balatro's numbers as reported by a guide and the community wiki [S41] (Via search): $1 interest per $5 held at the end of each blind, capped at $5 when holding $25 or more; the Seed Money voucher raises the cap and its upgrade Money Tree allows $20 per round at $100 held; the To the Moon joker adds another $1 per $5 held, so interest can reach $40 per round. The guide's advice, "spending down to $0 in the shop feels productive, but it cuts off interest income", is the tension working as designed. The ante score requirements are commonly described as rising faster than income [S43, unverified], which is what makes saving risky.

Interest is a positive feedback loop on saving, so it needs counter-pressure. The usual three: a hard cap on interest; difficulty that scales faster than income, so under-investing gets punished; and rising prices on rerolls or shop refreshes. Analyse it like this:
1. **Does the lever bind?** Measure how often held currency reaches each interest step and the cap. If players rarely hold enough to earn interest, the mechanic is decorative; changing the cap will show a zero delta.
2. **Break-even.** For a purchase costing c at holdings g with R rounds left, the interest given up is roughly R × (interest(g) − interest(g − c)), plus the compounding of that interest. Compare with the purchase's measured value (the change in clear rate from buying vs not, from paired-seed sims). The design is working when the answer changes with the state of the run; if it never does, one side dominates.
3. **Policy sweep.** Sweep a save-threshold parameter on a bot from "spend everything" to "hoard" and plot clear rate. A healthy curve has an interior peak. A curve that is monotonic in either direction means one policy dominates. The skeleton's toy shows the failure: clear rate falls from about 90% at threshold 0 to about 18% at threshold 20, so saving never pays (toy numbers, computed 2026-09-30).

## 6. Pricing curves and purchases

- Price an upgrade ladder so cost grows faster than benefit, making each step slightly less efficient than the last [S4]; tabulate benefit per unit cost and flag any step that is more efficient than the one before it.
- Put shop items on a cost curve like any transitive set (balance-concepts.md §2), with price as the cost.
- Check affordability at each shop visit for each profile: what share of offers could the player afford, and did any offer change the next fight's outcome? A shop where nothing affordable matters is a dead decision, even if the economy's totals look fine.
- Look for strictly dominant purchases [S33] and never-bought items (dead purchases); both are the economy's version of dominant and dead options.

## 7. Run economies vs persistent economies

- **Run economy** (resets each run): inflation across sessions does not exist, but drift within a run does. The question is whether income and prices keep the spend-vs-save decision alive at every shop, from the first to the last. Report holdings and affordable-offer share per shop visit.
- **Persistent / meta economy** (carries across sessions): inflation is the main risk; evaluate with the section 3 metrics over simulated days or weeks per engagement profile. F2P economies add real-money sources and time-skip sinks; a model of monetising impatience exists [S40], and managing sources and sinks is described as a core F2P design job [S37]. Macroeconomic framing is in [S39].
- Many games have both. Keep them in separate tables, because a meta currency drip into runs (starting gold unlocks, for example) couples them and can silently break the run economy.

## 8. Sink checklist

Lehdonvirta's GDC talk catalogues six currency sinks and eleven item sinks with a spreadsheet method for simulating their impact [S38]; those lists were not retrieved. The checklist below is this skill's working list for spotting missing sinks. It is not his taxonomy.

**Currency sinks**
- Consumable purchases (used up on use).
- Upgrades and levelling with rising cost curves.
- Rerolls and shop refreshes (often with escalating prices).
- Repair, upkeep or maintenance.
- Fees and taxes on trades, auctions, transfers or crafting.
- Entry fees for modes, events or attempts.
- Respec or undo costs.
- Cosmetics and vanity (pure sinks with no power, useful for late-game surplus).
- Time-skips (pay to finish sooner) [S40].
- Caps and overflow (anything above a hard cap is lost).
- Decay or expiry of held currency (use sparingly; feels punitive).

**Item sinks**
- Consumed on use.
- Durability and breakage.
- Crafting inputs (items destroyed to make others).
- Salvage or disenchant (item destroyed for a lesser resource).
- Upgrade fodder (items fed into another item).
- Collection turn-ins, quests or donations.
- Loss on death or failure.
- Expiry, seasons and rotation.
- Trade taxes paid in items.
- Inventory limits (forced discard).

Randomised paid rewards (loot boxes, gacha) are also sinks, with regulatory and store-policy constraints; route those to qa-engineer's compliance checks and to narrative-designer for store copy.

## 9. What to put in the report

- A value-chain diagram or table: every source, sink and conversion, with the constants that drive each.
- Net drift per session or run for each engagement profile and bot, with an interval, against the target band.
- Sink-to-faucet ratio, holdings percentiles, velocity, days on hand (persistent economies).
- Per shop visit: holdings, affordable-offer share, purchases, never-bought items.
- Lever binding for every interest step, cap and threshold.
- Invariant violations from section 2.
- For each proposed change, the delta table from simulation-workflow.md §10 across all three profiles.
