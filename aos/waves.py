"""How a wave ran, measured from the store, and whether a plan's items queue behind one one-at-a-time item. A wave is
the items one plan made (work_items.plan_id): with or without a goal run. An item and its later attempts count as one."""
import re

from .status import IN_FLIGHT


def one_at_a_time(task_types, lane_name, lane_count=None):
    """{task type: the types it takes turns with, itself included, as text} for the types that run one at a time: those
    of a lane with one folder (lane_count(lane) is 1, or no lane_count), or another type with max_running 1."""
    lanes = {}
    for k in task_types:
        if lane_name(k) and (lane_count is None or lane_count(lane_name(k)) == 1):
            lanes.setdefault(lane_name(k), []).append(k)
    out = {k: k for k, v in task_types.items() if v.get("max_running") == 1 and not lane_name(k)}
    out.update({k: ", ".join(names) + (" (one lane)" if len(names) > 1 else "") for names in lanes.values() for k in names})
    return out


def behind(deps, target):
    """The keys of deps ({key: the keys it depends on}) that depend on target, directly or through others."""
    out, grew = set(), True
    while grew:
        new = {k for k, ds in deps.items() if k not in out and k != target and any(d == target or d in out for d in ds)}
        out, grew = out | new, bool(new)
    return out


def _time(seconds):
    return f"{seconds / 3600:.1f} h" if seconds >= 3600 else f"{seconds / 60:.0f} min"


def _longest_chain(deps, start, end):
    """The ids of the longest dependency chain, first to last; the longer elapsed one of two as long."""
    best = {}

    def path(i, above=()):
        if i not in best:
            before = [path(d, above + (i,)) for d in deps[i] if d not in above and d != i]
            best[i] = max(before, key=lambda p: (len(p), -start[p[0]]), default=[]) + [i]
        return best[i]
    return max((path(i) for i in deps), key=lambda p: (len(p), end[p[-1]] - start[p[0]]))


def last_wave_lines(store, single):
    """What the last settled wave measured, as text for the plan request, or "" when there is none or its times are not
    all known. Settled: nothing of it is in flight. Last: its last implementer session ended latest. A wave where only one
    item ran is passed over. single: one_at_a_time()."""
    waves = store.query(
        "SELECT w.plan_id p, MIN(s.started) a, MAX(s.ended) b, SUM(s.started IS NULL OR s.ended IS NULL) gaps "
        "FROM sessions s JOIN work_items w ON w.id=s.work_item_id WHERE s.role='implementer' AND w.plan_id<>'' "
        f"AND w.plan_id NOT IN (SELECT plan_id FROM work_items WHERE archived=0 AND status IN {IN_FLIGHT}) "
        "GROUP BY w.plan_id ORDER BY b DESC")
    for wave in waves:
        rows = {r["id"]: r for r in store.query(
            "SELECT id, parent_id, task_type, depends_on, created, ended FROM work_items WHERE plan_id=? ORDER BY id",
            (wave["p"],))}
        root = {}
        for i, r in rows.items():               # a later attempt has a higher id than the one before it
            root[i] = root.get(r["parent_id"], i)
        ses = store.query("SELECT work_item_id i, started a, ended b FROM sessions WHERE role='implementer' AND "
                          "work_item_id IN (SELECT id FROM work_items WHERE plan_id=?)", (wave["p"],))
        ran = {root[s["i"]] for s in ses}
        if len(ran) > 1:
            break
    else:
        return ""
    if wave["gaps"] or wave["b"] <= wave["a"] or any(r["ended"] is None for i, r in rows.items() if root[i] in ran):
        return ""
    a, b = wave["a"], wave["b"]
    span = b - a
    own = sum(s["b"] - s["a"] for s in ses) / span
    every = store.query("SELECT SUM(MIN(COALESCE(ended, ?), ?) - MAX(started, ?)) t FROM sessions WHERE role='implementer' "
                        "AND started < ? AND (ended IS NULL OR ended > ?)", (b, b, a, b, a))[0]["t"] / span
    start = {i: min(s["a"] for s in ses if root[s["i"]] == i) for i in ran}
    end = {i: max(r["ended"] for k, r in rows.items() if root[k] == i) for i in ran}
    needs = {i: set() for i in ran}
    for i, r in rows.items():
        if root[i] in ran:
            needs[root[i]] |= {root.get(int(d), int(d)) for d in r["depends_on"]} - {root[i]}
    chain = _longest_chain({i: [d for d in ds if d in ran] for i, ds in needs.items()}, start, end)
    out = [f"How the last settled wave ran (#{min(rows)} to #{max(root.values())}, {len(ran)} items ran, {_time(span)}):",
           f"- Implementer sessions at once, on average: {every:.1f}, of which this wave's own {own:.1f}.",
           "- Longest dependency chain: " + (
               f"{len(chain)} items ({' > '.join(f'#{i}' for i in chain)}), {_time(end[chain[-1]] - start[chain[0]])} "
               "from first start to last finish." if len(chain) > 1 else "none, no item waited for another of the wave.")]
    turns = _turns(store, single, rows, root, ran, needs)
    return "\n".join(out + ([f"- One at a time: {turns}."] if turns else []))


