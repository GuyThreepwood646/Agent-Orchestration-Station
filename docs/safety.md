# Safety

How AOS keeps agents inside their role, and what it does and does not protect against.

Back to the [README](../README.md).

## Trusting a repository's config

A repository whose `.aos\config.json` came with it (git tracks it, or it changed outside AOS) is not
trusted: AOS uses its own defaults for every setting that runs commands or loosens the guard, and starts
no work until you trust that file, or choose AOS's defaults, in Needs you. Your choice is kept in
`.aos-trust.json` next to AOS. A `state.db` that came with a clone is moved aside as `.from-clone`.

## Safety and controls

- The dashboard is served with a secret made at launch (dev mode keeps one in `.tmp\dev\token`, so
  an open page survives restarts). Every API call must carry it and come from the dashboard's own
  address and host name, so other web pages, including other local dev servers, cannot change
  settings or start batches.
- A repository's own `.aos\config.json` is used only once you trust it (see [Trusting a repository's config](#trusting-a-repositorys-config)). Until then AOS
  uses its own defaults for providers, commands, the guard, tools, skills, MCP servers and plan
  approval, and starts nothing. Trust is recorded as a hash in `.aos-trust.json`, so any outside edit
  to the file asks again.
- **Work without me** (top bar, or /away on the phone) lets the orchestrator decide for you; see
  [Working on its own](how-it-works.md#working-on-its-own).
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
- ChatGPT (Codex) is the exception: no guard hook, only Codex's own sandbox (see [Providers](configuration.md#providers)).

The guard refuses git commands that are the coordinator's job (commit, push, reset, checkout, stash,
rebase, merge, branch -D ...), writes outside the session's worktree, writes to protected paths
(`guard.protect`: `.git`, `.aos`, the project's Claude settings, hooks, skills and agents,
`.mcp.json`, `.agents/skills`, `.agents/hooks.json` and AOS's own guard plugin), and any change at all
by the orchestrator, reviewer, report or optimizer sessions. A change to a protected file that gets
through anyway (Codex, Ollama) never merges on a review's word: the item waits in Needs you until you
merge it anyway or send it back. Refusals are logged in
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

A session that needs a local service (ComfyUI, a model server) or GPU memory ends with
`NEEDS_SERVICE: <address>` or `NEEDS_GPU: <GB>`. The orchestrator or you grant it, for every attempt at
the item; the guard then lets calls to that service through although downloads are otherwise refused.
Calls to AOS's own dashboard are never allowed.
