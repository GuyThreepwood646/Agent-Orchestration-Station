# Orchestrator prompts: why they are 80-100 KB, and how to make them small

Review date: 2026-12-17. Case: Scrapitalism, session s2315 (`orchestrator-2315.prompt.md`), the wave-6 plan
for Epic 13. Code read: `aos/engine.py` (`_plan`, `_plan_body`, `reports_index`), `aos/providers.py`
(`PLAN_REQUEST`, `PLAN_NEXT`), `aos/goalrun.py` (`CONTINUE_GOAL`, `_whole_goal`), `aos/policy.py`
(`tried_and_dropped`), `aos/findings.py`, `aos/chapters.py`.

## 1. What was measured

s2315 resumed the chapter conversation that s2284 began. s2284's first prompt was 105 KB; s2315 added
82 KB (about 20k tokens) on top. By its last call the conversation was about 191k input tokens, and the one
wave plan cost $4.37.

s2315's prompt, by section:

| Section | Characters | Share | Builder |
|---|---:|---:|---|
| Reports from earlier work items | 47,454 | 58% | `Engine.reports_index` |
| Tried and dropped | 9,137 | 11% | `Policy.tried_and_dropped` (30 rows) |
| Open findings | 7,772 | 10% | `findings_section` |
| Accepted work to fold into the records | 7,327 | 9% | `chapters.py` |
| What changed since you last planned | 4,156 | 5% | `_plan_changes` |
| Goal, what was left, this wave | 4,500 | 6% | `goalrun.CONTINUE_GOAL` |
| Everything else | about 1,000 | 1% | |

The first plan of a conversation (s2284) adds a 15 KB training document, 6.5 KB of task types and 3.8 KB
of repository overview to the same lists.

About "truncated": the file sent to the model was whole (81,894 characters, the full text is in the
`.prompt.md` file), and the log window cuts only above 200,000. No cut was found in what the model
received. The real harm is the volume, not a cut: the goal sits under 60 KB of lists.

## 2. Why it grows

1. **The reports list never shrinks.** `reports_index` lists every item with status `reported` since #1,
   about 300 entries, each with a 160-character first line. Test audits #1-#33 from long-finished chapters
   are still sent every wave, though the records already folded them in.
2. **The same report is sent up to three times.** #944 appears under What changed (new report), under
   Reports, and under Accepted work to fold in, each with its own excerpt.
3. **Tried and dropped is a flat 30-row window** of failed and sent-back items with 200 characters of
   review each, whatever the goal is about. The records already have a Tried and dropped section that
   the plan does not use (the memory review's open point 3).
4. **The goal repeats the wave-1 request.** `_whole_goal` pastes the request that started the run into
   every wave: at wave 6 that is a paragraph of instructions to cancel #852, #855 and others long done.
5. **Each wave resends the lists into the same conversation.** `PLAN_NEXT` repeats the full reports,
   dropped and findings lists that the conversation already holds from the last wave, so each wave pays
   for them again and the older copies stay in context. The `cost_limit` handover (150k input tokens)
   fires only after the conversation has passed it.
6. **No section has a budget.** The records have budgets (`records.budgets`); the plan prompt does not.

## 3. What the guidance says

From Anthropic's [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
and [Prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices):

1. Recall falls as context grows ("context rot"), so context is a budget: send the smallest set of
   high-signal tokens.
2. Pass identifiers (paths, ids) and let the agent load bodies with its tools when needed; keep only a
   small core up front.
3. Keep durable state in notes outside the window and re-read them, rather than carrying it in the
   conversation.
4. When a conversation nears its limit, compact or restart from a summary of decisions and open issues.
5. Put long material above the instructions and the question at the end.

AOS already has the pieces for 2-4 (reports on disk, `.aos/records` with STATE, knowledge chapters and
budgets, chapter handover). The plan prompt simply does not lean on them.

## 4. Proposed changes

In order of payoff. Targets: a continuation plan under 12 KB, a first plan under 30 KB.

1. **Reports: list only what the records have not taken in.** Send reports reported since the chapter's
   last fold (`plan_seen`), plus any the goal names by #id. Write the full list to
   `.aos/reports/INDEX.md` (id, title, date, one line) and say: grep it for older ones. Saves about 45 KB.
2. **One mention per item.** A report that is new appears once, under What changed, with its path; the
   fold-in section lists only ids and paths of what to fold (no excerpt). Saves 5-8 KB.
3. **Tried and dropped from the records.** Read the knowledge files' Tried and dropped sections for the
   current epic; from the database, list only the current chapter's failed or sent-back items as id,
   title and status, with the brief path for the reason. Cap at 2 KB. Saves about 7 KB.
4. **Open findings: ids and one line, capped**, the rest in `.aos/findings.md`. Saves about 5 KB.
5. **Goal: the epic plus this wave.** From wave 2 on, send the epic name, what is left and this wave's
   next_goal; keep the starting request in `.aos/goal-run.md` and point to it. Saves 1-2 KB and removes
   stale instructions.
6. **Continuation plans send only deltas.** `PLAN_NEXT` sends what changed and the goal, and points to
   the index files for the rest, since the conversation already saw them. Start a fresh chapter
   conversation before a plan whose prompt would push input past `cost_limit`, not after.
7. **Training document by reference.** Paste only its Briefs and rules sections the plan needs; the
   rest by path (the training document is 15 KB of the first prompt).
8. **A budget per section, checked by a test.** Add `plan_budgets` (characters per section) beside
   `records.budgets`; over budget, the section is cut to its newest entries and a pointer to the file.
   `tests/test_prompt_tokens.py` builds a plan prompt from a large fake history and asserts each section
   stays inside its budget, so growth is caught in tests rather than in a live run.
9. **Records grooming.** RULES.md and STATE.md are each about 10.5 KB, near the 12 KB budget; lower the
   rules budget to 8 KB and make the fold-in call trim to budget in the same reply.

## 5. Check after the change

Rebuild the s2315 prompt from Scrapitalism's state.db with the new code and compare sizes section by
section; then run one live wave and confirm the plan still cites the reports it needs (it reads them from
disk) and no dropped idea is proposed again.
