# Plan: New project wizard, from an idea to a planned, buildable project

Date: 2026-12-21. Status: proposal, nothing built.

Checked against AOS at `f9a6f65`, BMAD Method v7.2.1 and BMAD Game Dev Studio (GDS) v0.7.2. The BMAD facts come from its docs and
source files. No BMAD skill has been run inside AOS yet; phase 0 does that before anything else is built.

## Summary

1. **The idea is sound and fits AOS.** AOS is strong from "a goal" onward and has nothing before that. It cannot even open a folder
   that is not a git repository with a commit (`ensure_repo` in `aos/git_ops.py`).
2. **Use BMAD to plan and AOS to build.** Both have their own stories, status, build loop and review. Running both gives two sources of
   truth. BMAD stops at an agreed list of epics; the AOS orchestrator turns epics into work items as it does today.
3. **The wizard is a guided conversation with a document growing beside it**, not a long form. BMAD's skills coach; a form would throw
   that away.
4. **The biggest risk is after the documents.** Many plans die between "the documents are done" and "something runs". The wizard should
   end with a running, tested skeleton and a first playable or usable slice, not a folder of documents.

## What you proposed, assessed

| Your point | Verdict |
|---|---|
| A "Create a new project" interface | Yes. Needs a new entry point, a project folder and repository made by AOS, and a "planning" state |
| Use BMAD's method | Yes for planning, pinned to a tested version. No for BMAD's build, review and sprint skills |
| Standard skills or game skills by project type | Yes, but the two are different generations (below), and a project can be both |
| Wizard that covers everything to think about | Yes, with depth levels. Asking everyone everything is the main way to lose them |
| Skills only for the sessions that need them | Yes, and AOS can enforce it. The present skill mechanism is wrong for these skills, so it needs its own path |

## Gaps in the plan

### 1. The two skill sets do not match

- The BMAD Method is on v7: named agents (Mary, John, Sofia, Sally, Winston) that call a shared coaching engine, `bmad-facilitate`. It
  had five releases between 2026-11-29 and 2026-12-07.
- GDS is still in the older style: separate `gds-*` skills that read `_bmad/gds/config.yaml`. Its docs say a v7 version is coming, and
  its README, docs and source disagree on skill names. The source names are used here.

**Updating does not fix this.** GDS v0.7.2 is its newest release and no v7 branch or pull request is public. The difference is upstream,
not on this machine. It matters less than it looks, though: tested on 2026-12-21, v7.2.1's customization script reads all 11 GDS planning
skills correctly, overrides included. The only other thing they need from BMAD is one small settings file, which AOS writes. So one set
of helper scripts serves both paths.

AOS still needs its own thin layer: AOS defines the stages, and a table says which skill serves each stage. When GDS moves to v7, the
table changes and the wizard does not.

### 2. AOS's current way of giving skills to sessions would break them

- `inline_text` (`aos/skills.py`) cuts each skill to 6,000 characters. `gds-gdd` is about 15,000 before its templates.
- The brief tells sessions to "take the skill's craft, not its process". With BMAD the process is the point.
- Lean sessions start with skills switched off and no web search or subagents, which several BMAD steps use.
- The skills run Python helpers through `uv`, and expect a `_bmad/` folder in the project.

### 3. An empty project confuses AOS

Opening a new repository today brings up the survey card, the pack card and the missing test command notice. With Work without me on,
the survey starts by itself. All of these must stay quiet until planning ends.

### 4. Design documents reach Unity projects properly and others only by pointer

This is a gap in AOS itself, for every project that is not a Unity game, whether or not it came from the wizard. "Project documents"
below fixes it.

| Who | Unity game | Everything else today |
|---|---|---|
| Orchestrator | The design brief, up to 6,000 characters | The survey's layout, commands and conventions. No product or UI document, nor a list of them |
| Implementer | Brief and art bible in full, by task type | If a survey was run: up to 8 "read before you start" paths, and conventions up to 1,200 characters |
| Reviewer | "Judge against these": brief and art bible | The same paths, with no instruction to judge against them |
| Goal check | The brief's fun bar | The goal's text only |

Items also keep only 600 characters of their goal, so the goal must name documents and requirement ids, not paste them.

