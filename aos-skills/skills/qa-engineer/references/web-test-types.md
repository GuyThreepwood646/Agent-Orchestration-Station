# Web test types: what to hunt and how

What this is: the web layer on top of the general QA method in SKILL.md: browsers and viewports, keyboard and screen-reader passes, accessibility scans, slow and failed network, offline, auth and session expiry, forms, deep links and the back button, concurrent tabs, data edge cases, console errors, and end-to-end tests with Playwright.
When to read it: when choosing matrix columns for a browser UI (SKILL.md step 2), when a charter needs concrete checks, and at step 5 when proposing browser tests.
Evidence quality: the WCAG 2.2 recommendation and the Playwright docs are primary sources; the specific thresholds below are working defaults of this skill, not standards, and are marked as such. See sources.md.

## Contents
1. Browsers and viewports
2. Keyboard-only and screen-reader passes
3. Accessibility scans
4. Slow and failed network
5. Offline and reconnect
6. Auth and session expiry
7. Forms and validation
8. Deep links and the back button
9. Two tabs and concurrency
10. Data edge cases
11. Console and network errors
12. End-to-end tests with Playwright
13. Evidence at named viewports

---

## 1. Browsers and viewports

Pick the browsers your users use, from analytics if the project has them, otherwise the current evergreen set (Chromium, Firefox, WebKit). Test the main flows in each; run the full matrix only in the lowest-risk rows.

Viewports to cover (working set, name them in the report):
- phone portrait 390x844, phone landscape 844x390;
- tablet portrait 768x1024;
- laptop 1280x800;
- wide desktop 1920x1080;
- zoomed: 200% browser zoom at 1280 wide, and 400% at 320 wide (reflow check).

Hunt: layout breaks, overflow and hidden controls, sticky headers covering content, touch targets too small to tap, text clipped in buttons, and a menu that opens but cannot be closed at a given width.

## 2. Keyboard-only and screen-reader passes

Keyboard pass, every interactive row: Tab reaches every control in a sensible order; focus is visible at all times; Enter and Space activate; Escape closes dialogs and returns focus to the trigger; no keyboard trap outside a deliberate modal. Keep the mouse unplugged for the whole pass.

Screen-reader pass: run one flow with a screen reader (NVDA or VoiceOver) per major surface. Check that each control has a name and role, that errors are announced, that dynamic updates (toasts, counts) are announced once, and that headings give the page structure. Record what was said, not what you expected.

Reference criteria: WCAG 2.2 [S69]. Keyboard (2.1.1), focus visible (2.4.7), focus not obscured (2.4.11), name, role, value (4.1.2) and status messages (4.1.3) are the usual failures.

## 3. Accessibility scans

