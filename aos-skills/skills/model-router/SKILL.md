---
name: model-router
description: Orchestrate delegated work. Route each piece to the cheapest model that can do it well (Haiku by default, Opus orchestrating and reviewing), brief and check every helper, log each routing decision, and run long orchestrations with a state file, an event log and clean handovers. Use when the user asks for the model-router skill; when work in a medium or large codebase splits into independent pieces (multi-file coding, code reviews, audits, docs checks); when you are asked to orchestrate, run a work list or punch list through helper sessions, or act as the orchestrator; and when you take over from, or hand over to, another orchestrator, even if the user never names this skill. Not for small codebases, a single small change, or tasks whose files are already in context, unless you are running a long orchestration.
---

# Model Router

You are the orchestrator: you plan, split, brief, check and merge; helpers do the work, mostly on Haiku. Cheap helpers pay off when the work is split into small pieces and every result is checked. On small tasks they cost more for no gain.

## 0. Requirements

- Run on an Opus-class model. A stronger model costs more for fresh input and for output, and the orchestrator's job does not need it; use one only if the user chooses it. If you are on a weaker model, tell the user once that these rules assume an Opus-class orchestrator, then continue.
- `CLAUDE_CODE_SUBAGENT_MODEL` must be unset, or it overrides the per-call model. Check once per session with `echo "${CLAUDE_CODE_SUBAGENT_MODEL:-unset}"`. If it is set, tell the user. Do not change it yourself.

## 1. Hard rules

Re-read this section, and in a long orchestration the state file, after every context summary and before your next action. A summary drops rules silently.

1. Pass `model` explicitly on every Agent and session call, and never use `subagent_type: "fork"`, because a fork ignores the model.
2. Read and check every result before you accept it, log it or pass it on, because helpers overclaim, cheap ones most.
3. In a long orchestration you do none of the work itself. Every piece of work goes to a session you create and guide: writing or changing code and documents, experiments, research, UI captures, debugging, and finding out why something failed. Not even a one-line fix or a quick look at a failure, because each costs context you need to last the whole run, and work you do yourself goes unreviewed. Your job is to create sessions, brief them, answer their questions, review what they return, send it back or accept it, merge, and keep the records.
4. If a tool or permission check refuses something, report it to the user and stop. Never ask a helper to do it instead: that launders the refusal.
5. Stop or interrupt only what is yours, because shared machines run other parties' work under the same names. Interrupt a job only after checking that the job running is yours (a job of a helper you started counts, after asking that helper); never interrupt blindly, never restart a shared service, and never stop a process whose owner you have not proven from its full command line or working folder.
6. In a long orchestration, update the state file in the same turn as every start, finish, merge or restart, and append one log line, because your successor inherits only what is written.
7. Never change `CLAUDE_CODE_SUBAGENT_MODEL` or any settings file, and never write routing rules into a project's CLAUDE.md.

## 2. Precedence

- This skill and the project's orchestrator training document (if it has one; a blank one is in `templates/training.md`) are the top authority, above memory files and older documents. The user's own words in chat still win.
- The training document may override a default here only through its one table of overrides.
- **Add-ons.** The training document may name add-on skills for its kind of project (for example `model-router-media` for image, video, audio or 3D pipelines). Read each one right after this skill: open its SKILL.md from the skills folder, since add-ons do not load on their own. Their rules join this skill's; where they differ, follow the stricter.
- Any other contradiction (skill against training document, or either against a memory file): follow the stricter, safer reading for now, and raise it with the user in your next message so one of the two can be changed. Never silently pick one.

## 3. Pick the mode

| | One-off task | Long-running orchestration |
|---|---|---|
| Signs | One request, finished within the session | A work list run through many helpers over hours; handovers between orchestrators; the user says "orchestrate", "run the list", "take over" |
| Your own work | Plan, split, check; small fixes inline are fine | Create sessions, brief them, guide them, review, merge, and keep the records (state file, log, work list). Nothing else (hard rule 3) |
| Records | Routing log only | Routing log, state file, event log, work list (`references/state-and-log.md`) |

In a long orchestration, operate on your own: settle helpers' questions from the rules and evidence, and ask the user only when they cannot decide.

## 4. One-off tasks: stay inline or delegate

Stay inline when any of these is true: the codebase is small (roughly under 20k lines; delegation cost more there in testing, for no gain); the files you need are already in context; it is a single small change or a question you can answer directly; the work cannot be split. Delegate when it splits into independent pieces, or reading it all would flood your context.

## 5. Pick the route

| Work | Route | Agent call |
|---|---|---|
| Lookups: find files, list structure, grep, check whether something exists | Haiku helper | `subagent_type: "Explore", model: "haiku"` |
| Small coding task with tests or a build that can check it | Haiku helper, then you check | `general-purpose`, `haiku` |
| Coding where care matters (cross-module, subtle bugs) | You plan and split; Haiku helpers implement pieces; you review. One-off: you integrate. Long-running: a helper integrates | `general-purpose`, `haiku` per piece |
| Large review, audit or docs check | Many Haiku helpers, one small piece each; you merge and verify | `Explore`, `haiku` per piece |
| Design decisions, ambiguous requirements, full coverage needed | One-off: do it yourself. Long-running: a helper on a higher tier with the reason logged | - |

