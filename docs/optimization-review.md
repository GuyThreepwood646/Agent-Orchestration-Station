# AOS optimization review (2026-12-10)

This review is read-only. No code was changed. Measurements come from the state database of a live game project (opened read-only) and from this machine's `.venv`.

## Status (checked 2026-12-11)

This review describes AOS as it was on 2026-12-10. Most findings have since been fixed, so many of the
"today" statements below no longer hold, and its `engine.py` and `index.html` line numbers have moved.

1. Done: A1 (resumed plans get a delta; the repo overview replaces the path list; "in flight" is
   narrowed), A2 (static text first in every brief), A3 (no skills for review, consult, chat or plan),
   A4.2 and A4.3 (chat resumes with a delta; turn cap), A5 (review diff cap, 8,000 characters), B1.1,
   B1.3, B2, B3, B4, B5, B6, the B7 nvidia-smi slow-down, `tools.status()` cache, `needs_you` batching
   and the isolated guard interpreter.
2. Done differently: A4.1 (no separate consult and chat model; consults and chat run on the
   orchestrator in the chapter conversation), B1.2 (a hash of the stable state answers "same" instead of
   a version stamp; `state()` still computes everything each poll).
3. Partly done: B1.4 (config is in the hashed part, so it is re-sent when any stable field changes).
4. Not done: A6 (Antigravity's prompt flag and the 60-path keep-off list), B6 offset reads, and B7
   `live_sessions()` called twice with `usage_summary` and `learned_all` on every poll.

There are two groups of findings:

- **A. Model tokens and cost.** These are the bigger savings in money.
- **B. Runtime and UI.** These are the bigger savings in CPU, network and disk.

Within each group, findings are ranked by impact.

---

## A. Model tokens and cost

### A1. The orchestrator plan brief is about 84 KB (about 21k tokens) and is re-sent into a resumed conversation. High impact.

`engine.py:3609-3634` builds the full brief every time:

- the file list
- the work in flight
- tried and dropped
- reports
- task types
- the rules
- the whole training document, up to 12k characters

It then resumes the previous orchestrator conversation (`conv = kv orch_conv:...`). Every plan in a resumed conversation carries all earlier briefs plus a new full copy, so context grows by about 21k tokens per plan until the CLI compacts it.

The measured parts of that project's brief:

| Part | Size |
|---|---|
| Tracked file list (`repo_overview`, up to 500 paths) | 37 KB |
| "Work already in flight" | 19 KB |
| Tried and dropped | 7 KB |
| Reports index | 6 KB |
| Task types | 5 KB |

"Work already in flight" uses `status NOT IN ('merged','cancelled')`. That also lists failed, sent_back, no_changes, reported and test_failed items, including archived ones.

**Fix:**

1. Choose one of these:
   - Start each plan fresh. The static prefix then caches across plans.
   - When resuming, send only what changed since the last plan: the goal, new or changed items, and new reports.
2. Replace the 500-path list with the per-folder counts plus the top-level source folders. The orchestrator has Glob and Grep.
3. Limit "in flight" to `archived=0 AND status IN (queued, proposed, running, review, ready, needs_input, merging)`.

Expected saving: well over half of every plan's input. Accuracy risk is low, because the orchestrator can still list files with its tools.

### A2. Put static text before per-item text in every brief, so prompt caching works across sessions. Medium-high impact.

Each session is a new CLI process, so the only cache sharing between sessions comes from an identical prompt prefix within the cache window. Today every brief starts with item-specific text:

- **Implementer and report** (`engine.py:1352`): role card (item id, title, worktree), then skills, then the brief.
- **Review** (`engine.py:2268`): card, then item data, then a diff of up to 60k characters, then review rules, then the static decision text and JSON format.
- **Consult and chat:** the same pattern.

The inlined SKILL.md files (19-25 KB each, about 5-6k tokens, `skills.py:90-95`) and the review rules are identical for every session of a task type. Because they sit after per-item text, they are written to the cache again at 1.25x every time instead of read at 0.1x.

**Fix:** order every brief as follows:

1. Static role text and rules
2. Skills
3. Training "Briefs" section
4. Fixed output format
5. Item-specific text: card, description, files, diff

Restate the item id and title at the very end. The guard's after-compaction restatement (`_guard_session`) is unaffected.

This only reorders text, so it does not change accuracy. For parallel reviews and implementers of the same task type, it cuts the cost of the shared prefix by about 90%.

### A3. Orchestrator, review, consult and chat sessions list every installed skill. Medium impact.

`_lean(..., READ_TOOLS + ",Skill")` is called without `skills_off` (`engine.py:2283, 2570, 3326, 3626`). These sessions therefore get the user's whole `~/.claude/skills` listing plus the Skill tool. The `_lean` docstring itself names this as the overhead it exists to remove.

Only the orchestrator plan plausibly needs a skill, and its rules are already pasted in by `policy.plan_rules()`.

**Fix:** pass `skills_off=True` and drop `,Skill` for review, consult and chat. For plans, do the same, or inline the one skill they need.

### A4. Consults and chat run on the orchestrator model (Opus) with read tools in the main checkout. Medium impact.

- Every implementer QUESTION, exhausted ladder and stuck review starts an Opus session (`_consult_run`).
- Every chat message starts an Opus session (`_talk`). Each one re-sends the full context: 40 items, needs-you, 25 events, spend and 16 history lines, which is 7-15 KB.

**Fix:**

1. Give consult and chat their own model and effort setting, defaulting to Sonnet and falling back to the orchestrator's. Model choice stays with you: expose it in Settings rather than changing defaults silently.
2. Resume the chat's CLI conversation (`resume_args`) and send only the new message plus a state delta, instead of rebuilding history each time.
3. Cap consult and chat turns (for example `--max-turns`), since most answers need little or no file reading.

### A5. The reviewer gets up to 60k characters of diff pasted in, then often re-reads the same files. Low-medium impact.

`engine.py:2252`. A large diff is about 15k tokens before the reviewer opens anything.

**Fix:** paste the full diff only under about 20k characters. Above that, send `--stat` plus the hunks for the claimed files, and say "read the rest in the worktree".

### A6. Smaller items

- **Antigravity** starts with `-p=Read the task brief in {brief_file}` (`config.py:137`). That costs one extra tool round trip and sends the brief twice in its context: once as the tool result, then in every later turn. Pass the brief text directly if agy accepts it on stdin or as an argument.
- **The implementer brief's keep-off list** can hold up to 60 paths. A folder-level summary would do when there are many.
- **The role card** is repeated inside `KEEP_IN_SUMMARY` and `purpose` (`_guard_session`). That is fine: it is only sent after compaction.

---

## B. Runtime and UI

### B1. `/api/state` sends about 450 KB every 2 seconds, even in a hidden tab. High impact.

- `index.html:1926` runs `setInterval(refresh, 2000)`, with no `document.hidden` check.
- `state()` (`engine.py:4111`) returns:

| Field | Size |
|---|---|
| `SELECT *` work_items (500 rows; descriptions alone are 150 KB) | 254 KB |
| `SELECT *` sessions (300 rows; summaries 69 KB) | 133 KB |
| Full config | 24 KB |
| 150 events | 23 KB |
| Full chat | 10 KB |

That is about 225 KB/s per open tab, or about 19 GB a day. With "show cleared" on, the items alone are 1.1 MB.

**Fix:**

1. Pause polling while `document.hidden`.
2. Add a version stamp built from `max(updated)`, `max(event id)`, `config_rev` and the chat length, and answer `{"same": true}` when it is unchanged.
3. Send list rows with short previews of description, review, notes and summary. Fetch full text on demand (`showText`, `editItem`, `itemDetail`, `openChat`).
4. Send config only when `config_rev` changes.

### B2. The whole DOM is rebuilt on every poll, hidden panes included. Medium-high impact.

`index.html:1321-1484`: `render()` replaces the innerHTML of every list on every poll. `renderChat` and `renderSteps` already compare before writing.

**Fix:**

- Render only the visible tab.
- Skip rendering when the HTML string is unchanged.
- Skip `render()` entirely when the stamp from B1 is unchanged.

### B3. `state()` samples per-process CPU on the request thread, which also skews the learned usage. Medium impact.

- **Cost:** `engine.py:4115` calls `Hardware.process_usage(pid)`, and `p.children(recursive=True)` walks the Windows process table. That is 12.6 ms per running session, per poll, per tab.
- **Correctness:** it shares the `cpu_percent` baselines with `_sample_usage`. Dashboard polling therefore changes the measurement window behind the learned CPU averages that drive reservations.

**Fix:** cache the last reading from `_sample_usage` (every 5 s) per session, and have `state()` read the cache.

### B4. SQLite runs in default rollback-journal mode, with an fsync per write under one lock. Medium impact.

`store.py:92`: no WAL and no indexes besides kv. Every event, update and insert commits while holding the `RLock`, so UI reads queue behind disk syncs. `scan_touches` (`engine.py:3583`) rewrites every running session row every 10 s even when nothing changed.

**Fix:**

1. Run `PRAGMA journal_mode=WAL` and `PRAGMA synchronous=NORMAL` when the database opens.
2. Add indexes on `sessions(status)`, `sessions(work_item_id)`, `work_items(archived, status)`, `look_calls(work_item_id)` and `look_calls(session_id)`.
3. Skip the `scan_touches` update when nothing changed.

### B5. Searching PATH on hot paths. Medium-low impact.

- `app.py:184` (`Services.status`) calls `shutil.which` on every `/api/app` poll: 21 ms every 2 s.
- `providers.cli_missing` runs `shutil.which` for every queued item on every scheduler tick (`_why_waiting`, `engine.py:866`) and in `schedule_reviews`.

**Fix:** cache `which` results for 60 s.

### B6. The log window re-reads and re-parses up to 2 MB every 2 seconds. Medium impact while it is open.

`index.html:1812` and `server.py:108-117`. Replies are 200-280 KB, even when the log has not changed.

**Fix:** send the file's size and mtime and answer "unchanged" when they match. Better still, send only bytes after an offset.

### B7. Smaller items

- **`nvidia-smi`** runs every 3 s, forever, at about 70 ms each (`hardware.py:24,45`). Use pynvml, or slow it down when no dashboard has polled recently.
- **`tools.status()`** globs the Unity Hub and Blender folders and `*/*/*/ProjectSettings` on every state poll (`tools.py:126-140`). Cache it for 60 s, as `skills.discover` does.
- **`needs_you()`** runs one `store.get` per waiting item (`_who`). It is called by every state poll and by Telegram every 5 s. Batch the query, or share the result for a few seconds.
- **`state()`** calls `live_sessions()` twice, and `usage_summary` and `learned_all` run on every poll. They are cheap one at a time, and all go away with the B1 stamp.
- **The guard hook** starts Python for every tool call (`PreToolUse` with matcher `*`). Running it as `python -I -S guard.py` skips importing site-packages, which saves a few tens of ms per call on Windows. The guard imports only the standard library, so this is safe.

---

## Suggested order

1. **A1 and A3.** These are small code changes with the largest token cut.
2. **B1, B2 and B3.** Hidden-tab pause, stamp, slim rows, render only what changed, cached CPU readings.
3. **A2.** Reorder the briefs for cache hits. Check the effect in Reports by comparing cache read with cache write tokens.
4. **B4 and B5.** WAL, indexes, `which` cache.
5. **A4 and A5.** These need a settings decision about the consult and chat model.

Have the optimizer compare tokens per merged item before and after A1-A3, so the cost and accuracy effect is measured rather than assumed.