### 5. Engines and platforms AOS does not build for

GDS plans for Unity, Unreal and Godot. AOS has a game pack for Unity only. The wizard must say so when the engine is chosen, not after
three hours of design.

### 6. Missing from the plan altogether

How each is solved is in "Solving what people do not think about".

1. **Is it worth building?** Who it is for, what exists already, and what would make you stop.
2. **Scope against means.** Time, money, skills, team size. The most common way solo projects fail is being too big.
3. **What only you can do.** Store accounts, signing certificates, domains, paid licences, API keys, engine sign-in. These take days
   and block releases.
4. **Rules that shape the design early.** Personal data, children, payments, health, loot boxes, store policy, asset and font licences,
   AI-made content disclosure.
5. **How you will know it works.** A test command and a success measure per slice. AOS's quality depends on the test command.
6. **Running it afterwards.** Hosting, monthly cost, backups, crash reports, updates.
7. **Stopping, resuming and changing your mind.** Planning will span days. Later changes must update the documents, not drift from them.
8. **People arriving with something.** Notes, a pasted ChatGPT conversation, a half-built prototype. Bring it in; do not ask again.
9. **Cost of planning itself.** Long coaching sessions use a lot of tokens. Show it by stage.

## What makes users succeed

Each condition has a mechanism, since good advice alone will not hold.

| Condition | How the wizard ensures it |
|---|---|
| They reach something running quickly | The first epic is always the thinnest slice that can be played or used. The plan cannot start building without one |
| Scope fits their means | Means are asked first. The scope step sorts everything into first version, later and never, and the readiness check compares the two |
| They own the decisions | One topic at a time, plain words, options with a recommendation. Every decision is logged with who made it: you, or AOS on your behalf |
| They never get stuck | Every question takes "You decide" and "Come back to this". Both are recorded as assumptions and shown before building |
| Risky guesses surface early | Assumptions are ranked by damage if wrong. The worst one or two become short experiments before the main build |
| Work can be checked | Each requirement has an id and a pass mark someone could test. "Fun" and "fast" need a number or a named test |
| Nothing blocks halfway | A setup checklist finds missing tools, licences and accounts before building starts |
| Documents stay true | Agreed documents become AOS contracts, so a change to them waits for approval |
| They can leave and return | State lives in files. Reopening shows where you were, what is settled and the next question |

Measures to keep in AOS's own database, never sent anywhere: share of started projects that reach the build, where people stop, time and
cost per stage, assumptions later proved wrong, and time from first idea to first running slice.

## The user's path

### Step 0. Start

**New project** beside Open repository. One box: "Describe your idea. A sentence is enough." Files or pasted notes can be added.

### Step 1. Name it and create its folder

The first real task, since every later answer is saved in the project.

1. AOS suggests a name from the idea. You pick the parent folder; each drive shows its free space and nothing defaults to C:.
2. AOS shows the full path and what it will do, then on **Create** makes the folder, runs `git init`, writes a README holding your idea
   and an ignore file, and makes the first commit. If git has no name and email set, it asks for them first.
3. The project opens in its planning state, with the survey, pack and test command notices held back.

A folder that already has files is not touched: AOS offers to open it as an existing project, or to pick another name. A Unity project
gets its own subfolder later, made by the foundation item, so the engine's files and the documents stay apart.

### Step 2. The basics (a short form)

- What it is: game, web app, mobile app, desktop app, tool or library, or "not sure". AOS guesses from the idea; you confirm.
- Your means: hours a week, a money limit, skills you have, who else is involved.
- Why you are doing it: learn, publish, earn, or use it yourself. This sets how hard the wizard presses on market and release.
- Eight yes, no or not sure questions that switch topics on: accounts, payments, personal data, users under 13, health or money advice,
  content made by users, online multiplayer, AI-made content. A "no" removes that topic for good, so nobody is asked about it again.
- Depth:

| Depth | For | Stages |
|---|---|---|
| Quick | A prototype, a tool, a weekend | Brief, a light technical choice, first slice |
| Standard (default) | Most apps and games | All stages, optional parts skipped with a reason |
| Thorough | Commercial, regulated or team work | Everything, plus market research and a separate critic for each document |

