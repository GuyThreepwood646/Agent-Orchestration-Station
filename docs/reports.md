# Reports and cost

What the Reports tab shows, how tokens and list prices are counted, and the optimizer that suggests model changes.

Back to the [README](../README.md).

## Reports

The Reports tab starts with metrics for the last 24 hours, 3 days, 7 days or 30 days:

- **Spend and tokens per hour:** stacked charts by planning, consults, implementers, reviewers,
  report-only types, asset builds (vgac sessions) and vision (look calls). Each session's tokens and list price are spread over the hours it ran.
- **By session type:** sessions, input and output tokens, cache share, list price, share of spend,
  and cost per session and per running hour. Implementers are split by task type.
- **Tuning (task type by model):** attempts, merges, send-backs, failures, success and first-pass
  rates, escalations away from that model, cost per merge, and what failed attempts cost. Use it
  to pick each task type's models.
- **Reviewers:** send-back rate, and misses (work passed that then failed the batch tests).
- **Effort watch:** per Claude model and launched effort ("not set" when none was sent), the sessions, replies, and median and mean output tokens per assistant reply, in the window and the one before it. It is a fleet-wide sign only: a fall at the same model and effort may mean a silent effort downgrade; it proves nothing about one session, and AOS takes no action on it. It reads the reply count and output-token sum kept on each session row, not the logs, so sessions that ran in json mode (no assistant records) are not in it.
- **Wrong model served:** shown only when it happened: per asked model and role, the sessions that were served another model, the mismatches, the corrections and the model served instead (see "Model and effort check" in how-it-works). The optimizer's data has the same rows.
- **First try by starting tier:** per task type and the tier a chain started on, the chains, how many
  merged, how many merged on the first try, the first-try rate (over chains that merged or were dropped),
  dropped chains, hiccup retries, escalations, and cost per merge. A first try is a merge with no
  send-back and no failure that was the agent's fault; a retry after a hiccup (a restart, git lock,
  failed install or timeout) does not break it, and each one is counted under "Hiccup retries". In the
  Tuning table, a failed attempt that a hiccup retry replaced is left out of the rates and not counted as
  failed. Each hiccup retry is recognised by its tier reason ("infra retry"), so a user tier override made
  after a hiccup makes that chain count as not first try.

Under the effort watch, seven more views read the same range (they load only while Reports is open, and
a figure with no data says so instead of showing a zero):

- **Plan limit use:** per task type and model, how far the account's five-hour window rose while a session
  ran (its last reading less its first; a reading that fell means the window reset). The reading is the whole
  account's, so sessions running side by side each show the others' use too: it is the window's rise during a
  session, not what the session used, and it is not summed. Only Claude subscription logs carry readings;
  a session without both a first and a last reading is counted but left out of the figures. The Machine panel shows the latest five-hour
  and seven-day readings with their time.
- **Effort by task type and model:** items, merges, first-try rate and cost per landed item, grouped by the
  effort the session was launched with. The first-try rate is the one under "First try by starting tier" (over
  finished chains, counted under the model and effort of their first attempt). An empty effort and "default" are one group.
- **Estimated cost:** for CLIs that report no cost, the session's list-price estimate in its own column,
  marked "(estimate)" with the date of the price list it used (`providers.<name>.prices_date`). It is never
  added to the list price above.
- **Worktree preparation:** how many starts reused a worktree, copied one or took a lane, how many failed to
  reuse, and the median seconds of each step (a step that did not run is left out).
