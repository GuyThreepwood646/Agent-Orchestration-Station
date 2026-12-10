# Delivery and barks: pools, repeats, reading time, length caps, stage directions
What this is: how to judge text as it is delivered (not as it reads in a file): bark pool design, no-repeat primitives, reading speed and on-screen time, UI length caps and expansion, stage directions as promises, and a bark-sheet template for writing.
When to read it: when the coverage matrix reaches the Delivery column, before a live pass, and before writing any bark or pop-in batch.
Evidence quality: bark craft is Via search [S12]–[S14]; ink primitives Fetched [S15]; reading speeds are subtitling norms Via search [S16][S17], not game or phone-specific standards; UI caps are a vendor heuristic Via search [S18]. Formulas marked "derived" are this skill's arithmetic from those sources.

## 1. Barks and systemic dialogue
- A bark is a line a character says on a trigger with no player action required [S14]. Systemic dialogue is "the stuff that players are going to be hearing the most often", so it "had better be good" (Richard Dansky) [S12].
- Repetitive barks "quickly become annoying" [S14]. Variety is expensive: writing variants "gets really awkward – and really long – really fast" [S13]. That tension is why pool design matters more than any single line.
- Practice example: *Splinter Cell: Conviction* swapped whole bark sets by enemy type and campaign progress, with deep pools [S12]. Swapping by context and progress is the sourced basis for escalation-by-act.

### Pool design checks
| Check | How | Finding when |
|---|---|---|
| Trigger map | List every trigger, its eligibility (state, act, flags), priority, fallback pool | A specific moment falls through to a generic line; two triggers fire at once and overlap |
| Frequency vs depth | Estimate firings per session per trigger (from play or code); compare with pool size | Pool smaller than firings per session with no recency guard |
| Recency | Find the selection code: random, shuffle bag, sequence, recency window, seen-flags | Plain random with no repeat guard on a frequent trigger; the same line twice in a row is possible |
| Salience | Rare, high-stakes moments get their own lines (craft.md §4, [S9]) | The biggest moment draws from the generic pool |
| Silence | Moments that matter have a line; filler moments may be silent | Chatty on routine events, silent on the climax |
| Tone at extremes | Read the lines that fire on the worst loss and the best win | A joke that mocks the player after a bad loss; a flat line after a great play |
| Once-only persistence | Where seen-flags live; reinstall, second account, second device | A once-only line replays, or never plays for a veteran |

### No-repeat primitives (engine-agnostic)
ink documents the vocabulary [S15]: a **sequence** ("stopping block") shows the next element each time and sticks on the last; **once-only** alternatives show each once, then nothing; **cycles** (`&`) loop; **shuffles** (`~`) randomize. Equivalents in code you may find: a shuffle bag (deal all before repeating), a recency window (exclude the last *k* lines), a per-line seen-flag (persisted or per-session), and a cooldown per trigger.

### Sizing a pool (derived)
No source gives a recommended number of variants per trigger. Size from frequency instead:
- No repeat within a session needs a pool at least as large as the trigger's firings per session, or a sequence that ends in silence.
- With a recency window of *k*, a pool of *k*+1 guarantees no repeat within *k* firings; the player still notices a cycle if the session is long.
- A shuffle bag can repeat across the bag boundary (last line of one bag, first of the next); check the code guards it.
State the firing estimate and its basis in the finding so the owner can argue with the number.

## 2. Reading speed and time on screen
Subtitling norms are the best available proxy; no phone-specific reading figure was found.

| Norm | Value | Source |
|---|---|---|
| Adult comfortable reading | 150–180 wpm (160–180 in one guideline) | [S16] |
| Children's content | 120–140 wpm | [S16] |
| Game subtitle target | 15–20 characters per second | [S17] |
| Minimum on screen | about 1.5 s even for short lines | [S16][S17] |
| Maximum for a full two-line caption | about 7 s | [S16] |
| Lines per subtitle | at most two; narrower lines read more easily | [S17] |

**Minimum display time (derived):** `max(1.5 s, characters ÷ 15)` for a conservative floor, `max(1.5 s, characters ÷ 20)` as the fast end. In words: `words ÷ 3` seconds at 180 wpm, `words ÷ 2.5` at 150 wpm.

| Characters | at 15 cps | at 20 cps |
|---|---|---|
| 30 | 2.0 s | 1.5 s (floor) |
| 60 | 4.0 s | 3.0 s |
| 70 | 4.7 s | 3.5 s |
| 90 | 6.0 s | 4.5 s |
| 120 | 8.0 s | 6.0 s |

Use the 15 cps column when the audience includes children or the line competes with gameplay for attention. A line that auto-dismisses faster than the 20 cps column is a Delivery finding; one that must be read during a timed decision is worse. Letting players advance text at their own pace and adjust text speed is common accessibility practice; hand implementation to senior-ux-engineer.

## 3. UI length caps and text expansion
- The project's own caps (bible or UX doc, from the profile) win. Without them, a localization vendor's heuristic is: buttons about 12 characters, menu headers 10, notifications 80 (may wrap), system messages 60 (should not wrap) [S18]. That is a heuristic, not a standard; say so when you cite it.
- Annotate each UI string with hard and soft limits and check length per string [S19].
- Expansion from English: German 30–40%, French and Spanish 15–25%, Finnish 50–80% [S18]; design with at least 30–40% spare room [S47]. A line at 95% of its cap in English will overflow in German. `string_inventory.py --expansion 1.4` flags these as TIGHT.
- Auto-shrinking text hides overflow in English and fails in translation; when a surface auto-sizes, check the smallest size it can reach against the project's minimum type size (the art-director and senior-ux-engineer own that number).

## 4. Stage directions are promises
Every stage direction in a script or bible ("*she slams the ledger shut*", "*the lights flicker*", "*beat*") is a requirement on animation, audio, art or timing. In an audit:
1. List every stage direction with its beat.
2. On a live pass, check the build does it, at that moment.
3. If the build cannot and will not: rewrite the direction or the line so the text stops promising it (your fix). If the build should: file it and hand off (art-director for visuals, senior-ux-engineer for timing and layout, qa-engineer if it is a defect).
Stage directions that the player sees as text (italic asides in a bubble) also count toward length and reading time.

## 5. What only a live pass shows
Use game-playtest-harness for the environment, safety rules and evidence levels. Look for:
- Where the eye is when a line appears (over the play area, under a thumb, at the far edge from the action).
- What else is on screen: a line covering information the player needs, or covered by another panel.
- Interruption: a beat cut off by another screen, two lines stacked, a line lost behind a transition.
- Skip affordance: can the player skip, and does skipping skip once-only content forever?
- Cadence over a full session: too chatty, too quiet, silent at the moments that matter.
- The order a real player meets content, which is the order the set-up/pay-off ledger must be checked in.
- Sizes: at least the smallest phone and one tablet size from the profile's **Engine and launch → sizes**.

## 6. Bark sheet template (for writing and for handing to VO and localization)
The industry deliverable is a sheet with word counts, notes for voice talent and asset IDs [S5]. Columns:

| Key / asset ID | Speaker | Trigger | Conditions (act, flags) | Priority | Text | Chars | Words | Cap | Once / cooldown | VO note | Loc note (context, placeholders, gender/plural) | Status |

Keys should be stable and meaningful (`bark.shop.greet.act2.03`), because VO files, translations and analytics will reference them long after the text changes.
