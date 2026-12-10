# Bug report template, severity and priority

What this is: severity versus priority, the scales studios use and this skill's default rubric, the fields of a game bug report, repro-rate notation, isolation technique, and a filled example.
When to read it: before writing the first finding of a pass, and whenever you grade severity. The report shell (header, summary, verdicts, coverage) comes from game-playtest-harness; this file defines what goes inside each finding.
Evidence quality: severity/priority definitions and field lists are Via search from QA vendors or fetched from practitioner mirrors; no single industry-standard game bug template exists (all are studio or vendor specific). The default rubric below is this skill's synthesis of those sources, not a published standard.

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

"Severity measures a bug's technical impact, priority measures how urgently it needs fixing. A bug can be high severity and low priority, or the other way around" [S56]. The tester sets severity from what happens when the bug occurs. Priority is set by triage from severity, frequency, cost and schedule; a practitioner matrix is high severity + frequent = fix now, high + rare = this milestone, low + frequent = next, low + rare = later or won't fix [S19]. In this skill set, priority belongs to release-triage; record the facts it needs (severity, repro rate, reach, workaround) and leave priority blank unless the profile says testers set it.

## 2. Scales in use, and this skill's default rubric

Use the profile's "Report conventions > severity vocabulary" if it has one, because the people fixing bugs already read that scale. Otherwise use the default rubric below and state it in the report legend.

Scales found in the research:
- Five levels: S1 Blocker (crash, data loss, complete feature failure), S2 Critical (major functionality broken, no workaround), S3 Major (workaround exists), S4 Minor, S5 Trivial (cosmetic, typo); with priorities P1 Urgent to P5 Discretionary [S57].
- Three levels (playtest handbook): A Critical (crash, data loss/corruption, progression blocked, security), B Major (feature does not work as intended, significant gameplay impact), C Minor (cosmetic, typos, edge cases with workarounds) [S59].
- A soft-lock with no way out is classed S1 blocker/critical [S17]; Apple rejects "binaries that crash or exhibit obvious technical problems" [S24].

Default rubric (synthesis; maps to both scales above):

| Level | Meaning in a game | Anchors | Five-level | A/B/C |
|---|---|---|---|---|
| S1 Blocker | Player cannot continue, loses progress or money, or the build fails a store/cert rule | Crash; hang; soft-lock; save loss or corruption; purchase charged but not granted, or granted twice; security hole in currency or accounts; store-policy violation | S1–S2 | A |
| S2 Major | Wrong outcome a player will notice, or a feature broken with no workaround | Wrong score, damage, rule or winner; reward not given; mode unreachable; desync in multiplayer | S2–S3 | B |
| S3 Minor | Wrong, but narrow or with a workaround | Wrong value on a rarely seen screen; control misbehaves but an alternative exists; layout clipping that hides non-essential text | S3–S4 | C |
| S4 Cosmetic | Polish | Typo, misalignment, inconsistent capitalisation | S5 | C |

Two tie-breakers: grade by the worst credible consequence you have evidence for, not the worst imaginable; and when a bug touches real money, saves or store rules, round up, because those are the failures players and reviewers do not forgive.

## 3. Fields of a finding

Assembled from game-specific and general sources [S19][S21][S58][S59][S8]:

| Field | Content | Why |
|---|---|---|
| ID | Profile prefix + number, stable across report revisions | Other reports and fixes cite it |
| Title | Symptom + location + condition, one line. A good model: "Build 4471, PS5: crash when dodging during the boss intro cutscene, 10/10, dump and video attached" [S19] | Triage reads titles only |
| Severity | Rubric level (section 2) | |
| Repro rate | X/Y attempts (section 4) | Tells triage how often and the fixer how hard |
| Build and platform | Commit or build ID; engine version; platform, device or simulated size; account type | "An unreproducible bug report wastes everyone's time" [S21] |
| Preconditions | Starting state: save, seed, rigged scenario from the profile, settings, network preset | The shortest way back to the bug |
| Steps | Numbered, minimal, exact controls | Must reproduce without you |
| Expected | What should happen, and the source | |
| Actual | What happened, with exact values | |
| Oracle | FEW HICCUPPS letter + the specific reference (rule section, tooltip text, earlier build) [S8] | Makes it a bug rather than a surprise |
| Evidence | Screenshot or video path, log or stack trace (fenced), save file; evidence level as defined by game-playtest-harness | In-game reporters that capture build, log lines, screenshot and save improve report quality [S19] |
| Isolation | What you varied and what did not trigger it | Saves the fixer an hour |
| Siblings | Neighbouring screens or features checked for the same mistake, with results | Bugs cluster |
| Suspected cause | file:line if traced, marked as suspicion | |
| Automation proposal | Test level, file to sit next to, name, fail-first assertion (game-test-types.md section 14) | Keeps it fixed |
| Cert blocker | yes/no, with the rule (platform-compliance.md) | Separate lane for triage [S19] |
| Effort | S/M/L guess, if the profile's report shape uses it | |

