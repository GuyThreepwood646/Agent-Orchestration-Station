# Workspaces

A workspace joins several repositories that make one product, such as an API and a web client. One goal can
then change both, and AOS lands the linked changes together.

Back to the [README](../README.md). The single-repository flow is in [How AOS works](how-it-works.md).

## What a workspace is

A workspace is a folder you choose. It holds:

- `workspace.json`: the members and the workspace settings.
- `state.db`: the workspace's own records of change sets, landings and the map.
- `records/`: the workspace orchestrator's notes, kept in its own git repository. This includes `MAP.md`.
- `logs/`: the change-set logs.

Each working member stays an ordinary repository with its own `.aos` folder, settings, worktrees, batches,
tests and reports. The workspace adds only what spans them: the plan, links between members, contracts
between members, change sets and the combined view.

## Make a workspace

1. In the repository panel of the dashboard, press **New workspace**.
2. Give it a folder (a new one), a name, and one row per member: the repository's path, its role and an
   optional description. Tick **reference** for a read-only member (see below).
3. Press **Create workspace**. The workspace opens and its view replaces the repository view.

To open an existing workspace, type its folder in the same panel and press **Open workspace**. The
repository picker then lists it as "Workspace: <name>".

Each member must be a git repository. Two members cannot share a path.

## Members and roles

- **Working member.** An ordinary AOS repository. Its items, worktrees and batches are its own. Plans can
  place items in it.
- **Reference member.** A repository AOS reads but never changes, such as a vendor SDK or another team's
  service. It gets no engine, no `.aos` folder, no items and no worktrees. Planning sees only its name and
  description, and the map in `MAP.md`.
- **Role.** The name a member goes by in plans, briefs and cards. It defaults to the folder name. Roles must
  be unique among working members.

Members are listed in the workspace view with whether each is open and busy. The page has no editor for
them: change members by editing `workspace.json`, then press **Trust** when AOS asks.

## workspace.json

```json
{
  "name": "Savegame",
  "local_mode": false,
  "members": [
    {"path": "F:/Projects/savegame-api", "role": "backend", "about": "REST API, Postgres"},
    {"path": "F:/Projects/savegame-web", "role": "ui", "about": "React client"},
    {"path": "F:/Projects/payments-sdk", "role": "integration", "reference": true}
  ],
  "integration": {
    "start": [{"member": "backend", "command": "npm run dev", "ready": "http://127.0.0.1:{port}/health"}],
    "test": {"member": "ui", "command": "npm run test:e2e", "env": {"API_URL": "http://127.0.0.1:{backend.port}"}}
  }
}
```

