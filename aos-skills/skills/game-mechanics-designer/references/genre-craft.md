# Genre craft: card games and rogue-lites
What it is: what named designers and shipped games say about luck, card design, run structure, build identity, unlock pacing, bosses and difficulty, with each point's evidence label, followed by the skill's working rules for those topics.
When to read it: when the mechanic is a card, deck, draft, shop, relic/joker/perk, run structure, boss, unlock, or difficulty ladder, or when a review needs a precedent.
Evidence quality: mixed. Talk titles, dates and short quotes are Via search [S18]–[S34]; structural details of specific games are Unverified [S51]–[S55] and phrased as "commonly described". Sections marked "Working rules" are the skill's inference.

## Contents
1. Richard Garfield on luck
2. Mark Rosewater's twenty lessons (labelled)
3. Slay the Spire: metrics-driven balance (GDC 2019)
4. Balatro: timeline and tuning loop
5. Into the Breach: cutting, RNG and difficulty (GDC 2019)
6. Hades: Early Access and a meta loop that rewards failure
7. Working rules: run structure
8. Working rules: variance
9. Working rules: build identity and offered choices
10. Working rules: unlock pacing and meta-progression
11. Working rules: bosses and difficulty ladders
12. What to instrument (hand to systems-balance-analyst)

## 1. Richard Garfield on luck
Via search [S18]: Garfield defines luck as "uncertainty in outcome: as long as you can't predict the outcome, we'll call it luck", so chess has luck too because the mind cannot take in all its complexity. Designers tend to design luck out because "game designers tend to be game players who like things that highlight their skill"; when the goal is a broad audience (beginners and experts, casual and serious) "luck will have a place". Luck "will always be better if it feels like the player is in control."

Via search [S32]: Netrunner (1996) was his second attempt to fix Magic's problems; in it two experienced players could have a tense game from a random starter deck, and a spending deficit was easier to overcome.

Commonly attributed, Unverified [S51]: the orthogame (the formal game) versus the metagame (what players bring to, take away from, and do between games), from his "Lessons from Magic" essay.

## 2. Mark Rosewater's twenty lessons (labelled)
"Twenty Years, Twenty Lessons", GDC, 17 March 2016 [S19]; full text in two Making Magic columns [S20]. Only five were confirmed in search content. The rest are from memory and must be checked against [S20] before quoting.

| # | Lesson | Label |
|---|---|---|
| 1 | Fighting against human nature is a losing battle | Via search [S19] |
| 2 | Aesthetics matter | Via search [S19] |
| 3 | Resonance is important | Unverified |
| 4 | Make use of piggybacking | Unverified |
| 5 | Don't confuse "interesting" with "fun" | Unverified |
| 6 | Understand what emotion your game is trying to evoke | Unverified |
| 7 | Allow the player the ability to have a sense of ownership | Unverified |
| 8 | The details are where the players fall in love with your game | Unverified |
| 9 | Allow your players the ability to express themselves | Unverified |
| 10 | Leave room for the player to explore | Via search [S19] |
| 11 | If everyone likes your game but no one loves it, it will fail | Unverified |
| 12 | Don't design to prove you can do something | Unverified |
| 13 | Make the fun part also the correct strategy to win | Unverified |
| 14 | Don't be afraid to be blunt | Unverified |
| 15 | Design the component for the audience it's intended for | Unverified |
| 16 | Be more afraid of boring your players than challenging them | Unverified |
| 17 | You don't have to change much to change everything | Via search [S19] |
| 18 | Restrictions breed creativity | Via search [S19] |
| 19 | Your audience is good at recognizing problems and bad at solving them | Unverified |
| 20 | All the lessons connect | Unverified |

Numbering follows memory and may not match the talk's order. The ones this skill leans on are the confirmed five: a rule that fights what players naturally do will lose; a small numeric change can flip a whole strategy space, so tune in small steps and re-check the map; a restriction (slot limit, one-per-run, a boss rule) often creates more interesting play than another option.

