# Launch checklists: store gates for the go/no-go view
What this is: the platform rules, thresholds and dates that decide a mobile release (Google Play vitals, target API, Android core-quality IDs, Apple review guidelines, account deletion, privacy and age-rating forms, phased release, TestFlight, Play closed testing), plus the gate list the go/no-go table is built from.
When to read it: at step 6 of the workflow (the go/no-go view), and whenever a finding touches crashes, ANRs, purchases, accounts, privacy, ratings or store metadata.
Evidence quality: every Google Play vitals number, the target-API dates, the core-quality IDs and all Apple rules below were **Fetched** on 2026-09-30 from developer.android.com and developer.apple.com. Play Console Help pages (account deletion, pre-launch report, IARC, staged rollout) were blocked: those items are **Unverified** and marked. Rules and dates change every year: check the fetch date against today, and re-fetch before a real submission.

## Contents
1. The gate list (build the go/no-go table from this)
2. Google Play: Android vitals thresholds
3. Google Play: target API level
4. Android core app quality IDs
5. Google Play: Data safety, closed testing, account deletion, ratings, pre-launch report, staged rollout
6. Apple: review guidelines that decide games
7. Apple: account deletion, App Privacy, age rating
8. Apple: review timing, expedited review, phased release, TestFlight
9. Crash-free benchmarks (vendor, conflicting)
10. Pre-launch proxies when there are no live vitals
11. Go/no-go practice, soft launch and release notes
12. Other platforms

## 1. The gate list

One row per gate in the fix plan's go/no-go table, with status (Pass / Fail / Unknown / n.a.), evidence (a link, a test result, a finding ID) and an owner. Mark n.a. only with a reason (for example "no accounts: G-07 n.a."). Which stores apply comes from the profile (Engine and launch; product docs); ask when unclear.

| Gate | Check | Source |
|---|---|---|
| G-01 Stability | No reproducible crash, soft-lock or obvious technical problem on a supported device; projected Play user-perceived crash rate under 1.09% overall and under 8% on any phone model | [S8] 2.1, [S1] |
| G-02 Responsiveness | Projected user-perceived ANR rate under 0.47% overall and under 8% on any phone model; no main-thread work that can block input for 5 s | [S1], [S3], [S4] |
| G-03 Completeness | No placeholder text or temporary content; every URL works; demo account and back end ready for review if there is a login | [S8] 2.1 |
| G-04 Support and privacy links | Support link with current contact, privacy-policy link in store metadata and inside the app | [S9], [S8] 5.1.1 |
| G-05 Privacy forms | Play Data safety and Apple App Privacy completed and consistent with every SDK shipped (crash reporting, analytics, ads, auth) | [S7], [S11] |
| G-06 Purpose strings / permissions | Every sensitive API has a purpose string (iOS); permissions minimised and requested at runtime (Android) | [S9], [S5] |
| G-07 Account deletion | If accounts can be created: deletion inside the app, deleting data not just deactivating; web path for Play (unverified) | [S8] 5.1.1, [S10], [U3] |
| G-08 Purchases | Unlocks and currency through in-app purchase; purchase, grant, restore and failure paths correct; paid items disclosed on the listing; odds disclosed for randomised paid items | [S8] 3.1.1, 2.3.2 |
| G-09 Age rating | Apple questionnaire answered (loot boxes, gambling, simulated gambling, contests); Play content rating set | [S12], [S5] Play_Content_Rating, [U5] |
| G-10 Target API | Play submissions target the current required API level | [S6] |
| G-11 Packaging | Android App Bundle for new Play apps; network traffic over TLS; no sensitive data in logs; no hardware IDs | [S5] |
| G-12 UGC | If players can name themselves or chat: filtering, reporting, blocking, published contact | [S8] 1.2 |
| G-13 Closed test | New personal Play account: 12 testers opted in for 14 continuous days before production | [S30] |
| G-14 Rollout plan | Phased release (iOS) or staged rollout (Play, unverified semantics) chosen, with a written pause/halt trigger | [S13], [U6], [S36] |
| G-15 Rollback and hotfix | Rollback or pause trigger agreed before release; hotfix path and owner named; expedited-review request ready with repro steps | [S36], [S38], [S9] |
| G-16 Project gate | The project's own gate is green and its definition of done is met (profile: Tests and gates) | profile |
| G-17 Accepted risks | Every Day-one and KS item has a named owner decision and a re-open trigger | [S21], [S42] |

A gate that is Fail is a No-Go unless the verdict is "Go with dated conditions" and the condition is something the store does not enforce at review. Gates G-03, G-05, G-07, G-08, G-09 and G-10 are enforced by the stores, so a Fail there is No-Go.

## 2. Google Play: Android vitals thresholds (Fetched 2026-09-30, [S1]–[S3])

| Metric | Overall (average across devices) | Per phone model | Per watch model |
|---|---|---|---|
| User-perceived crash rate | 1.09% | 8% | 4% |
| User-perceived ANR rate | 0.47% | 8% | 5% |

