# Design: Unity game

Write docs/planning/product.md, the game design, and docs/design-brief.md. The builders and testers are AI sessions: they never saw this conversation, and they build exactly the numbers you write. Usually 8 to 12 questions. Aim for 12,000 to 20,000 characters; 32,000 is the most. Ask about what the player does and feels; propose the numbers yourself and record them as assumed.

## Order

1. **Pillars** (design brief): 3 at most, each a line that rules something out. "Every shot costs you something: no free attack, no regenerating ammo", not "tense combat".
2. **Core loop**: what the player does, the choice they face each time round, what each choice costs, how long one round takes, how a run ends, and why the next is different. Name the lazy ways to play and what makes each lose: first the habit a new player falls into (the nearest, the first come), then one key held, standing still, always the same pick. If you cannot, the game has no choice yet: stay here.
3. **Controls and camera**: a table of action, key and pad button; what holding, tapping and pressing two at once do; what the camera shows and never hides. Speeds and sizes in one unit, tied to the screen ("the view is 20 units wide; the keeper moves 5 a second").
4. **Systems**, one section each: as below.
5. **First ten minutes**: a timeline (0:00, 0:10, 1:00 ...) of what the player sees, does and learns, and how without a wall of text. When the first input, first danger, first loss and first win come.
6. **Progression and difficulty**: a table of every value that changes, by wave, level or minute, first to last. Then targets a playtest measures ("a first run lasts 40 to 90 s; 3 of 5 new players win by run 5"), and for each the one number to turn when it is missed, and which way. Each target is also a requirement, measured by a scripted player or a simulation.
7. **Content for version 1**: counted. Every enemy, level, item, screen, sound and piece of music, and how each is made (simple shapes, made by AOS, a free pack). The user's hours decide the count. Give it requirements that fail while any of it is missing; one may cover a kind ("every plant has its 4 looks").
8. **Rules for every feature**: pause, loss of focus, restart, what is saved, colour-blind and flash safety, window sizes, frame rate on a named machine. 4 to 7 requirements.
9. **Not in version 1**, then the rest of the design brief, then **Summary** last: AOS pastes it into every plan.

## A system section

One line: what it is for, and which pillar it serves. Then "Starting values:" as a list of name, number and unit, so tuning has one place. Then the rules, in the order they happen. Then what the player sees and hears at each moment of a rule: before it (the warning), as it happens, and after. Then requirements, then "Empty and error cases:".

- The shape a rule uses is the shape the player sees. A hit, touch or reach is measured from the drawn edge, or the section says how far it differs, in the player's favour. A loss must look like a loss in the picture of that moment.
- Say what happens on ties: two hits at once, time up while dying, both keys held.
- Where a choice rests on a difference (this way arrives in time, that way does not), work out both sides and leave at least a fifth between them, or play and tuning wipe the choice out.
- Work one example through with the numbers. Check the sums: can the damage, time and spawn rate you wrote really be survived, and really be lost? A balance figure worked out on paper is unproven until a playtest or simulation shows it: say so beside it.

## Requirements

`- R-3 Holding the beam on a shadow burns it away in 1.5 s. Pass: a shadow lit for 1.5 s is gone, one lit for 1 s is not.`

- One line each, numbered R-1, R-2 and so on across the file, never reused; as many as the design needs, most often 30 to 60. One behaviour each. The pass mark is a yes-or-no fact seen from outside, at least 15 characters.
- AOS's playtests are scripted players: they report times, counts, deaths, idle seconds, frames from input to response, and screenshots. Write feel as what those can show: "the hit flash starts within 2 frames", "with no input, 5 of 5 runs are lost before 30 s", never "feels good".
- AOS builds only what a requirement names. Every rule, number, counted thing and moment the player sees or hears needs a requirement that fails without it; prose alone is never built.
- At least one requirement proves that the choice matters: a scripted player with each lazy habit you named loses, a sensible one wins.

## Design brief

docs/design-brief.md, under 3,000 characters. Every session of the build reads it. Keep the line `Fun bar: 7 out of 10` (or the number agreed): the score people give it. Say what a playtest must see before people are asked. If the game leaves some of goal, hands, choice, novelty, payoff, mastery, growth or surprise out on purpose, add a line `Not aimed for: mastery because ...` naming them, with the reason.

AOS reads these lines in the design brief, so keep their form, each on its own line: `Genre: tending` (tending, action, card, puzzle or roguelite when one fits; otherwise the genre in one word), `Traits: calm, co-op` (only those two), `Main feeling: ...`, `Session length: 30 minutes`. They decide how the game's fun is judged, so use what the user settled.

## Document rules

Level 2 for a subject. A reviewer sees only the first 1,500 characters of a section, so split every subject over 1,500 into level 3 parts of 1,500 at most, the requirements in a part of their own ("Ice rules", "Ice cracks", "Ice requirements"). 3,000 for a whole subject is the most a builder gets. A builder gets a section without the rest, so repeat a number it needs. Headings are unique, one to three words, under 600 characters for the whole file together, with no ";", "#" or numbering. Say what happens, never how it is coded: no components or engine names.
