# Genres: the promise, the engine, the revelation rules and the failure modes
What this is: what each genre promises its audience, what engine generates its scenes, how it manages who knows what, and how it usually fails. Use it to check that an architecture makes its genre's promise early and keeps it, and that what the audience is made to do does not contradict it.
Evidence quality: craft positions are tagged into `sources.md`; "Failure modes" and "In games" lines are inference unless tagged. Where a genre has no retrieved craft source, that is stated.

## Contents
1. Comedy
2. Drama
3. Horror
4. Mystery and detection
5. Adventure
6. Romance
7. Mixing genres
8. Genre check table

## 1. Comedy
- **Promise**: we will laugh, and the people we laugh at will be safe to laugh at.
- **Premise** (Kaplan): an ordinary person against insurmountable odds, without the tools to win, who never gives up hope [A3]. The **non-hero** lacks something but is not a fool [A3].
- **Engine**: the game of the scene, a consistent pattern of behaviour that breaks from everyday life [A11]; the straight line (who watches) and the wavy line (who behaves oddly) [A3].
- **Structure**: sitcom reset [A10] or episode circle [A9]; heightening is consequences getting worse or stranger [A12]; rule of three; know when to get out [A12].
- **Revelation**: the audience usually knows more than the character (we see the trap they walk into); surprise is for the punchline, not the premise.
- **Failure modes**: no named engine (jokes that do not add up); heightening by volume; a cast of only wavy lines; change that ends the joke; the comedy turning on the audience (in games, mocking the player for losing); despair that stops being funny because the stakes became real. Tone ceilings must be written down.
- **In games**: the player is usually the straight line; the systems can be the wavy line (a shop that is always broke, a boss that is a failed idea). Comedy survives skipping better than most genres because the silent spine (names, art, results) can carry the game of the scene.

## 2. Drama
- **Promise**: someone we care about will be tested and changed, and the change will cost something.
- **Premise and controlling idea**: Egri's premise [A2] and McKee's value plus cause [A4] are drama's native tools.
- **Engine**: pressure on the want from an opponent or a world; the want versus need gap [A5].
- **Structure**: three acts with turning points [A6], sequences [A7]; serialized arcs for series.
- **Revelation**: exposition as ammunition [A4]; dramatic irony to build dread for a character's choice [A21].
- **Failure modes**: want and need identical (no inner story); opponent weaker than the hero (no test); exposition delivered as report; change announced rather than shown; in series, a reset that undoes the change (the audience feels cheated of what they watched).
- **In games**: the player's choices must be able to express the want and, at the turn, the need; a drama where the mechanics only ever express the want is dissonant [A28]. Session breaks are the enemy of drama's build; restate the pressure at every return.

## 3. Horror
- **Promise**: we will be afraid, and the fear will be earned.
- **Engine**: the withheld thing. King's ladder: terror (the imagination, before the thing is seen), horror (the thing seen), revulsion (the gross-out), with terror the finest and the first to try [A19].
- **Structure**: a slow build that spends terror as long as possible, then horror, with revulsion as a last resort; episodic horror (anthology) resets the withholding per unit.
- **Revelation**: the audience knows a little more than the character (dread) or exactly as much (shock); decide per thread [A21]. Showing the monster is a one-way door; schedule it.
- **Failure modes**: showing too early (the ladder collapses to revulsion); an engine that is a jump scare, not a withheld thing; safety signals that leak (a save point before every scare); comedy relief that breaks the promise instead of releasing it; in games, repetition that teaches the player the monster's rules until it is a puzzle, not a fear.
- **In games**: systems are the strongest horror tool (what the game lets you do, what it takes away); environmental storytelling ("what happened here") is terror by inference [A15]. Skippers get horror from the silent spine more than any other genre.

