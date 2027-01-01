# Safety

How AOS keeps agents inside their role, and what it does and does not protect against.

Back to the [README](../README.md).

## Trusting a repository's config

A repository whose `.aos\config.json` came with it (git tracks it, or it changed outside AOS) is not
trusted: AOS uses its own defaults for every setting that runs commands or loosens the guard, and starts
no work until you trust that file, or choose AOS's defaults, in Needs you. Your choice is kept in
`.aos-trust.json` next to AOS. A `state.db` that came with a clone is moved aside as `.from-clone`.

The settings that run commands or name programs are trusted settings, which come from AOS's own defaults
until you trust the file: `providers`, `test_command`, `setup_command`, `worktree_setup` (the install
command, copied files, ports and environment), `batch_checks`, `landing_checks` (commands run after a landing), `tools` (where Unity, Blender and
Playwright's browsers are), `vgac.url` and `vgac.exe`, `guard`, and the others listed in
`GATED` in `aos/config.py`. The `packs` setting is not one of them: a pack is only a list of names, and
what a pack contains is built into AOS, so a repository's config cannot add a command by naming one.

## Preparing worktrees and copied files

`worktree_setup` makes AOS, not the agent, run the install in each new worktree (without a shell), so a
session never needs to install anything itself. Files such as `.env.local` may hold secrets, so copying
them is tightly limited:

- Only files you list in `copy_files` are copied, from the main checkout, into worktrees.
- Each must be git-ignored in the main checkout and hold no file git tracks, so a copy can never be
  committed. One that is not is skipped with a warning. A copy that the worktree does not ignore is
  removed again.
- Nothing under `.git` or `.aos` is copied, and a path that leaves the repository is refused.
- Copies live only in the worktree and are deleted with it.

## Screenshots of your own app

`aos/browse.py` drives a headless browser for a session, so it is limited to the session's own app: the
page and every request it makes may reach only `localhost`, `127.0.0.1` or `[::1]` on the ports that
worktree was given. Other addresses are blocked and listed. AOS's own dashboard port is never allowed,
downloads are off, and a flow file accepts a fixed list of actions, not a script. Details:
[browse.py](web-and-software.md#screenshots-of-the-running-app-browsepy).

Agents cannot fetch browsers: the guard refuses `pip install`, global npm installs, `winget` and
downloads, and only the Install button in Settings (you pressing it, with a folder you chose) installs
Playwright and its browser. Three entries in `guard.deny_commands` refuse an agent's own Playwright browser
install, in the forms an agent would try:

```text
npx\s+(-y\s+)?playwright\s+install
playwright\s+install
(py|python3?)(\.exe)?\s+(-X\s+\S+\s+)?-m\s+playwright\s+install
```

A config saved before they existed has them added once. They are regular expressions matched at the start
of each part of a command line, like the rest of the list.

## Dev servers

A dev server is started by AOS, not by the agent, from the `dev_server` command you set (a trusted setting,
so it runs only from AOS's defaults or a config you trusted). It runs without a shell, in the worktree, on
that worktree's own port. It is never started on the AOS dashboard's port, and the address AOS waits on must
be on this machine and not the dashboard's port: otherwise the session does not start and the reason is
shown. AOS stops the server and everything it started when the session ends, fails or is cancelled, and
when AOS itself stops. `browse.py` can reach only the ports its own worktree was given, as described above.
As with the rest of the guard, a dev server runs your project's code as you.

## Local Mode

In Local Mode AOS's own git calls against your repository are refused before git runs: `commit`, `merge`,
`stash`, `update-ref`, `push`, `checkout`, `switch`, `reset`, `restore`, `rebase`, `cherry-pick`, `revert`,
`pull`, `clean`, `add`, `rm`, `mv` and `am`, creating or deleting a branch, and `worktree move`, `lock` and
`unlock`. A code path that forgot the mode fails with an error instead of changing your checkout. The
calls AOS still makes (worktree add, apply, diff, status and its private snapshot index) do not move your
branch, index or stash. Nothing is pushed.

## Pushing

Pushing is opt-in. The `remote` setting is off until you turn it on, and it is a trusted setting, so a
cloned repository's own config cannot turn it on. Only the base branch is pushed, always as a
fast-forward: AOS never force-pushes, never pushes item branches or tags, and never deletes a remote
branch. Agents still cannot push; only the engine does, after a landing. Git never waits for a prompt: a
push or fetch that needs a password or a browser sign-in fails at once, and Needs you says what to do.
Pushing is off in Local Mode. See [Pushing and syncing](how-it-works.md#pushing-and-syncing).

## Safety and controls

- The dashboard is served with a secret made at launch (dev mode keeps one in `.tmp\dev\token`, so
  an open page survives restarts). Every API call must carry it and come from the dashboard's own
  address and host name, or, with phone access on, from the paired phone (see
  [Phone access](#phone-access)), so other web pages, including other local dev servers, cannot
  change settings or start batches.
- A repository's own `.aos\config.json` is used only once you trust it (see [Trusting a repository's config](#trusting-a-repositorys-config)). Until then AOS
  uses its own defaults for providers, commands, the guard, tools, skills, MCP servers and plan
  approval, and starts nothing. Trust is recorded as a hash in `.aos-trust.json`, so any outside edit
  to the file asks again.
- **Work without me** (top bar, or /away on the phone) lets the orchestrator decide for you; see
  [Working on its own](how-it-works.md#working-on-its-own).
- A contract marked `approve` holds its items until you approve them. In Work without me the orchestrator may
  approve them for you, and leaves to you what goes against something you decided. Protected files stay yours.
- **Pause** (top bar) lets running sessions finish but starts no new session, review or automatic
  batch. **Approve all proposed**, **Edit** (proposed or queued items), **Diff** and **Review again**
  (items in review) are on the Work tab; **New orchestrator** (a handover to a fresh orchestrator) is
  in the top bar.
- A batch will not start while the main checkout has uncommitted changes to tracked files on the base
  branch; after a failed batch, automatic batches wait 10 minutes or until you run one yourself.
- Closing AOS (Ctrl+C) stops the sessions it started.

## Phone access

The dashboard on your phone (see [Dashboard on your phone](phone-and-voice.md#dashboard-on-your-phone-nordvpn-meshnet))
is off by default. When it is on, AOS listens on one address only: this PC's NordVPN Meshnet address,
on the dashboard's port. It never listens on all addresses or on your home network.

- **Who can connect.** A connection is closed with no reply unless it comes from the one phone
  address you saved. Then the request must carry the right Host and Origin (this PC's Meshnet
  address and port), a cookie with the phone's secret, and, for the API, the dashboard's token.
- **Pairing.** The phone gets a code of 8 digits from the PC, valid for 10 minutes and used up once.
  After 5 wrong tries the code is void. Until a phone pairs, the phone can only see the pairing page
  and send a code.
- **What is stored.** The PC keeps a hash of the phone's secret, the phone's address and the time it
  was paired. It does not keep the secret itself, and the code is kept in memory only.
- **Firewall.** AOS shows a firewall command and never runs it. The rule you run lets only the
  phone's address reach that port on that address.
- **Only with Meshnet on.** There is no HTTPS; Meshnet does the encrypting. If the phone opens the address,
  or keeps an AOS tab open, while Meshnet is off, a hostile network can answer in AOS's place. A page it
  serves that is still open when Meshnet comes back can use the pairing and control AOS. Close AOS tabs
  before you turn Meshnet off. If you think this happened, close the tab,
  press "Unpair" on the PC, and clear the browser's saved data for that address on the phone.
- **What it does not protect against.** Someone who holds the unlocked, paired phone can use AOS
  fully, because a paired phone has full control. Someone with your NordVPN account who can also get
  a pairing code, and use the phone address you saved, can pair their own device. Keep a screen lock on the phone, and use "Unpair" on the
  PC if the phone is lost.

## Jira tickets

Jira is optional. When it is set up, AOS only reads from it: every request is a GET, and nothing is
written back. Setup and what the planner gets are in [Jira tickets](configuration.md#jira-tickets).

- **Off by default.** With **Use Jira** off, AOS does no detection, makes no request, starts no session and
  shows no Jira card. The code checks the switch (`aos/trackers/__init__.py`, `trackers_for`; `aos/engine.py`,
  `_gather_tickets` and `jira_auth_card`), not only the page.
- **The MCP session has fences.** With the Atlassian MCP source, each ticket is read by one short Claude
  Code session (`aos/trackers/jira_mcp.py`) that gets only the named MCP server, in a config file of its
  own, and only the listed read tools. A tool name that could write is refused. It has no built-in tools
  (no shell, no file edits, no web), runs in a temporary folder outside the repository, and its reply must be
  one JSON object whose key matches the ticket asked for, or it is ignored.

- **The token goes only to your site.** It is sent in the `Authorization` header of a request to the
  https site you set, and to no other host. Redirects are refused, so the header is never sent again to
  another address (`aos/trackers/jira.py`, `_NoRedirect`).
- **The token stays hidden.** The dashboard gets only whether a token is set and where it came from. The
  token is not written to a ticket file or the plan prompt, and the log lines AOS writes for tickets do
  not contain it.
- **A new host clears the saved token.** If the site's host changes and the same save does not type a new
  token, AOS removes the saved one. Paste the token again (`aos/server.py`, `save_jira`).
- **Ticket text is data.** Anyone who can edit a ticket can write its text. AOS puts the text in a fence
  that the text cannot close, and marks it as data that never changes AOS's rules (`aos/trackers/__init__.py`,
  `fence_for`, `RULE_LINE`, `FILE_LINE`).
- **The planner never gets Jira access.** AOS fetches the tickets before the plan starts and gives the
  planner only the text it fetched.
- **Attachments are never downloaded.** A ticket file lists each attachment's name, size and type only.

## Guard hooks

Every session runs `aos/guard.py` as a hook, so it keeps to its role whichever CLI runs it:

- Claude Code: passed with `--settings` (PreToolUse, PreCompact and SessionStart).
- Antigravity: a plugin written to `<worktree>/.agents/plugins/aos-guard` (PreToolUse, and
  PreInvocation to restate the role once per turn). It is git-ignored and never committed.
- Ollama runs no tools; its file blocks pass the same protected-path check.
- ChatGPT (Codex) is the exception: no guard hook, only Codex's own sandbox (see [Providers](configuration.md#providers)).

AOS does not take for granted that Claude Code runs these hooks. Bare mode (which Anthropic says will become the
default for `claude -p`) and `disableAllHooks` run none. A session whose SessionStart hook has not run is stopped
when it uses a tool or has run for two minutes, and failed if it ends that way. No attempt is counted, nothing more
starts on that provider, and Needs you offers Try again or Keep waiting.

The guard refuses git commands that are the coordinator's job (commit, push, reset, checkout, stash,
rebase, merge, branch -D ...), writes outside the session's worktree, writes to protected paths
(`guard.protect`: `.git`, `.aos`, the project's Claude settings, hooks, skills and agents,
`.mcp.json`, `.agents/skills`, `.agents/hooks.json` and AOS's own guard plugin), and any change at all
by the orchestrator, reviewer, report or optimizer sessions. A change to a protected file that gets
through anyway (Codex, Ollama) never merges on a review's word: the item waits in Needs you until you
merge it anyway or send it back. Refusals are logged in
`.aos/logs/guard.log` and in the event list. After a session AOS also checks, for every
provider, that the worktree is still on its branch and still contains its starting commit.

When a work item names its files, the guard also refuses an implementer's file tool on any other file
in the worktree (the `.aos-scratch/` folder is always open), and tells it to report the file on a
`NEEDS_FILE:` line. Shell commands are not held to the list; the check after the session catches what
they changed.

Some abilities belong to a few task types only: AOS's Unity wrapper, the VGAC and browser helpers, adding,
updating or removing packages, and the web tools. The guard refuses them to a work session of any other type
and names the types that may, so the session reports what has to be run instead of looking for a way round. A
script that starts one of these from inside is not seen. A type with web access (`research`) may search and read
public pages only: private and local addresses, paths on other machines and commands that reach the network are
refused, and it changes no files. It may not read environment files (`.env`, `.env.*`) either, though
`.env.example` is open. A public address that leads to a private one is not seen, nor is a search through a
whole folder that happens to hold an environment file.

No session installs with pip or pipx, in any spelling; `uv pip`, which keeps to an environment of its own, is open
unless it is given `--system`. The text of a document that a command writes to a file
(`cat > notes.md <<'EOF'`) is not read as commands. See
[What each task type may do](how-it-works.md#what-each-task-type-may-do).

The guard is a role guardrail, not a sandbox. It keeps honest sessions, and sessions misled by what
they read, inside their role, but implementers run the project's code as you, so do not open a
repository or run work you would not trust on your own machine.

Git work a session may not do, the coordinator does for it. Before it commits a session's work it puts
back, as they are on the base branch, the files tools rewrite on their own (`guard.revert_generated`,
by default `.vscode/settings.json`, which Unity points at the lane's solution; while the Unity pack is
on also `**/*.slnx`, the solution file Unity names after its folder, which `"!**/*.slnx"` in that
setting turns off) unless the item claims them, and any file the agent names on a `RESTORE: <path>` line of its report. When a session stops to
ask for a restore anyway, the orchestrator's consult can answer `restore` with the files: AOS restores
and commits them in the item's worktree and sends the item on to review, without asking you.

Each session is given a short role card (`providers.ROLE_CARDS`); add project rules for a role in
`.aos/roles/<role>.md`. Claude Code refuses writes under `.claude/` in unattended sessions, so a plan that puts
such a file in an item is sent back once to be corrected. The project's own committed Claude hooks (`.claude/settings.json`) still
run in worktrees as well. Turn the guard off with `"guard": {"enabled": false}`.

## Running commands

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

The orchestrator's file reads also have a size limit (`guard.orchestrator_read_chars`), to keep its conversation
small. This is about cost, not safety: it may read any file in parts.

Claude Code sessions may also open AOS's `reports`, `records`, `evidence`, `answers` and `briefs` folders under
`.aos` with their file tools, for reading only, because a brief may name a file there. The rest of `.aos` (the
settings and the guard's files) gets no such rule. Antigravity sessions get none, so the planner copies the
findings an item needs into its description.

A session that needs a local service (ComfyUI, a model server) or GPU memory ends with
`NEEDS_SERVICE: <address>` or `NEEDS_GPU: <GB>`. The orchestrator or you grant it, for every attempt at
the item; the guard then lets calls to that service through although downloads are otherwise refused.
Calls to AOS's own dashboard are never allowed.

When every item of a task type needs the same thing (art-2d and audio on local ComfyUI, say), give the
type a standing grant in `.aos/config.json`, so its sessions start with it and never stop to ask:

```json
"task_types": {"art-2d": {"grants": {"gpu_gb": 10,
                                     "services": ["http://127.0.0.1:8188", "http://127.0.0.1:8189"]}}}
```

Asking costs a session that ends early, a consult on the orchestrator and a restart; in one project
these grants took 39 consults. Only addresses on this PC count, at most 96 GB and 5 services. A grant on
one item adds to its type's. `grants` is a trusted key: an untrusted config gets none, and adding one
asks you to trust the file again.
