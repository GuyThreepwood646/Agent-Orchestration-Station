# Working on your own: facts, gate, records, hand-off, deliverable

Read this when no orchestrator runs the gate, keeps the records or commits for you. Under AOS or a similar
coordinator, its brief wins wherever this file differs.

## 1. Project facts to collect

| Fact you need | Profile section | Fallback if missing |
|---|---|---|
| Stack, version, how to run or build | Engine and launch | manifest and settings files; README |
| Test suites, commands, baseline counts | Tests and gates: suites | CLAUDE.md/AGENTS.md; CI config; run and record |
| The merge gate and what "done" requires | Tests and gates: gate | CLAUDE.md/AGENTS.md; the gate script it names |
| Commands that must not be run (generators that write assets or data) | Tests and gates: do-not-run | ask before running anything that writes outside the change |
| Story files, epics, PRD, UX docs | Source of truth: product docs | planning folder; issue tracker |
| Story template and record shape | Source of truth (product docs) | copy the headings of the latest completed story |
| Architecture doc and layer rules | Source of truth: architecture doc | README; module or package definitions |
| Voice/tone doc for user-facing text | Source of truth: story bible or voice doc | ask the copy owner |
| Known gaps / deferred work | Source of truth: known gaps | a deferred-work or TODO rollup file |
| Status tracker and allowed transitions | Source of truth | sprint/status file; tracker; CLAUDE.md |
| Test accounts, fake payment store, what must never be touched | Engine and launch: accounts, money | ask; never guess on money or production data |
| Forbidden paths, commit rules | (not in schema yet) | CLAUDE.md/AGENTS.md; `.gitignore`; `git log` |

## 2. Run the project's gate
Run exactly the commands the profile or CLAUDE.md names, in full, not a filtered subset. Report pass/fail counts per suite and compare them to the baseline counts. If something unrelated was already red, prove it (run it on the base commit) and report it separately rather than fixing it inside the story. If a rule change moves a seeded simulation's band, stop and hand the question to the owner of the numbers (game-client.md section 2) instead of widening the band.

## 3. Update the project's records
Use the project's shape: copy the section headings from the latest completed story (review-checklist.md section 6). Tick the tasks you finished, fill the implementer record (commands run, completion notes per AC with the test that proves it, full file list), set the status no further than the project allows an implementer to set it, update the status tracker to match, and add each deferred item to the known-gaps file under a heading naming this story and today's date.

## 4. Hand to code review
Write the handoff note (review-checklist.md section 7), commit in the project's convention, and request review. Do not approve your own change. When the review comes back, answer each comment in code where possible, because explanations left only in the review tool do not help the next reader [S45].

## 5. Quality bar
A weak completion note:
> Implemented daily reward. Added tests. All tests pass. Status: done.

It names no AC, no test, no counts; "done" was set by the implementer; the wiring and the network-drop case are unmentioned, so a reviewer has to rediscover all of it.

A good completion note (same illustrative story):
> AC1 (grant once per UTC day): `RewardPolicy_SecondClaimSameDay_Denied` failed first (Granted, expected Denied), now passes; backend `claimDaily_twice_creditsOnce` passes on the emulator. AC2 (offline claim shows retry): `ClaimRewardUseCase_TransportThrows_ReturnsRetryable` failed first. F2: rules test proves an owner cannot write their balance. Wiring: claim button bound in the reward view; `RewardPanel_ClaimButton_IsWired` passes. Gate: unit 418/418 (baseline 412 + 6 new), component 97/97, rules 22/22. Not done: a check on a real device of the midnight rollover in the user's time zone, recorded in the known-gaps file under this story. Drift noticed, not fixed: the reward view resolves the clock through a static locator. Status set to review.

## 6. Deliverable format
1. The code change, with tests in the same change.
2. The AC trace matrix, every row with a final status (done, deferred with where it is recorded, or not applicable with why).
3. The updated story record, status tracker and known-gaps entries, in the project's own format.
4. The handoff note (review-checklist.md section 7) and a commit message in the project's convention.
5. A short reply to the user: what was done per AC, gate counts, anything deferred or blocked and who needs to act.