- Definition: the percentage of daily active users who experienced at least one crash while actively using the app (an activity on screen or a foreground service running) [S2]. A daily active user is a unique user on a single day on a single device [S2], so the rate is already de-duplicated per user.
- ANRs: only `Input dispatching timed out` ANRs count as user-perceived [S3]. An ANR fires when the app has not responded to an input event within 5 seconds [S4].
- Window: Play assesses the last 28 days, checked daily on a 28-day average; warnings clear when the average improves [S1]. A bad launch week can therefore weigh on the title for about four weeks, which is why a staged rollout is a readiness control, not only a distribution choice.
- Penalty: Play "may reduce the visibility of your title" and "may also show users a warning on your store listing" [S1].
- Coming: memory, bitmap memory and code-optimization thresholds "may see store visibility impact starting from February 2027" [S1].
- Also reported: multiple crash rate (at least two crashes per user) [S2].

## 3. Google Play: target API level (Fetched 2026-09-30, [S6])

- From **August 31, 2026**, new apps and app updates must target **Android 16 (API level 36)** or higher to be submitted.
- Existing apps must target **API 35** or higher to remain available to new users on devices running a newer OS.
- An extension can be requested to **November 1, 2026**.
- On the research date these deadlines had already passed or were a month away. Compare with today before writing the gate; the requirement moves up yearly. Where the target API is set depends on the engine: ask unity-engineer (or the engine owner) to confirm the value in the built artifact, not in a settings screen.

## 4. Android core app quality IDs (Fetched 2026-09-30, [S5])

Each criterion has a stable ID and a paired test `T-<ID>`, a shape worth copying for verification steps.

| ID | What it asks |
|---|---|
| App_Startup_Time | Loads quickly, or shows onscreen feedback if it takes longer than two seconds |
| Rendering_Performance | Renders frames every 16 ms or fewer (at least 60 fps) |
| Stability_ANR | Does not crash or block the UI thread; the test says to use all major features and review the Play pre-launch report |
| Target_SDK_Version | Targets the current required API level |
| App_Bundles | Android App Bundle (mandatory for new apps since August 2021) |
| Network_Security_Traffic | All network traffic over SSL/TLS |
| Sensitive_Data_Logging | No sensitive data in logs |
| Hardware_IDs | No non-resettable hardware IDs such as IMEI |
| Minimize_Permissions | Requests only the permissions it needs |
| Runtime_Permissions | Requests dangerous permissions at runtime, in context |
| Play_Content_Rating | Maturity level set appropriately under the content rating guidelines |
| Play_Content_Policies | Complies with Play content policies |

The games-specific quality page (developer.android.com/games/quality) returned 404 on the research date.

## 5. Google Play: other forms and processes

- **Data safety** (Fetched, [S7]): the developer alone is responsible for complete, accurate declarations; data collected or shared by a third-party SDK must be declared; a discrepancy between behaviour and declaration can bring enforcement. Crash logs and diagnostics ("App info and performance") and device IDs are declared categories, so adding a crash reporter or analytics SDK changes the form.
- **Closed testing for new personal accounts** (Via search, [S30]): personal accounts created after November 13, 2023 need a closed test with at least 12 testers opted in continuously for 14 days before production access; organization accounts are exempt; the number was 20 at launch and cut to 12 in 2025. A soft-launch guide suggests planning three to five weeks for production-access review [S39].
- **Account deletion** (Unverified, [U3]): in-app deletion plus a web deletion path linked from the Data safety form. Confirm on the Play Console Help page before relying on it.
- **Content rating** (Unverified, [U5]): IARC questionnaire; an unrated app may be removed. [S5]'s Play_Content_Rating criterion is Fetched.
- **Pre-launch report** (Unverified scope, [U4]): automatic device testing on testing-track uploads. [S5] confirms the Stability_ANR test points to it.
- **Staged rollout** (Unverified, [U6]): percentage rollout that can be halted; halting does not roll back users who have the build.

## 6. Apple: review guidelines that decide games (Fetched 2026-09-30, [S8])

- **2.1 App Completeness**: final versions with metadata and working URLs; placeholder text and temporary content removed; tested on device for bugs and stability; demo account info and a running back end if there is a login. "We will reject incomplete app bundles and binaries that crash or exhibit obvious technical problems."
- **2.3.2**: description, screenshots and previews make clear which featured items, levels or subscriptions need extra purchases.
- **2.4.2**: no rapid battery drain, excess heat or unnecessary strain on the device.
- **3.1.1 In-App Purchase**: unlocking features or functionality (subscriptions, in-game currencies, game levels, premium content, full version) uses in-app purchase. Loot boxes or other randomised paid items disclose the odds of each item type before purchase.
- **3.1.2(a) Subscriptions**: at least seven days, available across the user's devices.
- **4.2 Minimum Functionality**: an app without lasting entertainment value or adequate utility may not be accepted.
- **5.1.1 Privacy**: privacy-policy link in App Store Connect and inside the app; "If your app supports account creation, you must also offer account deletion within the app"; if the app has no significant account-based features, let people use it without a login.
- **1.2 User-generated content**: filtering objectionable material, a reporting mechanism, blocking abusive users, published contact information.

