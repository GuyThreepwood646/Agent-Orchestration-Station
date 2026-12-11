# HTSM, oracles and session-based testing

What this is: the coverage guidewords (HTSM 6.3: project environment, SFDIPOT product elements, quality criteria, technique families), the FEW HICCUPPS oracles that make an observation a bug, and the SBTM charter/session/debrief wrapper. Game prompts for each guideword are in game-test-types.md section 16.
When to read it: while building the coverage matrix and charters (SKILL.md Plan), and whenever you are unsure whether something you saw is a bug.
Evidence quality: Bach's HTSM 6.3 PDF, Bolton's post and the SBTM paper were not fetchable; the lists come from fetched GitHub mirrors [S2][S3][S7][S11] and search summaries [S1][S5][S9]. Sub-item wording may differ slightly from the originals; the structure is consistent across all copies.

## Contents
1. HTSM in one paragraph
2. Project environment: the recon questions
3. Product elements (SFDIPOT)
4. Quality criteria
5. Technique families
6. Cross-checks for specific product types
7. FEW HICCUPPS oracles
8. Session-based test management: charters, sessions, debriefs
9. Tester stances

---

## 1. HTSM in one paragraph

The Heuristic Test Strategy Model is "a set of guideword heuristics designed to help you think better about test strategy" with four areas: project environment, product elements, quality criteria and test techniques [S1]. The current version is 6.3 (2 December 2024), which the author says emphasises state-based testing and adds material on boundaries [S1]. The guidewords are prompts, not a checklist: each one should make you ask "what could go wrong here?" and produce rows or columns for the matrix. SFDIPOT ("San Francisco Depot") grew from the older SFDPO list with Interfaces and Time added [S4].

## 2. Project environment: the recon questions

HTSM's project-environment factors are Mission, Information, Developer Relations, Test Team, Equipment & Tools, Schedule, Test Items and Deliverables [S2]. Answer them from the project's notes before planning:

| Factor | Question to answer | Where the answer usually is |
|---|---|---|
| Mission | Why this pass? Release candidate, one feature, regression after a fix, pre-release check? | The request; project notes |
| Information | Which specs, docs, help text, UI copy and store copy make claims you can test? | Project docs, specs, style guide |
| Developer relations | Who fixes, and what report shape do they read? | Project notes (report conventions) |
| Test team | Which sibling audits or reviews run alongside? | Prior reports in the project |
| Equipment & tools | How the product is run, which browsers, devices or sizes, test environment, sandbox accounts or payment modes | README, run skill, test config; game projects: the playtest profile and game-playtest-harness |
| Schedule | Time box for the pass; how many sessions fit | The request |
| Test items | Which build or commit; which modes, routes or services are in scope | Routes, screens, modes from recon |
| Deliverables | Report path and ID prefix | Project notes |

## 3. Product elements (SFDIPOT)

Sub-items from the HTSM mirror [S2]; the prompts and examples are this skill's translation.

| Element | HTSM sub-items [S2] | Prompts for any product | Examples (web, service) |
|---|---|---|---|
| **S**tructure | code, hardware, non-executable files, collateral | Modules and files that can be missing or mismatched; config and data files; build size; debug or internal pages leaking into release | Web: an admin page reachable in the production build. Service: a config key set in one environment only. |
| **F**unction | application functions, calculations, time-related, transformations, startup/shutdown, multimedia, error handling, interactions, testability | Every calculation and rule; time-dependent logic; startup and shutdown; error handling; behaviour when a dependency is down | Web: tax computed before or after a discount. Service: a retry on 503 that duplicates a write. |
| **D**ata | input, output, preset, persistent, sequences/combinations, cardinality, big/little, noise, lifecycle | Input and output; saved data; empty, huge and unusual values; combinations; creation, migration and deletion | Web: names with apostrophes, unicode, very long text. Service: a schema migration on existing rows. |
| **I**nterfaces | user, system, API/SDK, import/export | Every screen, control and endpoint; keyboard and touch; import and export formats; callbacks | Web: back and forward buttons, share links. Service: status codes and error bodies, webhooks. |
| **P**latform | external hardware, external software, internal components | Browsers, devices, OS versions, third-party services, runtime and database versions | Web: browsers, viewports, zoom, OS fonts. Service: runtime version, cloud region. |
| **O**perations | users, environment, common use, disfavored use, extreme use | First use versus regular use; offline; low storage; wrong use; very long sessions; extreme load | Web: a slow network, a double-clicked submit, a tab left open for a day. Service: traffic bursts, a client sending the same request twice. |
| **T**ime | input/output timing, fast/slow, changing rates, concurrency | Input during transitions; timers and expiry at the same moment as an action; latency; two users acting at once | Web: two tabs editing one record; a session timing out during a form fill. Service: two requests racing on one row; clock skew between servers. |

