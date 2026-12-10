# Briefs

Read this before your first brief in a session, and whenever a brief involves shared machines or services, an experiment or research. The project's training document adds a background block that goes into every brief; paste it, do not paraphrase it.

## Required fields

Every brief stands alone, because the helper cannot see your conversation. Write each field; an empty field is a decision you left to a cheap model.

1. **Your own session id**, read from the session tools (not a transcript name), so reports and questions come to you and survive a handover.
2. **What to read first:** the work-list item and its detail document, the architecture notes for the area, the named files. Ask the helper to re-check line numbers, because they drift.
3. **Goal and numbered steps.** One paragraph of goal, then steps small enough to check.
4. **Files to keep off:** the files changed on every other branch in flight (see "One writer per file"), and neighbouring features that are out of scope.
5. **Pass mark, set before the run:** what done looks like (tests green, behaviour shown, metric reached); for an experiment, also the cases and the win, loss and ambiguous outcomes (`review-and-trials.md`). A mark written after the results is not a mark.
6. **Shared resource:** which one it may use (a port, a dev server, a test database, a CI runner, a GPU, an external API quota) and which are off limits.
7. **Tests to run:** the targeted tests for what it changes, named exactly, and never the full suite, which the orchestrator runs once per batch.
8. **"Do not commit until the orchestrator has reviewed the diff."** Then commit locally; the orchestrator pushes and merges.
9. **What to report:** the branch head, results, evidence paths, every metric, fixture and setting its scripts actually used (including any the brief did not name), what was not verified, and how to run or try the change.

For a brief that adds tests, gates or benchmarks, also name the inherited checks and defaults the work rests on, each with whether it is trusted, and require the planted-bug check (`review-and-trials.md`, rules 1 and 7). For a UI brief, also name the screen sizes, states and design rules to capture against.

## One writer per file

Two helpers never write the same file at the same time, because one of them builds on code that is about to change under it. Check live before every start:

```bash
git diff --name-only <main>...<branch>    # for each branch in flight
```

Keep the new work off those files, or queue it behind them. After every merge, for each running branch intersect `git diff --name-only $(git merge-base <main> <branch>) <main>` with the branch's own changed files, and tell any helper with a shared file to merge the main branch now and rerun its targeted tests.

## Shared machines and long-running helpers

Add these when helpers run for a long time or share hardware and services. Adapt the names to the project.

- **Limits:** the memory floor, the thread limit, and "one heavy process at a time", because parallel heavy runs starve the machine and the user.
- **Shared job queues and runners** (CI runners, build farms, batch or GPU queues): one runner per shared queue, after checking none is already running. Give each job a time limit. When it is exceeded, first look for passive signs that the job is still working (a progress counter, log output still being written, the runner still busy on that job). If it is progressing, do not interrupt: allow one more time limit and report it. With no sign of progress, check that the job running is the helper's own, interrupt it once (or remove it from the queue if it is still pending), record the item as stuck, skip it and report. Never interrupt when the running job is not its own, because a queue-wide interrupt stops another party's work.
- **Shared services:** never restart one, and never stop a process the helper did not start. Ask the orchestrator instead.
- **Scratch servers and test instances:** their own configuration, database and data, on free ports, matching the main environment's versions and settings with any difference listed. Never point them at production data or services. The helper stops them when done.
- **Files:** where scratch, temp and caches go; nothing outside the project unless the user allows it.
- **Evidence:** ignored files vanish with a worktree; the helper keeps evidence where the orchestrator will copy it from, and says where in its report.

## Research briefs

- Carry the work list's tried-and-dropped list, because a research brief written before reading it re-proposes dead ends.
- Name the sources the tools can and cannot read, so the helper does not spend its budget on refused sites.
- Require a cited source for every licence or cost claim.

## Questions and turn endings

Helpers send questions to the orchestrator by message, not to the user. Say so in the brief, along with any project rule on how a helper ends its turns.

## Skeleton

```text
Orchestrator: <your session id>. Send reports and questions to it by message.
Item: <id>, <title>. Model: <model>, because <reason>.
Read first: <item detail doc>, <architecture rows>, <files>. Re-check line numbers.
Goal: <one paragraph>
Steps: 1. ... 2. ... 3. ...
Keep off: <files on branches in flight>, <out-of-scope features>
Pass mark (set now): <what done looks like>. Experiment only: cases <...>; win / loss / ambiguous: <...>
Inherited checks: <test or metric: trusted or not; prove it or hold it equal>
Shared resource: <may use> ; off limits: <...>
Tests: <targeted tests>. Not the full suite.
Do not commit until the orchestrator has reviewed the diff; then commit locally, never push.
Report: branch head, test results, evidence paths, every metric and setting used, not verified, how to run the change.
Background: <the project's block, pasted>
```
