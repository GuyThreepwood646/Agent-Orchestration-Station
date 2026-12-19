"""Asked and delivered: landed work that came back. A landed first item came back when a later item had to
make its own request true. Two figures, never added together:

- Named by the planner: a later item whose `corrects` field names an attempt of the landed chain. No window,
  no task-type filter on the later item.
- Likely: a later item whose text names the chain by #id and touches a file its implementers touched (or whose
  title names the landed item). Estimated; about 2 in 3 were right in a hand check. Tests, runs, playtests and
  other checks are never links; neither are status-only items. Within 7 days of the landing.

Reads the project's state.db through its own read-only connection. Writes nothing.
"""
import json
import os
import re
import sqlite3
import time
from collections import defaultdict

from . import optdata

DAY = 86400
LANDED = ("merged", "applied", "reported")      # landed: merged, applied or reported
CHECK = {"integration-check", "playtest", "triage", "scene-check", "visual-check", "feature-review",
         "pillar-review", "code-review", "survey", "research", "unity-editor"}
STATUS_ONLY = ("trivial", "docs")               # status edits and write-ups: they update records, not requests
JUDGE_AFTER = 1 * DAY                            # a landed item is old enough to judge after 1 day
LINK_WINDOW = 7 * DAY                            # a likely link's later item comes within 7 days of the landing
NAMED = re.compile(r"(?<![\w#])#(\d+)(?![\w]|\.\d)")   # a bare #id: not #id.2 (a retry) or a longer word
TOP_REPEATS = 5
TOP_CHANGES = 5
# For the optimizer: a type with fewer judged items shows no rate, so it cannot be acted on.
MIN_JUDGED = 20
TOP_REQUESTS = 10
HIT_RATE = "estimated; about 2 in 3 of these links were right in a hand check"


def _list(x):
    if isinstance(x, list):
        return x
    try:
        v = json.loads(x or "[]")
    except (TypeError, ValueError):
        return []
    return v if isinstance(v, list) else []


def _strip(desc):
    return re.split(r"\n\n## (?:Previous attempt|Your question)", desc or "")[0].strip()


def _norm(path):
    return str(path).replace("\\", "/")


def _scan(db, now):
    """Chains, each chain's landed attempt, and the links into each chain: {root: {later id: "named" or
    "likely"}}. A later item that names the chain in corrects is "named"; otherwise the text rule applies."""
    cols = {r["name"] for r in db.execute("PRAGMA table_info(work_items)")}
    has_corrects = "corrects" in cols
    its = {r["id"]: dict(r) for r in db.execute("SELECT * FROM work_items")}
    touched = defaultdict(set)      # item -> files its implementer sessions touched
    for r in db.execute("SELECT work_item_id, touched FROM sessions WHERE role='implementer' AND work_item_id IS NOT NULL"):
        touched[r["work_item_id"]].update(_norm(p) for p in _list(r["touched"]))

    def root(i):
        seen = set()
        while its[i]["parent_id"] in its and i not in seen:
            seen.add(i)
            i = its[i]["parent_id"]
        return i

    chain = defaultdict(list)
    for i in sorted(its):
        chain[root(i)].append(i)
    root_of = {i: root(i) for i in its}

    def chain_files(r):
        return {f for i in chain[r] for f in touched[i]}

    # The landed attempt of each chain: its last landed item. A check is never a landed change.
    final = {}
    for r, ids in chain.items():
        if its[r]["task_type"] in CHECK:
            continue
        ok = [i for i in ids if its[i]["status"] in LANDED]
        if ok:
            final[r] = ok[-1]

    # Named: any item whose corrects field names an attempt of a chain (any attempt; no window, no type filter).
    named = defaultdict(set)
    if has_corrects:
        for w in its:
            for c in _list(its[w].get("corrects")):
                if c in its and root_of[c] != root_of[w]:
                    named[root_of[c]].add(w)

    # Likely: the text rule, for later first items that do not name the chain themselves.
    later = [w for w in sorted(its) if its[w]["parent_id"] is None and its[w]["status"] != "cancelled"
             and its[w]["task_type"] not in CHECK and its[w]["task_type"] not in STATUS_ONLY]
    named_of = {w: set(NAMED.findall(its[w]["title"] + "\n" + _strip(its[w]["description"]))) for w in later}
    files_of = {w: chain_files(w) for w in later}
    # Named in the title or the first 300 characters: where a request says what it acts on.
    opening_of = {w: set(NAMED.findall(its[w]["title"] + "\n" + _strip(its[w]["description"])[:300])) for w in later}
    links = defaultdict(dict)
    for r, f in final.items():
        for w in named[r]:
            links[r][w] = "named"
        end = its[f]["ended"] or its[f]["updated"]
        ids = {str(i) for i in chain[r]}
        mine = chain_files(r)
        for w in later:
            if w in links[r] or w <= f or root_of[w] == r or not (end <= its[w]["created"] <= end + LINK_WINDOW):
                continue
            if named_of[w] & ids and (files_of[w] & mine or f"#{f}" in its[w]["title"]) and (
                    its[w]["task_type"] == its[f]["task_type"] or opening_of[w] & ids):
                links[r][w] = "likely"
    return its, chain, final, links, has_corrects


