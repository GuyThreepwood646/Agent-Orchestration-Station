# Quick plan: web app

One conversation, three short files, one approval. Ask only what would change what gets built, usually 6 to 10 questions. Fill, in this order:

1. docs/planning/product.md, under 8,000 characters. One section per feature with requirements and empty and error cases.
2. docs/planning/architecture.md, under 6,000 characters. Commands as these lines, leaving out what does not exist, with no shell operators:
   `- test: npm test` / `- install: npm ci` / `- dev: npm run dev -- --port {port}` / `- url: http://127.0.0.1:{port}/`
   The test command is required. A shared contract only for a seam two or more epics share:
   `- api | HTTP API | owner: src/server | used by: src/web | files: src/shared/api.ts | change: with-users`
3. docs/planning/epics.md.

## Requirements

One line each, numbered R-1, R-2 and so on across the file, never reused:

`- R-12 A dish can be moved to another day by dragging. Pass: after a move and a reload, it is on the new day only.`

The pass mark is a yes-or-no fact seen from outside, at least 15 characters. No "fast", "easy", "intuitive", "fun" or "nice" without a number or observable fact.

AOS builds only what a requirement names. Before you write the epics, read what you wrote once more: every rule, number, counted thing, screen and option it promises needs a requirement that fails without it.

## Document rules

Level 2 for a subject, level 3 only when a subject passes 1,500 characters; 3,000 at most. Headings are unique, under 60 characters, with no ";", "#" or numbering.

## Epics

At most 3. E1 is the thinnest slice worth using, through every layer; setup is not an epic and not part of E1's In, because AOS builds the Foundation section first, as an item of its own. An epic is something a user can do when it ends, 4 to 15 work items.

```
## E1 Plan one week
Outcome: one sentence, 150 characters at most.
In: 180 at most.
Out: 110 at most.
Requirements: R-1, R-2
Read: docs/planning/product.md#Week plan; docs/planning/architecture.md#Saving data
Done when:
1. 90 characters at most; 2 to 5 lines, one of them a failure case.
```

Only E1 has In, Out, Read and Done when. Later epics have Outcome and Requirements. Name at most 50 characters. Read names headings exactly, 6 at most, and never Foundation, which is done by then. Every requirement is in an epic or under "Not in version 1". E1 has at most 12 requirements, and at least one a user can see (not from "Rules for every feature").
