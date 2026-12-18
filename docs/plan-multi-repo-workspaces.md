# Plan: workspaces across several repositories, contracts, pushing, and Local Mode

Date: 2026-12-17. Status: Phases 1 to 7 built and merged. Revised twice the same day after the owner's answers
(see Decisions).

## Status

Phases 1 to 7 were built and merged on 2026-12-17. Phases 1 to 3 (Local Mode, pushing and syncing, the
project survey and contracts) cover a single repository. Phases 4 and 5 add workspaces, the combined view,
and one orchestrator with cross-repository links. Phase 6 adds landing change sets together. Phase 7 adds
the workspace totals, Telegram support, these docs and the two-member end-to-end test.

Where the built code differs from this plan:

- The snapshot is a commit object made with a private temporary index (`git_ops.snapshot`), not
  `git stash create`. Untracked files that are not ignored are part of it, so no `copy_in` step carries
  new files over.
- A batch removes each applied item's worktree at once; the item's patch stays until Mark ticket done.
- Nothing reads your commits. Items stay `applied` until you press Mark ticket done, which sets them to
  `merged` (the plan said AOS would see the commit itself).
- Dropped and reverted items go back to review.
- The Ticket summary has no workspace totals and no warning about files AOS is about to change (plan
  risk 5); neither is built.
- Sync defaults to `off` even when `push` is on (`remote` in `aos/config.py`). The plan made
  `before-batch` the default with push; a person turns sync on, so nothing is fetched unasked.
- The push ask card shows whenever the base branch is ahead of the remote and the card was not dismissed
  for that head, not only after each landing. Not now hides it for that head.
- Sync skips the batch's fetch when it fails (offline, signed out) and the batch runs on the local base;
  the plan did not say so.
- Drift is a note: a `DRIFT #id` line in the batch log and on the item's notes. It is not a Needs you card
  and does not hold the batch.
- Contract docs are updated from a `## Contract <name>` section in the implementer's report, which AOS
  writes to the doc when the item merges. The plan had the implementer update the doc in the same item.
  Agents cannot write under `.aos`, so the section is the only route. The reviewer is told to send back a
  change that lacks the section; AOS does not check the reviewer did.
- The plan check asks the orchestrator once more, in the same conversation, when the plan breaks a
  `with-users` rule. If the second plan still breaks it, AOS keeps the plan, adds a contract warning to
  each item's notes and shows a warning. The plan said the plan is sent back.
- An item that claims an `approve` contract waits with a Needs you card (Approve, Refuse, Details).
  Refuse cancels the item. Work without me does not approve these.
- Survey guidance is always listed by path ("Read before you start"). The plan had it pasted when short.
  Only the Conventions section is pasted, cut to 1,200 characters.
- The survey's suggested settings: `test_command` replaces the config value; `packs` and `copy_files` only
  add to it. Apply is by hand; Work without me leaves the card for you.
- Candidate contracts on Needs you offer Accept all and Dismiss. Editing an accepted contract is in
  Settings, not on the card.
- A stale survey is not re-run by Work without me, and the re-survey does not flag a contract doc that no
  longer matches the code. Only the first-open survey runs unasked.
- A workspace's orchestrator lives in a host member: the first open working member. A workspace plan needs
  every working member open, each with its own role.
- A dependent waits until its dependency's latest attempt is ready, merging, held or done. A cancelled
  dependency stops it with a message that names it.
- Change set ids are stored on each member's work items (`change_set`). `depends_on_external` holds
  `{member, item}` pairs.
- Workspace-wide rule proposals go to the host member's rules, since workspace rules have no approval
  screen yet.
- A `## Contract <name>` section for a workspace contract goes to the member's records when its doc is
  `role:records/...`, else to the workspace's records. It is written to a member's records only while that
  member's engine is open.
- Goal runs and the deadlock consult cover every member's items.

