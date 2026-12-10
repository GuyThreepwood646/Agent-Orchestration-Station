# Templates

Blank records for a long orchestration. The skill refers to these by name; a one-off task needs none of them. Copy them into a records folder for the project (a private folder or repo next to it, not inside the skill), rename as shown, and fill in every `<...>`.

| Template | Becomes | Who uses it |
|---|---|---|
| `training.md` | `TRAINING.md` | Project rules and the one table of overrides (SKILL.md section 2) |
| `state.md` | `STATE.md` | What is true now (`references/state-and-log.md`) |
| `work-list.md` | `WORK-LIST.md` plus `items/<id>.md` | Items, states, tried and dropped |
| `event-log.md` | `log/LOG-<YYYY-MM>.md` | One line per event |
| `successor-prompt.md` | `prompts/orchestrator.md` | You paste it into a new session to start each orchestrator |
| `handover-prompt.md` | `prompts/handover.md` | You paste it into the outgoing orchestrator when it is time to hand over |

The routing log needs no template: the skill creates `~/.claude/model-router/routing.log` itself.
