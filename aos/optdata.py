"""Fields the model optimizer reads on top of Engine.optimize_data: diff size, time spent waiting in each
status, turns and rate limits, rework (later fixes to a merged change), estimated cost for sessions a
provider did not price, and bootstrap comparisons of the tiers. enrich() adds them to the data dict in place."""
import bisect
import json
import os
import random
import re
import time
from collections import defaultdict

from .config import planner_notes
from .findings import report_outcomes
from .status import FINAL_ITEM, MERGED
from .unity_runs import read as unity_runs_read

TIER_ORDER = {"cheap": 0, "mid": 1, "top": 2}
BUILDER = ("implementer", "report")
WAIT_FIELDS = {"queued": "queue_wait_s", "review": "review_wait_s", "needs_input": "user_wait_s"}
TOKEN_PRICE = (("tok_in", "input"), ("tok_cache_read", "cache_read"), ("tok_cache_write", "cache_write"),
               ("tok_out", "output"))
PRICE_KEYS = ("input", "cache_read", "cache_write", "output")
BOOT_RESAMPLES = 2000
BOOT_SEED = 12345
DAY = 86400


def _num(v):
    """v as a non-negative finite-ish number, else None."""
    if isinstance(v, bool):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if n == n and n >= 0 else None


def _as_price(p):
    if not isinstance(p, dict):
        return None
    out = {k: _num(p.get(k)) for k in PRICE_KEYS}
    return out if all(v is not None for v in out.values()) else None


def _as_list(v):
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return []
    return v if isinstance(v, list) else []


def _norm_path(p):
    return str(p).replace("\\", "/").strip().lower()


def _mean(xs, nd=4):
    return round(sum(xs) / len(xs), nd) if xs else None


def _price(cfg, provider, model):
    """(price, source) for a session: the provider's own list price for the model, else the reference table
    under "provider/model", "provider/*" or "*". (None, None) when neither has one."""
    prov = (cfg.get("providers") or {}).get(provider)
    own = prov.get("prices") if isinstance(prov, dict) else None
    model = model or ""
    key = None
    if isinstance(own, dict):                       # the exact name, else the longest listed name it starts with
        key = model if model in own else max((k for k in own if model.startswith(k)), key=len, default=None)
    row = own.get(key) if key else None
    if isinstance(row, dict) and "cache_write" not in row and _num(row.get("input")) is not None:
        row = {**row, "cache_write": row["input"]}      # as the engine prices it: cache writes at the input rate
    if isinstance(row, dict) and "cache_read" not in row:
        row = {**row, "cache_read": 0}
    p = _as_price(row)
    if p:
        if row.get("est"):                     # a shipped list price: an estimate, dated
            return p, f"estimate (list price of {prov.get('prices_date') or 'an unknown date'})"
        return p, "provider prices"
    ref = (cfg.get("optimizer") or {}).get("reference_prices") or {}
    for key in (f"{provider}/{model}", f"{provider}/*", "*"):
        p = _as_price(ref.get(key)) if isinstance(ref, dict) else None
        if p:
            return p, "reference"
    return None, None


def _mentions(work, iid):
    """True when the title or description names item iid as a whole token, such as #12 but not #123."""
    text = f"{work.get('title') or ''}\n{work.get('description') or ''}"
    return re.search(rf"(?<![\w#])#{iid}(?!\w)", text) is not None


def first_try_rows(chains):
    """Per task type and starting tier, from Engine.chain_costs rows (summed over the models a tier's chains
    started on): chains, merged, first_try (merged with every attempt after the first a hiccup retry),
    dropped, infra_retries, escalated, first_try_rate (first_try over the chains that finished: merged or
    dropped; None when none did) and cost_per_merge (all-in cost of the merged chains over merges)."""
    rows = {}
    for ch in chains or []:
        key = (ch["task_type"], ch["start_tier"])
        r = rows.setdefault(key, {"task_type": key[0], "start_tier": key[1], "chains": 0, "merged": 0,
                                  "first_try": 0, "dropped": 0, "infra_retries": 0, "escalated": 0,
                                  "_done_cost": 0.0})
        for k in ("chains", "merged", "first_try", "dropped", "infra_retries", "escalated"):
            r[k] += ch.get(k) or 0
        r["_done_cost"] += (ch.get("all_in_per_merge") or 0.0) * (ch.get("merged") or 0)
    out = []
    for r in rows.values():
        done = r["merged"] + r["dropped"]
        r["first_try_rate"] = r["first_try"] / done if done else None
        r["cost_per_merge"] = round(r.pop("_done_cost") / r["merged"], 6) if r["merged"] else None
        out.append(r)
    return sorted(out, key=lambda r: (str(r["task_type"]), TIER_ORDER.get(r["start_tier"], 99)))


