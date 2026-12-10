# UX research and evaluation methods, questionnaires, funnels and event names
What: how to evaluate a screen or flow (heuristic evaluation, cognitive walkthrough, think-aloud, RITE), which short questionnaire to use, and how to instrument a flow as a funnel with stable event names; each with a template.
When: during Entry A to evaluate the spec before code, when asked "why do players drop off / get stuck", when planning a usability session, and when writing the analytics section of any spec.
Evidence: RITE, UMUX-Lite, funnel and event-name guidance are Via search; SUS details, cognitive-walkthrough questions and participant-count rules are Unverified and phrased as commonly attributed; the minimum event set is this skill's recommendation built from those sources.

## Contents
1. Choosing a method
2. Heuristic evaluation (desk, before code)
3. Cognitive walkthrough (step-by-step learnability)
4. Think-aloud usability session
5. RITE (fix between participants)
6. Questionnaires: UMUX-Lite and SUS
7. Funnels and event names
8. Writing a research finding

---

## 1. Choosing a method

| Question | Method | Needs | Cost |
|---|---|---|---|
| Does this spec break known usability principles? | Heuristic evaluation (section 2) | the spec or a build | low; no players |
| Will a first-time player find each next action? | Cognitive walkthrough (section 3) | step list and screens | low; no players |
| Where do real players get confused, and why? | Think-aloud session (section 4) | a build and a small round of target players | medium |
| We have a prototype and want it fixed fast | RITE (section 5) | a build that can change between sessions | medium; team on call |
| How usable did it feel, in a number? | UMUX-Lite / SUS (section 6) | after a session | very low |
| How many players drop, and at which step? | Funnel analytics (section 7) | instrumented build, live or beta players | ongoing |
| Is it fun, does it hold attention? | Not this skill: hand to game-playtester | | |

Desk methods first (they are cheap and run on the spec), players second (they find what experts cannot predict), analytics third (they show scale, never the reason). A funnel drop tells you where; a think-aloud tells you why.

## 2. Heuristic evaluation

Heuristic evaluation can run before code exists [S5]. Procedure:
1. Pick the list: Nielsen's ten plus the game deltas (game-ux-theory.md section 2) [S8][S4]; for FTUE add GAP [S7].
2. Walk every screen state in the spec's state matrix, not only the happy path.
3. For each violation, log one row. Several independent evaluators find more than one; three to five evaluators is commonly attributed to Nielsen (Unverified [S8]). When you are the only evaluator, say so in the report.
4. Rate severity with the project's vocabulary (profile: Report conventions). If it has none, use this skill's scale: **Blocker** (player cannot complete the task), **Major** (completes with errors or help), **Minor** (friction or slowness), **Polish**.

Log template:

| ID | Screen / state | Heuristic | What happens | Why it hurts the player | Severity | Fix |
|---|---|---|---|---|---|---|

## 3. Cognitive walkthrough

For each step of a task, ask the four questions commonly attributed to Wharton, Rieman, Lewis and Polson (1994) (Unverified [S55]):
1. Will the player try to achieve the right effect?
2. Will the player notice that the correct action is available?
3. Will the player associate the correct action with the effect they want?
4. If the correct action is performed, will the player see that progress is being made?

A streamlined two-question version is commonly attributed to Spencer (2000) (Unverified [S55]): will the player know what to do at this step, and if they do it, will they know they did the right thing?

Template (one row per step; every "no" becomes a spec change or a finding):

| Step | Correct action | Q1 goal | Q2 visible | Q3 associated | Q4 feedback | Fix if any "no" |
|---|---|---|---|---|---|---|

Walk it as a first-time player with no prior knowledge of the game's vocabulary; for FTUE flows this is the most valuable desk check, because it forces every mechanic to have a visible cue and a visible success signal.

## 4. Think-aloud usability session

Script skeleton:
1. Intro: "We are testing the game, not you. Please say what you are thinking as you play." Do not demonstrate.
2. Background: prior experience with the genre and platform (one or two questions).
3. Tasks: realistic goals, not instructions ("Get your first reward", not "Tap the chest icon"). One task per flow the spec covers.
4. During: record screen, touches and voice. Prompt only with neutral nudges ("What are you thinking?"). Note hesitation, wrong taps, verbal confusion, and the moment of understanding.
5. After: UMUX-Lite (section 6), then open questions: "What was hardest?", "Anything you expected to do but could not?"
6. Log each issue with participant, task, timestamp and quote.

