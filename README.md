# Agent Orchestration Station (AOS)

A local coordinator for several coding agents working on one git repository at once. One
orchestrator model plans; implementer models (Claude Code, Antigravity `agy`, ChatGPT through OpenAI's Codex CLI, or Ollama) each do
one work item in their own worktree; finished work is merged and tested in batches.

![The Work tab: hardware, the orchestrator, and work items across models and tiers](docs/screenshots/work.jpg)

**What it does for you**

- **Plans and splits the work.** Describe a goal; the orchestrator turns it into work items with
  files, a pass mark and dependencies, and you approve them.
- **Runs many agents at once, safely.** Each item gets its own session, worktree and branch, and a
  guard checks every file edit and command.
- **Picks the cheapest model that can do the job.** Each task type has cheap, mid and top tiers;
  work that keeps failing moves up a tier on its own.
- **Reviews, merges and tests.** A reviewer model checks each item; ready work is merged and tested
  in batches.
- **Only asks you what it must.** The orchestrator answers most agent questions itself. The rest
  reach you as buttons or short replies, in the dashboard or on your phone through Telegram.
- **Shows what it costs.** Spend and tokens per hour, by session type, and by task type and model,
  so you can tune routing for accuracy per dollar.

## A look around

| | |
|---|---|
| ![Work items with their tier, model, branch and status](docs/screenshots/work-items.jpg) | ![An agent asks a question and the orchestrator answers it](docs/screenshots/chat.png) |
| **Work items:** each with its task type, tier, model, branch and status. | **Questions:** an agent asks, the orchestrator answers, and you only step in when needed. |
| ![Spend and tokens per hour, and a breakdown by session type](docs/screenshots/reports-spend.jpg) | ![Success, first-pass rate and cost per merge by task type and model](docs/screenshots/reports-tuning.jpg) |
| **Spend:** list price and tokens per hour, split by planning, implementers, reviewers and reports. | **Tuning:** success rate, first-pass rate and cost per merge for every task type and model. |
| ![Task types with cheap, mid and top models](docs/screenshots/settings-models.jpg) | |
| **Routing:** pick the cheap, mid and top model for each task type, plus the orchestrator and reviewer. | |

## Run it

```powershell
.\run.ps1
```

The first run makes a `.venv` and installs `psutil` and `Pillow`. The dashboard opens at http://127.0.0.1:8877
(use `-Port` to change it). Open repositories from the dashboard: type a path or use Browse (a
folder picker opens on your desktop). Several can be open at once; switch between them with the
selector at the top. Open repositories are remembered and reopened next time
(`.aos-app.json`). `.\run.ps1 C:\path\to\repo` still works and opens that one at start.

All open repositories share one hardware budget: CPU cores, RAM, VRAM and `max_sessions` count
sessions from every open repo. A repo must have at least one commit; its base branch defaults to
the branch it is on when first opened. A repo with running sessions, a batch or a plan in progress
cannot be closed. Everything the app stores for a repo is in `<repo>\.aos\`
(config, SQLite state, logs), which it adds to the repo's local git exclude list. Worktrees go next
to the repo, in `<repo>.worktrees\`.

## Chat with the orchestrator

The Chat button in the Orchestrator panel opens a conversation with the orchestrator at any time,
also while sessions, a plan or a batch are running. Ask what is happening, why an item failed, or
what to do next. You are talking to the orchestrator itself: plans, consults and the chat all go on
in one orchestrator conversation, a chapter, so it remembers what it planned and decided. Each message
gives it the work items, what waits on you, recent activity and the last 24 hours' spend (after the
first message, only what changed). While it is planning or consulted, your message waits its turn.

It cannot change anything itself. When something should be done it adds buttons under its reply
(plan a goal, cancel, retry or answer an item, approve the proposed items, merge and test, pause or
resume), marked "Not done yet. Press to do it". Nothing happens until you press one, and each runs
once. While the orchestrator has open questions about a plan, your message answers them instead.
"New orchestrator" clears the chat and hands over to a fresh orchestrator (see Orchestrators,
chapters and records). Chat sessions are listed as "Chat with you" in Reports.

## Orchestrators, chapters and records

The orchestrator keeps what it knows in two places. Within a chapter, it is one conversation: plans,
consults and the chat all go on in it, so it remembers what it planned and decided. Across chapters,
it is the records in `.aos/records`, which git ignores and agents only read:

- `RULES.md`: the project's rules (the training document moves here). The orchestrator only proposes
  changes; each waits in Needs you for your approval.
- `LESSONS.md`: dated lessons, each with a review date.
- `knowledge/<chapter or epic>.md`: done-when, facts with their evidence, tried and dropped, open items.
- `chapters/<n>.md`: each chapter's summary and up to ten lines of notes for the next orchestrator.
- `archive/`: closed knowledge. `STATE.md`: the current state, written by AOS from its database.

The folder is its own git repository: every change is a commit, shown on the Records tab. Each file
has a size budget (Settings); one over it gets trimmed. Merged and reported work is folded into the
knowledge file by the orchestrator's next request, or by a call of its own after a few idle hours.

A fresh orchestrator takes over at a break: per epic you name ("Next epic" in the top bar), per goal
you plan, or, by default, when AOS decides (about 15 merged items, a change of subject, or a
conversation whose last call read more than 150,000 input tokens). AOS asks once which you want;
"New orchestrator" in the top bar starts one now. The handover waits for a quiet point (no merge, test,
review, plan or consult half done). The outgoing orchestrator brings the records up to date and writes
its notes; the new one reads the rules, the state and the notes and says what it understood. With
"Queue orchestrator plans without my approval" on, that read-back is shown and work goes on;
otherwise plans and consults wait until you approve or correct it in Needs you.

## Reading a session's log

The Log button opens a session's or batch's log as readable steps, like a chat: what the agent said,
each tool it used as one line ("Ran: ...", "Read PlayerMotor.cs", "Edited calc.py", with how long it
took), and how it ended (time, turns, tokens and list price). A tool's input and output, the agent's
thinking, skill text handed to it and the command AOS started it with are folded away; click a line
to open it. Failed tools are marked in red. It works for Claude Code, Antigravity and Codex output,
and splits plain-text logs (Ollama, batches) at each command. "Raw log" shows the file as it is; the
choice is remembered. Both follow the log live while a session runs.

## How work flows

1. **Plan.** Type a goal in the Orchestrator box. The orchestrator model reads the repo (read-only,
   in the main checkout) and returns work items, each with a task type, the files it may change, a
   pass mark set before any work, an optional targeted check, dependencies and a priority. Its prompt
   carries the model-router skill's routing and splitting rules, the project's training document,
   the work in flight and the "tried and dropped" list. Items arrive as *proposed*; approve them, or
   turn on "Queue orchestrator plans without my approval". You can also add items by hand.
2. **Route.** Every task type has three tiers (cheap, mid, top), each a provider and model. Items
   start on the task type's default tier. The orchestrator may start an item higher only with a stated
   reason; without one it stays on the default (skill section 5). You can change an item's tier while
   it is proposed or queued.
3. **Schedule.** Every 2 seconds the scheduler starts queued items when:
   - their dependencies (or a later attempt at them) are merged,
   - none of their claimed files is held by another running, in-review or unmerged item,
   - the provider is under its concurrency limit, and its local service (Ollama) is running,
   - the CPU cores, RAM and VRAM the task type reserves are free (live readings plus reservations,
     with the headroom in settings).
4. **One item, one session, one worktree.** Each item gets a fresh session on a new branch
   `agent/<item>-s<session>-<slug>` in its own worktree. Its brief follows the skill's standard:
   pass mark, files to change, files to keep off (those other items hold), shared resources, the
   targeted check, report format and the training document's Briefs section.
5. **Watch.** Every 10 seconds the app reads each running worktree's changed files and flags edits to
   files the item does not hold.
6. **Check and review.** When the CLI exits, the app commits the worktree and runs the item's
   targeted check (without a shell, and only if it starts with an allowed program). A failing check
   sends the item back at once. Otherwise a reviewer model (Sonnet by default) reads the diff against
   the pass mark, with the skill's review rules, and accepts it or sends it back with numbered
   findings. You can also accept or send back by hand.
7. **Send-backs and escalation.** A send-back becomes a new item that starts from the previous
   attempt's branch, with the findings in its brief. On the same tier it carries on in the previous
   session's own conversation and worktree, and is sent only the findings, so it keeps what it
   tried and why. It starts a fresh session instead after a round that changed nothing, on a move up
   a tier, or once the conversation reads more than `review.resume_limit` (120,000) tokens a call; a
   fresh session gets the last one's report. `review.resume_retries` turns this off. After
   `review.max_rounds_per_tier` attempts (3) on one tier, the next attempt moves up a tier; after
   the top tier it waits for you.
8. **Batch merge and test.** When enough items are accepted, the app merges them on an integration
   branch and runs your test command **once**. If it passes, the base branch fast-forwards. If it
   fails, the batch is split in halves to find the culprits; conflicts are redone on the new base and
   test failures go back through step 7.
9. **Routing log.** Every session (implementer, reviewer, orchestrator) adds one row to the
   model-router skill's `~/.claude/model-router/routing.log`, with its model and reason.

The model-router skill is read from `skill_dir` (default `aos:model-router`, the copy bundled in
`aos-skills/`) at run time;
if it is missing, built-in rules are used. The training document is `training_doc`, or
`<repo>\.aos\TRAINING.md` if that is empty (start from the skill's `templates/training.md`).

## Report task types

`visual-check`, `feature-review`, `code-review` and `research` produce a report, not a change. Their
sessions run read-only (the provider's `plan_cmd`, or under the guard when the type has
`report_commands`, as `visual-check` and `feature-review` do for the look command) in their own worktree, must cite evidence
(`path:line` and a quote, or a file name for images), hold no file locks and never merge. The report
shows on the item, which ends as *reported*; items that depend on it may then start.

Each report is also saved as `.aos/reports/<id>-<title>.md`. Every plan request lists those
files, so a goal such as "review the audits and fix what you agree with" works: the orchestrator reads
the reports it needs and copies each item's findings into that item's description (implementers cannot
see `.aos`). A plan that ends without an answer says why (for example a refused command) and
the next plan starts a fresh orchestrator conversation.

## Screenshots and the look command

An image a session opens stays in its conversation and is read again on every later step, so a long
visual pass full of screenshots is the most expensive kind of session. AOS keeps images out of sessions:

- **A scratch folder per session**, `<worktree>\.aos-scratch\` (git-ignored, never committed). Sessions
  save screenshots, renders, long logs and dumps there, and their `TEMP` and `TMP` point inside it
  (`vision.redirect_temp`). It is emptied when a session starts and deleted when it ends; an item that
  waits on your answer keeps it for the resumed session.
- **Evidence is kept.** Images a session puts in `.aos-scratch\evidence\` move to
  `.aos\evidence\item<id>\` when it ends, and report text pointing at them is rewritten to the new path.
  They are deleted with the item (housekeeping).
- **The look command**, `aos\look.py`, which every brief explains. The session never opens the image:
  - `look.py check <image> --check "..." [--check "..."]` sends a shrunk copy to a cheap vision model in a
    separate one-off call and prints one PASS, FAIL or UNSURE line per check (exit 1 if any is not PASS).
  - `look.py ask <image> "<question>"` gives a short answer.
  - `look.py diff <image> <baseline>` compares pixels with no model: the share of changed pixels, the
    changed areas and a marked copy (default tolerance 0.1%; raise `--tolerance` for animated scenes).
  - `look.py shrink <image>` makes a small copy, for the rare case the session must open it itself.

The vision call is Claude Code started lean (only the Read tool, no MCP servers, skills or settings) on
`vision.model` (default `claude-haiku-5-5`), with images shrunk to `vision.max_edge` pixels (default
1280). Measured: about 2.5-3.5k tokens and $0.0006-0.0009 list price per call, against about 2,700
tokens for one 1920x1080 screenshot opened in a session and then carried on every later step.

Look calls use tokens, so the dashboard counts them. Each call is written to `.aos\logs\look.log` and
read into the state every 30 seconds and when a session ends, tied to the session that made it and that
session's item. A call's tokens and list price count toward its item and task type (item tokens, cost
per merge, escalations, Reports), because they are part of what the work cost. Where spend is broken down
by who spent it, they are their own **Vision** group ("Look (vision)" in the by-type table, a "look
(vision)" row in Token use), so the vision model's tokens are never mixed into the session's model. A
session's Tokens and List price cells show its look calls as "+N look". `vision.cmd` replaces the command
(a JSON list with `{model}`; the prompt goes on stdin; it must print Claude's `--output-format json`).
Sessions on every provider can use it, since it runs as a command.

## 3D assets: VGAC, Blender or Unity

Three task types make or use 3D work. The orchestrator picks by what an item delivers:

| Task type | For | Examples |
|---|---|---|
| `vgac` | A new look that is organic, textured, rigged or animated, made with the Video Game Asset Creator | creatures, characters, NPCs, weapons, held items, props with character, vehicles, buildings, plants, tileable textures |
| `asset-3d` | Geometry where the numbers are the spec, or an edit to a mesh that exists, as Blender scripts | modular kit pieces, greybox blockouts, collision meshes, simple geometric props, pivot, scale, decimation and UV fixes, renders and icons |
| `unity-scene` | Unity work done by editing text; it cannot run Unity | game code, editor scripts and generators, small text edits to scenes and assets |
| `unity-editor` | Work that needs Unity itself to run | running generators and menus, prefabs and assets Unity must create, Addressables, imports, editor audits and EditMode tests |

A creature is two items: a `vgac` item that makes it, then a `unity-scene` item that depends on it and
wires the prefab into the game. While a mechanic is still changing, the orchestrator plans primitives or
a Blender blockout instead, and leaves VGAC (15 to 30 minutes of GPU time per asset) until the design
settles.

How a `vgac` item runs:

- It waits until VGAC answers on `http://127.0.0.1:8765` ("VGAC is not running: open it") and runs one
  at a time. Its time limit is 4 hours, not the usual hour.
- The session uses the bundled `vgac-unity-assets` skill. It may run that skill's helper script and
  nothing else beyond reading; it changes no file in its worktree.
- VGAC imports what it makes into the Unity project the game's VGAC project is linked to, which must be
  the main project folder, not a worktree. With the Unity Editor open there, the Editor imports it.
- The item ends as a report: each asset, its prefab path, its Animator parameters and sockets, failed
  checks, and the new files under `Assets` for you to commit. VGAC writes them into the main checkout
  directly, so they stay there as new, uncommitted files until you commit them; batches go on meanwhile.
- AOS notes what was uncommitted under `Assets/VGAC/` (and `Assets/VGAC.meta`) in the main checkout when
  the session starts, and compares when it reports: the paths that are new or changed are the item's VGAC
  files. Your own uncommitted files there are left out. If the app restarted mid-session, the paths the
  report names are used instead. Files an earlier, failed attempt at the same item left there count too.
- An item that depends on a `vgac` item does not start until those files are on the base branch, because
  its worktree is cut from it. It shows "waiting for VGAC files from #N to be committed to main: ...".
  While it waits, each check looks again in the asset's folders (`Assets/VGAC/<Name>/` and their `.meta`
  files): files that appeared or changed since the report, such as a `.meta` the Unity Editor writes
  later or an import it took from `_incoming/`, join the list. Files that were already uncommitted there
  before the session started, and have not changed since, stay out.
