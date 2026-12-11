# Review, commits and definition of done
What it is: the code-review standard and comment style, a stack review checklist, Conventional Commits, hooks for finding the project's definition of done and story record, and templates for the story update and the review handoff note.
When to read it: at the end of implementation (self-review and handoff), when asked to review someone else's change, and when writing a commit message.
Evidence quality: Google eng-practices and Conventional Commits Fetched; senior-reviewer emphasis Via search; the stack checklist and generic definition of done are Unverified synthesis [S50] that the project's own rules override.

## Contents
1. The standard
2. What to look for
3. Writing review comments
4. Stack-specific checklist (self-review and review)
5. Definition of done: find the project's, then fall back
6. Updating the story record
7. The handoff note
8. Commit messages
9. Reviewing someone else's change

## 1. The standard
- "reviewers should favor approving a CL once it is in a state where it definitely improves the overall code health of the system being worked on, even if the CL isn't perfect." "there is no such thing as 'perfect' code—there is only better code." [S43]
- Technical facts and data override opinions; the style guide is authoritative on style; when no rule applies, be consistent with existing code [S43].
- Do not let a change sit because author and reviewer disagree; escalate to whoever owns the decision [S43].

## 2. What to look for
From Google's list [S44], in the order a senior reviewer weighs them:
- Design: does this change belong here, or in another layer or library?
- Functionality: does it do what the story says, for players as well as for callers? Think about edge cases and concurrency.
- Complexity: "'Too complex' usually means 'can't be understood quickly by code readers'". Watch for speculative generality.
- Tests: "Tests should be added in the same CL as the production code unless the CL is handling an emergency." Would the tests fail if the code broke?
- Naming, comments (why, not what), style (`Nit:` for preferences), consistency, documentation.
- Every line assigned to you; the context of the whole file; "Don't accept CLs that degrade the code health of the system."
- Good things: say what was done well.
Senior emphasis [S46, practitioner opinion]: invariants the system depends on; failure paths over happy paths (timeouts, null external data, a transaction with no rollback, async with no error boundary); blast radius and whether a flag or staged rollout limits it; races and deadlocks. "The best reviewers ask fewer questions, not more": skim for intent and scope, then go deep on correctness, coupling and edge cases.

## 3. Writing review comments
From Google [S45]:
- Comment on the code, never on the developer.
- Explain why; point to the rule, the doc or the failing case.
- "it is the developer's responsibility to fix a CL, not the reviewer's": describe the problem and, where it helps, a direction; do not rewrite it for them.
- Label severity: `Nit:` (minor, optional), `Optional:` or `Consider:`, `FYI:`. Unlabelled comments are blocking.
- "Explanations written only in the code review tool are not helpful to future code readers": if the author has to explain the code in the review, ask for the code or a comment to say it instead.

