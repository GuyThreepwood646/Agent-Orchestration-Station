# Sources for senior-fullstack-engineer
What it is: the numbered evidence list behind every version, date, number and attributed quote in this skill.
When to read it: when you need to check a claim, quote it to someone, or decide how much weight it can carry.
Evidence quality: research compiled 2026-09-30. Labels: Fetched (page read directly), Via search (search-result snippets only; several doc hosts were blocked by the research proxy), Unverified (practitioner consensus or synthesis with no primary source in hand; phrase these as "commonly recommended", never as fact).

Counts: 25 Fetched, 21 Via search, 6 Unverified (52 total).

## C# and .NET

**[S1]** dotnet/docs, "What's new in C# 14". https://raw.githubusercontent.com/dotnet/docs/main/docs/csharp/whats-new/csharp-14.md
Supports: C# 14 ships with .NET 10 and is the latest release; feature list (extension members, `field` keyword, implicit span conversions, `nameof` on unbound generics, lambda parameter modifiers without types, partial constructors/events, user-defined compound assignment, null-conditional assignment). A C# 15 stub has no published features. Doc dated 2025-11-18. **Fetched.**

**[S2]** Visual Studio Magazine, "What's new for C# 14 and F# 10 in .NET 10" (2025-11-17), https://visualstudiomagazine.com/articles/2025/11/17/hats-new-for-c-14-and-f-10-in-net-10.aspx ; antondevtips, https://antondevtips.com/blog/new-features-in-dotnet-10-and-csharp-14
Supports: .NET 10 released 2025-11-11 as LTS, supported to 2028-11-14. **Via search.**

**[S3]** dotnet/docs, "C# coding conventions" (updated 2025-01-15). https://raw.githubusercontent.com/dotnet/docs/main/docs/csharp/fundamentals/coding-style/coding-conventions.md
Supports: `var` only when the type is obvious; explicit type in `foreach`; interpolation for short strings, `StringBuilder` in loops, raw string literals over escapes; "Only catch exceptions that can be properly handled; avoid catching general exceptions"; `using` outside the namespace; file-scoped namespaces; 4-space indent, Allman braces, one statement per line, `//` comments. **Fetched.**

**[S4]** dotnet/docs, "Nullable reference types". https://raw.githubusercontent.com/dotnet/docs/main/docs/csharp/language-reference/builtin-types/nullable-reference-types.md
Supports: `<Nullable>enable</Nullable>` or `#nullable enable`; default on in new templates since .NET 6; separate annotation and warning contexts for gradual migration; `!` suppresses warnings only; "There's no runtime difference between a non-nullable reference type and a nullable reference type." **Fetched.**

**[S5]** Microsoft Learn, "Common async/await bugs". https://learn.microsoft.com/en-us/dotnet/standard/asynchronous-programming-patterns/common-async-bugs
Supports: blocking with `.Result`/`.Wait()` on a single-threaded SynchronizationContext deadlocks when the continuation must post back to it; `async void` exceptions go to the SynchronizationContext and callers cannot observe completion; `ConfigureAwait(false)` in library code. **Via search.**

**[S6]** David Fowler's AsyncGuidance (mirror). https://github.com/yusufyilmazfr/AspNetCoreDiagnosticScenarios/blob/master/AsyncGuidance.md
Supports: same guidance as [S5]: never block on async, avoid `async void`. **Via search.**

## Unity async, performance, architecture

**[S7]** modesttree/Unity3dAsyncAwaitUtil issue #10. https://github.com/modesttree/Unity3dAsyncAwaitUtil/issues/10
Supports: `UnitySynchronizationContext` locks its queue while executing messages, so a `lock()` in a main-thread continuation that waits on a thread which awaits back to the main thread deadlocks. **Via search.**

**[S8]** Unity Manual 6000.3, "Awaitable completion and continuation". https://docs.unity3d.com/6000.3/Documentation/Manual/async-awaitable-continuations.html
Supports: `Awaitable.NextFrameAsync`, `WaitForSecondsAsync`, `BackgroundThreadAsync`, `MainThreadAsync`; "if the method is called from the main thread, it resumes on the main thread. Otherwise it resumes on a .NET ThreadPool thread"; switching back to main resumes on the next Update; background switching is "not suitable for taking advantage of multi-core CPUs within a single frame." **Via search.**