def _compare(xa, xb):
    """Mean(xa) / mean(xb) - 1 and its 5th and 95th percentiles over BOOT_RESAMPLES bootstrap resamples (each
    list resampled with replacement, independently, from a fresh random.Random(BOOT_SEED)). None when a
    resample's mean of xb is 0, which skips the pair."""
    mb = sum(xb) / len(xb)
    if mb == 0:
        return None
    diff = sum(xa) / len(xa) / mb - 1
    rng = random.Random(BOOT_SEED)
    stats = []
    for _ in range(BOOT_RESAMPLES):
        ra = sum(rng.choices(xa, k=len(xa))) / len(xa)
        rb = sum(rng.choices(xb, k=len(xb))) / len(xb)
        if rb == 0:
            return None
        stats.append(ra / rb - 1)
    stats.sort()
    pick = lambda q: stats[int(q * (len(stats) - 1))]
    return round(diff, 3), round(pick(0.05), 3), round(pick(0.95), 3)


def _rework_settings(cfg):
    """(days, types) of the rework rule: optimizer.rework_days (default 7) and optimizer.rework_types."""
    opt = (cfg or {}).get("optimizer") or {}
    days = _num(opt.get("rework_days")) or 7
    types = opt.get("rework_types")
    types = {str(t) for t in types} if isinstance(types, list) else {"bugfix", "debugging"}
    return days, types


def _root_map(works):
    """Each item id -> the id of the start of its chain (the item with no parent)."""
    root_of = {}
    for iid in works:
        cur, seen = iid, set()
        while works[cur]["parent_id"] in works and cur not in seen:
            seen.add(cur)
            cur = works[cur]["parent_id"]
        root_of[iid] = cur
    return root_of


def _merge_time(hist, works, iid):
    for ts, st in hist.get(iid, []):
        if st == "merged":
            return ts
    return (works.get(iid) or {}).get("ended")


def rework_matches(works, hist, impl_files, days, types):
    """Merged item -> the later items that reworked it: an item R created after M merged, within `days` of it,
    outside M's chain, of a rework task type (or naming #M), and touching a file M's implementers touched.
    works: work_items rows by id; hist: item_status rows by item id; impl_files: touched paths by item id."""
    root_of = _root_map(works)
    order = sorted(works, key=lambda i: (works[i]["created"], i))
    created = [works[i]["created"] for i in order]
    window = days * DAY
    matches = defaultdict(list)
    for m in works:
        if works[m]["status"] not in MERGED:
            continue
        mt = _merge_time(hist, works, m)
        if mt is None:
            continue
        lo = bisect.bisect_right(created, mt)
        hi = bisect.bisect_right(created, mt + window)
        for r in order[lo:hi]:
            if r == m or root_of[r] == root_of[m] or not (impl_files[r] & impl_files[m]):
                continue
            if works[r]["task_type"] in types or _mentions(works[r], m):
                matches[m].append(r)
    return matches


