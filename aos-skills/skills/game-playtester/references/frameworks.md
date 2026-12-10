# Frameworks for judging fun
What: the models a fun evaluator triangulates with, each reduced to the questions you ask during play, plus a lens palette for the matrix columns.
When: before writing the plan (step 2), and again during analysis when tracing a finding to its cause.
Evidence: mostly Via search (summaries of the primary papers and books; the primaries themselves could not be fetched). Items marked "commonly attributed" are Unverified; use them as questions, not as citations.

## Contents
1. How the frameworks fit together
2. MDA and the eight aesthetics
3. Schell's lenses (selected)
4. HEP and PLAY heuristics
5. GameFlow
6. Flow (challenge and skill)
7. Sid Meier's interesting decisions
8. Fun for whom: Quantic Foundry and Bartle
9. Koster: when the fun runs out
10. Lens palette for matrix columns

## 1. How the frameworks fit together

A workable stack, in the order you use it:
1. Declare the target aesthetics (MDA) and the target motivations (Quantic Foundry) for the intended audience.
2. Walk the first ten minutes and the core loop against GameFlow and PLAY.
3. Audit every recurring decision against Meier's four qualities.
4. Ask Koster's question at the end of each journey: what is the player still learning?

This ordering is a synthesis of the frameworks below, not a published method. It works because each step constrains the next: you cannot call a moment "flat" until you know which aesthetic it was meant to deliver.

## 2. MDA and the eight aesthetics [S1][S2][S3]

MDA reads a game in three layers: mechanics (the rules the designer writes), dynamics (the behaviour those rules produce in play) and aesthetics (the feelings that behaviour creates). It was developed and taught at the Game Design and Tuning Workshop at GDC, 2001–2004 [S1].

The eight aesthetics [S3]:

| Aesthetic | "Game as..." | Question to ask at a moment |
|---|---|---|
| Sensation | sense-pleasure | Does this look, sound and feel good to do? |
| Fantasy | make-believe | Am I someone or somewhere else right now? |
| Narrative | drama | Do I care what happens next? |
| Challenge | obstacle course | Could I fail here, and would succeeding mean something? |
| Fellowship | social framework | Is someone else part of this, and does that matter? |
| Discovery | uncharted territory | Is there something here I have not seen or figured out? |
| Expression | self-discovery | Did I make a choice that says something about how I play? |
| Submission | pastime | Can I relax into this without friction? |

Commonly attributed to the paper: designers see M→D→A while players experience A→D→M, so an evaluator should start from the felt aesthetic and trace back. Use this as the analysis direction for every finding.

How to use: per mode, name one primary and up to two supporting aesthetics. A finding is strongest when it says "this moment was meant to deliver X, it delivers Y, because dynamic Z, produced by mechanic W".

## 3. Schell's lenses (selected) [S4]

*The Art of Game Design: A Book of Lenses*, 3rd edition (2019), presents over 100 lenses, each a set of questions about a design [S4]. Lens numbering changes between editions, so cite by name. The names below are the lenses commonly attributed to the book that bite hardest in fun evaluation; the questions are paraphrases for this skill, not quotations.

| Lens | Question during play |
|---|---|
| Essential Experience | What experience should the player have here, and is this moment delivering it? |
| Fun | Which parts are fun, and which could be more fun? |
| The Toy | Is the core action enjoyable to fiddle with even without a goal? |
| Curiosity | What question does the player want answered right now? |
| Surprise | What here could still surprise a player on the tenth visit? |
| Flow | Are goals clear, is feedback immediate, is the challenge matched to skill? |
| Challenge | Does difficulty rise with ability, and can players of different skill all find a level? |
| Meaningful Choices | Are there options, do they differ, can the player tell them apart? |
| Triangularity | Is there a safe low-reward option next to a risky high-reward one? |
| Skill vs Chance | Which outcomes come from skill and which from luck, and does the player know which is which? |
| Feedback | What does the player learn immediately after acting, and is it proportionate to the act? |
| Interest Curve | If you plot interest across the session or run, where are the peaks, the lulls and the finale? |
| Endogenous Value | Do rewards matter inside the game, or are they numbers that change nothing? |
| Playtesting | What do you need to learn, and is this the right test to learn it? |

## 4. HEP and PLAY heuristics [S5][S6]

- **HEP** (Heuristic Evaluation for Playability; Desurvire, Caplan and Toth, 2004): 43 criteria in four categories (game usability, game mechanics, gameplay, game story), tested empirically; best for finding general issues early with a prototype, and meant to be combined with user testing [S5].
- **PLAY** (Desurvire and Wiberg, 2009): the refined successor, usable earlier and between formal studies, and explicitly treats game design as art and science [S6]. Commonly attributed top-level categories: game play; coolness, entertainment, humour and emotional immersion; usability and game mechanics. Commonly attributed example heuristics, paraphrased: the first minutes are obvious and give immediate positive feedback; goals are clear; the game is fun to replay; the player does not lose hard-won possessions; pacing applies pressure without frustrating.

How to use: run one structured pass over the first ten minutes and one over a mid-game loop, noting each heuristic the moment violates. The full lists were not retrievable; do not quote heuristic numbers.

## 5. GameFlow [S7][S47]

Sweetser and Wyeth (2005) map player enjoyment to eight elements drawn from flow: **concentration, challenge, player skills, control, clear goals, feedback, immersion, social interaction**, each with criteria [S7]. A genre-specific follow-up exists for real-time strategy [S47].

