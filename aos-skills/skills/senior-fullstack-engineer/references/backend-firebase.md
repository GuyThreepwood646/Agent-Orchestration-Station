# Thin backend on Firebase
What it is: Firebase Auth account linking, Firestore security rules and how to unit-test them, Cloud Functions (2nd gen, firebase-functions v7, Node runtimes, params and secrets), the Firebase Unity SDK, and the known App Check gaps.
When to read it: before any story that touches sign-in, a Firestore collection, a security rule, a server function, or backend configuration.
Evidence quality: rules-unit-testing, firebase-tools, functions v7, runtime table, params and the Unity SDK README Fetched; Auth linking and rule-condition guidance Via search; App Check providers, secret binding syntax and Remote Config practice Unverified [S52].

## Contents
1. Scope check first
2. Auth: anonymous first, link later
3. Firestore security rules
4. Testing rules on the emulator
5. Cloud Functions: generation, runtime, config
6. Firebase Unity SDK (Unity section)
7. App Check
8. Remote Config and Crashlytics
9. Other backends

## 1. Scope check first
A backend is the most expensive thing to add to a game: it has a bill, a deploy pipeline, secrets and an on-call story. Before creating a functions folder, a new collection or a new service, check the profile ("Source of truth: architecture doc", "known gaps") and the story's scope boundary for a recorded decision. If the project has no backend stack and the story does not record an operator or architect decision to add one, stop and report the story as blocked on that decision rather than building it. The same goes for switching providers.

