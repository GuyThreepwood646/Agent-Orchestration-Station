# Task-based review heuristics

What this is: checks a product reviewer can run on a feature without a usability lab: heuristics, walkthrough questions, and passes for first use, return use, errors, empty states and copy.
When to read it: at SKILL.md step 2 (the walk) and step 4 (severity). Use the one-line examples to name a finding in the product's own terms.
Sources: each item names its source. Where a source is not named it is working practice, not a published standard. No thresholds here are standards; none are given as numbers.

## Contents
1. Nielsen's ten heuristics
2. Cognitive walkthrough: four questions
3. First-use pass
4. Return-use pass
5. Error recovery
6. Empty and first-run states
7. Copy clarity
8. Recording a finding

---

## 1. Nielsen's ten heuristics

Source: Jakob Nielsen, "10 Usability Heuristics for User Interface Design" (Nielsen Norman Group, 1994, later updated). Each one below is paraphrased; the example is an illustration.

1. **Visibility of system status.** The product says what is happening. Example: a "Save" button gives no sign it finished, so the user saves twice.
2. **Match between system and the real world.** Words and order follow the user's language. Example: a field labelled "Ingest pipeline ID" where the user is looking for "Order number".
3. **User control and freedom.** The user can leave, undo or cancel without damage. Example: a wizard with no way back after step 3 without losing the entries.
4. **Consistency and standards.** The same thing looks and behaves the same everywhere, and follows platform convention. Example: "Delete" is a red button on one page and a grey link on the next.
5. **Error prevention.** The design stops a mistake before it happens. Example: a destructive "Remove all" sits next to "Save" with no confirmation.
6. **Recognition rather than recall.** Options are visible; the user does not have to remember a command or a path. Example: a CLI that needs `--format` values the user must look up each time, with no list in the help.
7. **Flexibility and efficiency of use.** Shortcuts exist for frequent users without slowing new users. Example: a bulk action appears only after the user knows a hidden key.
8. **Aesthetic and minimalist design.** Only what the task needs competes for attention. Example: three competing calls to action on a sign-up screen.
9. **Help users recognize, diagnose and recover from errors.** Errors say what happened in plain words and what to do next. Example: "Error 500" with no next step.
10. **Help and documentation.** Help is findable and about the user's task. Example: a help page that describes the internal module list, not how to finish the task.

## 2. Cognitive walkthrough: four questions

Source: Wharton, Rieman, Lewis and Polson, "The Cognitive Walkthrough Method: A Practitioner's Guide" (in Nielsen and Mack, *Usability Inspection Methods*, 1994); the four-question form is as used by Spencer (SIGCHI, 2000). Run it for each step of the task, with the user's goal as the subtask.

For each step, ask:

1. **Will the user try to achieve the effect that this step produces?** (Does the user want this now, given where they are?)
2. **Will the user notice that the correct action is available?** (Is the control visible at the moment it is needed?)
3. **Will the user associate the correct action with the effect they are trying to achieve?** (Does the label say what it does, in the user's words?)
4. **If the correct action is performed, will the user see that progress is being made?** (Is there a visible result that the step worked?)

A "no" to any question is a finding. Record the step, the question number, and the evidence (screenshot path with its look.py verdict, command output, or code `path:line`).

## 3. First-use pass

Practice, not a named standard. Walk the task as someone who has never seen the feature:

- Start from the entry point a real user would take, with no prior setup, no saved data and no hints from the team.
- Note every point where you guess. A guess is a finding unless the guess is correct and cheap to make.
- Check the labels on the first screen only. Would the user know what the feature is for in five seconds of reading? If not, the intent is not visible.
- Check what the product asks for before it gives value. A required field the user cannot yet answer blocks first use.

## 4. Return-use pass

Practice, not a named standard. Walk the task again as someone who has used the feature before:

- Start with existing data, saved settings and a partly finished task. Are they shown and reusable?
- Check shortcuts and remembered choices. Do they help without hiding the normal path?
- Check what changed since last time. Is a new version's change visible, or does the old habit now do something else?
- Check interrupted work: close the tab mid-task, come back, and see whether the product resumes or loses the work. Losing work is at least major.

## 5. Error recovery

Source: Nielsen heuristic 9 (section 1), plus practice. For each plausible mistake the user can make in the task (wrong format, missing field, wrong item, duplicate, cancelled network call, expired session, no permission):

- Does the product name the problem in the user's terms, next to where the user is working?
- Does it say how to fix it, and does the fix not lose what the user already entered?
- Is the same mistake handled the same way on every screen or command?
- For a CLI or service: is the exit code or status code meaningful, and does the message go to the right stream?

## 6. Empty and first-run states

Practice, not a named standard. Every list, dashboard, report and search has a state with no data. Check:

- The empty state says what the screen is for and gives one clear next action.
- It does not look broken (a blank table with no words is a finding).
- A first run that needs setup says what is needed and why, and can be finished.
- The state after the user deletes or clears their data is the same clear empty state, not an error.

## 7. Copy clarity

Sources: Steve Krug, *Don't Make Me Think* (2000, revised edition 2014) for the idea that users scan and do not read; Nicole Fenton and Kate Kiefer Lee, *Nicely Said* (2014) and Torrey Podmajersky, *Strategic Writing for UX* (2019) for UX copy practice; Nielsen heuristic 2 (section 1). Check each label, button, heading and error:

- Does it use the user's word for the thing, not the team's?
- Does a button say what happens when it is pressed ("Send invoice", not "Submit")?
- Is it short enough to scan? Long explanations go behind a link or a second step.
- Does one word mean one thing across the feature?

## 8. Recording a finding

Every finding that uses these heuristics names:

- the **heuristic or pass** it comes from (for example "Nielsen 5, error prevention", "walkthrough Q2", "return-use pass");
- the **step** of the task it blocks;
- the **evidence** (see SKILL.md's evidence list);
- the **fix**, in the product's own screens and words.

A check you could not run (no build, no data, no second device) is "not checked", not a pass.
