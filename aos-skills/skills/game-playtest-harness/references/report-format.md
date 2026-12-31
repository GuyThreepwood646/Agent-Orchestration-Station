# Report, evidence and verdict format
What this is: the shared shape of every audit report the role skills write (header, summary, findings, verdicts on earlier audits, coverage), the evidence levels, the play log and screenshot conventions, and the static-trace variant.
When to read it: before writing the report skeleton (workflow step 5), and again before the final reply.
Evidence quality: the field list and repro-rate convention come from game QA practice documents [S49][S50]; the evidence ladder, file naming and bundle layout are this skill's own conventions, chosen so that release-triage can merge reports mechanically.

## Contents
1. Where it goes
2. Skeleton
3. Finding block
4. Evidence levels
5. Severity and repro rate
6. Verdicts on earlier audits
7. Coverage section
8. Pass verdict
9. Evidence bundle: play log, screenshots, manifest
10. Static-trace variant
11. The final reply

## 1. Where it goes
- Folder, file name and ID prefix come from the profile ("Report conventions"). If it is silent, use `<the folder where earlier audits live>/<role>-audit-<YYYY-MM-DD>.md`, add `-live` for a pass that ran the game and `-static` for one that did not, and use a short uppercase role prefix (QA, FUN, NAR, ART, BAL, UX).
- The report is the only file a pass writes into the repo. Screenshots, logs and scratch notes go in the session's scratch folder, because images in the repo get committed by accident and bloat history.
- Write the skeleton first and append findings as you go, so an interrupted pass still leaves a usable report. Fill the summary table last.

## 2. Skeleton

```markdown
# <Role> audit: <game> (<live | static>, <YYYY-MM-DD>)

| Field | Value |
|---|---|
| Build | <commit hash> on <branch>; dirty files: <none or list> |
| Build proof | <quoted log line, version string or visible change only this item's code produces, or "build not proven new"> |
| Engine | <engine + version>; driver: <tool names used> |
| Sizes | <W x H list, Simulator device if any, as read back from the engine> |
| State | <fresh / veteran: exact keys set>; account: <type, environment> |
| Suites | <suite: passed/total per suite; red tests listed> |
| Profile | <path + profile-version, or "none: proposed draft attached"> |
| Evidence | <scratch folder path>; <n> screenshots; play log <path> |
| Pass verdict | <Complete / Partial / Blocked>: <one line> |

## Summary
| Severity | Count | IDs |
|---|---|---|

Top findings (one line each, most severe first).

## Scope
What this pass covered and what it deliberately did not, with the reason.

## Findings
### <ID> <Title>
...

## Verdicts on earlier audits
| ID | Earlier claim (short) | Verdict | Evidence |
|---|---|---|---|

## Coverage
<matrix as executed, suite counts, what was not reached and why>
```

## 3. Finding block
The heading line is exactly `### <ID> <Title>`: release-triage parses reports by that pattern, so keep the ID first and the title on one line.

```markdown
### QA-07 Store "Buy" button hidden behind the bottom safe-area inset at 360x780
- Severity: S2 (feature unusable at this size, no workaround)   Repro: 3/3
- Where: <screen / mode> at <size>, <state>
- Steps: 1. ... 2. ... 3. ...   (exact taps or calls; minimal)
- Expected: <what the source of truth says, with its path and section>
- Actual: <what happened>
- Evidence: Seen live: shots/qa_014_store-buy-hidden.png; console clean
- Cause: <file:line when traced; otherwise "not traced">
- Fix: <concrete, minimal, in the project's own patterns>
- Effort: S | M | L
- Related: <earlier IDs, known-gap entries, or none>
```
Rules that keep findings useful:
- One problem per finding. If two symptoms share a cause, make one finding and list both symptoms, so triage does not fix the same thing twice.
- "Expected" cites the oracle (the doc, rule or consistency argument that makes this a failure rather than a surprise); a finding without an oracle is a question, and belongs in a Questions list.
- A known gap from the project's deferred-work file is not a new finding; reference it under Related, or in the verdicts table if its status changed.

## 4. Evidence levels
Use exactly one per finding, the highest you actually reached. With "build not proven new" in the header, what you saw running is at most "Likely". Claiming a higher level than you reached is the most expensive mistake a report can make, because it sends an engineer to fix something nobody saw.