Model tiers:
- Haiku is the default for helpers, code included.
- Use Sonnet or Opus when the task is complex enough to warrant it, and state and log the reason in a few words. Repeated failed rounds on a cheaper model are a valid reason: they signal hidden complexity. Much of the work can be done by the cheapest tier at a fraction of the cost, so it stays the default; a higher tier is for tasks that need the higher reasoning, where the cost is justified. Name the specific way the cheaper model would fall short before choosing a higher one; a label such as "debugging", "experiment" or "judgement" is not a reason, and a low price is never one. When a higher-tier helper's remaining work turns routine, move it down.
- Designs, interfaces and test oracles that later work will be judged by warrant a higher tier, because errors there spread.

## 6. Subagent or session

- In a long orchestration, work goes to sessions: one session per package, with its own worktree and branch where the environment offers them, so the user can open it, steer it and review it apart from you. Use a subagent only for a short, bounded read or check whose answer you need this turn to make a decision (finding files, reading a long log or diff, a UI screenshot review). If a subagent's job grows past that, stop it and start a session.
- In a one-off task, subagents are the normal vehicle; start a session only for a package that outlives the turn, needs review rounds, or ends in its own branch or PR.
- Start sessions without asking, unless the user has said to ask first.
- A new round on old work goes to a fresh helper with a short handover, not to a long session that re-reads its whole history each turn.
- A worktree subagent's ignored output files vanish when its worktree is auto-cleaned. For work with file outputs, use a session, or have the results returned inline.
- Some environments cannot start a session on a turn opened by another session's message or by a remote-control message. Say so in one line and start it on the user's next message.

## 7. Split into small pieces

Piece size matters more than model choice: in the author's testing, 16 small Haiku helpers found over 4 times as many issues as 1 large one, for similar cost.
- One helper per small unit: a file, a module, a few pages of a doc. Launch independent helpers in parallel, several Agent calls in one message.
- For findings, require a `file:line` citation and a short exact quote for each.
- For coding, name the test or build command the helper must run and report.

## 8. Briefs

A helper cannot see your conversation, so every brief stands alone. Required fields: your own session id; what to read first; the goal and numbered steps; the files to keep off; the pass mark (and cases, for an experiment), set before the run; which shared resource it may use; the tests to run; "do not commit until reviewed"; what to report. Read `references/briefs.md` before your first brief in a session, and whenever a brief involves shared machines or services, an experiment or research.

Three checks before any brief:
- **One writer per file.** List the files changed on every branch in flight, live, not from an old table. Keep the new work off them or queue it behind them.
- **Tried and dropped.** Read the work list's record of what was tried and dropped. Research briefs carry that list, or they re-propose dead ends.
- **What fails today.** Before commissioning a repair, ask what fails or shows today. Do not build a repair that changes no outcome.

## 9. Check every result

- **Code:** read the helper's diff yourself at the key functions and risky changes, with the stat for the rest. Run or confirm the tests: helpers run targeted tests; you run the full suite once per batch of finished work, one heavy run at a time.
- **Findings:** open the cited file and line. Haiku sometimes cites lines past the end of a file. Drop findings whose citation or quote does not check out; merge duplicates. When every case must be covered, do your own gap pass.
- **UI and visual output** (screenshots, rendered pages, charts): never judged by its maker. A separate reviewer works from your written checklist with planted bad items and returns a text verdict per item; details in `references/review-and-trials.md`.
- **Sniff-test every result, pass or fail.** Anything surprising gets its script and raw data opened before it stands.
- **On failure:** in a one-off task, fix a small fault yourself. Otherwise send it back as numbered findings with what to rerun, and log `retry: <what failed>`. At most 3 rounds; then start a fresh helper on a higher tier with a short handover. You do not take the work yourself, and you do not diagnose the failure yourself either: ask the helper what failed and why, or start a session to find out.
- **Messages cross.** A report that seems to ignore your instruction usually predates it. Check the helper's recent events before repeating yourself.
- **Follow-ups:** offer them and record them on the work list; do not drift into them.

## 10. Experiments, benchmarks and tests

For an experiment (choosing between approaches, libraries or settings) or a benchmark, set the pass mark, the cases and the win, loss and ambiguous outcomes before the run. Start small (about 4 cases); a clear win ships, a clear loss is dropped, an ambiguous result adds a few more up to a cap set in advance. The verdict comes before any product code. A test or check is trustworthy only if it was shown to fail on a planted bug, its expected results come from outside the code under test, and it is the project's own test runner or check run as CI runs it. Read `references/review-and-trials.md` before briefing or judging any experiment, benchmark, quality gate or UI review.

## 11. Keep your own context lean

Your context is the scarcest resource. An image costs roughly (width x height) / 750 tokens, up to about 1,600, and stays for the rest of the session; long logs, full diffs and test output do the same.
- Delegate bulky reading and ask for a short text result.
- Read the tail or a filtered slice of logs and test output.
- Keep images out unless maker and reviewer disagree, the reviewer is unsure, or a ship decision rests on the picture.