**[S9]** Unity Manual 6000.0, "Asynchronous programming" (https://docs.unity.cn/6000.0/Documentation/Manual/async-await-support.html); Unity Discussions, "Why await resumes on the main thread" (https://discussions.unity.com/t/why-await-resumes-on-the-main-thread-in-unity-synchronizationcontext/1700147)
Supports: Awaitable overview and main-thread resumption behaviour. **Via search.**

**[S10]** DEV, "Do we still need UniTask in the Unity 6 era?". https://dev.to/gamedevtoollab/do-we-still-need-unitask-in-the-unity-6-era-choosing-between-awaitable-and-unitask-5d6
Supports: Awaitable covers common cases in Unity 6; UniTask still offers richer cancellation, PlayerLoop timing and zero-alloc features. Community opinion. **Via search.**

**[S11]** Unity Discussions, "When to use Burst" (https://discussions.unity.com/t/when-to-use-burst/899557); heerozh, "Unity Job System and Burst guide" (https://heerozh.com/en/blog/2024-12-09_unity-job/)
Supports: Burst compiles only blittable/unmanaged code (no managed types, strings, exceptions, LINQ); jobs pay off for many small computations, not a handful; Burst usable on static code without jobs. **Via search.**

**[S12]** Unity Manual, "Assembly Definition properties". https://docs.unity3d.com/2022.2/Documentation/Manual/class-AssemblyDefinitionImporter.html
Supports: with "No Engine References", "Unity does not add references to UnityEditor or UnityEngine when it compiles the assembly." **Via search.**

**[S13]** wallstop unity-tips, "Assembly definitions". https://wallstop.github.io/unity-tips/assembly-definitions/
Supports: once code is in an asmdef, consumers must reference the whole assembly, which forces deliberate dependency decisions. **Via search.**

**[S14]** Kodinyo, "Unity Multi-Module Clean Architecture" (https://www.kodinyo.com/unity-multi-module-clean-architecture-a-simple-guide-with-practical-examples/); genki-tx, UnitySimpleCleanArchitecture (https://github.com/genki-tx/UnitySimpleCleanArchitecture)
Supports: Domain asmdef "should have no references and be pure C#"; MonoBehaviours stay in the outer layer. **Via search.**

**[S15]** hadashiA/VContainer README. https://raw.githubusercontent.com/hadashiA/VContainer/master/README.md
Supports: "5-10x faster than Zenject"; zero GC alloc during resolve; Unity 2018.4+; UPM git URL pinned `#1.19.0`; `LifetimeScope`, `IContainerBuilder.Register()`/`RegisterEntryPoint()`, `IStartable`/`IAsyncStartable`, nested scopes. **Fetched.**

**[S16]** libhunt, "Extenject vs VContainer" (https://www.libhunt.com/compare-Mathijs-Bakker--Extenject-vs-VContainer); Unity Discussions, VContainer as Zenject replacement (https://discussions.unity.com/t/is-vcontainer-officially-supported-by-unity-im-looking-for-zenject-replacement/926328)
Supports: Extenject less actively maintained; VContainer is the maintained, performance-oriented choice; Reflex another option; Unity has no official DI container. **Via search.**

## Unity testing and CI

**[S17]** Unity Test Framework 2.0 docs: "What's new" (https://docs.unity3d.com/Packages/com.unity.test-framework@2.0/manual/whats-new.html), "Edit Mode vs Play Mode tests" (https://docs.unity3d.com/Packages/com.unity.test-framework@2.0/manual/edit-mode-vs-play-mode-tests.html), Unity 6000.4 Manual equivalent page
Supports: UTF 2.0 "removes the previous requirement to keep Edit Mode and Play Mode tests in separate assemblies by introducing the RequiresPlayModeAttribute"; Editor-only assemblies default to Edit Mode; `[RequiresPlayMode(false)]` exempts; separate tabs removed. **Via search.**

**[S18]** needle-mirror com.unity.test-framework CHANGELOG. https://raw.githubusercontent.com/needle-mirror/com.unity.test-framework/master/CHANGELOG.md
Supports: 1.x line tops out at 1.4.6 (2025-02-03) with async EditMode test fixes and timeout-applies-to-test-method-only change. **Fetched.**

**[S19]** game-ci/unity-test-runner action.yml. https://raw.githubusercontent.com/game-ci/unity-test-runner/main/action.yml
Supports: inputs `unityVersion` (default `auto` from ProjectVersion.txt), `testMode` (default `all`), `projectPath`, `githubToken` (check run named by `checkName`, default `Test Results`), `coverageEnabled` (default true), `coverageOptions`, `artifactsPath` (default `artifacts`), `packageMode`, `unityLicensingServer`, `containerRegistryRepository` (`unityci/editor`), `containerRegistryImageVersion` (`3`); runs on node24. **Fetched.**

**[S20]** game-ci/unity-test-runner releases. https://github.com/game-ci/unity-test-runner/releases
Supports: v4.4.0 delegates to `game-ci/cli`; v4.3.2 passes `--shm-size=1025m` because newer editors request 1 GiB shared memory and fail against Docker's 64m default, which is misreported as a licence failure; v5.0.0-beta.1 is a thin wrapper over `game-ci/cli`. Release dates on the page (v4.4.0 2024-09-09, v5 beta 2024-08-18) were flagged by the researcher as chronologically odd next to the node24 runtime; check the page before pinning. **Fetched.**

**[S21]** game-ci/unity-builder action.yml. https://raw.githubusercontent.com/game-ci/unity-builder/main/action.yml
Supports: `targetPlatform` required; `versioning` default `Semantic`; Android signing inputs `androidKeystoreName/androidKeystoreBase64/androidKeystorePass/androidKeyaliasName/androidKeyaliasPass`; `androidExportType` (`androidPackage`, `androidAppBundle`, `androidStudioProject`); `allowDirtyBuild`. **Fetched.**

**[S22]** game-ci/documentation, "Activation". https://raw.githubusercontent.com/game-ci/documentation/main/docs/03-github/02-activation.mdx
Supports: Personal licence: copy `Unity_lic.ulf` into secret `UNITY_LICENSE` plus `UNITY_EMAIL`, `UNITY_PASSWORD`; Pro/Plus: `UNITY_SERIAL`, `UNITY_EMAIL`, `UNITY_PASSWORD`; floating licences via `unityLicensingServer`; "GameCI does not acquire nor store your Unity email, password, or license file contents." **Fetched.**

## Firebase

**[S23]** Firebase, "Link multiple auth providers" (https://firebase.google.com/docs/auth/ios/account-linking); Firebase blog, "Best Practices for Anonymous Authentication" (2023-07, https://firebase.blog/posts/2023/07/best-practices-for-anonymous-authentication/); firebase-ios-sdk issue #12146 (https://github.com/firebase/firebase-ios-sdk/issues/12146)
Supports: link an anonymous user's credential with `linkWithCredential` rather than signing in anew; it fails when the credential already belongs to another account (sign in to that account and migrate); Sign in with Apple after anonymous conversion has had iOS SDK bugs. **Via search.**

**[S24]** Firebase, "Writing conditions for Firestore rules" (https://firebase.google.com/docs/firestore/security/rules-conditions); Firebase rules codelab (https://firebase.google.com/codelabs/firebase-rules); OneUptime 2026 guide (https://oneuptime.com/blog/post/2026-02-17-how-to-write-firestore-security-rules-for-user-based-access-control/view)
Supports: check `request.auth != null` before reading its properties; owner pattern `request.auth.uid == userId`. **Via search.**

**[S25]** firebase-js-sdk, `@firebase/rules-unit-testing` README. https://raw.githubusercontent.com/firebase/firebase-js-sdk/main/packages/rules-unit-testing/README.md
Supports: `initializeTestEnvironment({ projectId, firestore: { rules } })`, `authenticatedContext(uid)`, `unauthenticatedContext()`, `assertSucceeds`, `assertFails`, `withSecurityRulesDisabled`, `cleanup()`, `clearFirestore()`; needs a running emulator. **Fetched.**

**[S26]** Firebase, "Test your Firestore rules" (https://firebase.google.com/docs/firestore/security/test-rules-emulator); npm @firebase/rules-unit-testing
Supports: run rules tests via `firebase emulators:exec "npm test"`. **Via search.**

**[S27]** firebase-tools README. https://raw.githubusercontent.com/firebase/firebase-tools/master/README.md
Supports: `emulators:start`; `emulators:exec` ("Start the local Firebase emulators, run a test script, then shut down the emulators"); `deploy` reads `firebase.json`. **Fetched.**

**[S28]** firebase-functions v7.0.0 release notes. https://github.com/firebase/firebase-functions/releases/tag/v7.0.0
Supports: drops Node 16, minimum Node 18; TypeScript v5 targeting ES2022; removes deprecated `functions.config()` ("Use `params` module"); ESM support; unhandled errors in async `onRequest` return 500 in the emulator. **Fetched.** (The research note gives a release date that sits oddly with the rest of the timeline; this skill does not repeat it.)

**[S29]** firebase-functions releases (https://github.com/firebase/firebase-functions/releases); Firebase CLI release notes (https://firebase.google.com/support/release-notes/cli); "Upgrade 1st gen to 2nd gen" (https://firebase.google.com/docs/functions/2nd-gen-upgrade)
Supports: since v6.0.0 the root import is 2nd gen and 1st gen needs `firebase-functions/v1`; Firebase CLI 13.29.0 (Dec 2024) made `nodejs22` the default runtime. **Via search.**

**[S30]** firebase-tools `src/deploy/functions/runtimes/supported/types.ts`. https://raw.githubusercontent.com/firebase/firebase-tools/master/src/deploy/functions/runtimes/supported/types.ts
Supports: nodejs18 deprecated 2025-04-30, decommissioned 2025-10-30; nodejs20 deprecated 2026-04-30, decommissioned 2026-10-30; nodejs22 deprecated 2027-04-30, decommissioned 2028-10-31; nodejs24 deprecated 2028-04-30, decommissioned 2028-10-31; Python 3.10–3.14 GA. **Fetched.**

**[S31]** Google Cloud, "Runtime support". https://docs.cloud.google.com/functions/docs/runtime-support
Supports: a snippet gives Node 22 decommission 2027-10-31, conflicting with [S30]'s 2028-10-31. Both agree on Node 20 ending 2026-10-30. **Via search.**

**[S32]** firebase-functions `src/params/index.ts`. https://raw.githubusercontent.com/firebase/firebase-functions/master/src/params/index.ts
Supports: `defineSecret(name)` "Declares a secret param, that will persist values only in Cloud Secret Manager"; `defineString/defineInt/defineBoolean`; `defineJsonSecret<T>()`. **Fetched.**

**[S33]** firebase/firebase-unity-sdk README. https://raw.githubusercontent.com/firebase/firebase-unity-sdk/main/README.md
Supports: requires "Unity, version 2022 LTS or newer"; products include AI Logic, Analytics, App Check, Auth, Crashlytics, Realtime Database, Firestore, Cloud Functions, FCM, Remote Config, Cloud Storage; desktop "only supported for development purposes". **Fetched.**

**[S34]** Firebase release notes (https://firebase.google.com/support/releases); newreleases.io v13.16.0
Supports: Firebase Unity SDK v13.17.0 (2026-09-17), v13.16.0 (2026-08-27, Remote Config/FCM/AI features), v13.14.0 (2026-07-17, Cloud Functions features, Crashlytics fix). **Via search.**

## Store purchases

**[S35]** Android Developers, "Google Play Billing: security" (fraud prevention and verification). https://developer.android.com/google/play/billing/security
Supports: send `purchaseToken` to the backend; it is globally unique, use it as the primary key (not `orderId`, which promo purchases lack) and reject duplicates; verify with `purchases.products:get` or `purchases.subscriptionsv2:get`; check obfuscated account ID when set; handle `linkedPurchaseToken`; grant only on `PURCHASED`, never `PENDING`; acknowledge or consume from the server; unacknowledged purchases are refunded after 3 days; `orders:refund` with `revoke=true`; Real-time Developer Notifications for abuse monitoring; new apps and updates must use Billing Library 8+ by 2026-08-31 (extension to 2026-11-01). **Fetched.**

**[S36]** Apple, "JWSTransaction". https://developer.apple.com/documentation/appstoreserverapi/jwstransaction
Supports: JWS with `alg: ES256` and `x5c` chain; payload fields `transactionId`, `originalTransactionId`, `productId`, `bundleId`, `purchaseDate`, `environment`, `type`, `revocationDate`, `expiresDate`, `signedDate`; verify the chain to Apple Root CA G3 and the signature with the leaf key; StoreKit 2, iOS 15+. **Fetched** (the fetch tool partly paraphrased; field list matches Apple's schema).

**[S37]** Apple, "App Store Server API". https://developer.apple.com/documentation/appstoreserverapi
Supports: replaces deprecated `verifyReceipt`; Get Transaction Info, Get Transaction History; App Store Server Library in several languages. **Fetched** (thin page).

**[S38]** apple/app-store-server-library-node README. https://raw.githubusercontent.com/apple/app-store-server-library-node/main/README.md
Supports: `@apple/app-store-server-library` API client, notifications, receipt utility, `SignedDataVerifier` built from Apple root certificates, environment (SANDBOX/PRODUCTION), bundle ID and App Apple ID (production); Node 16+; also Swift, Python, Java. **Fetched.**

**[S39]** needle-mirror com.unity.purchasing CHANGELOG. https://raw.githubusercontent.com/needle-mirror/com.unity.purchasing/master/CHANGELOG.md
Supports: Unity IAP 5.4.3 (2026-09-03), minimum Unity 2022.3, bundles Google Play Billing Library 9.0.0 (8.3.0 in 5.4.2, 8.0.0 at 5.0.0); 5.0.0-pre.3 moved to StoreKit 2, "StoreKit 1 is no longer supported and iOS devices will require iOS 15.0 or later", "CrossPlatformValidator is no longer used for receipt validation for Apple since StoreKit2 does it"; 5.0.0-pre.5 added `jwsRepresentation` to `AppleOrderInfo`; 5.0.0 `IPurchaseService.ConfirmPurchase`, `PendingOrder`/`ConfirmedOrder`/`FailedOrder` sharing an `Order` base. **Fetched.**

**[S40]** Unity Docs, "Receipt validation" (https://docs.unity.com/en-us/iap/receipt-validation), "Upgrade to IAP v5" (https://docs.unity.com/en-us/iap/upgrade-to-iap-v5); Unity Discussions, server-side verify with IAP 5 (https://discussions.unity.com/t/how-to-verify-a-purchase-server-side-with-iap-5/1706371)
Supports: client Apple receipt validation is deprecated; validate server-side with `pendingOrder.Info.Apple.jwsRepresentation`; confirm the pending order only after the server validates. **Via search.**

## Process, commits, review

**[S41]** Conventional Commits 1.0.0. https://raw.githubusercontent.com/conventional-commits/conventionalcommits.org/master/content/v1.0.0/index.md
Supports: `<type>[optional scope]: <description>`, body, footers; `feat` → MINOR, `fix` → PATCH; `!` or `BREAKING CHANGE:` footer → MAJOR; other types `build, chore, ci, docs, style, refactor, perf, test`. **Fetched.**

**[S42]** firebase/quickstart-unity, Crashlytics test app readme. https://raw.githubusercontent.com/firebase/quickstart-unity/master/crashlytics/testapp/readme.md
Supports: `GoogleService-Info.plist` and `google-services.json` placed under `Assets/`; Android needs a keystore and SHA-1 registered; Xcode 13.3.1+ for iOS. **Fetched.**

**[S43]** google/eng-practices, "The Standard of Code Review". https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/standard.md
Supports: "reviewers should favor approving a CL once it is in a state where it definitely improves the overall code health of the system being worked on, even if the CL isn't perfect"; "there is no such thing as 'perfect' code—there is only better code"; facts and data over opinions; style guide is authoritative; escalate rather than let a CL sit. **Fetched.**

**[S44]** google/eng-practices, "What to look for in a code review". https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/looking-for.md
Supports: design, functionality, complexity ("'Too complex' usually means 'can't be understood quickly by code readers'"), tests ("Tests should be added in the same CL as the production code unless the CL is handling an emergency"), naming, comments (explain why, not what), style (`Nit:`), consistency, documentation, every line, context ("Don't accept CLs that degrade the code health of the system"), good things. **Fetched.**

**[S45]** google/eng-practices, "How to write code review comments". https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/comments.md
Supports: comment on the code, never the developer; explain why; "it is the developer's responsibility to fix a CL, not the reviewer's"; labels `Nit:`, `Optional:`/`Consider:`, `FYI:`; "Explanations written only in the code review tool are not helpful to future code readers". **Fetched.**

**[S46]** Medium, "How Senior Engineers Actually Review Pull Requests" (https://medium.com/@27manavgandhi/how-senior-engineers-actually-review-pull-requests-cecb6041e661); Sourcegraph code review checklist (https://sourcegraph.com/blog/code-review-checklist); DEV, "Code Review Best Practices 2026" (https://dev.to/rahulxsingh/code-review-best-practices-the-complete-guide-for-engineering-teams-2026-52a4)
Supports: senior reviewers chase invariants, failure modes over happy paths, blast radius and mitigations, concurrency; "The best reviewers ask fewer questions, not more." Practitioner opinion. **Via search.**

## Unverified syntheses (phrase as "commonly recommended")

**[S47]** Research-note inference: Unity's bundled C# compiler lags .NET (Unity 6 is commonly reported as C# 9 with .NET Standard 2.1 / .NET Framework 4.8 API profiles); Unity-generated projects have no csproj `<Nullable>` toggle, so the usual route is `#nullable enable` per file or a `csc.rsp` with `-nullable:enable`; `UnityEngine.Object` overloads `==`, so a destroyed object compares equal to null while `?.`/`??` do not see it as null (widely known engine behaviour, added by the skill writer). **Unverified** (docs.unity3d.com was blocked).

**[S48]** Research-note inference: ports as interfaces in Domain/Application with adapters in Infrastructure; static locators only at the composition-root boundary; ScriptableObjects mapped to plain domain records at load; injectable RNG and clock; in-memory adapters per port; log seeds on failure; property-based tests (FsCheck) for invariants; seeded simulation tests; CI shape of a fast `dotnet test` job plus a path-gated Unity EditMode job; no per-frame LINQ/closures/boxing, cache lookups, pool UI objects; marshal SDK callbacks to the main thread; cancel async work when its owning object is destroyed; xunit/NUnit attribute and assert names. **Unverified.**

**[S49]** Research-note inference: server-authoritative wallet. Client never writes balances; a callable function (Auth and App Check enforced) verifies the store payload, records the transaction keyed by `transactionId`/`purchaseToken`, credits inside a Firestore transaction; rules deny client writes to wallet and purchase documents; the client confirms the store order only after the callable succeeds. **Unverified** synthesis of [S35]–[S40].

**[S50]** Research-note inference: a definition of done and stack-specific review checklist for an engine-client plus Firebase story (layering, main-thread safety, allocation, determinism, rules tests, idempotent money paths, tests in the right framework, scene wiring, no secrets, commit message and status update). **Unverified.**

**[S51]** .NET naming conventions: PascalCase types and public members, `I`-prefixed interfaces, camelCase locals and parameters, `_camelCase` private fields, `s_`/`t_` for static/thread-static fields. Well-known .NET runtime convention; the naming sub-page was not fetched. **Unverified.**

**[S52]** Research-note gaps: App Check providers (Play Integrity, App Attest/DeviceCheck, debug provider) and per-product enforcement; binding secrets with a `secrets: [...]` function option and reading `.value()` in the handler; Remote Config as the feature-flag plane with server-side kill switches; Crashlytics IL2CPP symbol upload. **Unverified.**
