# Event log <YYYY-MM>

Append-only. One line per event, at most about 160 characters, local time. Format and event words: `references/state-and-log.md`. Rotate monthly or past about 400 lines.

```text
YYYY-MM-DD HH:MM | <item id or ops> | <event> | <result or PR number> | <evidence pointer>
```
