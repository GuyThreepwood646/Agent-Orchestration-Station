# Receipts, wallets and secrets
What it is: the server-side purchase verification rules for Google Play and the App Store, the Unity IAP 5.x StoreKit 2 flow, a server-authoritative wallet design, a money-path test matrix, and secret handling.
When to read it: before any story that sells, grants, restores or refunds anything, touches a currency balance, or adds a credential.
Evidence quality: Google Play rules, Apple JWS fields, Apple's server library and the Unity IAP changelog Fetched; Unity's receipt-validation guidance Via search; the wallet design is Unverified synthesis [S49] of those sources.

## Contents
1. The principle
2. Google Play verification rules
3. Apple verification (StoreKit 2)
4. Unity IAP 5.x flow (Unity section)
5. Server-authoritative wallet (synthesis)
6. Money-path test matrix
7. Secrets and credentials
8. Scope and decisions

## 1. The principle
The client is in the attacker's hands. Anything that grants value (currency, unlocks, removal of ads, entitlements) is decided by a server that has verified the store's signed proof, and recorded so it cannot be granted twice. Since Unity IAP 5 moved to StoreKit 2, "CrossPlatformValidator is no longer used for receipt validation for Apple" [S39], and Google's security guidance has the backend verify the purchase token and acknowledge or consume it [S35], so neither store's current guidance leaves a recommended client-only path for a game that sells anything consumable or durable across devices. If a project has no backend, a purchase story that needs one is blocked on that decision (backend-firebase.md section 1).

## 2. Google Play verification rules
All from Google's billing security page [S35]:
- The client sends the `purchaseToken` to the backend. It is globally unique: use it as the database primary key (not `orderId`, which promo-code purchases lack) and reject duplicates.
- Verify with `purchases.products:get` for one-time products or `purchases.subscriptionsv2:get` for subscriptions.
- If the client set an obfuscated account or profile ID, check it matches the calling user.
- Handle `linkedPurchaseToken` (subscription upgrades and re-subscribes) by revoking the entitlement tied to the old token.
- Grant only when the purchase state is `PURCHASED`, never `PENDING`. Pending purchases are real (cash payments, family approval) and must show a "pending" state in the UI, not an error.
- Acknowledge or consume from the server: `purchases.products:consume` for consumables, `purchases.products:acknowledge` or `purchases.subscriptions:acknowledge` otherwise. Unacknowledged purchases are refunded automatically after 3 days.
- Refund illegitimate purchases explicitly with `orders:refund` and `revoke=true`; use Real-time Developer Notifications to watch for abuse and refunds.
- Deadline: new apps and updates must use Play Billing Library 8 or newer by 2026-08-31, with an extension available to 2026-11-01. Unity IAP 5.4.3 bundles Billing Library 9.0.0 [S39].
- The exact response schema (numeric purchase and acknowledgement states) was not fetched; read the API reference for the fields before coding the check.

## 3. Apple verification (StoreKit 2)
- A `JWSTransaction` is a JWS with header `alg: ES256` and an `x5c` certificate chain. Payload fields include `transactionId`, `originalTransactionId`, `productId`, `bundleId`, `purchaseDate`, `environment` (Sandbox or Production), `type`, `revocationDate`, `expiresDate`, `signedDate`. Verify the `x5c` chain up to Apple Root CA G3, verify the signature with the leaf certificate's key, then check the fields. StoreKit 2 needs iOS 15+ [S36].
- After the signature, check at least: `bundleId` is yours, `productId` is one you sell, `environment` matches the deployment (reject Sandbox in production unless the project allows review-time sandbox purchases, which is a product decision), `revocationDate` is absent, and `transactionId` has not been seen [S36; the check list is synthesis S49].
- The App Store Server API replaces the deprecated `verifyReceipt` and offers Get Transaction Info and Get Transaction History [S37].
- Use Apple's library rather than hand-rolling JWS checks: `@apple/app-store-server-library` (Node 16+; also Swift, Python, Java) provides an API client, notification handling, a receipt utility and a `SignedDataVerifier` constructed with Apple's root certificates, the environment, the bundle ID and (for production) the App Apple ID [S38].