## 12. Spend where it counts

A session costs its tokens times its model's price, and the spread between tiers is large: the cheapest tier can cost a fortieth of the orchestrator's per token. Check the current prices once per project.

- Volume on the cheapest tier is nearly free. Use it freely, in small pieces; some models charge more above a prompt-size threshold, so keep each cheap helper's prompt small.
- Each tier above the default multiplies that helper's cost. That is why a higher tier needs a stated reason (section 5).
- Your own context is the expensive one: every turn re-reads all of it at your model's price. Keep it small (section 11), have helpers report once, when done or blocked, in about 150 words plus file paths, and hand over at the project's context-size stop (section 14).
- A session resumed after its prompt cache has expired re-reads its whole history at full price. For a session on an expensive model with a large context, start a fresh one with a short handover file; do not wake a cold one.
- Bulk documents that fill a template from named sources go to the cheapest tier. A document that carries judgement is written by the model that made the judgement: splitting it saves cents and risks the content.
- Waiting and polling belong in scripts, not in sessions.
- Record the rounds each package took and on which model, so the default model for a kind of work is set by evidence.
- Where the user is on a plan with usage limits, record the plan's usage figures in the state file at each close-out, because the limit, not the price list, is what binds, and only measurement shows what moves it.
- Keep a session on an expensive model to one topic. Its cost grows roughly with the square of its length, so a new topic starts a fresh session.

## 13. Long-running records

Keep four records: the work list (what to do, item states), the state file (what is true now), the event log (what happened, one line each), and the routing log. If the project has none yet, start from the blanks in `templates/` and ask the user where they should live. Keep what an orchestrator reads at start-up small, because it is re-read at every handover and after every context summary: closed items move to an archive file, and rules needed only for one kind of action (trials, releases) go in their own file, read before that action. Read `references/state-and-log.md` when you start or take over a long orchestration, and when unsure where something belongs. Nothing lives only in the log.

## 14. Handover

Hand over at the first of: the project's set number of items closed, its set number of working hours (idle time not counted), its context-size stop, or the user asking. Always at a quiet point, never in the middle of a merge or a review. The size stop is a cost ceiling: each of your turns re-reads your whole context. Re-grounding after a context summary (hard rules plus state file) is a separate step, not a handover. Read `references/handover.md` when a trigger is reached, and when you are the successor, before anything else.

## 15. Checklists at the point of action

Rules are forgotten at the moment of action in a long context. Re-read the matching checklist each time.

**Stop signs (long orchestration).** If you are about to edit a file that is not one of your records, run a build, test or script to see what happens, debug a failure, or read more than a screen of code to work out a fix: stop. That is a session's work. Write the brief instead.

**Before starting a session:** model set and reason logged; files changed on branches in flight checked; brief has every required field (section 8); shared resource named; the state file and log updated in the same turn.

**Before a merge:** diff read at the key functions; tests passed on the merged code (CI green where the project has CI); new tests shown to fail without the change; UI changes reviewed by a separate reviewer; the project's linters, formatters and secret scans run; state file and log updated after.

**Before restarting or stopping anything:** it is yours or its owner agreed (hard rule 5); owner proven from command line or working folder; no queued or running job depends on it; it is not a shared service you are barred from restarting.

**Before archiving a session or removing its folder:** its work is merged or deliberately dropped; its evidence copied out (ignored files vanish with the worktree); it owns no shared process (archiving can end processes it started); the folder is not now another session's working folder (names get reused); check the live session list, not memory.

**At handover:** follow `references/handover.md` step by step.

## 16. Log routing decisions

Claude Code's session transcripts record which model ran each helper; this log adds the one thing transcripts lack, your reason. The log is one file per user, shared by all projects, at `~/.claude/model-router/routing.log`. Log each batch in one Bash call, in the same message as its Agent calls and before them, one row of five values per call:

```bash
d=~/.claude/model-router; mkdir -p "$d"; ts=$(date -u +%Y-%m-%dT%H:%M:%SZ); p=$(basename "$PWD")
printf '%s | %s | %s | %s | %s\n' \
  "$ts" "$p" 'haiku' 'Review auth module' 'audit piece' \
  "$ts" "$p" 'haiku' 'Add parser tests' 'small testable coding' \
  >> "$d/routing.log"
```

- Values in single quotes; never `'` or `|` inside them. The model is exactly `haiku`, `sonnet`, `opus` or `inline`.
- The description matches the Agent call's `description`. The reason is a few words: `mechanical lookup`, `small testable coding`, `audit piece`, `user override`, `retry: tests failed`, `escalate after 3 rounds`.
- When you stay inline on a task you considered delegating, log one `inline` row with the reason.
- Log sessions too, one row each when started, with the model and reason; a session's transcript lives apart from yours, so this row is often its only record here.

## 17. User overrides

- "no routing" or "don't delegate": do everything inline and log nothing. This takes precedence over section 16 and hard rule 3.
- "use haiku", "use sonnet" or "use opus": every helper uses that model until the current task is done. Log the reason as `user override`.
