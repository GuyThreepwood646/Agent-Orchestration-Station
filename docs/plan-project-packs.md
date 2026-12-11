# Plan: project packs, so AOS serves ordinary software projects as well as games

Date: 2026-12-11. Status: all six phases built and merged; see the status section below.

## Status (checked 2026-12-11)

All six phases are built. Where the result differs from the plan below:

1. `worktree_setup.install_in` is new: it says which worktrees get the install (`work`, `lane`,
   `integration`; all three by default). A `setup_command` moved into `install_command` runs in the
   integration worktree only, as it always did.
2. Worktree ports are off by default (`ports.enabled` is false, `start` 41000, `per_worktree` 1). They
   turn on when a `dev_server` command is set or an `env` value uses `{port}`.
3. The web pack has its own task type, `e2e`. `migration` and `dependency` sit in the software pack, so a
   project without a web framework plans them too.
4. The Playwright download is about 1 GB (Chromium, its headless build, ffmpeg and winldd), kept in a
   folder you choose.
5. The `product-reviewer` skill is new, suggested for `feature-review` on a web project; `qa-engineer` is
   suggested for `e2e`.
6. The dependency command list (`DEPENDENCY_COMMANDS`) does not bind implementers: a `dependency` session is
   held back only by the guard's deny list, like every implementer. The list limits read-only roles and
   documents what the type is for.
7. Guard entries refuse an agent's own `playwright install`; the dev server's `for_types` includes `e2e`.
8. A Ko-fi "Support AOS" link in the top bar was added, which the plan did not mention.

Not done:

- `browse.py` calls are written to `.aos\logs\browse.log` but not shown on the item or counted in Reports,
  unlike `look.py`'s.
- A session resumed after an AOS restart gets no dev server.
- New screenshots of a web project (its Work tab and the Requirements section) have not been taken.

## Why

AOS's core does not care what kind of project it works on: worktrees, file claims, review, batch merge
and test, model tiers, records and chapters all work the same for a web app as for a game. What is tuned
for games sits on top of that core, and a web or library project gets it anyway:

1. **Skills.** `aos/skills.py` `SUGGESTED` gives the general task types game skills. `feature`, `bugfix`,
   `refactor`, `debugging`, `tests` and `code-review` get `senior-fullstack-engineer`, whose description
   is "Implement game stories end to end ... Unity ... Firebase". `ui` gets game UX, `feature-review`
   gets `game-playtester`, `visual-check` gets `art-director`. A web feature item is briefed as game work.
2. **Task types and planning notes.** `vgac`, `unity-scene`, `unity-editor`, `asset-3d`, `balance`,
   `storyboard` and `creative-writing` sit beside the general types. The Unity ones already drop out of
   plans when there is no Unity project (`_plan_missing` in `aos/engine.py`), but nothing adds types a
   web or service project needs, such as end-to-end tests, migrations or dependency upgrades.
3. **Test rules.** `aos/testing.py` speaks of "a player" and of Unity test levels.
4. **Tools.** The only headless tools are Unity and Blender (`aos/tools.py`). The look command judges
   pictures, but nothing makes a picture of a running web app, so `visual-check` and `ui` work on a web
   project has no evidence to look at.
5. **Each worktree starts bare.** A new worktree has no `node_modules`, no `.env`, no local database and
   no port of its own. `setup_command` runs only in the integration worktree. Two worktrees whose dev
   servers both want port 3000 are the web version of Unity's project lock.
6. **Settings, docs and the dashboard** present Unity, Blender and VGAC to everyone, and the README sells
   AOS as game-first.

Unity and Blender are not hard requirements today; they are only noise for a project that does not use
them. The work here is to make the game parts optional, add the software parts, and tell the user what to
install when a part they turned on needs a program they lack.

## Decisions taken (2026-12-11)

1. **Packs, not a single mode.** A project turns on one or more packs. A Unity game with a web backend or
   an admin dashboard, or a WebGL build, needs both the game and the web parts, which a single
   "game or software" switch would force you to choose between. A preset is suggested at first open.
2. **The browser tool runs on AOS's own Playwright.** `aos/browse.py` uses Python Playwright installed
   into AOS's own `.venv`, as an optional extra, so screenshots work whatever the project's own stack is.
   The project's own end-to-end tests (for example `@playwright/test` in `package.json`) stay the
   project's and run as batch checks.
