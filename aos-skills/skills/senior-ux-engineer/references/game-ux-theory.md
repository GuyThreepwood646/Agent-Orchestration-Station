# Game UX theory: frameworks, heuristics, FTUE, progressive disclosure, feedback and juice
What: the named frameworks this skill reasons with, each reduced to the checks and questions you actually apply to a screen or flow.
When: read while writing a spec (Entry A) or when a review needs a named principle behind a finding; skim the FTUE and juice sections before any onboarding or feedback work.
Evidence: mixed. Apple HIG items are Fetched; Hodent, Pinelle, PLAY/GAP, juice and latency figures are Via search; heuristic lists recalled from memory are marked Unverified and phrased as "commonly attributed". Source tags point into sources.md.

## Contents
1. Hodent's two pillars (usability, engage-ability)
2. Heuristic sets: Nielsen, Pinelle, HEP/PLAY, GAP
3. FTUE and teach-through-play
4. Progressive disclosure in games
5. Feedback and juice (with latency budgets)
6. Turning theory into spec checks (cheat sheet)

---

## 1. Hodent's two pillars

Celia Hodent splits game UX into **usability** (the game can be operated without friction) and **engage-ability** (the player wants to keep playing) [S1]. She notes the usability pillar is close to other industries' heuristics, while engage-ability "is a fuzzier concept" with no solid guidelines yet [S1]. Engage-ability breaks into **motivation** (why players engage), **emotion** (what they feel) and **game flow** (staying focused) [S2]. The book is *The Gamer's Brain* (CRC Press) [S3].

Why it matters for this skill: use usability as a **checklist** (it is concrete enough to pass/fail), and use engage-ability as **questions for playtests** (it is not concrete enough to pass/fail from a desk). Do not write "fun" acceptance criteria; hand those questions to game-playtester.

Usability sub-components commonly attributed to Hodent (Unverified this round; the book was not reachable, so treat the list as a lens, not a quotation) [S3]:

| Sub-component (commonly attributed) | Spec check you can actually apply |
|---|---|
| Signs and feedback | Every player action has an acknowledgement inside the latency budget (section 5); every state change the player must react to has a sign. |
| Clarity | The primary action is identifiable at a glance (squint test); icons have one meaning across the game. |
| Form follows function | Controls look like what they do (draggable things look grabbable; disabled looks disabled). |
| Consistency | Same action, same place, same token, same verb on every screen. |
| Minimum workload | The player never has to remember something the screen could show; count taps for the frequent path. |
| Error prevention and recovery | Destructive or spending actions confirm or undo; errors say what happened and what to do. |
| Flexibility | Settings for text size, motion, audio balance, input (Apple lists the same set for games [S9]). |

Engage-ability prompts (for playtest scripts, not acceptance criteria): Does the player know why they would come back (motivation)? What do they feel at the big moment, and does the presentation support it (emotion)? Where does attention break, and is difficulty or learning pacing the cause (flow)? [S2]

## 2. Heuristic sets

Nielsen's ten heuristics remain the most-used evaluation checklist for game usability [S5], but they were written for desktop software and miss game issues such as camera angles and intuitive control mappings [S4]. Game-specific sets exist to fill those gaps: Federoff (2002), Desurvire's HEP (CHI 2004) and PLAY (2009), and Pinelle et al. (CHI 2008) [S5][S6]. Heuristic evaluation can run before any code exists [S5], which is why this skill runs one on the spec itself.

**Nielsen's ten, as commonly stated** (Unverified this round; nngroup was unreachable) [S8]: visibility of system status; match between system and the real world; user control and freedom; consistency and standards; error prevention; recognition rather than recall; flexibility and efficiency of use; aesthetic and minimalist design; help users recognise, diagnose and recover from errors; help and documentation.

