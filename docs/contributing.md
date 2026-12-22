# Contributing

Running AOS from source, its tests, and the terms for contributions.

Back to the [README](../README.md).

## Dev mode

`.\run.ps1 -Dev` (or `python -m aos --dev`) restarts AOS when a Python file under `aos/` changes. A change
runs only after it compiles and AOS imports; otherwise the dashboard shows the error and the old
AOS keeps running. Agent sessions keep running across the restart, and the page reconnects by itself.
Ctrl+C stops AOS and the sessions it runs, as without dev mode.

## Tests

The one command for the whole suite, from the checkout folder:

```powershell
python tests\run_all.py
```

It runs every `tests\test_*.py` as its own process, longest first, and reruns any failure alone. It exits
non-zero only when a test fails alone. To run some tests only, name them: `python tests\run_all.py test_guard test_flow`.
Use the project's Python (`.venv\Scripts\python`) if `python` on your PATH does not have AOS's requirements installed.
Do not use `pytest`: the test files are scripts, and `pytest tests` refuses to run them.

To run one test alone, by hand:

```powershell
.venv\Scripts\python tests\test_flow.py
```

Each test by hand gets its own settings and trust files under `.tmp\isolated`, so two can run at once.

What each test file checks:

`tests\test_flow.py` uses a fake agent: checks file locks, parallel sessions, worktrees, batch splitting and follow-ups.
`tests\test_app.py` checks that two open repos share one session and hardware budget.
`tests\test_review.py` checks review, send-backs, the tier ladder, targeted checks and the routing log.
`tests\test_tools.py` runs real headless Blender checks, a stand-in Unity (one at a time, reserved) and report items.
`tests\test_optimize.py` checks the optimization analyst: its settings, the data it reads, and applying its suggestions.
`tests\test_look.py` checks the look command (with a stand-in vision model) and the scratch folder and evidence.
`tests\test_shots.py` checks the pictures shown on the dashboard: which log step each belongs to, reused names, finding them by id, and that earlier versions stay out of briefs.
`tests\test_screens.py` checks Current look: what play checks add and leave out, history and hiding, and the pages pictured after a batch lands (with a stand-in for the browser).
`tests\test_units.py` checks path claims, the check allowlist, file blocks, parsing and the API guard.
`tests\test_signin.py` checks each CLI's signed-out message, the early stop, the hold and the carry-on after signing in.
`tests\test_batch_trigger.py` checks when the automatic batch starts and that a Unity `.meta` file goes with its asset's claim.
`tests\test_reply_resend.py` checks that an unreadable orchestrator reply is mended or asked for again in the same conversation, and the message when it stays unreadable.
`tests\test_fixes.py` checks plan dependencies, pause, edit, follow-up dependencies, dirty checkouts and cleanup.
`tests\test_restore.py` checks the coordinator's restores: generated files, `RESTORE:` lines and the orchestrator's `restore`.
`tests\test_vgac.py` checks that an item waits for a vgac item's files to be committed (including files the Editor writes later), the one-click and Telegram commit and its refusals, and the fallback after a restart.
`tests\test_vgac_wait.py` checks the `VGAC_WAIT` hand-off, waiting without a session, the build cap, resuming on a stop and when all finish, and waiting while VGAC does not answer.
`tests\test_vgac_project.py` checks one VGAC project per game, sorted landing folders, relinking, claiming, the automatic check-in and the wire-and-test item.
`tests\test_dependency_gating.py` checks inferred dependencies (shared files, titles, VGAC output), waiting across retries, split chaining and cancelled dependencies.
`tests\test_game_quality.py` checks the game checks: the play-check task types and their skills, the Unity lane they share, the design brief in plans, the wave gate (the checks it adds, the verdict lines, the stop on a broken loop), the orphan scan, the move to task types version 16, findings staying open until an item names them, long reports keeping their findings, and the notice for a checkout left on another branch.

