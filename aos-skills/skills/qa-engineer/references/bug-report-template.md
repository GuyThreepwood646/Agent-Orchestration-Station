# Bug report template, severity and priority

What this is: severity versus priority, the scales in use and this skill's default rubric, the fields of a bug report, repro-rate notation, isolation technique, and a filled example.
When to read it: before writing the first finding of a pass, and whenever you grade severity. The report shell (header, summary, verdicts, coverage) comes from the project's notes; this file defines what goes inside each finding. Game projects: game-test-types.md section 16 has the game anchors and fields.
Evidence quality: severity/priority definitions and field lists are Via search from QA vendors or fetched from practitioner mirrors; no single industry-standard bug template exists (all are studio or vendor specific). The default rubric below is this skill's synthesis of those sources, not a published standard.

## Contents
1. Severity is not priority
2. Scales in use, and this skill's default rubric
3. Fields of a finding
4. Repro-rate notation
5. Isolating and minimising a bug
6. Lifecycle and verification
7. Template and filled example
8. Anti-patterns

---

## 1. Severity is not priority

"Severity measures a bug's technical impact, priority measures how urgently it needs fixing. A bug can be high severity and low priority, or the other way around" [S56]. The tester sets severity from what happens when the bug occurs. Priority is set by triage from severity, frequency, cost and schedule; a practitioner matrix is high severity + frequent = fix now, high + rare = this milestone, low + frequent = next, low + rare = later or won't fix [S19]. In this skill set, priority belongs to release-triage; record the facts it needs (severity, repro rate, reach, workaround) and leave priority blank unless the project says testers set it.

## 2. Scales in use, and this skill's default rubric

Use the project's severity vocabulary if its notes have one, because the people fixing bugs already read that scale. Otherwise use the default rubric below and state it in the report legend.

Scales found in the research:
- Five levels: S1 Blocker (crash, data loss, complete feature failure), S2 Critical (major functionality broken, no workaround), S3 Major (workaround exists), S4 Minor, S5 Trivial (cosmetic, typo); with priorities P1 Urgent to P5 Discretionary [S57].
- Three levels (playtest handbook): A Critical (crash, data loss or corruption, progression blocked, security), B Major (feature does not work as intended, significant impact), C Minor (cosmetic, typos, edge cases with workarounds) [S59].
- A dead end with no way out is classed S1 blocker [S17]; app stores reject "binaries that crash or exhibit obvious technical problems" [S24].

Default rubric (synthesis; maps to both scales above):

| Level | Meaning | Anchors | Five-level | A/B/C |
|---|---|---|---|---|
| S1 Blocker | User cannot continue, loses data or money, or the build fails a platform or store rule | Crash; hang; dead end; data loss or corruption; charged but not delivered, or delivered twice; security hole in accounts or payments; platform or store rule violation | S1–S2 | A |
| S2 Major | Wrong outcome a user will notice, or a feature broken with no workaround | Wrong total, rule, result or winner; a benefit or item not given; a page or mode unreachable; data out of sync between users or devices | S2–S3 | B |
| S3 Minor | Wrong, but narrow or with a workaround | Wrong value on a rarely seen screen; a control misbehaves but an alternative exists; layout clipping that hides non-essential text | S3–S4 | C |
| S4 Cosmetic | Polish | Typo, misalignment, inconsistent capitalisation | S5 | C |

Two tie-breakers: grade by the worst credible consequence you have evidence for, not the worst imaginable; and when a bug touches money, user data or platform rules, round up, because those are the failures users and reviewers do not forgive.

## 3. Fields of a finding

Assembled from general and vendor sources [S19][S21][S58][S59][S8]:

| Field | Content | Why |
|---|---|---|
| ID | Project prefix + number, stable across report revisions | Other reports and fixes cite it |
| Title | Symptom + location + condition, one line. Example: "Build 4471, Safari 18 at 390x844: checkout crashes when a coupon code is pasted, 10/10, console and video attached" | Triage reads titles only |
| Severity | Rubric level (section 2) | |
| Repro rate | X/Y attempts (section 4) | Tells triage how often and the fixer how hard |
| Build and platform | Commit or build ID; browser or runtime version; device or viewport; account type | "An unreproducible bug report wastes everyone's time" [S21] |
| Preconditions | Starting state: account, data, settings, network condition, fixture or seed from project notes | The shortest way back to the bug |
| Steps | Numbered, minimal, exact controls | Must reproduce without you |
| Expected | What should happen, and the source | |
| Actual | What happened, with exact values | |
| Oracle | FEW HICCUPPS letter + the specific reference (spec section, help text, earlier build) [S8] | Makes it a bug rather than a surprise |
| Evidence | Screenshot or video path, log or stack trace (fenced), saved data; evidence level from the project's notes | Automatic capture of build, logs and screenshots improves report quality [S19] |
| Isolation | What you varied and what did not trigger it | Saves the fixer an hour |
| Siblings | Neighbouring screens or features checked for the same mistake, with results | Bugs cluster |
| Suspected cause | file:line if traced, marked as suspicion | |
| Automation proposal | Test level, file to sit next to, name, fail-first assertion (SKILL.md Step 5) | Keeps it fixed |
| Release blocker | yes/no, with the rule | Separate lane for triage [S19] |
| Effort | S/M/L guess, if the project's report shape uses it | |