Participant counts: a claim that five users find about 85% of usability problems is commonly attributed to Nielsen (Unverified [S8]); practitioners run small rounds and repeat. For a game, recruit players who match the target audience and include some who are new to the genre, because experts skip the problems newcomers hit (GAP's target group [S7]).

## 5. RITE (Rapid Iterative Testing and Evaluation)

Pioneered at Microsoft Game Studios and Microsoft Research: analysis and changes happen after every participant; once a problem is identified and a fix is clear, the change is made before the next session, often after one to three participants hit the issue [S51]. In the Age of Empires II case, after RITE with 10 participants, the next 6 needed no changes, which serves as a verification step [S51]. Critics warn about over-fitting to early participants [S52].

How to run it here: keep a change log per session; decide in advance who can change what between sessions (the spec, copy, a token, a prefab); use "N consecutive sessions with no new change" as the stop rule and report N; re-check every fix against the accessibility table, because quick fixes often shrink targets or add motion.

## 6. Questionnaires

**UMUX-Lite** (Lewis, Utesch & Maher, CHI 2013; Via search) [S53]: two items, "This system's capabilities meet my requirements" and "This system is easy to use". Reliability estimates .82 and .83; correlation with SUS .81; UMUX-Lite means run slightly lower than SUS but can be adjusted by linear regression. Scored 0–100. Best fit for game sessions because it takes seconds; replace "system" with "game" or the screen name consistently and report that you did.

**SUS** (System Usability Scale; Brooke 1996): ten items, scored 0–100. A commonly cited average near 68 across studies is attributed to Sauro and Bangor (Unverified [S54]); do not present a grade or percentile mapping without reading the source.

Neither measures fun or motivation. For player-experience questionnaires hand off to game-playtester.

## 7. Funnels and event names

What sources say (Via search):
- GameAnalytics: onboarding events typically include `tutorial_started`, `tutorial_step_completed` and `tutorial_completed`, combined with progression and monetisation events; onboarding is one of the most important funnels; a clean setup connects onboarding, progression, monetisation, resource flows and error events [S56].
- Roblox: log a funnel step after the player completes it; be consistent about when you call it and use easy-to-interpret names [S57].
- General mobile apps: a small core set (app opened, onboarding completed, core value events, conversion) in a tiered taxonomy separating engagement from value delivery [S58].

Rules this skill applies (because each one turns a drop-off chart into a usability finding):
1. **Fire on completion, not on display.** A step counts when the player did the thing.
2. **Exactly once, at a defined moment.** Write the moment in the spec ("on the frame the confirm animation starts", "on server acknowledgement").
3. **Stable, lower_snake_case names** in one constants file or through the project's analytics port; never inline strings at call sites.
4. **Attempts and duration** on every step event, so repeated failure shows up as a number.
5. **A `screen_view{name}` per screen or panel**, so drops can be attributed to a place.
6. **No personal data in properties**; follow the project's analytics port and privacy policy (profile: Source of truth, architecture doc).
7. **Match the existing taxonomy.** If the project already names events (discovery), extend it; renaming breaks historical funnels.

Recommended minimum set for a first session (this skill's recommendation, derived from [S56][S57][S58]; rename to the project's taxonomy):

| Event | Fires when | Properties |
|---|---|---|
| `app_open` | app reaches first interactive frame | `cold_start`, `ms_to_interactive` |
| `first_launch` | first ever `app_open` on the install | |
| `screen_view` | a screen or panel becomes visible | `name`, `from` |
| `tutorial_start` | first tutorial step shown | `variant` |
| `tutorial_step` | player completes a step | `index`, `name`, `duration_ms`, `attempts` |
| `tutorial_skip` | player skips | `index` |
| `tutorial_complete` | last step completed | `duration_ms` |
| `first_core_loop_complete` | first full loop of the core activity | `duration_ms`, `result` |
| `settings_changed` | any setting changes | `key`, `value` (include text size, Reduce Motion, audio) |
| `error_shown` | any error state displays | `code`, `screen` |

Derived metrics to put in the spec's "questions this answers": step-to-step conversion, median time per step, skip rate, tutorial completion to first core loop, D1/D7 retention split by tutorial completion. No benchmark rates were found for "good" tutorial completion or D1 in this research, so set targets from the project's own baseline rather than quoting industry numbers.

Event spec template (one row per event in the screen or flow):

| Event | Fires when (exact moment) | Properties (type) | Question it answers | Funnel / position |
|---|---|---|---|---|

## 8. Writing a research finding

`ID (Severity) One-line problem.` Where (screen, state, step), who (participant or method), what happened (observed behaviour, quote or metric), why it hurts (heuristic or principle with source tag), fix (spec or code change, with the token or component), how we will know it worked (the event, metric or re-test).