`tests\test_goal_runs.py` checks goal runs: the next wave planned by itself inside the goal, the epic following the run, the stop rules, stop, carry on and dismiss, a done that still lists what is left, planning the next work when the queue sits empty, and planning the next wave beside one that leaves slots idle.
`tests\test_chapters.py` checks records, the knowledge fold-in, rule proposals, close-out and read-back, and the chapter triggers.
`tests\test_rulekeep.py` checks rule proposals' sizes, trim and approve, the rules review and the phone's replies to both.
`tests\test_prompt_tokens.py` checks brief sizes: the repo overview, the review diff cap, the turn cap, shared brief prefixes, lean sessions, the chapter conversation and the chat reply shown as it is written.
`tests\test_start_hardening.py` checks that a restart waits for each prompt, a lost prompt is retried without a round, and a failed start cleans up after itself.
`tests\test_waits_on_you.py` checks that an item out of attempts and a failed review reach Needs you, and that Work without me asks once.
`tests\test_resume_retry.py` and `tests\test_resumed_cost.py` check same-tier retries resuming the conversation, and the cost of resumed runs.
`tests\test_unattended.py` checks finishing an item a restart left running, chat suggestions carried out without a click, merges that free files, and the plan contract warning.
`tests\test_away.py` checks Work without me; `tests\test_repeat_questions.py` that answered questions do not come back.
`tests\test_untracked.py` checks untracked files in a batch's way; `tests\test_guard.py` the guard's shell decisions.
`tests\test_trust.py` checks the repo-config trust gate, MCP precedence, protected paths and clickjacking headers.
`tests\test_planner_modules.py` checks that plan briefs carry only the task types in use; `tests\test_project_docs.py` which sessions get which project documents, and the UI guide offer; `tests\test_telegram.py` the phone bridge against a fake Bot API.
`tests\test_jira.py`, `tests\test_jira_plan.py` and `tests\test_jira_ui.py` check Jira tickets: finding and fetching them, the ticket files and plan block, the 401 and 403 card, the settings routes and the token. All three run against a fake Jira server (`tests\fake_jira.py`), never a real site.
`tests\test_supervisor.py`, `tests\test_hot_reload_server.py` and `tests\test_reload_adopt.py` check dev mode and adopting running sessions.
`tests\test_engine_runtime.py`, `tests\test_runtime_caches.py`, `tests\test_config_rev.py` and `tests\test_migrate.py` check runtime caches, stale Settings saves and the old-name migration.
`tests\test_packs.py` checks detection per kind of repository, the migration that keeps an existing project's task types, plan types and skill suggestions per pack, and the Needs you card.
`tests\test_requirements.py` checks found and missing for each kind of requirement, where programs live, the Install button (with a fake runner, so nothing is installed), and the Needs you and Telegram notices.
`tests\test_worktree_setup.py` checks copied git-ignored files, the AOS-run install and its shared cache, ports and the per-worktree environment, a failed install as an infrastructure failure, and the `setup_command` migration.
`tests\test_browse.py` checks browse.py's addresses, refusals, steps, guard entry and log; it needs no Playwright and no browser.
`tests\live_browse.py` runs browse.py against a real headless browser and a small local page. It needs Playwright installed in `.venv` and a browsers folder: set `PLAYWRIGHT_BROWSERS_PATH` to the folder you chose in Settings. Without them it skips with a message.
`tests\test_dev_server.py` checks the dev server: started for the task types in `for_types` and not others, its address waited for, the whole process tree stopped when the session ends, fails, is cancelled or AOS stops, a server that never answers as an infrastructure failure, `for_batch`, the dashboard port refused, and the browser section of the brief (web pack only), using a fake dev server and a fake agent.
`tests\test_remote_tests.py` checks batch tests on a test machine: the pushed commit checked out there, ignored files kept and untracked ones removed, the exit code, its own test and setup commands, a time-out, and falling back to this PC when the machine does not answer or its setup fails, using a fake ssh that treats a folder as the other machine.
`tests\test_web_task_types.py` checks the `e2e`, `migration` and `dependency` types: plan types per pack, one migration at a time, the lockfiles and manifests a dependency item claims, its allowed commands (and that the deny list still wins), the old-config migration and the web planning note. No agents run.
`tests\test_support_link.py` checks the Support AOS link in the top bar (a plain link, nothing loaded from Ko-fi) and that the README line matches it exactly.
`tests\test_planner.py` checks the New project stage runner with a stand-in CLI (`fake_planner.py`): turns, resume, a lost conversation, a usage limit, Stop, a restart in the middle, approval into one commit, what the guard allows a planner, that nothing of planning reaches another session, and that `aos-planning\refs` matches its manifest (`python tools\planning_bundle.py --check`).
`tests\live_planner.py` runs one real Quick plan from an idea to an approved commit (costs one to three dollars).
`tests\live_guard.py` runs one cheap real Claude and one Antigravity session to prove the guard hooks fire.
`tests\live_orchestrator_reports.py` asks a real orchestrator (Antigravity by default) to plan from a saved audit report.
`tests\live_unity_shards.py` runs a split Unity test run for real (needs a small Unity project with EditMode tests in `.tmp\unity-shard`).
`tests\live_unity.py` runs real headless Unity in a batch (needs a small committed Unity project in `.tmp\unity-real`).
`tests\live_check.py` runs real Claude and Antigravity sessions on a throwaway repo (costs a few cents).
`tests\live_ollama.py` runs two real Ollama text-mode items and a batch; `tests\live_question.py` a real question and answer resuming the same conversation.

A test that needs a third-party application (Blender, Unity, node, Ollama, a Playwright browser, the `claude` or `agy` CLI) skips that check when the application is missing: it prints `SKIP: <tool> not found` and the file still passes. Use `tests\tool_skip.py` (`have`) for this; stubs and fakes always run.

## Prompt size

Every text pasted into a prompt has a character limit and names the file that holds the rest. Prefer a path the agent reads over pasted text.

Text the orchestrator writes (item descriptions, records, rule proposals) has limits that AOS enforces: a description is cut at 4,000 characters, a records edit that leaves a file over 1.5 times its budget is refused, and a rule proposal over twice the rules budget is refused. Do not add a new kind of orchestrator-written text without a limit.

When you change built-in guidance so that projects' own rules may be out of date, raise `task_types_version` (task types) or `GUIDANCE_VERSION` in `aos/rulekeep.py` (anything else): each project is then offered a rules review once.

After you change what a prompt sends, check its size in its `.prompt.md` file.

## Licence of contributions

By contributing you agree that your work is released under the project's licence, the GNU General
Public License version 3 or later.
