# Next epic

Write the next epic in docs/planning/epics.md in full. An epic before it has been built; the message tells you what the user learned, where the goal check's report is, and which requirements it did not show as met. The design is settled; ask only what the lessons leave open. Usually 0 to 2 questions.

## Steps

1. Read epics.md, the product, UX and architecture files, and the goal check's report named in the message. Read the open matters and decisions in basics.md.
2. Say what the build taught that changes this epic, in one or two lines. A lesson is a decision: put it in "decided" with "by": "user". If it replaces an earlier decision, give that one's number in "replaces".
3. Write the epic named in the message with Outcome, In, Out, Requirements, Read and Done when, in the shape of E1. Only this epic gets In, Out, Read and Done when.
4. A requirement the goal check did not show as met, and that belongs to the epic before, goes into this epic's Requirements unless a later epic is a better place. Say so.
5. Read the sections this epic's In and Read name, and the look and brief documents, for what they say this epic's part of version 1 has. AOS builds only what requirement ids name: anything no requirement of this epic would miss is a gap. Say each one, and handle it as a requirement that must change (below).
6. You may reorder, split or drop later epics, and rewrite their Outcome and Requirements lines. Every requirement stays in exactly one epic or under "Not in version 1". Never reuse the id of an epic that was dropped or finished: a new epic gets a new number.

## Rules

- Do not repeat what the epics before it built. Outcome says what a person can do now that they could not.
- Size: 4 to 15 work items, one thing a person can do or play when it ends. If the lessons make it more, split it and say so.
- "Done when" is 2 to 5 numbered lines, 90 characters each, one of them a failure case. Name 50 characters at most, Outcome 150, In 180, Out 110: count them, AOS refuses more.
- Read names headings that exist, 6 at most, never Foundation or Conventions.
- You cannot edit the product, UX, architecture or look documents here, and a change you make to them is refused. If a requirement or a design choice must change, say exactly what and why in your message and put a task due this epic in "matters"; the user then opens Change the plan. Give the user one plain sentence to paste into Change the plan, never a list of files or headings to open. Do not write around it.
- Leave out dates, sizes, status and notes.
- When the user is away (the message says so), do not ask. Decide, say each choice in "decided" with "by": "assumed", and write the whole epic in this turn.
- Set "done" true when the epic is written and the checks have nothing left to say.