Depth can be raised later without starting again.

### Step 3. The stages

The coach talks on the left and the document fills in on the right. Progress shows by section. Every stage ends in a review:
**Approve**, **Change something**, or **Skip for now** where the stage is optional.

| Stage | Settles | Software skill (BMAD v7) | Game skill (GDS) | Result |
|---|---|---|---|---|
| 1. Explore (optional) | Which idea, what is special | `bmad-brainstorming`, `bmad-forge-idea` | `gds-brainstorm-game` | Chosen concept, ideas parked |
| 2. Brief | Who, why, rivals, success, stop conditions | Mary, `bmad-deep-recon` | `gds-create-game-brief`, `gds-domain-research` | Brief |
| 3. Design | What it does; for a game, pillars, loop and systems | John (PRD) | `gds-gdd`, `gds-create-narrative` if story matters | PRD or GDD |
| 4. Look and feel | Main screens, flow, controls, accessibility, style | Sally | `gds-ux`, plus AOS's `art-director` for the art bible | UX notes, art bible |
| 5. Technical | Engine or stack, data, hosting, tests, costs | Winston | `gds-game-architecture` | Architecture, decisions with reasons |
| 6. Scope and epics | First version, later, never; order of work | Sofia, to epic level only | `gds-create-epics-and-stories`, epics only | Epic list with ids and pass marks |
| 7. Readiness | Whether it all agrees | Sofia's validation | `gds-check-implementation-readiness` | Ready, or a list of gaps |

A game with a server, or an app with a game in it, picks one main path and adds single stages from the other.

Only the first epic is planned in detail. BMAD v7 says the same: keep later epics thin until they start, since what you learn changes them.

### Step 4. The setup checklist

Built from the technical choices, in two lists:

- **AOS can check**: programs, versions, disk space, sign-ins to agent CLIs. This uses the existing Requirements section.
- **Only you can do**: accounts, licences, domains, certificates, keys. Each has a reason, a link and the date it is needed by. AOS
  never asks for the secret itself.

### Step 5. Launch

One page shows what will be built first, open assumptions, missing setup, expected number of work items and the models set for them.
**Start building** does this:

1. Commits the documents.
2. Sets the packs, test command and document paths.
3. Queues one foundation item: project skeleton, test command, one passing test, ignore file, README and CI if wanted. Everything else
   depends on it.
4. Runs the project survey once that lands, so AOS learns the real layout.
5. Starts a goal run for epic 1, the first slice. Items wait for approval unless you have turned that off.

### Later: change the plan

A **Plan** tab keeps the documents, decisions and assumptions. "Change the plan" opens a session with the affected documents, shows what
else the change touches, and updates them together. After each epic AOS asks what was learned and whether later epics still stand.

## Solving what people do not think about

Listing these topics in a guide would not help; people skip guides. Four mechanisms carry them.

1. **Asked only when they apply.** The basics form switches topics on and off.
2. **Asked when they matter.** Each topic has a deadline: before design, before building, or before release. Only the first two can hold
   up **Start building**.
3. **One register.** `docs/planning/open-matters.md` lists every assumption, risk and task for you, with its owner, its deadline and what
   it blocks. The coach writes to it in every stage.
4. **Brought back at the right time.** When an epic that needs an open matter is about to start, Needs you shows a card with **Done**,
   **Remind me later** and **Does not apply**. Work that does not depend on it carries on.

| Topic | Stage | What happens | Deadline |
|---|---|---|---|
| Is it worth building | Brief | Research names at least three alternatives with sources. You state why someone would switch, and the result that would make you stop. The riskiest belief becomes a small experiment | Before design |
| Scope against means | Scope and epics | Features sorted into first version, later and never. The epic list is compared with your hours and money limit | Before building |
| What only you can do | Technical, then checklist | Accounts, licences, certificates, domains and keys, each with a link, the usual wait, and the epic that needs it | Before the epic that needs it |
| Rules that shape design | Brief, checked again in Technical | Only the switched-on topics. Current rules looked up from official pages, dated, and turned into requirements with ids | Before design for what changes the product, before release for the rest |
| How you know it works | Design, Scope and epics | Every requirement gets a pass mark. The foundation item must leave a working test command | Before building |
| Running it afterwards | Technical | Hosting, monthly cost at small and larger use, backups, crash reports, updates. An app with nothing to host skips it | Costs before building, the rest before release |
| Stopping and resuming | All | State is in the files. Reopening gives a short "where we were" and the next question | Built in |
| Changing your mind | Plan tab | "Change the plan" shows affected documents, epics and queued items before anything changes | Built in |
| Arriving with something | Start | Notes, chats and files are sorted into the stages as "already answered, please confirm". The original is kept beside the plan | Built in |
| Cost of planning | All | Spend so far by stage, with a limit you set. At the limit the coach offers to finish on assumptions or carry on | Built in |

