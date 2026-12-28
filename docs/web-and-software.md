# Web apps and software projects

Packs, the programs a project needs, preparing each worktree, the dev server, screenshots of a running app and the web task types.

Back to the [README](../README.md).

AOS works the same way on any project: plans, worktrees, file claims, review, batch merge and test, model
tiers and records do not care whether the code is a web app, a service, a library or a game. What differs
is which kinds of work a project does, and what each kind needs. That is what packs are for.

## Packs and detection

A pack is a named set of task types, the skills suggested for them, the Settings sections that belong to
them and the programs they need. A project turns on one or more. A Unity game with a web admin page, for
example, wants the game packs and the web pack together.

| Pack | Adds | Needs |
|---|---|---|
| Software (always on) | `feature`, `bugfix`, `tests`, `refactor`, `design`, `docs`, `trivial`, `debugging`, `code-review`, `research`, `build-config`, `ui`, `visual-check`, `feature-review`, `migration`, `dependency` | A coding agent CLI and git |
| Web | `e2e`; web skills for `visual-check`, `feature-review` (`product-reviewer`) and `e2e` (`qa-engineer`); the dev server and `browse.py` | Node.js when the repository has a `package.json`; optionally Playwright for AOS |
| Game (Unity), `game-unity` | `unity-scene`, `unity-editor`, `balance`, and game skills for `design`, `ui`, `visual-check` and `feature-review` | The Unity Editor matching `ProjectVersion.txt` |
| 3D art (Blender, VGAC), `game-3d` | `asset-3d`, `vgac`, the `blender-game-assets`, `comfyui-game-art` and `vgac-unity-assets` skills, planner notes for the concept, build and wire route, and the Blender and VGAC settings | Blender; VGAC running; ComfyUI for concept pictures |
| Story and text, `narrative` | `creative-writing`, `storyboard`, `copy` | Nothing |

The game packs are covered in [Game development](game-dev.md).

A task type is offered in plans when any pack that lists it is on. A type no pack lists, such as one you
added yourself, is always offered. `plan_types.include` and `plan_types.exclude` in config still win over
packs. The Settings sections for Unity, Blender and VGAC show only while their pack is on.

**Detection.** The first time a repository is opened, AOS looks at its files and suggests packs:

- a `ProjectVersion.txt` in a Unity project: Game (Unity);
- `.blend` files (up to three folders down), a VGAC project linked to the game, or a Unity project set up for
  3D (`m_DefaultBehaviorMode: 0` in `EditorSettings.asset`): 3D art;
- a `package.json` (at the root or one folder down) that names a web framework such as `react`, `vue`,
  `svelte`, `next`, `nuxt`, `vite`, `astro`, `solid-js` or `@angular/core`, or an `index.html` at the
  root, or a `public/index.html`: Web;
- anything else: Software alone.

Needs you asks once ("This looks like a web app: turn on these packs?") with the suggestion ticked and a
line on what each pack adds. Until you answer, AOS uses what it found. Repositories opened before packs
existed were moved to the packs that match what they use, so a Unity project kept all its task types.

**Changing packs.** Settings, **Project** has **Packs**, a row of tick boxes (hover a pack for what it adds); tick or
untick and press Save. Software stays on. The task types of packs that are off are hidden in the Task
types table, which has a **Show all task types** box if you want to see them.

Packs are built into AOS, not read from the repository's config, so a repository cannot define one. Config
only stores which are on: `"packs": ["software", "web"]`, or `null` while you have not chosen.

## Requirements and install prompts

Settings, **Tools** has a **Requirements** section listing every program the packs that are on need. Each one is
marked found (with its path and version) or missing, and a missing one shows:

- what it is and why the pack wants it;
- the official download link and, where there is one, the command to copy (a **Copy** button);
- the step to take afterwards;
- what waits without it, and which items are waiting now.

**Check again** looks again. Answers are kept for a minute so the dashboard does not search the disk on
every refresh. A missing requirement also shows once in Needs you (and on Telegram) when its pack is
turned on, and again only if an item is held by it. An item that waits says why in its Notes column.

What can appear in the list:

