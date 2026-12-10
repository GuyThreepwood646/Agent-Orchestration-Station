# Triage models: severity, reach, scoring, buckets, de-duplication, known-shippable
What this is: the scales, the severity×reach matrix, the scoring formulas (RICE, ICE, WSJF, MoSCoW, user pain) and the merge and known-shippable rules the skill uses to turn a pile of findings into ordered buckets.
When to read it: before you normalise severities (step 3 of the workflow) and again when you bucket and order (step 5). The de-duplication section is for step 4.
Evidence quality: the models and formulas are cited Via search ([S16]–[S25]); crash-grouping ideas are Via search from Firebase ([S26]–[S27]); Play's per-user reach definition is Fetched ([S2]). The S/R/C/E scales, weights and bucket matrix below are this skill's house conventions, synthesised from those sources; they are labelled as conventions, not industry numbers. Change them if the profile's Report conventions define a scale.

## Contents
1. Severity is not priority
2. The canonical scales: S, R, C, E
3. Normalising other vocabularies to S1–S4
4. The severity × reach matrix and the buckets
5. Hard constraints that override any score
6. Ordering inside a bucket: the formulas
7. De-duplication and root-cause grouping
8. The known-shippable register
9. Worked example

## 1. Severity is not priority

Severity is the intrinsic damage of a defect and is set by whoever found it; priority is when to fix it and is set by everything around the defect (release date, reach, brand, platform rules) [S16]. They do not move together: a misspelling on the title screen is low severity and high priority because every player sees it [S19]. Unity found that a severity scale which let "no workaround" outrank functional breakage produced bad rankings and moved to a user-pain score [S22].

Consequence for the fix plan: keep each report's raw severity, add the normalised S level, and put priority into a separate bucket column. Never overwrite the auditor's severity; if you disagree, record your level next to theirs with one sentence of why, because the auditor saw the defect and you did not.

## 2. The canonical scales (house conventions)

Game teams most often use a four-level severity scale [S20]; a five-level S1–S5 scale is also common [S17]. This skill uses four levels and folds S5 (trivial) into S4.

| Level | Meaning (what happens to a player) | Typical examples |
|---|---|---|
| **S1** | Cannot continue, loses progress or money, crash, soft-lock, save corruption, security or privacy breach, or a store-policy breach | crash on launch; purchase charged but not granted; stuck with no legal action; account deletion missing |
| **S2** | A core feature or rule is wrong in a way the player will notice and cannot route around cheaply; wrong numbers; a trap that punishes the player | wrong score or damage; progress silently not saved on one path; a control that does nothing on the main path |
| **S3** | A real defect with narrower reach or an easy workaround | a secondary screen misrenders; a setting not remembered |
| **S4** | Polish: cosmetic, copy, small inconsistency | truncated label; inconsistent spacing |
| **IDEA** | Not a defect: an improvement, opportunity, direction or feature idea | "add a daily reward"; "unify the art styles" |

