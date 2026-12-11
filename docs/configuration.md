# Configuration

Repositories, providers and models, skills, and how AOS shares out the machine. Everything here is in Settings; the same keys are in `<repo>\.aos\config.json`.

Back to the [README](../README.md).

## Repositories and where AOS keeps things

Open repositories from the dashboard: type a path or use Browse (a folder picker opens on your
desktop). Several can be open at once; switch between them with the selector at the top. Open
repositories are remembered and reopened next time (`.aos-app.json`). `.\run.ps1 C:\path\to\repo`
opens that one at start, and `-Port` changes the dashboard's port (default 8877). Each start installs
anything new in `requirements.txt`.

All open repositories share one hardware budget: CPU cores, RAM, VRAM and `max_sessions` count
sessions from every open repo. A repo must have at least one commit; its base branch defaults to
the branch it is on when first opened. A repo with running sessions, a batch or a plan in progress
cannot be closed. Everything the app stores for a repo is in `<repo>\.aos\`
(config, SQLite state, logs), which it adds to the repo's local git exclude list. Worktrees go next
to the repo, in `<repo>.worktrees\`.

## Providers

Set in Settings. Command templates take `{model}`, `{brief_file}` and `{conv}`; `effort_args` take
`{effort}` and `max_turns_args` take `{turns}`.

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
(`codex debug models --bundled`), without the ones it marks hidden. Tested with codex-cli 0.175: implementer,
reviewer and orchestrator all ran on it, and the work merged through a tested batch. Codex runs in its own workspace-write
sandbox, which keeps edits inside the worktree, but AOS's guard is not attached to it (Codex asks you
to trust hooks in its own interface first), so the guard's per-command checks ([Safety](safety.md)) do not apply.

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
still runs in batches. See [Running commands](safety.md#running-commands).

Within a chapter, the orchestrator's plans, consults and chat are one conversation (Claude `--resume`,
agy `--conversation`; Codex starts fresh each run). See [Orchestrators, chapters and records](how-it-works.md#orchestrators-chapters-and-records).

## Skills per task type

Each task type can name skills (Settings, Skills column; comma separated, with your installed skills
offered as you type). AOS finds skills in `~/.claude/skills`, its bundled `aos-skills`, and the
project's `.claude/skills` and `.agents/skills`. Every session of that type is told to use them, in the
way its CLI can: Claude Code gets them in its brief (below); Antigravity and Codex get a copy in the
worktree (git-ignored) and read it; Ollama gets the skill's text in its brief. The first time a repo opens, the types get the
suggested skills you have installed (for example `senior-fullstack-engineer` for feature, bugfix and
tests, `unity-engineer` for unity-scene and build-config, `narrative-designer` for copy); after that
the column is yours.

### What each session gets

Claude Code sessions start lean (`lean_sessions`, on by default), so each one carries only what its
work needs:

1. Tools: work sessions get Bash, PowerShell, Read, Edit, Write, Grep and Glob; the orchestrator,
   reviewers, reports and the optimizer get the same without Edit and Write. A task type's `tools`
   replaces the list for its work sessions.
2. MCP servers: none, unless the task type names them in `mcp_servers`. Your other servers and
   claude.ai connectors (mail, drive and the like) are never passed on.
3. Skills: only the task type's own, written into the brief. The rest of your installed skills and
   slash commands are switched off. The orchestrator gets the model-router rules the same way.
4. Settings: the project's Claude Code settings and CLAUDE.md load, but your own user settings do
   not, so your personal plugins, hooks and `~/.claude/CLAUDE.md` stay out of AOS sessions. Set
   `session_setting_sources` in config.json to `"user,project,local"` to include them.

Antigravity, ChatGPT (Codex) and Ollama sessions have no such switches; they get the task type's skills as described
above.

## Bundled skills

`aos-skills/` is a Claude Code plugin with the skills AOS uses out of the box:

| Skill | Used for |
|---|---|
| model-router | The orchestrator's planning, routing, briefing and review rules |
| model-router-media | Add-on rules for image, video, audio and 3D pipelines, read when the training document names it |
| model-optimizer | The optimizer agent (Reports, "Draw inferences and suggest optimizations") |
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

Claude Code sessions get each skill's text in their brief (with `lean_sessions` off, they get the
plugin with `--plugin-dir` and load skills as `aos-skills:<name>`); Antigravity and ChatGPT (Codex)
sessions get copies in their worktree; text-mode sessions get the text in the brief. A
project's own skill of the same name (`.claude/skills` or `.agents/skills`) wins over a bundled one,
and a bundled one wins over a personal skill in `~/.claude/skills`. To use the skills in your own
Claude Code sessions too, run `claude --plugin-dir <this folder>/aos-skills`, or copy the folders
under `aos-skills/skills` into `~/.claude/skills`.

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
