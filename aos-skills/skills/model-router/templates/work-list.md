# <Project> work list

High level only; detail goes in each item's document under `items/<id>.md`. No live session ids, no narrative of events. Closed items move to `WORK-LIST-ARCHIVE.md` at each close-out, so this file stays small enough to read at every start-up.

States: `todo`, `in flight`, `review`, `done`, `dropped`, `parked`.

## Item template (for `items/<id>.md`)

```text
# <id>: <title>
Goal: <one paragraph>
Pass mark (set before work starts): <tests, behaviour or metric that shows it is done>
Files and area: <...>
Depends on: <ids>
Result: <filled in when done or dropped: outcome, evidence path, merge commit>
Follow-ups: <ids>
```

## Live list

| Id | Title | State | Waits on | Detail |
|---|---|---|---|---|
| 1 | <title> | todo | - | items/1.md |

## Tried and dropped

Read before proposing or briefing any change. One line each: what was tried, why it was dropped, where the evidence is.

- <what> : <why dropped> : <evidence>
