# Journey log template
What: the fill-in log for one timed player journey; copy it once per journey into the working folder the harness names.
When: before starting each journey (step 3). Paste the timing table and put-down moments into the report afterwards.
Evidence: a template, not a sourced method. The funnel steps follow methods.md section 6; the "one more run" measures are Inference (methods.md section 7).

## Header
- Journey ID and name:
- Persona: who they are, what they already know, their top two motivations (Quantic Foundry pair names), their patience budget
- Goal: what this persona is trying to do in this session
- Time box: minutes of play
- Build / version and date (from the harness header):
- Start state: fresh device via the profile's reset recipe / rigged veteran state (name the scenario or save) / other
- Screen size or platform:
- Genre packs in use:

## Timing checkpoints (write the list before starting)
Adapt the steps to the game; keep the ones that exist, add mode-specific ones.

| Checkpoint | Wall clock (mm:ss) | Inputs since previous | Notes |
|---|---|---|---|
| Launch to first input | | | |
| First meaningful decision | | | |
| Tutorial or onboarding complete | | | |
| First full core unit complete (hand / level / run / match) | | | |
| First win or first fail | | | |
| First reward or unlock | | | |
| First put-down moment | | | |
| Session end (or time box reached) | | | |

## Per-unit measures
One row per core unit (hand, level, run, fight, match).

| Unit | Minutes | Decisions | Longest decision-free stretch (s) | Blocking animation / waiting (s) | Pure-confirmation inputs | Outcome | Restart latency after loss (s) |
|---|---|---|---|---|---|---|---|

## Event log
Markers: **D** decision · **C** confusion or misread · **W** waiting / dead time · **R** had to look up a rule or guess one · **H** high moment · **L** low moment · **P** put-down moment (this persona would stop here) · **B** bug seen (one line, for qa-engineer) · **$** balance observation (for systems-balance-analyst)

| Time | Marker | Game state / screen | What happened (observation) | Persona reaction (inference) | Matrix row |
|---|---|---|---|---|---|

## Put-down moments
For each **P**: time, state, why this persona would stop, what would have kept them.

## Flow channel over time
Place the persona in one of the eight channels (flow, arousal, anxiety, worry, apathy, boredom, relaxation, control) at each checkpoint, e.g. `00:00 relaxation → 03:10 arousal → 09:40 control → 14:00 boredom`.

## Balance tally (for the hand-off)
| Offer / option / encounter | Times offered or met | Times taken or won | Resource level at the time | Note |
|---|---|---|---|---|

## End-of-journey questions (answer in the persona's voice, label as inference)
- What was the best moment, and did the game make it feel as big as it was?
- What was the worst moment, and what caused it (mechanic, information, pacing, feedback)?
- After the last loss: what would you do differently? (Agency answer, or "bad luck"?)
- What are you still learning? (Koster)
- What would bring you back tomorrow? In a week?
- Self-check prompts, using PXI construct names as prompts only, never as scores: Ease of Control, Goals and Rules, Challenge, Progress Feedback, Audiovisual Appeal, Meaning, Curiosity, Mastery, Immersion, Autonomy.

## Matrix cells filled by this journey
List the matrix rows this journey reached and the cell values written, so coverage can show which rows were never reached.
