# Fix-plan template: ledger, go/no-go, merged findings, order, accepted risks
What this is: the exact shape of the two artifacts this skill produces, the merge ledger (plan-first, every input finding accounted for) and the fix plan (go/no-go view, merged findings with owner, order, dependency and verification, accepted risks, release-notes draft).
When to read it: before you write the ledger (workflow step 2) and again when you write the plan (step 8).
Evidence quality: no public game-studio fix-plan template was found. The structure is synthesised from operational-readiness practice (owner and status per item [S37]; written decision with rollback trigger [S36]; prerequisite gating and recorded evidence [S15]), Android's criterion-plus-test format [S5], Apple's need for repro steps in expedited review [S9], and game known-shippable practice [S21]. Section names are this skill's conventions; the project's own report conventions (profile) win where they differ.

## Contents
1. File naming and where it goes
2. The merge ledger (plan-first artifact)
3. The fix plan document
4. Writing a verification step
5. Owners and dependencies
6. Hand-off into the project's tracker and files

## 1. File naming and where it goes

- Folder and naming from the profile's Report conventions (for example a `<role>-audit-<date>.md` pattern becomes `release-triage-<date>.md`). If the profile is silent, put both files next to the input reports and say so.
- ID prefix from the profile; if none is set, use `TRI-` and check that no existing report uses it.
- The ledger is a CSV (from `merge_findings.py`, then edited) or a markdown table in an appendix of the plan. Keep the CSV if there are more than about 60 input findings; tables that long are unreadable in markdown.

## 2. The merge ledger (plan-first artifact)

Write this before deciding any bucket. One row per **input** finding, never fewer; its purpose is that no finding disappears between the audits and the plan, and that every merge is traceable.

| Column | Content |
|---|---|
| row, source, id, title | From the script |
| severity_raw, severity_norm, severity_basis | From the script, corrected by hand where the legend says otherwise; note "triage override: S2, because ..." |
| evidence → C | The report's evidence label and your confidence value (triage-models.md section 2) |
| effort | From the report, or "(triage est.)" |
| surface | Screen, mode, system or store surface; sort by this to catch rewordings the script missed |
| signature | failure point + symptom class + trigger + platform (triage-models.md section 7) |
| disposition | One of: `merged → TRI-nn` (same defect), `variant of TRI-nn`, `child of TRI-nn` (same cause, other symptom), `standalone → TRI-nn`, `idea → appendix`, `already fixed (evidence)`, `not reproducible (evidence)`, `out of scope (source)`, `disputed → open question` |
| note | One line of reasoning for any merge, override or rejection |