Phase 6 is built and merged: landing change sets together (the integration check, the partial-landing
hold, pushing a set together, and the Local Mode version: apply per member, revert all).

Phase 7 is built and merged: workspace totals in Reports (`aos/wsreports.py`, `GET /api/workspace/reports`),
Telegram workspace support (`aos/telegram.py`), these docs (`docs/workspaces.md`, the README highlight), and
the two-member end-to-end test (`tests/test_workspace_e2e.py`, with `AOS_TEST_PLAN=two-member` in
`tests/fake_orchestrator.py`).

Known gaps, recorded for later:

- Closing the host while the workspace stays open is untested.
- Workspace rule proposals go to the host's rules.
- A non-host member's epic and new-chapter settings are ignored while it is a member.
- `plan_warn` has no test.
- Member contract docs are written only while that member's engine is open.
- Reading another member's worktree is untested with a real agent.
- A held change-set mate starting is untested in Local Mode.
- Hold hides the landing card for 24 hours.
- A closed working member blocks all set landing.
- The one integration-check retry before a set is sent back (Risks item 3) is not implemented: a failed
  check sends the set back at once (`aos/setlanding.py`, `_land` and `_send_back`).
- In workspace Reports, sets sent back before set checks were recorded count as test failures.
- On Telegram, Retry on a workspace card runs in the poll loop and can block it while a set lands.
- Older member cards on Telegram, such as review_stuck, have no decline button.
- The workspace map and candidate cards are on the dashboard only.

The docs for the built phases were written from the code: the Local Mode section of
`docs/how-it-works.md`, the sections on pushing and syncing, the project survey and contracts there, their
entries in `docs/configuration.md` and `docs/safety.md`, and the README highlights.

## Decisions taken (2026-12-17)

1. **Linked changes land together; independent changes land in any order.** Changes in different
   repositories that rely on each other form a change set that lands as one, in both committed mode and
   Local Mode. Everything else lands per repository as soon as it passes, in whatever order.
2. **Local Mode is for one-off ticket work in your existing checkouts.** AOS does the work and leaves the
   result as uncommitted changes in the repository folders you already use, so you review it in your IDE
   and commit it with your usual process. AOS's own temporary worktrees and a snapshot object inside
   `.git` are acceptable; nothing may be committed to your branches.
3. **Pushing is a setting, off in Local Mode.** In committed mode you can choose to have AOS push what
   lands and keep its base branches in step with the remote (off, ask each time, or automatic). In Local
   Mode nothing is pushed: AOS has no commits to push, and the one push in the code today
   (`aos/remote.py`, sending a batch to your own SSH test machine) is turned off there.
4. **Contracts stay, as a lasting part of the design, not only for first ingestion.** A contract is
   anything other work relies on staying as it is: an API, shared types, a locked spec, design tokens,
   golden test values. They guide planning, briefs, review and landing for as long as the project runs,
   in single repositories as well as workspaces. Since the current projects have no contract files yet,
   a project survey agent finds the implied ones and proposes them, and also maps structure, frameworks,
   conventions and existing guidance files so later agents work inside that framework.