## 4. Quality criteria

HTSM 6.3 criteria as restated by a fetched secondary source [S3]; prompts are this skill's.

| Criterion | Sub-criteria [S3] | Prompts for any product | Examples |
|---|---|---|---|
| Capability | Sufficiency, Correctness | Every requirement implemented; every displayed number equals the applied number | A displayed total equals the charged amount. |
| Reliability | Robustness, Error Handling, Data Integrity, Safety | Crashes, hangs, dead ends, data loss, recovery after interruption | A failed upload leaves a half-written record. |
| Usability | Learnability, Operability, Accessibility | Users can learn and operate every feature; keyboard and assistive-technology access (web-test-types.md sections 2–3) | A form that cannot be completed by keyboard alone. |
| Charisma | Aesthetics, Uniqueness, Entrancement, Image | Note and hand off to design or UX reviewers | Inconsistent brand colours across pages. |
| Security | Authentication, Authorization, Privacy, Security Holes | Other users' data visible; client-trusted values; account switching; privacy disclosures | A price sent from the browser and accepted by the server. |
| Scalability | Load Handling, Resource Efficiency | Maximum sizes, long sessions, memory growth | A list page that slows past 5,000 rows. |
| Compatibility | Application, OS, Hardware, Backward, Product Footprint | Old data on new versions; OS and browser versions; install size | Old saved data opened by the new version. |
| Performance | Response Time, Throughput, Efficiency | Load times, responsiveness, input latency, resource use | A page that takes 8 seconds to become usable on a mid-range phone. |
| Installability | System Requirements, Configuration, Uninstallation, Upgrades/Patches, Administration | Fresh install, update over an old install, uninstall | An upgrade that loses settings. |
| Development | Supportability, Testability, Maintainability, Portability, Localizability | Can a bug be reproduced (seeds, logs, fixtures)? Are strings externalised? | Hard-coded English text in an error message. |

## 5. Technique families

HTSM names nine general techniques [S2]:

| Technique | HTSM gloss [S2] | Best use (any product) | Example |
|---|---|---|---|
| Function testing | test what it can do | Each control and rule once, correct result | Each button on the settings page once |
| Domain testing | "analyze and test data boundaries and combinations" | Limits, empty and full values, combinations | A quantity field at 0, 1 and the maximum |
| Stress testing | overwhelm the product | Bursts, large inputs, long runs, low resources | 500 concurrent uploads |
| Flow testing | "connected sequences without system resets" | A whole task without restarting; switching modes without reload | Sign up, verify, buy, log out, log in again |
| Scenario testing | realistic stories | Realistic use from a user's point of view | A returning customer with an old cart redeems a code offline |
| Claims testing | verify every claim | Help text, UI copy, store or marketing copy, release notes | The help page's stated refund period |
| User testing | involve users | Hand off feel questions; use for confusing first-use paths | Users cannot find the export button |
| Risk testing | imagine a problem, then hunt it | Data loss, duplicates, security exposure | Retry after a timeout creates a second order |
| Automatic checking | "employ tools for scaled validation and observation" | Scripted checks for scale | API vectors, round-trip tests, pairwise combinations (SKILL.md Plan) |

Because 6.3 emphasises state-based testing [S1], add an explicit state-transition pass for every state machine the product has (auth, checkout, forms, connection, workflow steps). Method: SKILL.md Plan step 3.

## 6. Cross-checks for specific product types

Product-type syllabi and checklists are cross-checks on the matrix columns. Game projects: game-test-types.md section 16 (ISTQB CT-GaMe chapters). Web projects: web-test-types.md. If a chapter of the relevant syllabus has no column or charter, the plan has a hole.