- Needs you then lists the files with a **Commit them** button (and Telegram sends the same notice with a
  Commit button, or reply `commit`). It commits exactly those files to the base branch in the main
  checkout and nothing else. It refuses when the main checkout is on another branch or has other staged
  changes; unstaged edits elsewhere are left alone. Committing them yourself works just as well: the
  dependent item starts once the files on the base branch match the ones on disk.


## Work that needs Unity to run (`unity-editor`)

Ordinary sessions cannot start Unity: each works in its own copy of the project, where Unity would
import everything from scratch, and Unity locks the folder it opens. Work that only Unity can do goes
to the `unity-editor` type instead, and the orchestrator splits stories that way: a `unity-scene` item
writes the code and the editor generator, then a `unity-editor` item that depends on it runs the
generator and the audit and commits what they make.

- **The lane.** `unity-editor` items run in one persistent copy of the project
  (`<worktrees>/_lane-unity-editor`). It is switched to each item's branch and cleaned, but keeps its
  Library, so Unity imports only what changed. On its first run it copies the main checkout's Library
  once. One item uses the lane at a time, until it is merged, sent back or cancelled.
- **Starting Unity.** The session may run Unity only through AOS's wrapper:
  `python -X utf8 <AOS>/aos/unity_cmd.py -executeMethod Namespace.Class.Method`. The wrapper runs Unity
  headless on the lane's project (it ignores any `-projectPath` the session gives), prints the error
  lines and the end of the log, saves the full log in `.aos/logs`, and returns Unity's exit code.
  Unity.exe itself and the Unity MCP tools stay refused, so nothing touches the project you have open.