- `name`, `local_mode` and `members` are as above. `local_mode` is the workspace's Local Mode flag; see
  [Local Mode](#local-mode-in-a-workspace).
- `integration` is optional. Its `start` services and its `test` command run during a change set's
  integration check. Placeholders: `{port}` is the port AOS gives that member, `{backend.port}` is another
  member's port, and `{worktree}` is the member's integration worktree.

**Trust.** `workspace.json` holds commands, so it is trusted like a repository's config. A change made
outside AOS makes the workspace untrusted. Then the page says "Trust this workspace?", no member opens, and
the `integration` commands are not used. Press **Trust** once you have read the file.

## MAP.md

**Map the workspace** (in the workspace view, Settings) queues a survey item in the first open working
member. The item reads every member and writes `MAP.md` into the workspace records: which routes, shared
packages, environment variables, queues or generated clients one member uses from another. It changes
nothing in the members. It needs at least two members and a trusted workspace.

The map also proposes candidate contracts between members. They show in Needs you with **Accept all** and
**Dismiss**. Accepted ones go to the workspace's `contracts.json`.

Needs you offers the map once two working members are open, and only until a map exists or you press
**Not now**.

## The host member and open members

The workspace has one orchestrator. It runs in the **host**: the first open working member. Its chapter
and the orchestrator lock live there, so plans, consults and the chat for the workspace all go through that
member.

A workspace plan needs **every working member open**. If one is closed, the plan is refused with the names of
the closed members. Each working member also needs its own role. A workspace with two working members that
share a role cannot plan.

Before each plan, the planner sees each working member's survey summary and work in flight, plus `MAP.md`
and the contracts between members. A reference member appears only by name and description.

## Cross-member dependencies

A plan item can name an item in another member:

- `depends_on` names items in the same member, as before.
- `depends_on_external` names `{member, item}` pairs, where `member` is the other member's role.

A dependent item waits until its dependency is **accepted by review**. It does not wait for the merge. Its
brief then points at the dependency's worktree, read-only, and lists the files it changed, so the dependent
agent works against the real new code.

Waiting stops with a message in these cases:

- the other member is not open;
- the dependency does not exist;
- the dependency was cancelled. Remove the dependency or re-queue it.

Plans may not make dependencies go in a circle that passes through more than one member. The plan is refused
if they do.

## Contracts across members

Contracts between members live in `contracts.json` in the workspace folder. Each has the same fields as a
single repository's contract (see [Contracts](how-it-works.md#contracts)). Its `owner` and `used_by` are
roles, and a path can be prefixed with a role, such as `backend:src/routes/saves.ts`.

What AOS does with them:

- **Plans.** A plan that changes a contract's files must also change its users in each member the contract
  names, or link one with `depends_on_external`. The check runs across the whole plan. Problems show as
  contract warnings on the items' notes.
- **Change sets.** A `with-users` contract joins its provider item and its user items into one change set
  (see below).
- **Briefs and review.** A member's items get the contract's doc and its users, as in a single repository.
- **Docs.** When an item merges, a `## Contract <name>` section in its report is written to the contract's
  doc. A doc named `role:records/...` goes to that member's records. That write happens only while the
  member's engine is open. Any other doc goes to the workspace's records.

## Change sets

Items linked by a `depends_on_external` pair or a `with-users` contract form a **change set**. Items in no
change set land through their own repository as usual, in any order.

### How a set lands together

1. Each member's batch tests the set's items together with its own, but holds the set's items instead of
   moving its base branch. Its other items land as usual.
2. When every member that holds part of the set has its part held (or already landed), AOS starts the
   integration check. Each member gets an integration worktree on its base, with the set's items applied.
3. If `integration` is set, AOS starts the `start` services in those worktrees on their ports, waits for each
   `ready` address, and runs the `test` command. Then it stops the services. Without `integration`, the check
   is skipped and each member's own tests stand.
4. If the check passes, each member's base moves forward in turn. In Local Mode, the member's patch is applied
   to its checkout instead.
5. If the check fails, every item of the set goes back, each with the integration log in its next attempt. The
   set is not split across members.

Moving several branches is not atomic. If one member cannot move after another has, the rest stay held and a
card explains which members moved (see [The landing card](#the-landing-card)). AOS never rewrites a branch it
has already moved.

If a member is closed, no set lands, because its items cannot be seen.

### The landing card

A partly landed set shows a Needs you card. Its text says which members moved, which items are held, and the
reason.

- **Retry** clears the hold and tries the landing again.
- **Hold** hides the card for 24 hours. The set stays held, and the card returns after that.
- **Revert all** appears only in Local Mode, when some members were applied. It reverts every applied patch.
  If any member's files changed since, nothing is reverted and the card says which member.

## Pushing a set together

Pushing is in committed mode only, and each member has its own `remote` setting in its own Settings (see
[Pushing and syncing](how-it-works.md#pushing-and-syncing)). A workspace has no push setting of its own.

Once a set has landed in every member, the members with pushing on are pushed in turn:

- If every one of them is set to **auto**, the push happens at once.
- Otherwise a Needs you card offers **Push** and **Not now**.
- If a push fails, the card shows which members are up and which are not, with **Retry push** and **Not
  now**. The members after the failure wait. Nothing is forced.

Pushes are plain fast-forwards of each member's base branch.

**Held pushes.** While a set is only partly landed, a member that has already moved does not push its base.
Its push is held until the set is complete. Its branch is not pushed alone, so the remote never sees half a
change.

## Local Mode in a workspace

The workspace view has a **Local Mode for all working members** checkbox. It sets the workspace's `local_mode`
and each open working member's own Local Mode setting. If a member's config is not trusted, the change is
refused.

In Local Mode, a set's accepted work is applied to each member's checkout as uncommitted changes. You review
and commit them yourself. The per-member behaviour is in [Local Mode](how-it-works.md#local-mode).

## The combined view

The workspace view has:

- **Members**: each member, whether it is open and busy, and a View button for working members.
- **Needs you**: every member's cards, each naming its member, plus the workspace's own cards for the map,
  contract candidates, set pushes and partial landings.
- **Items**: every working member's items, with a member filter.
- **Settings**: Local Mode, the map and contracts between members.

Reports show each member's own reports. Workspace totals are at `GET /api/workspace/reports` (in
`aos/wsreports.py`); see [Reports and cost](reports.md).

## Phone

Workspace cards reach Telegram with **Retry**, **Hold**, **Revert all**, **Push** and **Dismiss**, as the
dashboard shows them. `/status` lists each member. Setup and commands are in [Phone and voice](phone-and-voice.md).

## Limits

These are not yet done or not yet tested:

- Closing the host member while the workspace stays open is untested.
- Workspace-wide rule proposals go to the host member's rules, since workspace rules have no approval screen
  yet.
- A non-host working member's own epic and new-chapter settings are ignored while it is a member.
- `plan_warn`, which writes the contract warnings to the items' notes, has no test.
- A member's contract docs are written only while that member's engine is open.
- Reading another member's worktree is untested with a real agent.
- A held change-set mate starting is untested in Local Mode.
- Hold hides the landing card for 24 hours, and there is no button to hide it for longer.
- A closed working member blocks all set landing.
- A failed integration check sends the set back at once. There is no automatic retry first.
- In workspace Reports, sets sent back before set checks were recorded count as test failures.
- On Telegram, Retry on a workspace card runs in the poll loop and can block it while a set lands.
- Older member cards on Telegram, such as review_stuck, have no decline button.
- The workspace map and candidate cards are on the dashboard only.