5. **Reference members are in, as a small addition.** A workspace may include a repository AOS reads but
   never changes (a vendor SDK, another team's service). The reasons are under "Members".
6. **Local Mode always uses worktrees,** even for a single-item ticket. Agents never edit your checkout
   directly: you stay free to edit while a ticket runs, and a rejected attempt never needs undoing in your
   files. Accepted work is applied to your checkout only after review and tests.

## Why

A product is often several repositories: a UI, a backend, and integrations. A goal like "let players
rename their save" needs a backend endpoint and a UI screen, and the two only make sense together.

AOS can already open several repositories at once, but each one is an island:

1. **One engine per repository.** `App.open` (`aos/app.py`) makes an `Engine` per folder, each with its
   own `.aos/config.json`, `state.db`, records, orchestrator conversation, batch and test command. They
   share only the machine budget (`peers` in `Engine.__init__`).
2. **Plans see one repository.** `_plan_body` gives the orchestrator `repo_overview` of `self.repo` only.
3. **Dependencies stop at the repository edge.** `depends_on` holds ids in this repository's `state.db`.
4. **Agents work blind to their neighbours.** The guard allows reads outside the worktree, but nothing
   tells an agent where the other repositories are or which version of them to work against.
5. **Each merge is tested alone,** so nothing runs the UI against the backend change it needs.
6. **The dashboard, chat and phone pick one repository** (`repo` query parameter in `aos/server.py`).
7. **Nothing reads a project's own guidance in a general way.** The design brief is for games only, and
   a project's `CLAUDE.md` reaches Claude sessions only; Codex, Antigravity and Ollama sessions never see
   it, and no one tells the planner which conventions or docs the project already has.

Separately, AOS always commits and merges: every item's work is a commit on its own branch, and a passing
batch fast-forwards your branch. That is wrong for quick ticket work where you want to review and commit
everything yourself.

## The approach: a workspace above the engines

Each member repository keeps its own `Engine`, worktrees, claims, review, batch, tests and reports. A new
`Workspace` object owns what spans repositories: the goal, the plan, the orchestrator conversation,
cross-repository links, landing change sets, and the combined view. A repository opened on its own
behaves exactly as now.

The alternative, one engine over many repositories, means a `repo` column on every item, claim, worktree,
batch and report row and reworking most of `engine.py` (8,000 lines that assume `self.repo`) for the
same result.

## Design

### What a workspace is

A workspace is a folder, by default `<parent of the first member>/<name>.aos-workspace` (you can pick
another when creating it), holding:

- `workspace.json`: members and settings. Trusted like a repository config: a change made outside AOS
  asks for trust again before its commands run.
- `state.db`: workspace goals, cross-repository links, change sets and integration check history.
- `records/`: the workspace orchestrator's records (its own private git repository, as
  `aos/records.py` does now), including the survey's `MAP.md`.
- `logs/`.

```json
{
  "name": "Savegame",
  "local_mode": false,
  "members": [
    {"path": "F:/Projects/savegame-api", "role": "backend", "about": "REST API, Postgres"},
    {"path": "F:/Projects/savegame-web", "role": "ui",      "about": "React client"},
    {"path": "F:/Projects/payments-sdk", "role": "integration", "reference": true}
  ],
  "integration": {
    "start": [{"member": "backend", "command": "npm run dev", "ready": "http://127.0.0.1:{port}/health"}],
    "test":  {"member": "ui", "command": "npm run test:e2e", "env": {"API_URL": "http://127.0.0.1:{backend.port}"}}
  }
}
```

### Members

A **working member** is an ordinary AOS repository with its own `.aos/config.json` (base branch, test
command, packs, routing, worktree setup). Opening the workspace opens its engine or reuses an open one.
A repository belongs to one workspace at a time.

A **reference member** (`"reference": true`) gets no engine, no `.aos` folder, no items and no worktrees.
AOS never writes to it. The survey maps it, the planner sees its map, and briefs list its path for
reading. It is worth having because the "other integrations" a product leans on are often repositories
you do not own or do not want AOS changing, and without it agents guess at those APIs. It costs little:
it is context only, built from the same survey and brief code as working members.

### The project survey

A new report task type, `survey`, on a cheap model, that reads and writes nothing in the repository
itself. It runs:

- when a repository or workspace is first opened (offered in Needs you, run without asking in away mode);
- on request from the dashboard or chat;
- when it is stale: the planner is told its age and the number of commits since, and offers a re-run.

For each repository it writes `.aos/records/PROJECT.md` (for a reference member, into the workspace
records):

1. Layout: the main folders and what lives in them; languages, frameworks and versions.
2. How to build, run and test, with the exact commands, and whether they match `test_command`.
3. Conventions seen in the code: naming, structure, error handling, test style, formatting tools.
4. Existing guidance files, each with a one-line summary and which kinds of work should read it:
   `README`, `CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING`, `.cursorrules`, `docs/`, decision records,
   `.editorconfig`, lint configs.