## 4. Unity IAP 5.x flow (Unity section)
Facts [S39]: IAP 5.4.3 (2026-09-03), minimum Unity 2022.3. 5.0 moved to StoreKit 2 ("StoreKit 1 is no longer supported and iOS devices will require iOS 15.0 or later"); `jwsRepresentation` was added to `AppleOrderInfo`; `IPurchaseService.ConfirmPurchase` replaces the old confirmation call; `PendingOrder`, `ConfirmedOrder` and `FailedOrder` share an `Order` base.
Guidance [S40]: client-side Apple receipt validation is deprecated; send `pendingOrder.Info.Apple.jwsRepresentation` to your server, and confirm the pending order only after the server has validated it.

The flow, as a sequence the code and tests should mirror (synthesis [S49]):
1. Player taps buy; Presentation calls an Application use case through a purchase port.
2. The store returns a pending order. Keep it pending; show a "verifying" state.
3. The adapter sends the proof (Apple JWS or Google purchase token, plus product ID) to the server function, authenticated as the player.
4. The server verifies with the store, records the transaction keyed by `transactionId` or `purchaseToken`, and credits the wallet in one transaction; for Google it acknowledges or consumes.
5. On success the client calls `ConfirmPurchase`; on a duplicate the server returns the original result (idempotent), and the client still confirms.
6. On a network failure the order stays pending; the store redelivers it on next launch, and step 3 repeats safely because the server is idempotent.
7. The UI reads the balance from the server-owned document; it never adds locally.

## 5. Server-authoritative wallet (synthesis)
All [S49, Unverified], built from [S35]–[S40]:
- The client never writes a balance. Rules deny client writes to wallet and purchase documents entirely (backend-firebase.md section 3).
- A callable function with Auth (and App Check where available) verifies the payload and credits inside a Firestore transaction that also writes the purchase record, so a crash between the two cannot double-credit or lose a credit.
- Spending currency is also a server operation if the currency can be bought, because a client-side spend can be replayed or skipped.
- Keep an append-only ledger of grants and spends next to the balance; it is what support needs for refunds and what you need to audit a bug.
- Refunds and revocations (Google RTDN, Apple notifications) debit or revoke through the same ledger.

## 6. Money-path test matrix
Minimum rows for any story that grants value. Each row is a server test (emulator or unit with mocked store) unless marked.
| Case | Expected |
|---|---|
| Valid purchase, first time | credited once; recorded; acknowledged (Google) |
| Same token or transaction ID sent twice | second call credits nothing, returns the first result |
| Concurrent duplicate calls | exactly one credit (transaction) |
| Google `PENDING` | no credit; client shows pending |
| Invalid or tampered signature / unknown token | rejected; nothing written |
| Wrong `bundleId` / package name / unknown product | rejected |
| Sandbox proof against production config | per the project's policy, tested explicitly |
| Revoked or refunded transaction | no credit; existing credit revoked through the ledger |
| Obfuscated account ID mismatch | rejected |
| Unauthenticated caller | rejected |
| Network drop after server credit, before client confirm | redelivery credits nothing extra; client confirms |
| Client attempts a direct wallet write | fails (rules test) |
| Real sandbox purchase on a device | manual; record the result or record it as a known gap |

## 7. Secrets and credentials
- Server secrets (store service-account keys, API keys) go in Cloud Secret Manager via `defineSecret` [S32]; `functions.config()` is gone in v7 [S28].
- CI secrets: Unity licence (`UNITY_LICENSE` / `UNITY_SERIAL`, `UNITY_EMAIL`, `UNITY_PASSWORD`) [S22] and Android signing (`androidKeystoreBase64` and friends) [S21] live in the CI provider's secret store.
- Never commit keystores, licence files, service-account JSON, or anything the project's rules name (read CLAUDE.md, AGENTS.md and `.gitignore`). Before handing off, scan your diff for key-shaped strings, `.json` credential files, `.keystore`/`.jks`, `.ulf`, and `.p8`/`.p12` files.
- Never log purchase tokens, JWS payloads in full, or personal data.

## 8. Scope and decisions
Store listings, product IDs in the console, tax and banking are operator work. When a story depends on them (a product ID must exist, a service account must be granted access), list it as an operator prerequisite in the handoff note and the known-gaps file; do not mark the story done on the strength of mocked tests alone if the story's definition of done includes a sandbox purchase.
