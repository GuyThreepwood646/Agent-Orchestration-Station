# Methods: sessions, observation, instruments, funnels, retention
What: how fun is measured with players and by an expert, with the numbers the field uses and where those numbers conflict.
When: when timing a journey or funnel, when writing the "study to run with players" section, when choosing a questionnaire, and before quoting any retention or FTUE benchmark.
Evidence: two Google Play / Android pages were Fetched; everything else is Via search (summaries), with Unverified items marked "commonly attributed". Sections marked "Inference" are proposals synthesised from the sourced material, not sourced practice.

## Contents
1. Agent review vs playtest with players
2. Session structure
3. Silent observation and think-aloud
4. RITE: fixing between sessions
5. Questionnaires: PENS, GEQ, PXI, miniPXI
6. FTUE and completion funnels
7. Churn points and "one more run" signals (Inference)
8. Retention benchmarks, with their conflicts
9. Session length (gap)
10. Writing a finding a team can act on
11. Performance as feel

## 1. Agent review vs playtest with players

An agent playing the build is doing an expert (heuristic) review with simulated personas. Player Research treats expert analysis as a separate deliverable from playtesting [S46], and HEP was designed to be combined with user testing [S5]. The broader field reference is *Games User Research* (Drachen, Mirza-Babaei, Nacke, eds., Oxford University Press, 2018) [S21].

Practical split:
- The agent measures: timings, input counts, decisions per minute, what information is on screen, which options exist, how often something repeats.
- The agent infers (label it): how a persona would feel, where they would stop.
- Only players can supply: motivation, enjoyment scores, return intent, real churn. For these, write the study below into the report instead of guessing.

## 2. Session structure [S19][S20]

Fullerton's playtest session skeleton [S19]:

| Phase | Time |
|---|---|
| Introduction | 2–3 min |
| Warm-up discussion | 5 min |
| Play session | 15–20 min |
| Discussion of the game experience | 15–20 min |
| Wrap-up | short |

Preparation: recruit playtesters, write a playtest script, create a survey, run the session. Formats include one-on-one (observe over the shoulder, take notes, ask questions) and group tests [S19]. Commonly attributed to Fullerton: a progression of testers (yourself, confidants, strangers, target audience) and of stages (foundation: is the core loop fun; structure; formal details; refinement). A 5th edition of the book exists [S19].

Valve silently observed outside playtesters and fed hesitation and confusion back into design; more than 200 playtest sessions were run on the original Half-Life [S20]. Commonly attributed Valve rules: the observer never helps or explains; playtest every week; the player is never wrong about what they felt, only about the cause.

Inference for small teams without a lab: silent observation, RITE-style fixes between sessions, a short questionnaire after each session, and Fullerton's timings as the default skeleton.

## 3. Silent observation and think-aloud [S16][S17]

Concurrent think-aloud has known problems in games: games are designed to be challenging, and talking adds cognitive load, can change how people play and solve problems, and breaks immersion; participants may say what they think the tester wants; transcription is slow; typical samples are 5–8 participants and the output is qualitative [S16].

Alternatives in the literature [S17] (titles and years only; contents not read): retrospective think-aloud supported by physiological monitoring (arXiv, 2018); "Playing Aloud", using game-commentary culture for playtesting (2022); SAVEstate, a method for documenting player reflection (arXiv, 2026).

Inference: in decision-heavy or skill-heavy play, prefer retrospective think-aloud (replay the recording with the player); keep concurrent think-aloud for menus and onboarding.

For an agent: narrating does not break your immersion, but it can make you more deliberate than a real player. Time yourself at the pace the persona would play, and note where you had to stop and read.

## 4. RITE: fixing between sessions [S18]

Rapid Iterative Testing and Evaluation came from Microsoft's games user research group (Medlock, Wixon, Fulton, Terrano, Romero). Issues are fixed between participants and the fix is checked with the next ones; claimed benefits are more issues found and fixed, better team dynamics, and graceful fallback to a standard test if the process breaks [S18].

Commonly attributed decision rule: fix immediately when cause and solution are obvious, even after one participant; gather more data when the cause is clear but the fix is not; wait for more participants when the cause is unclear. It needs a decision-maker and someone who can change the build in the room.

How it shapes your findings: tag each finding "obvious cause" or "unclear cause". Obvious-cause Quick wins are candidates to fix before the next session; unclear-cause items go into the player study.

## 5. Questionnaires: PENS, GEQ, PXI, miniPXI [S22][S23][S24][S25]

| Instrument | Structure | Notes |
|---|---|---|
| PENS | 5 constructs (Autonomy, Competence, Relatedness, Presence, Intuitive Controls), 21 items [S22] | Commonly attributed to Ryan, Rigby and Przybylski (2006), grounded in self-determination theory |
| GEQ core | 7 domains (competence, positive affect, flow, immersion, negative affect, tension, challenge) [S22] | Among the most widely used; a 2018 validation study examined PENS and GEQ together [S22]; commonly reported that it found problems with GEQ's factor structure |
| PXI | 10 subscales: 5 functional (Ease of Control, Goals and Rules, Challenge, Progress Feedback, Audiovisual Appeal) and 5 psychosocial (Meaning, Curiosity, Mastery, Immersion, Autonomy) [S23] | Independently validated on a large player sample [S25]; commonly given as 30 items on a 7-point scale |
| miniPXI | short form [S24] | A preliminary study looked at using it throughout development [S24]; commonly given as 10 items, one per construct |

Recommendation for the player study: miniPXI after each session when you want to compare builds, because it is short enough to repeat. Pair its Curiosity and Mastery constructs with a behavioural measure (restart latency, voluntary extra play) so a score is never the only evidence.