## 7. Apple: account deletion, App Privacy, age rating (Fetched 2026-09-30)

- **Account deletion** [S10]: effective June 30, 2022. Delete the account and associated personal data except what law requires keeping; temporary deactivation is not enough; most apps cannot require a phone call, email or support flow; Sign in with Apple tokens are revoked through the REST API; subscribers are told billing continues through Apple until they cancel; immediate deletion is not required if the user is told the timeline and gets confirmation.
- **App Privacy details** [S11]: declare all data you or third-party partners collect unless it meets every optional-disclosure criterion; "tracking" includes a third-party SDK that combines your users' data with other apps' data for advertising. Required for all new apps and updates.
- **Age rating** [S12]: tiers 4+, 9+, 13+, 16+, 18+; the questionnaire asks about loot boxes, gambling, simulated gambling and contests, among others; ratings are assigned per country or region. A deadline for the updated questionnaire (31 January 2026) is commonly reported but was not confirmed [U7].

## 8. Apple: review timing, expedited review, phased release, TestFlight (Fetched 2026-09-30)

- **Review timing** [S9]: on average 90% of submissions are reviewed in under 24 hours; over 40% of unresolved issues relate to guideline 2.1.
- **Expedited review** [S9]: available when fixing a critical bug; include the steps to reproduce the bug on the current version. Every ship-blocker and Day-one item should therefore carry repro steps.
- **Phased release** [S13]: automatic 7-day ramp, 1%, 2%, 5%, 10%, 20%, 50%, 100%. Pause for up to 30 days in total, with no limit on the number of pauses. Anyone can still download the update manually from the App Store. Removing the app from sale ends phased release for that version. Practical lever: pause during days 1–3 (at 5% or less) the moment a regression shows, ship the fix with an expedited review, and let the new version ramp again.
- **TestFlight** [S14]: up to 100 internal testers (App Store Connect users) and 10,000 external testers; each build is testable for 90 days; only the first build added to an external group needs review. Plan a build-refresh cadence inside the 90 days.

## 9. Crash-free benchmarks (vendor sources; they conflict)

| Claim | Source |
|---|---|
| Average mobile crash rate 1–2%; aim for 98% crash-free users | [S31] |
| 99.5% crash-free is effectively the floor for mobile games; hyper-casual sometimes accepts 98–99% | [S33] |
| Average app 99.95% crash-free sessions; top 10% at 99.99%; weaker apps 99.77% or lower | [S32] |
| 62% of people uninstall after crashes or errors | [S34] (original survey not identified) |

These disagree by more than an order of magnitude and mix denominators: crash-free *users* and crash-free *sessions* are different measures, and Play's 1.09% is per user per day and counts only foreground use [S2]. Quote the Play threshold as the hard floor and one vendor figure as an aspiration, naming which denominator you mean.

## 10. Pre-launch proxies when there are no live vitals

Before launch there is no 28-day vitals window. Use, in order of strength:
1. Any reproducible crash or soft-lock on a supported device is a ship-blocker, because Apple rejects binaries that crash [S8] and one crash on a common path reaches far more than 1.09% of players.
2. Crashes and ANRs from the Play pre-launch report or a device lab ([S5] points Stability_ANR at the pre-launch report; its scope is [U4]).
3. Closed-test and TestFlight crash reports, counted per unique tester, not per event.
4. Main-thread stalls found in code or profiling that could exceed the 5-second input timeout [S4].

## 11. Go/no-go practice, soft launch and release notes

- **Written decision** [S36]: who decided, the evidence read, the verdict (Go, No-Go, or Go with dated conditions) and the rollback trigger agreed before release. The agent recommends; a named human decides.
- **Owner and status per item** [S37]; confirm rollback plan, feature-flag strategy and monitoring owner, and delay if core flows are untested or owners unclear [S35].
- **Prerequisite gating** [S15]: a check unlocks only when its prerequisites clear; record evidence per check.
- **Launch-day operations** [S38]: a rapid hotfix plan, a release cadence, a named incident owner, monitoring baselines, verified rollback.
- **Soft launch** [S39] (one consultancy, not a standard): no paid acquisition until the crash rate clears the threshold; stop-and-fix signals such as D1 below 25% on Android and D7/D30 below 8%/3%.
- **Release notes** [S40]: lead with what players noticed, in player language ("fixed the bug where you could get stuck in walls near doorways", not "refactored collision resolution"); map each note to a triage ID so QA can check the note is true; a steady cadence beats a saved-up mega-update. The known-shippable list seeds the known-issues note [S21].

## 12. Other platforms

No console (certification), Steam, web or desktop store rules were researched for this skill. For those, build the gate list from the platform's current published requirements, mark each gate's source, and ask qa-engineer (its platform-compliance reference) for the certification checklist the project uses. Do not reuse the mobile numbers above for them.