## 2. Auth: anonymous first, link later
- To upgrade an anonymous player to Apple or Google, obtain the provider credential and call `linkWithCredential` on the current user instead of signing in fresh, which would orphan the anonymous user's data [S23].
- Linking "will fail if the credentials are already linked to another user account" [S23]. The recovery path is: sign in to the existing account, then migrate or merge the anonymous user's data by a rule the story defines (which save wins is a product decision; ask if the story is silent).
- Sign in with Apple after converting an anonymous account has had iOS SDK bugs (firebase-ios-sdk #12146) [S23]; test the link flow on a device before calling it done.
- Unity SDK method names (for example the `...Async` variants) were not verified by the research; read the SDK's API docs for the pinned version.

## 3. Firestore security rules
- Core principle (also in SKILL.md, "Access rules are code"): rules are default-deny, server-owned records have no client write path, and every rule ships with tests for the owner, another user and an anonymous caller [S24][S25].
- Gate on `request.auth != null` before reading any property of `request.auth`; the owner pattern is `request.auth.uid == userId` [S24].
- Commonly recommended [S49, Unverified]: default deny; server-owned documents (wallets, purchases, entitlements, match results the server arbitrates) get no client write rule at all, only reads scoped to the owner; functions write them with admin privileges, which bypass rules.
- Validate shape on client-writable documents: allowed keys, types, ranges, and that immutable fields (owner, created time) do not change on update.
- Every new collection or subcollection ships with its rule and its rules tests in the same change [S44].

## 4. Testing rules on the emulator
`@firebase/rules-unit-testing` API [S25]:
- `initializeTestEnvironment({ projectId, firestore: { rules } })`
- `testEnv.authenticatedContext(uid)` and `testEnv.unauthenticatedContext()` give Firestore clients acting as those users.
- `assertSucceeds(promise)` and `assertFails(promise)`.
- `testEnv.withSecurityRulesDisabled(ctx => ...)` to seed data.
- `testEnv.clearFirestore()` between tests and `testEnv.cleanup()` at the end.
- It needs a running emulator [S25]. `firebase emulators:exec "npm test"` starts the emulators, runs the script and shuts them down [S26][S27].

Minimum rules test matrix per server-owned collection (synthesis [S49]):
| Actor | Read own | Read other's | Create | Update | Delete |
|---|---|---|---|---|---|
| Unauthenticated | fails | fails | fails | fails | fails |
| Owner | succeeds (if readable) | fails | fails | fails | fails |
| Other user | fails | fails | fails | fails | fails |
For client-writable collections, add rows for a valid write, each invalid field, and an attempt to change an immutable field.

Skeleton (TypeScript; adapt to the project's test runner, which may be `node --test`, Jest or Mocha):
```ts
import { initializeTestEnvironment, assertFails, assertSucceeds } from "@firebase/rules-unit-testing";
import { readFileSync } from "node:fs";

const env = await initializeTestEnvironment({
  projectId: "demo-rules-test",
  firestore: { rules: readFileSync("firestore.rules", "utf8") },
});

// client cannot credit its own wallet
const alice = env.authenticatedContext("alice").firestore();
await assertFails(alice.doc("users/alice/wallet/main").set({ coins: 1_000_000 }));

await env.withSecurityRulesDisabled(async ctx => {
  await ctx.firestore().doc("users/alice/wallet/main").set({ coins: 10 });
});
await assertSucceeds(alice.doc("users/alice/wallet/main").get());
await assertFails(env.authenticatedContext("bob").firestore().doc("users/alice/wallet/main").get());
await env.cleanup();
```
(Paths are illustrative; use the project's data model. A `demo-` project ID keeps the emulator from touching a real project.)

## 5. Cloud Functions: generation, runtime, config
- firebase-functions v7.0.0: drops Node 16 (minimum Node 18), TypeScript v5 targeting ES2022, removes the deprecated `functions.config()` API ("Use `params` module"), adds ESM support, and unhandled errors in async `onRequest` handlers now return 500 in the emulator [S28].
- Since v6.0.0 the root import is 2nd gen; 1st-gen code must import from `firebase-functions/v1`. Firebase CLI 13.29.0 (Dec 2024) made `nodejs22` the default runtime [S29].
- Runtime lifecycle per the firebase-tools source [S30]:

| Runtime | Deprecated | Decommissioned |
|---|---|---|
| nodejs18 | 2025-04-30 | 2025-10-30 |
| nodejs20 | 2026-04-30 | 2026-10-30 |
| nodejs22 | 2027-04-30 | 2028-10-31 ([S31] says 2027-10-31; unresolved conflict) |
| nodejs24 | 2028-04-30 | 2028-10-31 |

  Both sources agree Node 20 is decommissioned on 2026-10-30. Target Node 22 or 24; if a project pins Node 20, flag it in the handoff note as a dated risk.
- Config and secrets: `defineString`, `defineInt`, `defineBoolean` for non-secret params; `defineSecret(name)` "Declares a secret param, that will persist values only in Cloud Secret Manager"; `defineJsonSecret<T>()` for structured secrets [S32]. Binding the secret through the function's `secrets: [...]` option and reading `.value()` inside the handler is the standard usage but was not confirmed from source [S52, Unverified]; check the pinned version's docs.
- Money and auth paths in functions (synthesis [S49, S50]): verify the caller's auth in the handler; make the operation idempotent on a natural key (the store's transaction ID or purchase token); do reads and writes that must agree inside a Firestore transaction; return typed errors the client can map to player-facing states; log without personal data or tokens.
- Test functions on the emulator or as plain units with the store APIs mocked. Include the failure cases (bad signature, duplicate, pending, network error), not just the happy path.

## 6. Firebase Unity SDK (Unity section)
- Requires "Unity, version 2022 LTS or newer"; products include AI Logic, Analytics, App Check, Auth, Crashlytics, Realtime Database, Firestore, Cloud Functions, FCM, Remote Config and Cloud Storage; desktop is "only supported for development purposes" [S33]. Editor behaviour is therefore not proof of device behaviour.
- Recent releases: v13.17.0 (2026-09-17), v13.16.0 (2026-08-27), v13.14.0 (2026-07-17) [S34]. Do not upgrade the SDK inside a feature story; version bumps go through the unity-engineer skill and their own change.
- SDK callbacks can arrive off the main thread; marshal before touching engine objects (csharp-and-unity.md section 4).
- Config files (`google-services.json`, `GoogleService-Info.plist`) sit under `Assets/` [S42]. Whether they are committed is project policy; many projects keep them out of git and inject them in CI. Read the profile and `.gitignore` before adding one.

## 7. App Check
- The Firebase Unity SDK lists App Check among supported products [S33].
- Provider specifics (Play Integrity on Android, App Attest or DeviceCheck on iOS, a debug provider for the Editor) and the per-product enforcement toggle were not verified by the research [S52, Unverified]. Treat App Check as defence in depth, never as the only check on a money path: the function still verifies auth and the store payload.

## 8. Remote Config and Crashlytics
- Commonly recommended [S52, Unverified]: Remote Config is the feature-flag plane, with in-app defaults so the game works offline; anything that affects the economy also has a server-side flag the functions read, so a client cannot bypass a kill switch.
- Crashlytics on Android needs a keystore and the SHA-1 registered in the console; iOS needs Xcode 13.3.1+ [S33 for product list, S42 for setup]. IL2CPP symbol upload steps were not verified [S52].

## 9. Other backends
The research covered Firebase. For PlayFab, Nakama, Supabase or a custom server, the same rules hold: server-owned state is written only by the server, access rules are code with tests, secrets live in the platform's secret store, and every money path is idempotent. Take API facts from that platform's docs.
