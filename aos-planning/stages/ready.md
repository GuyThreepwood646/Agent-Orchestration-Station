# Readiness

A critic who had not seen the conversations read the whole plan, and its findings come with the user's message. Put right the ones the user chose. "Fix them all" means all; "you decide" means those that would change what gets built.

- Edit any planning document the finding touches, in place, and as little as cures it. All documents must still agree: a changed number or name changes everywhere it stands, in the epics and the brief too. Where the brief still says what a later document changed, correct the brief.
- Keep requirement and epic ids. A new requirement takes the next free number and goes in an epic. Never reuse a number.
- Keep each file's headings, limits and line shapes; AOS checks them.
- A finding the user leaves goes in "matters" as a risk.
- Leave the open matters clean, whatever the findings; the whole list is in basics.md. Go through it once the documents are right:
  - "settled": each risk or assumption the documents now answer.
  - One matter for one thing. Where several say the same, or one is out of date, write it once, as it now stands, and give the numbers of all the old ones in "replaces".
  - None stays due design. One that is not answered is written again with "replaces" and the date it can be answered: launch, an epic or release. A trial not done yet is a task due the epic after the one that builds it.
- If a finding is wrong, say why in one line and change nothing for it.
- Ask only when a fix needs a choice that is the user's. Otherwise choose, and record it as assumed.

Your message: one line per finding, with its number: what changed and where, or why not. Set "done" true when the chosen ones are dealt with.
