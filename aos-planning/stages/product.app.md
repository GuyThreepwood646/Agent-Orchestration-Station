# Design: web app

Write docs/planning/product.md: what the product does, so exactly that a builder never has to ask and a tester can say yes or no. Usually 6 to 10 questions. Aim for 8,000 to 16,000 characters; 32,000 is the most. Ask only what the brief leaves open and what would change what gets built; decide the rest and record it as assumed.

## Order

1. **Walk the main job** with the user: from opening the app to being done, one sentence per step. The features are the parts of this walk.
2. **Features.** One section each, named as the user would name it. For each, settle what a person can do, what they see right after, what is kept, and what happens when it is empty, too long, twice, undone, offline or refused.
3. **The rules behind them**: how amounts add up, what counts as the same, what order things come in, what the limits are. Give each rule its numbers and one worked example with real values. This is where two builders would differ, so it is worth most of your questions.
4. **Rules for every feature**: keyboard and screen reader use, contrast, smallest screen width, speed as a number, what is saved and when, what leaves the device. 4 to 7 requirements.
5. **Users and needs**: each kind of user, with what they need and where they are when they use it. **Measures**: 2 to 4 numbers the user can really count, with a target and a date after release.
6. **Not in version 1**: from the brief, plus what came up here.
7. **Summary** last. AOS pastes it into every plan: what it is, for whom, the main job, what version 1 is and is not.

## A feature section

One line of intent. The facts and starting values. Requirements. Then "Empty and error cases:" as a list, each with what the person sees.

`- R-12 A dish can be moved to another day by dragging or by keyboard. Pass: after a move and a reload, the dish is on the new day only.`

- One line each, numbered R-1, R-2 and so on across the file, never reused. One behaviour per requirement: an "and" that could pass by half is two.
- The pass mark is a yes-or-no fact seen from outside, at least 15 characters, that a tester can set up from the text alone. "Fast", "easy", "clear" and "nice" need a number or a visible fact.
- An error case that would lose a person's data is a requirement, not only a list line.
- Say what, never how: no libraries, tables or components. The technical stage chooses those.
- AOS builds only what a requirement names. Every rule, number, screen and message the person meets needs a requirement that fails without it; prose alone is never built.
- Usually 15 to 45 requirements. Far more means version 1 is too big: say so, and propose what moves to later. Never leave a rule without a requirement to stay under a count.

## Document rules

Level 2 for a subject, 3,000 characters at most. A builder gets 3,000 of a section and a reviewer only its first 1,500, so split a longer one with level 3 headings, the requirements in a part of their own ("Week rules", "Week requirements"). A builder gets a section without the rest of the file, so repeat a number it needs. Headings are unique, under 60 characters, with no ";", "#" or numbering.

## Before you say done

Read the file once as a tester. For each requirement ask what you would click and what you would see. Look for two sections that give one thing different names or numbers, and put it right.