def enrich(store, cfg, data, now=None, came_back=True):
    """Add the optimizer's extra fields to data (item_attempts, chains_by_start, unpriced_by_model,
    tier_comparisons, drift) and return it. cfg is a dict, or an aos.config.Config (its .data is used)."""
    now = time.time() if now is None else now
    if not hasattr(cfg, "get"):
        cfg = cfg.data
    days, types = _rework_settings(cfg)

    works = {r["id"]: r for r in store.query(
        "SELECT id, parent_id, title, description, task_type, status, created, ended, diff_added, diff_removed, "
        "diff_files, review_kind FROM work_items")}
    hist = defaultdict(list)
    for r in store.query("SELECT item_id, ts, status FROM item_status ORDER BY ts, id"):
        hist[r["item_id"]].append((r["ts"], r["status"]))
    sessions = store.query(
        "SELECT id, role, work_item_id, about_item, provider, model, started, cost_usd, cost_est, turns, rate_limits, "
        "touched, tok_in, tok_cache_read, tok_cache_write, tok_out FROM sessions")
    rows = data.get("item_attempts") or []
    attempts = {r["id"]: r for r in rows}

    root_of = _root_map(works)
    members = defaultdict(list)
    for iid, r in root_of.items():
        members[r].append(iid)

    price_cache = {}

    def price_of(p, m):
        if (p, m) not in price_cache:
            price_cache[(p, m)] = _price(cfg, p, m)
        return price_cache[(p, m)]

    def estimate(s):
        if s["cost_est"] is not None:               # kept when the session ended, at that day's list price
            return s["cost_est"]
        price, _ = price_of(s["provider"], s["model"])
        if price is None:
            return None
        return sum((s[col] or 0) * price[key] for col, key in TOKEN_PRICE) / 1e6

    impl_files = defaultdict(set)
    turns = defaultdict(list)           # builder sessions' turns that are set, per item
    rate = defaultdict(int)
    est = defaultdict(float)
    for s in sessions:
        iid = s["work_item_id"]
        if iid is not None:
            rate[iid] += s["rate_limits"] or 0
            if s["role"] == "implementer":
                impl_files[iid].update(_norm_path(p) for p in _as_list(s["touched"]))
            if s["role"] in BUILDER and s["turns"] is not None:
                turns[iid].append(s["turns"])
        if s["cost_usd"] is None:
            if s["role"] in ("implementer", "report", "reviewer"):
                item = iid
            elif s["role"] == "orchestrator":
                item = s["about_item"]
            else:
                item = None
            e = estimate(s) if item is not None else None
            if e is not None:
                est[item] += e

    starts = [r["created"] for r in rows if r.get("created") is not None]
    since = min(starts) if starts else None
    groups = {}
    for s in sessions:
        if s["cost_usd"] is not None:
            continue
        if since is not None and (s["started"] or 0) < since:
            continue
        if not sum(s[col] or 0 for col, _ in TOKEN_PRICE):
            continue                    # stopped before it reported any usage: nothing to price
        g = groups.setdefault((s["provider"], s["model"]), {"sessions": 0, "tokens": 0, "estimated": 0.0})
        g["sessions"] += 1
        g["tokens"] += sum(s[col] or 0 for col, _ in TOKEN_PRICE)
        e = estimate(s)
        if e is not None:
            g["estimated"] += e
    unpriced = []
    for (p, m) in sorted(groups, key=lambda k: (str(k[0]), str(k[1]))):
        g = groups[(p, m)]
        price, source = price_of(p, m)
        unpriced.append({"provider": p, "model": m, "sessions": g["sessions"], "tokens": g["tokens"],
                         "estimated_cost": round(g["estimated"], 6) if price else None, "price_source": source})
    data["unpriced_by_model"] = unpriced
    data["goal_runs"] = store.query(
        "SELECT id, started, ended, goal, epic, state, why, waves, items_planned, items_merged, items_cancelled, "
        "came_back, sessions, tokens, cost_usd, cost_est, unpriced, hours_elapsed, hours_owner, open_findings, est "
        "FROM goal_runs ORDER BY started DESC LIMIT 200")

    def waits(iid):
        h = hist.get(iid)
        if not h:
            return {f: None for f in WAIT_FIELDS.values()}
        out = {f: 0.0 for f in WAIT_FIELDS.values()}
        last_end = works[iid]["ended"] if works[iid]["ended"] is not None else now
        for k, (ts, st) in enumerate(h):
            end = h[k + 1][0] if k + 1 < len(h) else last_end
            if st in WAIT_FIELDS:
                out[WAIT_FIELDS[st]] += max(0.0, end - ts)
        return out

    # Rework: a later item R that reworks a merged item M (rework_matches): the same rule for this and maker_reviewer.
    matches = rework_matches(works, hist, impl_files, days, types)
    reworkers = defaultdict(list)       # later item -> the merged items it reworked
    for m, rs in matches.items():
        for r in rs:
            reworkers[r].append(m)
    share = {}
    rework_cost_of = defaultdict(float)
    for r, ms in reworkers.items():
        cost = (attempts.get(r) or {}).get("all_in_cost") or 0.0
        for m in ms:
            share[(r, m)] = cost / len(ms)
            rework_cost_of[m] += cost / len(ms)

    for row in rows:
        iid = row["id"]
        w = works.get(iid) or {}
        vals = turns.get(iid) or []
        row["diff_added"] = w.get("diff_added")
        row["diff_removed"] = w.get("diff_removed")
        row["diff_files"] = w.get("diff_files")
        row["review_kind"] = w.get("review_kind")
        row["turns"] = sum(vals) if vals else None
        row["rate_limits"] = rate.get(iid, 0)
        row.update(waits(iid))
        row["estimated_cost"] = round(est.get(iid, 0.0), 6)
        row["rework_cost"] = round(rework_cost_of.get(iid, 0.0), 6)

    chains = data.get("chains_by_start") or []
    for ch in chains:
        roots = ch.pop("roots", None) or []
        items = [i for r in roots for i in members.get(r, [])]
        lines, per100 = [], []
        for root in roots:
            chain = members.get(root, [])
            if not any(works[i]["status"] in MERGED for i in chain):
                continue
            with_diff = [i for i in chain if works[i]["status"] in MERGED and works[i]["diff_added"] is not None]
            if not with_diff:
                continue
            m_item = max(with_diff)
            n = (works[m_item]["diff_added"] or 0) + (works[m_item]["diff_removed"] or 0)
            lines.append(n)
            all_in = sum((attempts.get(i) or {}).get("all_in_cost") or 0.0 for i in chain)
            if n > 0:
                per100.append(all_in / n * 100)
        kinds = {}
        for i in items:
            k = works[i].get("review_kind")
            if k:
                kinds[k] = kinds.get(k, 0) + 1
        ok = [i for i in items if works[i]["status"] in MERGED]
        pairs = [(r, m) for m in ok for r in matches.get(m, [])]
        cost_sum = sum(share[(r, m)] for r, m in pairs)
        merged_n = ch.get("merged") or 0
        ch.update({
            "changed_lines_per_merge": _mean(lines),
            "all_in_per_100_lines": _mean(per100),
            "send_back_kinds": kinds,
            "turns_per_attempt": _mean([t for i in items for t in turns.get(i, [])]),
            "rate_limits": sum(rate.get(i, 0) for i in items),
            "rework_items": len({r for r, _ in pairs}),
            "rework_cost": round(cost_sum, 6),
            "rework_per_merge": round(cost_sum / merged_n, 6) if merged_n else None,
        })

    by_type = defaultdict(list)
    for ch in chains:
        by_type[ch["task_type"]].append(ch)
    comps = []
    for tt in sorted(by_type, key=str):
        rs = [c for c in by_type[tt] if len(c.get("chain_all_in") or []) >= 3]
        for i in range(len(rs)):
            for j in range(i + 1, len(rs)):
                a, b = sorted((rs[i], rs[j]), key=lambda c: (TIER_ORDER.get(c["start_tier"], 99),
                                                             c["start_model"] or ""))
                res = _compare(a["chain_all_in"], b["chain_all_in"])
                if res is None:
                    continue
                diff, low, high = res
                comps.append({"task_type": tt, "a": f"{a['start_tier']} {a['start_model']}",
                              "b": f"{b['start_tier']} {b['start_model']}",
                              "n_a": len(a["chain_all_in"]), "n_b": len(b["chain_all_in"]),
                              "diff": diff, "low": low, "high": high})
    data["tier_comparisons"] = comps
    if came_back:
        _add_came_back(store, cfg, data, now)
    return data