## 4. Mystery and detection
- **Promise**: there is a question, it has an answer, and you had a fair chance to find it first.
- **Engine**: the question, and the fair placement of clues. Knox's rules: the culprit is introduced early and is not someone whose thoughts we follow; no clue the detective finds is withheld from the reader; no undiscovered poisons or long scientific explanations at the end [A18].
- **Structure**: whole-work shape with the answer at the climax; series with one case per unit and a season secret under it.
- **Revelation**: the audience knows less than the solution but sees everything the detective sees [A18]. The reveal ledger (`structures.md` §8) is mandatory and is run per clue.
- **Failure modes**: a clue shown only in a skippable unit (in games, the fair-play rule breaks for the Skipper); an answer that depends on a fact never shown; a culprit introduced late; the player-detective forced to the answer by gating rather than by deduction (the game solves it for them); red herrings that are never cleared.
- **In games**: decide whether the player or the character solves it. If the player, every clue must be on a surface the player cannot skip or must be re-shown on demand (a case board). If the character, the game is a drama with a mystery frame, and the promise changes.

## 5. Adventure
- **Promise**: a journey into the unknown and a return changed, with wonder along the way.
- **Engine**: the world as opponent and reward; the journey's stages [A8].
- **Structure**: the journey; string of pearls for level-based games [A17]; quest and open-map patterns [A16].
- **Revelation**: the world reveals itself as the hero moves; set-ups are places and objects seen early and understood later [A22]; environmental storytelling is adventure's native revelation [A15].
- **Failure modes**: the elixir never named (the hero returns with nothing); stages used as a level checklist with no inner change; wonder front-loaded then flat; the mentor carries all exposition as report; in open maps, the pay-off reachable before the set-up.
- **In games**: run the reveal ledger per route in open structures. The hub must change to show the return (`structures.md` §6).

## 6. Romance
- **Promise**: a central love story and an emotionally satisfying ending (the genre's working definition; the exact wording of the Romance Writers of America definition was not retrieved [A20]).
- **Engine**: push and pull between two people who should be together and cannot yet; Hayes' beats run from the meet to the dark moment to the final declaration [A20].
- **Structure**: a whole-work shape per couple; series rotate couples (anthology) or extend one relationship through serialized arcs. The reset is the enemy here: romance must progress.
- **Revelation**: the audience usually knows both hearts (dramatic irony); the characters do not [A21]. Misunderstanding as engine must be honest (a reason they cannot talk), not idiocy.
- **Failure modes**: obstacle that one conversation would remove; a dark moment with no cost; the ending withheld past the promise (a series that never pays off); in games, a relationship meter that moves without scenes (the system says love, the story shows nothing).
- **In games**: choice-driven romance is branch and bottleneck or sorting hat [A16]; each route must contain the full beat set, not a shared spine with a different name pasted in.

## 7. Mixing genres
- Name the **primary promise**: the one the ending must keep. The secondary genre colours scenes but does not get to break the primary promise (comedy relief in horror releases tension; it does not make the monster safe).
- Comedy over a serious engine (a comic surface on drama, horror or poverty) needs a written **tone ceiling**: how real the real thing may get before the comedy breaks. The owner sets it; the architecture document records it as DECIDED.
- Mystery under any genre imports the fair-play rules for its thread, including for Skippers.
- Romance under any genre imports the progress rule: the relationship cannot reset.

## 8. Genre check table
Run per architecture option.

| Check | Question | Fails if |
|---|---|---|
| Promise made | Is the genre promise visible in the first sitting, including to the Skipper? | The first sitting could belong to a different genre |
| Promise kept | Does the ending (or each unit's return) deliver it? | The ending delivers a different genre's pleasure |
| Engine named | One sentence, generates five scenes | It is a gag, a setting or a mood |
| Revelation mode decided | Per thread: suspense (audience knows more), mystery (knows less, fairly), or neither | Threads flip without a reason |
| Tone ceiling written | For comedy over a serious subject, horror with relief, drama with humour | "We'll feel it out" |
| Does not turn on the audience | Comedy never mocks the player for failing; horror never punishes the player for playing as designed; romance never shames the choice | Any line or system does |
| Systems agree | What the audience is made to do expresses the genre | The mechanics tell a different genre (a cosy sim with horror text) [A28] |
