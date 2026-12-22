# Contributing

Running AOS from source, and the terms for contributions.

Back to the [README](../README.md).

## Dev mode

`.\run.ps1 -Dev` (or `python -m aos --dev`) restarts AOS when a Python file under `aos/` changes. A change
runs only after it compiles and AOS imports; otherwise the dashboard shows the error and the old
AOS keeps running. Agent sessions keep running across the restart, and the page reconnects by itself.
Ctrl+C stops AOS and the sessions it runs, as without dev mode.

## Prompt size

Every text pasted into a prompt has a character limit and names the file that holds the rest. Prefer a path the agent reads over pasted text.

Text the orchestrator writes (item descriptions, records, rule proposals) has limits that AOS enforces: a description is cut at 4,000 characters, a records edit that leaves a file over 1.5 times its budget is refused, and a rule proposal over twice the rules budget is refused. Do not add a new kind of orchestrator-written text without a limit.

When you change built-in guidance so that projects' own rules may be out of date, raise `task_types_version` (task types) or `GUIDANCE_VERSION` in `aos/rulekeep.py` (anything else): each project is then offered a rules review once.

After you change what a prompt sends, check its size in its `.prompt.md` file.

## Licence of contributions

By contributing you agree that your work is released under the project's licence, the GNU General
Public License version 3 or later.
