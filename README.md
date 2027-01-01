# Agent Orchestration Station (AOS)

**Give it a goal. It plans the work, runs a team of AI coding agents side by side, has a second model
review every change, and merges only what passes your tests, on the cheapest model that can do each
job. For web apps, services and libraries as much as for games.**

AOS runs on your own PC and drives the coding agents you already use: Claude Code, Antigravity, ChatGPT
(through the Codex CLI) and local models through Ollama. You describe what you want; an orchestrator
model splits it into work items, each agent works in its own git worktree, and finished work is merged
and tested in batches. You approve plans and answer the few questions only you can answer, from the
dashboard or your phone. What a project needs on top of that, such as a web app's screenshots or a
game's Unity checks, comes in project packs that AOS suggests when you open the repository.

![The Work tab: hardware, the orchestrator, and work items across models and tiers](docs/screenshots/work.jpg)

## Why use it

- **Many agents at once, without stepping on each other.** Every item gets its own session, branch and
  worktree, prepared with the files, install and ports it needs. Each item claims the files it may
  change, an item never starts while another holds one of them, and a guard keeps each agent to its
  role.
- **The right model for each job.** Each kind of work has a cheap, mid and top model. Items start cheap
  and move up only when they keep failing, so you pay top-model prices only where they are needed.
- **Nothing merges unchecked.** A reviewer model reads each change against a pass mark set before the
  work started. Accepted work is merged and tested in batches, and a failing batch is split to find the
  culprit.
- **It only asks you what it must.** Agents put their questions to the orchestrator first. What reaches
  you arrives as a button or a short reply, in the dashboard or on your phone.
- **Every dollar is accounted for.** Spend and tokens per hour, per task type and per model, with
  success rates and first-try rates, so you can see which model earns its price.
- **Fits the project.** Packs for software, web, Unity games, 3D art and story text decide which kinds
  of work plans offer, which skills each gets and what AOS asks you to install. A game is one pack among
  several, not the assumption.

## Highlights