5. Suggested settings: test command, packs, worktree setup files, shown in Needs you for you to accept.

6. Candidate contracts in this repository (see Contracts below), with the evidence for each.

For a workspace it also writes `MAP.md`: how the members talk to each other. HTTP routes the UI calls and
where the backend defines them, shared packages, environment variables one member reads from another,
queues or webhooks, and generated clients. Each of these becomes a candidate contract between members.

How the results are used, following the rule that context goes only to the sessions that need it:

- The planner always gets the survey summary of each member and `MAP.md`.
- Each implementer and reviewer gets the conventions and the guidance files tagged for its task type,
  pasted when short and listed by path when long. This is how non-Claude agents learn what a `CLAUDE.md`
  says.
- Candidate contracts go to Needs you for you to accept, edit or drop; accepted ones become contracts.

The survey is useful without workspaces, so it ships before them.

### Contracts

A contract is something other work depends on staying as it is. It lives in `contracts.json` (in
`.aos/` for a single repository, in the workspace folder for contracts between members), each entry:

```json
{"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["ui"],
 "files": ["src/routes/saves.ts"], "doc": "records/contracts/save-api.md",
 "change": "with-users"}
```

- **Kinds.** `api` (HTTP, GraphQL, RPC), `types` (a shared package or generated client), `schema`
  (database, file or message format), `spec` (a locked design spec, as the game-mechanics-designer skill
  already describes), `tokens` (design tokens), `golden` (tests whose values others rely on), `env`
  (variables one part sets and another reads). New kinds need no code: the kind is a label for briefs.
- **Files and doc.** `files` are where the contract is defined. When the project has no single file that
  states it (the case today: routes defined in code, called from the UI), the survey writes `doc`, a
  short description of the contract in the records, kept in step by the rule below.
- **Owner and users.** A member (or, in a single repository, a folder) that defines it, and those that
  depend on it.
- **`change`.** `with-users`: a change must come with matching items in every user (the default for
  `api`, `types`, `schema`, `env`). `approve`: a change waits for your approval, like a protected file
  (the default for `spec`, `tokens`, `golden`). `free`: tracked for context only.

How AOS uses them, for as long as the project runs:

1. **Planning.** The planner sees the contracts. An item whose claim touches a contract's files must, for
   `with-users`, come with items in every user, linked into one change set; the plan checker sends back a
   plan that misses one. For `approve`, the item is marked as needing your approval before it starts.
2. **Briefs.** An item that touches a contract gets its doc and its users; an item in a user gets the
   doc, so it reads the contract rather than the other repository's internals. Items touching no contract
   get nothing (target context).
3. **Review.** The reviewer of a contract change sees the users' items and is asked whether the change
   and its users agree, and whether the doc was updated.
4. **Landing.** Items joined through a `with-users` contract are a change set and land together, after
   the integration check.
5. **Keeping docs true.** An accepted change to a contract's files must update its doc in the same item;
   the reviewer sends it back otherwise. The survey's re-run flags a doc that no longer matches the code.
6. **Drift.** Each batch compares the contract files' diff against the declared contracts; a change
   outside any planned contract item shows in the batch log and Needs you instead of passing silently.

Contracts work in a single repository too: a library's public API, a locked spec, the design tokens.

### One orchestrator for the workspace

While a repository is a working member, its engine hands orchestrator work to the workspace:

- **Plans.** One prompt with each member's role, survey summary, `repo_overview` (budget split between
  members, in line with `plan-orchestrator-prompt-size.md`) and records summary, plus `MAP.md` and the
  contracts. Each item
  gets a `member` field; the workspace creates it in that member's engine through `create_item` and keeps
  the link.