Commonly attributed criteria, paraphrased as questions: Are there enough stimuli from different sources? Is the challenge matched to the player and rising as they progress? Can the game be learned without a manual? Is feedback on each action immediate? Does the player always know their score or status? Commonly attributed validation: expert reviewers scored two strategy games on each criterion and the totals separated the well-reviewed game from the poorly reviewed one.

How to use: the eight elements make good matrix columns (Control, Clear goals, Feedback) and a good checklist for a mid-game loop.

## 6. Flow: challenge and skill [S8][S9][S10]

Flow has eight commonly listed components: a challenging activity requiring skill; merging of action and awareness; clear goals; direct, unambiguous feedback; concentration on the task; a sense of control; loss of self-consciousness; a transformed sense of time. It depends on balance between perceived challenge and perceived skill; too easy produces boredom, too hard produces anxiety [S8]. An eight-channel version (Massimini, Csikszentmihalyi and Carli, 1987) divides the challenge–skill space into flow, arousal, anxiety, worry, apathy, boredom, relaxation and control [S8]. A meta-analysis examines challenge–skill balance as an antecedent of flow [S9].

Commonly attributed to Jenova Chen's thesis [S10]: prefer letting the player choose their own challenge path inside the flow zone over silently adjusting difficulty. As a playtest question: does the player have a way to self-regulate challenge?

How to use: at each journey checkpoint, place the persona in one of the eight channels and plot the sequence. A run that sits in "control" or "boredom" for its middle third is a pacing finding even if nothing is broken.

## 7. Sid Meier's interesting decisions [S11][S12]

"Games are a series of interesting decisions" (GDC 2012) [S11]. Four qualities of an interesting decision [S12]:

| Quality | Test |
|---|---|
| Tradeoffs | Does every option cost something? |
| Situational | Does the right answer change with the game state? |
| Personal | Could two good players reasonably choose differently? |
| Persistent | Does the choice still matter later? |

Negative tests [S12]: if a player always picks the first of three options, it is not interesting; if a random pick does as well, it is not interesting. Commonly attributed to the talk: decision archetypes (risk vs reward, short vs long term, self-expression), a warning about too many decisions per unit of time (fatigue) and too few (autopilot), and a "three good options" rule of thumb.

How to use: every decision row in the matrix gets these four checks. Count decisions per minute during a journey and mark long stretches with none (dead time) and stretches of rapid hard decisions (fatigue); the thresholds you use are your own and should be stated in the report, because no sourced threshold was found.

## 8. Fun for whom: Quantic Foundry and Bartle [S13][S14]

Quantic Foundry's Gamer Motivation Model has twelve motivations in six pairs: Excitement/Destruction, Competition/Community, Challenge/Strategy, Completion/Power, Fantasy/Story, Discovery/Design, built from data on over 2 million gamers across 4,000+ titles [S13]. The pairs group into three clusters; one is Action-Social, and the other two are commonly given as Mastery-Achievement and Immersion-Creativity. A v3 reference sheet was published in September 2026 [S13]; its changes were not readable.

Bartle's four player types (Achievers, Explorers, Socialisers, Killers), on the axes acting vs interacting and players vs world, are commonly attributed to his 1996 paper [S14]. Quantic Foundry is the empirically derived modern model; Bartle remains useful shared vocabulary.

How to use: in the target-experience statement, name the two or three motivations the game serves most. For each journey persona, name their top motivations, and note moments that serve nobody on the target list.

## 9. Koster: when the fun runs out [S15]

*A Theory of Fun for Game Design* (2005): fun is the brain's reward for learning and mastering patterns; once a pattern is "chunked" and runs on autopilot, the game becomes boring [S15]. A tenth-anniversary second edition is commonly dated 2013.

How to use: at the end of each journey, and especially the returning-player journey, write one line: "What is this player still learning?" If the honest answer is "nothing", retention will fall regardless of polish, and the finding belongs near the top.

## 10. Lens palette for matrix columns

Pick at least eight. The first six are the default core; the genre pack adds its must-haves.

| Column | Question | Source |
|---|---|---|
| Meaningful choice | Tradeoff, situational, personal, persistent? | [S12] |
| Information | Can the player tell the options and the state apart? Clear goals? | [S7] |
| Feedback / juice | Immediate, proportionate to the size of the moment? | [S7][S4] |
| Challenge–skill | Which flow channel is the persona in? | [S8] |
| Pacing / interest curve | Peak, lull, dead time, fatigue? | [S4][S11] |
| Retention hook | What pulls the player to the next unit, session, day? | [S15] |
| Aesthetic delivered | Which of the eight, and is it the intended one? | [S1][S3] |
| Triangularity | Is there a safe-vs-risky option? | [S4] |
| Skill vs chance | Is the outcome's cause legible to the player? | [S4] |
| Surprise / curiosity | Is there an open question or a novelty? | [S4] |
| Control | Does input feel responsive and precise? | [S7][S29] |
| Autonomy | Does the player feel the choice was theirs? | [S22][S23] |
| Endogenous value | Does the reward change anything in play? | [S4] |
| Learning left | What pattern is the player still mastering? | [S15] |
| Social / fellowship | Does another person (or a character) matter here? | [S3][S7] |

Cell format: one word plus a number where you have one, e.g. "none (always first)", "late (2.8 s)", "boredom (min 12–19)".
