# Frameworks for designing mechanics
What it is: the design frameworks this skill uses, each reduced to what it asks of a mechanic, the worksheet column it feeds in the mechanic map, and its evidence label.
When to read it: while building the mechanic map (workflow step 2) and whenever a finding or design choice needs a named reason.
Evidence quality: definitions and quotes are Via search [S7]–[S17]; element lists, lens names, pattern names and Meier's categories are Unverified and phrased as "commonly attributed". No page was fetched.

## Contents
1. How the frameworks fit together
2. MDA: start from the experience
3. Pillars (common practice)
4. Meier: interesting decisions
5. Cook: skill atoms, chains, loops and arcs
6. Koster: fun as learning
7. Adams & Dormans: economies, feedback loops, Machinations
8. Loop levels: core, run, meta
9. Schell's lenses
10. Fullerton: formal elements and the playcentric loop
11. Garfield: a variance budget
12. Worksheets: decision audit, feedback-loop label, variance budget

## 1. How the frameworks fit together
Each framework answers a different question, so use them in sequence rather than picking a favourite.

| Step | Framework | Question it answers | Mechanic-map column |
|---|---|---|---|
| Intent | MDA [S7], pillars [S45] | What should the player feel, and which pillar does this serve? | Aesthetic / pillar |
| Decisions | Meier [S12] | Is there a real choice here, or a dominant or random one? | Decision test |
| Learning | Cook [S13][S14], Koster [S10] | What does the player learn, and do they get the feedback to learn it? | Skill atom |
| Flows | Adams & Dormans [S15][S17] | Which resources move, which loops amplify or damp them? | Flows, loop sign, brake |
| Variance | Garfield [S18] | Where does luck enter, and what can the player do about it? | Variance source, control lever |
| Breadth | Schell [S8], Fullerton [S9] | What did the other columns miss? | Open risk |

The synthesis (this table) is the skill's own [S57]; each row's framework is cited separately.

## 2. MDA: start from the experience
Hunicke, LeBlanc and Zubek (2004) split a game into Mechanics ("components of the game at the level of data representation and algorithms"), Dynamics (the run-time behaviour of mechanics acting on player inputs and each other over time) and Aesthetics (the emotional responses evoked in the player) [S7]. The designer builds M→D→A; the player meets A→D→M. That asymmetry is the reason to name the target aesthetic before writing a rule: you can only check whether a mechanic works against the feeling it was meant to create.

The eight aesthetics named in the paper [S7]: Sensation, Fantasy, Narrative, Challenge, Fellowship, Discovery, Expression, Submission.

How to use it:
- Write one or two target aesthetics per mechanic in the map. "Challenge" and "Expression" pull in different directions (one wants a right answer, the other wants many valid ones), so a mechanic claiming both needs to say which wins.
- When reviewing, describe the dynamic the mechanics actually produce (from a sim or playtest) next to the intended aesthetic. A mismatch is a finding even if every rule is implemented correctly.

## 3. Pillars (common practice, Unverified)
Studios commonly describe design pillars as three to five short statements of the experience the game must deliver, used as tie-breakers in reviews and scope cuts [S45]. No source for a particular studio's pillars was reached, so do not quote any.

How to use it: read the project's pillars or experience goals from the profile's product docs. If none exist, do not invent them silently; propose three to five as a clearly labelled draft and ask the owner, because a design argued against made-up pillars will not survive review.

## 4. Meier: interesting decisions
Sid Meier, GDC 2012: "Games are a series of interesting decisions" [S12]. His negative test, as reported: if a player always picks the first of three choices, it probably is not an interesting choice; nor is a random pick [S12]. He positions it as a design-time lens (look at which decisions a design presents and whether they are interesting) and concedes it fits rhythm and input-driven puzzle games poorly [S12].

Commonly attributed to the same talk but Unverified [S49]:
- Decision sources: risk versus reward, short-term versus long-term, situational (the right answer depends on context), and personal expression (play style).
- A tuning rule of thumb, "double it or halve it", so a change is big enough to learn from.
- Players tend to credit wins to skill and blame losses on luck.