- It waits while Unity is not installed or its path is not set, and has a 3 hour time limit.

## Headless Unity and Blender

A targeted check or a batch check that starts with `unity` or `blender` runs that program headless:

- `unity -executeMethod Build.Check` becomes `Unity.exe -batchmode -nographics -projectPath <worktree project> -logFile - ... -quit`
  (`-quit` is added unless the command uses `-runTests`, which quits by itself).
- `blender scenes/rock.blend -P checks/rock.py` becomes `blender.exe -b --python-exit-code 1 ...`, so a
  failing script fails the check.

The program is found automatically (the Unity editor matching the project's `ProjectVersion.txt`, the
newest Blender), or set in Settings. While a tool runs, the app reserves its CPU, RAM and VRAM
(`tools.<name>`), so it does not start sessions into a machine that a Unity import is filling.

Unity is special: it locks its project folder, and each worktree is a separate project that would
import everything from scratch. So by default (`tools.unity.where: "batch"`) Unity runs only in the
integration worktree, one run at a time across all open repos, and that worktree keeps its Library
between batches. Add Unity checks under "Batch checks" in Settings. "Copy Library once" seeds the
integration worktree from the main checkout's Library to skip the first import (it can be many GB).

## Providers

Set in Settings. Command templates take `{model}`, `{brief_file}` and `{conv}`; `effort_args` take `{effort}`.