## 3. Slay the Spire: metrics-driven balance (GDC 2019)
Anthony Giovannetti (Mega Crit), "'Slay the Spire': Metrics Driven Design and Balance", GDC 2019, 20 March 2019 [S21]. Via search [S21][S23]:
- "Every card should have its place", avoiding overpowered effects so several strategies stay viable.
- An internal Slack channel and a metrics server gathered player data; "metrics can be misleading if not carefully interpreted."
- Weekly Early Access updates, Discord feedback, Ascension levels and watching streamers shaped balance.
- The game sold over 1M copies in its first year of Early Access.

Commonly attributed to the talk, Unverified until the slides [S22] are checked [S52]: per-run pick rates at reward screens, win correlation, floor reached, deaths by enemy, relic picks; data cut by Ascension level and player skill so a card popular with new players but weak at high Ascension is not misread; Ascension as 20 stacking difficulty modifiers added during Early Access.

What the skill takes from it: telemetry is a prompt for a question, never an answer on its own; segment before concluding; pair every number with a qualitative channel.

## 4. Balatro: timeline and tuning loop
Via search:
- Working title "Joker Poker"; inspired by the card game Big 2 and videos of Luck Be a Landlord, reworked into facing off against a score requirement [S25].
- First concept December 2021; about three years of development; released February 2024, published by Playstack [S27].
- Scoring is Chips × Mult; LocalThunk said he did not know where the idea came from but "it seemed very natural for a scoring system" [S26]. Jokers are the main way to alter scoring: adding chips or mult, multiplying mult, paying money, creating or copying cards, or changing hand and discard counts [S26].
- Balance came from "a very long beta/demo process for like seven months, releasing a card or Joker and then seeing if it was way too overpowered, nobody takes it, or it's too niche, and more often, if the effect just isn't good, he just gets rid of it" [S24].
- GDCA 2025: Game of the Year, Best Debut, Best Design, Innovation Award [S28]. No GDC design talk by LocalThunk was found.

Commonly described, Unverified [S53]: 8 antes of three blinds (Small, Big, Boss), with boss blinds imposing a rule change; a shop between blinds; five joker slots; eight Stakes as a difficulty ladder; unlocks widen options rather than add power.

What the skill takes from it: a scoring formula with two multiplied terms makes every modifier legible (it clearly feeds one term or the other); the four cut reasons in the quote (overpowered, never taken, too niche, simply not good) are a ready checklist for reviewing any card, relic or perk.

## 5. Into the Breach: cutting, RNG and difficulty (GDC 2019)
Matthew Davis (Subset Games), "'Into the Breach' Design Postmortem", GDC 2019 [S29]. Via search: four years of development after FTL; the talk covered years of cut content and iteration, deciding what to cut, borrowing from other games while staying original, choosing the right difficulty, and how much RNG to use.

Commonly drawn from it, Unverified [S54]: showing enemy intents and keeping damage deterministic so that a loss reads as the player's mistake; short missions so failure is cheap.

What the skill takes from it: the amount of randomness is a design decision to argue for, not a default.

## 6. Hades: Early Access and a meta loop that rewards failure
Via search: Hades was developed in Early Access with a more organised process than Supergiant's earlier games [S31]; Greg Kasavin said Early Access "turned out to be beneficial" even for a story-heavy game, and the game has over 22,000 lines of dialogue [S30]. No Supergiant mechanics talk on Hades was found.

Commonly described, Unverified [S55]: god boons as the build-identity system with duo boons rewarding pairings; the Mirror of Night as permanent meta-progression; the Pact of Punishment ("Heat") as an opt-in difficulty ladder the player composes, unlocked after a first clear; God Mode as an assist option; failed runs still advance the story, so losing feeds the meta loop. No God Mode numbers are given here because none were confirmed.

## 7. Working rules: run structure
These rules are the skill's synthesis from sections 1–6 [S57] and are phrased as defaults to argue against, not laws.
- Keep runs short and self-contained enough that a loss costs little; state the target run length in minutes from the profile's product docs, not from this file.
- Give the run a visible shape (acts, antes, floors, streets) so the player can plan and feel progress. Alternate intensity with respite; a secondary source recommends this and pure skill-check rooms [S34].
- Put a decision between every fight or scoring round (shop, draft, path, rest), because the run loop is where build decisions live.
- Write down the curve you intend (exponential and inverse curves are both in use [S33]) and ask systems-balance-analyst to check the real curve against it.

