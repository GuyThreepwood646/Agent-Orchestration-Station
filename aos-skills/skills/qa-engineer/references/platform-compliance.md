# Platform compliance for QA: Apple, Google Play, consoles

What this is: the store and certification rules a QA pass can check before submission: Apple App Review Guidelines sections with their fetched text, Google Play target API, Android vitals and quality facts, and the themes of console certification (TRC / XR / Lotcheck).
When to read it: when the matrix has a Statutes/Standards column, when the request mentions shipping, submission, review, certification or "will this get rejected", and when grading severity (a store-rule violation is a release blocker).
Evidence quality: Apple guideline text, Apple account-deletion/privacy/age-rating pages, Play target API, Android vitals and core app quality were Fetched on 2026-09-30. Play policy-centre and pre-launch report facts are Via search. Console rules are NDA documents; everything here about them is Via search from vendor pages. Re-check the live pages before a real submission, because these rules change often and Apple's page carries no revision date.

## Contents
1. How QA uses this file
2. Apple App Store
3. Google Play
4. Console certification themes
5. Pre-submission dry run (QA-owned)

---

## 1. How QA uses this file

A QA pass does not certify compliance; it finds behaviour in the build that a reviewer would reject, and cites the rule. Each finding under this file uses the Statutes or Standards oracle, cites the section number, and is marked as a certification blocker so release-triage can keep it in a separate lane (practitioner guides recommend a separate cert-blocker lane [S19]). Store listing text, age-rating answers and privacy forms are owned by the people who submit; QA checks that the build agrees with them.

## 2. Apple App Store

Source for every row: App Store Review Guidelines [S24] unless noted. Quotes are from the fetched page.