3. **The user decides where third-party programs live.** Nothing lands on C: unasked. Playwright
   downloads its browsers (about 150 to 300 MB) to `%LOCALAPPDATA%\ms-playwright` by default; AOS
   instead sets `PLAYWRIGHT_BROWSERS_PATH` to a folder the user picks, suggesting one inside AOS's own
   folder (so on the drive AOS is on). The same goes for Unity, Blender and VGAC: the user installs them
   where they like, and AOS asks for the location when it cannot find them (see "Where each program
   lives" below).
4. **AOS never installs programs on its own; keep it easy.** It shows what is missing, why the pack
   wants it, a link and the exact command, and a button to check again. Optional extras that live inside
   AOS's own `.venv` (Python Playwright and its browser) also get an **Install** button that asks for the
   folder first, then runs the command visibly in a log, only when the user presses it.

## Design

### Packs

A pack is a named set of:

- task types it adds, and task types it hides when it is off;
- skill suggestions per task type, which override `SUGGESTED`;
- tools (`tools.<name>`) and services (`needs_service`) it uses;
- planning notes added to the orchestrator's brief;
- requirements: the programs it needs, each with how to detect it and how to get it (below);
- the Settings sections and docs that belong to it.

Packs live in code beside `DEFAULTS` (`aos/packs.py`), not in the repo's `.aos/config.json`, so a
repository cannot define a pack's commands. A project's config only stores which packs are on:
`"packs": ["software", "web"]`.

Proposed packs:

| Pack | Adds | Needs |
|---|---|---|
| `software` (always on) | `feature`, `bugfix`, `tests`, `refactor`, `design`, `docs`, `trivial`, `debugging`, `code-review`, `research`, `build-config`, `dependency`, `migration` | a coding agent CLI, git |
| `web` | `ui`, `e2e`, `visual-check`, `feature-review` with web skills; dev server per worktree; `browse.py` | Node.js (if `package.json`), Playwright (optional extra) |
| `game-unity` | `unity-scene`, `unity-editor`, `balance`, game skills on `ui`, `visual-check`, `feature-review` | Unity Editor matching `ProjectVersion.txt` |
| `game-3d` | `asset-3d`, `vgac` | Blender; VGAC running |
| `narrative` | `creative-writing`, `storyboard`, `copy` | none |

`plan_types.include` and `exclude` stay, and still win over packs. `plan_needs` gains `pack:<name>`.

**Detection.** When a repository is opened for the first time AOS looks at its files and suggests a set:

- `ProjectVersion.txt` under a Unity project: `game-unity`;
- `*.blend` files, or a VGAC project already linked: `game-3d`;
- `package.json` with a web framework (`react`, `vue`, `svelte`, `next`, `vite`, `astro` and the like),
  or an `index.html` at the root or in `public/`: `web`;
- otherwise `software` alone.

The suggestion shows once in Needs you ("This looks like a web app: turn on the web pack?"), with the
packs ticked and a short line on what each adds. Existing repositories migrate to the packs that match
what they use today, so nothing changes for current game projects (`task_types_version` bump, as earlier
migrations do).

### Asking the user to install what a pack needs

Each requirement says:

- **what** it is and **why** the pack needs it ("Playwright: takes screenshots of your app for
  visual checks");
- **how AOS finds it** (a command on PATH, a known install folder, a URL that answers);
- **how to get it**: the official download link, the install command to copy, and any step after
  install (for example "then press Refresh in Settings" or "sign in");
- **what happens without it**: which task types and checks wait or are dropped from plans.

Where it shows:

1. **Settings, a "Requirements" section** listing every requirement of the packs that are on, each
   marked found (with the path and version) or missing (with the link, the command and a **Check again**
   button). Copy buttons on commands.
2. **Needs you**, once per missing requirement when a pack is turned on, and again only if an item is
   held by it. An item that waits shows the reason in its Notes column, as Unity items do now.
3. **Phone**: the same notice on Telegram, with the link.

The existing cases move onto this instead of their own messages: agent CLIs "(not installed)", Unity and
Blender "not found", VGAC "not running: open it", and Ollama not running. Starting entries:

| Requirement | Detected by | Where to get it |
|---|---|---|
| Claude Code, Antigravity, Codex CLI | command on PATH | each provider's install page, the npm or installer command |
| Ollama | `ollama` on PATH, service answering | ollama.com/download |
| Node.js and npm (or pnpm, yarn) | command on PATH, version | nodejs.org; `winget install OpenJS.NodeJS.LTS` |
| Playwright for AOS (Python package) | importable in AOS's `.venv` | **Install** button: `pip install playwright` in AOS's `.venv` |
| Playwright browser (Chromium) | present under `PLAYWRIGHT_BROWSERS_PATH` | **Install** button: `python -m playwright install chromium` with that path set |
| Unity Editor | Unity Hub editors folder, matching version | unity.com/download, then the version from `ProjectVersion.txt` in Unity Hub |
| Blender | Blender Foundation folder or PATH | blender.org/download |
| VGAC | health URL answers | how to start VGAC |

#### Where each program lives

The user chooses every install location; AOS only remembers it.

- **Playwright for AOS**: the Install button asks for the browsers folder (suggested: inside AOS's own
  folder) before it downloads anything, and saves it as `tools.playwright.browsers_path`. AOS passes it
  as `PLAYWRIGHT_BROWSERS_PATH` to every Playwright run. A **Change folder** button moves it later.
- **Unity**: the requirement tells the user that Unity Hub's Preferences set where editors install, so
  they can put it on any drive. `tools.unity.exe` and a new `tools.unity.editors_dir` (the Hub's editors
  folder) let AOS find editors there; Settings has a Browse button for each.
- **Blender**: installs anywhere (the installer, or the portable zip unpacked to any folder);
  `tools.blender.exe` with a Browse button.
- **VGAC**: a new `vgac.url` (today fixed at `http://127.0.0.1:8765`) and an optional `vgac.exe`, so AOS
  can say where VGAC is and offer to open it.
- **Node.js and the project's own tools**: on PATH, wherever the user installed them; the requirement
  shows the path AOS found.

Links and commands live in `aos/packs.py` with the requirement, so the docs and the dashboard read the
same text. AOS itself never runs `winget`, `choco` or an installer; the guard already refuses them to
agents too.

### Preparing each worktree

New per-project settings under `worktree_setup`, all off by default, used by every worktree (implementer,
lane and integration):

- `copy_files`: git-ignored files and folders copied from the main checkout into each new worktree, such
  as `.env.local` or `config/dev.json`. Never `.git`, never `.aos`. Copied files are excluded in the
  worktree so they are never committed.
- `install_command`: run by AOS once per new worktree, before the session starts, for example
  `npm ci --prefer-offline` or `pnpm install --frozen-lockfile`. With pnpm or npm the package cache is
  shared, so later worktrees install from disk. The session starts only once it succeeded; a failure is an
  infrastructure retry, not the agent's fault. The existing `setup_command` becomes this setting for the
  integration worktree.
- `ports`: a block of ports AOS hands out, one (or a few) per worktree, given to the session and its dev
  server as `PORT` and `AOS_PORT`, and named in the brief.
- `env`: extra environment per worktree, with `{port}`, `{worktree}` and `{item}` placeholders, for
  example a per-worktree SQLite file or `COMPOSE_PROJECT_NAME=aos{item}` so docker compose stacks do not
  collide.

The install time and disk use show on the Files and hardware tab, and the install reserves CPU and RAM
like a tool run does.

### The dev server and `browse.py`

A `dev_server` setting in the web pack: the command (`npm run dev -- --port {port}`), the URL to wait for
(`http://127.0.0.1:{port}/`), a start timeout, and whether it is needed by item checks, batch checks or
both. AOS starts it in the worktree when something asks for it and stops it when the session ends.

`aos/browse.py` is the only way a session drives a browser, like `unity_cmd.py` is for Unity. It is on
the guard's allowed helpers (`helper_pattern("browse.py")`) for the types that use it:

- `browse.py shot <route> [--viewport 1280x800] [--full] [--wait <selector>]` saves a picture to
  `.aos-scratch/evidence/` and prints its path, so the session judges it with `look.py check` and never
  opens it.
- `browse.py console <route>` prints console errors and failed requests.
- `browse.py a11y <route>` runs an accessibility scan (axe-core) and prints the violations.
- `browse.py run <script>` runs a short Playwright script from the scratch folder for a flow (log in, add
  to cart) and saves a picture at each marked step.

It starts the worktree's dev server if it is not running, uses the worktree's port, and allows only
`localhost` and `127.0.0.1` URLs. Each call is logged like `look.log`, so time and any vision calls count
toward the item.

The Playwright MCP server stays off by default. It sends the page structure into the conversation on
every step, which costs far more than a screenshot checked outside it. A task type may still name it in
`mcp_servers` for open-ended exploratory QA.

### Batch checks for web projects

- The project's own end-to-end suite runs as a batch check (`npx playwright test`), with the dev server
  started on the integration worktree's port first. Unlike Unity, browsers lock nothing, so a check may
  also run per item (`where: "anywhere"`).
- Visual baselines: `look.py diff` already compares against a baseline picture. The web pack adds an
  optional baselines folder and a batch check that shoots a list of routes and diffs them.

### Task types the software and web packs add

- `e2e`: write or fix end-to-end tests; may run `browse.py` and the project's test runner.
- `migration`: database schema and data migrations. One runs at a time (`max_running=1`), because
  migration numbers and ordering collide across worktrees.
- `dependency`: upgrade or add a package, run by AOS's install step, with the lockfile claimed, so only
  one runs at a time per lockfile.
- `ui`, `visual-check` and `feature-review` stay, but in the web pack their briefs and skills talk about
  routes, viewports and users instead of scenes and players, and `visual-check` gets `browse.py`.

### Skills

Split the game-specific engineering skills into a general core plus game references, so the same skill
serves both and the game pack adds the game references back:

- `senior-fullstack-engineer` becomes general (any stack, test-first, the review checklist), with
  `references/csharp-and-unity.md` and `references/backend-firebase.md` read only when the project uses
  them.
- `senior-ux-engineer`: general UX and accessibility at its core; `game-ux-theory.md` and
  `unity-ui-implementation.md` become game references; a new `web-ui-implementation.md`.
- `qa-engineer`: general test design and bug reports at its core; game test types and platform
  compliance become game references; a new web reference (browsers, viewports, accessibility, network
  failures).
- New `product-reviewer` for `feature-review` outside games: does the feature meet its intent and the
  user's task, judged from browse.py evidence. `game-playtester` stays for the game pack.
- `art-director` stays for games; web `visual-check` uses the UX engineer's visual checklist.
- `aos/skills.py` `SUGGESTED` moves into the packs.

The descriptions of the bundled skills and of `aos-skills/.claude-plugin/plugin.json` are updated to say
which parts are general.

### Test rules

`aos/testing.py` says "a user or another module" instead of "a player", and lists test levels per stack:
unit and integration tests for services, component tests and a few end-to-end tests for web, EditMode
over PlayMode for Unity. The Unity line shows only with `game-unity` on.

## Safety

- `worktree_setup`, `dev_server` and any batch check come from the repository's config, so they are
  commands and fall under the trust rule: nothing runs until the user trusts that config
  (`aos/trust.py`), as with `test_command` and `setup_command` today. Add them to `GATED` in
  `aos/config.py`, the keys the trust check covers.
- AOS, not the agent, runs installs and the dev server. The guard keeps refusing global installs,
  downloads and package managers such as `winget`, and gains `npx playwright install` on its deny list,
  so agents cannot fetch browsers themselves.
- `browse.py` refuses URLs other than the worktree's own local server, so a session cannot use it to
  browse the web.
- Copied files such as `.env.local` may hold secrets. They are copied only when listed, never committed
  (excluded in each worktree), and deleted with the worktree. `docs/safety.md` says so.

## Phases

Each phase ends with the tests passing and can ship alone.

### Phase 1: packs and general skills

- `aos/packs.py` with the packs above; `"packs"` in config; `pack:<name>` in `plan_needs`; migration of
  existing repositories to the packs they already use.
- Detection on first open, with the Needs you suggestion and a Packs row in Settings.
- Settings hides the Unity, Blender and VGAC sections and their task types when their pack is off.
- Skills split into general cores plus game references; `SUGGESTED` moves into packs.
- General wording in `aos/testing.py` and in the orchestrator's planning notes.
- Tests: detection per kind of repo, migration keeps today's types for a Unity repo, plan types per pack,
  skill suggestions per pack.

### Phase 2: requirements and install prompts

- Requirements per pack with detection, link, command and what waits without them.
- The Settings Requirements section, the Needs you notices, the Telegram notice, Check again.
- The **Install** button for AOS's own optional extras (Python Playwright and its browser), which asks
  for the browsers folder first and runs visibly, with `PLAYWRIGHT_BROWSERS_PATH` set to that folder.
- Install locations: Browse buttons and settings for Unity's editors folder, Blender, the Playwright
  browsers folder, and VGAC's URL and program.
- Existing "not installed", "not found" and "not running" messages move onto it.
- Tests: missing and found per requirement, items held with the right reason, notices sent once.

### Phase 3: preparing each worktree

- `worktree_setup`: copied files, AOS-run install with a shared cache, ports, per-worktree environment.
- `setup_command` folds into it for the integration worktree (migrated).
- Trust covers the new commands.
- Tests: copied files are excluded and deleted, a failed install is an infrastructure retry, two
  worktrees never get the same port.

### Phase 4: dev server and browse.py

- `dev_server` start, wait and stop per worktree; `aos/browse.py` with `shot`, `console`, `a11y` and
  `run`; its guard helper pattern and log.
- `visual-check`, `ui`, `e2e` and `feature-review` briefs in the web pack say how to use it.
- The end-to-end batch check with the dev server, and optional visual baselines.
- Tests: a fake dev server in `tests/`, a shot of a local page, refused external URLs, the server stops
  when the session ends.

### Phase 5: software and web task types

- `e2e`, `migration` and `dependency` with their limits and briefs; the new `product-reviewer` skill and
  the web references.
- The orchestrator's planning notes for web work (split UI work into a change plus a `visual-check`, as
  games already do).
- Tests: plan types for a web repo, one migration at a time, the lockfile claimed by dependency items.

### Phase 6: README and documentation

Every phase updates the docs it touches, and this last phase checks the whole set reads as one product
for games and for software:

- **README.md**: the opening and "Why use it" speak to software projects first, with games as one pack;
  Highlights gets "Web apps built in" (dev server per worktree, screenshots with browse.py, end-to-end
  checks) beside "Game development built in"; Quick start's "You need" separates what every project
  needs from what each pack needs, and points to the Requirements section in Settings; the task type
  count and list are brought up to date; Troubleshooting covers a missing requirement, a failed
  worktree install and a dev server that does not start; the Documentation table adds the new guide.
- **docs/web-and-software.md** (new): packs and detection, preparing worktrees, the dev server,
  browse.py, end-to-end and visual checks, the software task types.
- **docs/game-dev.md**: says it covers the `game-unity` and `game-3d` packs and how to turn them on.
- **docs/configuration.md**: packs, requirements, `worktree_setup`, `dev_server`, and skills per pack in
  the bundled skills section.
- **docs/how-it-works.md**: task types per pack, report types, and the worktree setup step in the flow.
- **docs/safety.md**: the new trusted commands, browse.py's local-only rule, copied secret files, the
  guard's new deny entries.
- **docs/reports.md**: browse.py time and worktree installs, if they are counted.
- **docs/contributing.md**: the new test files and the fake dev server.
- **CREDITS.md and THIRD-PARTY-NOTICES.md**: Playwright (Apache-2.0) and axe-core (MPL-2.0) if AOS
  installs or calls them.
- **aos-skills**: the plugin description and the skill descriptions.
- **Screenshots**: a web project's Work tab and the Requirements section.

## Risks

- **Skill splits change briefs for existing game projects.** The game pack must add back the same
  references, so a game item's brief is unchanged. Compare a brief before and after in a test.
- **Dev servers that ignore the port setting**, or that start other services. The `dev_server` command
  is the project's to set; browse.py reports clearly when the URL never answers.
- **Install time and disk.** One `node_modules` per worktree adds up. pnpm's shared store, or npm's cache
  with `--prefer-offline`, keeps it down; the Files and hardware tab shows it, and housekeeping removes
  worktrees as it does now.
