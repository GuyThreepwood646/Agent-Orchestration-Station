# Sources

What this is: every source behind a number, version, threshold, list or quote in this skill, numbered [S1]–[S68] as cited in SKILL.md and the references.
When to read it: when you need to check or quote a claim, or decide how much weight it bears.
Evidence quality: labels are **Fetched** (origin page retrieved directly on 2026-09-30), **Fetched (official source on GitHub)** (the vendor's own docs repository), **Fetched (mirror)** (a third-party copy or restatement on GitHub; wording may differ from the original), **Via search** (origin blocked; only a search-engine summary was seen). Nothing here is labelled Unverified; unverifiable items were either left out or phrased as "commonly described" in the text.

## Test strategy, oracles, sessions

| # | Source | URL | Supports | Date | Label |
|---|---|---|---|---|---|
| S1 | Satisfice, Heuristic Test Strategy Model download page | https://www.satisfice.com/download/heuristic-test-strategy-model | HTSM v6.3 (2 Dec 2024); four areas; 6.3 emphasises state-based testing and boundaries | 2024-12-02 | Via search |
| S2 | Chris Kenst, HTSM copy (testing-guides) | https://github.com/ckenst/testing-guides/blob/master/htsm.md | SFDIPOT sub-items; nine techniques; project-environment factors; domain and flow testing glosses | older HTSM text | Fetched (mirror) |
| S3 | agentic-qe, HTSM categories | https://github.com/proffesor-for-testing/agentic-qe/blob/main/.claude/helpers/v3/quality-criteria/htsm-categories.md | HTSM 6.3 quality criteria and sub-criteria (secondary restatement) | n.d. | Fetched (mirror) |
| S4 | Sharon O'Boyle, SFDIPOT | https://www.sharonob.com/blog/sfdipot | "San Francisco Depot"; SFDPO to SFDIPOT history | n.d. | Via search |
| S5 | Michael Bolton, "FEW HICCUPPS" | https://developsense.com/blog/2012/07/few-hiccupps | Oracle list; Bach's HICCUPPS extended with FEW in July 2012 | 2012-07 | Via search |
| S6 | Ministry of Testing, "Mind the Gap" | https://www.ministryoftesting.com/articles/ce0dc29c | Oracles useful when specs are missing; all oracles are heuristics | n.d. | Via search |
| S7 | dialex/start-testing, oracles | https://github.com/dialex/start-testing/blob/master/docs/toolbox/oracles.md | Working definitions of each oracle; "the mechanism by which you recognise a problem"; use several | n.d. | Fetched (mirror) |
| S8 | n8fury/ag-qrew-qwen README | https://github.com/n8fury/ag-qrew-qwen | Agent QA requiring every bug to cite its oracle | n.d. | Fetched (mirror) |
| S9 | Wikipedia, Session-based testing | https://en.wikipedia.org/wiki/Session-based_testing | SBTM 2000, Jonathan and James Bach; four elements; charter 1–3 sentences; 60–90 minute sessions | n.d. | Via search |
| S10 | Tricentis, session-based testing | https://www.tricentis.com/blog/exploratory-testing-techniques-session-based-testing | Same SBTM facts as S9 | n.d. | Via search |
| S11 | dialex/start-testing, exploratory tester | https://github.com/dialex/start-testing/blob/master/docs/roles/exploratory-tester.md | 45–60 minute sessions; PROOF debrief; TORCH prep; KIIQ buckets | n.d. | Fetched (mirror) |
| S12 | cheezy/stride-codex-exploratory-testing README | https://github.com/cheezy/stride-codex-exploratory-testing | Charter template from Hendrickson's *Explore It!*; Test/Bug/Setup task breakdown | n.d. | Fetched (mirror) |
| S13 | testland/qa, debrief reference | https://github.com/testland/qa/blob/main/plugins/qa-manual-testing/skills/exploratory-testing/references/debrief.md | Debrief failure modes; next charter as the chain between sessions | n.d. | Fetched (mirror) |
| S14 | TechWell, session-based testing | https://www.techwell.com/techwell-insights/2013/02/use-session-based-testing-structure-exploratory-testing | Exploratory testing as "simultaneous learning, test design, and test execution" | 2013-02 | Via search |
| S15 | ISTQB, Certified Tester Game Testing (CT-GaMe) | https://istqb.org/certifications/certified-tester-game-testing-ct-game/ (syllabus PDF: https://istqb.org/wp-content/uploads/2024/11/ISTQB_CT_GaMe_Syllabus_v1.0.1_LtrKuyi.pdf) | Syllabus v1.0.1; seven chapters | 2024 (upload path) | Via search |
| S16 | Qiita summary of CT-GaMe v1.0.1 (corpus copy) | https://github.com/kenimo49/excess-vocabulary-ja/blob/main/data/human_corpus/qiita/test-strategy/4a1372e1a445a6f6fd17.md | Game risks; core vs meta mechanics; chapter defect classes; exhaustive combinations impossible | n.d. | Fetched (mirror) |
| S68 | SwapnilPopat, exploratory-testing-charter skill | https://github.com/SwapnilPopat/ai-assistant-skills/blob/main/skills/qa-engineer/functional-testing/exploratory-testing-charter/SKILL.md | Convert step: file bugs, promote paths to automated regression | n.d. | Fetched (mirror) |

## Game test types and practice

| # | Source | URL | Supports | Date | Label |
|---|---|---|---|---|---|
| S17 | QAwerk, desktop game testing checklist | https://qawerk.com/blog/desktop-game-testing-checklist/ | Soft-lock with no way out = S1 blocker; save integrity on unexpected exit; multiple save files | n.d. | Via search |
| S18 | Testers HUB, mobile game testing and pre-launch checklist | https://testers-hub.com/mobile-game-testing-services/ ; https://testers-hub.com/game-testing-services-pre-launch-checklist/ | Mobile interruption list; "returns to the correct game state"; soft-lock on hardware configurations; freezes after extended play | n.d. | Via search |
| S19 | AndrewAltimit/Documentation, game testing and QA | https://github.com/AndrewAltimit/Documentation/blob/main/github-pages/docs/gamedev/testing-qa.md | Functional categories; soak 24–72 h; bug fields and title example; repro rate; priority matrix; lifecycle; cert-blocker lane; in-game reporters | n.d. | Fetched (mirror) |
| S20 | wizzed/the-agents, exploratory game tester | https://github.com/wizzed/the-agents/blob/main/.claude/agents/game-qa/exploratory-game-tester.md | Player / adversary / speedrunner stances; interrupted-flow cases | n.d. | Fetched (mirror) |
| S21 | wizzed/the-agents, game QA strategist | https://github.com/wizzed/the-agents/blob/main/.claude/agents/game-qa/game-qa-strategist.md | Report build ID, platform, save or seed, exact steps | n.d. | Fetched (mirror) |
| S22 | Donchitos/Claude-Code-Game-Studios, release-checklist skill | https://github.com/Donchitos/Claude-Code-Game-Studios/blob/main/.claude/skills/release-checklist/SKILL.md | Console save-data rules (corruption, full storage, user switching); suspend/resume; edge cases | n.d. | Fetched (mirror) |
| S23 | Donchitos/Claude-Code-Game-Studios, release-manager agent | https://github.com/Donchitos/Claude-Code-Game-Studios/blob/main/CCGS%20Skill%20Testing%20Framework/agents/operations/release-manager.md | Console release checklist items; track pass / fail / N/A | n.d. | Fetched (mirror) |
| S48 | Microsoft PICT | https://github.com/microsoft/pict | Pairwise generation; model file format; constraints doc | n.d. | Fetched |
| S49 | Unity multiplayer docs, testing with artificial conditions | https://raw.githubusercontent.com/Unity-Technologies/com.unity.multiplayer.docs/main/docs/tutorials/testing/testing_with_artificial_conditions.md | Desktop 100–150 ms / 5–10% loss; mobile 200–300 ms; test at 100/200/500/1000 ms; jitter and loss rationale; OS tools | n.d. | Fetched (official source on GitHub) |
| S50 | Unity multiplayer docs, Network Simulator | https://raw.githubusercontent.com/Unity-Technologies/com.unity.multiplayer.docs/main/tools/network-simulator.md | Package/version requirements; parameters; preset table | n.d. | Fetched (official source on GitHub) |
| S51 | Unity Discussions, latency/jitter/loss values | https://discussions.unity.com/t/what-are-the-proper-values-for-latency-jittering-and-packet-loss-simulation/930816 | 50 ms / 10 ms jitter desktop baseline, doubled for mobile (conflicts with S49) | n.d. | Via search |
| S52 | Game Accessibility Guidelines | https://gameaccessibilityguidelines.com/why-and-how/ | Basic/Intermediate/Advanced tiers; categories | n.d. | Via search |
| S53 | wescopeland evidence.md (GAG quotes); nderecash/dik-dik README | https://github.com/wescopeland/thermo-nuclear-game-design-review/blob/main/references/evidence.md ; https://github.com/nderecash/dik-dik | Verbatim Basic-tier GAG items | n.d. | Fetched (mirror) |
| S54 | Xbox Accessibility Guidelines (MicrosoftDocs copies) | https://github.com/edigonzales-microsoft/mintlify-docs/blob/main/sources/gaming/accessibility/guidelines.md ; https://raw.githubusercontent.com/MicrosoftDocs/learn/main/learn-pr/cela-accessibility/games-and-platforms1/includes/05-xbox-accessibility-guidelines.md | XAG v3.2 (8 June 2023); 23 guidelines 101–123; checklist for test teams, not legal compliance | 2023-06-08 | Fetched (mirror) |
| S55 | Microsoft, XAG version history | https://learn.microsoft.com/en-us/gaming/accessibility/xag-version-history | XAG 3.0 released 9 May 2022 | 2022-05-09 | Via search |

## Platforms and stores

| # | Source | URL | Supports | Date | Label |
|---|---|---|---|---|---|
| S24 | Apple, App Store Review Guidelines | https://developer.apple.com/app-store/review/guidelines/ | Sections 1.2, 1.3, 2.1, 2.3.2, 2.3.6, 2.3.8, 2.4.2, 2.4.3, 2.5.x, 3.1.1, 3.1.2(a), 3.1.3(b), 3.2.2(x), 4.x, 5.1.x, 5.3 | page undated; fetched 2026-09-30 | Fetched |
| S25 | Apple, App Review | https://developer.apple.com/distribute/app-review/ | Over 40% of unresolved issues are 2.1; 90% reviewed in under 24 h; support/privacy links; purpose strings; expedited review | fetched 2026-09-30 | Fetched |
| S26 | Apple, Offering account deletion in your app | https://developer.apple.com/support/offering-account-deletion-in-your-app/ | Effective 30 June 2022; deletion requirements | fetched 2026-09-30 | Fetched |
| S27 | Apple, App privacy details | https://developer.apple.com/app-store/app-privacy-details/ | Data disclosure incl. third-party SDKs; tracking definition | fetched 2026-09-30 | Fetched |
| S28 | Apple, Set an app age rating | https://developer.apple.com/help/app-store-connect/manage-app-information/set-an-app-age-rating | Tiers 4+/9+/13+/16+/18+; loot box, gambling, simulated gambling, contests questions | fetched 2026-09-30 | Fetched |
| S29 | Apple, Testing in-app purchases with sandbox | https://developer.apple.com/documentation/storekit/testing-in-app-purchases-with-sandbox | Sandbox features | fetched 2026-09-30 | Fetched |
| S30 | Apple, Setting up StoreKit Testing in Xcode | https://developer.apple.com/documentation/xcode/setting-up-storekit-testing-in-xcode | Local StoreKit configuration testing | fetched 2026-09-30 | Fetched |
| S31 | Apple, App Store Server API | https://developer.apple.com/documentation/appstoreserverapi | JWS transactions; verifyReceipt deprecated | fetched 2026-09-30 | Fetched |
| S32 | Apple Developer Forums, verifyReceipt deprecation | https://developer.apple.com/forums/thread/731550 | verifyReceipt works until an unannounced end-of-life date; validate JWS on the server | n.d. | Via search |
| S33 | Android Developers, Test your Google Play Billing integration | https://developer.android.com/google/play/billing/test | Test instruments; 3/5 minute acknowledgement; renewal acceleration; Billing Lab; non-license-tester accounts; manual scenarios | fetched 2026-09-30 | Fetched |
| S34 | Google Play Developer Programme Policy (loot boxes); Fenwick summary | https://support.google.com/googleplay/android-developer/answer/17105854 ; https://www.fenwick.com/insights/publications/google-play-now-requires-disclosure-of-loot-box-odds | Odds disclosure "in advance of, and in close and timely proximity to, that purchase" | n.d. | Via search |
| S35 | Android Developers, target API level requirements | https://developer.android.com/google/play/requirements/target-sdk | API 36 from 31 Aug 2026; API 35 for existing apps; extension to 1 Nov 2026 | fetched 2026-09-30 | Fetched |
| S36 | Android Developers, Android vitals overview | https://developer.android.com/topic/performance/vitals | 1.09% crash / 0.47% ANR / 8% per phone model; 28-day window; visibility and listing warning; memory thresholds from Feb 2027 | fetched 2026-09-30 | Fetched |
| S37 | Android Developers, vitals: crashes | https://developer.android.com/google/play/vitals/crash | User-perceived crash rate definition | fetched 2026-09-30 | Fetched |
| S38 | Android Developers, vitals: ANRs; ANR performance page | https://developer.android.com/google/play/vitals/anr ; https://developer.android.com/topic/performance/vitals/anr | Only "Input dispatching timed out" is user-perceived; 5-second input timeout | fetched 2026-09-30 | Fetched |
| S39 | Android Developers, Core app quality | https://developer.android.com/docs/quality-guidelines/core-app-quality | Startup feedback over 2 s; 16 ms frames / 60 fps; Stability_ANR; SSL; permissions; content rating | fetched 2026-09-30 | Fetched |
| S40 | Android Developers, Play games guidelines (Level Up) | https://developer.android.com/games/guidelines | Crash < 1%, ANR < 2%; 55 FPS average, P90 50, P99 30; cloud save; achievements | fetched 2026-09-30 | Fetched |
| S41 | Play Console Help, pre-launch report; Firebase Test Lab | https://support.google.com/googleplay/android-developer/answer/9842757 ; https://support.google.com/googleplay/android-developer/answer/9844487 ; https://firebase.google.com/docs/test-lab/test-lab-play | Automatic reports; categories; Robo; game loop needed for OpenGL games | n.d. | Via search |
| S42 | Android Developers, Play policies | https://developer.android.com/distribute/play-policies | Upcoming policy changes list | fetched 2026-09-30 | Fetched |
| S43 | Android Developers, Data safety section guide | https://developer.android.com/guide/topics/data/collect-share | Developer responsible for accurate declarations incl. SDKs; enforcement on discrepancy | fetched 2026-09-30 | Fetched |
| S44 | Play Console Help, testing requirements for new personal accounts | https://support.google.com/googleplay/android-developer/answer/14151465 | 12 testers, 14 days closed test | n.d. | Via search |
| S45 | Juego Studio, console certification failures | https://www.juegostudio.com/blog/console-certification-failures-outsourced-games | TRC / XR / Lotcheck themes; text rendering across character sets | n.d. | Via search |
| S46 | SandVox; iXie Gaming | https://sandvox.io/console-certification-localization-guide/ ; https://www.ixiegaming.com/blog/console-compliance-testing/ | TRC/XR/Lotcheck terminology; hundreds of line items; no crash/freeze/data loss | n.d. | Via search |
| S47 | SnoopGame, console game testing guide | https://snoopgame.com/blog/console-game-testing-complete-guide/ | TRC controller disconnects, PSN sign-in, activity cards, haptics | n.d. | Via search |

## Bug reports and severity

| # | Source | URL | Supports | Date | Label |
|---|---|---|---|---|---|
| S56 | Marker.io, bug severity vs priority | https://marker.io/blog/bug-severity-vs-priority | Severity = impact, priority = urgency; independent | n.d. | Via search |
| S57 | Bird Eats Bug; BetterQA | https://birdeatsbug.com/blog/bug-severity-vs-priority ; https://betterqa.co/bug-priority-vs-severity-levels/ | Five-level S1–S5 and P1–P5 scales | n.d. | Via search |
| S58 | QATestLab, severity levels | https://blog.qatestlab.com/2015/03/10/software-bugs-severity-levels/ | Standard bug report fields | 2015-03-10 | Via search |
| S59 | kwg/sage-method, playtester handbook | https://github.com/kwg/sage-method/blob/main/workflows/game/production/epic-playtest/docs/playtester-handbook.md | A/B/C severity; repro as X of Y (8/10, 3/10, 1/10); required fields | n.d. | Fetched (mirror) |

## Automation

| # | Source | URL | Supports | Date | Label |
|---|---|---|---|---|---|
| S60 | Unity Test Framework package.json (needle-mirror) | https://raw.githubusercontent.com/needle-mirror/com.unity.test-framework/master/package.json | UTF 1.4.6; Unity 2019.4+ | fetched 2026-09-30 | Fetched (mirror) |
| S61 | UTF docs, Edit Mode vs Play Mode tests (needle-mirror) | https://raw.githubusercontent.com/needle-mirror/com.unity.test-framework/master/Documentation~/edit-mode-vs-play-mode-tests.md | Edit/Play Mode differences; prefer `[Test]` over `[UnityTest]` | fetched 2026-09-30 | Fetched (mirror) |
| S62 | UTF docs, command-line reference (needle-mirror) | https://raw.githubusercontent.com/needle-mirror/com.unity.test-framework/master/Documentation~/reference-command-line.md | CLI flags; no common exit-code definition | fetched 2026-09-30 | Fetched (mirror) |
| S63 | Unity Input System docs: Testing, set-up-test-fixtures, write-tests | https://raw.githubusercontent.com/Unity-Technologies/InputSystem/develop/Packages/com.unity.inputsystem/Documentation~/Testing.md (and sibling pages set-up-test-fixtures.md, write-tests.md) | InputTestFixture; AddDevice; Press/Release/Set/Trigger; no NUnit SetUp in subclasses; assembly references | fetched 2026-09-30 | Fetched (official source on GitHub) |
| S64 | Unity Input System CHANGELOG | https://github.com/Unity-Technologies/InputSystem/blob/develop/Packages/com.unity.inputsystem/CHANGELOG.md | Fixture input in `[UnityTest]` processed on the player loop | fetched 2026-09-30 | Fetched (official source on GitHub) |
| S65 | GameCI docs, test runner | https://raw.githubusercontent.com/game-ci/documentation/main/docs/03-github/03-test-runner.mdx | `unity-test-runner@v4`; testMode values; githubToken check runs | fetched 2026-09-30 | Fetched (official source on GitHub) |
| S66 | testdino-hq/playwright-skill, canvas and WebGL | https://raw.githubusercontent.com/testdino-hq/playwright-skill/main/core/canvas-and-webgl.md | Click by canvas position; readiness waits; maxDiffPixelRatio ~0.01 (2D) / ~0.02 (WebGL) | fetched 2026-09-30 | Fetched (mirror) |
| S67 | Applitools, top Playwright questions | https://applitools.com/blog/top-playwright-questions-answered/ | WebGL is just a canvas to Playwright | n.d. | Via search |

## Web testing

| # | Source | URL | Supports | Date | Label |
|---|---|---|---|---|---|
| S69 | W3C, Web Content Accessibility Guidelines (WCAG) 2.2, W3C Recommendation | https://www.w3.org/TR/WCAG22/ | Success criteria 1.4.3, 1.4.11, 2.1.1, 2.4.7, 2.4.11, 4.1.2, 4.1.3 cited in web-test-types.md | n.d. | Not fetched this session (URL from knowledge; check before quoting) |
| S70 | Playwright, documentation (Best practices, Locators, Assertions, Trace viewer) | https://playwright.dev/docs/best-practices ; https://playwright.dev/docs/locators ; https://playwright.dev/docs/test-assertions | Stable locators, no fixed waits, web-first auto-waiting assertions, traces on failure | n.d. | Not fetched this session (URL from knowledge; check before quoting) |
| S71 | Deque Systems, axe-core (GitHub) | https://github.com/dequelabs/axe-core | Automated accessibility rule engine; a scan finds only part of the issues | n.d. | Not fetched this session (URL from knowledge; check before quoting) |

The 2-second progress threshold, the viewport set and the 1.5 Mbps throttling profile in web-test-types.md are this skill's working defaults, not sourced standards.

## Known gaps
- HTSM 6.3's own text (especially the new state and boundary guidance), Bolton's FEW HICCUPPS post and the SBTM paper could not be fetched; the lists rely on mirrors.
- No primary source exists for a canonical interruption list, a game bug-report standard, or a repro-rate threshold; the skill says so where it uses them.
- Console TRC/XR/Lotcheck are NDA documents; only vendor summaries were available.
- Google Play's account-deletion and pre-launch-report help pages were blocked; the account-deletion web-path requirement is phrased as "commonly described" and should be confirmed.
- No XAG version later than 3.2 could be confirmed.