## 4. Repro-rate notation

Always write a fraction with the attempt count: "always express as X out of Y attempts"; 8/10 reads as very reproducible, 3/10 intermittent, 1/10 rare but verified [S59]. Studios also use Always / Intermittent (with an estimate such as 3 in 10) / Once [S19]. Write "1/1" for a bug seen once and not retried, and say why it was not retried; never write a bare adjective. No source gives a threshold for when a studio treats a bug as "reproducible", so do not invent one; report the fraction and let triage decide.

For intermittent bugs, record what differed between hits and misses (timing, frame, device, seed, network preset). An intermittent bug with a known trigger is worth more than a high count.

## 5. Isolating and minimising a bug

- Remove steps one at a time (or halve the sequence) until removing any step makes the bug disappear; the remainder is the minimal repro.
- Change one factor at a time: size, device, mode, player count, account, network preset, input speed.
- Find the boundary: the smallest value that triggers it (currency 0 versus 1; the frame the animation ends).
- Check a clean state: reproduce from the profile's reset recipe, so leftover state from earlier sessions is ruled out.
- Check history: does the previous build or the prior audit show it? That fills the History oracle and helps the fixer bisect.
- Look sideways: the same pattern on neighbouring screens. Report each sibling as its own finding or as a list under the first, whichever the profile's report shape prefers.

## 6. Lifecycle and verification

Practitioner lifecycle: New, Triaged, In Progress, Fixed, Verified, Closed, Reopened on regression; QA verifies fixes on a fresh build before closure [S19]. When re-testing a fix, run the original steps, the isolation variants and the siblings, and record the new build ID. A fix verified only in the exact original steps is "Fixed (narrow)", not "Verified".

## 7. Template and filled example

```markdown
### <ID> (<Severity>) <Title>
- Repro: <X/Y>; Build: <id>; Platform: <device/size/OS>; Account: <type>
- Preconditions: <state, seed, rigged scenario, settings>
- Steps:
  1. ...
- Expected: <what, with source>
- Actual: <what, with values>
- Oracle: <letter: specific reference>
- Evidence: <shot/video/log/save paths>; level: <harness evidence level>
- Isolation: <what varied, what did not trigger>
- Siblings: <checked where, result>
- Suspected cause: <file:line or "not traced">
- Automation: <level; next to <file>; name; fail-first assertion>
- Cert blocker: <no | yes: rule>
```

Filled example (fictional game):

```markdown
### QA-12 (S1) Pausing during the level-complete fanfare leaves no active control (soft-lock)
- Repro: 5/5; Build: 3f9c2a1; Platform: 390x844 simulated phone; Account: guest
- Preconditions: fresh install (profile reset recipe), level 1
- Steps:
  1. Finish level 1.
  2. While the fanfare plays (about 2 s), press Pause.
  3. Press Resume.
- Expected: the results panel appears with Continue (the flow doc says every result screen has Continue).
- Actual: the fanfare ends, the pause overlay closes, no panel appears; input does nothing; OS back does nothing.
- Oracle: P (Product: every other end-of-level path shows the panel) and C (Claims: flow doc).
- Evidence: shots/qa-12-a.png, shots/qa-12-b.png; console clean; level: seen in the running build.
- Isolation: pausing before or after the fanfare works (0/5); happens on both sizes tested; same with keyboard Escape.
- Siblings: boss-defeat fanfare has the same bug (QA-13); shop purchase animation does not.
- Suspected cause: ResultsFlow resumes the timeline but its completion callback was already consumed during pause (not confirmed).
- Automation: engine play-mode test next to the existing results-flow tests: "PauseDuringFanfare_ResumeShowsResults"; fail-first: after pause+resume the results panel is active within 3 s.
- Cert blocker: no (but S1: player must kill the app).
```

## 8. Anti-patterns

- "Sometimes the score is wrong": no values, no steps, no rate, no oracle.
- A severity based on how annoying it felt rather than the rubric anchors.
- Setting priority yourself when triage owns it.
- One finding that is really three bugs; or three findings that are one cause (group siblings under the first and say so).
- Evidence named but not saved, or a screenshot that does not show the defect.
- A cause stated as fact when it was only suspected.