How to use it: list every decision point the mechanic creates or changes (see worksheet 12.1). A decision fails the test when one option dominates across situations, when options cannot be told apart with the information shown, or when the outcome does not depend on the choice.

## 5. Cook: skill atoms, chains, loops and arcs
Daniel Cook's skill atom (2007) is "a self-contained atomic feedback loop": the player takes an **action**, an ongoing **simulation** updates, the game gives **feedback**, and the player updates their mental **model** [S13]. The atom "is often looped through multiple times before the user understands what it teaches" [S13]. Atoms chain into skill chains that describe how learning builds across a game [S13]. His "Loops and Arcs" (2012) separates loops (repeatable structures the player learns from) from arcs (one-shot content such as story beats) [S14].

How to use it:
- Write every mechanic as an atom in the map: action → simulation → feedback → model. The feedback cell is the one most often empty, and a mechanic with no feedback cannot be learned, only memorised from a wiki.
- Order onboarding as a chain: each new encounter should need at most one untaught atom, and a boss or check should test atoms already taught. This ordering is the skill's inference from [S13], not a rule Cook states.
- Tag content as loop or arc. Arcs run out; if a mechanic's appeal is an arc (a one-time reveal), plan what replaces it.

## 6. Koster: fun as learning
Raph Koster: games are "pattern learning machines", and fun is "a neurochemical reward to encourage us to keep trying" [S10][S11]. The design implication (the skill's inference): a pattern the player has fully learned stops being fun, so a mechanic needs either depth still to learn, new contexts that change its answer (Meier's situational decisions), or a planned exit.

How to use it: for each mechanic ask, "what is still left to learn after ten uses?" If the answer is nothing, the mechanic is filler unless it is deliberately a comfort beat.

## 7. Adams & Dormans: economies, feedback loops, Machinations
Adams and Dormans define mechanics as "the rules, processes, and data at the heart of a game that define how play progresses, what happens when, and what conditions determine victory or defeat" [S17]. That definition is why the spec template carries rules, process (timing and ordering) and data (a numbers table) as separate parts.

Machinations treats gameplay as the flow of tangible and abstract resources through a system, and holds that feedback structures "largely determine the dynamic behavior of games" [S15]. The tool lets a designer visualise and simulate mechanics without code and gather statistics [S15][S16].

Vocabulary commonly attributed to the book and the tool (Unverified [S50]):
- Economy elements: sources (create resources), drains (destroy them), converters (turn one resource into another), traders (exchange between owners); pools hold resources; gates distribute them.
- Named patterns include Static Engine, Dynamic Engine, Converter Engine, Engine Building, Static and Dynamic Friction, Stopping Mechanism, Attrition, Escalating Challenge, Escalating Complexity, Arms Race, Playing Style Reinforcement, Multiple Feedback, Trade, Worker Placement, Slow Cycle.

Feedback loops, in the standard systems sense:
- **Positive (reinforcing)**: success makes more success easier. It drives games to a decisive end and powers "engine" fantasies; unchecked it produces runaway leaders and decided-early runs.
- **Negative (balancing)**: success makes more success harder, or the trailing side gets help. It keeps outcomes close; overdone it produces stalemates and makes skill feel unrewarded.
- A **brake** is whatever caps a positive loop: a slot limit, a cost that scales, diminishing returns, a counter-mechanic, a boss that punishes the build.

How to use it: draw the resource flows for the system in the one-pager (boxes and arrows is enough). In the map, label every loop + or −, say what it is for, and name its brake. A positive loop with no brake and no stated reason is a finding. Hand the question "how fast does this loop run under real play?" to systems-balance-analyst, who can simulate it.

## 8. Loop levels: core, run, meta
Industry vocabulary nests loops: a core loop (a turn, hand or encounter), a run or session loop (a sequence of core loops with a win/lose end), and a meta loop (what persists across runs: unlocks, collection, story). No canonical source for these terms was found; treat them as shared vocabulary built on Cook's nested loops [S14] and Adams & Dormans' economies [S17].

