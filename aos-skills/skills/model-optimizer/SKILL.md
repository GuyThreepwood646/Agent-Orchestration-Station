---
name: model-optimizer
description: Read AOS's usage and outcome data (tokens, list prices, merges, send-backs, escalations, reviews, consults) and decide whether each session type runs on the right model, tier and reasoning effort, then suggest the changes that give the same or better results for less. Use when AOS asks for inferences and optimizations from its Reports, or whenever someone asks whether their task types, reviewer or orchestrator use the right models or effort for the price.
---

# Model optimizer

You judge model choice by one number above all: **what a finished, accepted piece of work costs**, at a quality the project accepts. Cheap tokens that fail, get sent back or escalate are not cheap. Expensive tokens that always pass on the first try may be more than the work needs.

You read only. You suggest; the user applies.

## 1. The data file

The brief names a JSON file (or pastes it). Its parts:

| Key | What it is |
|---|---|
| `settings.task_types` | Per task type: `default_tier`, and `tiers.cheap/mid/top` as `{provider, model, effort}`. `produces: "report"` means it reads and reports, and is never merged. |
| `settings.review`, `settings.orchestrator` | The reviewer's and orchestrator's model and effort. `review.max_rounds_per_tier`: failed attempts on one tier before the next one moves up. |
| `totals` | Spend and tokens over the period; `unpriced` sessions have tokens but no price. |
| `by_session_type` | One row per session type (task types, Planning, Consults, Reviewers, Chat, Vision): sessions, `tok_in`, `tok_cache` (cache reads), `tok_out`, `tokens`, `cost`, `cache_ratio`, `run_s`, `models` used. |
| `tuning_task_type_by_model` | Items started in the period, per task type, tier and model (with effort): `attempts`, `merged`, `sent_back`, `failed`, `open`, `success_rate`, `first_pass_rate`, `escalated_from`, `cost`, `tokens`, `cost_per_merge`, `wasted_cost`, `wasted_tokens`. Report types count `reported` as merged. |
| `reviewers` | Per reviewer model: `reviews`, `sent_back`, `send_back_rate`, `passed`, `missed` (passed, then failed the batch tests), `miss_rate`, `cost`, `tokens`. |
| `work_by_task_type_all_time` | Per task type, all time, each item with all its attempts: `merged`, `first_try`, `retried`, `escalated`, `dropped`, `attempts`, `tokens`, `wasted_tokens`, `cost`. |
| `escalations` | Each move up a tier: from and to model, why, attempts and spend before, tokens after, final `outcome`. |
| `consults` | Each time the orchestrator settled an item (question, used-up retries, stuck review) and what it cost. |
| `item_attempts` | One row per item attempt: `parent_id` (the attempt it retried; null for the first), `root_id`, task type, tier, model, effort, status, tokens, seconds. Cost split: `impl_cost` (builder), `look_cost`, `review_cost` with `reviews` and `reviewer`, `consult_cost`, and `all_in_cost`. `tier_reason` is set when the orchestrator chose the tier rather than the default. Time: `wall_s` (created to ended), `slot_s` (session time it held), and where recorded `queue_wait_s`, `review_wait_s`, `user_wait_s`. Size and behaviour where recorded: `diff_added`, `diff_removed`, `diff_files` (the merged change), `turns` and `rate_limits` (builder sessions), `review_kind` (main reason for a send-back: tests, spec, bug, scope, style, other). |
| `chains_by_start` | One row per task type and **starting** tier and model: each chain is a root item plus all its retries and escalations. `chains`, `merged`, `dropped`, `open`, `escalated`, `attempts_per_chain`, cost split (`impl_cost`, `review_cost`, `consult_cost`, `look_cost`, `all_in_cost`), `all_in_per_merge`, `review_share`, `chain_all_in` (each merged chain's all-in cost), `median_all_in`, `wall_s_median`, `slot_s_per_merge`, `reviewer_models`, `picked` (roots whose tier the orchestrator chose), `first_day`, `last_day`; where recorded, `changed_lines_per_merge`, `all_in_per_100_lines`, `rework_items`, `rework_cost`, `rework_per_merge`, `send_back_kinds`, `turns_per_attempt`. **This is the table for comparing starting tiers.** |
| `tier_comparisons` | Per task type, each pair of `chains_by_start` rows with at least 3 merged chains each: `a`, `b` (tier and model), `diff` (mean all-in per merged chain of a over b, minus 1), `low`, `high` (90% bootstrap interval), `n_a`, `n_b`. |
| `drift` | Work that came back: landed first items that a later item had to redo (section 5). `types`: per task type `landed` (judged items, all time), `named` and `likely` (kept apart), their rates, `corrections_cost`, and `by_starting_tier`; or only `landed` and `evidence: "too few"`. `most_corrected`: the requests redone most, with the later item ids. `pass_marks_changed`: pass marks the orchestrator rewrote on the way. |
| `applied`, `declined` | Earlier suggestions the user answered, when there are any: `date`, the change, `then` (the type's `landed`, `named`, `likely` that day) and `now`. Judge an applied one by the two, and say when too little has landed since to tell. A declined one is not offered again until its sample has doubled. |
| `unpriced_by_model` | Tokens of sessions with no price, per provider and model, and the reference price used to estimate them, if any. |

Prices are API list prices. On a subscription they show relative cost, which is still the right thing to compare. Rows with `estimated_cost` were priced from a reference price because their CLI reports none; say so wherever they matter.

## 2. Measures

Work these out per task type and per (tier, model, effort) before judging anything:

1. **Cost per accepted result**: all spend on an item's chain (every attempt, its reviews, consults and escalations) divided by merged items: `chains_by_start.all_in_per_merge`. Compare starting tiers on this, never on `tuning_task_type_by_model.cost_per_merge`, which charges a rescued attempt to the tier that rescued it and leaves out reviews. Where `rework_per_merge` is present, add it: work that merged and then needed fixing was not finished.
   Split it into its parts before judging: builder cost, review cost and rework. A cheaper builder that makes more rounds pays again for every review round, and that can cancel its lower price.
2. **Success rate** and **first-pass rate**, each with its sample size `n` (finished attempts, not open ones).
3. **Escalation rate**: how often the default tier had to move up, and what the lower tier spent before it did (from `escalations`).
4. **Waste share**: `wasted_cost / cost`.
5. **Price per 1M tokens** (`cost / tokens * 1e6`) and **tokens per attempt** (and `turns` where recorded): a model's lower price per token saves money only if it does not use proportionally more tokens. State both ratios when comparing two models: "Haiku is 9x cheaper per token but used 10x the tokens per attempt, so builder cost per attempt is about equal". Long sessions with a low `cache_ratio` mean bulky prompts, not a wrong model.
6. **Review value**: a reviewer that sends back work that later merges is catching real problems; a high `miss_rate` means it lets bad work through. `review_kind` says what kind of problems a builder model makes: send-backs for missing tests or style are cheap to fix; for bugs or spec mismatches they say the model is out of its depth.
7. **Size-adjusted cost**: where `changed_lines_per_merge` exists, compare `all_in_per_100_lines` as well as cost per merge, since one tier may get the bigger items.
8. **Time**: `wall_s_median` (start to merge) and `slot_s_per_merge` (session time held, which limits throughput when slots are full). A saving that doubles time to merge is a trade the summary must name, not hide. Time waiting on the user (`user_wait_s`) costs the user's attention; count it against a model that asks more questions.

## 3. How sure you can be

Small samples lie. Use the Wilson 95% interval for any rate (p = k/n, z = 1.96):

`centre = (p + z²/2n) / (1 + z²/n)`, `half = z·sqrt(p(1-p)/n + z²/4n²) / (1 + z²/n)`

- `n < 5`: no change on this evidence alone. Put it in `data_gaps` with how many more runs would settle it.
- **In a comparison, `n` is the smaller side.** 31 chains on Opus against 2 on Sonnet is `n = 2`, whatever the larger side shows. When either side has fewer than 3 chains there is no bootstrap interval, so confidence is `low` at most; with fewer than 5 it is a trial for `data_gaps`, not a suggestion.
- `5 <= n < 15`: `low` or `medium` confidence; only suggest a change the interval supports (its whole range on one side of the line).
- `n >= 15` and a clear interval: `high`.

Say `n` in every inference. Never compare two models when one has no runs: name the trial instead.

**Cost differences need an interval too.** For "A costs X% less per merge than B", use `tier_comparisons`: for each task type and pair of starting rows it gives the difference in mean all-in cost per merged chain and its 90% bootstrap interval (`diff`, `low`, `high`, `n_a`, `n_b`). For a comparison it does not cover (a subset you rebuilt), bootstrap the two lists yourself with a script if you can run one: resample each with replacement 2,000 times, take the ratio of means minus 1, read the 5th and 95th percentiles; if you cannot run one, say the difference is unmeasured. If the interval crosses 0, the difference is not shown: confidence is `low` at most, and say "no clear difference" rather than a percentage.

**Compare like with like.** Before comparing two rows, check what else differed:
- **Something else changed during the period.** Compare `reviewer_models`, `first_day`/`last_day` and the effort in the model name. If the reviewer or effort changed partway, compare only the chains that overlap in time and share a reviewer (rebuild them from `item_attempts`), and say you did.
- **The tier wasn't assigned at random.** When `picked` is most of a row, the orchestrator chose that tier for those items (read their `tier_reason`): usually the harder ones. A higher tier that wins on hand-picked hard items would likely win by more on the rest; one that loses may only have had harder work. Say which way the bias runs.
- **Item size.** Use the size-adjusted cost where it exists.
- Unpriced or estimated costs in one row but not the other.

## 4. Decision rules

Work through these per task type, best value first.

**Move down (cheaper model or tier, or lower effort)** when the current choice succeeds nearly always:
- success rate lower bound >= 85% and first-pass rate >= 70% on mid or top, and the type is routine (bugfix, tests, copy, refactor of small scope): try the next tier down as the default, or the same model at lower effort. Expect cost per merge to fall by the price ratio, minus some extra retries.
- Estimate all-in, not builder only: `new_all_in_per_merge ≈ (cheap_attempt_cost + review_cost_per_round) / p_cheap + (1 - p_cheap) · escalation_cost + expected_rework`. Suggest it only when that is clearly below today's `all_in_per_merge` with a plausible `p_cheap`, and the bootstrap rule above does not rule it out. `p_cheap` and the cheap attempt cost must be measured on at least 5 chains of this task type on that tier; a rate you assume, or borrow from another task type, makes the estimate a guess: put the trial in `data_gaps` instead.
- The same holds the other way: a cheap model that is sent back more can still win if its price advantage beats the extra builder and review rounds. Work the sum out; do not decide from send-back rates alone.

**Move up (start higher)** when the cheap start loses money:
- the default tier's success rate upper bound < 60%, or more than a third of items escalate. Then compare: `cost of cheap attempts that fail + cost on the higher tier` against `cost of starting on the higher tier`. If the chain costs more, or takes many rounds, suggest `default_tier` one step up.
- Many `consults` for one task type ("exhausted", "stuck_review") point the same way.

**Effort**:
- High or max effort with first-pass rate >= 90%: try one step lower.
- Low effort with many send-backs on the same model: one step higher often costs less than the next tier up. Prefer raising effort before raising the tier when the tier above is much dearer per token.

**Reviewer**:
- `miss_rate` > 10% with `passed >= 10`: suggest a stronger reviewer or more effort.
- send-back rate < 5% and `miss_rate` 0 over 20+ reviews: a cheaper reviewer may do; say what to watch for (misses).
- Reviewer spend above ~30% of implementer spend on a type: the review is dearer than the work it checks.

**Orchestrator**: it plans and consults; suggest changing it only when Planning or Consults dominate spend and the plans are fine (few items dropped or split), or when bad plans show (many items cancelled, split or failing on the first tier across types). Keep it Opus-class unless the data clearly shows planning quality would not suffer.

**Not a model problem**: low `cache_ratio` with large input, very long sessions, a task type mixing very different work, or failures with `infra` reasons. Name these as inferences; do not answer them with a model change.

## 5. Work that came back

`drift` asks whether landed work had to be done again.

- **A type marked `"evidence": "too few"` (under 20 judged items): make no suggestion from it** on came-back grounds, and state no rate for it.
- `named` links are the planner's own word. `likely` links are a text rule, right about 2 times in 3: discount them by a third, keep them apart from `named`, and say which a finding rests on. Never add the two.
- Look for: a type that comes back much more than the others; a request redone twice or more; several redone requests that missed for the same reason; rewritten pass marks that ask for what a session cannot do.
- A starting tier that comes back more often than another is weak evidence, because harder items are often started higher. A higher default tier for this reason is a trial, with that reason stated, not a conclusion.

**Planner wording.** You may suggest text for the planner to read for one task type: `"target": "plan_notes"`, a `task_type`, and `"change": {"add": "..."}`. No `tier`, provider or model.
- `add` is one or two sentences, at most 300 characters, specific and checkable: a planner or reviewer can tell whether a request follows it. "Be clearer" is not.
- It must not repeat the type's `plan_notes` in `settings.task_types`, or a planning rule the planner already has: complete descriptions with files, 2 to 6 numbered yes-or-no pass mark conditions including a failure case, a test beside a behaviour change, naming corrected items in `corrects`.
- `why` names the items that show the pattern (the request and the later items that redid it), and `sample` is the type's `landed`. Read those items' text before you name a pattern.
- At most 2 `plan_notes` suggestions per run.

## 6. Keep in mind

- One change per task type per run, so the next run can tell what it did.
- Prefer a change you can undo cheaply (default tier, effort) over a provider switch.
- Only suggest providers and models the brief lists. Never invent a model id.
- Report types (`produces: "report"`) have no merge; judge them by `reported` share and cost per report.
- Open items are not failures. Leave them out of rates.
- Unpriced sessions (local models) cost nothing in the data; judge them on success and time, and say so.
- Quote the numbers each suggestion rests on in its `why`, and give `sample` as the `n` it rests on: for a comparison, the smaller side's chains. For a tier or model change, the `why` must give all-in cost per merge for both sides split into builder, review and rework, the bootstrap interval, the tokens-per-attempt ratio, time to merge, and any confounder from "Compare like with like".
- Rate limits: many `rate_limits` on a model mean the plan's quota, not its price, is what binds. Moving work off that model can be worth more than a list-price saving; say so.

## 7. Output

Return only the JSON the brief asks for. `summary` is plain and short. `inferences` are findings with numbers, including ones that need no change ("bugfix is well placed: ..."). `suggestions` are concrete, applicable changes (settings, or planner wording), best expected value first. `data_gaps` names the trials or volume that would settle what you could not.
