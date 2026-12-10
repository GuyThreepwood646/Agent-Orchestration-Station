# Game delivery: surfaces, audience walks, the silent spine
What this is: how to reconstruct the story an audience actually receives when it arrives in fragments: skippable scenes, barks, menus, result screens, session breaks, replays, branches. Written for games; the personas, checkpoints and tests apply to any medium (a serialized novel has Skippers and Returners too).
Evidence quality: the surface fields and tests are this skill's method (inference). Claims about players and systems are tagged into `sources.md`.

## Contents
1. The surface map
2. Personas and walks
3. Checkpoints, the retell test, the idea-versus-delivery test
4. The silent spine
5. Systemic and environmental storytelling
6. Session breaks, replay, branching and live arrivals
7. Common delivery failures

## 1. The surface map
A surface is anything that carries story to the audience: a scene, a bark pool, a bio, a menu line, a stamp on a picker, a title card, an item name, a result screen, a notification, the store listing, the art. One row each.

| Field | What to record | Why it matters |
|---|---|---|
| Surface | Name and the file, key or screen behind it | So findings can point somewhere |
| Trigger and gate | What makes it appear; what state gates it (progress, flag, random draw, purchase) | Order bugs live in gates, not text |
| Once or repeat | Fires once ever, once per unit, or every time | Once-only content is the only content a Skipper cannot see twice |
| Skippable or missable | Can be tapped through, dismissed, never opened, or hidden by something else | Decides which personas see it at all |
| Dwell | How long the audience stays with it (measured from audits if possible; else estimate and say so) | A four-second scene teaches one fact at most |
| Frequency per sitting | How many times a typical sitting shows it | Repetition is the real voice of the game |
| Speaker drawn? | Is a portrait, name or signature on screen with the text | Decides whether "I" is allowed and whether voice can be told (`voice-and-narrator.md`) |
| Attention state | What the audience is doing: deciding, celebrating, losing, waiting, shopping, reading | A line during a decision is not read |
| What else is on screen | HUD, a result, a button, another bubble | A line can cover the thing it comments on |
| Layer | Evoked, enacted, embedded or emergent [A13] | Shows which layers carry the premise and which carry nothing |

Measured values come from prior live audits or analytics; mark them "measured". Everything else is "estimate". Never present an estimate as a measurement.

## 2. Personas and walks
Write a walk per persona: a timeline of what they meet, in order, with the checkpoints (section 3) at each sitting's end. Minimum three personas; add the last two when the work has them.

| Persona | Behaviour | Why they matter |
|---|---|---|
| **Reader** | Reads every line, opens every bio, watches every scene once, never replays scenes | The best case; if the Reader cannot retell it, nothing can be blamed on skipping |
| **Skipper** | Taps through every scene in under five seconds, reads headlines and titles only, never opens bios or lore, reads result screens because they are waiting | Most mobile players do not read, and still want the story's purpose and characters [A24]; the Skipper is the majority |
| **Returner** | Plays sitting 1 as a Reader, then returns after a two-week break with no memory of names or stakes | Session breaks reset context; what restates the status quo? |
| **Veteran** | Reached mid or late content before the story shipped or before a rework; sees late units first or sees early units out of order | Live games always have them; their first scene is often an act-two scene |
| **Mid-season joiner** | Installs or starts reading during season or chapter N with no earlier context | In live and serialized work, every unit is someone's first |

Walk table (one per persona):
| Sitting | Moment | Surface | What they meet (quote or describe) | Who is talking to me | What is happening | Why does this character care | What do they want from me | What changed since last time | Notes |

Rules for honest walks:
- Fill the checkpoints with what the persona could say, not what the bible says. "Unknown" is a valid answer and is the finding.
- Use the surface map's dwell and skippable fields to decide what the persona actually sees. A Skipper sees headers, titles, the first line of a scene, result screens, art and names; nothing else.
- Cover at least sittings 1, 2 and 3, and one return after a break. For a design option, also the first sitting of the next season or chapter.
- When a prior live audit logged what fired and when, use its log as the Reader's walk and derive the others from it.

