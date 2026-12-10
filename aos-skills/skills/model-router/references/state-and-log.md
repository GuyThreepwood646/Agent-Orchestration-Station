# State file, event log and work list

Read this when you start or take over a long orchestration, and when unsure where something belongs. Each record has one job; keeping them apart is what lets a handover pass state without rules.

| Record | Holds | Never holds |
|---|---|---|
| Work list and detail documents | Every item, its state, its detail; what was tried and dropped | Live session ids, narrative of events |
| State file | What is true now | History, rules, reasoning |
| Event log | One line per event | Narrative, reasoning, detail |
| Routing log | One row per helper started (SKILL.md section 16) | Anything else |

## State file

Update it in the same turn as every start, finish, merge or restart (hard rule 6). Keep it under about 80 lines; it is read in full at every handover and after every context summary. No history: when something is finished, delete its line; the log has the event.

Generic layout (`templates/state.md`; the project may add fields):

1. **Orchestrator:** session id, started at, predecessor's session id, handover counters (items closed since start, working hours since start, as of the last close-out), current log file.
2. **Main branch and running environments:** main branch head, CI status, what each running environment (dev server, staging) serves, who owns its processes.
3. **Sessions in flight:** one row each with id, name, model, branch or worktree, files or area it owns, shared resource it may use, status, next expected event.
4. **Queue:** item ids in order, each with what it waits on.
5. **Waiting on the user:** each question or action, since when.
6. **Checks and clean-ups owed:** what, why, blocking what.
7. **Cautions:** live hazards (a process that dies with a session, a hung job, a known red check).
8. **Notes from the predecessor:** at most ten lines, replaced at each handover.

Verify, never recall: at handover, check each line against the live session list, git, CI, any job queues and running processes.

## Event log

Keep it extremely concise, or the file becomes unreadable for future agents.

Format, one line per event, at most about 160 characters:

```text
YYYY-MM-DD HH:MM | <item id> | <event> | <result or PR number> | <evidence pointer>
```

- **Events:** `start`, `report`, `sendback`, `accept`, `merge`, `load`, `restart`, `stop`, `archive`, `ruling`, `drop`, `park`, `handover`. Use these words; add one only when none fits.
- **No narrative and no reasoning.** Detail belongs in the item's detail document or the helper's report; the pointer says where.
- **Append-only.** Never edit or delete a line; correct with a new line.
- **Local time,** the same zone every line, because working time is computed from the gaps.
- **Rotate:** a new file each month, or when the file passes about 400 lines. The state file names the current one.
- Use `-` for an empty field and `ops` as the item id for events that belong to no item (a restart, a handover).

## Working time and the handover counters

- **Items closed:** count work-list items that reached a final state (done or dropped) since this orchestrator started.
- **Working hours:** add up the gaps between consecutive log lines since this orchestrator's first line, ignoring any gap over 30 minutes, which counts as idle.
- Update both counters in the state file at each close-out. The project sets the limits.

## Work list

- Update the item's state in the central list at each event, in the same turn as the log line.
- New work gets the next id in the central list and, when it needs detail, its own detail document. Nothing lives only in the log.
- Keep the central list high level; detail goes in the item's document.
- Move closed items (done, dropped) to an archive file at each close-out, keeping the tried-and-dropped record in the live list. The live list is read at every start-up; the archive only when acting on an old id.
- Record follow-ups as items or under their parent item; offer them, do not drift into them.
- Before proposing or briefing any change, read the list's record of what was tried and dropped.
