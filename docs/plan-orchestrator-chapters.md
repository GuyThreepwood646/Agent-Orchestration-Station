# Plan: one real orchestrator per chapter, with curated records

Date: 2026-12-11. Background and reasons: `docs/orchestrator-memory-review.md`.

## Status (checked 2026-12-11)

Phases 1 to 5 are built. Where the result differs from the plan below:

1. The `chapters` table holds title, start and end, provider, model, conversation, state and end
   reason. Mode lives in config, the weight is computed, and each summary is `chapters/<id>.md`.
2. The setup question shows whenever `chapters.mode` is unset; the epic shows in the chapter bar, not on
   the plan form. "New orchestrator" is in the top bar.
3. The tests live in `tests/test_chapters.py` and `tests/test_prompt_tokens.py`; there is no
   `tests/test_records.py`.
4. Not done: `policy.tried_and_dropped` reading the knowledge files first, rules quoted in the
   compaction text, labelling the chat "orchestrator of chapter N", logging weight and cost triggers
   reached while busy, and logging a CLI compaction.
5. The note on uncommitted files under "Order and risks" describes the working tree when the plan was
   written and no longer applies.

## Decisions taken

1. **Read-back at a new chapter** follows "Queue orchestrator plans without my approval" (`auto_approve_plans`). If it is checked, AOS shows the read-back and carries on. If it is not, the read-back waits in Needs you for your approval or correction.
2. **Records live in `<repo>/.aos/records/`.** `.aos/` is already in `.git/info/exclude` (`git_ops.ensure_repo`), already protected from agents by the guard, and already where AOS keeps per-project data. Records are never committed to the project. They get their own small git repo inside `.aos/records/` for history, like a private orchestration folder, so every curation pass can be compared and undone. Workers never write there: they get read paths, and AOS applies every record edit itself.
3. **Consults are the orchestrator.** There is no separate consult and chat model any more. A consult is the chapter's orchestrator answering a worker, in its own conversation. When it hands the question to you, your answer goes into the worker's own conversation, which `answer_item` already does by resuming the same session.

## What changes, in phases

Each phase ends with tests passing and can ship alone.

### Phase 1: the chapter conversation

- New table `chapters`: id, title, mode, started, ended, provider, model, conversation id, merged-item weight, resumed input tokens, summary path.
- `_plan`, `_consult_run` and `_talk` all resume the current chapter's conversation. They replace `orch_conv:{provider}:{model}`, `orch_conv:talk:*` and the plan follow-up's own conversation.
- One `orch_lock` runs these calls one at a time, so two calls never resume one conversation at once:
  - A consult that arrives during a plan waits; consults already queue behind `consult_lock`, which this replaces.
  - A chat message sent while the orchestrator is busy shows "queued, the orchestrator is busy with #N" and runs next, instead of being refused.
- The first call of a chapter gets the full brief (`_plan_brief`). Later calls get a delta: what changed since that conversation last saw the board, built from `_plan_snapshot` and `_plan_changes`.
- A provider without `resume_args` falls back to a full brief on every call. It still works, only without conversation memory.
- Remove the `consult` settings block, `consult_cfg` and the Settings field "model for consults and chat". `max_turns` moves to the orchestrator settings as the turn cap for consults and chat.
- `config.py` migration: an old `consult` block is dropped, and its turn cap moves to the orchestrator when the orchestrator has none. Old `orch_conv:*` keys are cleared, not carried over: they were one conversation per plan goal plus the chat's on another model, so chapter 1 starts fresh.
- Done 2026-12-11. The chapter is a `chapters` table row; sessions carry `chapter_id`. "New conversation" is now "New orchestrator" (still in the Orchestrator panel; it moves to the top bar in phase 5). The dashboard state has `chapter` and `orch_busy`.
- Metrics: the "Consults" group stays, counted from the `consults` table, now on the orchestrator's model.

### Phase 2: the records store

Done 2026-12-11 (`aos/records.py`). The training document moves in as RULES.md unless `training_doc` names another file or git tracks `.aos`. STATE.md is git-ignored inside the records repository. Workers get the records path and the chapter's knowledge file in their brief background, to read only.

- `.aos/records/` holds:
  - `RULES.md`: today's training document, moved here, with `training_doc` still able to point elsewhere;
  - `LESSONS.md`: dated lessons, each with a review date;
  - `knowledge/<chapter-or-epic>.md`: done-when, facts with evidence paths, tried and dropped, open items;
  - `chapters/<n>.md`: the chapter summary and up to ten lines of notes for the successor;
  - `archive/`: closed knowledge, read only on demand.