## 3. Checkpoints, the retell test, the idea-versus-delivery test
**Checkpoints** (asked at each sitting's end): who is talking to me; what is happening; why does this character care; what do they want (from me, in games; in prose, what do they want in the scene); what changed since last time. These are the minimum a story needs for the audience to care about the next unit. A story with four "unknown"s after sitting 1 has no context yet, whatever its prose quality.

**Retell test**: at the end of a walk, write the story in three sentences as that persona could. Next to it, what the bible intended them to know by then. The gap is the finding. Grade the retell:
- Full: characters, want, stakes and the last change are all present.
- Characters only: they can name who and roughly what they are like, but not why or what is at stake. This is where most games land [A1]; it is acceptable if the architecture is designed for it (characters carry the story; plot is light), and a defect if the architecture depends on plot.
- Nothing: they cannot say who is speaking or why. Structural failure.

**Idea-versus-delivery test**: for each gap, imagine the same idea delivered perfectly with the surfaces this work has or could cheaply add (a title card, a stamp, a name, a header, one unskippable line). Would this persona follow it?
- Yes: delivery. The fix is architecture of surfaces and order, then lines.
- No: idea. The premise, engine or cast does not produce a followable story even when delivered. Say so plainly, unless the owner has marked it as liked; then the finding is "the architecture around this liked idea does not support it", and the design job is to build one that does.
- Both: name the idea part and the delivery part separately; they get different fixes.

## 4. The silent spine
The story the game tells to someone who reads nothing. It is built from:
- the title and subtitle;
- character names, portraits, costumes, props and where they stand;
- the names of places, modes, currencies, items and enemies;
- what the audience is made to do (the enacted layer) and what the rules reward and punish [A13][A28];
- what changes on screen over time: a hub that fills, a stamp that appears, a job title that grows, a door that opens;
- result and reward screens (the one text surface Skippers read, because they are waiting);
- the store listing and icon (the first scene, for most players).

Checks:
- Write the Skipper's three-sentence retell from the silent spine alone. If it does not contain the premise, the premise is not in the game yet, only in the bible.
- Every DECIDED element of the architecture (premise, engine, each main character's want, the season's change) should have at least one silent-spine carrier. List the carriers in the architecture document; an element with none is a SLOT.
- Mechanics are claims [A28]. For each stake the story names, name the mechanic that expresses it and whether it agrees, is silent, or disagrees. Disagreement is a story defect even when every line is in voice; the fix may be the mechanic (hand to game-mechanics-designer) or the claim.

## 5. Systemic and environmental storytelling
- Most moment-to-moment narrative in games is emergent from rules [A14]: the bark that fires on a loss, the shop that is always short, the boss that cheats. Design these pools as story units with the same checkpoints; they are the lines the audience hears most.
- Environmental storytelling invites the audience to infer "what happened here" from props, scripted events, lighting and composition; systems can carry it too (what a space does when you act in it) [A15]. The inference is the pleasure; stating it in text removes it.
- Selection matters: with storylets and salience, the most specific eligible line should win and the rare moment should get the specific line [A26]. A story told by random draw from a flat pool has no order of revelation.
- Checks: for each pool, what act or state gates it, and can a later-state line fire before the unit that introduces that state? For each prop or set element, what does a Skipper infer from it with no text? Does the inference match the bible?

## 6. Session breaks, replay, branching and live arrivals
- **Breaks**: assume no memory across a break of more than a few days. Every return needs a restated status quo in the silent spine or on the first screen (a stamp, a header, the hub's state). The Returner walk tests this.
- **Replay**: a scene the audience can rewatch (a camera roll, a journal) rescues once-only content for Skippers who later want it; a scene that fires twice because of a flag bug is a defect; a scene that cannot be rewatched is lost to anyone who tapped through it. Decide which per unit.
- **Branching**: run the reveal ledger (`structures.md` §8) per route; in open maps, per plausible order. State is only story if later text or screens show it.
- **Live arrivals**: the Veteran and Mid-season joiner see units out of order. Every season or chapter is someone's first; the architecture states what a first-time unit must restate (status quo, cast wants, the season's question) and what it may assume (nothing).
- **Gating**: content gated on progress fires out of order; content gated on "the introducing unit has been seen" fires in order. Prefer the second; the first is the most common cause of pay-off-before-set-up in live audits.

## 7. Common delivery failures
Found repeatedly across projects; check for each in every diagnosis.
1. Status quo never stated: the first story unit is already a disruption or a celebration.
2. The premise lives only in a skippable scene; the silent spine carries none of it.
3. Pools gated on progress, not on the introducing unit: later-act references fire early.
4. The small change that should survive each reset is not on any screen; the loop reads as "nothing happens".
5. The one-time emotional pay-off is staged under or beside a louder element (a shout, a button, a results card) and gets seconds of attention.
6. Two speakers share a surface with no signal of who is talking (`voice-and-narrator.md`).
7. Session returns land on a screen that restates nothing.
8. Mechanics contradict a named stake (the story says loyalty; the system rewards abandoning) [A28].
9. Once-only flags stored per device or per install when the story means per audience member: replays, or never-plays for a second account.
10. Set-ups spent in a pool before the unit that sets them up has fired.