**Scope against means, in more detail.** AOS should not invent an estimate. It shows the number of planned items for the first version
and what similar item types have cost in your other AOS projects, or says it has no history. Your own time is counted separately: reviews,
decisions and the tasks only you can do. If the first version does not fit your limit, the wizard proposes what to move to "later".

**Rules, in more detail.** Store, privacy and age rules change, so they are looked up when planning and carry a date and a source. They
are checked again before release. The wizard says plainly that this is not legal advice and marks what needs a professional.

BMAD v7 already ships templates for most of this: business case, experiment, technology evaluation, security review, production readiness
and launch. The wizard uses those rather than writing its own.

## Project documents: the wider fix

A general feature of AOS, worth building first because existing projects gain from it straight away.

**The setting.** `project_docs` lists the documents that govern the project:

| Field | Meaning |
|---|---|
| `path`, `about` | The file and one line on what it settles |
| `kind` | `product`, `experience`, `look`, `architecture`, `decisions` or `story` |
| `types` | The task types that get it. A default comes from the kind |
| `give` | `whole`, `sections` (only those the item names) or `path` |
| `judge` | Whether reviewers and checks hold the work to it |

**Who gets what.**

| Role | Gets |
|---|---|
| Orchestrator | The list with one line each, and an extract of the product document. It must name the sections and requirement ids each item serves |
| Implementer | The sections its item names, plus the documents for its task type |
| Reviewer | The same sections, under "Judge against these" |
| Goal check | The requirement ids in the goal, each reported as met or not |
| A type with no document assigned | Nothing, not even a line |

Today's `design_brief` and `art_bible` become two built-in entries with the same limits and types, so Unity projects behave as they do now.

**UI on an application.** Today a `ui` item gets the UX skill and may find the project's style files by itself. Each session can choose
differently, which is how an app ends up with four button styles. Three things fix it:

1. **A UI guide**, `docs/ui-guide.md`, kind `look`, one or two pages. It holds colour, type and spacing roles, the list of existing
   components and when to use each, layout and breakpoints, the states every screen needs (loading, empty, error, no permission),
   accessibility level, and writing style. It names the token file, which holds the actual values.
2. **A screen map** in the experience document: each screen, its purpose, how you get there and its requirement ids.
3. **Checks.** `ui`, `visual-check` and `feature-review` items are judged against both. The review also asks for two facts: no colour or
   size typed in by hand where a token exists, and no new component where a listed one fits. The token file becomes a `tokens` contract,
   so changing it waits for your approval.

A new shared component must be added to the guide by the item that makes it.

**Existing projects.** The survey already finds guidance files. It would also suggest which of them are project documents, for you to
accept or decline. If an app has no UI guide, AOS offers one item that writes it from what the app does now and lists inconsistencies. It
changes no screens.

## How it is built

### Skills held to the planning sessions

1. A separate bundle, `aos-planning/`, holds a pinned copy of only the needed skills. It sits outside `aos-skills/`, so no existing
   session ever loads it.
2. A new `planner` role gets the skills of its current stage and no others. AOS builds a small plugin folder for each session from the
   stage table, so a session writing the GDD cannot even see the architecture skill.
3. Nothing is put in the project's `.claude/skills`. Every session there, and your own Claude Code, would otherwise pick it up.
4. The build side receives documents and never the skills. This is the existing rule of giving each method only to the sessions that
   need it.
5. A test starts one session of every role and task type with stand-in agents, and fails if any planning skill, or any skill outside that
   type's own list, appears in its command or brief.