def _turns(store, single, rows, root, ran, needs):
    """The queue of each group of one-at-a-time types the wave used or waited for, or "" when there was none or an
    attempt's waits were not recorded."""
    waits = {}
    for w in store.query("SELECT item_id i, ts, reason_code c FROM item_waits WHERE item_id IN "
                         f"({','.join('?' * len(rows))}) ORDER BY id", tuple(rows)):
        waits.setdefault(w["i"], []).append(w)
    planned = min(r["created"] for r in rows.values())
    # Earlier work the wave's items name: it held them only if it was not finished when the wave was planned.
    outside = {d: store.get("work_items", d) for ds in needs.values() for d in ds if d not in rows}
    out = []
    for group in dict.fromkeys(single.values()):
        mine = [i for i, r in rows.items() if root[i] in ran and single.get(r["task_type"]) == group]
        if any(waits.get(i, [{"c": ""}])[-1]["c"] != "started" for i in mine):
            return ""
        lanes = {root[i] for i in mine} | {d for d, r in outside.items() if r and single.get(r["task_type"]) == group
                                           and (r["ended"] is None or r["ended"] > planned)}
        held = set().union(*(behind(needs, d) for d in lanes))
        if not lanes:
            continue
        waited = sum(n["ts"] - w["ts"] for i in mine for w, n in zip(waits[i], waits[i][1:]) if w["c"] in ("lane", "max_running"))
        out.append(f"{group}: {len({root[i] for i in mine})} item(s), {_time(waited)} waiting for their turn, "
                   f"{len(held)} of the {len(ran)} items behind one of these runs")
    return "; ".join(out)


def held_by_one(items, single, going, task_type, earlier=None):
    """(how many of a parsed plan's items wait for it, its title, its group) for the one-at-a-time item, planned or in
    flight, that most of them wait for, directly or through others. None when none waits for one. going: {id: row} of the
    work in flight. task_type(item) is the type a planned item gets. earlier: {id: the attempt at it now in flight}."""
    def key(n):
        return f"#{(earlier or {}).get(int(n), int(n))}"

    planned = {i: w for i, w in enumerate(items) if isinstance(w, dict)}
    title = {str(r["title"]).strip().lower(): f"#{n}" for n, r in going.items()}
    title.update({str(w.get("title", "untitled"))[:200].strip().lower(): i for i, w in planned.items()})
    deps = {f"#{n}": {key(d) for d in r["depends_on"]} for n, r in going.items()}
    for i, w in planned.items():
        refs = [str(d).strip() for d in w.get("depends_on") or []]
        deps[i] = {key(r.lstrip("#")) if re.fullmatch(r"#?\d+", r) else title.get(r.lower()) for r in refs}
    runs = {i: (str(w.get("title", "untitled"))[:200], single.get(task_type(w))) for i, w in planned.items()}
    runs.update({f"#{n}": (f"#{n} {r['title']}", single.get(r["task_type"])) for n, r in going.items()})
    found = [(sum(1 for k in behind(deps, i) if k in planned), name, group) for i, (name, group) in runs.items() if group]
    best = max(found, key=lambda f: f[0], default=(0,))
    return best if best[0] else None