For the agent's own journeys: you can use the PXI construct names as self-check prompts in the journey log, but do not report them as scores; they are not validated for one simulated rater.

## 6. FTUE and completion funnels [S26][S27][S28]

FTUE KPIs recommended by practitioner guides: activation rate, time to first value, "aha moment" completion, D1 and D7 retention, first-tutorial completion, drop-off points, and time from launch to genuinely enjoyable play [S26].

Reported numbers, with provenance:
- A DeltaDNA analysis across multiple games found nearly 20% of players do not complete the first tutorial quest [S27].
- AFK Arena is reported at 53% D1 retention with a tutorial under five minutes before independent play [S27].
- One guide recommends hooking players within 30 seconds and targeting about 70% tutorial completion [S26]; the provenance of the 70% figure is unclear, so treat it as a rule of thumb.
- Google Play's games guidelines (Fetched) require at least 4 achievements achievable within the first hour for quest eligibility, and at least 10 achievements overall with 40+ recommended [S28]. Inference: if the first hour has no natural milestones to hang four achievements on, its pacing is probably flat.

Funnel for a journey (Inference; adapt the steps to the game): launch → first input → tutorial complete → first full core unit (hand, level, run, match) → first win → first session end → return. In a lab sample, report the step with the largest relative drop rather than absolute rates, because absolute rates from a handful of players do not generalise.

For the agent: time each step of this funnel in J1. The numbers are observations about the build (seconds, taps); whether players drop there is the study's job.

## 7. Churn points and "one more run" signals (Inference)

No sourced method for measuring "one more run" pull was found. These observable signals are proposed here (Inference), consistent with Koster [S15] and Meier [S11]:

- Voluntary restart rate immediately after a loss.
- Restart latency: seconds between the end of a run and the next start; falling latency suggests pull.
- Mid-run abandonment.
- The player talks about a plan for next time ("next time I'll..."), a sign they are still learning.
- Session overrun: playing past the allotted time.
- A post-session "would you play again tonight?" paired with Curiosity and Mastery scores.

Churn-point detection (Inference): time-stamp each confusion, rules lookup, long idle, and quit-to-menu; cluster by game state. A state where two or more of N participants stop or disengage is a churn point. The agent equivalent is the put-down moment in the journey log.

Variance check (Inference): after each loss ask "what would you do differently?" Answers in the player's own agency point to healthy variance; "nothing, the luck was bad" points to variance that needs mitigation. The genre packs describe common mitigations.

## 8. Retention benchmarks, with their conflicts

Players' retention cannot be measured in an agent playtest. Quote these only when the profile names real telemetry, and always with the population. Engagement guides stress reading the question behind a number (why D1 dropped) over the number itself [S35].

| Source | Population | D1 | D7 | D28/D30 |
|---|---|---|---|---|
| GameAnalytics 2025 benchmarks, via GameDev Reports [S30] | every project on the platform | median about 22% | median 3.42–3.94%; top 25% reach 7–8% | 75% of projects below 3% (D28) |
| Segwise 2026 and AppAgent tiers [S32][S33] | curated / general mobile titles | average 25–30%, good 35–40%, top 45%+ | average 10–15%, good 18–22%, top 25%+ | average 3–6%, good 8–10%, top 12%+ (D30) |

**Conflict:** the aggregator "average" D7 (10–15%) is roughly three times the GameAnalytics all-project median (3.4–3.9%). The likely reason is population: one set covers every project on an analytics platform, the other curated or successful titles. State both and the population whenever you quote either.

Other reported figures:
- GameAnalytics 2025: iOS top-25% D1 of 31–33% vs Android 25–27% [S30]. A 2026 report exists but could not be read [S31].
- Segwise frames D1 above about 27% as the dividing line for 2026 [S32].
- By genre: match games 32.65% D1 / 13.98% D7 / 7.15% D30; hyper-casual 29.31% / 5.90% / 1.38% [S33]; mid-core about 44–45% D1 vs casual about 30% [S34] (underlying data vendor not confirmed).
- No source was found for card, casino or solitaire retention specifically.

## 9. Session length (gap)

No sourced session-length benchmark was obtained. Use the intended session length from the product docs (profile, Source of truth) as the target and report measured minutes per core unit and per session against it. If the docs give none, report the measured numbers and flag the missing target as a finding for the design owner.

## 10. Writing a finding a team can act on [S44][S45][S18][S20]

- Start the report with a summary and the most significant findings, biggest issues first [S44].
- Rate severity on a four-point scale, starting each issue low and raising it one level for each "yes" to a set of severity questions [S44].
- Give the reasoning behind each finding in your own or the player's words, and include screenshots or mock-ups of the suggested change [S45].
- Record behaviour, not opinion: time spent, the object ignored, the hesitation [S20].
- Classify by whether cause and fix are obvious (RITE) [S18].

The finding fields used in SKILL.md (title naming the state and the felt problem; framework tag; severity plus the retention stage it threatens; evidence with count and denominator; cause hypothesis via MDA; primary fix plus alternative with reasons; effort; verification observable) are a synthesis of these sources, not a published template.

## 11. Performance as feel [S28][S29]

Android's game-optimisation guidance treats consistent frame rate and touch-to-display latency as gameplay-experience issues (frame pacing, a 2–3 ms UI update budget, lazy loading) [S29]. Google Play's quality guidelines ask for an average of at least 55 FPS, with P90 at least 50 and P99 at least 30, in active gameplay [S28]. The playtester notes where stutter or lag lands on a moment that matters; qa-engineer owns measuring it.