- **Where the time goes:** one row per day: hours items waited in the queue by reason (each stretch runs from
  one recorded reason to the item's next, split at midnight; a cancelled item counts to its last update and a
  queued one to now), worktree preparation hours (`sessions.prep_s`), batch hours and Unity run hours (every
  Unity start AOS makes, recorded in `.aos/logs/unity-runs.jsonl` from this version on). The reason
  `unity_budget` is a lane item waiting for a Unity Editor instance (`tools.unity.max_instances`). The totals also
  give the hours items ran before the work they depend on had merged (`batch.start_on_ready`: the wait it saved,
  counted from the start to that work's merge), and the reason `prerequisite_restart` is the cost: the building
  time lost when such an item had to start again because that work failed or changed (from the lost attempt's
  start to the restart).
- **Queued hours by reason:** hours items waited, by the reason recorded for each stretch of the wait and by
  task type. An item cancelled while waiting is counted up to its last update.
- **Goal runs:** one line per run: waves, items planned and merged, came back, sessions, list price,
  estimated cost and hours. A row marked "rebuilt" was made from the events and is an estimate by time.
- **Planner-raised starts:** chains the planner started above the default tier against chains that started on
  it: count, first-try rate and list price. It is evidence only; nothing is advised or blocked from it.
- **What became of report findings:** for each report task type and model, the FINDING and IDEA lines its reports
  ended with and what later work items did with them: planned (a later item names the line by its own id, such as
  #742.2), landed, no change needed, open, stopped, cancelled and dismissed. A line nothing names that way is
  "not known", never counted as dropped. A finding a triage report passed on under its own line also shows as not known
  on the report it came from, so the cost per confirmed finding of playtest and integration-check is an upper bound.
  Items of a report type that only quote a line are not counted as work on it. It says "no price" when lines landed
  but no session has a price. Cost per confirmed finding is the list price of the reports that have lines
  over the lines that landed; it says "none confirmed" when none landed, and the report counts sit beside it. It is
  read from the records when Reports is opened; nothing is changed or advised from it.
- **Send-backs and rework by maker and reviewer:** per task type, the maker model (the implementer or report session
  of the chain's first reviewed item) and the reviewer model: chains reviewed, how many the reviewer sent back at that
  first review (rate over chains), how many chains merged, and how many merged chains were reworked (rate over merged
  chains). Rework is the optimizer's rule: a later item outside the chain, within `optimizer.rework_days` of the merge,
  of a rework task type or naming the merged item, touching a file it changed. A chain with no reviewer, no stored
  verdict (a review that failed or was stopped, or an owner's own accept or send-back) or no maker is left out and
  counted in one line. This is an upper bound: a later fix that only touches the same file counts too, so files that many items
  edit show high rates. Use it to compare pairs, not as a rate of faults. Compare pairs only within one task type: a
  pair's rate also reflects which work it got.
  Nothing is changed or advised from it.

The optimizer's data also carries the goal runs (`goal_runs`) and each priced-by-estimate session's
`cost_est`; prices from a shipped list are labelled "estimate (list price of <date>)", not as your own.

`browse.py` calls are not counted in Reports yet. Unlike look calls (which are read from `look.log` and counted as vision spend on their item), `browse.py` only writes its own `browse.log` and uses no model, so its time and calls do not appear in any table or on the item.

Sessions whose CLI reports tokens but no cost (Antigravity) show "no price"; their tokens still count.

Below the metrics it shows, per task type over all time, how many items merged on the first try, were retried,
escalated or dropped, attempts per item, tokens (and how many went to attempts that did not merge) and
list price per merged item; every escalation (from which provider and model to which, why, and what
the lower tier spent first); and every orchestrator consult with its decision and cost. Escalations
and consults are kept in their own tables, so housekeeping does not erase them.

**Asked and delivered** (under "First try by starting tier") counts, per task type and over all time, the
landed first items that **came back**: a later item had to make their request true. Landed means merged,
applied or reported; checks (tests, playtests, reviews, scene checks) are left out, and so are items that
landed less than a day ago; the page says how many those are. A link is "likely" unless the planner's `corrects` field is present: a later
item whose title or text names the earlier item by #id and touches one of its files. The number says what
later work had to redo, not how good the work was. A project that checks more finds more, so compare a
project with its own past, not with another project.
The table also gives the cost of the later fixes (from the optimizer's rework rule), and lists up to 5
items corrected more than once and up to 5 pass marks the orchestrator changed. The code is
`aos/drift.py`; it reads a copy of the database and writes nothing to it.

Every table sorts by a click on a column heading (again to reverse, a third time for the original
order) and filters by the box under each heading: text, or a number with `>`, `<`, `>=`, `<=` or `=`
(`>5`, `<1k`, `>=50%`). "Per 1M tokens" is list price divided by all tokens (input, cache and output),
so a model that is dear per token stands apart from sessions that are simply long.

**Inferences and optimizations.** "Draw inferences and suggest optimizations" starts a read-only agent
that reads the data behind these reports (written to `.aos/optimize/data.json`) with the bundled
`model-optimizer` skill, and says whether each task type, the reviewer and the orchestrator run on the
right model, tier and effort for the results they get. It returns a summary, findings with their
numbers, up to 10 suggested setting changes with their confidence and sample size, and what more data
would settle.

It judges a model on what a finished, merged piece of work costs in all: every attempt, every review
round, consults and vision calls, grouped by the tier an item **started** on, so a cheap attempt rescued
on a higher tier is charged to the cheap start. On top of that the data carries:

- the size of each merged change (lines and files) and the commit it landed in, so cost can be read per
  100 changed lines;
- the main reason the reviewer gave for each send-back (tests, spec, bug, scope, style, other);
- model turns and rate-limit hits per session;
- `batch_failures`: batches that failed in the window, counted by outcome (`single_culprit`,
  `interaction`, `conflict`, `unknown`), and the share of interactions whose items claimed no file in
  common (the case file locks cannot catch). An interaction is a batch where every item passes on its own
  but the failure needs two or more merged together. To tell, an item blamed only while others were
  merged is run once on its own (`batch.probe_interactions`, one extra test run, not counted in the batch's test runs; off: it counts as
  `unknown`). A flaky test that fails in the batch but passes on the probe is also recorded as an
  interaction, so read the counts with that in mind. Counting only; the items are handled as before;
- time each item spent queued, in review and waiting on you, from a history of its status changes;
- rework: later bugfix or debugging items (or any naming the item as `#id`) that touched the same
  files within 7 days of a merge, their cost split across the merges they fixed;
- work that came back, per task type and starting tier (named and likely links apart), the 10 most redone
  requests and the pass marks changed on the way. A type with fewer than 20 landed items old enough to judge
  shows "too few" and no rate. From this the optimizer may also suggest up to 2 lines of planner wording for a
  task type.
- for each pair of starting tiers, the difference in cost per merge with a 90% bootstrap range, so a
  gap that is only noise is called that;
- an estimate for sessions whose CLI reports no price, from `optimizer.reference_prices`.

Change sizes, send-back reasons, turns, rate limits and waits are recorded from this version on;
older items have none.

Three settings tune these measures. They are in `<repo>\.aos\config.json` only, not on the Settings page:

| Key | Default | What it is |
|---|---|---|
| `optimizer.rework_days` | 7 | How long after a merge a later fix still counts as rework of it (1 to 60) |
| `optimizer.rework_types` | `["bugfix", "debugging"]` | Task types that count as rework when they touch the same files |
| `optimizer.reference_prices` | `{}` | USD per million tokens, `{"input", "cache_read", "cache_write", "output"}`, by `"provider/model"`, `"provider/*"` or `"*"`. Used only to estimate sessions whose CLI gives no price (Antigravity); the estimates are labelled as such |

Each suggestion has Apply and Decline; nothing changes until you press Apply (and confirm), and if a new
analysis has replaced the list meanwhile, the click is refused. Applying planner wording adds the exact text
shown to that task type's own notes (`task_types.<type>.added_notes`): the planner reads them after the
built-in `plan_notes`, an update never overwrites them, and Settings has a "Remove note" button beside each
(then Save). A declined suggestion (same target, task type and change) is not offered again until its sample
has doubled. The next run is told what you applied and declined, with the type's landed and came-back counts
of that day beside today's. The agent's provider, model, effort and how far back it reads are set in Settings, **Models**, under
Optimizer; by default it uses the orchestrator's. Its sessions show as "Optimization analysis".

## Workspace totals

With a workspace chosen, the Reports tab shows that workspace instead of one repository: each working
member's own figures added up, with one row per member. A member that is not open is named and left out.

- **Work, all time:** the same figures as "How work went, by task type", summed over task types.
- **Spend in this range:** sessions, tokens, list price and running time for the range chosen at the top.
  The workspace's planning and chat sessions run in one member (the host) and are counted there.
- **Change sets:** how many landed (every part merged, or applied in Local Mode), how many are held, and
  how many a failed check sent back at least once.
- **Integration check:** runs, pass rate, failures and time spent. It uses no model, so time is its cost.
- **Test failures:** items whose tests failed, counted apart from integration check failures, so a flaky
  end-to-end run does not look like broken work. A member's tests failing while a set lands count here.

Check runs and send-backs are recorded from this version on; before that, an integration send-back is
counted as a test failure. A repository on its own shows Reports as before.

## Token use

Every session records the tokens its CLI reports (read, from cache, cache write, written) and, where
the CLI gives one, the list price (Claude does; for others add `providers.<name>.prices.<model>` in USD
per million tokens: input, cache_read, cache_write, output). Sessions and items show tokens and list
price; Files and hardware has totals per task type and model. On a subscription the list price is a
measure of relative cost, not a charge: usage counts toward your plan.

To save tokens the orchestrator plans one coherent change per item, folds trivial changes into the
item that touches the same files, and writes complete descriptions so implementers do not explore.
`review.skip_small` skips review for small changes (default 40 lines) of the listed task types
(default trivial, docs, copy) that claim files, stayed in them, changed no binary or test file and
passed their targeted check (or named none).