## 4. Stack checklist (self-review and review)
Synthesis [S50, Unverified]; tick every line or write why it does not apply.
1. Layering: no framework, engine or SDK imports in Domain; adapters sit behind ports; no new outward dependency (architecture-and-testing.md section 1).
2. Concurrency: no blocking on pending async work; fire-and-forget handlers wrapped so failures are logged; no locks held across awaits; SDK or service callbacks marshalled to the thread that owns the state (csharp-and-unity.md section 4 for C# and Unity).
3. Hot paths free of avoidable allocation: per-frame game code (csharp-and-unity.md section 6); request handlers as the profiler shows.
4. Determinism: randomness and time injected in rules code; seeds logged in failing tests.
5. Every AC has a test that would fail without the change, in the framework the folder uses; no framework mixing; no package added to make a test compile.
6. Failure paths tested: network error, auth missing, duplicate, pending, invalid input.
7. Backend: each new collection or table has access rules and their tests; no client write to server-owned records; money paths idempotent on the provider's key; secrets via the platform secret store (backend-firebase.md, receipts-and-security.md).
8. Wiring: UI controls bound, routes or handlers registered, DI registrations or installers updated, config keys set. A test seam that nothing calls never reaches a user. Games: serialized fields and build-list scenes (game-client.md section 1).
9. User-facing text follows the project's voice doc (hand the copy to its owner, or narrative-designer in a game, if unsure) and uses the project's string or localization mechanism.
10. No secrets, generated folders, recovery folders, tool state or anything else the project forbids in the diff.
11. Scope: nothing outside the story's AC and scope boundary; drift noticed is noted, not fixed silently.
12. Records: story file, status tracker and deferred-work file updated the way the project does it; commit message follows the project's convention.

## 5. Definition of done: find the project's, then fall back
Every project defines "done" differently, and the project's definition is the one that counts. Look in this order and write down what you found in the plan:
| Fact | Where to look |
|---|---|
| Gate command(s) and baseline counts | profile "Tests and gates"; CLAUDE.md / AGENTS.md; CI config; the gate script the profile names |
| Test policy (framework per folder, fail-first, naming) | CLAUDE.md / AGENTS.md; the story template's test section; a sibling test |
| Story template and record sections | the most recent story marked done; a template file in the planning folder |
| Status values and tracker file | profile "Source of truth"; a sprint or status file; the issue tracker |
| Extra done rules (device or Editor verification, wiring checks, design review, screenshots) | CLAUDE.md / AGENTS.md; the story template; the profile |
| Known-gaps / deferred-work file | profile "known gaps" |
| Forbidden paths and files | CLAUDE.md / AGENTS.md; `.gitignore` |
| Commit and branch rules | CONTRIBUTING, CLAUDE.md, recent `git log` |
If a fact is missing from the profile but present elsewhere, use it and suggest adding it to the profile (game-playtest-harness owns the profile).

Fallback definition of done when the project has none [S50, Unverified]: every AC has a passing test or an explicit, recorded manual check; the full gate is green with counts reported; wiring done or the gap recorded in the known-gaps file; access-rule and backend tests green if the backend changed; no secrets in the diff; story record and status tracker updated; handed to review. A green gate is necessary, not sufficient: if the story adds a user-facing control and nothing reaches it, it is not done.

## 6. Updating the story record
Use the project's own shape; copy the section headings from the latest completed story. Typical sections and what to put in them:
- Status: move it only to the state the project allows an implementer to set (often "review", not "done"; many projects reserve "done" for after review and any manual verification).
- Tasks: tick only the boxes you finished; leave the others unticked with a one-line reason.
- Implementer or agent record: model or author, debug log references (commands run and where output lives), completion notes (one line per AC with the proving test name and its fail-first result), and the full file list (added, modified, deleted).
- Review findings, if the project records them in the story: leave to the reviewer.
- Deferred items: one line each, in the project's deferred-work file under a heading that names this story and today's date.

## 7. The handoff note
What the reviewer receives (in the pull request description or the tracker, as the project does it):
```markdown
## <story id and title>
Summary: <two sentences: what changed for the player and in which layers>

### AC trace
| AC | Proved by | Fail-first seen | Status |
|---|---|---|---|
| 1 <short> | `Tests/.../Foo_Bar_Baz` | yes: expected 2, got 0 | done |
| 3 <short> | manual: device sandbox purchase | n/a | deferred (known-gaps entry) |

### Gate
<exact commands> → <pass/fail counts per suite; baseline was N>

### Deviations and decisions
<anything that differs from the story or architecture doc, with the reason>

### Not done / deferred
<each item and where it is recorded>

### Risk
<blast radius, flags, migration or rollback notes; dated risks such as a runtime end-of-life>

### Review focus
<the two or three places you most want a second pair of eyes>
```

## 8. Commit messages
If the project follows Conventional Commits 1.0.0 (check `git log` and CONTRIBUTING) [S41]:
- `<type>[optional scope]: <description>`, then an optional body and footers.
- `feat` maps to a MINOR release, `fix` to PATCH; `!` before the colon or a `BREAKING CHANGE:` footer maps to MAJOR.
- Other common types: `build`, `chore`, `ci`, `docs`, `style`, `refactor`, `perf`, `test`.
- Example: `feat(api): verify webhook signatures before crediting an order`.
Add any trailer lines the project or environment requires, and reference the story ID the way recent commits do.

## 9. Reviewing someone else's change
1. Read the story and AC first, so you review against intent, not against the diff's own claims.
2. Skim the whole change for scope and design; stop early if the design is wrong, because line comments on a wrong design waste both sides' time [S44].
3. Run the gate yourself if you can; read the tests before the implementation and ask whether each would fail without the change.
4. Walk section 4 of this file.
5. Write comments per section 3, labelled; summarise with a clear verdict (approve, approve with nits, request changes) and the blocking items listed.
