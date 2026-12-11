# Orchestrator memory: what VGAC teaches AOS

Review date: 2026-12-11. Sources: a private orchestration folder kept beside a game project (TRAINING.md, STATE.md, PUNCH-LIST.md, goals/, items/, INBOX.md, VERDICTS.md, log/, prompts/, hooks/) and the model-router skill's `references/handover.md`, compared with how AOS plans, consults and chats today (`aos/engine.py` `_plan`, `_consult_run`, `_talk`; `aos/policy.py`).

## Status (checked 2026-12-11)

The recommendations were taken up by `docs/plan-orchestrator-chapters.md`, now built (`aos/records.py`,
`aos/chapters.py`). The open decisions in section 6 were settled there.

1. Done: records split by how fast they change, generated STATE, lazy reading, reports on disk, ten-line
   notes, read-back, work-done and cost triggers, size budgets, rules versus lessons, the engine-run
   handover, one conversation per chapter, and the three chapter modes.
2. Done differently: workers only read the records; the orchestrator folds finished work in on its next
   call (no separate cheap curator model).
3. Partly done: "tried and dropped" for plans still comes from failed items, not the knowledge files;
   the read-back check tests item ids only; compaction text carries the role card but no rules;
   Needs you entries have no general default action; triggers reached while busy are logged only for
   manual, epic and change-of-subject handovers.
4. Not done: the reviewer-versus-owner calibration record (verdict view), a current-priority field, and
   a slimmed training-document template.

## 1. How VGAC works, in brief

- One long-lived orchestrator, a Claude Code session on Opus, that runs for about 15 merged items. Workers message it, so it is woken often and its prompt cache stays warm. Automatic compaction is allowed, and a PreCompact hook puts the orchestrator's instructions back into the summary.
- Records, not the conversation, carry the knowledge. Each record has one job, one writer and a set moment for updates:

| Record | Holds | Changes |
|---|---|---|
| TRAINING.md (+ TRAINING-trials.md) | rules, overrides, lessons | rarely, with the owner's approval |
| STATE.md | the present only, checked against live facts | every event |
| log/LOG-YYYY-MM.md | one line per event, append-only | every event |
| PUNCH-LIST.md (+ archive) | the work list and the decisions behind it | when items start or close |
| goals/*.md | per goal: done-when, fixed subjects, facts with evidence, tried and dropped, open items | when an item closes |
| items/PL-nn.md | a template block before the start, the worker's report after | start and finish |
| INBOX.md | open questions, each with a default action | when asked or answered |
| VERDICTS.md | blind reviewer against owner, per sheet | each look verdict |
| prompts/orchestrator.md, handover.md | the fixed prompts for successor and predecessor | almost never |

- Handover: the predecessor checks STATE against live facts and writes at most ten lines of notes. The owner pastes the fixed successor prompt. The successor reads in a set order, gives a read-back (rules it is likely to break, the state, its first three actions), waits for a correction, then announces itself to every session.

## 2. What works and should carry over

1. **Separate records by how fast they change.** Rules, the present, history, work, knowledge and questions each have their own file. This is the most important idea. It is why a new orchestrator can come up to speed without inheriting stale reasoning.
2. **The present never holds history.** STATE holds only what is true now. The log holds what happened. A successor reads a short present and only the tail of the history.
3. **Lazy reading.** The read order says what to read now and what to open only when acting (the archive, item documents, the trials rules). Moving closed rows into an archive kept the startup reading small.
4. **Tried and dropped, read before proposing.** TRAINING 6 records the reason: a research brief written without it "re-proposed two dead ends". AOS already gives the planner a tried-and-dropped list, but it is built from failed item statuses, not from what was learned.
5. **Every fact cites its evidence.** Goal files name the report or folder behind each claim, so a successor can check instead of trusting.
6. **Rulings carry a date and a source**, and a new one names the one it replaces ("replaces every earlier size"). An answered inbox line becomes a ruling in the log.
7. **Workers write their report to disk before they message.** Knowledge lands in a file, not in the orchestrator's context.
8. **Notes from the predecessor are capped at ten lines** and hold judgement, not history: things the state cannot show ("the owner wants speed; long proofs annoy them").
9. **Verify, never recall,** at handover: every STATE line is checked against the session list, git, the queues and the app.
10. **The read-back** catches a misread state before the new orchestrator acts on it.
11. **The trigger is work done, not context size.** The owner's data (TRAINING 4): degradation shows at about 15 merged items, and a context-percentage trigger fired too early.
12. **Inbox defaults.** "Going ahead unless you object" against "waits for you" keeps work moving without dropping questions.
13. **The calibration record.** VERDICTS.md shows where the blind reviewer and the owner disagree (0 of 2 on PL-346), and that produced a lesson (tell the reviewer the goal).

## 3. Adversarial findings

### 3.1 Records kept up by discipline alone go stale

Every record depends on the orchestrator updating it "in the same turn". The current files show where that fails:

- `goals/characters.md` is still marked "draft 2026-11-25". Its "Open items in order" still lists "PL-100: batch 33" while master is at batch 101.
- PUNCH-LIST.md carries three stacked "TOP PRIORITY" blocks (2026-12-03, 2026-12-05 and the P8 rows) and is 52 KB even after the archive move.
- STATE.md's header says its lines were checked at 2026-12-04 19:30, but its body has lines from 12-06 to 12-09. The reader cannot tell which lines were checked and which were written from memory.
- `prompts/compact-orchestrator.md` rule 8 says the release is held until the owner approves the rebuilt standards. STATE says the release moved on 12-09 with the owner's yes. The compaction prompt is now feeding a stale ruling into every summary.
- `prompts/worker-brief.md` has the trial-size ruling pasted above its own title. It was patched in, not curated.

**For AOS:** whatever the engine already knows should never be kept by a model. Sessions, items, statuses, the event log, open questions, verdicts, costs and branches are all in the AOS database. AOS should generate STATE, the log, the inbox and the verdict table from it on demand, so they cannot drift. Curation is then only for what only a model can write: knowledge and judgement.

### 3.2 Records grow until reading them costs more than the conversation saved

A successor's required reading is over 80,000 characters of project records before it acts (TRAINING 28 KB, the read sections of the punch list, STATE, INBOX 11 KB, the goal files, CURRENT-VERSIONS), plus the skill. Archiving is a manual event that happens when someone notices.

**For AOS:** give each curated record a size budget, and have a curation pass trigger itself when a record goes over it (section 5).

### 3.3 Lessons pile up as permanent rules

TRAINING section 15 and the brief's background block grow by one incident at a time ("C:\r, C:\render and C:\renders happened on 2026-12-04"). None of these rules ever expires, and every brief pays for all of them. Some are general, some were true of one week.

**For AOS:** separate rules (standing, user-approved) from lessons (dated, with a review date). At each chapter close, the orchestrator proposes which lessons to promote to rules, merge or retire, and the user approves.

### 3.4 One rule lives in several places

The hard rules are in TRAINING, again in the worker brief, again in the compaction prompt, and partly in STATE's "Owner rulings in force". The trial size appears in at least three places, and each copy says it replaces the earlier ones. Every copy can drift from the others, and 3.1 shows that it does.

**For AOS:** one source per rule. AOS already pastes the training document's Briefs section into briefs (`policy.brief_background`). Extend that: briefs and the compaction text are assembled from the one source at run time, never copied by hand.

### 3.5 Most of TRAINING is mechanics that AOS does in code

Sections 7 (background), 10 (batch, test, merge, load, close-out), 11 (card queue, hung jobs), 14 (archive rules) and much of 15 are procedure the orchestrator must remember and carry out by hand. The cost of keeping them as prose shows in the log of 2026-12-10: a chained clean-up after a failed `gh pr merge` deleted the branch and closed PR 39 unmerged.

**For AOS:** the engine already owns batches, worktrees, merges, test runs and archiving. An AOS training document should hold project judgement only: what good looks like, owner preferences, product decisions, where things are. It should be a fraction of VGAC's size.

### 3.6 Handover is manual and frequent

VGAC has had 17 orchestrators in about three weeks. Each handover needs the owner to paste a prompt, correct a read-back, add a session id to `hooks/orchestrator-sessions.txt`, and later archive the predecessor. The read-back is valuable, but it costs the owner's attention every time.

**For AOS:** the engine can do all of this. It knows when a quiet point is (no merge, review or test run half done). It can start the successor, generate its state, and check the read-back against the database itself. The user then sees the read-back and can correct it, and work does not stop waiting for them unless they choose that setting.

### 3.7 The cost logic is different in AOS

VGAC keeps one orchestrator through compaction because "bringing a new session up to speed burns more tokens than keeping this one" (TRAINING 4). That holds because the VGAC orchestrator is woken every few minutes, so its cached history is cheap to re-read.

In AOS the engine does the mechanical work, so the orchestrator is called less often: per plan, per consult, per chat message. Hours apart, the cache has expired, and resuming a long conversation re-writes the whole history at the full cache-write price. The less often the orchestrator is called, the more of its memory has to live in records rather than the conversation.

**For AOS:** keep one orchestrator conversation per chapter (section 4), so planning reasoning, consults and chat share context. Keep it lean: brief it with the generated state, not the raw history. Track the cost of each resumed call. If resumed calls cost more than a fresh brief, use a shorter chapter, or have the engine start fresh from the records sooner.

### 3.8 Workers write knowledge into shared files

VGAC workers update the goal file's facts and tried-and-dropped lists themselves. Two workers on one goal can collide in the file. A worker running on Haiku writes facts the orchestrator has not checked. The characters goal file itself says it was written by "a records helper".

**For AOS:** workers write only their own item report, which AOS already stores. The orchestrator (or a cheap curator run that it reviews) folds accepted results into the goal or chapter knowledge. Only reviewed, accepted results become project knowledge, and each fact keeps its evidence path.

### 3.9 "Top priority" is a stack, not a state

Each new owner priority is added above the old one with "done" or "original note kept below". A reader has to work out what is current. AOS has plan order and statuses in the database, so the current priority can be a field, not prose.

## 4. Refreshing the orchestrator when there are no epics

VGAC's refresh points are owner-driven and close to epics: a new orchestrator for a new priority block ("I'll start an orchestrator, and have it pick up those"). Not every user works that way. AOS needs a unit of work that every user has, so call it a **chapter**: the span one orchestrator conversation covers.

### At project setup

AOS asks once (the answer can be changed in Settings later):

1. **I work in epics or milestones.** The user names the current one. A new epic starts a new chapter. AOS can read epic names from the user's tracker or a docs folder if they keep them there.
2. **Each goal I give is its own piece of work.** Every plan press starts a chapter. Small follow-up plans on the same area stay in the current chapter (see the rule below).
3. **Decide for me** (the default if no answer is given).

### The default rule ("Decide for me")

Start a new chapter at the first of:

1. **Work done:** 15 merged items since the chapter began. This is VGAC's measured figure. It counts heavy items more, and AOS shows it in Settings.
2. **A change of subject:** a new plan whose files and task types overlap little with the chapter's items so far. For example, the chapter worked on `backend/stages/` and a new goal is all `frontend/`. AOS asks first ("This looks like new work. Start a fresh orchestrator?"), with "going ahead unless you object" as the inbox status.
3. **Cost:** the resumed conversation's input passes a budget, measured from its last calls (section 3.7).
4. **The user asks** ("New orchestrator" in the top bar).

A chapter only ends at a quiet point. If a trigger is reached mid-merge or mid-review, AOS waits and says so in the log.

### What a chapter close does

1. The outgoing orchestrator writes the chapter summary (what was decided and why; at most ten lines of judgement, as in VGAC) and curates the knowledge records (section 5).
2. AOS generates the state from the database and starts the successor with the fixed prompt, the rules, the state, the summary and the relevant knowledge.
3. The successor gives its read-back. AOS checks the facts in it against the database, and the user can correct it.
4. Chat, consults and plans now go to the new conversation.

## 5. The record set for AOS

| Record | Generated or curated | Writer | Budget and trigger |
|---|---|---|---|
| State (sessions, items, queue, branches, what waits on you) | generated from the database | engine | none; built per call |
| Event log | generated | engine | none |
| Inbox (Needs you) with a default action and status | generated | engine; the orchestrator words the question | none |
| Reviewer against owner verdicts | generated | engine | none |
| Rules (the training document) | curated | orchestrator proposes, user approves | about 12 KB (AOS already truncates at 12,000 characters); over budget starts a curation pass |
| Lessons | curated, dated, with a review date | orchestrator | reviewed at each chapter close |
| Knowledge per goal or epic: done-when, facts with evidence, tried and dropped, open items | curated | orchestrator, folding in accepted item reports | about 8 KB per file; closed parts go to an archive file that is read only on demand |
| Chapter summary and notes from the predecessor | curated | outgoing orchestrator | ten lines of judgement |
| Item reports | written by the worker | worker | per item, read on demand (`reports_index` already works this way) |

The two curation moments, both run as AOS steps rather than left to discipline:

1. **At item close (cheap):** fold the accepted report's facts and tried-and-dropped lines into the knowledge file, with evidence paths. A cheap model drafts, and the orchestrator checks the draft as part of its review.
2. **At chapter close, or when a budget is passed (orchestrator):** prune, archive closed parts, merge duplicate rules, retire or promote lessons, and update open items. Rule changes go to the user for approval.

## 6. Decisions for you

1. **The read-back:** should AOS wait for your correction at each new chapter, as VGAC does, or show it and carry on unless you object?
2. **Where records live:** in the project repo (visible, versioned with the code), in AOS's own data folder per project, or in a private side folder beside the project.
3. **Consults:** on the chapter's orchestrator (its model and its context), or kept on the cheaper model with only judgement calls sent to the orchestrator.
