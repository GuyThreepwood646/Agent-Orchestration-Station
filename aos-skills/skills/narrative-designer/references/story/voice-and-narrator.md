# Voice and narrator: who is telling, from where, and how the audience can tell
What this is: the narrator and point-of-view plan for an architecture: narrator types and reliability, the per-surface narrator map, how the audience identifies a speaker, rules for layered voices (a character voiced through another, a frame narrator, a system voice beside a character), and the intentional-or-cut decision.
Evidence quality: narrator and point-of-view categories are standard craft (general knowledge, not individually sourced); the ventriloquism craft note is tagged [A25]; everything under "Rules" is this skill's inference.

## Contents
1. Narrator and point of view: the choices
2. The narrator map (per surface or per chapter)
3. How the audience tells who is speaking
4. Layered voices and the slip
5. Intentional or cut
6. The blind-read test
7. Narrator failures to look for

## 1. Narrator and point of view: the choices
Decide these for the whole work first, then per unit where the work varies them.
- **Person**: first (I), second (you; common in games and interactive fiction), third limited (one head at a time), third omniscient (any head, the author's knowledge).
- **Distance**: how close the telling sits to the character's thoughts; close and distant can alternate but the pattern must be deliberate.
- **Reliability**: reliable; unreliable by limitation (does not know); unreliable by intent (lies to us); unreliable by self-deception (believes it). An unreliable narrator needs a corrective channel: another speaker, the silent spine, or events the narrator cannot spin.
- **Frame**: is there a teller outside the story (a host, a letter writer, a mascot, a system voice) who introduces or comments? A frame narrator has their own want and their own arc, or they are furniture.
- **System voice** (games, apps): the neutral voice of rules, errors and rewards. It is a narrator too, and it must not borrow a character's first person without a portrait.
- **Multiple narrators**: rotation (by chapter, by unit) or layering (two voices on one surface). Rotation needs a signal at each switch; layering needs the rules in section 4.

## 2. The narrator map
One row per surface (games) or per chapter or section (prose, script). This is the voice half of the architecture document.

| Surface or unit | Narrator or speaker | Person | May say "I"? | How the audience can tell (signal) | What this voice may know and reference | What it may never do | Reliability |
|---|---|---|---|---|---|---|---|

Rules:
- A surface with no drawn or named speaker gets no first person. "I" with no face is the most common voice bug in games.
- Each voice has an allowed knowledge set (what it may reference: which acts, which facts, which other characters) and a forbidden set (money pressure, meta knowledge, a later reveal). Pools and lines inherit from the map.
- The system voice has its own row. Decide whether it ever takes on character (an announcer register) and on which surfaces; the default is never.
- Each row names one owner for the words (narrative-designer, with this map as its brief).

## 3. How the audience tells who is speaking
Signals, strongest first. A voice needs at least one signal on every surface where it speaks, and a different combination from every other voice on that surface.
1. A drawn speaker: portrait, puppet, avatar, or a named label.
2. A signature or header: initials on a note, a letterhead, a chapter title in the narrator's name.
3. A container: a bubble shape or colour, a card, a typewriter font, an italic block, a scroll.
4. Register: sentence length, vocabulary, punctuation habits, catchphrases (weakest alone; audiences do not read closely enough to rely on it).
5. Audio: a voice, an instrument, a sound cue.

Rule: register alone is never enough on a surface that two voices share. If the only way to know the puppeteer's voice from the puppet's is "the puppeteer is quieter", the audience will not know.

## 4. Layered voices and the slip
A layered voice is one speaker heard through another: a puppeteer through a puppet, an author through a frame narrator, a "real" character under a persona, a system voice that sometimes takes a character's register. Ventriloquism names the craft: the performer keeps the two voices in a running argument and periodically breaks the wall to remind the audience it is one person, as a deliberate beat [A25]. Done without rules it reads as inconsistency.

**Define the layers.**
| Layer | Who | Default on which surfaces | Signal | Knowledge |
|---|---|---|---|---|
| Mask (outer voice) | The persona the audience is meant to hear | All story surfaces by default | The mask's own signals (section 3) | What the persona would know |
| Inner voice | The one behind the mask | Only where the architecture says | A distinct signal that is never used for the mask | What the real speaker knows |

**The slip** is a moment where the inner voice is heard through the mask. Rules for it to read as intentional:
1. **Signal.** Every slip carries a visible signal that the mask never uses: an em dash and a register drop, an italic aside, a change of bubble, a portrait reaction (the mask looks away), a stage direction, a different font for one clause, an audio cue. Choose one or two and use only those. The signal is in the narrator map.
2. **Shape.** A slip is two beats: the slip, then the cover (the mask reasserts itself: "—I mean", a correction, a louder bark). A slip with no cover is not a slip; it is a voice bug.
3. **Frequency budget.** Written as a number per unit and per sitting (for example: at most one slip per scene, at most two per sitting, none in the first sitting). Slips are scheduled with state (which unit, which act), never drawn at random from a pool, because a random slip can land before the audience knows there are two voices.
4. **Escalation.** If the architecture uses slips as a ladder (rare early, frequent late), write the rungs: which unit introduces the possibility of two voices, which unit first lets a slip land, which unit acknowledges it, which unit (if any) drops the mask. The acknowledgement is a one-time pay-off and gets a surface of its own, not a shared one.
5. **Introduction before use.** The audience must have a reason to believe there are two voices before the first slip (the silent spine can do this: a hand in the art, a signature that differs from the mask's name). A slip before the introduction is noise.
6. **Where never.** List the surfaces where the inner voice never appears (money paths, system errors, surfaces with no drawn speaker, online or shared surfaces). Default: everywhere outside the story units.

## 5. Intentional or cut
When a diagnosis finds a layered voice reading as unintentional, the architecture must choose and record one of:
- **Intentional**: adopt the rules in section 4 in full (signal, shape, budget, ladder, introduction, never-list), add the signal to the hand-off list for the surface owner, and hand the rewrite of every existing slip to narrative-designer with the rules as the brief.
- **Cut**: the mask is the only voice on story surfaces; the inner voice exists only in its own artefacts (notes, letters, bills, documents) with its own signal; every existing slip is rewritten in mask. Simpler, cheaper, and loses the gag.
- There is no third option ("keep it loose"). Record the choice as DECIDED with the owner's words, or OPEN with a default. The default, when the owner has not said they like the slips, is cut, because an unsignalled layered voice costs clarity on every line it touches and pays off once.

## 6. The blind-read test
Take ten lines from the surface in question, strip the surrounding screen, and show each with only the signals the surface really provides (if the surface draws a portrait, say so; if not, give the text alone). Ask: who is speaking? A voice plan passes when a reader with no context names the speaker correctly on at least nine, and names the intended inner voice on every intended slip. Run it on the Skipper's surfaces first (titles, headers, result lines), because they have the fewest signals.

## 7. Narrator failures to look for
1. First person on a surface with no drawn or named speaker.
2. Two voices on one surface distinguished only by register.
3. Slips with no cover, no signal, or before the audience knows there are two voices.
4. A frame narrator with no want (pure exposition device).
5. The system voice borrowing a character's catchphrases on error, money or account surfaces.
6. Rotation of narrators with no switch signal at the unit start.
7. An unreliable narrator with no corrective channel, so the audience cannot tell unreliability from error.
8. Knowledge leaks: a voice referencing a fact, act or character its row says it cannot know yet.