- **Escalation that fits the problem.** Only send-backs a bigger model can fix (bugs, failing tests)
  move an item up a tier. When the pass mark is unclear or the change went outside the item's files, the
  orchestrator is consulted instead. [How AOS works](docs/how-it-works.md#how-work-flows)
- **Files outside the claim.** An agent that needs a file it does not hold asks for it with `NEEDS_FILE`
  instead of editing it; AOS adds the file to its claim when nothing else holds it.
  [When agents need you](docs/how-it-works.md#when-agents-need-you)
- **Phone control.** Pair a Telegram bot and approve plans, answer agents and run batches from anywhere.
  [Phone and voice](docs/phone-and-voice.md)
- **Dashboard on your phone.** Open the full dashboard on your phone over NordVPN Meshnet, paired with a
  code and reachable only from that phone. [Dashboard on your phone](docs/phone-and-voice.md#dashboard-on-your-phone-nordvpn-meshnet)
- **Work without me.** One switch lets the orchestrator stand in for you while you are away: plans
  queue, batches merge, and failed items get another try.
  [Working on its own](docs/how-it-works.md#working-on-its-own)
- **An orchestrator that remembers.** Plans, questions and chat share one conversation per chapter, and
  what it learns is kept in records that a fresh orchestrator reads when it takes over.
  [Orchestrators, chapters and records](docs/how-it-works.md#orchestrators-chapters-and-records)
- **Agents that check their own screens.** Agents check screenshots with a cheap vision model through
  the look command instead of opening them, which keeps their conversations small.
  [The look command](docs/game-dev.md#screenshots-and-the-look-command)
- **Project packs.** AOS looks at the repository and suggests packs (software, web, Unity game, 3D art,
  story and text). Each pack brings its task types, skills and settings, and a Requirements section in
  Settings lists the programs the packs need, with the link, the command and a Check again button.
  [Web apps and software projects](docs/web-and-software.md#packs-and-detection)
- **Web apps.** Each worktree is prepared before its session starts: git-ignored files such as
  `.env.local` copied in, an install with a package cache shared by every worktree, and ports of its own.
  AOS can start your dev server in each worktree on its port and stop it when the session ends.
  `browse.py` takes screenshots, console errors and accessibility scans of that running app, agents judge
  the pictures with the look command, and `e2e` items write end-to-end tests against it. Playwright is
  installed only when you press Install, into a folder you choose.
  [Web apps and software projects](docs/web-and-software.md)
- **Game development built in.** Headless Unity and Blender checks, a dedicated Unity lane, Unity test
  runs split across copies of the project, and AI-made 3D assets through the Video Game Asset Creator.
  [Game development](docs/game-dev.md)
- **A tuning advisor.** An optimizer reads your Reports data and suggests which model, tier and effort
  each task type should use, with the numbers behind it. Reports also show the first-try rate per task
  type and starting tier, with restarts and other hiccup retries left out, and record why each failed
  batch failed. [Reports and cost](docs/reports.md)
- **Task loadouts.** Save the models used for every task type, the orchestrator, the reviewer and planning
  as a named loadout, and switch between them in one step, after a preview of what changes. One loadout ships
  with a researched model and effort for each kind of work.
  [Task loadouts](docs/configuration.md#task-loadouts)
- **Role skills included.** General engineering, UX, QA and product review for any project, plus game
  design, balance, art direction, narrative and Unity practice, handed to each agent for its kind of
  work.
  [Bundled skills](docs/configuration.md#bundled-skills)
- **Questions read aloud.** Hear agents' questions, optionally in a cloned voice made on your PC, and
  dictate your answers. [Read aloud](docs/phone-and-voice.md#read-aloud-and-dictation)
- **Local Mode for one-off tickets.** AOS never commits, merges or pushes in your repository. Accepted
  work lands as uncommitted changes in your checkout for you to review and commit.
  [Local Mode](docs/how-it-works.md#local-mode)
- **Push and sync, opt-in.** AOS can push your base branch after each landing and fetch the remote before
  each batch, as a fast-forward only. Off by default; a diverged branch holds and asks instead of merging.
  [Pushing and syncing](docs/how-it-works.md#pushing-and-syncing)
- **A project survey.** An agent maps the project's layout, build and test commands, conventions and
  guidance files into `PROJECT.md`, which planners and agents read before they start.
  [The project survey](docs/how-it-works.md#the-project-survey)
- **Project documents.** List the files that settle what the product is and how it looks, such as a requirements
  document or a UI guide. Work is planned from them, briefed with its part and reviewed against it.
  [Project documents](docs/how-it-works.md#project-documents)
- **Contracts.** Name what other work relies on, such as an API, shared types or a locked spec. Plans must
  cover the users of a `with-users` contract they change, and briefs and review carry the contract.
  [Contracts](docs/how-it-works.md#contracts)
- **Workspaces across repositories.** Group an API, a web client and the repositories they use into one
  workspace. One orchestrator plans across them, linked changes land together after one integration check,
  and a set is pushed together. [Workspaces](docs/workspaces.md)
- **Jira tickets (optional, off by default).** Turn on Use Jira in Settings, then name a Jira Cloud ticket in
  a goal, by link or key, and AOS fetches it and gives the planner its text. The planner never gets Jira
  access. [Jira tickets](docs/configuration.md#jira-tickets)
- **A New project wizard.** Describe an idea and AOS asks the questions, writes the plan, checks it, and starts
  the first epic when you approve. [New project wizard](docs/new-project.md)

## How it works

```mermaid
flowchart LR
    G[Your goal] --> P[Orchestrator plans<br>work items]
    P --> A{You approve}
    A --> S[Scheduler starts items<br>when files, models and<br>hardware are free]
    S --> W1[Agent in<br>worktree 1]
    S --> W2[Agent in<br>worktree 2]
    S --> W3[Agent in<br>worktree 3]
    W1 & W2 & W3 --> R[Reviewer checks<br>each change]
    R -- sent back --> S
    R -- accepted --> B[Batch merge<br>and test]
    B -- tests fail: split and retry --> S
    B -- tests pass --> M[Merged to<br>your branch]
```

1. **Plan.** You type a goal. The orchestrator reads the repository and returns work items, each with a
   task type, the files it may change, a pass mark and its dependencies. You approve them, or let plans
   queue by themselves.
2. **Route.** Each of the 31 task types (feature, bugfix, tests, refactor, ui, docs, research, playtest,
   visual-check, e2e, migration, dependency, unity-editor, asset-3d, copy and more; the packs that are on decide which plans offer)
   has a cheap, mid and top model. Items start on the type's default tier.
3. **Work.** Each item runs as its own agent session on a new branch in its own worktree, which AOS
   prepares first if you set that up (copied files, an install, ports). Its brief holds the pass mark,
   its files, the files to leave alone and the skills for its kind of work.
4. **Review.** When the agent finishes, AOS runs the item's own check, then a reviewer model accepts the
   change or sends it back with numbered findings. A send-back carries on in the same conversation;
   repeated send-backs a bigger model can fix move the item up a tier.
5. **Merge and test.** Accepted items are merged together and your test command runs once. If it
   passes, your branch moves forward; if not, the batch is split to find the cause.

The full story, with every rule and setting, is in [How AOS works](docs/how-it-works.md).

## Quick start

### The fast way: Setup.cmd

1. **Get AOS.** Either clone it, if you already have Git:

   ```powershell
   git clone https://github.com/GuyThreepwood646/Agent-Orchestration-Station.git
   ```

   or, without Git, open the [repository page](https://github.com/GuyThreepwood646/Agent-Orchestration-Station),
   press **Code, Download ZIP**, and extract it to a folder of your own (not inside a synced OneDrive folder).
2. **Double-click `Setup.cmd`** in the AOS folder. It checks this PC and, for anything missing, asks
   before installing it with winget or opening its download page:
   - Python 3.10 or later
   - Git, and your git name and email if they are not set
   - a coding agent CLI (Claude Code by default), and signing in to it
   - AOS's own Python packages, in a `.venv` inside the AOS folder

   Run it again at any time; it only offers what is still missing. Files from a downloaded ZIP carry
   Windows' internet mark, so Windows may ask whether to run it: choose **Run** (or **More info, Run
   anyway**). Setup.cmd and setup.ps1 are plain text you can read first.
3. When it says everything is there, let it start AOS, or **double-click `AOS.cmd`** from then on. The
   dashboard opens at http://127.0.0.1:8877.

`AOS.cmd` also runs the setup checks on its first start, so double-clicking it first works too.

### What you need, if you install by hand

| What | Why | Get it |
|---|---|---|
| Windows 10 or 11 with PowerShell 5.1 or later | AOS is built and tested on Windows. PowerShell comes with Windows. | |
| [winget](https://apps.microsoft.com/detail/9NBLGGH4NNS1) (optional) | Lets Setup.cmd install the rest for you. Comes with Windows 11 as App Installer. | Microsoft Store, "App Installer" |
| [Python](https://www.python.org/downloads/windows/) 3.10 or later (tested with 3.13) | AOS itself is a Python program. In the installer, tick **Add python.exe to PATH**. The Microsoft Store "python" shortcut that only opens the Store does not count. | `winget install Python.Python.3.13` |
| [Git for Windows](https://git-scm.com/downloads/win) | Each agent works on its own branch in its own worktree. Set your name and email once: `git config --global user.name "Your Name"` and `git config --global user.email "you@example.com"`. | `winget install Git.Git` |
| At least one coding agent CLI, signed in | Does the actual work. The default settings use Claude Code for every role. | See below |

**Coding agent CLIs** (install one or more, then sign in; open a new terminal afterwards so it is on PATH):

| CLI | Install | Sign in |
|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/setup) (`claude`), the default | `irm https://claude.ai/install.ps1 \| iex` or `winget install Anthropic.ClaudeCode` | `claude`, then `/login` |
| [Codex CLI](https://github.com/openai/codex) (`codex`), for ChatGPT models | `irm https://chatgpt.com/codex/install.ps1 \| iex` | `codex login` |
| [Antigravity](https://antigravity.google/download/) (`agy`) | Download page | `agy login` |
| [Ollama](https://ollama.com/download) (`ollama`), free local models | `winget install Ollama.Ollama` | none |

To check a machine without installing anything, run `.\setup.ps1 -CheckOnly` in PowerShell.

**For each project you open with AOS:** a git repository with at least one commit, and ideally a test
command (for example `python -m pytest -q` or `npm test`).

**Each pack adds its own needs.** AOS shows them in **Settings, Requirements** once the pack is on, as
found or missing, with the download link, the command to run and a **Check again** button. It never
installs a program on its own. Playwright for screenshots, the one exception, has an **Install** button
that asks for a folder first.

- Web: [Node.js](https://nodejs.org/en/download) and npm if the project has a `package.json`;
  [Playwright](https://playwright.dev/python/docs/intro) for AOS (optional, for screenshots).
- Game (Unity): the [Unity Editor](https://unity.com/download) version in `ProjectVersion.txt`.
- 3D art: [Blender](https://www.blender.org/download/), and VGAC running.
- Story and text: nothing.

**Then:**

1. Start AOS: double-click `AOS.cmd` (if AOS is already running, it just opens the dashboard), or from
   PowerShell in the AOS folder:

   ```powershell
   .\run.ps1
   ```

   The dashboard opens at http://127.0.0.1:8877.
2. **Open your repository**: type its path or use Browse. Several can be open at once.
3. **Check Settings**: the packs (accept or change what AOS suggests), the models for each task type, the
   orchestrator and the reviewer, your test command, how many sessions may run at once, and the
   Requirements section.
4. **Type a goal** in the Orchestrator box, for example "Add a pause menu with resume and quit, and
   tests for it", and press **Plan work items**.
5. **Approve** the proposed items. Watch them run on the Work tab, answer anything in **Needs you**,
   and open any session's **Log** to see what it is doing.
6. When enough items are accepted, AOS merges and tests them (or press **Merge and test ready work**).

AOS keeps everything for a repository in `<repo>\.aos\` (ignored by git) and puts worktrees next to it,
in `<repo>.worktrees\`. It never commits its own files to your project.

## A look around

| | |
|---|---|
| ![Work items with their tier, model, branch and status](docs/screenshots/work-items.jpg) | ![An agent asks a question and the orchestrator answers it](docs/screenshots/chat.png) |
| **Work items:** each with its task type, tier, model, branch and status. | **Questions:** an agent asks, the orchestrator answers, and you only step in when needed. |
| ![Spend and tokens per hour, and a breakdown by session type](docs/screenshots/reports-spend.jpg) | ![First-try rate and cost per merge by task type and starting tier](docs/screenshots/reports-tuning.jpg) |
| **Spend:** list price and tokens per hour, by planning, consults, implementers, reviewers, reports, asset builds and vision. | **First try:** first-try rate, hiccup retries and cost per merge for each task type and starting tier. |

![Task types with cheap, mid and top models](docs/screenshots/settings-models.jpg)

**Routing:** pick the cheap, mid and top model for each task type, plus the orchestrator and reviewer.

The dashboard has five tabs:

- **Work:** the machine's load, the orchestrator (plan a goal, or chat with it), work items, sessions,
  batches and activity.
- **Files and hardware:** which files agents hold, what each session has reserved, and token totals.
- **Reports:** spend, tuning, first-try and reviewer tables, escalations, consults, and the optimizer.
- **Records:** what the orchestrator has learned, its chapters, and rule changes waiting for you.
- **Settings:** providers, models and tiers, task types, limits, phone, voice and more.

## What it costs

AOS is free. If it is useful to you, you can [support it on Ko-fi](https://ko-fi.com/guythreepwood646). It is optional, and nothing in AOS depends on it.

The agents are not free: each session uses your own Claude, Google or OpenAI account,
or a free local model through Ollama. On a subscription, usage counts toward your plan's limits, and
the list prices AOS shows are a measure of relative cost, not a charge. With API keys they are what
you pay. AOS saves tokens where it can: cheap models first, briefs that share a cached prefix, sessions
started with only the tools and skills they need, and screenshots checked outside the conversation.
[Reports and cost](docs/reports.md) explains the numbers.

## Is it safe?

Each agent works in its own worktree and is held to its role by a guard hook that checks every file
write and shell command: no commits or pushes, no installs or downloads, no edits outside its worktree
or to protected files such as `.git` and AOS's own settings. Reviewers, reports and the orchestrator
cannot change files at all. A repository's own AOS config is ignored until you trust it. ChatGPT
(Codex) sessions are the exception: they run in Codex's own sandbox without the guard. When Jira is set up it is read-only, and the planner never gets Jira access ([Safety](docs/safety.md#jira-tickets)).

The guard is a guardrail, not a sandbox: agents run your project's code as you. Only use AOS on
repositories and work you would trust on your own machine. [Safety](docs/safety.md) has the details.

## Troubleshooting

- **Setup or AOS.cmd says Python, Git or an agent is missing right after installing it.** Close the window
  and double-click it again: installers update PATH for new windows only. Setup lists what it found and
  the link for each thing still missing.
- **An agent CLI is signed out.** Needs you shows **Sign in**, which opens the CLI's own sign-in; work
  for that provider waits and carries on once you are back.
- **A provider shows "(not installed)".** Install its CLI, make sure it is on your PATH, and press
  **Refresh model lists** in Settings.
- **Items stay queued.** The item's Notes column says what it is waiting for: a dependency, a file
  another item holds, a provider limit, hardware, or a program such as Unity.
- **A batch will not start.** The main checkout has uncommitted changes on the base branch, or a batch
  just failed (automatic batches then wait 10 minutes). Needs you offers to commit or stash.
- **A requirement is missing.** Settings, Requirements says what is missing, why a pack wants it, where
  to get it and the command to run. Install it, then press **Check again**. Items that need it wait and
  say so in their Notes column. For Unity, Blender, VGAC and the Playwright browsers, set where they live
  in the same section.
- **A worktree's install failed.** Open the item's **Install log**. A failed install is retried like any
  hiccup that is not the agent's fault. Check that the install command runs without a shell (no `&&` or
  `|`) and that its program is on PATH; see [Preparing each
  worktree](docs/web-and-software.md#preparing-each-worktree).
- **Unity or Blender is not found.** Set its path in Settings, Requirements.
- **Anything else.** Open the session's **Log**: it shows each step the agent took and how it ended.

## Documentation

| Guide | What is in it |
|---|---|
| [How AOS works](docs/how-it-works.md) | The whole flow, orchestrator memory and chapters, review, working on its own, when it asks you, logs and tables |
| [Configuration](docs/configuration.md) | Repositories, packs, requirements, preparing worktrees, providers and models, reasoning effort, skills and what each session gets, sharing the machine |
| [Web apps and software projects](docs/web-and-software.md) | Packs and detection, requirements and install prompts, preparing worktrees, the dev server, screenshots of the running app with browse.py, the web task types |
| [New project wizard](docs/new-project.md) | From the idea to Start building: the depths, the steps, approving the plan and changing it later |
| [Safety](docs/safety.md) | Trusting a repository's config, dashboard security, the guard and running commands |
| [Game development](docs/game-dev.md) | The Unity and 3D art packs: the look command, VGAC 3D assets, the Unity lane, headless Unity and Blender |
| [Workspaces](docs/workspaces.md) | Several repositories as one product: members and roles, MAP.md, cross-member dependencies and contracts, change sets, landing, pushing a set together and Local Mode |
| [Phone and voice](docs/phone-and-voice.md) | Telegram setup and commands, the dashboard on your phone over NordVPN Meshnet, read aloud, dictation and cloned voices |
| [Other machines](docs/test-machine.md) | Sending tests and Blender renders to other computers over SSH, waking them, and setting up a Linux machine for it |
| [Reports and cost](docs/reports.md) | Every Reports table, token counting and the optimizer |
| [Contributing](docs/contributing.md) | Dev mode and the terms for contributions |

## Licence

Copyright (C) 2026 Runtime Forge LLC. Free software under the GNU General Public License, version 3
or (at your option) any later version; see [LICENSE](LICENSE).

AOS puts none of its own code into the repositories it works on, so it never puts your project under
the GPL: what the agents write is yours. The coding agents themselves are never bundled; each is
installed by you under its own terms. Credits and the licences of what AOS uses are in
[CREDITS.md](CREDITS.md) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