| Provider | Default command | Kind |
|---|---|---|
| claude | `claude -p --model {model} --output-format stream-json --verbose --permission-mode acceptEdits` (brief on stdin) | agent: edits files itself |
| antigravity | `agy --model {model} --mode accept-edits --output-format stream-json -p=Read the task brief in {brief_file}...` | agent |
| chatgpt | `codex exec --json --model {model} --sandbox workspace-write -c approval_policy=never --skip-git-repo-check -` (brief on stdin) | agent |
| ollama | `ollama run --nowordwrap --hidethinking {model}` (brief and current file contents on stdin) | text: the app writes the `=== FILE: ... ===` blocks the model returns |

**Reasoning effort.** Claude and ChatGPT models have an effort picker next to the model, for each tier,
the orchestrator and the reviewer. Claude takes low, medium, high, xhigh or max (`--effort`); ChatGPT
takes the levels each model lists, up to max (`-c model_reasoning_effort=...`; "ultra" is left out,
since it hands work to sub-agents of its own). "Default effort" leaves it to the
CLI. Reports show the effort next to the model, so you can compare, for example, Sonnet on high
against Opus on medium.

**ChatGPT.** Install OpenAI's Codex CLI (`npm i -g @openai/codex`) and sign in with `codex login`
(a ChatGPT account or an API key). No default tier uses it. Settings lists the models Codex offers
(`codex debug models`), without the ones it marks hidden. Tested with codex-cli 0.175: implementer,
reviewer and orchestrator all ran on it, and the work merged through a tested batch. Codex runs in its own workspace-write
sandbox, which keeps edits inside the worktree, but AOS's guard is not attached to it (Codex asks you
to trust hooks in its own interface first), so the per-command checks below do not apply.

**A provider that is not installed.** Settings marks it "(not installed)". Items routed to it wait in
the queue with that reason, reviews wait if it is the reviewer, planning refuses if it is the
orchestrator, and Needs you (and Telegram) says which provider is missing and what uses it. Nothing
fails; install the CLI or pick another provider and the work carries on.