How to use it: tag each map row with its loop level, because the right tuning question differs. Core-loop changes alter moment-to-moment decisions; run-loop changes alter pacing and variance; meta-loop changes alter why players return and what a new player sees first.

## 9. Schell's lenses
Schell's The Art of Game Design (3rd edition, 2019) offers "over 100" lenses, each a set of questions [S8]. Lens names commonly cited for mechanics work (Unverified [S48]) include Meaningful Choices, Triangularity (a safe low-reward option against a risky high-reward one), Skill vs. Chance, Economy, Feedback, Interest Curve, Reward, Punishment, Simplicity/Complexity, and Balance.

How to use it: after the map is filled, run three or four lenses across it as a breadth check, looking for rows every lens passes over. Do not paste lens questions into deliverables; name the lens and give the answer.

## 10. Fullerton: formal elements and the playcentric loop
Fullerton's Game Design Workshop (4th edition, 2018) is organised around formal elements, dramatic elements, system dynamics, prototyping, digital prototyping, playtesting, and "Functionality, Completeness, and Balance" [S9]. A later edition may exist; see the conflict note in [S9].

Commonly summarised lists (Unverified [S47]):
- Formal elements: players, objectives, procedures, rules, resources, conflict, boundaries, outcome.
- Playtesting widens from self-testing to confidants to strangers to the target audience, and tests functionality before completeness before balance.

How to use it: the formal elements are a completeness checklist for a spec (did you define the boundaries? the outcome?). The playcentric loop is why this skill prototypes the cheapest thing that answers the riskiest question and gets it in front of players early; see process-and-docs.md section 7.

## 11. Garfield: a variance budget
Richard Garfield defines luck as "uncertainty in outcome", so even chess has some [S18]. Designers tend to design luck out because they like games that show off their own skill; for a broad audience "luck will have a place", and luck "will always be better if it feels like the player is in control" [S18].

How to use it: do not minimise variance by reflex. For each mechanic write a variance budget (worksheet 12.3): where randomness enters, how large it is, when the player learns the result, and what levers let them respond. Hand the "how large" measurement to systems-balance-analyst.

## 12. Worksheets
Copy these into the mechanic map or the spec. They are the skill's synthesis [S57].

### 12.1 Decision audit (one per decision point)
| Field | Question |
|---|---|
| Decision | What is the player choosing between? When? |
| Options | How many, and are they offered or chosen from the full pool? |
| Information | What does the player know at the moment of choice? What is hidden, and on purpose? |
| Dominance | Is any option best in nearly all situations? Evidence (sim, pick rate, playtest)? |
| Situational pull | Which game states make a different option right? Name two. |
| Decision source | Risk/reward, short/long term, situational, expression (commonly attributed to Meier [S49]) |
| Consequence | When does the result land, and does the player see it tied to this choice? |
| Verdict | Interesting / dominant / random / invisible / not a decision, with the reason |

### 12.2 Feedback-loop label (one per loop)
| Field | Content |
|---|---|
| Loop | Resource A → action → more (or less) resource A |
| Sign | + reinforcing / − balancing |
| Purpose | The aesthetic or pacing job it does |
| Brake or floor | What stops it running away (for +) or stalling (for −) |
| Speed | How many core loops to double or halve the resource: from a sim, or "unknown, ask systems-balance-analyst" |
| Failure mode | Runaway leader / decided-early / stalemate / skill feels pointless |

### 12.3 Variance budget (one per mechanic or run structure)
| Field | Content |
|---|---|
| Source | Shuffle, draw, offer set, roll, AI choice, matchmaking |
| Timing | Before the decision (input randomness: the player plans around it) or after (output randomness: it decides the result) |
| Size | Spread of outcomes, from a sim or by hand calculation |
| Levers | Discards, rerolls, ordering, information, insurance, deck thinning |
| Who it serves | Newcomers catching up, experts planning around it, spectacle |
| Budget verdict | Keep / reduce / move earlier / add a lever |

The input/output distinction in 12.3 is common designer vocabulary; no source in this skill defines it, so explain it in plain words when you use it.