- Generated views are never stored as curated files: the state (sessions, items, queue, branches, what waits on you), the event tail, the open questions and the reviewer-against-you verdicts. They are built from the database for each brief. A read-only `STATE.md` is written next to the records for you to read.
- Edit protocol: the orchestrator returns record edits in its JSON reply (`{"records": [{"file", "replace" | "append", ...}]}`). AOS checks the path and the size budget, applies the edits and commits them to the records repo. This keeps the guard's rule that agents never write under `.aos`.
- Budgets in config: rules 12 KB (matching `policy.training`'s current cut), 8 KB per knowledge file, 4 KB for lessons. An edit that would go over its budget is applied, then starts a curation request (phase 3).
- `policy.tried_and_dropped` reads the knowledge files' lists first and falls back to failed item statuses only for items not yet curated.

### Phase 3: curation

Done 2026-12-11 (`aos/chapters.py`). Finished work is found by a scan of merged and reported items (no hooks in the merge code). Lessons are appended by the orchestrator directly; only RULES.md changes need your approval.

- **When an item is accepted** (no extra model call): the item's report is already stored. Its facts and its tried-and-dropped lines wait in a "to fold" list in the database.
- **On the orchestrator's next call** (a plan, consult or chat), the delta includes the reports waiting to fold. The orchestrator returns the knowledge edits with its answer. This adds no extra session and runs in the conversation that already reviewed the work. If nothing calls the orchestrator for a set time (default 6 hours, with items waiting to fold), AOS runs one short curation call.
- **Chapter close** (phase 4) and **a passed budget:** one curation call. The orchestrator prunes, moves closed parts to the archive, merges duplicate rules, and retires or promotes lessons. Rule changes and lesson promotions are proposed to you in Needs you; knowledge edits apply directly.
- Each rule and lesson carries a date and a source, and a new one names the one it replaces. Briefs and compaction text quote rules from `RULES.md` at run time, never from copies.

### Phase 4: chapter boundaries

Done 2026-12-11 (`aos/chapters.py`). Differences from the plan below: the change-of-subject check runs after a plan (its files are known only then), and needs three earlier items in the chapter; goals mode hands over at each new goal without an overlap exception; the read-back check flags item ids that do not exist or are no longer in flight. "New orchestrator" also hands over with the close-out.

- **The question at project setup:** when a project is opened for the first time (`engine.py` around line 563, a new config), Needs you shows "How do you break up work?" with three choices. Settings has the same choice later.
  1. **Epics:** you name the current epic. The plan form shows it, and a "Start next epic" button closes the chapter.
  2. **Each goal is its own piece of work:** a new plan press starts a new chapter, unless it overlaps the current one (rule 2 below).
  3. **Decide for me** (the default).
- **Rules for "Decide for me"**: close the chapter at the first of:
  1. a merged-item weight of 15 (an item counts 1, or 2 when its task type is set as heavy or it took more than one round);
  2. a change of subject: a new plan whose likely files (top-level folders from the plan's items) and task types overlap the chapter's by less than a third. AOS asks first; with `auto_approve_plans` checked it goes ahead and tells you;
  3. cost: the chapter's last resumed call had more than 150,000 input tokens (setting), because each later call would re-read all of it;
  4. you press "New orchestrator" (today's "New conversation" chat button, renamed and moved to the top bar).
- **Quiet point:** no batch merging or testing, no review running, no consult running. A trigger reached at a busy moment is logged and acted on at the next quiet point.
- **Close-out:**
  1. the outgoing orchestrator writes the chapter summary and its curation edits (phase 3);
  2. AOS starts the new conversation: rules, generated state, the last chapter summary, the knowledge index;
  3. the new orchestrator's first reply is its read-back. AOS checks its facts against the database and marks any mismatch;
  4. with `auto_approve_plans` checked, AOS goes on and shows the read-back. Otherwise the read-back waits in Needs you, and your correction is sent into the new conversation before any plan runs.

### Phase 5: the interface

Done 2026-12-11: chapter bar, "New orchestrator" and "Next epic" in the top bar; a Records tab (chapters, proposals, files with budgets, history); Needs you cards for the setup question, the read-back, a change of subject and rule proposals; Settings fields.

- Top bar: the chapter name and number, its merged-item count against the trigger, and the "New orchestrator" button.
- Chat is labelled as the orchestrator of chapter N. A queued message shows as queued.
- An item waiting on you shows the worker's own question as its words. Your answer resumes that session (unchanged behaviour), and the thread is shown as a conversation with that session.
- Settings: the chapter mode, the trigger weight, the cost limit, the record budgets and the idle time before curation; the consult model field removed.
- A Records view: the records files read-only, with the records repo's history, and pending rule or lesson proposals to approve.

## Tests

- `tests/test_chapters.py`:
  - plan, consult and chat resume one conversation;
  - calls are serialized, and a chat message during a plan is queued, not refused;
  - each trigger closes the chapter only at a quiet point;
  - the read-back gate follows `auto_approve_plans`;
  - the migration from `orch_conv:*` keys and the `consult` block.
- `tests/test_records.py`:
  - the edit protocol, including refused paths outside `.aos/records` and budget overruns;
  - the nested git commit;
  - generated state matches the database;
  - a worker brief gets read paths only.
- Existing tests that name `consult_cfg` or the consult model are updated.

## Order and risks

- **Other work is in flight:** this checkout has uncommitted changes in `app.py`, `engine.py`, `git_ops.py`, `providers.py`, `server.py`, `index.html`, `telegram.py` and `tests/test_units.py`, plus the new `tests/test_away.py`. Start phase 1 once that work is committed, because phase 1 changes the same parts of `engine.py`.
- **Consults wait behind plans.** A plan can take minutes, so in away mode a waiting worker idles longer. Acceptable for now; a later change could let a consult fork the conversation (Claude Code `--fork-session`) if the wait shows up in the metrics.
- **Every consult now runs on the orchestrator's model,** so each one costs more. With resumed context, each consult needs fewer turns and less brief. The Optimization view's Consults group will show whether the total goes up or down.
- **CLI compaction:** Claude Code may compact a long resumed conversation by itself. The cost trigger should close the chapter before that happens. AOS logs a compaction when it sees one in the CLI output, so the trigger can be tuned.