| Section | Rule (fetched text or close paraphrase) | What QA checks in the build |
|---|---|---|
| 2.1 App Completeness | Submissions "should be final versions with all necessary metadata and fully functional URLs included; placeholder text, empty websites, and other temporary content should be scrubbed"; test on-device and "include demo account info (and turn on your back-end service!)"; "We will reject incomplete app bundles and binaries that crash or exhibit obvious technical problems." | Any crash on a supported device; placeholder or debug text; dead links (privacy, support, terms); dev-only menus reachable; login flows that need a demo account; back end reachable |
| App Review overview [S25] | "Over 40% of unresolved issues are related to guideline 2.1: App Completeness"; "On average, 90% of submissions are reviewed in less than 24 hours"; a support link and privacy-policy link are required; Info.plist purpose strings for sensitive APIs | Support and privacy links work in-app; permission prompts show purpose strings |
| 2.3.2 | If the app has in-app purchases, the description, screenshots and previews must "clearly indicate whether any featured items, levels, subscriptions, etc. require additional purchases" | Compare store screenshots with what is free in the build |
| 2.3.6 / 2.3.8 | Age-rating answers must be honest; metadata must suit a 4+ rating even if the app is rated higher | Content in the build that contradicts the rating answers (see the age-rating page [S28]) |
| 2.4.2 | "Apps should not rapidly drain battery, generate excessive heat, or put unnecessary strain on device resources." | Idle screens that keep rendering at full rate; soak heat and battery notes |
| 2.4.3 | tvOS apps must work with the Siri Remote or third-party game controllers; if a controller is required, say so in metadata | Only if the game ships on tvOS |
| 2.5.1 / 2.5.2 | Public APIs only, run on currently shipping OS; no downloading or executing code that changes functionality | Hot-loaded code or scripts that alter features |
| 2.5.5 | Must work on IPv6-only networks | Online features on an IPv6-only network where the harness can provide one |
| 2.5.14 | Explicit consent and a visible indication when recording user activity | Replays or screen recording features |
| 3.1.1 In-App Purchase | "If you want to unlock features or functionality within your app, (by way of example: subscriptions, in-game currencies, game levels, access to premium content, or unlocking a full version), you must use in-app purchase." Loot boxes: "must disclose the odds of receiving each type of item to customers prior to purchase." Time-based trials use a Price Tier 0 non-consumable named "XX-day Trial". | Every paid unlock goes through the store; odds shown before any randomized purchase |
| 3.1.2(a) | "the subscription period must last at least seven days and be available across all of the user's devices" | Subscription entitlement on a second device |
| 3.1.3(b) | Multiplatform games may honour items bought elsewhere if they are also sold as IAP | Cross-platform entitlements |
| 3.2.2(x) | Apps must not force users to rate, review or download other apps to access functionality | Rating prompts that gate content |
| 4.2 | "If your App doesn't provide some sort of lasting entertainment value or adequate utility, it may not be accepted." | Hand to game-playtester; note only |
| 4.7 | HTML5/JS mini apps and mini games, streaming games and emulators must follow privacy, filtering/reporting/blocking and 3.1 | Only if the game embeds such content |
| 1.2 UGC | Apps with user-generated content need filtering, a report mechanism, the ability to block abusive users, and published contact information | Chat, display names, shared levels |
| 5.1.1 Privacy | "All apps must include a link to their privacy policy in the App Store Connect metadata field and within the app in an easily accessible manner." "If your app supports account creation, you must also offer account deletion within the app." "If your app doesn't include significant account-based features, let people use it without a login." | Privacy link in-app; account deletion reachable in-app; play without login if accounts are not essential |
| Account deletion page [S26] | Effective 30 June 2022; deletion removes the account and associated personal data (except data legally required to be retained); "Temporary deactivation or disabling an account is insufficient"; most apps cannot require phone calls, emails or support flows; Sign in with Apple tokens must be revoked; users with auto-renewable subscriptions must be told billing continues through Apple | Run the deletion flow end to end on a test account; confirm re-sign-in does not restore data |
| 5.1.2 | App Tracking Transparency is required for tracking; apps may not require enabling push, location or tracking to access functionality | Declining every permission still lets the player play |
| App privacy details [S27] | Identify all data you or third-party partners collect; tracking includes third-party SDKs that combine data across apps for advertising | List SDKs the build actually initialises; flag mismatches for the submitter |
| 1.3 / 5.1.4 Kids | Kids Category: no links out or purchases without a parental gate; no third-party analytics or advertising; no PII to third parties | Only if the game is in the Kids Category |
| 5.3 Gaming, gambling, lotteries | Extra review time; 5.3.3 no IAP to buy credit for real-money gaming; 5.3.4 real-money gaming needs licensing, geo-restriction and must be free | Any real-money, sweepstakes or casino-style feature |
| Age rating [S28] | Tiers 4+, 9+, 13+, 16+, 18+; questionnaire asks about loot boxes, gambling, simulated gambling and contests | Randomized rewards and casino-like mechanics exist or not, to match the answers |

Expedited review is available for a critical bug fix and asks for steps to reproduce the bug on the current version [S25]; a good QA bug report is exactly that text.

## 3. Google Play

**Target API** (Fetched [S35]): "Starting August 31, 2026: New apps and app updates must target Android 16 (API level 36) or higher to be submitted to Google Play" (Wear OS and Automotive: API 35; TV and XR: API 34); existing apps must target API 35 or higher to stay available to new users on newer Android versions; an extension to 1 November 2026 can be requested. QA check: the built artefact's target SDK.

**Android vitals bad-behaviour thresholds** (Fetched [S36][S37][S38]):

| Metric | Overall | Per phone model |
|---|---|---|
| User-perceived crash rate | 1.09% of daily active users | 8% |
| User-perceived ANR rate | 0.47% of daily active users | 8% |

- Play assesses the last 28 days; exceeding a threshold may reduce the title's visibility and show a warning on the store listing [S36].
- Only ANRs of type "Input dispatching timed out" count as user-perceived [S38]; an ANR is raised when the app has not responded to an input event within 5 seconds [S38].
- Memory usage and bitmap memory thresholds may affect store visibility from February 2027 [S36].
- QA meaning: before launch there are no vitals, so any reproducible crash or input freeze of about 5 seconds on a supported device is a ship-blocker candidate; release-triage owns the go/no-go.