Minimum size: rows = total findings across the input reports (the script's `--summary` count), plus any prior-audit findings still open that the inputs reference by ID. A ledger with an empty disposition cell is not finished.

Also before bucketing, list the **inputs** in the header: each report or crash export, its date, its lens (QA, fun, art, narrative, UX, balance, crash reporter, store review), its finding count, and its severity legend quoted in one line.

## 3. The fix plan document

```markdown
# Release triage: <game> <version/build> — <date>

Decision owner: <name/role>   Prepared by: release-triage (agent)   Target: <store(s), track, date>
Inputs merged: <n> findings from <k> sources → <m> items (<d> duplicates merged, <v> variants, <i> ideas set aside)
| Source | Date | Lens | Findings | Severity legend (quoted) |
|---|---|---|---|---|

## 1. Go / No-Go
**Recommendation: Go | No-Go | Go with dated conditions** — one sentence on why.
Conditions (if any): <condition> — owner — due date — evidence that will show it is met.
Pause / rollback trigger (agreed before release): <the number or symptom that means pause or halt, not debate>.
Rollout: <phased release / staged rollout plan and who watches the first 72 hours>.

| Gate | Status | Evidence | Blocking items | Owner |
|---|---|---|---|---|
| G-01 Stability | Fail | TRI-01, TRI-04 | TRI-01 | ... |
(all gates from launch-checklists.md section 1; n.a. with a reason)

## 2. Summary counts
| Bucket | Items | Eng | Design | Art | Audio | Copy | Ops/Store |
|---|---|---|---|---|---|---|---|

## 3. Ship-blockers (ordered)
### TRI-01 <player-language title>
- **Reported by:** QA-12 (P0), FUN-03 (Critical) · **Severity:** S1 (from QA-12's legend: data loss) · **Reach:** R3 (<why>) · **Confidence:** 1.0 · **Effort:** M · **Rank:** 8.0
- **Gate:** G-01 · **Owner:** <discipline> / <name or "unassigned">
- **Depends on:** TRI-00 (<why>) · **Unblocks:** TRI-07
- **Problem:** <what the player experiences, one or two sentences>
- **Repro:** <steps from the source reports, merged>
- **Cause:** <file:line or system, from the reports>
- **Fix:** <the chosen fix; if sources disagree, both options and who decides>
- **Containment (if the fix slips):** <flag off, hide entry point, default change>
- **Verify:** <T-TRI-01: device/build, steps, expected result, who checks; automated test name if any>
- **Variants / children:** <IDs and the extra check each needs>

## 4. Day-one (ordered)   ## 5. Hotfix-1 (ordered)   ## 6. Backlog (table only)
(same item shape for Day-one and Hotfix-1; Backlog as a one-line table: ID, title, S, R, owner, reason deferred)

## 7. Fix sequence
Numbered list across buckets, topologically sorted by dependency, ship-blockers first, parallel lanes by owner:
1. TRI-00 (Eng) → 2. TRI-01 (Eng) ‖ TRI-05 (Art) → 3. ...
Call out files touched by more than one item so owners coordinate.

## 8. Accepted risks and known-shippable
| ID | Sources | S/R/C | Why not fixed | Accepted by, date | Moves to | Re-open trigger | In known-issues note? |
|---|---|---|---|---|---|---|---|
(Day-one items shipped without a fix appear here too.)

## 9. Release-notes draft (player language, keyed by ID)
- Fixed: <what the player noticed>. (TRI-03)
Known issues: <from section 8 rows marked yes>

## 10. Open questions and unverified items
- <item> — what would settle it — who — by when

## 11. Set aside (ideas and out-of-scope)
| Source ID | Idea | Suggested owner |

## Appendix: merge ledger
(the full ledger, or a link to the CSV)
```

## 4. Writing a verification step

Model each step on Android's criterion-plus-test pairs (`Stability_ANR` / `T-Stability_ANR`) [S5]: give it an ID (`T-TRI-nn`), and write it so someone who is not an engineer (the art or design owner) can run it.

- **Where**: device or simulator, OS, build number or track, account state (fresh install, returning player, purchase history). Take these from the profile's Engine and launch and Rigging and state sections.
- **Steps**: numbered taps or inputs, the same ones the repro used.
- **Expected**: one observable result, a number where there is one.
- **Automated guard**: the test that now fails if it regresses, named in the project's test framework and suite (profile: Tests and gates). If the project requires a fail-first regression test, say so.
- **Who checks**: a different person or agent from the one who fixed it when the item is a ship-blocker.

Weak: "Verify the save works." Good: "T-TRI-01: Phone build from the release track, fresh install. Start a run, reach step 3, background the app, then kill it from the OS task switcher. Reopen. Expected: the hub shows Continue; the run resumes at step 3 with the same health and inventory. Guard: the save round-trip test in the application test suite. Checked by: qa-engineer."

## 5. Owners and dependencies

- **Discipline owner** for every item: Eng, Design, Art, Audio, Copy, Ops/Store, Legal. When the finding came from a lens (art, narrative, fun), the fix owner is not automatically that lens: a copy fix in code needs Eng to land it, so name both ("Copy writes, Eng lands").
- **Named owner** only from the project's own records (profile, tracker, the user). Otherwise write "unassigned" and put the item in Open questions; never invent a person.
- **Dependencies**: an item depends on another when its fix needs the other's change first (a "Continue" button needs the saved state), when both edit the same code and the order avoids rework, or when verification needs another fix to reach the screen. Prerequisite-gated sequencing [S15] means the plan should not let a dependent item be checked off first.
- **Containment first**: when a ship-blocker's real fix is L, sequence a small containment step (feature flag off, entry point hidden) before it so the release is not held by one large item.

## 6. Hand-off into the project's tracker and files

The fix plan is the decision record; the work usually lives elsewhere. Follow the project's conventions (profile; the repository's contributor or agent instructions):

- **Tickets or stories**: draft one per ship-blocker and Day-one item in the project's story or ticket template (read an existing one and copy its sections). File them only if the user asks, because creating work items is a scope decision.
- **Known-gaps or deferred-work file**: add KS and deferred rows in that file's own section format, citing the triage IDs.
- **Status files**: do not mark stories or tickets done from a triage pass. A green gate is not done if the project says otherwise (for example, UI work that also needs a scene or asset wired in an editor).
- **Scope**: if the project names planning documents as the source of scope, the plan cites them for every item and moves anything they do not cover to section 11.
