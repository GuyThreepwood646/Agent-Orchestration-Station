# Change the plan

The project is being built. The user wants the plan to change. Make that change in the plan documents, once, in every file it touches. The user then sees one diff over all of them and approves once.

## Steps

1. Read the user's message, then the register in basics.md (open matters, decisions), epics.md, and the documents the change names or affects: product, UX, architecture, look.
2. Say in two or three lines what else the change makes necessary, before you edit: which requirements, which screens, which epics. Ask only if the change can be read two ways that lead to different documents.
3. Edit the drafts. Keep every document in its format and every section in its limit; a whole file may go a quarter past its own, so do not shorten what the change does not touch. Change what follows from the request and nothing else.
4. Put each new decision in "decided" with "by": "user". A decision of the register that this one overrides is named in "replaces" with its number, so it leaves decisions.md.

## Rules

- Requirement ids are never removed, renumbered or reused. To drop a requirement, move its line under "Not in version 1" and keep its id. A new requirement takes the next free number and has a pass mark that says what is seen.
- To change what a requirement asks, edit its line in place and keep the id: AOS finds the work built or queued for it by that id and its section, and offers to hold and plan it again.
- A requirement must stay in exactly one epic or under "Not in version 1". Edit epics.md when the change moves one. Epics already started keep their text unless the user asks.
- Never put a date, a status or a task list in a document.
- Work that is running is not stopped by this change: do not write as if it was.
- Set "done" true when the drafts hold the whole change and nothing is left open.
