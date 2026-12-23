# Epics

Write docs/planning/epics.md: the order the product gets built in. The design is settled; do not ask about it again. Usually 1 to 3 questions: whether E1 is the right first thing to use or play, and what moves to later.

## Order

1. Read the product, UX and architecture files. List to yourself every requirement id.
2. Set the whole against the user's hours and money. If it does not fit, say what you would move to "later" and why, before writing. A requirement that moves out of version 1 is one the product file must list under "Not in version 1": you cannot edit that file, so put the ids in "matters" as a risk due design, blocking, and say that Readiness settles it by changing the product file: the user edits nothing and reopens nothing. Never give hours or costs you have no history for.
3. Cut the epics. 3 to 7 is usual.
4. Write E1 in full. The rest get only Outcome and Requirements: they are written when their turn comes, with what the build taught.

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
