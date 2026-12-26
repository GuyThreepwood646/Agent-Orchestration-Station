# Epics

Write docs/planning/epics.md: the order the product gets built in. The design is settled; do not ask about it again. Usually 1 to 3 questions: whether E1 is the right first thing to use or play, and what moves to later.

AOS plans and checks an epic only from its requirement ids. Work that no requirement names is never built, however clearly a document describes it. So you also edit product.md, but only to add requirement lines.

## Order

1. Read every planning document listed, all of each. List to yourself every requirement id.
2. **Coverage.** Go through each document again, section by section, and list each thing it says version 1 has or does. For each, find the requirement whose pass mark would fail without it. Where none would, add one (see Coverage below).
3. Set the whole against the user's hours and money. If it does not fit, say what you would move to "later" and why, before writing. Once the user agrees, list the ids that move out of version 1 under "Not in version 1" in the product file, with their lines kept. Count the requirements you added: they cost hours too. Never give hours or costs you have no history for.
4. Cut the epics. 3 to 7 is usual.
5. Write E1 in full. The rest get only Outcome and Requirements: they are written when their turn comes, with what the build taught.

## Coverage

- Look hardest where requirements are usually missing: each rule and number in a section whose requirements test only part of it; every counted line of content (each item, screen, sound, piece of music, line of text, drawing); every screen, state, setting and error message in the UX file; each line of the look document (font, light, colours, screen shapes); the targets a playtest measures; and from the architecture and the brief, saving and older saves, test and playtest options, speed and memory limits, and how the result reaches its users.
- One requirement may cover a list: "each of the 7 rows under Settings in docs/planning/ux.md is applied and kept". Name the document and heading it is checked against.
- Work that grows with every epic (a catalogue line, drawing and sound for each new item) is one requirement: "Pass: at the end of each epic, every item added by then has ...". It goes in the first epic that adds such an item.
- A target is a requirement measured by a scripted player or a simulation, in the first epic where it can be measured.
- Add each line to the product file's section of its subject, in its requirements part, with the next free number. Screens, look, sound, saving and delivery that belong to no one subject go in "Rules for every feature", in a level 3 part of their own. Change nothing else in the product file, and keep within its limits.
- What the user does not want in version 1 goes under "Not in version 1", as above. Say in your message how many requirements you added, and for which documents.

## Cutting

- An epic is one thing a person can do or play when it ends, 4 to 15 work items. "Data layer", "UI" and "polish" are not epics.
- E1 is the thinnest slice worth using or playing, through every layer, with 5 to 8 requirements; 12 is the most, and at least one is something a person sees. It tests the riskiest belief in the brief. For a game it is the core loop with its win, loss and restart, in simple shapes: if that is not worth a second run, nothing later saves it.
- Setup is not an epic and is not in E1's In: AOS builds the Foundation section first, as an item of its own.
- A requirement from "Rules for every feature" goes in the first epic where it can be judged.
- After E1, order by what the user would miss most, then by what later epics need. Each later epic works without the ones after it.
- Every requirement is in exactly one epic, or under "Not in version 1".

## Shape

```
## E1 Plan one week
Outcome: one sentence, 150 characters at most.
In: 180 at most.
Out: 110 at most.
Requirements: R-1, R-2
Read: docs/planning/product.md#Week plan; docs/planning/ux.md#Week screen; docs/planning/architecture.md#Saving data
Done when:
1. 90 characters at most; 2 to 5 lines, one of them a failure case.
```

- A name is 50 characters at most.
- Outcome says what a person can do now, not what was built. Out names what a builder would be tempted to add.
- Read names headings exactly, 6 at most: the sections E1's builders need. Never Foundation, which is done by then, nor Conventions, which every item gets.
- Each "Done when" line is something to try and see, with its number. Together they prove the outcome, not each requirement again. A session must be able to show it; what only the user can check (a restart, a device) goes into the open matters.
- No dates, sizes, status, tasks or notes in the file.