def _judged(its, final, now):
    """Only landed items old enough to judge are counted: JUDGE_AFTER after the landing."""
    return {r: f for r, f in final.items() if now - (its[f]["ended"] or its[f]["updated"]) >= JUDGE_AFTER}


def _by_type(its, roots):
    out = defaultdict(list)
    for r in roots:
        out[its[r]["task_type"]].append(r)
    return sorted(out.items())


def _count(roots, links):
    """A chain counts once: named if any link is, else likely. The two are never added together."""
    out = {"landed": len(roots), "named": 0, "likely": 0}
    for r in roots:
        kinds = set(links.get(r, {}).values())
        if kinds:
            out["named" if "named" in kinds else "likely"] += 1
    return out


def _changes(db, its):
    """The latest pass marks the orchestrator rewrote."""
    if not list(db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='request_changes'")):
        return []
    out = []
    for c in db.execute("SELECT root_id, field, before, after, who, why FROM request_changes "
                        "WHERE who='orchestrator' AND field='pass_mark' ORDER BY id DESC LIMIT ?", (TOP_CHANGES,)):
        it = its.get(c["root_id"]) or {}
        out.append({"root_id": c["root_id"], "title": it.get("title", "")[:90], "task_type": it.get("task_type", ""),
                    "before": (c["before"] or "")[:200], "after": (c["after"] or "")[:200],
                    "why": (c["why"] or "")[:200]})
    return out


def _request(it):
    """The first request in one line: the frozen copy where there is one, else the row."""
    try:
        asked = json.loads(it.get("asked") or "{}")
    except (TypeError, ValueError):
        asked = {}
    text = f"{asked.get('title') or it['title']}: {_strip(asked.get('description') or it['description'])}"
    return " ".join(text.split())[:200]


class StoreDb:
    """A Store seen as the connection this module reads."""
    def __init__(self, store):
        self.execute = store.query


def type_counts(db, now=None):
    """{task type: {landed, named, likely}} over the judged items: what a suggestion is measured against."""
    its, _, final, links, _ = _scan(db, time.time() if now is None else now)
    judged = _judged(its, final, time.time() if now is None else now)
    return {name: _count(roots, links) for name, roots in _by_type(its, judged)}


def optimizer_block(db, cfg, now=None):
    """The came-back figures the model optimizer reads, per task type and starting tier. A type with fewer than
    MIN_JUDGED judged items says "too few" and carries no figure that could be read as a rate."""
    now = time.time() if now is None else now
    its, chain, final, links, _ = _scan(db, now)
    judged = _judged(its, final, now)
    by_item = _rework_costs(db, cfg)
    cost = {r: sum(by_item.get(i, 0.0) for i in chain[r]) for r in judged}
    types, enough = [], set()
    for name, roots in _by_type(its, judged):
        if len(roots) < MIN_JUDGED:
            types.append({"task_type": name, "landed": len(roots), "evidence": "too few"})
            continue
        enough.update(roots)
        row = {"task_type": name, **_count(roots, links)}
        row["named_rate"] = round(row["named"] / row["landed"], 2)
        row["likely_rate"] = round(row["likely"] / row["landed"], 2)
        row["corrections_cost"] = round(sum(cost[r] for r in roots), 2)
        tiers = defaultdict(list)
        for r in roots:                             # the tier the chain started on
            tiers[its[r].get("tier") or ""].append(r)
        row["by_starting_tier"] = [{"tier": t, **_count(rs, links), "corrections_cost": round(sum(cost[r] for r in rs), 2)}
                                   for t, rs in sorted(tiers.items())]
        types.append(row)
    worst = sorted((r for r in enough if links.get(r)), key=lambda r: (-len(links[r]), r))[:TOP_REQUESTS]
    return {
        "meaning": "Landed first items that a later item had to redo. named: the planner said so. likely: "
                   + HIT_RATE + ". Never add the two. corrections_cost comes from the rework rule, not from these links.",
        "types": types,
        "most_corrected": [{"item": r, "task_type": its[r]["task_type"], "request": _request(its[r]),
                            "named": sorted(w for w, k in links[r].items() if k == "named"),
                            "likely": sorted(w for w, k in links[r].items() if k == "likely")} for r in worst],
        "pass_marks_changed": _changes(db, its),
    }


def analyse(db, now=None):
    """The figures for one database connection (rows as sqlite3.Row). Returns a dict for the Reports page."""
    now = time.time() if now is None else now
    its, chain, final, links, has_corrects = _scan(db, now)
    judged = _judged(its, final, now)
    pending = sum(1 for r, f in final.items() if r not in judged)   # landed in the last day, not counted yet
    rows = [{"task_type": name, **_count(roots, links)} for name, roots in _by_type(its, judged)]
    total = {k: sum(r[k] for r in rows) for k in ("landed", "named", "likely")}

    # Corrected more than once: judged chains with two or more links.
    repeats = []
    for r, ls in links.items():
        if r in judged and len(ls) >= 2:
            repeats.append({"item": r, "title": its[r]["title"][:90], "task_type": its[r]["task_type"],
                            "later": sorted(ls)})
    repeats.sort(key=lambda x: (-len(x["later"]), x["item"]))

    return {"total": total, "pending": pending, "by_type": rows, "repeats": repeats[:TOP_REPEATS], "changed": _changes(db, its),
            "field": has_corrects, "hit_rate": HIT_RATE,
            "meaning": ("Landed work that a later item had to redo to make the first request true. A project "
                        "that checks more finds more.")}


def report(db_path, cfg, now=None):
    """The Reports section, from a read-only connection to the project's state.db (no copy, no lock)."""
    db = sqlite3.connect(f"file:{db_path.replace(os.sep, '/')}?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        out = analyse(db, now)
        cost = _corrections_cost(db, cfg)
    finally:
        db.close()
    for row in out["by_type"]:
        row["cost"] = round(cost.get(row["task_type"], 0.0), 6)
    return out


def _corrections_cost(db, cfg):
    """Cost of the later items that reworked each type's landed work."""
    task = {r["id"]: r["task_type"] for r in db.execute("SELECT id, task_type FROM work_items")}
    out = defaultdict(float)
    for i, cost in _rework_costs(db, cfg).items():
        if i in task:
            out[task[i]] += cost
    return out


def _rework_costs(db, cfg):
    """Cost of the later items that reworked each merged item, from optdata.enrich (its rework rule)."""
    class _Q:
        def query(self, sql, args=()):
            return [dict(r) for r in db.execute(sql, args)]
    spent = {r["work_item_id"]: r["c"] for r in db.execute(
        "SELECT work_item_id, SUM(cost_usd) c FROM sessions WHERE work_item_id IS NOT NULL GROUP BY work_item_id")}
    rows = [{"id": i["id"], "all_in_cost": spent.get(i["id"]) or 0.0}
            for i in db.execute("SELECT id FROM work_items")]
    data = optdata.enrich(_Q(), cfg, {"item_attempts": rows}, came_back=False)
    return {row["id"]: row.get("rework_cost") or 0.0 for row in data.get("item_attempts") or []}