## 8. Working rules: variance
- Budget luck per mechanic with the variance worksheet (frameworks.md 12.3), because Garfield's point is that luck is welcome when the player keeps control [S18].
- Prefer randomness the player sees before deciding (what is offered, what is drawn) over randomness that decides the result after the choice, when the aesthetic is challenge. Into the Breach is the commonly cited example [S54].
- Every random source should have at least one lever (reroll, discard, skip, ordering, information) or a stated reason for having none.
- The amount of RNG is a stated design decision [S29]; write the reason in the spec's intent section.

## 9. Working rules: build identity and offered choices
- A build is what a player can name about their run ("the poison run", "the pairs deck"). If a player cannot name their run by the midpoint, build identity is weak.
- Offer a few options drawn from a larger pool instead of letting players pick from the whole pool; the offer is where Meier's interesting decision lives [S12], and it keeps runs different.
- "Every card should have its place" [S21]: each item needs at least one build where it is the right pick. Use Balatro's four cut reasons [S24] as the review checklist: overpowered, never taken, too niche, simply not good.
- Scoring formulas with legible terms (Chips × Mult [S26]) let players reason about synergy; a formula nobody can reason about hides the build.

## 10. Working rules: unlock pacing and meta-progression
- Decide whether unlocks add options (more cards, decks, modes) or power (permanent stat boosts). Option-widening unlocks keep a skilled first run fair and are commonly described for Balatro [S53]; power unlocks create an inverse difficulty curve that must be tuned on purpose [S33].
- Gate complexity, not fun: early unlocks should introduce one new skill atom each (frameworks.md section 5), so the chain teaches itself.
- If losing gives nothing, players stop after losses; Hades is commonly described as rewarding failed runs with story and meta progress [S55]. Decide what a lost run gives.
- Put the unlock schedule in the numbers table with the run count at which each item appears, and ask systems-balance-analyst to estimate when a median player reaches it.

## 11. Working rules: bosses and difficulty ladders
- Design each boss to check one thing the player should have learned, and state which dominant strategy it punishes, because a boss that punishes nothing in particular is only a stat wall. A secondary source says act bosses test skill and meta-power and should be beatable "within a few attempts" [S34].
- Prefer visible, opt-in difficulty ladders (Ascension-style stacking modifiers, Stakes, Heat) over hidden adjustment [S21][S52][S53][S55].
- Treat covert dynamic difficulty adjustment (DDA) as a risk: recent literature warns that hidden or monetisation-driven DDA can manipulate players and distort fairness, and recommends disclosure, keeping it out of monetised contexts, and letting players toggle or limit it [S35][S36]. Read Hunicke's original case too [S37]. If the design uses DDA, say so in the spec and make it switchable.

## 12. What to instrument (hand to systems-balance-analyst)
The designer names the questions; systems-balance-analyst owns the queries, sample sizes and confidence intervals.
- Pick rate as selection frequency relative to alternatives [S38]. The denominator should be "times offered", not "runs", which is common practice but Unverified [S56]; say which you mean.
- Win rate: a large deviation from 50% flags a problem in symmetric competitive play [S38]. In single-player runs there is no 50% baseline, so compare against the run win rate for the same difficulty tier.
- Impact once used, like 17Lands' "Win Rate when Played" [S39], separates "good when drawn" from "picked by strong players".
- Beyond raw win rate, clustering and simulated metagames can reveal balance problems earlier [S40][S41].
- Segment by difficulty tier and player experience before drawing conclusions, because Mega Crit warned that metrics mislead when read carelessly [S21].
- Commonly collected per run in card rogue-lites (Unverified [S52][S56]): seed, character/deck, difficulty, depth reached, outcome, offers versus picks, skips, deaths by encounter, currency curve, unlock timing, session length.