**Game deltas commonly attributed to Pinelle, Wong & Stach** (the paper's framing is Via search [S4]; the item wording below is Unverified): consistent responses to actions; customisable video/audio/difficulty/speed; predictable, reasonable behaviour of computer-controlled units; unobstructed views for the current action; skippable non-playable and frequently repeated content; intuitive, customisable input mappings; controls with appropriate sensitivity and responsiveness; information on game status; instructions, training and help; visual representations that are easy to interpret and minimise micromanagement.

Use: evaluate with Nielsen's list for shared vocabulary with non-game colleagues, then add the Pinelle deltas as extra rows. That combination is what the research note recommends rather than replacing Nielsen [S4][S5].

**HEP / PLAY** (Desurvire; Desurvire & Wiberg) adapt productivity heuristics to games; PLAY is the 2009 revision [S6]. The full category list was not verified, so do not quote it; cite PLAY as the source family when a finding is about playability rather than operability.

**GAP, Game Approachability Principles** (Desurvire & Wiberg) target players "who have the desire to play, yet do not always follow through", and are positioned as a heuristic evaluation, an adjunct to usability testing, and a proactive checklist for first-level tutorial design [S7]. Use GAP as the lens for any FTUE spec.

## 3. FTUE and teach-through-play

Primary guidance (Apple HIG, games; Fetched) [S9]:
- **Teach through play.** Players learn better by discovering mechanics in the game's world, so fold configuration and onboarding into a playable tutorial that helps people "feel successful right away".
- **Written tutorials are a reference**, not a prerequisite for playing.
- **Defer requests until the right time.** Do not stack permission, account and notification prompts before play starts.
- **Let people play as soon as installation completes**; Apple suggests keeping download time to 30 minutes or less.

Practitioner consensus (Via search; vendor numbers not verified) [S59][S60]:
- Introduce **one mechanic at a time** with visual cues (arrows, glows, pointing hands) rather than text walls.
- Do not force account creation at launch.
- Avoid the **onboarding cliff**: when the scripted tutorial ends, keep giving small contextual hints and a reachable Help entry.
- Practitioners cite a window of about 2–3 minutes (some say 90 seconds) to demonstrate value on mobile [S60]. Treat this as a design target to test, not a benchmark to quote; the claim's methodology is not shown.

Do not quote vendor retention percentages (for example "X% of users lost in 3 days") in a spec. They are unsourced marketing figures; instrument your own funnel instead (research-methods.md).

**FTUE spec checklist** (derived from the above):
1. First interactive moment: how many taps and seconds from app open to the first meaningful player action? Write the target, then instrument it.
2. Mechanic introduction order: one row per mechanic with the step that introduces it and the success signal that gates the next one.
3. Every prompt that interrupts play (permissions, account, notifications, store, rating): when it fires and why it cannot come later [S9].
4. Skip and replay: can a returning or experienced player skip, and can anyone replay the tutorial later from Help?
5. Failure inside the tutorial: what happens when the player does the wrong thing twice? (Hint escalation, never a dead end.)
6. Post-tutorial hints: which contextual hints continue, what triggers them, how they retire.
7. Analytics: a step event per completed step with attempt count and duration (research-methods.md section 6).
8. Accessibility: tutorial overlays obey Reduce Motion and text scaling like every other surface [S11].

## 4. Progressive disclosure in games

The general definition (defer secondary features to a secondary screen, rooted in Carroll's "training wheels" work) is commonly attributed to Nielsen Norman Group; it was not verified this round [S61].

The game-specific version this skill applies: gate each new mechanic, option or screen behind demonstrated use of the one before, and keep advanced options out of the first sessions. Apple's "defer requests until the right time" is the same idea applied to system prompts [S9].

Checks:
- For each control on the screen: is it needed on the player's first visit? If not, when does it appear and what unlocks it?
- For each settings or options screen: which items are essential (text size, audio, motion, language) and which are advanced (collapsed or on a second page)?
- For each unlock: is there a moment that introduces it (a sign, a short line, a highlight), or does it just appear?
- Is the disclosure reversible? A player who skipped the tutorial must still be able to find the thing.

## 5. Feedback and juice

**Juice** is layered, exaggerated feedback on a simple action: tweening and easing, squash and stretch, particles, trails, colour, screen shake, sound. Jonasson and Purho's "Juice it or lose it" demonstrated these on a Breakout clone [S45]. A counter-view warns that over-juicing hurts readability [S46]. Both are right: juice should make state changes clearer, never hide them.

**Game feel** (Swink) has three building blocks: real-time control, simulated space, and polish effects that enhance interactions without changing the simulation; "real-time" means the read–decide–act–respond loop closes in under about 100 ms [S47].

**Latency budgets** (all Via search):

| Measure | Figure | Source |
|---|---|---|
| Perceived real-time response | under ~100 ms | [S47][S48] |
| Direct-touch drag latency perceptible | as little as 2 ms (Ng et al.) | [S48] |
| Typical touchscreen latency of mobile devices (at the time of study) | around 100 ms | [S48] |
| Virtual button feedback, recommended | visual 30–85 ms; audio 20–70 ms; tactile 5–50 ms | [S50] |
| Virtual button feedback, quality drops | visual at 100–150 ms; audio and tactile at 70–100 ms | [S50] |
| Acceptable latency, low-attention tapping | around 300 ms | [S49] |
| Acceptable latency, dragging | around 170 ms | [S49] |

Apple's motion guidance (Fetched) [S13]: make motion optional; do not use motion as the only carrier of important information; keep feedback animations brief and precise; avoid adding motion to UI interactions that happen frequently; let people cancel motion; supplement visual feedback with haptics and audio. For games Apple suggests a consistent 30–60 fps and adopting haptics to help players feel the action [S9][S13].

How to spec feedback (because these rules keep juice from fighting accessibility):
1. **Acknowledge first, celebrate second.** The first response to a touch (pressed state, sound tick, haptic) happens on the next rendered frame: one frame is 16.7 ms at 60 fps or 33.3 ms at 30 fps, which keeps the total well inside the button-feedback budget above. Longer effects (particles, slides, counters) may run past 100 ms because the acknowledgement already landed.
2. **Scale juice to meaning.** A feedback hierarchy table: small, medium, big moments, each with a distinct size of response. If a routine tap gets the same fanfare as a win, the win means less.
3. **Juice is a swappable layer.** Durations, easings and amplitudes come from motion tokens, and every juicy effect has a Reduce Motion alternative (usually a fade or an instant state change, per Apple's list in ergonomics-and-a11y.md) [S11]. Baking shake or bounce into gameplay animation makes that impossible.
4. **Never juice-only.** Any information carried by motion or sound is also carried by a static visual (text, icon, number) [S13][S11].
5. **Frequent actions stay quiet.** Repeated actions get the shortest, least intrusive feedback [S13].

## 6. Cheat sheet: theory to spec rows

| If the spec has... | Check with | Row it produces |
|---|---|---|
| A primary action | Clarity, signs and feedback; latency budget | Control row: size, zone, tokens, pressed-state timing, sound/haptic |
| A new mechanic | GAP; teach-through-play; progressive disclosure | FTUE step row with success gate and hint escalation |
| A destructive or spending action | Error prevention and recovery; user control and freedom | Confirm or undo state; error state copy slot |
| Hidden state (timers, opponents' turns, network) | Visibility of system status; game status information | Status indicator and its states; screen-reader announcement |
| Many options | Progressive disclosure; minimum workload | Essential vs advanced split |
| Celebration or failure moments | Engage-ability (emotion); juice hierarchy | Motion rows with Reduce Motion alternative |
| Repeated content | Skippable repeated content (Pinelle delta) | Skip/fast-forward control and its state |

## 7. Game hand-offs (moved from SKILL.md)

Hand these off by role, with a one-line note in the deliverable. Game projects name the roles as follows:

| Area | Role in a game project |
|---|---|
| Visual identity, palette, illustration, whole-system contrast, style-guide audits | `art-director` (you consume its tokens; propose tokens only for new roles) |
| Copy, tone, names, tutorial lines, store text | `narrative-designer` (you define slots, lengths and timing) |
| What the rules are and what the tutorial must teach | `game-mechanics-designer` |
| Difficulty, economy and price numbers | `systems-balance-analyst` |
| Whether it is fun or holds attention | `game-playtester` (you give it the engage-ability questions) |
| Functional bug hunting and regression passes | `qa-engineer` |
| Backend, analytics pipeline, purchases and receipts, architecture beyond the UI layer | `senior-fullstack-engineer` |
| Unity versions, packages, CLI, performance profiling | `unity-engineer` |
| Launching builds, screenshots at sizes, writing the profile | `game-playtest-harness` |
| Merging findings into a go/no-go | `release-triage` |

Acknowledgement and juice rules that used to sit in SKILL.md ("acknowledge first, celebrate second") are in section 5 above.