| Session | Planning skills | AOS skills | Documents |
|---|---|---|---|
| Planner, one stage | That stage's only | None, except `art-director` for the art bible | Approved earlier stages |
| Orchestrator | None | Routing rules, as now | List and extract |
| Implementer and reporter | None | Its task type's own list, as now | Named sections |
| Reviewer | None | None, as now | The same sections, to judge against |

### Versions to bundle

| Source | Pin | Why this one |
|---|---|---|
| BMAD-METHOD | v7.2.1, commit `5b9138e` | Newest release on 2026-12-21 |
| Game Dev Studio | `main` at `1bea732`, two commits after v0.7.2 | Adds the fix for finding the project from a subfolder. The other commit changes only release automation |

Taken from v7: `bmad-facilitate`, `bmad-brainstorming`, `bmad-forge-idea`, `bmad-deep-recon`, the analyst, PM, UX, architect and product
owner agents, the `bmod-method` and `bmod-core-tools` folders (templates and records), and the helper scripts.

Taken from GDS: brainstorm, game brief, domain research, GDD, narrative, UX, architecture, epics and stories, and readiness.

Left out of both: every build, sprint, review, test, retrospective and quick-build skill, and party mode. Several skills suggest party
mode and advanced elicitation in their greeting, so the overrides tell them these are not available.

BMAD already installed in other projects on this machine is v6 (6.3.0 to 6.12.4, with GDS 0.4.0 in Scrapitalism). The wizard neither uses
nor changes those copies, and they need no update for this. Moving a project that is part way through to v7 renames skills and replaces
the sprint file, so do that only for its own reasons.

**Why pinned copies and not BMAD's installer:** the installer needs Node and a network, `/bmad setup` is itself a conversation, it writes
into the project's skill folders, and upstream renames often. The cost is that updates are a deliberate job with a test run. Keep the
upstream version and hashes in a manifest and keep local changes in BMAD's own override files, never in the copies.

### The planner role

- One conversation per stage, resumed turn by turn as the orchestrator chat is. A fresh one for each stage, given the approved documents
  rather than the old chat. BMAD also recommends fresh chats.
- It may write only in the planning folder and may use web search. It cannot touch source code, git or settings. The guard needs this as
  a new role, between today's read-only and implementer roles.
- It does not hold the orchestrator's lock, so other projects and chats carry on.
- Each reply carries the message plus structured parts: the question, its options, the recommendation, decisions made and assumptions.
  The dashboard draws buttons from these. If they are unreadable, the plain message still shows.
- BMAD agents put an icon on every message. The bundled overrides switch that off, along with emoji in documents.
- Planning stages appear as task types in Settings, so you choose the model for each. Nothing is picked for you beyond a default.
- Version 1 needs a provider that can resume a conversation: Claude first, then Antigravity. Others can follow by re-reading the files.

### State and files

| Where | What | In git |
|---|---|---|
| `docs/planning/` | Brief, PRD or GDD, UX, architecture, epics, decisions, open matters | Yes |
| `docs/ui-guide.md` and the token file | How an application looks and behaves | Yes |
| `docs/design-brief.md`, `docs/art-bible.md` | One-page versions AOS already reads for games, made from the full documents | Yes |
| `_bmad/` | The skills' helper scripts and settings | No, excluded like `.aos/` |
| `.aos/` database | Stage, status, conversation ids, spend | No |

The documents are the truth; the database only says where you are. BMAD v7 marks unfinished sections in the document itself, so progress
and resume can be read from the file. GDS documents need a small equivalent.

Abandoning a project keeps the folder; removing it is always a separate, confirmed step.

### Handing over to the orchestrator

- Approving a document adds it to `project_docs`, so the build side gets it by the general rules above.
- Requirement ids (`R-12`) go from the PRD or GDD to epics, items and the goal check, which reports each as met or not.
- The approved PRD or GDD, architecture and epic list become `spec` contracts, whose rule is already "a change waits for approval".
- No BMAD sprint file or ticket status is written. AOS reads status files as work under way elsewhere, so a second set would mislead it.

### Code