- **Consults and chat** go to the workspace's chapter conversation, so a consult about a failing UI item
  sees the backend change it needs. The workspace holds the one `orch_lock`.
- **Records.** Lessons about one member go to its records; lessons about how members fit together go to
  the workspace records.

Each member's own chapter and records stay and come back into use if it leaves the workspace.

### Cross-repository links and change sets

`depends_on` keeps meaning ids in the same repository. A new `depends_on_external` holds `{member, item}`
pairs. Items joined by external links or by a `with-users` contract, directly or through others, form a
**change set**.

- **Starting.** A dependent item waits until its dependency is accepted by review, not merged. Its brief
  points at the dependency's worktree (read-only) and lists the files it changed, so the UI agent reads and
  runs against the real new endpoint. `_dep_wait` and the scheduler ask the workspace about external
  dependencies.
- **Landing.** A change set lands when every item in it is accepted and the integration check passes
  (below). Items in no change set land through their own repository's batches as now, in any order.
- **Planning.** The plan checker refuses a cycle across members, as `_infer_plan_deps` does inside one.

### Landing a change set

1. Each member's batch merges and tests as now in its integration worktree. A batch that holds items of a
   change set does not move its base branch yet; its other items land as usual.
2. When every member holding part of the set has passed, the workspace starts the `integration.start`
   services from those integration worktrees on ports from `wtsetup` and runs `integration.test`.
   A workspace with no integration settings skips this step and relies on each member's own tests.
3. On a pass, every member's base branch moves forward. On a failure, the whole set goes back with the
   integration log in each send-back; the set's items are bisected together, not split across members.

Moving several branches cannot be atomic. If one member cannot move after another has (untracked files in
the way, which `held_untracked` already handles), the workspace holds the rest and shows the exact state
in Needs you. AOS never rewrites a branch it has already moved.

### Pushing and keeping up with the remote (committed mode)

A `remote` setting per repository, set for every member from the workspace page:

```json
"remote": {"name": "origin", "push": "off", "sync": "before-batch"}
```

- **`push`**: `off` (the default, as today), `ask` (a Push button and a Needs you card after each landing,
  showing what will go up), or `auto` (pushed right after each landing). Only the base branch is pushed,
  always as a fast-forward: AOS never force-pushes, never pushes item branches, and never deletes remote
  branches. Agents stay unable to push (`aos/guard.py`); only the engine does, after a landing.
- **Change sets push together**: once a set has landed in every member, each member is pushed in turn.
  If one push is refused, the rest wait and Needs you shows which members are up and which are not.
- **`sync`**: `off`, or `before-batch` (the default when `push` is on): fetch, and if the remote base
  branch moved ahead, fast-forward the local base before the batch merges, so work lands on what everyone
  else has. If the local and remote branches have diverged, the batch holds and asks; AOS does not
  rebase or merge your remote history by itself. New worktrees are cut from the synced base.
- **Sign-in**: AOS uses your git's own credentials. A push that needs a password or a browser sign-in
  fails without waiting, and Needs you asks you to push once yourself to sign in.
- **Pull requests** are left out of this plan: pushing the base branch keeps the remote up to date; a
  later plan can add "push to a branch and open a pull request" for repositories that require review.

### Local Mode

A switch per repository, and per workspace (setting it on every working member). In Local Mode AOS never
commits, merges, moves a branch, stashes or pushes in your repository. Accepted work is written into the
checkout you already work in, as ordinary uncommitted changes. You review them in your IDE and commit
them with your usual process. It is meant for one-off ticket work: one goal, a handful of items, then you
check everything in.

What changes, against what AOS does to git today:

| Today | Where | Local Mode |
|---|---|---|
| Agents may not commit, push or merge | `aos/guard.py` | Unchanged |
| A branch per item, `git worktree add -b` | `git_ops.add_worktree` | A detached worktree (`--detach`), no branch |
| Commits the agent's work in its worktree | `commit_all` in `_finish_session`, `_finish_timed_out`, `restore_item_files` | No commit. The item's result is a patch, `.aos/patches/<item>.patch`, from `git diff` against the worktree's start (new files included with `git add -N`, which touches only that worktree's index) |
| Merges accepted items in the integration worktree | `_batch` | Applies the patches in order with `git apply` in a detached integration worktree, then runs the test command there |
| Fast-forwards your branch (`merge --ff-only`, `update-ref`) | `_batch`, `checkout_to_base` | Applies the batch's patch to your checkout with `git apply` (not `--index`, so nothing is staged). Branch, index and HEAD do not move |
| Stashes your local changes before a batch or a VGAC step | `settle_checkout`, `_clear_untracked`, `stash_vgac_unclaimed` | Never. If a patch does not apply cleanly over your own edits, the batch holds; Needs you shows the patch and the files in the way, with Retry and Drop |
| VGAC autocommits imported assets | `_vgac_autocommit_all` | Leaves them uncommitted and lists them |
| Remote tests push the batch to your SSH test machine | `aos/remote.py` | Off; tests run on this PC |
| Pushes and syncs the base branch, if `remote.push` is on | new | Off; the setting is greyed out |

**Later items build on earlier uncommitted work.** Each new worktree starts from a snapshot of your
checkout: `git stash create` makes a commit object of your uncommitted tracked changes without touching
your checkout, index or stash list (it is not `git stash push`), and the worktree is detached at it. New
files AOS applied are copied in with the existing `copy_in` step. The snapshot is a dangling object that
git's own garbage collection removes later.

**What you see.** A Ticket summary on the Work tab: every file AOS changed across all repositories in the
workspace, grouped by item, with the reviewer's summary of each and a suggested commit message you can
copy. A Revert button per batch runs `git apply -R` while the files are still as AOS left them. Items show
"applied, not committed" until AOS sees their changes in a commit on your branch or you mark the ticket
done, which also clears AOS's temporary worktrees and patches.

**Change sets in Local Mode** land the same way: after the integration check passes, each member's patch
is applied to its checkout. If one does not apply, the members already applied can be reverted with one
button, or the rest retried once you have cleared the way.

**What it costs.** Nothing on your branch records which model wrote what, so Reports take item history
from AOS's database only. If you commit part of a ticket and edit the rest, AOS cannot tell which items you
kept, and asks instead of guessing. A file you edit by hand while a batch runs can make its patch fail to
apply; that is the hold above, never an overwrite.

### Dashboard, phone and reports

- **Work tab.** A workspace is one entry in the repository picker. Its view lists every working member's
  items with a member column and filter, links as "waits for backend #12", change sets, the integration
  check under Batches, and in Local Mode the Ticket summary.
- **Needs you and chat.** One list and one chat for the workspace, each card naming its member.
- **Settings.** A Workspace section edits members, reference members, Local Mode, pushing and the
  integration commands. A Contracts section lists each contract with its kind, owner, users and rule. Each working member's own settings stay on its page.
- **Reports.** Per-member reports are unchanged; the workspace adds totals and the integration check's
  pass rate and cost.
- **Phone.** Telegram commands take a workspace name like a repository name.
- **Server.** A `workspace` query parameter beside `repo`; workspace endpoints under `/api/workspaces/`.

### Safety

- `workspace.json` holds commands, so it gets the same trust check as a repository config, and its
  commands go through `_test_allowed`.
- Sessions still write only inside their own worktree. Reading other members is not new power (the guard
  allows reads today), but briefs now point at them, so each member's protect list still guards its `.env`
  and other protected paths. A new guard check refuses state-changing git commands (checkout, reset,
  commit) aimed at any member's checkout.
- In Local Mode the engine refuses its own `commit`, `merge`, `stash`, `update-ref` and `push` against
  your checkout, so a missed code path fails loudly instead of committing.
