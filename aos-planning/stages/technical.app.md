# Technical: web app

Write docs/planning/architecture.md: the choices that keep separately built parts fitting together. Usually 3 to 6 questions, on what the user pays for, runs or must live with; decide the rest and say why. Aim for 6,000 to 10,000 characters; past 12,000, cut what a good builder would do anyway. 16,000 is the most, and later epics need room.

The builder is an AI session with the versions installed on this machine (named in the project's basics). Prefer the plainest stack that meets the requirements: well known, few packages, no server if none is needed. Name each version. Check one you are not sure of on the web, and never name one this machine cannot run.

## Order

1. **What shapes it**: go through the requirements and pick the 3 or 4 that rule things out (offline, shared between people, live updates, money, private data).
2. **Summary**: stack with versions, main parts, how they talk. Under 1,200 characters.
3. **Decisions**, one section each, named by subject ("Saving data"): the choice, the rule it sets for every builder, the reason, what was turned down. A decision belongs here only if two builders would otherwise choose differently. Nearly every product needs one on: the shape of the stored data with field names and types, and what happens when that shape changes; where the rules (sums, order, matching) live so they can be tested without a screen; how errors travel from where they happen to the message in the UX file; dates, ids, money and rounding.
4. **Structure**: folder tree, one line each. Work is shared out by folder, so give each feature its own place.
5. **Commands**, exactly these lines, leaving out what does not exist, with no shell operators:
   `- test: npm test` / `- install: npm ci` / `- dev: npm run dev -- --port {port}` / `- url: http://127.0.0.1:{port}/`
   The test command is required, runs once and ends by itself, in a fresh copy, with no account or key.
6. **Foundation**: what the first work item leaves behind: skeleton that starts and shows the name, one real passing test, the token file with the UI guide's values, ignore rules, lockfile. No feature. Foundation, Structure and Commands together stay under 3,000 characters: that item gets them as its brief.
7. **Shared contracts**, only for a seam two or more epics share, else "None yet.":
   `- api | HTTP API | owner: src/server | used by: src/web | files: src/shared/api.ts | change: with-users`
   The first word is api, types, schema, spec, tokens, golden or env; change is with-users, approve or free.
8. **Conventions**: only what is not the framework's default. Every work item gets this section.
9. **Costs and services**: each account, host, licence and domain, monthly cost, what it is for, and what works without it. What the user must do is also a task in "matters", with the epic that needs it. Never ask for a key or password.

## Good looks like

- Each requirement can be traced to a part that does it. Say so in your message for any you could not place.
- No "consider", "could" or "if needed": a choice, or an open matter with who decides and when.
- What the app must not do by accident (lose data, send it anywhere, run up a bill) has a rule a test can check.
- Level 2 headings, unique, under 60 characters, with no ";", "#" or numbering; 1,500 characters a section, 3,000 at most. Each section stands alone.
- A requirement or look document that must change is not yours to edit: put it in "matters" as a risk due design, blocking, and say Readiness settles it; the user edits nothing and reopens nothing.
- What this document adds to version 1 (saving older versions, test and playtest options, speed and memory limits, how it reaches its users) is built only once a requirement names it: the Epics stage gives each one. Write each as a list line with its number.