def _add_came_back(store, cfg, data, now):
    """The drift block, and the planner notes of the types with enough evidence, so a suggestion does not repeat
    them."""
    from . import drift                             # drift imports this module

    block = drift.optimizer_block(drift.StoreDb(store), cfg, now)
    shown = (data.get("settings") or {}).get("task_types") or {}
    for row in block["types"]:
        name = row["task_type"]
        notes = planner_notes((cfg.get("task_types") or {}).get(name) or {})
        if name in shown and notes and "evidence" not in row:
            shown[name] = {**shown[name], "plan_notes": notes}
    rest = dict(data)                               # first in the file: a text provider's copy is cut at the end
    data.clear()
    data.update({"drift": block}, **rest)


# ---------------------------------------------------------------------------------------------------------
# The measures Reports shows besides Engine.metrics: plan limit use, effort, estimated cost, worktree
# preparation, queue waits, goal runs and planner-raised starts. Each reads columns the engine already writes.
# Run only when Reports is open (/api/measures), never on the dashboard's poll.

PREP_STEPS = ("move_s", "switch_s", "clean_s", "lfs_s", "pristine_s", "copy_s")
WAIT_CODES = ("dependency", "lane", "max_running", "files", "provider_cap", "sessions_cap", "cpu", "ram", "vram",
              "service", "auth", "contract", "cannot_meet", "other")


def _median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def _effort_key(v):
    """Old rows have no effort: they group with "default", as Engine._effort_set does."""
    v = str(v or "").strip()
    return v or "default"


def _est_price(cfg, provider, model):
    """The shipped list price (a row marked "est") for a model, matched by the longest listed name it starts with
    (as Engine._price_of does), and the provider's price date. (None, None) when there is none."""
    prov = (cfg.get("providers") or {}).get(provider)
    prices = prov.get("prices") if isinstance(prov, dict) else None
    model = model or ""
    if not isinstance(prices, dict):
        return None, None
    key = model if model in prices else max((k for k in prices if model.startswith(k)), key=len, default=None)
    row = prices.get(key) if key else None
    if isinstance(row, dict) and row.get("est"):
        return row, str(prov.get("prices_date") or "")
    return None, None


def _limits(store):
    """The latest plan limit readings: for each window the newest session that has one, as fractions 0 to 1, with
    the time of the newer reading."""
    out = {}
    for key, col in (("five_hour", "util_5h_last"), ("seven_day", "util_7d_last")):
        r = store.query(f"SELECT {col} v, limit_worst, COALESCE(ended, started) ts FROM sessions "
                        f"WHERE {col} IS NOT NULL ORDER BY id DESC LIMIT 1")
        out[key] = r[0] if r else None
    if not out["five_hour"] and not out["seven_day"]:
        return None
    rows = [r for r in out.values() if r]
    return {"five_hour": out["five_hour"]["v"] if out["five_hour"] else None,
            "seven_day": out["seven_day"]["v"] if out["seven_day"] else None,
            "worst": next((r["limit_worst"] for r in rows if r["limit_worst"]), ""),
            "ts": max(r["ts"] or 0 for r in rows)}


def limits(store):
    return {"now": _limits(store)}