**Core app quality items** (Fetched [S39]): `App_Startup_Time` (feedback if loading takes longer than two seconds); `Rendering_Performance` (frames every 16 ms or less, at least 60 fps); `Stability_ANR` (its test says to review the pre-launch report); `Target_SDK_Version`; `Network_Security_Traffic` ("All network traffic is sent over SSL"); `Sensitive_Data_Logging`; `Minimize_Permissions`; `Runtime_Permissions`; `Play_Content_Rating`.

**Play games guidelines (Level Up)** (Fetched [S40]): crash rate under 1% and ANR under 2% on reference devices over a trailing 28 days; average at least 55 FPS with P90 at least 50 and P99 at least 30 in active gameplay; cloud save with a conflict policy; achievement minimums. These apply to programme eligibility, not to every game; check whether the profile says the game targets them.

**Pre-launch report** (Via search [S41]): generated automatically on upload; tests stability, compatibility, performance and accessibility, plus security and UX; reports crashes, ANRs and restricted APIs; test-device crashes do not affect crash statistics; powered by Firebase Test Lab Robo; "If you're testing a game or an app that uses OpenGL, you need to provide a game loop." QA meaning: verify the crawl actually reached gameplay rather than assuming a clean report means a clean build.

**Other Play facts:**
- Randomized paid items must disclose odds "in advance of, and in close and timely proximity to, that purchase" (Via search [S34]).
- Data safety: the developer is responsible for complete and accurate declarations, including data collected by third-party SDKs; discrepancies can lead to enforcement (Fetched [S43]).
- New personal developer accounts must run a closed test with at least 12 testers opted in for at least 14 days (Via search [S44]).
- Upcoming policy changes are listed on the Play policies page (Fetched [S42]); check it before a submission.
- Play's account-deletion policy is commonly described as requiring both in-app deletion and a web deletion path linked from the Data safety form; this could not be verified from the policy page, so confirm it before relying on it.

## 4. Console certification themes

Terminology (Via search [S46]): Sony **TRC** (Technical Requirements Checklist), Microsoft **XR** (Xbox Requirements), Nintendo **Lotcheck**. Each is a checklist of hundreds of line items, and the baseline is that the game cannot crash, freeze or lose player data [S46]. The actual documents are under NDA; the themes below are from vendor summaries [S45][S47] and practitioner release checklists [S22][S23].

| Platform | Themes reported |
|---|---|
| Sony TRC | Save-data integrity, trophy unlock behaviour, button icon accuracy, rest mode, error message formatting, storage stress, memory under load, controller disconnects, PSN sign-in states, activity cards, haptics [S45][S47] |
| Microsoft XR | Quick Resume, networking under disconnection, store submission policy, achievements, Smart Delivery, Game Pass entitlements, cross-gen save sync, controller input latency [S45] |
| Nintendo Lotcheck | Joy-Con input, text rendering across character sets, eShop integration, sleep mode, docked/handheld transitions, Joy-Con detach/reattach, parental controls, cartridge behaviour [S45] |

Cross-platform stress list worth running on any build, console or not: save-data corruption, full storage, user switching, suspend/resume, controller disconnect, sign-out mid-session, connectivity loss, platform-correct button prompts, age rating and parental controls [S22][S23]. Track each requirement as pass / fail / N/A [S23].

## 5. Pre-submission dry run (QA-owned)

A short charter to run before any store submission. Each line names the rule it protects.
1. Cold install on the smallest supported device profile; play the first session; no crash, no placeholder text, no debug UI (Apple 2.1).
2. Every in-app link opens: privacy policy, support, terms (Apple 2.1, 5.1.1).
3. Account creation, then account deletion in-app, then sign in again and confirm the data is gone (Apple 5.1.1 and the deletion page).
4. Decline every permission prompt; the game is still playable (Apple 5.1.2).
5. Every purchase path in the sandbox or fake store: buy, cancel, restore, owned item; odds shown for randomized items (Apple 3.1.1; Play billing tests; section 10 of game-test-types.md).
6. Background, lock and kill during a match and during a purchase; resume to a correct state (game-test-types.md section 3).
7. Target SDK of the Android artefact meets the current requirement (Play target API).
8. Store screenshots and description match what is free and what is paid (Apple 2.3.2).
9. Any randomized paid reward, gambling-like or real-money feature is flagged for the age-rating and 5.3 review.