| Requirement | Shown when | How AOS finds it |
|---|---|---|
| Claude Code, Antigravity, Codex CLI, Ollama | the orchestrator, the reviewer or a tier of a task type in use runs on that provider | the provider's own command on PATH |
| Node.js and npm | the Web pack is on and the repository has a `package.json` | `node` on PATH |
| Playwright for AOS | the Web pack is on (optional) | importable in AOS's own Python |
| Playwright Chromium | the Web pack is on (optional) | a Chromium build in the browsers folder |
| Unity Editor | the Game (Unity) pack is on | the editors folder or `Unity.exe`, matching the project's version |
| Blender | the 3D art pack is on | `blender.exe` from Settings or the usual places |
| VGAC | the 3D art pack is on | its health address answers |

**Where programs live.** You choose every install location and AOS only remembers it; nothing lands on C:
unasked. Each missing requirement has a **Browse** button (**Change** once found) for its location, or the
same fields further down Settings:

- Playwright browsers folder: `tools.playwright.browsers_path`
- Unity editors folder and `Unity.exe`: `tools.unity.editors_dir`, `tools.unity.exe`
- Blender: `tools.blender.exe`
- VGAC address and program: `vgac.url`, `vgac.exe`

**Playwright for AOS.** Screenshots of your app come from Python Playwright installed into AOS's own
`.venv`, so they work whatever your project's own stack is. Your project's own end-to-end tests stay yours.
Both Playwright rows have an **Install** button. It asks for the browsers folder first (suggested: a
`.playwright-browsers` folder inside AOS's own folder, so on the drive AOS is on), saves it, and only then
runs two commands, visibly, in an install log:

```text
python -m pip install playwright
python -m playwright install chromium
```

The first runs in AOS's own Python with its package cache inside AOS's folder; the second runs with
`PLAYWRIGHT_BROWSERS_PATH` set to your folder. Expect a download of about 1 GB: Chromium, its
headless build, ffmpeg and winldd.
Nothing is downloaded until you choose a folder and press Install. AOS never falls back to Playwright's own
folder under `%LOCALAPPDATA%`.

AOS installs nothing else for you: for everything else it shows the link and the command and you run it.

## Preparing each worktree

A new worktree starts bare: no `node_modules`, no `.env`, no local database, and two dev servers that both
want port 3000 collide. The **Worktrees** page of Settings (`worktree_setup` in config) fixes
that. Everything is off until you fill it in. It applies to item worktrees, the Unity lane and the
integration worktree that runs batch tests. AOS does the work, never the agent, and the session starts
only after it succeeded.

| Field in config | Settings label | Default | What it does |
|---|---|---|---|
| `copy_files` | Copy files | empty | Files or globs, relative to the repository, copied from the main checkout into each new worktree |
| `install_command` | Install command | empty (no install) | Run once in each new worktree, for example `npm ci --prefer-offline` |
| `install_in` | Install in | `work`, `lane`, `integration` (all three) | Which worktrees get the install: item worktrees, lanes (Unity), the integration worktree |
| `install_when_changed` | Install again when | `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `requirements*.txt`, `poetry.lock`, `uv.lock` | In a worktree that stays (a lane, the integration worktree), the install runs again when one of these files differs from the last install there |
| `cache_dir` | Package cache | empty: a `_cache` folder next to the worktrees | One package cache shared by every worktree, on the project's drive |
| `ports` | Ports | `{"enabled": false, "start": 41000, "per_worktree": 1}` | Ports AOS hands out, never shared |
| `env` | Environment | empty | Extra environment per worktree, one `NAME=value` per line |
| `install_cpu`, `install_ram_gb` | Install reserves | `1`, `1.0` | CPU cores and GB of RAM the install reserves while it runs |

**Copied files.** Listed paths are copied from the main checkout into each new worktree when they are not
there yet. They must be git-ignored in the main checkout (and hold no file git tracks), so a copy can
never be committed; one that is not is skipped and Settings shows why, and the fix is to add it to
`.gitignore` first. Paths must lie inside the repository, and `.git` and `.aos` are never copied. A copy
the worktree itself does not ignore is removed again. Copied files go away with the worktree.

**The install.** AOS runs `install_command` without a shell, so `&&`, `|` and redirection do not work; use
one program and its arguments. The package manager's cache (npm, yarn, pnpm, pip, uv) is pointed at the
shared `cache_dir`, so later worktrees install from disk. The install's output goes to a log you can open
as **Install log** on the item. A failed install is an infrastructure failure: the item is retried as for
any hiccup that is not the agent's fault, and the attempt is not counted against the agent.

**`setup_command`.** The older `setup_command` setting is still read. An existing one without shell
syntax was moved into `worktree_setup.install_command` once, with `install_in` set to the integration
worktree only, where it always ran. One that needs a shell (`&&`, `|`) stays as it was and keeps running
for batches as before.

**Ports.** With ports on (or while any `env` value uses `{port}`), each worktree gets `per_worktree`
ports counted up from `start`, skipping any that something already listens on or another worktree holds.
The session, its install and the batch tests get `PORT` and `AOS_PORT` (the first port) and `AOS_PORT_1`,
`AOS_PORT_2` and so on for the rest, and the brief names them.

**Environment placeholders.** Values in `env` may use `{port}`, `{port1}` and so on, `{worktree}` (its
folder), `{item}` (the item number) and `{repo}` (the main checkout), for example
`DATABASE_URL=sqlite:///{worktree}/dev.db` or `COMPOSE_PROJECT_NAME=aos{item}`.

The Files and hardware tab lists each prepared worktree with its ports and the time of its last install, and
the install reserves CPU and RAM like a tool run.
`worktree_setup` is a command setting and falls under the trust rule: nothing runs until you trust the
repository's config ([Safety](safety.md#trusting-a-repositorys-config)).

## Screenshots of the running app: browse.py

An agent cannot judge a web page it has no picture of, and opening pictures in a session is expensive.
`aos\browse.py` makes the picture without putting it in the conversation, in the same spirit as the
look command: it saves a file, prints the path, and the session judges the picture with
[`look.py`](game-dev.md#screenshots-and-the-look-command). It is the only way a session drives a browser, and
the guard lets the task types that need it (`ui`, `e2e`, `visual-check`, `feature-review`) run it the way it lets sessions run `look.py` and `unity_cmd.py`.

It needs Playwright and a browsers folder (see Requirements above). It refuses to run if
`PLAYWRIGHT_BROWSERS_PATH` is not set, and never falls back to Playwright's own folder.

A route such as `/settings` means `http://127.0.0.1:<port>/settings`. The port is `--port`, else
`AOS_PORT`, else `PORT`.

```powershell
python -X utf8 aos\browse.py shot /settings --viewport 1280x800 --full --wait "#app" --name settings
python -X utf8 aos\browse.py console /settings
python -X utf8 aos\browse.py a11y /settings
python -X utf8 aos\browse.py run flow.json
```

| Command | What it does | Exit |
|---|---|---|
| `shot <route>` | Saves a PNG and prints its path and size. `--viewport WxH` (default `1280x800`), `--full` for the whole page, `--wait <selector>` to wait for an element first, `--name` for the file name | 0 |
| `console <route>` | Loads the page and prints console errors, page errors and failed requests | 1 when there are any |
| `a11y <route>` | Runs an axe-core scan and prints the violations grouped by impact | 1 when there are any |
| `run <file>` | Runs a short flow from a JSON file and saves a picture at each `shot` step | 0 |

`--port` and `--timeout` (seconds for the whole call, default 60) go before or after the command. Exit 2
means an error: no port, no browsers folder, Playwright missing, a refused address, bad steps or a
timeout.

**A flow file** is a list of steps, or `{"steps": [...]}`, at most 50, the first a `goto`:

```json
[
  {"do": "goto", "url": "/login"},
  {"do": "fill", "selector": "#name", "value": "Ada"},
  {"do": "click", "selector": "#save"},
  {"do": "wait_for", "selector": ".done"},
  {"do": "shot", "name": "after-save"}
]
```

The actions are `goto`, `click`, `fill`, `press` (a `key`, optionally on a `selector`), `wait_for` and
`shot` (`name`, `full`). Nothing else is accepted: it is not a script.

**Accessibility scans.** `a11y` uses axe-core from the project's own `node_modules\axe-core\axe.min.js`,
or the file named in `AOS_AXE_PATH`. AOS does not ship or download it: with neither present the command
says how to add it (`npm install --save-dev axe-core`) and exits 2.

**Own ports only.** The page and every request it makes may reach only `localhost`, `127.0.0.1` or `[::1]`
on the session's own ports (`AOS_PORT`, `PORT`, `AOS_PORT_<n>`; `--port` must be one of them). Anything
else is blocked and listed as `BLOCKED (not local)`, so a session cannot use it to browse the web. Downloads
are off.

**Never the dashboard.** AOS's own dashboard port (8877, or `AOS_DASHBOARD_PORT`) is never allowed, even if
a session names it.

**Where pictures go.** `<worktree>\.aos-scratch\evidence\`. They move to `.aos\evidence\item<id>\` when the
session ends, like other evidence, and are deleted with the item. You can [see them on the
dashboard](game-dev.md#screenshots-and-the-look-command). Judge one with
`look.py check <image> --check "..."` or `look.py ask <image> "<question>"`; the session never opens it. Each
call is also logged to `.aos\logs\browse.log`.

## The dev server

Pictures and end-to-end checks need the app running. With a `dev_server` command set, AOS starts it in the
worktree, not the agent, and stops it when the session ends. **Dev server** in Settings, **Testing** (shown
while the Web pack is on) holds the fields:

| Field in config | Settings label | Default | What it does |
|---|---|---|---|
| `command` | Command | empty (no dev server) | Run in the worktree without a shell, after the worktree is prepared, for example `npm run dev -- --port {port}`. `{port}` is the worktree's own port |
| `url` | Address | `http://127.0.0.1:{port}/` | AOS waits until this answers. Any HTTP status counts as up. It must be on this machine (`localhost`, `127.0.0.1` or `::1`) |
| `start_timeout_s` | Start timeout | `60` (1 to 3600 seconds) | How long to wait for the address to answer |
| `for_types` | Task types | `ui`, `visual-check`, `feature-review`, `e2e` | The task types whose sessions get the dev server |
| `screens` | Pictured pages | empty (none) | Up to 20 routes, such as `/settings`, that AOS pictures for [Current look](#current-look) each time a batch lands |
| `for_batch` | Batch checks | off | Also start it in the integration worktree before the batch checks and stop it after, so an end-to-end suite such as `npx playwright test` can run against it |

Setting a command turns worktree ports on (`worktree_setup.ports.enabled`), because the server needs a port
of its own. The server gets `PORT` and `AOS_PORT` set to that port, plus the worktree's other environment,
and the session's brief says where the app is running and tells the agent not to start another server or
use another port. `dev_server` is a command setting and falls under the trust rule
([Safety](safety.md#trusting-a-repositorys-config)). A config saved before the `e2e` type existed had it
added to `for_types` once.

AOS stops the whole process tree when the session ends, fails or is cancelled, and waits for it to exit.
The server's output goes to a log, shown on the item as **Dev server log** next to the address it runs at.
It never starts on the AOS dashboard's port, and a command that needs a shell (`&&`, `|`) or an address that
is not on this machine is refused with the reason. Put several steps in one script and run that.

A server that cannot start, exits early or does not answer within the start timeout is an infrastructure
failure, like a failed install: the session never starts, the item is retried without counting against the
agent, and the message ends with the tail of the server's log.

With `for_batch` on, the server is started in the integration worktree before the batch's checks. If it does
not start, the batch stops with an error ("the dev server did not start", with the end of the server's log
in the batch log), the accepted items go back to ready, and automatic batches wait 10 minutes or a manual
**Merge and test**. The server is stopped when the checks end, whatever the result.

## Current look

The **Current look** panel on the Work tab shows the newest picture of each screen of the merged app or game, not
every screenshot. It starts folded, and stays open once you open it. Screens are grouped by the run that pictured
them, with its date and how many changes have landed since, so one group can be older than another. Click a picture to
see it full size: the arrows beside it (or the left and right keys) go to the next screen, and its last 10 pictures are in a strip below (up and down).
**Hide**, shown when you point at a screen, leaves it out. The panel appears once there is a picture or a page to
take one of.

The line at the top says where the next pictures are expected from: the check that is under way or closest to starting,
and the items it waits for. When no check is planned, it says so.

Pictures come from merged code only, and they are sent to your browser only, so they cost no tokens:

- **Web apps.** List pages under **Pictured pages**. After a batch lands, AOS starts the dev server from the merged
  code in the integration worktree, pictures each page at 1280x800 with `browse.py`, and stops the server. **Take
  pictures now** does it at once. The next batch waits until this is done. A page that fails is named on the panel
  and never affects the batch. It needs Playwright (Requirements) and does not run in Local Mode.
- **Games, and any project.** When a `playtest`, `integration-check`, `scene-check`, `visual-check` or
  `feature-review` session reports, its pictures become the newest of the screens they are named after, so a
  playtest kit that names its captures the same way each time builds up a history. AOS never starts Unity just for
  pictures. Contact sheets, bursts and marked differences are left out.

Small copies are kept in `.aos\screens\` (60 screens), apart from the evidence, so they stay when old items are
deleted.

## What a web session is told

A session whose task type may run `browse.py` (`ui`, `e2e`, `visual-check`, `feature-review`) gets a
**Checking your work in the browser** section in its brief while the Web pack is on. It says:

- the app runs on the worktree's own port, and `browse.py` is the only way to drive it;
- the four commands (`shot`, `console`, `a11y`, `run`) with the options above;
- look at each screen at three sizes: 375x812 (phone), 768x1024 (tablet) and 1280x800 (desktop);
- judge every picture with `look.py` and never open it; read the console and accessibility output as text first;
- do not install browsers: `playwright install` is refused, AOS did that already.

If Playwright or its browser is not installed for AOS yet, the section says so instead: the browser will not
work, the agent must not try to install it, and its report says the page was not checked in a browser. Each
session also gets the browsers folder and AOS's own port in its environment, which is how `browse.py` finds
the folder and refuses the dashboard.

## Task types for web and software projects

Three task types are for this kind of work. Their models and tiers are set in Settings like any other type.

| Type | Pack | What it is for | Notes |
|---|---|---|---|
| `e2e` | Web | Write or fix end-to-end tests that drive the running app in a browser. One user flow per item, with stable selectors and no fixed sleeps | Cheap tier by default. May run `browse.py` to check a flow by hand first. Gets the dev server (it is in `for_types`) |
| `migration` | Software | Database schema and data migrations. One migration per item | Mid tier by default. `max_running` is 1: migrations run one at a time, because their numbers and order collide across worktrees. Its files should claim the migrations folder; a data migration says in its description how it is undone |
| `dependency` | Software | Add, upgrade or remove a package. One package or one coordinated group per item, with the reason in the description | Cheap tier by default. AOS adds the manifests and lockfiles the repository has to its files (see below) |

**What `dependency` claims.** When a `dependency` item is created, AOS adds every manifest and lockfile the
repository tracks, at the root or one folder down, to the item's files: `package.json`, `package-lock.json`,
`pnpm-lock.yaml`, `yarn.lock`, `pyproject.toml`, `poetry.lock`, `uv.lock` and `requirements*.txt`. Two package
changes never run at once. Another item waits only if it claims one of those files too; a feature item does
not claim lockfiles automatically.

**Its commands.** The type's `allow_commands` list holds one pattern per package command: `npm install` (with at
least one package name) and `npm i`, `npm uninstall`, `pnpm add`, `remove` and `install`, `yarn add`, `remove`
and `install`, `uv lock`, `add` and `remove`, `poetry lock`, `add` and `remove`, and `pip-compile`. Each allows
package names and plain flags only: no global installs (`-g`, `--global`, `--location`, `--prefix`), no URLs or
paths as packages, no shell punctuation.

Like every implementer, a `dependency` session is held back only by the guard's deny list, not by a sandbox.
The list limits what read-only roles may run and documents what the type is for; it does not stop an
implementer from running something else the deny list allows. The batch's tests are what prove a package
change works.

## Planning notes for web work

While the Web pack is on, the orchestrator is told to split a screen change into a `ui` item and a
`visual-check` item that depends on it, so another session than the builder judges the screen; to put
user-flow tests in `e2e` items, one flow each; and to route a package change to a `dependency` item and a
schema change to a `migration` item instead of folding them into a feature. Each of the three types also
carries its own planning note.