## 7. FEW HICCUPPS oracles

An oracle is "the mechanism by which you recognise a problem" [S7]. Bach created HICCUPPS; Bolton added FEW in July 2012 [S5]. Oracles are "particularly useful when a specification is missing or contains inadequate information", and all oracles are heuristics [S6], so use more than one: any single oracle is biased [S7]. Agent-QA frameworks already require every filed bug to cite the oracle that makes the behaviour a failure rather than a surprise [S8]; this skill does the same.

| Letter | Oracle [S5][S7] | Ask | Example (web or service) |
|---|---|---|---|
| F | Familiarity | Is this a known bug pattern? | A double charge after a double-clicked confirm button |
| E | Explainability | Can I explain this behaviour to a user? | A total changes with no visible reason |
| W | World | Is it consistent with the real world and domain knowledge? | A delivery date earlier than the order date |
| H | History | Is it consistent with earlier builds? | Worked last build; prior report marked fixed |
| I | Image | Does it hurt the brand or cultural appropriateness? | Placeholder or offensive generated text on a public page |
| C | Comparable products | How do comparable products behave? | Every other cart keeps items after a page reload |
| C | Claims | Does it match docs, help text, UI copy, specs? | Help page says 10 percent; price is 12 percent |
| U | User expectations | Would a reasonable user expect this? | The back button logs the user out with no prompt |
| P | Product | Is it consistent with itself? | One page rounds down, another rounds up |
| P | Purpose | Does it serve the product's goals? | A sign-up form that cannot be submitted on phones |
| S | Statutes | Does it break a law or platform rule? | Marketing email sent after unsubscribe |
| S | Standards | Does it break a published standard? | Form fields with no label (WCAG 4.1.2 [S69]) |

Rule: a finding with no oracle is not a bug yet. Log it as a Question (KIIQ below) and keep going.

## 8. Session-based test management: charters, sessions, debriefs

SBTM was developed in 2000 by Jonathan and James Bach to combine accountability with exploratory testing; its four elements are Charter, Time Box, Reviewable Result and Debriefing [S9][S10]. Exploratory testing is "simultaneous learning, test design, and test execution" [S14].

**Charter.** A one- to three-sentence mission that says what to test and what to look for without prescribing steps [S9]. Template, from Hendrickson's *Explore It!*: "Explore <target> with <resources> to discover <information>" [S12]. Examples:
- Explore checkout with an expired session at each step to discover lost input or double charges.
- Explore import with files at, just under and just over the size limit to discover data loss or silent truncation.
- Explore the API's retry behaviour under timeouts to discover duplicated writes.

Game charters: game-test-types.md section 16.

**Time box.** Sources disagree: 60–90 minutes [S9] versus 45–60 minutes recommended [S11]. For an agent, a time box is better expressed as a budget of actions or tool calls; pick one and record it on the session sheet so sessions are comparable.

**Prep (TORCH)** [S11]: Time, Oracles, Risks, Consider (who/what/when/where/why/how questions), Heuristics. Write these at the top of the session notes.

**Session sheet.** Charter; start/end; build; area covered; notes; bugs; issues; the Task Breakdown split of time spent on Test / Bug investigation / Setup [S12]. A high setup share is itself a finding about testability.

**Finding buckets (KIIQ)** [S11]: Kudos (things that work well), Ideas, Issues, Questions. Only Issues with an oracle become bugs.

**Debrief (PROOF)** [S11]: Past (what happened), Results (what was achieved), Obstacles (what got in the way), Outlook (what remains), Feelings. Known failure modes [S13]: a one-line Past hides coverage gaps; a missing Outlook leaves the next session with no continuity. Always end with a recommended next charter, because it is the chain between sessions [S13].

**Convert step.** After the debrief: file bugs, promote interesting reproduced paths to automated regression, update the risk list [S68].

## 9. Tester stances

Run each important surface under three stances [S20]:
- **User:** the intended path, reading every string and number.
- **Adversary:** wrong inputs, wrong order, too fast, too many, at the worst moment.
- **Power user:** skip steps, repeat an action that should happen once, use the product in ways the designers did not intend.