| Part | Files |
|---|---|
| Project documents | `aos/projectdocs.py` (new), `aos/engine.py`, `aos/survey.py`, `aos/surveying.py`, `aos/config.py` |
| Stages, skill table, state, open matters | `aos/planning.py` (new) |
| Creating a project, planning state | `aos/app.py`, `aos/git_ops.py`, `aos/surveying.py`, `aos/packs.py` |
| Planner sessions and role | `aos/engine.py`, `aos/providers.py`, `aos/guard.py`, `aos/config.py` |
| Skills | `aos-planning/` (new), `THIRD-PARTY-NOTICES.md` |
| Routes and screens | `aos/server.py`, `aos/static/` in new files, since `index.html` is already 4,344 lines |
| Requirement for `uv` | `aos/packs.py` |

`aos/engine.py` is over 11,000 lines. Planning goes in its own module as a mixin, as chapters and goal runs do.

## Order of work

Each phase is useful alone and ends in a check.

| Phase | Delivers | Done when |
|---|---|---|
| A. Project documents | `project_docs`, the UI guide and its checks, survey suggestions. Separate from the wizard | A `ui` item in an existing web app is briefed with, and reviewed against, its UI guide. Unity briefs are unchanged |
| 0. Proof | Run `gds-gdd` and John's PRD by hand through resumed, headless Claude turns with the planned limits | Both finish a document over several turns, survive a restart, and stay inside the planning folder. Cost per stage is known |
| 1. Create a project | New project button, folder, repository, basics form, planning state | An idea becomes an open, quiet AOS project |
| 2. One stage, whole | The planner role, the bundle, the skill test, the conversation and document screen, for the Brief on both paths | A user finishes a brief, closes AOS, returns and changes it. No other session sees a planning skill |
| 3. Hand-over | Contracts, foundation item, open matters register and cards, launch page | A brief alone (the Quick depth) leads to a running skeleton and a first slice, in Unity and on the web |
| 4. The other stages | Design, look, technical, epics, readiness, checklist, topic rules, planning spend limit | A Standard web app and a Standard Unity game go from idea to first slice |
| 5. Living plan | Plan tab, change the plan, review after each epic, measures | A design change updates every affected document and the queued work |

Phase 3 comes before the remaining stages on purpose: it proves the whole path with one document before six more are added.

A and 0 are independent and can run at the same time. Phase 3 needs A. Phases 1 and 2 can be built side by side after phase 0, and so can
phase 4's stages once the first is settled.

## Risks

| Risk | Answer |
|---|---|
| BMAD skills do not behave in headless, turn-by-turn use | Phase 0 decides. If they fail, write AOS's own stage skills using BMAD's templates, which the licence allows |
| GDS and v7 scripts disagree in full use | The customization script is already tested with all 11 GDS planning skills. Phase 0 covers the rest of a run |
| Project documents make every brief bigger | Limits per document, sections instead of whole files, and nothing for types with no document. Compare brief sizes before and after |
| Too many questions, people leave | Quick depth, "You decide" everywhere, and stop points measured |
| Handsome documents, weak thinking | A separate critic session looks for gaps, and readiness fails on untestable requirements |
| The AI agrees with everything | Coaching rules require at least one real challenge to scope and one named rival per project |
| Web research carries hidden instructions or wrong claims | Treated as untrusted text, with sources kept. The planner cannot run code or touch source |
| Upstream changes | Pinned copies, a manifest and a rerun of phase 0's script before any update |

## Licence and name

BMAD and GDS are MIT, which works with AOS's GPL. Their notices go in `THIRD-PARTY-NOTICES.md`. "BMad" is a trademark: the feature
cannot carry it in its name, but "works with the BMad Method" is allowed. Call it **New project**.

## Not in the first version

- Teams planning together, or several people approving.
- Planning a large change to an existing project. The same stages will suit it later.
- Building Unreal or Godot projects. The wizard can plan them and says plainly that AOS has no pack for them yet.
- Voice-led planning and planning from the phone.

## Decisions taken (2026-12-21)

1. BMAD plans and AOS builds. Planning skills go only to the planning session whose stage needs them.
2. The skills are bundled with AOS at pinned versions.
3. The first users are technically comfortable people with an idea.
4. Unity games and web apps are the baseline.