**A provider that is signed out.** Claude Code, Codex and Antigravity keep their own sign-ins, and a
sign-in can expire or be lost. AOS notices in two ways: before a session starts, it runs the
CLI's own status check (`claude auth status`, `codex login status`, `agy login --status`) at most
every 10 minutes, and while a session runs, it watches for the CLI saying it is signed out ("Not
logged in", a 401, or Antigravity's "Authentication required") and stops it at once, instead of
letting it retry or wait 60 seconds on a browser sign-in page. Either way, AOS holds that provider:
- Nothing new starts on it. The item that hit it goes back to the queue, and no failed attempt is
  counted. It carries on later in the same worktree.
- Reviews wait if it is the reviewer. If it is the orchestrator, chat and planning say so, and a
  consult waits and runs again once you have signed in.
- Needs you (and Telegram) shows **Sign in**, which opens a console window running the CLI's own
  sign-in (`claude auth login`, `codex login`, `agy login`), and **I've signed in**.
- AOS asks the status command every 15 seconds and carries on by itself once it passes.

AOS never handles the token: the CLI stores it. A provider entry can set its own `auth`, with
`signed_out` (regexes over the session log), `status` and `login` commands; `"auth": {}` turns the
check off.

Ollama is off by default and no default tier uses it. Start it from the Machine panel ("Local models
(Ollama): Start"); items on a tier that uses it wait while it is stopped. "Stop and unload" ends the
Ollama that AOS started, which unloads its models; one started elsewhere is never stopped, and
AOS stops its own Ollama when it exits. VRAM for an Ollama model is estimated as
1.2 x its size on disk + 0.5 GB. If no GPU has that much free, the item still starts with the model
split between GPU and system RAM (slower), as long as RAM can hold it; turn this off with
`limits.allow_cpu_offload: false`. Small local models follow the file-block format unreliably and
sometimes rewrite more than asked; the batch test is what catches that, so give them a test command.

Implementers may run commands in their worktree, each one checked by the guard; the full test suite
still runs in batches. See "Running commands" below.

The orchestrator remembers its conversation between plans (Claude `--resume`, agy `--conversation`).

### Dev mode

`.\run.ps1 -Dev` (or `python -m aos --dev`) restarts AOS when a file under `aos/` changes. A change
runs only after it compiles and AOS imports; otherwise the dashboard shows the error and the old
AOS keeps running. Agent sessions keep running across the restart, and the page reconnects by itself.
Ctrl+C stops AOS and the sessions it runs, as without dev mode.

## Tests

```powershell
.venv\Scripts\python tests\test_flow.py
```

Uses a fake agent: checks file locks, parallel sessions, worktrees, batch splitting and follow-ups.
`tests\test_app.py` checks that two open repos share one session and hardware budget.
`tests\test_review.py` checks review, send-backs, the tier ladder, targeted checks and the routing log.
`tests\test_tools.py` runs real headless Blender checks, a stand-in Unity (one at a time, reserved) and report items.
`tests\test_optimize.py` checks the optimization analyst: its settings, the data it reads, and applying its suggestions.
`tests\test_look.py` checks the look command (with a stand-in vision model) and the scratch folder and evidence.
`tests\test_units.py` checks path claims, the check allowlist, file blocks, parsing and the API guard.
`tests\test_signin.py` checks each CLI's signed-out message, the early stop, the hold and the carry-on after signing in.
`tests\test_fixes.py` checks plan dependencies, pause, edit, follow-up dependencies, dirty checkouts and cleanup.
`tests\test_restore.py` checks the coordinator's restores: generated files, `RESTORE:` lines and the orchestrator's `restore`.
`tests\test_vgac.py` checks that an item waits for a vgac item's files to be committed, and the one-click commit.
`tests\live_guard.py` runs one cheap real Claude and one Antigravity session to prove the guard hooks fire.
`tests\live_orchestrator_reports.py` asks a real orchestrator (Antigravity by default) to plan from a saved audit report.
`tests\live_unity_shards.py` runs a split Unity test run for real (needs a small Unity project with EditMode tests in `.tmp\unity-shard`).
`tests\live_unity.py` runs real headless Unity in a batch (needs a small committed Unity project in `.tmp\unity-real`).
`tests\live_check.py` runs real Claude and Antigravity sessions on a throwaway repo (costs a few cents).

## Working on its own

AOS tries to settle problems before they reach you (settings in `autonomy`):

- A hiccup that is not the agent's fault (the app restarted, a git lock, a session that could not
  start) is retried on the same tier, up to `infra_retries` (3) times. Finishing a session is itself
  retried 3 times over about 30 seconds first, so a passing git lock does not lose the work.
- A failed attempt (the CLI exited with an error, the guard caught it, or it changed nothing without
  saying ALREADY DONE) is retried up the tier ladder like a send-back: each tier gets
  `review.max_rounds_per_tier` tries, then the next tier up.
  A crash with work done and a batch whose tests failed with the item merged resume the session's
  conversation the same way.
- Sessions are told to work through errors themselves (a failing test, a build error, a broken
  script) and to ask only for a decision the user must make, saying what they tried.
- The orchestrator is consulted, at most `consults_per_item` (2) times per item, when an agent asks
  a question (it answers if the code, training document or goal settle it), when the ladder is used
  up (it rewrites the item for one more try, splits it, or drops it), and when a reviewer keeps
  sending back an attempt that changed nothing (it accepts or rewrites). What it cannot settle comes
  to you, with its question.
- Retrying an item, by hand or by itself, marks the old attempt `retried`, so it leaves Needs you.
  "Retry all failed" retries everything failed at once.

Every message to you starts with who sent it: session, role, and a few words on what it is working on.
A batch held by uncommitted changes in the main checkout offers "Commit them" and "Stash them" (on the
phone: reply commit or stash).

## Reports

The Reports tab starts with metrics for the last 24 hours, 3 days, 7 days or 30 days:

- **Spend and tokens per hour:** stacked charts by planning, consults, implementers, reviewers and
  reports. Each session's tokens and list price are spread over the hours it ran.
- **By session type:** sessions, input and output tokens, cache share, list price, share of spend,
  and cost per session and per running hour. Implementers are split by task type.
- **Tuning (task type by model):** attempts, merges, send-backs, failures, success and first-pass
  rates, escalations away from that model, cost per merge, and what failed attempts cost. Use it
  to pick each task type's models.
- **Reviewers:** send-back rate, and misses (work passed that then failed the batch tests).

Sessions whose CLI reports tokens but no cost (Antigravity) show "no price"; their tokens still count.

Below the metrics it shows, per task type over all time, how many items merged on the first try, were retried,
escalated or dropped, attempts per item, tokens (and how many went to attempts that did not merge) and
list price per merged item; every escalation (from which provider and model to which, why, and what
the lower tier spent first); and every orchestrator consult with its decision and cost. Escalations
and consults are kept in their own tables, so housekeeping does not erase them.

Every table sorts by a click on a column heading (again to reverse, a third time for the original
order) and filters by the box under each heading: text, or a number with `>`, `<`, `>=`, `<=` or `=`
(`>5`, `<1k`, `>=50%`). "Per 1M tokens" is list price divided by all tokens (input, cache and output),
so a model that is dear per token stands apart from sessions that are simply long.

**Inferences and optimizations.** "Draw inferences and suggest optimizations" starts a read-only agent
that reads the data behind these reports (written to `.aos/optimize/data.json`) with the bundled
`model-optimizer` skill, and says whether each task type, the reviewer and the orchestrator run on the
right model, tier and effort for the results they get. It returns a summary, findings with their
numbers, up to 10 suggested setting changes with their confidence and sample size, and what more data
would settle. "Apply" makes a suggested change in Settings (after you confirm); nothing changes until
you do. The agent's provider, model, effort and how far back it reads are set in Settings, on the
Optimizer row; by default it uses the orchestrator's. Its sessions show as "Optimization analysis".

## When agents need you

- **Questions.** An implementer that cannot finish without a decision only you can make keeps its
  work and ends with `QUESTION: ...`. The item waits as `needs_input` (its files stay claimed). Answer in
  the chat window: the item continues in the same worktree and branch and, when the provider and model
  are unchanged and the CLI can resume (Claude, Antigravity), in the same conversation. Text-mode
  providers get the question and answer in the brief instead. The orchestrator may return up to 3
  `questions` with a plan when the goal leaves a choice open; it plans what does not depend on them, and
  your answers send it back to plan the rest in the same conversation.
- **Needs you.** The header button and the tab title count what waits on you: questions, proposed
  items, stuck reviews, failed items and plans, held batches. "Turn on desktop alerts" shows a
  notification for each new one; clicking it opens the chat.
- **Voice.** In the chat window, "Read aloud" speaks each new question, and "Speak" dictates your
  answer with the browser's speech recognition (Edge and Chrome; they send the audio to Microsoft or
  Google to transcribe). Win+H, Windows dictation, works in any text box too.
  - **Cloned voices (optional).** Read aloud can use a copy of a real voice, yours or anyone's who
    agrees, made on this PC with Chatterbox (MIT licence) from a recording. Nothing leaves this PC.
    Set it up in Settings under "Read aloud voice":
    1. **Install** the engine: a one-time download of about 8 GB into `voice\` (PyTorch with CUDA
       4.3 GB, the model 3 GB). It's quick with an NVIDIA graphics card, and works without one but
       slowly. It needs uv, or Python 3.10 to 3.12. It runs `voice\setup.ps1`, and you can run that
       yourself too.
    2. **Add a voice:** give it a name, then **record** the line shown or **use a clip** (any audio
       file the browser can play, of any length). Pauses and silent stretches are closed up, and the
       first 20 seconds of speech are kept. Each voice is saved in `voice\voices\`.
    3. **Hear a sample** of each voice, and remove any you don't want.

    The chat then offers each voice, plus "Windows voice", and a speed (1.15x by default). Every
    message has a Play button. AOS loads the engine when Read aloud is on (about 30 seconds) on the
    graphics card with the most free memory. It needs 3 GB free and uses about 2.4 GB, because its
    main model runs in bfloat16 (`AOS_VOICE_PRECISION=full` turns that off). The engine unloads after
    20 quiet minutes or when AOS closes. Speech already made is kept in `voice\cache\` (up to
    300 MB), so a replay is instant and never needs the engine. While the engine is loading, can't
    find room, or is too slow, the Windows voice reads instead and a note says why. To compare several
    recordings of one person, put them in `voice\reference` and run
    `voice\.venv\Scripts\python.exe voice\samples.py`.

## Phone (Telegram)

AOS can message you on Telegram when something needs you, and your replies go back to the agent
that asked. It is free (Telegram's Bot API has no charges), opens no port, and works while AOS
runs. Set up in Settings, Phone:

1. In Telegram, message @BotFather, send /newbot, and paste the token into "Bot token". The token is
   kept in `.aos-app.json` (git-ignored) and never logged. Treat it like a password: anyone with it
   can act as the bot. If it leaks, send /revoke to @BotFather and save the new one.
2. Click "Get a pairing code" and send the code to your bot in a private chat within 10 minutes.

A message that is not a reply goes to the orchestrator, the same conversation as the dashboard's
Chat: ask what is happening or what to do next. Its answer comes back to your phone with any
suggestions as tap buttons. Tap one to do it, or answer in words: its number, "yes" (when there is
one suggestion), its name, or "no". A short answer counts even if you do not use Telegram's reply.
With several repos open, start the message with "<repo>: ".

Other messages carry buttons too: Approve all for proposed items, Retry or Cancel for a failed item,
Allow or Don't allow for a refused command, Accept for a stuck review, Commit or Stash for a held
batch. A tap is the same as replying with that word; the buttons go away once used. Only your
paired account's taps count.

Replies to AOS's other messages: to a question, your answer; to proposed items, yes; to a failed
item, retry or cancel; to a stuck review, accept or "send back ...". Commands: /status (what waits on
you), /plan <goal> (plan straight away), /new (a fresh conversation with the orchestrator), /help.

Who can use it: only your Telegram account, in your private chat with the bot. Telegram stamps every
message with the sender's account id, which the sender cannot change, and AOS checks both the
account and the chat. The pairing code is 8 digits, lasts 10 minutes and is void after 5 wrong tries.
Anyone else who messages the bot is ignored, and you are told once a day per sender. To stop strangers
adding the bot to groups, send /setjoingroups to @BotFather and choose Disable.

## What review checks

Reviewers judge by reading. Proof that needs running (compiling, tests, timing) is the batch's job, so
a reviewer that finds no defect accepts and says what the batch's test run should confirm; it never
sends back only because something is unproven. If a review sends back an attempt that changed nothing
since the previous one, there is no new round: the item waits for you to accept or send it back.

## Token use

Every session records the tokens its CLI reports (read, from cache, cache write, written) and, where
the CLI gives one, the list price (Claude does; for others add `providers.<name>.prices.<model>` in USD
per million tokens: input, cache_read, cache_write, output). Sessions and items show tokens and list
price; Files and hardware has totals per task type and model. On a subscription the list price is a
measure of relative cost, not a charge: usage counts toward your plan.

To save tokens the orchestrator plans one coherent change per item, folds trivial changes into the
item that touches the same files, and writes complete descriptions so implementers do not explore.
`review.skip_small` skips review for small changes (default 40 lines) of the listed task types
(default trivial, docs, copy) that stayed in their files and passed their targeted check.

## Safety and controls

- The dashboard is served with a secret made fresh at each launch. Every API call must carry it and
  come from the dashboard's own address, so other web pages, including other local dev servers,
  cannot change settings or start batches.
- **Pause** (top bar) lets running sessions finish but starts no new session, review or automatic
  batch. **Approve all proposed**, **Edit** (proposed or queued items), **Diff** and **Review again**
  (items in review) are on the Work tab; **New orchestrator** (a handover to a fresh orchestrator) is
  in the top bar.
- A batch will not start while the main checkout has uncommitted changes to tracked files on the base
  branch; after a failed batch, automatic batches wait 10 minutes or until you run one yourself.
- Closing AOS (Ctrl+C) stops the sessions it started.

## Guard hooks

Every session runs `aos/guard.py` as a hook, so it keeps to its role whichever CLI runs it:

- Claude Code: passed with `--settings` (PreToolUse, PreCompact, and SessionStart after compaction).
- Antigravity: a plugin written to `<worktree>/.agents/plugins/aos-guard` (PreToolUse, and
  PreInvocation to restate the role once per turn). It is git-ignored and never committed.
- Ollama runs no tools; its file blocks pass the same protected-path check.
- ChatGPT (Codex) is the exception: no guard hook, only Codex's own sandbox (see Providers).

The guard refuses git commands that are the coordinator's job (commit, push, reset, checkout, stash,
rebase, merge, branch -D ...), writes outside the session's worktree, writes to protected paths
(`guard.protect`: `.git`, `.aos`, the project's `.claude` settings and hooks, `.agents/hooks.json`),
and any change at all by the orchestrator, reviewer or report sessions. Refusals are logged in
`.aos/logs/guard.log` and in the event list. After a session AOS also checks, for every
provider, that the worktree is still on its branch and still contains its starting commit.

The guard is a role guardrail, not a sandbox. It keeps honest sessions, and sessions misled by what
they read, inside their role, but implementers run the project's code as you, so do not open a
repository or run work you would not trust on your own machine.

Git work a session may not do, the coordinator does for it. Before it commits a session's work it puts
back, as they are on the base branch, the files tools rewrite on their own (`guard.revert_generated`,
by default `.vscode/settings.json`, which Unity points at the lane's solution) unless the item claims
them, and any file the agent names on a `RESTORE: <path>` line of its report. When a session stops to
ask for a restore anyway, the orchestrator's consult can answer `restore` with the files: AOS restores
and commits them in the item's worktree and sends the item on to review, without asking you.

Each brief opens with a short role card (`providers.ROLE_CARDS`); add project rules for a role in
`.aos/roles/<role>.md`. The project's own committed Claude hooks (`.claude/settings.json`) still
run in worktrees as well. Turn the guard off with `"guard": {"enabled": false}`.

### Running commands

Sessions run what their work needs without asking anyone, and the guard decides each command
(`guard.shell`, on by default). Implementers may run the project's scripts and tools, read-only git
and their targeted check in their worktree; the orchestrator, reviewers and reports may run read-only
commands. The guard refuses commits and branch changes, `guard.deny_commands` (installs, downloads,
Unity, system changes, gh, ssh) and deletes outside the worktree, and refuses any call if it fails
itself. Claude Code sessions get Bash and PowerShell in their allowed tools; Antigravity sessions get
`command(*)` in per-session `--settings` (never saved to its own settings), because its rules match a
whole command exactly. With `guard.shell` off, only `guard.allow_commands` run. When a CLI refuses a
command anyway, Needs you (or Telegram) offers "Allow ... and continue" or "Don't allow", and the
session carries on where it stopped.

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

## Using the whole machine

- **Reviews have their own slots** (`review.max_concurrent`, default 2), so a wave of reviews never
  holds back implementer sessions. Provider limits (`providers.<name>.max_concurrent`) and
  `limits.max_sessions` count implementer sessions only. `max_sessions: 0` means no fixed cap: free
  CPU and RAM decide, within each provider's limit. Both are in Settings.
- **Reservations follow measured use.** Every few seconds AOS samples each session's CPU and RAM
  (including the tests and builds it runs). After 3 sessions of a provider and task type, new sessions
  reserve the measured average CPU x 1.5 and peak RAM x 1.25 instead of the task type's guess. The
  Files and hardware tab lists what has been measured.
- **Unity test runs split across copies of the project** (`tools.unity.shards`, Settings: "Test
  shards"). A batch check with `-runTests` (and no `-testFilter`) runs as N Unity processes at once,
  in `_integration`, `_integration-2` ... each with its own Library kept between batches (one full
  import each the first time). Test classes are shared out by measured run time from earlier runs,
  or by test count until there are times; derived test classes are included. Results are combined
  into one pass/fail with the failing tests named. Headless tool runs reserve hardware but never take
  a session slot, and Unity runs one at a time per project folder, not one at a time overall.

## Bundled skills

`aos-skills/` is a Claude Code plugin with the skills AOS uses out of the box:

| Skill | Used for |
|---|---|
| model-router, model-router-media | The orchestrator's planning, routing, briefing and review rules (text and media work) |
| senior-fullstack-engineer | feature, bugfix, refactor, tests, debugging, code-review |
| senior-ux-engineer | ui |
| unity-engineer | unity-scene, build-config |
| game-mechanics-designer | design |
| systems-balance-analyst | balance |
| art-director | visual-check |
| game-playtester | feature-review |
| narrative-designer | creative-writing, copy |
| story-architect | storyboard |
| vgac-unity-assets | vgac (needs the Video Game Asset Creator app running locally) |
| qa-engineer, release-triage, game-playtest-harness | Hand-offs the skills above point to |

Claude Code sessions get the plugin with `--plugin-dir` and load skills as `aos-skills:<name>`;
Antigravity sessions get copies in their worktree; text-mode sessions get the text in the brief. A
project's own skill of the same name (`.claude/skills` or `.agents/skills`) wins over a bundled one,
and a bundled one wins over a personal skill in `~/.claude/skills`. To use the skills in your own
Claude Code sessions too, run `claude --plugin-dir <this folder>/aos-skills`, or copy the folders
under `aos-skills/skills` into `~/.claude/skills`.

## Skills per task type

Each task type can name skills (Settings, Skills column; comma separated, with your installed skills
offered as you type). AOS finds skills in `~/.claude/skills` and in the project's
`.claude/skills` and `.agents/skills`. Every session of that type is told to use them, in the way its
CLI can: Claude Code loads them itself; Antigravity gets a copy in its worktree (git-ignored) and reads
it; Ollama gets the skill's text in its brief. The first time a repo opens, the types get the
suggested skills you have installed (for example `senior-fullstack-engineer` for feature, bugfix and
tests, `unity-engineer` for unity-scene and build-config, `narrative-designer` for copy); after that
the column is yours.

## Dashboard tables

Work items, Sessions, Batches and Activity fold away by clicking their heading (Work items starts
folded). Work item rows are one line; click one to see all of it (description, pass mark, check,
branch, worktree, notes, review). Every table has filters under its headings: a list for columns
such as status, type, tier, model and role, text for title, files, branch and notes. Items, sessions
and batches show when they started and ended. "Clear finished", "Show cleared" and "Delete cleared"
sit in the top bar. "Clear finished" hides finished items, finished sessions and finished batches,
and "Show cleared" brings them back. A session stays while it runs, while it is the latest session
of an item still shown, or while it is a consult about an item waiting on you; earlier sessions of a
live item are cleared, and the item keeps their count and cost. Housekeeping runs hourly: finished work
older than `housekeeping.clear_after_days` (default 7) is cleared, and cleared work older than
`housekeeping.delete_after_days` (default 30) is deleted for good, with its log files, any worktree
or branch it left, and activity entries that old. "Delete cleared" does the deletion now. Anything a
live item still depends on, descends from or starts from is kept. Both day counts are in Settings
(0 turns a step off). The orchestrator's "tried and dropped" list only sees items not yet deleted, so
lessons worth keeping belong in the training document.

## Licence

Copyright (C) 2026 Runtime Forge LLC. Free software under the GNU General Public License, version 3
or (at your option) any later version; see [LICENSE](LICENSE).

AOS puts none of its own code into the repositories it works on, so it never puts your project under
the GPL: what the agents write is yours. The coding agents themselves are never bundled; each is
installed by you under its own terms. Credits and the licences of what AOS uses are in
[CREDITS.md](CREDITS.md) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

By contributing you agree that your work is released under the project's licence, the GNU General
Public License version 3 or later.
