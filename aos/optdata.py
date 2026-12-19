"""Fields the model optimizer reads on top of Engine.optimize_data: diff size, time spent waiting in each
status, turns and rate limits, rework (later fixes to a merged change), estimated cost for sessions a
provider did not price, and bootstrap comparisons of the tiers. enrich() adds them to the data dict in place."""
import bisect
import json
import random
import re
import time
from collections import defaultdict

from .status import MERGED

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
    p = _as_price(own.get(model)) if isinstance(own, dict) else None
    if p:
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


def enrich(store, cfg, data, now=None, came_back=True):
    """Add the optimizer's extra fields to data (item_attempts, chains_by_start, unpriced_by_model,
    tier_comparisons, drift) and return it. cfg is a dict, or an aos.config.Config (its .data is used)."""
    now = time.time() if now is None else now
    if not hasattr(cfg, "get"):
        cfg = cfg.data
    opt = cfg.get("optimizer") or {}
    days = _num(opt.get("rework_days")) or 7
    types = opt.get("rework_types")
    types = {str(t) for t in types} if isinstance(types, list) else {"bugfix", "debugging"}

    works = {r["id"]: r for r in store.query(
        "SELECT id, parent_id, title, description, task_type, status, created, ended, diff_added, diff_removed, "
        "diff_files, review_kind FROM work_items")}
    hist = defaultdict(list)
    for r in store.query("SELECT item_id, ts, status FROM item_status ORDER BY ts, id"):
        hist[r["item_id"]].append((r["ts"], r["status"]))
    sessions = store.query(
        "SELECT id, role, work_item_id, about_item, provider, model, started, cost_usd, turns, rate_limits, "
        "touched, tok_in, tok_cache_read, tok_cache_write, tok_out FROM sessions")
    rows = data.get("item_attempts") or []
    attempts = {r["id"]: r for r in rows}

    root_of = {}
    for iid in works:
        cur, seen = iid, set()
        while works[cur]["parent_id"] in works and cur not in seen:
            seen.add(cur)
            cur = works[cur]["parent_id"]
        root_of[iid] = cur
    members = defaultdict(list)
    for iid, r in root_of.items():
        members[r].append(iid)

    price_cache = {}

    def price_of(p, m):
        if (p, m) not in price_cache:
            price_cache[(p, m)] = _price(cfg, p, m)
        return price_cache[(p, m)]

    def estimate(s):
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

    def merge_time(iid):
        for ts, st in hist.get(iid, []):
            if st == "merged":
                return ts
        return (works.get(iid) or {}).get("ended")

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

    # Rework: a later item R that reworks a merged item M, after M merged, within rework_days of it, outside
    # M's chain, of a rework task type or naming #M, and touching a file M's implementers touched.
    order = sorted(works, key=lambda i: (works[i]["created"], i))
    created = [works[i]["created"] for i in order]
    window = days * DAY
    matches = defaultdict(list)         # merged item -> the later items that reworked it
    for m in works:
        if works[m]["status"] not in MERGED:
            continue
        mt = merge_time(m)
        if mt is None:
            continue
        lo = bisect.bisect_right(created, mt)
        hi = bisect.bisect_right(created, mt + window)
        for r in order[lo:hi]:
            if r == m or root_of[r] == root_of[m] or not (impl_files[r] & impl_files[m]):
                continue
            if works[r]["task_type"] in types or _mentions(works[r], m):
                matches[m].append(r)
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

    class _Db:
        execute = staticmethod(store.query)
    block = drift.optimizer_block(_Db(), cfg, now)
    shown = (data.get("settings") or {}).get("task_types") or {}
    for row in block["types"]:
        name = row["task_type"]
        notes = ((cfg.get("task_types") or {}).get(name) or {}).get("plan_notes")
        if name in shown and notes and "evidence" not in row:
            shown[name] = {**shown[name], "plan_notes": notes}
    rest = dict(data)                               # first in the file: a text provider's copy is cut at the end
    data.clear()
    data.update({"drift": block}, **rest)
