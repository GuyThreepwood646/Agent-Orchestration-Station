# Handover

Read this when a handover trigger is reached, and when you are the successor, before anything else. A handover passes state, not rules: the rules are in the skill and the project's training document, which do not change at a handover.

## When

- At the first of: the project's set number of items closed, its set number of working hours (idle time not counted), or the user asking. The counters are in the state file (`state-and-log.md`).
- Only at a quiet point: no merge, review, restart or send-back half done. If a trigger is reached mid-merge, finish the merge first.
- Not on context percentage: reading the rules alone uses a good share of context, so a percentage triggers too early.
- **Re-grounding is different.** After any context summary, re-read the hard rules (SKILL.md section 1) and the state file before your next action. That is not a handover.

Step numbers follow the order of the whole procedure: steps 5 to 7 are the successor's and happen between the predecessor's steps 4 and 8.

## The predecessor

1. **Reach a quiet point.**
2. **Verify the state file line by line against live facts:** the session list (status, working folders), git (branches, heads, open PRs), CI runs, any job queues, running processes and who owns them. Verify, never recall; correct every line that is wrong.
3. **Write "notes from the predecessor":** at most ten lines of judgement in progress and cautions, the things a fresh reader of the state could not infer. No history.
4. **Tell the user it is time,** in one short message with the project's fixed successor prompt. The user starts the successor: in some environments a session cannot start another session on a turn opened by a session's message, and the successor must report to the user first. If the user is away, keep working normally and repeat the notice at each close-out.
8. **Stop acting** once the successor has announced itself. Only one orchestrator acts at a time; answer the successor's questions if asked, nothing else.
9. **Do not get archived early.** The predecessor stays until every session it started is finished or re-homed to the successor, and it owns no shared process: archiving a session can end every process it started from its shell.
10. **One log line** records the handover: `<date time> | ops | handover | <predecessor id> to <successor id> | state file`.

## The successor

5. **Read, then read back.** Read the skill, the project's training document, the state file and the top of the work list. Before acting, give the user a read-back:
   - the hard rules you are most likely to break here, each with its reason;
   - a summary of the state: main branch, CI and running environments, sessions in flight and their next events, what waits on the user, checks owed;
   - your first three actions.
6. **Wait for correction.** The user or the predecessor corrects the read-back. Act only after that.
7. **Announce yourself** to every session in flight, with your own session id (read it from the session tools), so their reports come to you. Update the state file's orchestrator line in the same turn.

Then take over the counters at zero and start your own log lines.

## The fixed successor prompt

The project keeps one successor prompt (blank in `templates/successor-prompt.md`) that never needs editing, because everything that changes is in the state file. If you find yourself wanting to edit it, put the change in the state file instead.