| Level | What it means | Required proof |
|---|---|---|
| Seen live | observed in the running game or Editor play mode | screenshot file and/or console excerpt, with the step in the play log |
| Verified by test | a test run demonstrates it (existing or newly written in scratch) | test name, command, output excerpt |
| Verified in code | traced through source; not observed running | file:line chain from trigger to symptom |
| Likely | inferred from partial evidence | what was seen, what is inferred, and what would confirm it |
| Needs device check | cannot be settled in Editor or simulator (performance, multi-touch, platform code, store sandbox, haptics) [S18] | why the Editor cannot settle it, and the device check to run |

If input was code-driven rather than a real tap, say so in Evidence ("Seen live, code-driven input"), because code can press a control a player cannot reach.

## 5. Severity and repro rate
Use the project's vocabulary from the profile. If it has none, use this default, which keeps severity (impact) separate from priority (fix order, which is release-triage's call) [S50]:

| Level | Meaning |
|---|---|
| S1 Blocker | crash, hang, soft-lock, save or progress loss, purchase not granted or double-charged, store-policy violation |
| S2 Critical | a feature is broken or produces a wrong game outcome, no workaround |
| S3 Major | wrong, but a workaround exists |
| S4 Minor | cosmetic, text, polish |

Write reproducibility as attempts: "3/3", "2/10", never "sometimes" [S49]. If you saw it once and could not repeat it, write "1/4 (not reproduced after)" and keep the evidence; intermittent bugs are real.

## 6. Verdicts on earlier audits
When earlier reports exist (profile, "prior audits"), a live pass must settle what they could not. List every earlier finding whose evidence was Likely or Needs device check, and every S1/S2 (or the project's equivalents) that a run can settle:

| Verdict | Meaning |
|---|---|
| Confirmed | reproduced as described |
| Worse | reproduced, and the impact is larger than reported |
| Softened | real, but narrower or milder than reported |
| Not reproduced | tried as described, at the stated state and size, and it did not happen; say how many attempts |
| Fixed | the code or behaviour has changed since the earlier report; cite the commit or file |
| Could not test | give the blocking reason (no driver, needs device, needs account) |

Each row cites a screenshot, test or file:line. Reference earlier IDs; do not re-describe their findings.

## 7. Coverage section
- The coverage matrix as executed: each cell marked done, partial, blocked (reason) or not applicable, with the evidence IDs.
- Every size, mode and state used; suite counts before and after.
- What you did not reach, and the next charter that would reach it. A coverage gap stated plainly is useful; one hidden behind a confident summary is a trap for the next reader.

## 8. Pass verdict
One line in the header:
- **Complete**: the planned matrix was executed to its minimum.
- **Partial**: some cells blocked; name the blocker.
- **Blocked**: the pass could not start (no driver, entry scene fails, tests red on baseline); the report contains the blocker and whatever static findings were possible.
The go/no-go for a release is not this skill's verdict; that belongs to release-triage.

## 9. Evidence bundle: play log, screenshots, manifest
Layout under the session's scratch folder (never the repo):
```
<scratch>/<role>-<date>/
  manifest.md      build, engine, driver, sizes, state, seeds, suite counts (the header table, filled)
  playlog.md       one line per step
  shots/           <role>_<NNN>_<short-name>.png
  logs/            console excerpts, test XML, engine log files
```
Play log line: `NNN | time | screen | action (tool + parameters) | result | shot file | console: clean / <first error line>`. Numbering steps and shots together lets a reader jump from a finding to the exact moment, and the action column is what makes a failure replayable [S48].

Capture discipline:
- Capture after the frame settles (engines.md, sections 2 and 9), at the size recorded in the manifest.
- Capture the "before" as well as the "after" for any state change you report.
- Read the console after every action; an exception with a clean-looking screen is still a finding.
- Record any random seed the game exposes, because randomness you did not pin makes a finding irreproducible [S48].

## 10. Static-trace variant
When nothing can run, the report says so in its title (`-static`) and header ("Pass verdict: Blocked for live play; static trace only"). Findings use the same block, with these differences:
- Evidence is at most "Verified in code"; anything visual is "Needs live check" in the Coverage section, not a finding.
- Replace screenshots with an **expected-screens table**: screen, entry path (file:line of the load call), controls and their handlers, text shown (with source file), and what state it reads.
- Add a "What a live pass must check first" list, ordered by risk, so the next pass starts where this one stopped.

## 11. The final reply
When the report is written, reply to the caller with: the report path; the pass verdict; the top findings (ID, severity, one line, evidence level); verdict counts on earlier audits; coverage gaps; and any profile edits you propose. Keep it short; the report holds the detail.