Run an automated engine (axe-core [S71] or the project's own tool) on every row's main state, and on the open state of every dialog and menu. Automated scans miss many accessibility problems, so they are the start of the pass, not its end: confirm every scan result by hand before it becomes a finding, and let the keyboard and screen-reader passes cover what a scan cannot see.

Also check colour contrast (WCAG 1.4.3 for text, 1.4.11 for controls), zoom to 200% without loss, reduced-motion preference respected, and no information carried by colour alone.

## 4. Slow and failed network

Use the browser's network throttling (Slow 3G profile, or a custom 1.5 Mbps / 400 ms latency profile) and block single requests to check failure states.

Hunt:
- spinners that never resolve, or resolve to a blank page;
- double submission when the user clicks again during a slow request;
- an error that replaces the whole page instead of the one panel;
- a failed request with no retry, or a retry that duplicates a write;
- timeouts with no message to the user.

Working default: any action taking more than 2 seconds shows progress; any action failing shows a message that says what to do next.

## 5. Offline and reconnect

Go offline (DevTools offline mode) at four moments: before the page loads, during a form fill, during a submit, and after success. Reconnect and check the state.

Hunt: unsaved input lost on reload, a queued action sent twice, a stale page shown as current, a stuck "offline" banner after reconnect, and a service worker serving old assets (if the app has one).

## 6. Auth and session expiry

Cases to run per protected row:
- sign in, then expire the session (clear cookies or wait out the timeout) and act: the user is sent to sign-in and returns to the same place after;
- sign in on two browsers, sign out in one, act in the other;
- a deep link to a protected page while signed out: sign in, then land on the link;
- password reset and sign-in links that are used twice, and links after expiry;
- roles: a user without the right role cannot reach a page by URL or by an API call the page makes.

Never type real credentials. Use test accounts from the project's fixtures or the test environment.

## 7. Forms and validation

Per form: required fields, a blank submit, each field at its minimum and maximum length, one character over, whitespace-only, leading and trailing spaces, paste with formatting, autofill, and a submit by Enter from each field.

Check errors are shown next to the field, the focus moves to the first error, the error is announced (see section 2), the form keeps input after a failed submit, and a success state is shown once.

Working defaults (check against the spec first): text fields accept at least 255 characters without truncation or silent loss.

## 8. Deep links and the back button

Open each main route directly by URL, with and without a query string, and with a trailing slash. Check the page renders and the title is right.

Then move: browser back and forward through every multi-step flow; back after a successful submit (it must not resubmit); back out of a dialog opened by a route; a refresh in the middle of a wizard (state kept or a clear restart); a link to a filtered list, then back, and the filters are still there.

## 9. Two tabs and concurrency

Open the same account in two tabs. Edit the same record in both, save in one, then save in the other: the app must detect the conflict, merge, or say which save won. Log out in one tab and act in the other. Change the language or theme in one tab and reload the other.

Hunt: lost updates, silent overwrites, stale lists after a create in the other tab, and duplicate records from a double click across tabs.

## 10. Data edge cases

Per list and form field:
- empty state: a list with no items, a search with no results, a new account;
- one item, and a count where pagination starts (for example 20, 21, 100);
- huge input: a 10,000-character text, a file at the upload limit and one byte over;
- unicode: accents, combining characters, emoji, right-to-left text, CJK, a name with an apostrophe, and a string made of only spaces;
- numbers: zero, negative, decimal separators by locale, very large values;
- dates and time zones: a date at midnight in UTC+14 and UTC-12, the day a daylight-saving change happens, leap day, and a date entered in one zone and shown in another.

Oracle for each: the spec, the locale rules, or the same data shown on another screen.

## 11. Console and network errors

Keep the console open through every charter. Any uncaught exception, failed request (4xx or 5xx that the user sees, or one they do not), deprecation warning that names a broken future, or mixed-content warning is a candidate finding. Record the request URL, status and response body (redacted). A console error that the user cannot see is still a finding under the Product oracle, at a lower severity unless it hides a failure.

## 12. End-to-end tests with Playwright

Propose browser tests with Playwright [S70] unless the project uses another tool. Rules for the proposals:
- **Stable selectors.** Prefer role and accessible name (`getByRole`, `getByLabel`), then test IDs the project already uses. Avoid CSS class names and deep XPath. [S70]
- **No fixed sleeps.** Wait for a condition: a visible element, a response, a URL. Never `waitForTimeout` in a proposal. [S70]
- **Auto-waiting assertions.** Use web-first assertions (`expect(locator).toBeVisible()`), which retry, rather than reading values once.
- **One flow per test.** Each test starts from a known state (its own account or a reset fixture) and checks one user flow. Shared state between tests makes failures hard to read.
- **Fail-first.** Each proposal says which assertion fails on the current build; if you cannot say, the test is not yet a finding's proof.
- **Traces on failure.** Enable traces and screenshots on failure so a CI failure can be replayed.
- **Canvas and WebGL content** has no DOM; drive it by coordinates and use visual comparison with a tolerance, not exact pixels [S66][S67].

## 13. Evidence at named viewports

Save evidence as screenshots at a named viewport (for example `checkout-390x844-phone.png`), with the browser name and build ID in the report next to each image. Full-page captures for layouts; a single-state capture for each finding. For a keyboard or screen-reader finding, record the sequence of focused elements or the spoken output as text, because a picture cannot show focus order or speech.
