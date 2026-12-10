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
| `item_attempts` | One row per item attempt: `parent_id` (the attempt it retried; null for the first), task type, tier, model, effort, status, tokens, cost, seconds. Use it to rebuild chains and check the tables. |

Prices are API list prices. On a subscription they show relative cost, which is still the right thing to compare.

## 2. Measures

Work these out per task type and per (tier, model, effort) before judging anything:

1. **Cost per accepted result**: all spend on an item's chain (every attempt, its reviews, its escalations) divided by merged items. This beats cost per session, which hides retries.
2. **Success rate** and **first-pass rate**, each with its sample size `n` (finished attempts, not open ones).
3. **Escalation rate**: how often the default tier had to move up, and what the lower tier spent before it did (from `escalations`).
4. **Waste share**: `wasted_cost / cost`.
5. **Price per 1M tokens** (`cost / tokens * 1e6`) and **tokens per session**: separate "the model is dear" from "the sessions are long". Long sessions with a low `cache_ratio` mean bulky prompts, not a wrong model.
6. **Review value**: a reviewer that sends back work that later merges is catching real problems; a high `miss_rate` means it lets bad work through.

## 3. How sure you can be

Small samples lie. Use the Wilson 95% interval for any rate (p = k/n, z = 1.96):

`centre = (p + z²/2n) / (1 + z²/n)`, `half = z·sqrt(p(1-p)/n + z²/4n²) / (1 + z²/n)`

- `n < 5`: no change on this evidence alone. Put it in `data_gaps` with how many more runs would settle it.
- `5 <= n < 15`: `low` or `medium` confidence; only suggest a change the interval supports (its whole range on one side of the line).
- `n >= 15` and a clear interval: `high`.

Say `n` in every inference. Never compare two models when one has no runs: name the trial instead.

## 4. Decision rules

Work through these per task type, best value first.

**Move down (cheaper model or tier, or lower effort)** when the current choice succeeds nearly always:
- success rate lower bound >= 85% and first-pass rate >= 70% on mid or top, and the type is routine (bugfix, tests, copy, refactor of small scope): try the next tier down as the default, or the same model at lower effort. Expect cost per merge to fall by the price ratio, minus some extra retries.
- Estimate: `new_cost_per_merge ≈ cheap_cost_per_attempt / p_cheap + (1 - p_cheap) · escalation_cost`. Suggest it only when that is clearly below today's figure with a plausible `p_cheap`.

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

## 5. Keep in mind

- One change per task type per run, so the next run can tell what it did.
- Prefer a change you can undo cheaply (default tier, effort) over a provider switch.
- Only suggest providers and models the brief lists. Never invent a model id.
- Report types (`produces: "report"`) have no merge; judge them by `reported` share and cost per report.
- Open items are not failures. Leave them out of rates.
- Unpriced sessions (local models) cost nothing in the data; judge them on success and time, and say so.
- Quote the numbers each suggestion rests on in its `why`, and give `sample` as the `n` it rests on.

## 6. Output

Return only the JSON the brief asks for. `summary` is plain and short. `inferences` are findings with numbers, including ones that need no change ("bugfix is well placed: ..."). `suggestions` are concrete, applicable setting changes, best expected value first. `data_gaps` names the trials or volume that would settle what you could not.
