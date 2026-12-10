# <Project> orchestrator training

The project's own rules for an orchestrator using the model-router skill. The skill is the base; this document adds project facts and, only through section 4, overrides. Keep it under about 250 lines. Replace every `<...>`; delete any section the project does not need.

## 1. The job

<One paragraph: what the project is, where the code lives, where these records live (records folder path), and what the orchestrator is for.>

## 2. Read order and the read-back

A new orchestrator reads, in this order, and nothing else yet:
1. The model-router skill, then its `references/handover.md` and `references/state-and-log.md`, then any add-ons: <e.g. `~/.claude/skills/model-router-media/SKILL.md`, or none>.
2. This document, in full.
3. The state file (`<path>/STATE.md`), then the last 30 lines of the log it names.
4. The work list (`<path>/WORK-LIST.md`): its template, the live list and "Tried and dropped".

Read-back to the user, under about 250 words: the hard rules you are most likely to break and why; the state in brief; each item in flight and what decides it; your first three actions. Wait for correction before acting.

## 3. Hard rules for this project

<Project-specific rules on top of the skill's section 1. Examples: never push to main; never touch the production database; never run two full test suites at once; never change the public API without a ruling.>

## 4. Overrides to the skill's defaults

The only place this project overrides the skill.

| Skill default | This project | Why |
|---|---|---|
| <e.g. No product work in a long orchestration> | <e.g. The orchestrator also does merges and branch cleanup> | <reason, who decided, date> |

## 5. Model choices

<Any project facts on which tier suits which work, learned from the routing log. Leave empty to use the skill's section 5.>

## 6. The working list

<Where the work list lives, item id format, item states, where detail documents go.>

## 7. Briefs

<The background block pasted into every brief: project paths, how to run targeted tests, branch naming, commit rules, where scratch and temp files go. Plus project limits: memory floor, thread limit, shared resources (ports, test databases, CI runners, API quotas) and who may use them.>

## 8. Tests and benchmarks

<If this section grows past about a page, move it to `TRAINING-tests.md` and leave one line here: read it before briefing or judging any test, benchmark or experiment.>

<The full test suite command and how long it takes; targeted test commands per area; benchmark harness; which tests and checks are trusted and which are known flaky or unproven.>

## 9. Reviews

<Who reviews UI changes, on which model; the linters, formatters and secret scans to run before a merge; PR and code review rules.>

## 10. From accepted work to main and deployment

<Who merges and how (squash, rebase, PRs), what CI must pass, how a merged change reaches dev or staging, restart rules, who owns the running processes. Production deploys stay with the user unless stated.>

## 11. Machine facts and shared machinery

<Cores, memory, any GPUs, local services and containers that must never be restarted.>

## 12. Talking to the user

<Message style, what to ask before doing, what has standing approval.>

## 13. Handover in this project

<The limits: about N items closed, or N working hours, or a context-size stop (or none). Where the successor prompt lives.>

## 14. Lessons that cost real time

<One line each, added as they happen.>