IDEA items do not go on the severity ladder. A fix plan should not add scope: send IDEA items to whoever owns scope (the product docs named in the profile's Source of truth; game-mechanics-designer for design bets) in an appendix, unless one is the only fix for a gate.

**Reach (R), share of players who meet the problem** (house convention; Play measures stability reach as a share of daily active users per device [S2], so prefer "unique players affected" over raw event counts):

| R | Meaning |
|---|---|
| R4 | Every player, or every session (launch, first-time flow, the main loop, a surface every player passes) |
| R3 | Most players (a main mode, a common device class, a common setting) |
| R2 | A segment (one mode, one platform, a paid feature, a late-game surface, a less common setting) |
| R1 | An edge case (a rare sequence, a rare device, a debug path) |
| R? | Unknown: say so and say what would settle it (telemetry, a device check). Treat as R3 for bucketing until settled, because under-estimating reach is the expensive mistake. |

**Confidence (C), how sure the evidence is** (house convention; map each report's evidence vocabulary onto it):

| C | Typical source labels |
|---|---|
| 1.0 | Reproduced on a build; seen in play; crash in a crash reporter with a stack; verified in code with file:line and a clear path to the player |
| 0.8 | Verified in code or asset but the player-visible effect is inferred; reproduced once |
| 0.5 | Likely; one unverified assumption; reported by one auditor with no repro |
| 0.3 | Needs a device check; hearsay; persona inference |

**Effort (E)**: keep the report's S/M/L; if a report gives none, estimate and mark it "(triage est.)". For ranking use S=1, M=3, L=8 (a house convention; the jumps reflect that large items carry more hidden risk). A range such as "S–M" takes the larger end.

## 3. Normalising other vocabularies to S1–S4

Each input report may use its own words, and the same word can mean different things in two reports. Map by the report's own definition, which is usually in a legend near the top ("Severity: **P0** crash / data loss ..."). Quote each legend in the fix plan's header so the mapping is auditable.

Common vocabularies and their usual mapping (check each against its legend):

| Vocabulary | S1 | S2 | S3 | S4 | IDEA |
|---|---|---|---|---|---|
| P0–P3 or P1–P3 (priority words used as severity; a common P scale is P1 urgent, P2 fix before release, P3 if time allows [S18]) | P0 | P1 | P2 | P3 | – |
| S1–S5 [S17] | S1 | S2 | S3 | S4, S5 | – |
| Blocker / Critical / Major / Minor / Trivial (Bugzilla-style, see [U2]) | Blocker, Critical | Major | Normal | Minor, Trivial | Enhancement |
| Experience audits: Critical / Major / Minor / Idea | Critical only if it blocks progress or loses progress; otherwise S2 | Major → S2 or S3 by reach | – | Minor | Idea |
| Visual audits: Major / Moderate / Minor / Direction | – (unless unreadable text on a required control, then S2) | Major | Moderate | Minor | Direction |
| Narrative or compliance audits: Blocker / Major / Minor / Opportunity | Blocker when it breaches a store, legal or rating rule; route it to the gate list | Major | – | Minor | Opportunity |

Rules of thumb, with the reason:
- An experience-lens "Critical" (players will quit here) is about retention, not about a broken product. Map it to S2 unless it also blocks progress or loses data, then let reach and the matrix lift it. Otherwise a fun audit's Critical and a crash outrank each other at random.
- A compliance "Blocker" (trademark, age-rating content, a missing privacy disclosure) may be S4 as a defect and still be a ship-blocker, because the store enforces it. Put it on the gate list (section 5), not up the severity ladder.
- A P scale that starts at P1 (no P0) often uses P1 for "blocks release or affects revenue" [S18]; then P1 maps to S1, not S2. The legend decides, which is why the table above is a starting point, not a rule.
- When a finding lists two severities ("Critical for new players, Major for veterans"), keep the higher one and note the split; reach then settles its bucket.
- When a finding has no severity line, use its section heading ("## P1", "### Major"); `merge_findings.py` does this and records "heading" in `severity_basis`.
- Record the map as JSON and pass it to the script (`--severity-map`), keyed by a substring of each report's filename, so the ledger and the plan agree.

## 4. The severity × reach matrix and the buckets

Severity-by-priority grids are standard practice in 2×2 and 5×5 forms [S19]; games sort bugs into before-release, day-one-patch and post-release buckets [S21]. This skill combines the two: severity × reach gives a default bucket, and MoSCoW supplies the bucket names, because MoSCoW sorts into release buckets without ranking and fits fixed scope where you must cut [S25].

Buckets (MoSCoW word in brackets):
- **Ship-blocker** (Must): fix before submission or release.
- **Day-one** (Should): fix in the first patch; may ship only with a recorded owner decision and a known-issues line.
- **Hotfix-1** (Could): first scheduled update after launch.
- **Backlog** (Won't this release): recorded, not scheduled.
- **Known-shippable** (KS): a deliberate, recorded decision not to fix (section 8).

Default bucket by severity and reach (house convention):

| | R4 every player | R3 most | R2 a segment | R1 edge |
|---|---|---|---|---|
| **S1** | Ship-blocker | Ship-blocker | Ship-blocker | Day-one (Ship-blocker if money, data, privacy or a store rule) |
| **S2** | Ship-blocker | Ship-blocker | Day-one | Hotfix-1 |
| **S3** | Day-one | Hotfix-1 | Hotfix-1 | Backlog |
| **S4** | Hotfix-1 (Day-one if on the store listing, icon, title or first screen) | Backlog | Backlog | Backlog or KS |

Adjustments, each written into the item's rationale:
- Confidence 0.5 or lower on an S1/S2: keep the bucket but add a verification task first ("confirm on device"), because a false ship-blocker costs a release date and a missed one costs the launch.
- Effort L in Ship-blocker: look for a smaller containment fix (hide the entry point, disable the feature by flag, change a default) that drops the item a bucket, and record both options. The Launch-Control and go-live sources both expect a fallback per failure [S15][S36].
- Anything on the first-session path (install, first launch, first match, first purchase) is R4 by definition.

## 5. Hard constraints that override any score

Some findings are ship-blockers regardless of the matrix because a platform enforces them at review or policy level. `launch-checklists.md` has the rule text and dates; the short list:

- A reproducible crash or obvious technical problem on a supported device: Apple rejects "binaries that crash or exhibit obvious technical problems" [S8].
- Placeholder text, empty sites, broken URLs, a login without a demo account or a back end that is off: Guideline 2.1, the single biggest cause of unresolved review issues [S8][S9].
- Account creation without in-app account deletion (Apple 5.1.1 [S8][S10]; Play equivalent see [U3]).
- A privacy disclosure that does not match the SDKs actually shipped (Play Data safety [S7]; Apple App Privacy [S11]).
- A target API below the current Play requirement for a Play submission [S6].
- Paid unlocks outside in-app purchase, or randomised paid items without disclosed odds [S8].
- Any projection that pushes user-perceived crash rate toward 1.09% or ANR rate toward 0.47% overall, or 8% on one phone model [S1].

These items can never be known-shippable, because the store, not the team, decides them. They also carry a time-criticality term (section 6) when a deadline is near.

## 6. Ordering inside a bucket: the formulas

All of these reduce to value ÷ effort; they differ in which value terms they count.

| Model | Formula | Use it when | Source |
|---|---|---|---|
| RICE | (Reach × Impact × Confidence) ÷ Effort | You have reach data or a defensible estimate; ordering many similar items | [S23] |
| ICE | Three factors, a faster RICE without Reach; commonly written Impact × Confidence × Ease | Quick first pass on a short list, or reach is unknowable | [S24], factor names [U9] |
| WSJF | Cost of Delay ÷ Job duration, with Cost of Delay = User-Business Value + Time Criticality + Risk Reduction | Items tied to a date: a store deadline, an event, a review window | [S25] |
| MoSCoW | Buckets only (Must, Should, Could, Won't); no ranking | Deciding what is in the release at all | [S25] |
| User pain | Unity replaced severity-first ranking with a pain score [S22]; the Lost Garden form is commonly attributed as Type × Priority × Likelihood normalised to a threshold [U1] | Arguing for a single fix-or-not threshold | [S22], [U1] |

RICE ignores time sensitivity [S23]; WSJF's strength is exactly that [S25]. So the house formula blends them (convention, not a published model):

```
Pain       = Sw × R × C          Sw: S1=8, S2=4, S3=2, S4=1   R: 1–4   C: 0.3–1.0
Rank       = (Pain + T) ÷ E      E: S=1, M=3, L=8
T (time)   = 0, or +8 when a platform deadline or the release date falls before the next planned update
```

Use Rank only to order items inside one bucket, never to move an item across buckets; buckets come from the matrix and the hard constraints. When two items tie, put first the one that unblocks others (section 7's dependencies), then the one with the higher confidence.

## 7. De-duplication and root-cause grouping

Crash reporters group events by a signature built from stack frames, exception message, error code and platform characteristics [S26]. Two lessons carry over to merging audit findings:

1. **Match on the failure, not the words.** Normalise each finding to a signature: *failure point* (file, scene, system or screen) + *symptom class* (crash, wrong value, lost state, unreachable, unreadable, tone) + *trigger* (what the player did) + *platform*. Same failure point and symptom class = candidate duplicate, however differently the auditors wrote it.
2. **Ignore volatile detail.** Crashlytics stopped opening a new issue on a line-number change [S26]; do the same with line numbers, build numbers and wording.
3. **Keep variants.** When one failure point has different triggers, make one parent item with child variants, the way Crashlytics keeps variants inside an issue because a different stack can mean a different root cause [S27]. Neither fully merge nor fully split.
4. **Flag, then confirm.** Firebase flags "possible duplicate" rather than silently merging [S27], and over-grouping happens too [S28]. `merge_findings.py` flags candidates with a light version of the text-plus-location similarity that duplicate-report research is commonly said to use [U8]; you read both blocks and decide. Record every decision in the ledger.
5. **Count reach per player.** Vitals counts per user per device per day [S2]; when merging two findings about one bug, reach is the wider of the two, never the sum.

Merge rules for a confirmed duplicate:
- One merged item with a new triage ID; list every source ID in "Reported by".
- Severity: the highest normalised S among the sources, with the source that set it named.
- Reach: the widest; confidence: the highest (two independent reports of one defect raise confidence).
- Fix: prefer the fix that addresses the shared cause; if the sources propose conflicting fixes, list both and name the owner who decides.
- Keep each source's repro steps; Apple's expedited review asks for steps to reproduce [S9], so a ship-blocker without one is not ready.

Relationships that are not duplicates, and how to record them:
- **Same cause, different symptoms** (one static field causes lost progress and a missing record): one parent fix, children listed; verification covers each symptom.
- **Same file, unrelated bugs** (two findings touch a busy controller): distinct items; note "touches the same file" as a sequencing hint so two owners do not collide.
- **One finding cites another** ("see QA-12"): often "see also" or "fixed since"; check before merging.
- **Contradictory findings** (one report says a rule is right, another says wrong): do not settle by opinion. Read the cited line yourself if it is cheap, otherwise add a verification task for qa-engineer or game-playtest-harness and list it under Open questions.

## 8. The known-shippable register

"Known shippable" (KS) is established AAA vocabulary for known problems not serious enough to fix before shipping [S41], usually because the fix is too risky or not a good use of resources [S20]. Shipping with a known critical bug is a deliberate, recorded risk decision, and such bugs belong in a prominent known-issues list [S21]. A risk register records each risk's nature, owner and mitigation [S42].

Every KS row carries:
- the triage ID and the source IDs;
- severity, reach and confidence;
- why not fixed (risk of the fix, effort, timing);
- who accepted it and the date (a named human, never the agent);
- where it moves (Day-one, Hotfix-1, Backlog);
- the re-open trigger: a number or event, agreed now, that turns it back into a ship-blocker or a hotfix (for example: reach in vitals above a set share of daily users; any store review that cites it; a player-support volume);
- whether it appears in player-facing known-issues notes.

Never KS: anything in section 5, anything S1 with R3 or R4, anything that charges money wrongly, and anything that loses player data. If the project keeps a deferred-work or known-gaps file (profile, Source of truth), the KS rows go there in the project's own section format as well as in the fix plan, because that file is where the next audit will look.

## 9. Worked example

Three reports mention lost run progress:
- QA report: "BUG-11 Run lost when the OS reclaims a backgrounded app" — P0 in a legend where P0 is "crash / data loss / soft-lock"; evidence: verified in code; effort M.
- Fun report: "FUN-02 Runs cannot be suspended and resumed" — Critical in a legend where Critical is "players will quit here"; effort M.
- UX report: "UX-07 No 'continue' on the hub" — Minor.

Signature: failure point = run state kept only in memory; symptoms = lost progress (BUG-11, FUN-02) and missing entry point (UX-07). Decision: BUG-11 and FUN-02 are one item; UX-07 is a child variant that shares the fix (it needs the saved state to exist). Merged: S1 (from BUG-11's legend: data loss), R3 (every player who backgrounds mid-run on a phone; FUN-02 argues most sessions are short), C 1.0 (two independent reports plus code), E M. Matrix: S1 × R3 = Ship-blocker. Rank = (8 × 3 × 1.0 + 0) ÷ 3 = 8.0. Verification: "On a phone build, start a run, reach step 3, background the app and force the OS to reclaim it, reopen: the hub offers Continue and the run resumes at step 3 with the same resources; plus an automated round-trip test of the saved state."