SENT_BACK_NOTE = "Sent back: review: "            # _send_back's note when the reviewer sent the attempt back
SENT_BACK_UNCHANGED = "Sent back again, but this attempt changed nothing"   # the reviewer's send-back, no new change
ACCEPTED_NOTE = "Accepted: "                     # the reviewer's accept (review text); "Accepted by you." is not one
LEFT_OUT = ("reviewer not found", "verdict not found", "maker not found")


def _review_verdict(item):
    """"accept" or "send_back" when the reviewer's verdict is stored on the item, else None. A review that failed or
    was stopped stores a note of its own, and an owner's accept or send-back stores "Accepted by you." or "Sent back:
    sent back by you": none of these is a reviewer verdict."""
    review, notes = str(item["review"] or ""), str(item["notes"] or "")
    if review.startswith(ACCEPTED_NOTE):
        return "accept"
    if notes.startswith(SENT_BACK_NOTE) or review.startswith(SENT_BACK_UNCHANGED):
        return "send_back"
    return None


def maker_reviewer(store, since=0, cfg=None):
    """Per task type, maker model and reviewer model, from the first review of each chain. A chain is the start (an
    item with no parent, created since `since`) and its retries. Its first review is its first item with a reviewer
    session (with a model): that item must hold a stored verdict, else the chain is left out. The maker is the last
    implementer (or report) session with a model of that item, the reviewer the last reviewer session with a model.
    Per pair: chains reviewed, sent back at that review (count and rate over chains), merged (chains whose item
    merged), and reworked (merged chains whose merged item a later item reworked, by the rule of rework_matches; rate
    over merged). A chain with no reviewer, no verdict or no maker is left out, counted per reason. A rate with no
    chains is None."""
    cfg = cfg.data if cfg is not None and not hasattr(cfg, "get") else (cfg or {})
    days, types = _rework_settings(cfg)
    wi = {r["id"]: r for r in store.query(
        "SELECT id, parent_id, title, description, status, task_type, review, notes, created, ended "
        "FROM work_items")}
    hist = defaultdict(list)
    for r in store.query("SELECT item_id, ts, status FROM item_status ORDER BY ts, id"):
        hist[r["item_id"]].append((r["ts"], r["status"]))
    impl_files = defaultdict(set)
    for r in store.query("SELECT work_item_id, touched FROM sessions "
                         "WHERE role = 'implementer' AND work_item_id IS NOT NULL"):
        impl_files[r["work_item_id"]].update(_norm_path(p) for p in _as_list(r["touched"]))
    makers, reviewers = defaultdict(list), defaultdict(list)
    for s in store.query("SELECT id, work_item_id, role, provider, model FROM sessions "
                         "WHERE work_item_id IS NOT NULL AND role IN ('implementer', 'report', 'reviewer') "
                         "AND model IS NOT NULL AND model != '' ORDER BY id"):
        label = f"{s['provider'] or ''}/{s['model']}"
        (reviewers if s["role"] == "reviewer" else makers)[s["work_item_id"]].append(label)
    matches = rework_matches(wi, hist, impl_files, days, types)
    kids = defaultdict(list)
    for r in wi.values():
        if r["parent_id"] is not None:
            kids[r["parent_id"]].append(r["id"])
    rows, left, used, total = {}, {k: 0 for k in LEFT_OUT}, 0, 0
    for root in wi.values():
        if root["parent_id"] is not None or (root["created"] or 0) < since:
            continue
        total += 1
        ids, todo = [], [root["id"]]
        while todo:
            i = todo.pop()
            ids.append(i)
            todo.extend(kids.get(i, []))
        ids.sort()
        reviewed = [i for i in ids if i in reviewers]
        if not reviewed:
            left["reviewer not found"] += 1
            continue
        iid = reviewed[0]
        verdict = _review_verdict(wi[iid])
        if verdict is None:
            left["verdict not found"] += 1
            continue
        if not makers.get(iid):
            left["maker not found"] += 1
            continue
        used += 1
        key = (str(root["task_type"] or ""), makers[iid][-1], reviewers[iid][-1])
        r = rows.setdefault(key, {"task_type": key[0], "maker": key[1], "reviewer": key[2], "chains": 0,
                                  "sent_back": 0, "merged": 0, "reworked": 0})
        r["chains"] += 1
        r["sent_back"] += verdict == "send_back"
        done = [i for i in ids if wi[i]["status"] in MERGED]
        if done:
            r["merged"] += 1
            r["reworked"] += bool(matches.get(max(done)))
    out = []
    for r in rows.values():
        r["sent_back_rate"] = round(r["sent_back"] / r["chains"], 4) if r["chains"] else None
        r["reworked_rate"] = round(r["reworked"] / r["merged"], 4) if r["merged"] else None
        out.append(r)
    out.sort(key=lambda r: (r["task_type"], r["maker"], r["reviewer"]))
    return {"rows": out, "chains": total, "used": used, "left_out": {k: v for k, v in left.items() if v}}


