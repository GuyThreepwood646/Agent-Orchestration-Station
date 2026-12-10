# <Project> orchestrator state

What is true now. No history, no rules, no reasoning. Under about 80 lines. Update in the same turn as every start, finish, merge or restart. Layout follows `references/state-and-log.md`.

## Orchestrator

- Session id: <id>. Started: <YYYY-MM-DD HH:MM>. Predecessor: <id or none>.
- Counters (as of last close-out): items closed <n>; working hours <h>.
- Current log file: <path>/log/LOG-<YYYY-MM>.md
- Plan usage at last close-out: <figures, if on a plan with limits>

## Main branch and running environments

- Main head: <commit>. CI: <green / red, link>.
- Running environments: <dev server, staging: what each serves, who owns its processes>.

## Sessions in flight

| Id | Name | Model | Branch / worktree | Owns (files, area) | Shared resource | Status | Next event |
|---|---|---|---|---|---|---|---|

## Queue

- <item id>: waits on <...>

## Waiting on the user

- <question or action> (since <date>)

## Checks and clean-ups owed

- <what>, because <why>, blocking <what>

## Cautions

- <live hazard>

## Notes from the predecessor

<At most ten lines, replaced at each handover.>