- Pushing happens only when you turned `remote.push` on, only from the engine, only the base branch,
  only as a fast-forward. `remote` is part of the trusted config, so a cloned repository cannot turn
  pushing on for you.
- An `approve` contract is a second kind of protected file: changing it waits for you, in away mode too.
- Away mode settles cross-repository questions as it does single-repository ones. A held partial landing
  always waits for you.

## Phases

Each phase ships on its own and leaves single-repository use unchanged.

### Phase 1: Local Mode for a single repository

The `local_mode` setting (off by default); detached worktrees from a snapshot of your checkout; patches
instead of commits; batches that apply and test patches; applying to your checkout without staging; the
hold card; the Ticket summary with commit messages and Revert; no stash anywhere; remote tests off. Tests:
a fake two-item batch in Local Mode leaves `git log`, `git branch` and `git stash list` unchanged and
`git diff` showing both items.

### Phase 2: pushing and syncing

The `remote` setting; fetch and fast-forward before a batch; the diverged hold; push after a landing
(ask or auto) with its Needs you card; the sign-in failure card. Single repository only here; change
sets push together in Phase 6.

### Phase 3: the project survey and contracts

The `survey` task type and its brief; `PROJECT.md`; the Needs you offer on first open and the staleness
note; guidance files and conventions in briefs by task type; suggested settings. `contracts.json` for a
single repository with the survey's proposals; contract context in planner, implementer and reviewer
briefs; the `with-users` plan check inside one repository; `approve` contracts as protected files; doc
updates checked by the reviewer; drift notes in the batch log.

### Phase 4: workspaces and the combined view

`aos/workspace.py`, `workspace.json` loading and trust; working and reference members; `App` opens and
remembers workspaces; server endpoints; the combined Work tab, Needs you and chat. You still plan per
member here, but see and steer everything in one place. The survey's `MAP.md` runs when a workspace is
created, and proposes contracts between members.

### Phase 5: one orchestrator and cross-repository links

The workspace plan prompt; items created in members with `member`; `depends_on_external`, change sets,
`_dep_wait` and scheduler support; dependents starting on the dependency's accepted worktree; consults and
chat routed to the workspace; workspace records; contracts between members, with the `with-users` plan
check across members forming change sets.

### Phase 6: landing change sets (built and merged)

Held batches for change-set items, the integration start and test run, bisecting a set together, the
Needs you card for a partial landing, pushing a set together when `remote.push` is on, and the Local
Mode version (apply per member, revert all).

### Phase 7: reports, phone and documentation (built and merged)

Workspace totals in Reports, Telegram support, `docs/workspaces.md` and a Local Mode section in
`docs/how-it-works.md`, a README highlight, and tests (`tests/fake_orchestrator.py` gains a two-member
plan).

## Risks

1. **Prompt size.** A plan over three repositories multiplies overview and records text. The survey
   summaries replace much of the raw overview, and budgets are split between members.
2. **Partial landings.** Moving branches in several repositories cannot be atomic. AOS holds and asks
   rather than rewriting history, and never pushes, so a hold is always recoverable.
3. **Integration flakiness.** Starting a backend and running end-to-end tests is slower and flakier than
   unit tests. Its failures are classed separately in Reports, and one retry runs before a set is sent
   back.
4. **A member open on its own and in a workspace** would run two orchestrators. AOS refuses to add an open
   repository with a running plan to a workspace until the plan ends.
5. **Local Mode and your own edits.** Working in the same checkout as AOS while a ticket runs makes patch
   holds likelier. The Ticket summary says which files AOS is about to change so you can stay clear.
6. **Pushing mistakes are public.** Push is off by default, only fast-forwards the base branch after a
   tested landing, and `ask` shows what goes up first.
7. **Contract docs drifting from code.** A doc that is wrong is worse than none; the reviewer checks doc
   updates and the survey re-run flags mismatches.
8. **A stale survey** misleads more than none. The planner sees its age and commit count, and survey
   output is facts with file references, not advice.