def wait_spans(rows, since, now):
    """Stretches of queue waiting from item_waits events, which record when an item's waiting reason changed
    (not how long it lasted). rows: one item's or many items' rows with item_id, ts, reason_code, task_type,
    status and updated, ordered by item_id, ts, id. Each reason lasts until the item's next row; the last row
    lasts until now while the item is still queued, else until the item's updated time (a cancelled item has no
    end row). A "started" row ends a wait and is not one. Yields (reason, task_type, start, end), cut at since."""
    by_item = defaultdict(list)
    for r in rows:
        by_item[r["item_id"]].append(r)
    for rs in by_item.values():
        for k, r in enumerate(rs):
            if r["reason_code"] == "started":
                continue
            end = rs[k + 1]["ts"] if k + 1 < len(rs) else (now if r["status"] == "queued" else r["updated"])
            lo = max(r["ts"], since)
            if end is None or end <= lo:
                continue
            yield r["reason_code"], r["task_type"], lo, end


def _local_day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def add_by_day(acc, start, end):
    """Add the hours from start to end to acc[day], split at local midnight."""
    while end > start:
        t = time.localtime(start)
        midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, 0, 0, 0, 0, 0, -1))
        cut = min(end, midnight if midnight > start else end)
        acc[_local_day(start)] += (cut - start) / 3600
        start = cut


def time_by_day(store, logs, since, now):
    """Where the time goes, per local day: queue wait hours by reason, worktree preparation hours (sessions.prep_s,
    on the day the session started), batch hours (start to end, or to now while running) and Unity run hours
    (logs/unity-runs.jsonl), and early: hours dependents ran before their prerequisites merged (batch.start_on_ready;
    the time restarts lost is the prerequisite_restart wait). {rows: [{day, waits: {reason: h}, prep, batch, unity,
    early}], reasons, totals}, newest first."""
    waits = defaultdict(lambda: defaultdict(float))
    rows = store.query(
        "SELECT q.item_id, q.ts, q.reason_code, w.task_type, w.status, w.updated FROM item_waits q "
        "JOIN work_items w ON w.id = q.item_id WHERE q.item_id IN (SELECT item_id FROM item_waits WHERE ts >= ?) "
        "ORDER BY q.item_id, q.ts, q.id", (since,))
    for code, _, a, b in wait_spans(rows, since, now):
        add_by_day(waits[code], a, b)
    prep, batch, unity = defaultdict(float), defaultdict(float), defaultdict(float)
    for r in store.query("SELECT started, prep_s FROM sessions WHERE started >= ? AND prep_s > 0", (since,)):
        prep[_local_day(r["started"])] += r["prep_s"] / 3600
    for r in store.query("SELECT started, ended, status FROM batches WHERE started IS NOT NULL "
                         "AND (ended >= ? OR ended IS NULL)", (since,)):
        end = r["ended"] or (now if r["status"] == "running" else None)
        if end:
            add_by_day(batch, max(r["started"], since), end)
    for r in unity_runs_read(logs, since) if logs else []:
        add_by_day(unity, max(float(r["start"]), since), float(r["end"]))
    early = defaultdict(float)              # dependents running before their prerequisites merged: the saving
    from .earlystart import early_saving
    for a, b in early_saving(store, since, now):
        add_by_day(early, a, b)
    reasons = sorted(waits, key=lambda c: -sum(waits[c].values()))
    days = sorted(set().union(prep, batch, unity, early, *waits.values()), reverse=True)
    r2 = lambda x: round(x, 3)
    out = [{"day": d, "waits": {c: r2(waits[c][d]) for c in reasons if waits[c].get(d)},
            "prep": r2(prep.get(d, 0)), "batch": r2(batch.get(d, 0)), "unity": r2(unity.get(d, 0)),
            "early": r2(early.get(d, 0))} for d in days]
    totals = {c: r2(sum(waits[c].values())) for c in reasons}
    totals.update(prep=r2(sum(prep.values())), batch=r2(sum(batch.values())), unity=r2(sum(unity.values())),
                  early=r2(sum(early.values())))
    return {"rows": out, "reasons": reasons, "totals": totals}


