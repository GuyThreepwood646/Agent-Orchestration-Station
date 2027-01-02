# How AOS works

What happens from a goal to merged work, how the orchestrator remembers, and when AOS asks you.

Back to the [README](../README.md).

## How work flows

1. **Plan.** Type a goal in the Orchestrator box. The orchestrator model reads the repo (read-only,
   in the main checkout) and returns work items, each with a task type, the files it may change, a
   pass mark set before any work, an optional targeted check, dependencies and a priority. Its prompt
   carries AOS's routing and splitting rules, the project's training document,
   the work in flight and the "tried and dropped" list. Items arrive as *proposed*; approve them, or
   turn on "Queue orchestrator plans without my approval". You can also add items by hand.
   If the goal names a Jira Cloud ticket, AOS fetches it first and gives the orchestrator its text. See
   [Jira tickets](configuration.md#jira-tickets).
2. **Route.** Every task type has three tiers (cheap, mid, top), each a provider and model. Items
   start on the task type's default tier. The orchestrator may start an item higher only with a stated
   reason; without one it stays on the default (skill section 5). You can change an item's tier while
   it is proposed or queued.
3. **Schedule.** Every 2 seconds the scheduler starts queued items when:
   - their dependencies (or a later attempt at them) are merged, or, for an item that builds, have passed
     review and wait for a batch (see [Starting on reviewed work](#starting-on-reviewed-work)),
   - none of their claimed files is held by another running, in-review or unmerged item,
   - the provider is under its concurrency limit, and its local service (Ollama) is running,
   - the CPU cores, RAM and VRAM the task type reserves are free (live readings plus reservations,
     with the headroom in settings).
4. **One item, one session, one worktree.** Each item gets a fresh session on a new branch
   `agent/<item>-s<session>-<slug>` in its own worktree. If you set up `worktree_setup`, AOS first
   prepares that worktree: it copies the listed git-ignored files from the main checkout, runs your
   install command with a package cache shared by every worktree, and hands out the worktree's own
   ports and environment. The session starts only once that succeeded; a failed install is retried as a
   hiccup that is not the agent's fault ([Preparing each worktree](web-and-software.md#preparing-each-worktree)).
   If you set a `dev_server` command and the item's task type is listed, AOS then starts the dev server in
   the worktree on its port, waits for its address to answer, and tells the session where the app runs; it
   stops when the session ends. A server that does not start is retried like a failed install
   ([The dev server](web-and-software.md#the-dev-server)).
   Preparing can take minutes (the checkout of a large project alone can), so every item that needs a new
   worktree, an install or a dev server is started on its own thread: its session shows "starting" (holding its slot, CPU, RAM and GPU) and the item is already
   "running", so nothing else takes it or its files, while the scheduler goes on with every other item.
   When an item's worktree is removed because its work merged or was reported (Local Mode never parks), AOS first tries to park it:
   it detaches, resets and cleans the folder (ignored files and nested repositories too) and keeps it as `_pool-<n>` in the worktree
   folder, up to `max_sessions` of them and only with room for 3 copies on the disk. The next ordinary item switches a parked folder
   to its own path and branch (a few seconds, no turn of the checkout limit) instead of a full checkout. A folder that is not
   perfectly clean afterwards, or any failure, means the old way: remove it and check out in full. Items sent back, resumed, failed or
   cancelled keep their own folder as before.
   While work is queued or running, AOS also keeps `limits.spare_folders` (default 2) ready pool folders by making a full
   checkout in the background, one at a time, never while a start is making its worktree; it is built under a `_spare-<n>`
   name that no start takes and joins the pool only when complete ([Configuration](configuration.md#using-the-whole-machine)).
   At most two new worktrees are made at once over all open repositories, and only one worktree install runs at a
   time (a dev server's wait does not hold that turn). Cancel or Stop during it kills the install (a checkout
   under way is finished first), starts no session and gives the slot and worktree back; AOS shutting down
   or restarting does the same, and the item is retried by the next process. Pause does not cut a start
   already under way. A failed install or dev server is retried as above.
   On Claude Code the role card, the rules and the report format (what is the same for every item of a
   task type) go in as the system prompt, from a file, which survives the CLI summarizing a long
   conversation; the rest goes in as the first message. Reviewers get theirs the same way. The log window
   and the `.prompt.md` file beside the log show both, and `.aos-task.md` in the worktree holds the whole
   brief. A resumed conversation keeps the system prompt the CLI recorded for it, so nothing is doubled.
   `providers.claude.rules_in_system_prompt: false` sends everything as the first message.
   Its brief follows the skill's standard:
   pass mark, files to change, files to keep off (those other items hold; where the guard holds the session
   to its own files, one rule says so instead of the list), shared resources, the
   targeted check, report format and the training document's Briefs section. One line says what an item of
   its type may do; the reviewer gets the same line (see [What each task type may do](#what-each-task-type-may-do)).
   A session that needs a
   file outside its claim does not edit it: it keeps its work and ends its report with
   `NEEDS_FILE: <path> - <why>` (one line per file); see [When agents need you](#when-agents-need-you).
   Its report (about 250 words) opens with `STATUS: complete`, `STATUS: partial - <what is missing>` or
   `STATUS: blocked - <on what>`, then one line per pass-mark condition: met at file:line, or why not.
5. **Watch.** Every 10 seconds the app reads each running worktree's changed files and flags edits to
   files the item does not hold. It also resumes items that wait for a `NEEDS_FILE` file once its
   holder has merged or been cancelled.
6. **Check and review.** When the CLI exits, the app commits the worktree and reads the STATUS line.
   `blocked` stops the item and asks the orchestrator, which can answer, grant, split the item, make it
   wait for other items, or pass the question to you. `partial` is not reviewed: after the targeted
   check it goes straight back with its own list (send-back kind `incomplete`), at most twice per item
   and its follow-ups, then it is reviewed. In a Unity project, a type that may not run Unity is told to list
   what it could not run as `NOT RUN HERE: <what> - <why>; settled by <file or log>: <value or sight>`, then `OTHER GAPS: none` or what it could still
   have done. A `partial` with that line and `OTHER GAPS: none` is not sent back: it is checked and reviewed
   (never skipping review), the item's note says what was not run, and the reviewer is told that it is
   unverified and alone no reason to send the work back. AOS does not start a Unity run for it; items that
   depend on this one see the line in their briefs. The planner is told to put Unity runs only in
   `unity-editor` and play-check items. A missing or unreadable line changes nothing. It runs the item's
   targeted check (without a shell, and only if it starts with an allowed program). Before it, the
   `pre_review_checks` setting (build, typecheck, lint; empty by default) runs in the same way. A failing
   check sends the item back at once. A check that times out, finds its tool busy or cannot find its
   program is not a failure: nothing is sent back, and the reviewer is told to check it by hand. Conflict markers (`<<<<<<<` and `>>>>>>>` added by the change, in a file
   whose name does not say "conflict") send it back at once as kind `bug`, before any check or review.
   Otherwise a reviewer model (Sonnet by default) reads the diff against
   the pass mark, with AOS's review rules, and accepts it or sends it back with numbered
   findings. You can also accept or send back by hand. The reviewer gets the diff stat and the claimed
   files first, cut at 8,000 characters; for the rest it runs `git diff` in the worktree itself.
   A small change of the types in `review.skip_small` skips review only when the item claims files,
   stayed in them, changed no binary or test file and passed its targeted check (or names none).
   **Quality trial.** The reviewer of a `ui`, `bugfix` or `debugging` item also answers a short list of yes-or-no
   questions in a `quality` field of its JSON (`aos/quality_trial.py`). AOS stores the answers on the item and does
   nothing else with them: a "no" never sends work back or changes a verdict, and a broken field is ignored.
   Implementers never see the list. It stops by itself after 50 reviewed items a type; `quality_trial.enabled`
   turns it off. The answers are in the item's `quality` column, with the list's version.
   **The plan's other items.** An item a plan made carries that plan and its goal (600 characters; in a goal
   run, your goal, not the wave's text). The goal text was written to the planner, so its brief and its review
   do not repeat it. They show up to 12 other items of
   the same plan, those it depends on or that depend on it first: the implementer fits its work to them,
   and the reviewer does not send back for work a listed one covers. Later attempts and split parts keep
   it; an item you made by hand has none. A brief of an item with dependencies also says what each merged
   or reported one built: changed files and the start of its report, 2,500 characters in all.
   Once such an item has landed, what it could not run is an open point. Sessions of a type that runs Unity
   get the open ones in their brief (the 10 newest, with how many were left out) and answer each with
   `CHECK #<id>: confirmed | not confirmed | not looked at - <value read>`. `confirmed` closes it. `not
   confirmed` closes it and lists it in the plan request as finding `#<id>.0`, as does a point that two
   runs did not look at. A reverted item, or one a later landed item corrects, is dropped. No Unity run is
   started for this.
7. **Send-backs and escalation.** A send-back becomes a new item that starts from the previous
   attempt's branch, with the findings in its brief. On the same tier it carries on in the previous
   session's own conversation and worktree, and is sent only the findings, so it keeps what it
   tried and why. It starts a fresh session instead after a round that changed nothing, on a move up
   a tier, or once the conversation reads more than `review.resume_limit` (120,000) tokens a call; a
   fresh session gets the last one's report. `review.resume_retries` turns this off. A re-review
   (round 2 on) shows only what changed since the commit the last review saw (recorded at send-back,
   so a moved branch name does not matter; only when this attempt builds on that commit and on the same
   base, else the whole change), with the line that gives the whole change's `git diff`; then the numbered
   findings of every earlier round of the chain, shortened; the reviewer checks each by number. The implementer answers each by number in
   its report (`N. fixed at file:line` or `N. not changed: reason`). After
   `review.max_rounds_per_tier` counting send-backs (3) on one tier, the next attempt moves up a tier;
   after the top tier the orchestrator is consulted (it may retry or split the item, or advise dropping it), and
   only then does it wait for you. A send-back counts only when its reviewer `kind` is in
   `review.escalate_on` (`bug`, `tests`, `other`), or when it has no kind: a bigger model cannot fix an
   unclear pass mark. `spec` send-backs stay on the tier, and after `review.spec_rounds` (2) of them
   the orchestrator is asked to rewrite the pass mark or split the item, or to advise dropping it. A `scope` send-back
   consults the orchestrator once (widen the files, split or keep). `style` counts at most once per
   tier. `incomplete` (part of the pass mark, or a named user of the change, is missing) does not count
   the first time on an item and its follow-ups and counts every time after, whatever `escalate_on` says. A tier never runs more than twice `max_rounds_per_tier` rounds, whatever the kinds. The
   escalation record and the item notes say why ("moved up: 3 send-backs (3 bug)", "kept on tier:
   spec, orchestrator consulted").
8. **Batch merge and test.** When enough items are accepted, the app merges them on an integration
   branch and runs your test command **once**, then the batch checks; checks marked fast run first, so a cheap
   failure stops the run before a slow Unity check starts. With no test command or batch checks there is nothing to
   share, so each accepted item merges at once; a batch also starts at once when a queued item waits on
   an accepted one. If it passes, the base branch fast-forwards. If it
   fails, the batch is split in halves to find the culprits; an item that conflicts keeps its branch: when its next
   attempt starts, AOS itself merges the current base branch into it (in Local Mode and in a lane's shared worktree there is no
   branch to merge into: the patch or branch is kept where there is one, and the work is redone on the new base). The same
   conversation is resumed in the same worktree (a fresh session if it cannot be), told which files conflict and which merged
   items changed them, and resolves the markers; AOS commits the merge with both parents, so review and the claim check see only
   the item's own change. This is done `batch.conflict_rounds` times (2) over the item's attempts; after that the item stays
   "conflict" with its branch kept and the orchestrator is consulted, then it waits under Needs you. A conflict does not count
   towards moving up a tier. Test failures go back through step 7. Each batch that fails is also recorded as why: one item failed
   alone, items failed only together (an interaction, tried once on its own unless
   `batch.probe_interactions` is off), only conflicts, or unknown. This changes nothing about what
   happens to the items; it is measured in the optimizer data ([Reports](reports.md)).

   An item dropped for a conflict is first tried again on what really landed in that batch (the unchanged base if
   nothing did). If it merges cleanly, the conflict was with work that did not land: the item goes back to ready, with
   no new attempt and no conflict round used, and its next batch tests it. (Not in Local Mode, and not when the
   batch holds items for a change set.)

   An item is blamed only for what is its own:
   - When the first run of a batch fails, the base branch is tested by itself (a pass is remembered for that
     commit, a failure never is). If it fails too, nobody is blamed. Each item (not of a change set) is then run
     alone on that base, once per item and base; the first whose own full test run passes lands by itself (it may be the
     repair), the others stay ready. If none passes: the items stay ready, and Needs you says the base fails its own tests,
     with the first lines of the output, with **Run a batch now** (which tests the base again) and
     **Not now**. Automatic batches try again after 10 minutes and test the base afresh. With Work without
     me on, the waits grow (10, 20, 40, then 60 minutes), and a base that fails two batches in a row gets one
     repair item, which merges by itself ahead of what waits. The retries run tests only, no agents.
   - A Unity run that was killed from outside, or found the project open in another Unity, is run once more; if that ends
     the same way it is the machine's fault, like a timeout. The guard refuses commands that stop programs by name.
   - An item is run a second time before it is blamed. If it passes, it merges with the rest and the batch
     log says the first run was not repeatable.
   - A timeout, a tool that stayed busy or had no room, and a timeout on another machine are the machine's
     fault, not a failing test: if the second run ends that way too, the batch is held in the same way.
     Only an item that times out twice on a base that passes is blamed for it.
   - Each failing item is sent the output of its own failing run.
   - An item started on a prerequisite that has not merged ([Starting on reviewed work](#starting-on-reviewed-work))
     lands only with it or after it: the batch merges and tests the prerequisite first, never tests or lands the
     dependent without it, and when the prerequisite conflicts or is blamed the dependent goes back to ready, unblamed.

   A batch whose base branch moved while it ran, or that finds untracked files in the way of its merge,
   waits no 10 minutes: the next one tests on the new base, or starts once the files are gone.
9. **The next wave.** A goal bigger than one plan, such as an epic, is planned in waves, and AOS plans
   each next wave by itself once the last one is merged
   ([Goals bigger than one plan](#goals-bigger-than-one-plan)).
10. **Routing log.** Every implementer, report and reviewer session, and every orchestrator plan, adds
   one row to `~/.claude/model-router/routing.log` (setting `routing_log`; empty turns it off), with
   its model and reason.

The plan prompt's routing rules are built into AOS: editing the model-router skill does not change them,
and the `skill_dir` setting no longer has an effect. The training document is `training_doc`; if that is
empty, the records' `RULES.md` (`<repo>\.aos\records\RULES.md`, where `.aos\TRAINING.md` moves when
records start), else `<repo>\.aos\TRAINING.md` (start from the skill's `templates/training.md`).

## Starting on reviewed work

An item waits for the items it depends on. With `batch.start_on_ready` on (the default), an item that builds
need not wait for them to merge: once every dependency it still waits for has passed review and waits for a
batch, it starts. Its worktree is the base branch with those items' branches merged in, in dependency order,
so it sees their changes, and its review sees only its own. If their branches do not merge cleanly onto the base
together, it waits for their merge as before, and its waiting reason says so.

- **Landing.** A batch never lands the dependent before the work it started on. They land in the same batch,
  the prerequisites first, or the dependent waits for a later batch. A batch that leaves out a prerequisite
  (it is too full, or it is the repair of a failing base) leaves out the dependent too.
- **When the prerequisite changes.** If a prerequisite it started on is sent back, fails its batch, is
  replaced or cancelled, the dependent is set aside: its session is stopped, or its finished attempt is taken
  back, and a new attempt is queued that starts on the new state of the code. It stays on its tier and uses no
  round, because the failure was not its own.
- **Which items start early.** Run and check items always wait for the merge, because they run or judge the
  game as it is on the base branch: the report types (playtests, scene checks, integration checks, visual checks,
  reviews, research), the Unity lane types, and any type that needs a tool or a service to run. A task type's
  own `"early_start": true` or `false` decides over this rule. Local Mode and workspace change sets never start
  early.
- **What it costs and saves.** Where the time goes in [Reports](reports.md) shows both: the hours dependents
  ran before their prerequisites merged (the saving), and, as the waiting reason `prerequisite_restart`, the
  building time lost when a dependent had to start again (the cost).

## The record of a request

AOS keeps what was first asked, and what was changed afterwards, so a result can be compared with both.

- **First request.** An item's first attempt keeps its title, description, pass mark, files and type as
  first made (`work_items.asked`). Your edit before the item first starts updates it. Nothing else does.
  Parts of a split and items the orchestrator adds are new items with their own.
- **Agreed changes.** After the start, each change to the title, description, pass mark, its `settled_by`, `limits`, `if_blocked` or files is a row in
  `request_changes`: the field, before, after, who (owner, coordinator for a file grant, or orchestrator for
  a consult) and why. The send-back text, answers and other notes AOS adds to a description are not changes.
  A later attempt takes the latest agreed title and description.
- **Corrections.** A planner may give a new item `corrects`: the ids of merged items whose own request it
  makes true because their result was missing, wrong or had no effect. AOS keeps the ids whose work landed
  and drops the rest (`work_items.corrects`).

A database from an earlier version gets the columns and the table when it is opened. Items made before then
have no first request, and changes made before then were not recorded.

## Local Mode

Local Mode is for one-off ticket work that you commit yourself. With the `local_mode` setting on
([Configuration](configuration.md#local-mode)), AOS never commits, merges, stashes or pushes in your
repository. Agents still work one item to a worktree, and review and the batch test run as usual.

What AOS does instead of committing:

- **An item's result is a patch.** When its session ends, AOS writes the item's whole change, from the
  snapshot it started at, to `.aos/patches/<item>.patch`, new files included. Its worktree is removed
  once its batch applies it.
- **A batch applies the patches and tests them.** The accepted patches are applied in order to a
  detached integration worktree, and your test command runs there once, as in a normal batch.
- **The tested result is applied to your checkout.** If the combined patch passes, AOS applies it with
  `git apply` (no `--index`). Nothing is staged, and your branch, index and HEAD do not move. The changes
  show as uncommitted in your IDE.
- **Later items start from a snapshot of your checkout.** A new item's worktree starts from your checkout
  as it is then, uncommitted changes included, so it builds on earlier applied work. The snapshot is a
  commit object made with a private temporary index: your index, refs and stash list are not touched.
- **A hold when your edits are in the way.** If the batch's patch does not apply cleanly over your own
  uncommitted edits, nothing in your checkout is changed and the batch is held. Needs you shows the batch
  and the files in the way, with **Retry** (checks again once you have cleared the way) and **Drop**.
  Dropped items go back to review.
- **The Ticket summary.** The Work tab lists every batch AOS applied, grouped by item, with each item's
  files, the reviewer's summary and a suggested commit message you can copy.
- **Revert.** An applied batch has a **Revert** button. It runs `git apply -R`, but only if the files
  still match what AOS applied; otherwise it refuses and changes nothing. Reverted items go back to review.
- **Mark ticket done.** Press it after you have committed the changes yourself. Applied items become
  `merged`, and AOS removes their patches and any worktrees still left. Held batches stay. AOS does not
  read your commits to decide this; the button is what marks items done.
- **Status.** Applied items show `applied` ("applied, not committed") until you mark the ticket done.

What is off in Local Mode:

- **Stash.** AOS never stashes your changes, so a batch does not set them aside and VGAC files are not
  stashed either.
- **VGAC autocommit.** Imported assets are left uncommitted and listed for you.
- **Other machines.** Nothing is pushed to or run on another machine; tests and renders run on this PC.
- **Pushing.** Nothing is pushed.

What it costs:

- Your branch records nothing about which item or model wrote which change. Reports take item history
  from AOS's database only.
- If you commit part of a ticket and edit the rest by hand, AOS cannot tell which items you kept.
- A file you edit by hand while a batch runs can make that batch hold.

## Workspaces

A workspace joins several repositories that make one product. Each working member keeps the flow above.
The workspace adds one orchestrator that plans across members, dependencies between members, and change
sets that land together after one integration check. Local Mode applies to the whole workspace or per
repository. Details, limits and the landing card are in [Workspaces](workspaces.md).

## Pushing and syncing

Pushing and syncing are for committed mode, and both are off by default. They are set by the `remote`
setting ([Configuration](configuration.md#pushing-and-syncing)), per repository, under **Remote** in
Settings: a git remote name, **push** (off, ask or auto) and **sync** (off or before each batch). Both
are trusted settings, so a repository's own `.aos\config.json` cannot turn them on, and both are off in
Local Mode.

What is pushed, and what never is:

- Only your base branch, and only as a fast-forward. AOS runs one plain push of the base branch. It
  never forces a push, never pushes item branches or tags, and never deletes a remote branch.
- Only the engine pushes, after a landing. Agents cannot push: the guard refuses `git push` for them.

Push modes:

- **off** (the default): nothing is pushed.
- **ask**: while the base branch is ahead of the remote, the Work tab shows a status line with a
  **Push** button, and Needs you shows a card with **Push** and **Not now**. Not now hides that card
  for the branch's current head.
- **auto**: the push runs right after each landing that moved the base branch.

A push that fails (rejected, needs a sign-in, unreachable) is not retried by itself. Needs you shows a
card with **Retry** and **Dismiss**. A rejected push means the remote has commits your base branch lacks.
AOS never forces a push or rebases: bring those commits in yourself (pull or merge), then press Retry.

Sign-in: AOS uses your git's own credentials, and git never waits for a prompt. A push or fetch that
needs a password or a browser sign-in fails at once. The card then says to push once yourself from a
terminal (`git push <remote> <base>`) to sign in, and to press Retry.

Sync (before each batch): AOS fetches the remote's base branch first. If the remote is ahead, the local
base is fast-forwarded to it, the batch runs on that, and new worktrees are cut from it. If the local and
remote base branches have both moved on (diverged), the batch holds and Needs you shows a card with
**Check again** (fetch again) and **Turn sync off**. AOS does not merge or rebase your remote history:
bring the two together in your checkout, then press Check again. If the fetch fails (offline, signed
out), the batch runs on the local base anyway, and the failure shows in the status line.

Sync is off even when push is on. Turn it on in Settings, under **Remote**, with **sync**.

## The project survey

The survey is a report task type, `survey`, that runs on the cheap tier (Haiku by default). It reads
the repository and changes nothing in it. It runs:

- the first time a repository is opened and has no `PROJECT.md`: Needs you offers **Survey** and
  **Not now**. With Work without me on, AOS starts it without asking. Not now hides the card for good.
- on request: **Survey again** in Settings, under **Project survey**.
- when it is stale: more than 50 commits or more than 30 days since it was made. Needs you then shows a
  card with **Survey** and **Not now**; Not now hides it until 50 more commits land. Work without me
  leaves this card for you.

Only one survey runs at a time. The survey's final report is the `PROJECT.md` text. AOS checks it and
writes `.aos\records\PROJECT.md`, committed with the records. A report with the title missing, or
more than two required sections missing, is sent back with the findings. The file has a `Surveyed:`
line (date and commit), then these sections: Layout; Build, run and test; Conventions; Guidance files
(a table of path, summary and the task types that should read it); Suggested settings and Candidate
contracts (each a json block).

What the agents get from it:

- The planner gets the Layout, Build, run and test, and Conventions sections, cut to
  `plan_budgets.survey`, and a note if the survey is stale (its age and the commits since). The planner
  does not get the guidance table.
- Each implementer and reviewer gets the Conventions section, cut to 1,200 characters at a line end, and the
  guidance files that list its task type (or `all`). A file of up to 800 characters (front matter not
  counted) goes in as text, 2,000 characters in all. Up to three others are named with their summary, as
  places to look when the item leaves something open. A path that does not exist is skipped, and so is a
  file that only assigns a persona ("You are a senior ..."), which would contradict the role AOS gives.

Suggested settings: when the survey suggests a different test command, packs or worktree copy files,
Needs you shows a **Project survey** card with **Apply** and **Dismiss**. Apply replaces the test command
and only adds packs and copy files. Dismiss hides that suggestion until it changes. Work without me does
not apply it.

The survey also suggests which of the repository's files are project documents. They are on the same card, and
Apply adds them to the list.

Candidate contracts from the survey go to Needs you too; see [Contracts](#contracts).

## Project documents

Project documents are the files that settle what the product is, how it looks and how it is built, such as a
requirements document, a UI guide or an architecture document. List them in Settings, under **Project
documents** ([fields and defaults](configuration.md#project-documents)). Each session gets only its part:

- **The planner** gets the list with each document's headings and the start of the product document, cut to
  `plan_budgets.docs`. It names, per work item, the sections the item must follow. In a planning conversation
  that goes on, the list is sent again only when a document changed.
- **An implementer** gets the sections its item names and the documents its task type is assigned, up to 6,000
  characters for a whole document, 3,000 for a section and 12,000 in all. A text that is cut names its file.
- **A reviewer** gets the same under "Judge against these", at half those lengths, unless `judge` is off.
- **The goal check** is told where the product documents are, and reports each requirement id the goal or an
  item names as met or not met.
- A task type with no document assigned, on an item that names no section, gets nothing.

Later attempts and the parts of a split item keep the sections of the first one. Documents are read from your
checkout, so an edit counts from the next session on.

A document of kind `look` is the UI guide. Work that gets it is told to use its tokens and components, and the
reviewer checks for values typed by hand where a token exists and new components where a listed one fits. A
surveyed web project that lists none gets one offer on Needs you: **Write it** queues an item that writes
`docs/ui-guide.md` from what the app does now and lists where screens differ, changing no screen. **Not now**
hides the offer; **Write a UI guide** in Settings stays.

## Contracts

A contract is something other work relies on staying as it is: an API, shared types, a schema, a locked
spec, design tokens, golden test values, or environment variables one part sets and another reads. Its
`kind` is one of `api`, `types`, `schema`, `spec`, `tokens`, `golden` or `env`, a label for briefs.

Each contract sets a `change` rule:

- **with-users**: a change must come with matching items in every user. The default for `api`, `types`,
  `schema` and `env`.
- **approve**: a change waits for your approval before it starts. The default for `spec`, `tokens` and
  `golden`.
- **free**: tracked for context only.

Contracts live in `.aos\contracts.json` (a JSON list, one entry per contract), and you edit them in
Settings under **Contracts**. Each contract has a doc in `.aos\records\contracts\` that AOS stubs when
the contract is added. Contracts cover one repository; contracts between workspace members are not built.

Candidates: the survey's candidate contracts show on Needs you with **Accept all** and **Dismiss**.
Accepting copies them into `contracts.json`; Dismiss means they are not offered again. Edit an accepted
contract in Settings.

The plan check: when a plan has an item that claims a contract's files, the plan must also have an item
claiming each `with-users` user of that contract (a path, or a module name such as `tests`, which any
folder of that name matches), or a reason under `contract_notes` why its users need no change. If it does not, AOS asks the orchestrator once more in
the same conversation, listing the problems. If the second plan still breaks the rule, AOS keeps it,
adds a contract warning to the notes of the items concerned, and shows a warning with **Plan the missing
items** and **Dismiss**. The warning goes away by itself once those items are merged or dropped.

**Can it be met?** Each planned item says how each condition of its pass mark is settled (`settled_by`): by reading the
change, with the files it must change for it; by a run, with what the run needs (Unity, a browser, a GPU, the web and so on);
by another item, which one of the two depends on; or, for a type that may not run Unity in a Unity project, by a later Unity
run. AOS gives such a check to the next session that runs Unity, as an open point, also when the item's own session forgets to
list it; no item needs to be named. It may also say what it may not do (`limits`) and what finishes it when
it turns out not to be possible (`if_blocked`). AOS compares these fields with the item's files and with what its task type
may do, without a model call, and looks at the fields only, never at the wording of a condition:

- A plan with a condition that cannot be met is asked for once more with the reason, together with the other plan checks.
  The same question goes back for missing entries and for a run that may only change the files that record its result and has
  no `if_blocked`. Those two never hold an item. A
  consult that splits or rewrites an item is checked in the same way.
- An item that still cannot meet a condition does not start. It waits with the reason and has a card in Needs you. **Fix it**
  asks the orchestrator once to change or split it, **Start as it is** lets it and its later attempts start with the problems
  shown, and **Cancel the item** drops it. Editing the item also lifts the hold. With Work without me on, the orchestrator is asked by
  itself and may change or cancel the item; it can never let it start as it is.
- A session that finds the work cannot be done follows `if_blocked`, says so on an `IF BLOCKED APPLIED:` line, and is
  finished: it is not sent back as partial, and the reviewer checks only that the obstacle is real and the instruction was
  followed. With no file changed the item ends as *no_changes*. When it leaves conditions open (`OPEN CONDITIONS:`), the item
  counts as finished but **not delivered**: the item says so with what stopped it, the next plan gets it as an open finding,
  and the goal check is told, also for a plan too small to be checked otherwise. Items that wait for it, or left a
  condition of their own to it, stay held as they do for a failed dependency: after `autonomy.deadlock_minutes` the orchestrator is asked once whether to
  retry it, split it, drop the dependency or drop the items. A condition left to it stays open until the user settles it.
- **Something else must come first.** A reviewer who finds that a condition cannot be met until something outside the
  item's files is changed says so in its verdict; a session does it by ending its report as blocked. The orchestrator then
  writes the item that comes first, with its own files, pass mark and checks, or names one that is there already, and the
  blocked item waits until it is merged. It then goes on from its own work with that change merged in, on the same tier,
  and no attempt is counted. When you approve plans yourself, the new item waits for your approval too. A choice that is
  yours (design, taste, money, an agreed contract) is asked of you when the project does not settle it already, and the
  orchestrator acts on your answer. An item waits this way at most twice, for a new item or one that is there already, and
  never for one that could not be done. An item made this way may ask for one more and that one for none, and none is made
  for files whose item already waits for this one: then the orchestrator picks another way or leaves the item to you, with
  what has to be done first on its card. If the first item fails, is cancelled or could not be done, the orchestrator is
  asked what to do, as for any item that others wait for.
- With Work without me on, AOS asks the orchestrator at most twice about one item and its later attempts. After that the
  card stays for the user.

An item without these fields, such as one from before they existed, is never held.

The plan checks beside the contract rules: an empty or very short pass mark (under 15 characters, after the
game notes are added), a description over 4000 characters, a dependency that matches no item in the plan or in
flight, and no files on an item that changes code (report types are exempt). In a plan of 8 items or more, while
session slots are free, more than half of the items waiting (directly or through others) for one item of a type
that runs one at a time, planned or in flight, is a problem too. They share the same one resend, which lists
every problem at once. A plan still wrong after it is kept and the problems are logged (not that last one: the
plan may have a reason). An unknown task type is not a problem: AOS plans it as the first task type. A plan
reply that had to be asked for again for being unreadable is not checked again, so one plan is never resent
twice.

The plan request also says how the last settled wave ran (the items one plan made, once none is unfinished):
the implementer sessions at once on average, the longest dependency chain and its elapsed time, and for the
types that run one at a time, how long the items waited for their turn and how many waited behind them.

Project setup: Settings > Testing > Project setup checks the same requirements in every project, and Needs you
shows one card while any is not met. Each row has a fix and a way to leave it as it is:

1. **Tests run before every merge**: a test command or a batch check is set. Leaving it accepts the risk: work
   merges on the reviewer's read alone, and the reviewer is told no tests run. This row raises the card once work
   has merged or AOS found a test command to offer.
2. **A test command other machines can run**: only the test command goes to other machines, and never one that
   starts a local tool such as Unity. Shown while machines are set up (Settings > Machines).
3. **Every test project is run**: AOS looks at the tracked files for test projects (a .NET test project anywhere
   outside the Unity project; at the root a package.json test script, pytest, cargo or go) and the survey's test
   command, and offers any that no check runs. A test project added after the survey shows up here.
4. **A Unity check in every batch** (Unity projects): adds `unity -quit`, as described in game-dev.md.
5. **Test machines have what the tests need**: a machine that takes the tests but lacks the tool the test
   command needs; the fix stops sending tests there.

**Fix all** applies every fix that needs no form; a fix that puts a new command in place of a Unity test command
moves the Unity command to the batch checks. A row left as it is stays quiet until what it is about changes (a
new test project, another test command, another machine). On the phone the card offers **Fix all** and **Not now**.

The approval hold: an item that claims the files of an `approve` contract waits in the queue with the
reason "your approval to change contract ...", and Needs you shows a card with **Approve**, **Refuse**
and **Details**. Approve lets it start, and holds for later attempts at the same item. Refuse cancels it.
An item of a report type (a review or a check) changes no files, so it is never held. In Work
without me the orchestrator is asked once: it approves the change, with its reason in the activity log, or
leaves the card for you.

Briefs: an implementer whose item touches a contract gets a block with each contract's kind, owner,
users, change rule and doc. An item that only uses a contract (its files match `used_by`) is told to
read the contract's doc, not the owner's internals. A reviewer also gets the other items of the same
plan that cover the users, with their status.

Report sections and doc updates: an implementer that changes a contract ends its report with one
`## Contract <name>` section, holding the contract's updated doc text. Agents cannot write under `.aos`,
so when the item merges AOS writes that text to the contract's doc and commits it with the records. The
reviewer sends a change back without the section, and a merge without it is logged as not updated.

Drift: a changed file inside a contract that the item's claim did not cover is logged as `DRIFT #id` in
the batch log and noted on the item. It is a note only: no Needs you card, and the batch is not held.

## Goals bigger than one plan

Every plan says in `next` what is left of its goal. When the goal is bigger than one plan should hold (an
epic with many stories, a list of features), the orchestrator plans the first wave only: whole stories, in
the goal's order. It lists what is left and writes the next wave's goal. AOS keeps the goal as a *goal run*,
shown in the top bar with what is left and a Stop run button.

A goal that is one part of a bigger epic ("continue Epic 6: stories 6.4 and 6.5") starts a run for the whole
epic: the part asked for is its first wave. A plan that says it is done but still lists what is left is taken
at its list, and when it gives no next step AOS writes one from what is left.

Work the project's status files, plan or records say is being built outside AOS (by you, another tool or
another session) is never planned, even when the repository does not have it yet: it may sit on a branch AOS
cannot see. The orchestrator plans around it and asks whether to wait, take it over or build on its branch.
To keep AOS off something you are building yourself, say so in the status file (for example "in progress,
built outside AOS").

Each plan is told how many sessions AOS can run at once, and a wave takes enough whole stories to keep them
busy (about 8 to 12 items); stories that share a file share one small item the rest depend on, instead of
running one after another. When what is left of a wave cannot use the free slots (it waits on its own chain,
a lane or files another item holds) for a minute, AOS plans the next wave right away, to run beside it: the
orchestrator is told the last wave is still in flight, keeps off its files and makes items that need its work
depend on it. At most two waves run side by side.

Once everything planned since the wave began is settled (merged, reported or cancelled; nothing queued,
running, waiting for review or a batch, failed or waiting on you), AOS asks the orchestrator for the next
wave by itself. The request repeats the whole goal, says to plan only work inside it, and gives the
orchestrator's own list of what is left. A wave whose item failed waits until that item is retried or
cancelled. With "Work without me" on, a failed item gets one more try by itself, and an item the orchestrator
could not settle (failed, or a question left for you) no longer holds up the next wave. If plans need your
approval, each wave's items wait in Needs you as usual. In "epics" mode, a run for another epic than the
one named moves the chapter on to that epic. In "goals" mode, the next wave does not end the chapter.

The run ends when a plan says nothing is left. It stops early when:

- it reaches `goal_runs.max_waves` waves;
- `goal_runs.max_stalled_waves` waves in a row merge nothing;
- its spend reaches `goal_runs.max_spend_usd`;
- a plan for the next wave fails three times (AOS waits five minutes between tries);
- in a game project, the playtest finds the core loop broken two waves running, or its fun score falls by
  `goal_runs.fun_drop_stop` (2) or more from one wave to the next ([Game checks](game-dev.md#game-checks-did-it-get-built-is-it-fun-does-it-look-right));
- you press Stop run.

Each end shows in Needs you, and on Telegram if it is set up, with what is left. A stopped run can carry
on from there. STATE.md shows the run on its Orchestrator line.

A new goal planned in waves takes the running run's place. When it is for the same epic, the stories the old
run had left and the new plan does not name stay in what is left, and the next wave's plan is told of them.
When it is another goal, the old run is set aside with what it had left, and Needs you asks: **Carry on after
the new goal** or **Drop it**. With "Work without me" on, it carries on by itself once the new goal is done.

### The goal check

A goal is done when it is met, not when the planner says so. Before a run would end as done, and once a
single plan of 3 or more items has settled, AOS makes one read-only `feature-review` item on that type's
tier. It gets your goal, the items and the files each changed, says for each part of the goal where it is
delivered or what is missing, and ends with `GOAL: met` or `GOAL: not met`. In a game project the playtest
counts too: the core loop must work and FUN must reach the design brief's bar ("fun bar: 8" in the brief;
7 when it names no number). A playtest that only read code, or gave no score, does not fail the goal.

Not met: AOS plans one more wave from the findings, as a goal run, at most twice per goal. After that (or at
once when `goal_runs.enabled` is off) Needs you, and Telegram, show what is missing with **Plan another wave**
and **Accept as it is**; nothing is accepted for you while you are away. A check that fails or gives no
`GOAL:` line is not repeated: the run ends as it would have and says the check gave no answer. A stopped run,
a plan of fewer than 3 items and a plan whose items were all cancelled are not checked. A workspace goal is
checked once, by its host. `goal_runs.goal_check` (Settings) turns it off.

With "Work without me" on and no run going, an empty queue does not stay empty: once nothing has been
queued, running or waiting to merge for `goal_runs.idle_plan_minutes` (5) minutes, AOS asks the orchestrator
for the project's next work, from its own plan (sprint or story status, epics, roadmap) and the records.
After `goal_runs.idle_plan_limit` (2) such plans in a row queue nothing, AOS stops asking and says so in
Needs you ("Look for work again" asks once more); any plan that queues work starts the count over.

## Orchestrators, chapters and records

The orchestrator keeps what it knows in two places. Within a chapter, it is one conversation: plans,
consults and the chat all go on in it, so it remembers what it planned and decided. Across chapters,
it is the records in `.aos/records`, which git ignores and agents only read:

- `RULES.md`: the project's rules (the training document moves here). The orchestrator only proposes
  changes; each waits in Needs you for your approval (see [Keeping the rules short](#keeping-the-rules-short)).
- `LESSONS.md`: dated lessons, each with a review date.
- `knowledge/<chapter or epic>.md`: done-when, facts with their evidence, tried and dropped, open items.
- `chapters/<n>.md`: each chapter's summary and up to ten lines of notes for the next orchestrator.
- `archive/`: closed knowledge. `STATE.md`: the current state, written by AOS from its database.

The folder is its own git repository: every change is a commit, shown on the Records tab. Each file
has a size budget in characters (Settings); the orchestrator is asked to trim one that goes over.
Merged and reported work is folded into the knowledge file by the orchestrator's next request, or by a
call of its own once it has waited `records.idle_curate_hours` (6) hours. "Keep records" in Settings
turns the folder off.

A fresh orchestrator takes over at a break: per epic you name ("Next epic" in the top bar), per goal
you plan, or, by default, when AOS decides (a merged-item weight of 15, where an item counts double
when its type is listed as heavy or it took more than one round, or a change of subject). In every mode,
a conversation whose last model call read more than 300,000 input tokens (`chapters.cost_limit`) also
hands over. That is one model call, not the whole run: an answer that reads a few files makes several
calls, and their total says nothing about the conversation's size. AOS asks once which you want, and Settings, **Automation** has it under **New orchestrator** with the weight,
the token limit and the heavy types; "New orchestrator" in the top bar starts one now. The handover
waits for a quiet point (no merge, test, review, plan, consult or chat reply half done). The outgoing
orchestrator brings the records up to date and writes its notes; the new one reads the rules, the state
and the notes and says what it understood, and AOS flags any item it names that does not exist or is no
longer in flight. The read-back lists the top-level records files, the current and the five most recent
knowledge files, and counts the rest per folder. With "Queue orchestrator plans without my approval" or "Work without me" on, that
read-back is shown and work goes on; otherwise consults wait, and new plans are refused, until you
approve or correct it in Needs you.

What a plan prompt sends. A plan does not repeat the whole project history. It sends only the reports
the records have not taken in yet, the open findings, the tried and dropped rows and the goal for this
wave. Tried and dropped lists only the chains of attempts that were given up: each once, by its last
attempt, with a short reason. A chain is left out when any attempt in it merged, applied or reported or
is still going, or when a plan replaced it. Above them, under the same cap, up to four lines say what did
not pass first time in the last 30 days (task type, send-back kind, count, one example). A line for three items
or more asks the orchestrator for a specific rule for `RULES.md`, at most two per plan and again only when
the count has doubled; a proposal waits in Needs you like any other. Everything older stays on disk: the full report list is in `.aos/reports/INDEX.md`, open findings
beyond the first few are in `.aos/findings.md`, and the starting request of a goal run is in
`.aos/goal-run.md`. Each section has a character budget (`plan_budgets` in [Configuration](configuration.md)),
and a cut section names the file with the rest. A resumed conversation gets only what changed since its
last plan, because it already holds the rest. A fresh conversation starts before a plan would pass
`chapters.cost_limit`, not after, so the first plan of a chapter never pays for a long history twice.

What the orchestrator reads stays in its conversation, and every later call reads it again. So one file read may
bring in at most 20,000 characters (`guard.orchestrator_read_chars`), and 8,000 from a log, an evidence file or
`.aos/guidance.md`. The guard refuses a larger one and says to search the file and read the part that matters;
any part can still be read. A handover under way finishes before a waiting plan is judged against the token limit.

### Keeping the rules short

Each proposed rule change says how large `RULES.md` would be after it, against its budget
(`records.budgets.rules`), in Needs you, on the Records tab and on the phone. Beside **Approve** and
**Reject**, **Trim and approve** asks the orchestrator to fold the change into the existing rules within the
budget. Nothing is written yet: the card then shows what was merged, shortened or dropped and what would
change in the file, with **Write this version** and **Discard it**. If the file changed in the meantime, AOS
asks for a new trim. A version still over the budget is asked for once more, then the card says it failed.
A proposal whose text is no longer in the file cannot be approved as it is, but it can be trimmed in.

Before it proposes a rule, the orchestrator is told to look for a setting or built-in guidance that does it
already (AOS writes both to `.aos/guidance.md` for it to search) and for an existing rule or waiting proposal
that says the same. AOS leaves out a proposal that repeats one word for word.

When AOS's built-in guidance changes, Needs you offers a review of the rules once, with **Review the rules**
and **Not now**, in a project whose rules are over 1,000 characters. The review is one orchestrator call. It
looks for rules AOS now covers, rules a setting could replace, and duplicates; each finding (at most 12)
is an ordinary proposal, and a summary goes to the chat. Nothing changes without your approval.

## Task types and packs

There are 31 built-in task types. Which of them plans offer depends on the packs that are on
([Web apps and software projects](web-and-software.md#packs-and-detection)); a type no pack lists, such as one
you added, is always offered.

| Pack | Task types |
|---|---|
| Software (always on) | `feature`, `bugfix`, `tests`, `refactor`, `design`, `docs`, `trivial`, `debugging`, `code-review`, `research`, `build-config`, `ui`, `visual-check`, `feature-review`, `migration`, `dependency`, `survey` |
| Web | `e2e`; web skills for `visual-check`, `feature-review` and `e2e` |
| Game (Unity) | `unity-scene`, `unity-editor`, `balance` |
| 3D art | `asset-3d`, `vgac` |
| Story and text | `creative-writing`, `storyboard`, `copy` |

`e2e` writes end-to-end tests that drive the running app, `migration` writes database migrations one at a
time, and `dependency` adds, upgrades or removes a package and claims the manifests and lockfiles it
changes. Details: [Task types for web and software projects](web-and-software.md#task-types-for-web-and-software-projects).

## Chat with the orchestrator

The Orchestrator panel shows this conversation itself: type in its box and press Send message (Enter),
and the reply, written live, and its action buttons appear above the box. Plan work items sends the same
text as a goal instead. Open in window shows the same conversation in the chat window. It is always the
current orchestrator; only New orchestrator starts a fresh one. You can talk to it at any time,
also while sessions, a plan or a batch are running. Ask what is happening, why an item failed, or
what to do next. You are talking to the orchestrator itself: plans, consults and the chat all go on
in one orchestrator conversation, a chapter, so it remembers what it planned and decided. Each message
gives it the work items, what waits on you, recent activity and the last 24 hours' spend (after the
first message, only what changed). While it is planning or consulted, your message waits its turn.
The reply appears in the chat as it is written ("writing..."), and the finished message replaces it
(a provider with `"chat_stream": false` sends it whole instead).

It cannot change anything itself. When something should be done it adds buttons under its reply
(plan a goal, cancel, retry or answer an item, approve the proposed items, merge and test, pause or
resume; up to 20 at a time, with a line saying how many more did not fit), marked "Not done yet. Press to do it". Nothing happens until you press one, and each runs
once. While the orchestrator has open questions about a plan, your message answers them instead.
To show it a picture, paste one (Ctrl+V) or drop a file into the box. AOS keeps it in
`.aos/evidence/pasted/` and puts `[Pasted picture: <path>]` in your message; the conversation shows the
picture; the orchestrator opens that file. Answers to an agent's question take pictures the same way. A CLI
that cannot open pictures sees only the path. Photos sent to the Telegram bot come in the same way.

"New orchestrator" clears the chat and hands over to a fresh orchestrator (see [Orchestrators, chapters and records](#orchestrators-chapters-and-records)). Chat sessions are listed as "Chat with you" in Reports.

## What each task type may do

AOS makes one short sheet of what each task type may do: change files, run Unity through AOS's wrapper, use
VGAC, add or remove packages, open a local page in a browser, use the web, or use a granted GPU or service.
What a type's line does not name, it may not do. The planner gets the whole
sheet, and so does a consult that can write or change an item, so work goes to a type that can do it. Other
consults, a session and its reviewer get only the item's own type's line.

The sheet is not written by hand. It is made from the task type settings by asking the guard what it would
let a session of each type do, so it changes when you change a setting (see
[Task type fields](configuration.md#task-type-fields) and [Guard hooks](safety.md#guard-hooks)).

## Report task types

`visual-check`, `feature-review`, `code-review` and `research` (and `vgac`, see [Game development](game-dev.md)) produce a report,
not a change. Their sessions run read-only (the provider's `plan_cmd`, or under the guard when the type
has `report_commands`, as `visual-check` and `feature-review` do for the look command and `vgac` for its
helper) in their own worktree, must cite evidence
(`path:line` and a quote, or a file name for images), hold no file locks and never merge. The report
shows on the item, which ends as *reported*; items that depend on it may then start.

Each report is also saved as `.aos/reports/<id>-<title>.md`. Every plan request lists those
files, so a goal such as "review the audits and fix what you agree with" works: the orchestrator reads
the reports it needs and copies each item's findings into that item's description (implementers cannot
see `.aos`). A plan that ends without an answer says why (for example a refused command) in Needs
you; the next plan goes on in the same chapter conversation.

### Findings become work

A problem or an idea an agent reports is kept until work acts on it, so it is not lost in a report file:

- Every report ends with one line per thing that needs work, `FINDING: <defect, and where>` or
  `IDEA: <improvement, and where>`. Implementers end theirs the same way for what they saw outside their
  own item, and leave it alone.
- Each such line is a finding with an id: `#742.2` is the second line of item 742's report. A report
  with no such lines is one finding, `#742`. (`vgac` and `research` reports are not findings.)
- Every plan request lists the open findings. The orchestrator plans the defects even when the goal does
  not name them, and the ideas that serve the goal or the design brief, and names the finding's id in the
  item that acts on it. That closes it. It may drop one with a reason (`"dismissed"` in its reply); the
  activity log shows it.
- With Work without me on, the plan for the next work takes open defects before new stories. In a game
  goal run, the checks after each wave feed the next wave the same way ([Game checks](game-dev.md#game-checks-did-it-get-built-is-it-fun-does-it-look-right)).

Items that ended with no changes (ALREADY DONE) also give findings: their FINDING: and IDEA: lines are read from the implementer's session summary, as for merged items, and appear in the open list and .aos/findings.md. A no_changes item never adds a REPORT entry.

## What review checks

Reviewers judge by reading, in a fixed order: each pass-mark condition; the whole change (other users of
what the diff changes, docs, replaced code left behind); error and boundary paths; tests; and what the
report says was left undone. A bug fix, or a change to behaviour someone relies on, needs a test or a
stated reason in the report. A review gets only the rules that can apply to its item: the test check and test
rules when the type writes tests or the change touches a test file, the traced-cause rule for `bugfix` and
`debugging`, the picture rule for types whose work is seen or an item that kept a picture as evidence, and the
rule about a failing run for a run item. A project's own text is never filtered. In the same way, a bundled
skill pasted into a brief loses its bullets written only for other task types.
The rules are AOS's own, not the model-router skill's. Proof that needs
running (compiling, tests, timing) is the batch's job, so a reviewer that finds no defect accepts and says what
the batch's test run should confirm. Apart from a missing test, it never sends back only because something is
unproven.

Before the verdict, the reviewer also gets a "Mechanical findings" list, read from the diff alone and only when
there is something to say: changed files outside the item's claim, skip or only markers added to tests,
assertions removed from tests, CI files, test configuration and lockfiles changed, stray logs, large or binary
files nobody claimed, and text that looks like a key (file and line only, never the value). These are facts to
judge, not verdicts. The item's ticket note, when it names one, is given to the normal review too.
A long report reaches the reviewer as its start (a third of the room) and its end, with its STATUS and
ALREADY DONE lines kept.

If a review sends back an attempt that changed nothing
since the previous one, there is no new round: the orchestrator is consulted, and what it cannot
settle waits for you to accept or send back.

A session that changes no file and has an `ALREADY DONE:` line under its STATUS line is not taken at its word. The
item goes to the reviewer, which has no diff: it gets the item, its pass mark, the ticket file (when the
item was planned from a ticket) and the report, and checks each claim in the repository at the file and
line the report cites. It sends the claim back when a claim does not hold there, or when the pass mark
or the ticket asks for something the report calls not done, left undone, out of scope or a follow-up.
Accepted, the item ends as *no_changes*; sent back, it goes through the usual send-back rules (the next
attempt gets the findings, tiers and rounds as for any send-back, and a "scope" send-back asks the
orchestrator). With review off, or no reviewer that can run, the claim is accepted and the activity log
says why. Your own **Accept** on such an item ends it as *no_changes* too (there is nothing for a batch
to merge).

A review that fails (the reviewer cannot run, or gives no verdict) is not a judgement, of a change or of
a claim. It is run once more by itself (once per item); if it fails again, the item waits for you with
**Accept**, **Send back** and **Review again** (on the phone: reply accept, send back, or review again).
A review you stopped is not run again by itself.

## Working on its own

AOS tries to settle problems before they reach you (settings in `autonomy`):

- A hiccup that is not the agent's fault (the app restarted, a git lock, a session that could not
  start, a CLI that never got its prompt) is retried on the same tier, up to `infra_retries` (3) times.
  Finishing a session is itself retried 3 times over about 30 seconds first, so a passing git lock does
  not lose the work. A start that fails gives back what it held at once: its slot, process, dev server,
  and the worktree and branch it made. A retry that was to resume a conversation (an answered question)
  keeps its worktree and resumes it.
- A usage limit or a lost connection is not the agent's fault either. AOS reads it only from the lines the CLI
  prints about how the run ended (Claude's `api_error` result, Antigravity's `RESOURCE_EXHAUSTED` 429), never
  from an agent's words. The work goes back to wait, keeping its conversation and using no round, and reviews,
  consults and plans wait the same way. A usage limit holds that provider until its reset time (30 minutes
  when none can be read), across restarts; other providers go on. Needs you, and Telegram, offer **Resume
  now** and **Keep waiting** (hides the card until the reset time changes). A lost connection waits 30
  seconds, then 2 minutes; the third in a row for the same work fails as usual.
- A report or check item that ends with no report is retried like other failed work (not a VGAC item).
- Before AOS restarts or stops, it waits (up to 2 minutes) for starts in progress and for each prompt to
  reach its CLI. A session that ended while AOS was not running is judged from its log: for a CLI that
  reports in JSON, a log with no result is a failure.
- After a restart, an implementer or report session is taken over only when its process is proven to be its
  own: AOS records the process's creation time when it starts it (`sessions.proc_created`) and compares that,
  so a slow worktree preparation does not make a live session look foreign, and a reused process id never
  matches. A session saved before that column existed is judged by its start, the end of preparing and its
  log's creation, and gets the value written when it is taken over, so the next restart works the same way.
  A session that cannot be taken over (a reviewer or orchestrator session, or no log) is marked lost, and its
  process is stopped only if proven its own; with any doubt the process is left running and the event log says so.
- Leftover processes: every session's process gets `AOS_SESSION_TAG` in its environment (a hash of the
  project database path, the session id and its start time), which its children and grandchildren inherit and
  keep after their parent is gone. When the session's process ends, however it ends (normal, stopped, timed
  out, signed out, model correction), the wait thread stops every process still carrying the tag and logs their
  names. The tag is read from the live process, so a reused pid cannot match, and it is rebuilt from the session
  row, so a session adopted after a restart is swept the same way. Shared services a tool starts (Unity's
  licensing client and shader compiler, build and compiler servers, git's file-watch daemon, adb, Ollama) are
  skipped. A job object was rejected: one that kills on close would end every live session at each restart.
- A failed attempt (the CLI exited with an error, the guard caught it, or it changed nothing without
  saying ALREADY DONE) is retried up the tier ladder like a send-back: each tier gets
  `review.max_rounds_per_tier` tries, then the next tier up.
  A crash with work done and a batch whose tests failed with the item merged resume the session's
  conversation the same way.
- An orchestrator reply that is not valid JSON (a slip in a long reply) is mended when it can be (a quote
  left unescaped inside a string, a raw line break), and otherwise asked for again once, in the same
  conversation, so the plan or consult behind it is kept. Only a reply that stays unreadable fails, with a
  message that says what is wrong with it.
- A question that is a choice shows one button per answer under Needs you, beside **Answer in your own words**.
  The agent gets the answer together with the question it belongs to.
- Recommendations (Settings, Automation; `needs_advice` in `.aos/config.json`: `enabled`, `provider`, `model`, `effort`,
  `per_day`; off by default, and without a model until you choose one: none has passed the trial yet). When
  a card is a real decision and has stood unchanged for a minute, a session that can only read looks for the answer
  the evidence supports. The card shows at once and can be answered without it. The option it recommends is then
  highlighted, with the reason; the quotes, each checked by AOS and named by where it stands, and what the other
  options would cost fold out below. An answer it is not sure of is shown but not highlighted.
  It can also say that none of the options fits, or that there is not enough evidence; then nothing is highlighted. A
  recommendation goes away when the card, its items, the plan documents or a quoted file change. One card is researched
  at most 3 times while it waits, and a project at most `per_day` (20) times in 24 hours. It never decides anything:
  with Work without me on, only the cards that are left for you are researched. In Telegram the message is brought up
  to date when a recommendation is ready, without a second notification.
- Pressing a button on a decision that has changed since you saw it does nothing and says so.
- Sessions are told to work through errors themselves (a failing test, a build error, a broken
  script) and to ask only for a decision the user must make, saying what they tried.
- The orchestrator is consulted, at most `consults_per_item` (2) times per item, when an agent asks
  a question (it answers if the code, training document or goal settle it), when the ladder is used
  up (it rewrites the item for one more try or splits it), and when a reviewer keeps
  sending back an attempt that changed nothing (it rewrites). Dropping an item, cancelling the items that wait for one
  that can never finish, and accepting work a reviewer keeps sending back are yours: the card under Needs you says what
  the orchestrator advises and why. With Work without me on, it decides those itself, and is asked
  once more about cards that already hold such advice when you turn it on. What it cannot settle comes
  to you, with its question. An item it leaves unsettled with no later attempt shows as `failed`, with
  Retry, Start clean and Cancel. Where it retries an item that needs a GPU or a local service, it may grant
  them with the retry.
- An item still marked running after its session ended (AOS stopped in the middle of finishing it) is
  found at startup, or within about two minutes: AOS finishes it from the session's log, or tries it again.
- Retrying an item, by hand or by itself, marks the old attempt `retried`, so it leaves Needs you.
  "Retry all failed" retries everything failed at once. Your Retry (and the one made while you are away)
  carries on from the last attempt's branch and findings; **Start clean** starts over. When that branch is
  gone, the retry starts clean and says so.

**Work without me** (top bar) lets the orchestrator stand in for you in every open repo: plans are
queued, batches merge, failed items get one more try, and questions and stuck reviews are settled by
the orchestrator. What the orchestrator suggests in the chat (plan, retry, answer, approve, merge) is
carried out without a click; cancelling, pausing and resuming stay buttons. A suggested merge also runs
by itself whenever automatic batches are on. Trust, command grants, protected files and sign-ins still wait for you. Once you
have answered a question on an item, a repeat question gets up to `autonomy.answered_question_consults`
(4) more consults before it comes back to you. It asks the orchestrator about a waiting question or
review once; only new wording is asked about again. For a failed review the orchestrator can only have it
run once more or leave it for you: it cannot accept unseen work, and a review you stopped stays yours.

Every message to you starts with who sent it: session, role, and a few words on what it is working on.
A batch held by uncommitted changes in the main checkout offers "Commit them" and "Stash them" (on the
phone: reply commit or stash).

## When agents need you

- **A checkout on another branch.** AOS merges work into the base branch and checks VGAC files in only
  there. When your checkout is on another branch, Needs you says so: which branch, how many commits it
  is behind, and the commits it has that the base branch does not (merge those first, or agents never
  see them). **Switch to main**, or **Merge it into main and switch** when the branch has commits of its
  own, does it for you: the merge runs in a temporary worktree and moves the base branch only if nothing
  else moved it meanwhile, untracked files the base branch has with the same content are cleared, and the
  checkout switches. It changes nothing, and says why, while a Unity Editor has the project open, a batch is
  merging, the merge conflicts (naming the files), or local changes would be overwritten. **Not now** hides
  the notice until the branch or either side's commits change. VGAC files that are already on the base
  branch with the same content no longer count as unclaimed.
- **Questions.** An implementer that cannot finish without a decision only you can make keeps its
  work and ends with `QUESTION: ...`. The item waits as `needs_input` (its files stay claimed). The
  orchestrator is consulted first and may answer from the code, the goal or your earlier answers; only
  what it cannot settle waits for you. A picture the question names (a path such as
  `Assets/Art/hero.png`, or the name of one the item kept as evidence) shows on the card; click it to see it
  full size. A question that speaks of screenshots without naming one shows the item's newest pictures. Any
  Needs you card shows the pictures its text names, from the project, the item's worktree and its evidence. AOS puts beside the question what the task itself says for such a
  case (its limits, "if it cannot be done", and sentences such as "if none fits, change nothing"), and
  which offered answers need a file the item may not change. It makes no model call for this and never
  answers by itself: the orchestrator judges, and says so when it lifts a limit. An answer offered to
  you that goes against the task ends with "(changes the task: ...)". Answer in the chat window: the item continues in the same
  worktree and branch and, when the provider and model are unchanged and the CLI can resume (Claude,
  Antigravity), in the same conversation. Other providers (ChatGPT/Codex, Ollama) start a fresh session
  in the same worktree, with the question and answer in the brief. The orchestrator may return up to 3
  `questions` with a plan when the goal leaves a choice open; it plans what does not depend on them, and
  your answers send it back to plan the rest in the same conversation.
- **A long answer is checked against the plan.** An answer from you of 400 characters or more (a pasted
  ticket, a spec) may bring scope the item was planned without. The item does not go on at once: the
  orchestrator is consulted (situation `rescope`) with the item's description, pass mark, files and type and
  your answer, or, for a long answer (as here), the path of the file it was saved to (see
  [Jira tickets](configuration.md#jira-tickets)). It can **keep** the item as it is,
  **rewrite** its description, pass mark and/or files, **add_items** for the part the item does not cover
  (proposed, for you to approve like a plan; the item goes on as it is), or **ask_user** (your answer stays
  with the item and the item waits for your next one). Then the item continues with your answer as usual.
  The answer is saved as `.aos\answers\<item id>-<n>.md`, and the description and later briefs refer to that
  file instead of copying the text; your answer is also kept in the item's chat, before any question the
  orchestrator asks you. A decision that arrives after the item has moved on (cancelled, say) is dropped and
  logged.
  When the consult cannot run (orchestrator consults off or used up, a failed or unreadable reply), the item
  goes on with your answer and its old scope, and the item log says the check fell back. Shorter answers and
  answers from the orchestrator or coordinator go on at once.
- **Jira sign-in.** When Jira refuses a ticket the goal names (401 or 403), Needs you says "Jira refused
  PROJ-123" and the plan goes ahead without that ticket's text. **Open Settings** opens the Jira settings,
  and **Dismiss** hides the card. The card clears when a later plan fetches its tickets and none is
  refused. See [Jira tickets](configuration.md#jira-tickets).
- **Files outside the claim.** An implementer that needs a file it does not claim ends its report with
  `NEEDS_FILE: <path> - <reason>`, one line per file, instead of editing it. Paths outside the repo,
  with `..`, patterns, and protected paths (`guard.protect`) are refused and the session is told so. If no
  other running, in-review or unmerged item holds the file, AOS adds it to the item's `files`, logs it,
  adds a chat line and resumes the same session the way an answer does, with a message naming the
  files; the count shows in the item's notes ("file grant 2 of 5"). If another item holds it, the item
  waits as `needs_input` (it keeps its claims and worktree; it is not listed under Needs you) with a note
  naming the holder, and resumes by itself, with the grant, once the holder merges or is cancelled. Only
  when the holder is itself waiting on a question, or when the item has used up `guard.max_file_grants`
  (5, refusals count too), is the orchestrator consulted; for the cap the better answer is to split the
  item. When the file was held by another item, the resumed session works on its own older copy of it, so a later merge conflict is redone as usual. An item that never writes `NEEDS_FILE` is not affected.
- **Needs you.** The header button and the tab title count what waits on you: questions, permission
  and resource requests, proposed items, stuck reviews, protected-file changes, failed items and plans,
  held batches, VGAC files, sign-ins, an untrusted repo config, and orchestrator set-up and handover
  checks. "Turn on desktop alerts" shows a notification when something new arrives; clicking it opens
  the question's chat, or the Needs you list.

## Model and effort check

Every Claude session (implementer, report, reviewer, orchestrator, optimizer, consult) is checked against the `--model` it was started with. Each assistant record in the stream-json log carries `message.model`; a json-mode run lists its models in the result's `modelUsage`. `<synthetic>` records and sub-agent records are skipped, and the version must be exact: a `[1m]` suffix, a date suffix or an entry in the provider's `model_aliases` count as the same model, another version (`claude-opus-5-1` for `claude-opus-5-5`) does not. A bare family word (`opus`) names no version, so the first model served is held and any later change is a mismatch. On a mismatch AOS writes a `session` event naming both models, records the served model and the count on the session row (`served_model`, `model_mismatches`, `model_fixes`), stops the process and resumes the same conversation (`--resume`) with the asked-for `--model`, the same `--effort` and the note "AOS: you were served X instead of Y; you are back on Y at E effort. Carry on where you left off." This runs inside the same session: no attempt is used and nothing escalates. Resuming is used because the CLI reads its prompt from a stdin that is closed once the prompt is delivered, so a model switch cannot be sent to the live process. After 2 corrections an implementer or report session is stopped and ends as an infrastructure fault (retried like a restart, no round used); a second fault on the same item leaves it failed in Needs you (Retry, Start clean, Cancel), and Work without me does not retry it. A read-only role is let finish its answer after its 2 corrections. The stopped run writes no result event, so its tokens are read from its assistant records and added to the session's totals (and its cost too when the provider has a `prices` entry); the CLI's own total for the resumed run may or may not include it. Reports shows the counts per model and role. Only the model is checked: nothing in the stream-json output records the reasoning effort, so AOS sets it with `--effort`, restores it on every correction, and cannot confirm it from the output. It never asks the model what its effort is. A Claude model configured with no effort runs at the CLI's default, which AOS cannot read: Settings labels such a choice "Effort not set (CLI default)" and one Needs you card lists the places (Open Settings, or Not now to hide it until the list changes); AOS never picks an effort for you. Each session's row records the effort that was sent, empty when none was. Other providers are not checked. The code is `aos/modelcheck.py`.

## Reading a session's log

The Log button opens a session's or batch's log as readable steps, like a chat: what the agent said,
each tool it used as one line ("Ran: ...", "Read PlayerMotor.cs", "Edited calc.py", with how long it
took), and how it ended (time, turns, tokens and list price). A tool's input and output, the agent's
thinking, skill text handed to it and the command AOS started it with are folded away; click a line
to open it. The log opens on the session's initial prompt, what it was asked to do. Failed tools are
marked in red. It works for Claude Code, Antigravity and Codex output,
and splits plain-text logs (Ollama, batches) at each command. "Raw log" shows the file as it is; the
choice is remembered. Both follow the log live while a session runs.

## Item statuses

The statuses an item can have, and the groups the code tests them by, are named in `aos/status.py`, which also
holds the status changes AOS expects. A change it does not expect is still saved. The first time each pair of
statuses (from, to) turns up, AOS adds one `status` line to the events, so a new path shows in the log without
a line for every change.

## Dashboard tables

Work items, Sessions, Batches and Activity fold away by clicking their heading (Work items starts
folded; on a phone it starts open and the other three folded). In Settings, Task types has one line per type; click one to change it. Work item rows are one line; click one to see all of it (description, pass mark, check,
branch, worktree, notes, review). Every table has filters under its headings: a list for columns
such as status, type, tier, model and role, text for title, files, branch and notes. Items, sessions
and batches show when they started and ended. "Clear finished", "Show cleared" and "Delete cleared"
sit in the top bar. "Clear finished" hides finished items, finished sessions and finished batches,
and "Show cleared" brings them back. An attempt that was retried or sent back counts as finished even
while the new attempt that replaced it is still open, so only the current attempt stays on the board;
an item that failed, hit a conflict or failed its tests stays until you retry or cancel it. A session
stays while it runs, while it is the latest session
of an item still shown, or while it is a consult about an item waiting on you; earlier sessions of a
live item are cleared, and the item keeps their count and cost. Housekeeping runs hourly: finished work
older than `housekeeping.clear_after_days` (default 7) is cleared. Cleared work older than
`housekeeping.delete_files_after_days` (default 30) loses its files: logs, the prompts beside them,
evidence, and any worktree or branch it left. Older than `housekeeping.delete_after_days` (default
120) its database rows are deleted too, with activity entries that old. The rows are small and are
what Reports and the optimizer read, so they outlive the files. "Delete cleared" deletes all cleared
work, files and rows, now. Anything a
live item still depends on, descends from or starts from is kept. Both day counts are in Settings
(0 turns a step off). The orchestrator's "tried and dropped" list only sees items not yet deleted;
what earlier work learned stays in the records (`.aos/records`: `LESSONS.md` and `knowledge/`), which
housekeeping never deletes.

## How agents write tests

Implementer briefs for code work include test-writing rules (`aos/testing.py`, or the project's
own `.aos/TESTING.md`) and a list of the existing tests that already touch the item's files, so
agents extend tests instead of duplicating them. The rules: test behaviour someone relies on, bugs that
happened, branching logic and costly invariants; not getters, constants, engine or library behaviour;
one parameterized test for cases that differ only in inputs; the lowest, fastest test level that reaches
the behaviour; each new test shown to fail on a planted bug; at most `testing.max_new_tests_per_item`
new cases (default 6) without a stated reason. The reviewer is told how many test cases the change adds
and removes and sends back tests that break these rules. The orchestrator plans tests inside the item
that changes the behaviour and writes pass marks as behaviours rather than counts.