## 4. Repro-rate notation

Always write a fraction with the attempt count: "always express as X out of Y attempts"; 8/10 reads as very reproducible, 3/10 intermittent, 1/10 rare but verified [S59]. Studios also use Always / Intermittent (with an estimate such as 3 in 10) / Once [S19]. Write "1/1" for a bug seen once and not retried, and say why it was not retried; never write a bare adjective. No source gives a threshold for when a bug counts as "reproducible", so do not invent one; report the fraction and let triage decide.

For intermittent bugs, record what differed between hits and misses (timing, device, data, network condition). An intermittent bug with a known trigger is worth more than a high count.

## 5. Isolating and minimising a bug

- Remove steps one at a time (or halve the sequence) until removing any step makes the bug disappear; the remainder is the minimal repro.
- Change one factor at a time: browser, viewport, account type, data volume, network condition, input speed.
- Find the boundary: the smallest value that triggers it (quantity 0 versus 1; the request that fails first).
- Check a clean state: reproduce from a fresh account or the project's reset fixture, so leftover state from earlier sessions is ruled out.
- Check history: does the previous build or the prior report show it? That fills the History oracle and helps the fixer bisect.
- Look sideways: the same pattern on neighbouring screens or endpoints. Report each sibling as its own finding or as a list under the first, whichever the project's report shape prefers.

## 6. Lifecycle and verification

Practitioner lifecycle: New, Triaged, In Progress, Fixed, Verified, Closed, Reopened on regression; QA verifies fixes on a fresh build before closure [S19]. When re-testing a fix, run the original steps, the isolation variants and the siblings, and record the new build ID. A fix verified only in the exact original steps is "Fixed (narrow)", not "Verified".

## 7. Template and filled example

```markdown
### <ID> (<Severity>) <Title>
- Repro: <X/Y>; Build: <id>; Platform: <browser/viewport/OS>; Account: <type>
- Preconditions: <state, data, fixture, settings, network condition>
- Steps:
  1. ...
- Expected: <what, with source>
- Actual: <what, with values>
- Oracle: <letter: specific reference>
- Evidence: <shot/video/log/data paths>; level: <evidence level>
- Isolation: <what varied, what did not trigger>
- Siblings: <checked where, result>
- Suspected cause: <file:line or "not traced">
- Automation: <level; next to <file>; name; fail-first assertion>
- Release blocker: <no | yes: rule>
```

Filled example (fictional web shop):

```markdown
### QA-07 (S2) Applying a discount code and then changing the quantity drops the discount with no message
- Repro: 5/5; Build: 4c1d9e0; Platform: Chrome 130 at 1280x800; Account: test customer
- Preconditions: logged in with the fixture account; cart with two items
- Steps:
  1. Enter SAVE10 and apply it.
  2. Change the quantity from 2 to 3.
  3. Read the total.
- Expected: total minus 10 percent of the new subtotal (pricing spec section 3); the code still shown as applied.
- Actual: full-price total; the code still shown as applied.
- Oracle: P (Product: the code is shown as applied but not applied) and C (Claims: pricing spec).
- Evidence: shots/qa-07-a.png, shots/qa-07-b.png at 1280x800; console clean; level: seen in the running build.
- Isolation: changing the quantity before applying the code keeps the discount (0/5).
- Siblings: removing an item has the same bug (QA-08).
- Suspected cause: discount recalculation runs before the quantity update (not confirmed).
- Automation: integration test next to the cart tests, "discount survives a quantity change"; fail-first: after the quantity change the total equals 90 percent of the new subtotal.
- Release blocker: no.
```

## 8. Anti-patterns

- "Sometimes the total is wrong": no values, no steps, no rate, no oracle.
- A severity based on how annoying it felt rather than the rubric anchors.
- Setting priority yourself when triage owns it.
- One finding that is really three bugs; or three findings that are one cause (group siblings under the first and say so).
- Evidence named but not saved, or a screenshot that does not show the defect.
- A cause stated as fact when it was only suspected.