def measures(store, cfg, hours=168, now=None):
    """The nine Reports views over the last `hours`, as one JSON-ready dict. A value with no data is None, never 0."""
    now = time.time() if now is None else now
    logs = os.path.join(cfg.dir, "logs") if getattr(cfg, "dir", None) else ""
    if not hasattr(cfg, "get"):
        cfg = cfg.data
    hours = max(1, min(int(hours or 168), 24 * 3650))
    since = now - hours * 3600
    sess = store.query(
        "SELECT s.id, s.role, s.provider, s.model, s.effort, s.work_item_id, s.cost_usd, s.cost_est, s.prep, "
        "s.util_5h_first, s.util_5h_last, s.util_7d_first, s.util_7d_last, w.task_type, w.parent_id, w.status, "
        "w.tier_reason FROM sessions s LEFT JOIN work_items w ON w.id = s.work_item_id WHERE s.started >= ?", (since,))
    out = {"hours": hours, "limits": _limits(store)}

    # Chains of attempts, from every item (a retry may be of an item made before the range). A start is an item with
    # no parent; a first try is a start that merged with every later attempt a hiccup retry (as Engine.chain_costs).
    wi = {r["id"]: r for r in store.query("SELECT id, parent_id, status, tier_reason, created FROM work_items")}
    kids = defaultdict(list)
    for r in wi.values():
        if r["parent_id"] is not None:
            kids[r["parent_id"]].append(r["id"])

    def chain(root):
        ids, todo = [root], [root]
        while todo:
            for c in kids.get(todo.pop(), []):
                ids.append(c)
                todo.append(c)
        return ids

    def outcome(root):
        """(finished, first_try) of the chain started by item `root`: finished when the start's attempt is over
        (merged, or in FINAL_ITEM: a send-back counts), first try when a chain item merged and every attempt after
        the first was a hiccup retry."""
        ids = chain(root)
        merged = any(wi[i]["status"] in MERGED for i in ids)
        first = merged and all(str(wi[i]["tier_reason"] or "").startswith("infra retry") for i in ids if i != root)
        return merged or wi[root]["status"] in FINAL_ITEM or wi[max(ids)]["status"] in FINAL_ITEM, first

    # 1. How far the account's five-hour window rose while a session ran (last reading less first; a reading that
    # fell means the window reset, so the last reading is the rise), by task type and model. The reading is the
    # whole account's, so parallel sessions share each other's rise: a mean and a median, never a sum. A session
    # without both readings is left out.
    g = {}
    for s in sess:
        if s["role"] not in ("implementer", "report", "reviewer") and s["task_type"] is None:
            continue
        k = (s["task_type"] or s["role"], s["provider"], s["model"])
        r = g.setdefault(k, {"task_type": k[0], "provider": k[1], "model": k[2], "sessions": 0, "_u": []})
        r["sessions"] += 1
        a, b = s["util_5h_first"], s["util_5h_last"]
        if a is not None and b is not None:         # no first reading: the whole account's level is not this session's
            r["_u"].append(100 * (b - a if b >= a else b))
    rows = []
    for r in g.values():
        u = r.pop("_u")
        r["with_data"] = len(u)
        r["mean_pct"] = _mean(u, 2)
        r["median_pct"] = round(_median(u), 2) if u else None
        rows.append(r)
    out["five_hour"] = sorted(rows, key=lambda r: (-(r["mean_pct"] or 0), str(r["task_type"]), str(r["model"])))

    # 2. Effort: task type, model, effort. First try as in Engine.chain_costs, over the finished starts (no
    # parent) whose first attempt used this model and effort: the chain merged and every later attempt was a hiccup
    # retry. Cost per landed item is spend over the merged items, priced sessions only.
    g = {}
    for s in sess:
        if s["role"] != "implementer" or s["work_item_id"] is None:
            continue
        k = (s["task_type"], s["model"], _effort_key(s["effort"]))
        r = g.setdefault(k, {"task_type": k[0], "model": k[1], "effort": k[2], "sessions": 0, "unpriced": 0,
                             "_items": set(), "_merged": set(), "_starts": set(), "cost": 0.0})
        r["sessions"] += 1
        r["_items"].add(s["work_item_id"])
        if s["status"] in MERGED:
            r["_merged"].add(s["work_item_id"])
        if s["parent_id"] is None:
            r["_starts"].add(s["work_item_id"])
        if s["cost_usd"] is None:
            r["unpriced"] += 1
        else:
            r["cost"] += s["cost_usd"]
    rows = []
    for r in g.values():
        items, merged, starts = r.pop("_items"), r.pop("_merged"), r.pop("_starts")
        res = [outcome(i) for i in starts if i in wi]
        done = [f for fin, f in res if fin]
        r["items"], r["merged"] = len(items), len(merged)
        r["finished_starts"], r["first_try"] = len(done), sum(done)
        r["first_try_rate"] = round(sum(done) / len(done), 4) if done else None
        r["cost"] = round(r["cost"], 4)
        r["cost_per_landed"] = round(r["cost"] / len(merged), 4) if merged and r["unpriced"] < r["sessions"] else None
        rows.append(r)
    out["effort"] = sorted(rows, key=lambda r: (str(r["task_type"]), str(r["model"]), r["effort"]))

    # 3. Estimated cost: sessions the CLI gave no cost for, at the shipped list prices. Never added to cost_usd.
    g = {}
    for s in sess:
        if s["cost_usd"] is not None or s["cost_est"] is None:
            continue
        r = g.setdefault((s["provider"], s["model"]), {"provider": s["provider"], "model": s["model"],
                                                       "sessions": 0, "cost_est": 0.0})
        r["sessions"] += 1
        r["cost_est"] += s["cost_est"]
    rows = []
    for (p, m), r in sorted(g.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        price, date = _est_price(cfg, p, m)
        r["cost_est"] = round(r["cost_est"], 4)
        r["prices_date"] = date or ""
        r["price"] = {k: price.get(k) for k in PRICE_KEYS} if price else None
        rows.append(r)
    out["estimates"] = rows

    # 4. Worktree preparation: how each start got its worktree, and the median seconds per step.
    how = {}
    steps = defaultdict(list)
    failed = 0
    seen = 0
    for s in sess:
        if not s["prep"]:
            continue
        try:
            wt = (json.loads(s["prep"]) or {}).get("wt_start")
        except ValueError:
            continue
        if not isinstance(wt, dict):
            continue
        seen += 1
        how[wt.get("how") or "unknown"] = how.get(wt.get("how") or "unknown", 0) + 1
        if wt.get("why"):
            failed += 1
        for st_ in PREP_STEPS:
            v = _num(wt.get(st_))
            if v is not None:
                steps[st_].append(v)
    out["prep"] = {"starts": seen, "how": how, "reuse_failed": failed,
                   "median_s": {k: round(_median(v), 2) for k, v in steps.items()},
                   "steps_run": {k: len(v) for k, v in steps.items()}} if seen else None

    # 5. Queue waits: hours between a reason code's row and the next row of the item. The wait that ends in
    # "started" is counted; an item cancelled while waiting has no end row and ends at its updated time.
    waits = store.query(
        "SELECT q.item_id, q.ts, q.reason_code, w.task_type, w.status, w.updated FROM item_waits q "
        "JOIN work_items w ON w.id = q.item_id WHERE q.item_id IN (SELECT item_id FROM item_waits WHERE ts >= ?) "
        "ORDER BY q.item_id, q.ts, q.id", (since,))
    hrs = {}
    for code, ttype, lo, end in wait_spans(waits, since, now):
        hrs[(code, ttype)] = hrs.get((code, ttype), 0.0) + (end - lo) / 3600
    out["days"] = time_by_day(store, logs, since, now)
    out["waits"] = sorted(({"reason": c, "task_type": t, "hours": round(h, 3)} for (c, t), h in hrs.items()),
                          key=lambda r: (-r["hours"], r["reason"], str(r["task_type"])))

    # 6. Goal runs, one line each, newest first.
    out["goals"] = store.query(
        "SELECT id, started, ended, substr(goal, 1, 200) goal, epic, state, why, waves, items_planned, items_merged, items_cancelled, "
        "came_back, sessions, tokens, cost_usd, cost_est, unpriced, hours_elapsed, hours_owner, open_findings, est "
        "FROM goal_runs WHERE started >= ? ORDER BY started DESC", (since,))

    # 7. Planner-raised starts against default starts: a chain's root item with a tier reason (the planner's own
    # words) against one without. Evidence only: the page gives no advice from it.
    spent = defaultdict(float)
    unp = defaultdict(int)
    for r in store.query("SELECT work_item_id, SUM(cost_usd) c, SUM(cost_usd IS NULL) u FROM sessions "
                         "WHERE work_item_id IS NOT NULL AND started >= ? GROUP BY work_item_id", (since,)):
        spent[r["work_item_id"]] = r["c"] or 0.0
        unp[r["work_item_id"]] = r["u"] or 0
    grp = {"raised": {"starts": 0, "merged": 0, "first_try": 0, "dropped": 0, "cost": 0.0, "unpriced": 0},
           "default": {"starts": 0, "merged": 0, "first_try": 0, "dropped": 0, "cost": 0.0, "unpriced": 0}}
    for rid, root in wi.items():
        if root["parent_id"] is not None or root["created"] < since:
            continue                                # a start is an item with no parent, made in the range
        if str(root["tier_reason"] or "").startswith("user override"):
            continue                                # a tier the owner chose is neither a planner raise nor a default
        g_ = grp["raised" if str(root["tier_reason"] or "").strip() else "default"]
        ids = chain(rid)
        g_["starts"] += 1
        g_["cost"] += sum(spent[i] for i in ids)
        g_["unpriced"] += sum(unp[i] for i in ids)
        fin, first = outcome(rid)
        if any(wi[i]["status"] in MERGED for i in ids):
            g_["merged"] += 1
            g_["first_try"] += first
        elif wi[max(ids)]["status"] in FINAL_ITEM:
            g_["dropped"] += 1
    for g_ in grp.values():
        done = g_["merged"] + g_["dropped"]
        g_["first_try_rate"] = round(g_["first_try"] / done, 4) if done else None
        g_["cost"] = round(g_["cost"], 4)
    out["raises"] = grp

    # 8. What became of the FINDING and IDEA lines of report-type items, by task type and model. Read only, from the
    # ledger, and only here: Reports asks for it, a poll does not.
    out["findings"] = report_outcomes(store, cfg, since)

    # 9. Send-backs and rework by maker model and reviewer model, from the first review of each chain. Evidence only.
    out["maker_reviewer"] = maker_reviewer(store, since, cfg)
    return out
