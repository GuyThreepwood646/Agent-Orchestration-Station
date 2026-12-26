"""Whether an item's own pass mark can be met with its files and its type's tools, checked before it starts.

An item says so itself, in fields: settled_by (one entry per pass-mark condition: how it is shown), limits (what the
item may not do) and if_blocked (what to do when the work turns out not to be possible). The functions at the top
decide from those fields and never from the wording of a condition. cannot() is the only one that holds an item; asks()
only gives the planner lines for its one resend.

CanMeetMixin is the engine's side: the plan and consult checks, the hold on a queued item, its Needs you card (Fix it,
Start as it is, Cancel) and the consult behind Fix it.

What is stored: kv canmeet_ok:<item id>, the problems you let that item and its later attempts start with; kv
canmeet_said:<item id>, what the orchestrator said when it could not or would not fix it, shown on the card.
"""
import contextlib
import json
import re
import threading

from . import providers
from .abilities import LABELS
from .status import DEP_DONE, SETTLED_ITEM, gave_up

HOLD = "its pass mark cannot be met: "
HOLD_END = " (Needs you)"
LEFT = ", which could not be done"
AWAY_CANNOT_MEET = 2        # consults about one item and its later attempts that Work without me may start
_pass = threading.local()   # what this thread read for the pass it is in: {engine: _Pass}
BY = ("read", "run", "item", "later")
LATER = "unity"             # the only run whose unmade checks AOS carries to a later session (aos/openchecks.py)
# What a run may need, as a planner names it: the sheet's own abilities and what a type or item may be granted.
WITH = (*LABELS, "web", "gpu", "service")
SAYS = {"unity": "Unity", "vgac": "VGAC", "packages": "to add or remove packages", "look": "to judge pictures",
        "browser": "a local page in a browser", "orphans": "the unused-code scan", "web": "the web", "gpu": "a GPU",
        "service": "a local service"}
CHANGED_SECTION = "\n\n## The item was changed\n"

# Files that hold what a run found, not what makes it pass.
OUTPUT_FILE = re.compile(r"\.(md|txt|log|csv|tsv|json|jsonl|png|jpe?g|gif|webp|html?|pdf)(\.meta|\*)?$|"
                         r"(^|/)[^/]*(evidence|artifacts|reports?|logs?|results|screenshots|captures|telemetry)[^/]*/", re.I)
CODE_FILE = re.compile(r"\.(py|cs|js|ts|tsx|jsx|go|rs|java|kt|cpp|c|h|swift|rb|php|sh|ps1)\*?$", re.I)
MARKER = re.compile(r"(?:^|(?<=\s))(\d{1,2})[.)]\s+")


def conditions(pass_mark):
    """The conditions of a pass mark: its numbered parts (1. 2. 3. in order, on lines of their own or not), else its
    lines. Text before the first number belongs to it."""
    text = (pass_mark or "").strip()
    cuts, want = [], 1
    for m in MARKER.finditer(text):
        if int(m.group(1)) == want:
            cuts.append(m)
            want += 1
    if len(cuts) < 2:
        return [ln.strip() for ln in text.splitlines() if ln.strip()]
    ends = [c.start() for c in cuts[1:]] + [len(text)]
    out = [text[c.end():e].strip() for c, e in zip(cuts, ends)]
    out[0] = (text[:cuts[0].start()].strip() + " " + out[0]).strip()
    return out


def expected(pass_mark, by):
    """How many settled_by entries to ask for. One sentence or line may hold several conditions, so any number will do."""
    n = len(conditions(pass_mark))
    return len(by) if n == 1 and by else n


def texts(raw):
    """A list of short texts from a list or from lines."""
    raw = raw.splitlines() if isinstance(raw, str) else raw if isinstance(raw, list) else []
    return [str(x).strip()[:500] for x in raw if str(x).strip()][:20]


def settled(raw):
    """settled_by as it is stored: [{"by", "with", "changes"}], one per condition in order. An entry may be a line of
    text, as the page sends it: "read", "read: a.md, b.md", "run: unity", "later: unity", "item: #12"."""
    raw = raw.splitlines() if isinstance(raw, str) else raw if isinstance(raw, list) else []
    out = []
    for x in raw[:30]:
        if isinstance(x, str):
            if not x.strip():
                continue
            by, _, rest = x.strip().partition(":")
            by = re.sub(r"^\d+[.)]\s*", "", by).strip().lower()
            x = {"by": by, "changes": rest.split(",")} if by == "read" else {"by": by, "with": rest}
        elif not isinstance(x, dict):
            x = {}
        with_ = x.get("with")
        row = {"by": str(x.get("by") or "").strip().lower()[:20],
               "with": "" if with_ is None else str(with_).strip()[:200],
               "changes": [str(c).strip()[:300] for c in x["changes"] if str(c).strip()][:20]
               if isinstance(x.get("changes"), list) else []}
        if row["by"] in ("run", "later"):
            row["with"] = row["with"].lower()
        out.append(row)
    return out


def cannot(item, can, tier, owned, link):
    """[(condition number, why)] for each condition the item cannot meet as it declares it. can: what its type may do
    (abilities.Sheet.can, with "gpu" and "services" including what the item was granted, "text" when its tier runs
    no tools, and "later" when a check left to a later Unity run gets one). owned(path): whether the item may change it. link(name): why another item cannot settle it, or ""."""
    out = []
    kind = item["task_type"]
    for n, s in enumerate(item["settled_by"], 1):
        need = s["with"]
        if s["by"] == "item":
            why = link(need) if need else ""
            if why:
                out.append((n, why))
            continue
        if s["by"] == "later" and need == LATER and not can["later"]:
            out.append((n, "it is left to a later Unity run, and nothing here runs Unity"))
        elif s["by"] == "run" and need in WITH:
            if can.get("text"):
                out.append((n, f"it needs {SAYS[need]}, and the {tier} tier of {kind} only writes text"))
            elif need == "web" and tier not in can["web"]:
                out.append((n, f"it needs {SAYS[need]}, which {kind} items may not use"
                            + (f" on the {tier} tier" if can["web"] else "")))
            elif need == "gpu" and not can["gpu"] or need == "service" and not can["services"] \
                    or need in LABELS and need not in can["has"]:
                out.append((n, f"it needs {SAYS[need]}, which {kind} items may not use"))
        if s["changes"] and not can["writes"]:
            out.append((n, f"it needs a change to {', '.join(s['changes'])[:160]}, and {kind} items change no file"))
        elif not all(owned(c) for c in s["changes"]):
            shut = [c for c in s["changes"] if not owned(c)]
            out.append((n, f"it needs a change to {', '.join(shut)[:160]}, which "
                           f"{'is' if len(shut) == 1 else 'are'} not among its files"))
    return out


def asks(item, count, names=WITH, own_unity=False):
    """What to ask a planner once and never hold on: entries that are missing or cannot be read, and a run that can only
    record its result with nothing said about a result that is not the hoped one. count: how many conditions.
    names: what "with" may say here. own_unity: the item's type runs Unity itself."""
    by, out = item["settled_by"], []
    if count and len(by) != count:              # a missing pass mark is a problem of its own
        out.append(f"its pass mark has {count} condition(s) and settled_by has {len(by)}; give one entry per condition, in order")
    for n, s in enumerate(by, 1):
        if s["by"] not in BY:
            out.append(f'settled_by {n} has "by": "{s["by"]}"; use {", ".join(BY[:-1])} or {BY[-1]}')
        elif s["by"] == "run" and s["with"] and s["with"] not in WITH:
            out.append(f'settled_by {n} runs with "{s["with"][:40]}"; use one of {", ".join(names)}, or leave "with" out '
                       "for the project's own scripts and tests")
        elif s["by"] == "item" and not s["with"]:
            out.append(f"settled_by {n} names no item")
        elif s["by"] == "later" and s["with"] != LATER:
            out.append(f'settled_by {n} leaves it to a later "{s["with"][:40]}"; only a later Unity run is given such checks: '
                       'use "with": "unity"')
        elif s["by"] == "later" and own_unity:
            out.append(f"settled_by {n} leaves a Unity run for later, and {item['task_type']} items run Unity themselves: "
                       'use {"by": "run", "with": "unity"}')
    if any(s["by"] == "run" for s in by) and item["files"] and all(
            OUTPUT_FILE.search(f) and not CODE_FILE.search(f) for f in item["files"]) \
            and not item["if_blocked"]:
        out.append("it runs something and may only change the files that record the result, so it cannot make a failing run "
                   "pass; say in if_blocked what finishes it then")
    return out


def typed(raw):
    """settled() for what a user typed: ValueError, naming the line, when one says nothing AOS can use."""
    out = []
    for x in raw.splitlines() if isinstance(raw, str) else raw if isinstance(raw, list) else []:
        if isinstance(x, str) and not x.strip():
            continue
        row = (settled([x]) or [{"by": "", "with": "", "changes": []}])[0]
        said = x.strip()[:80] if isinstance(x, str) else json.dumps(x)[:80]
        if row["by"] not in BY:
            raise ValueError(f'"{said}" is not a way to check a condition: start the line with read, run, later or item')
        if row["by"] == "run" and row["with"] and row["with"] not in WITH:
            raise ValueError(f'"{said}": after run: use one of {", ".join(WITH)}, or write run alone for the project\'s own tests')
        if row["by"] == "later" and row["with"] != LATER:
            raise ValueError(f'"{said}": only a later Unity run can be named: later: unity')
        if row["by"] == "item" and not _number(row["with"]):
            raise ValueError(f'"{said}": give the number of the item that checks it, such as item: #12')
        out.append(row)
    return out


def _entry(s, state, own_unity=False):
    """One settled_by entry in words. state(name): how the item it names stands."""
    if s["by"] == "later" and not own_unity:
        return ("by the next Unity run, which AOS gives it to: the work for it is still this item's; put the check under NOT RUN "
                "HERE. That it was not run is not held against this item")
    if s["by"] == "later":
        s = dict(s, by="run")               # this type runs Unity: nothing is left for later
    if s["by"] == "item":
        return state(s["with"])
    if s["by"] == "run":
        return "by a run" + (f" ({LABELS.get(s['with'], s['with'])})" if s["with"] else "")
    return "by reading" + (f" the change to {', '.join(s['changes'])}" if s["changes"] else "")


def brief(item, reviewer, state, own_unity=False):
    """What a session or a reviewer gets of the fields, after the pass mark. "" when the item has none."""
    out = []
    if item.get("settled_by"):
        out.append("### How each condition is settled\n"
                   + "\n".join(f"{n}. {_entry(s, state, own_unity)}" for n, s in enumerate(item["settled_by"], 1)))
    if item.get("limits"):
        out.append("### Limits of this item\n" + "\n".join(f"- {x}" for x in item["limits"]))
    if item.get("if_blocked"):
        out.append("### If it cannot be done\n" + item["if_blocked"] + "\n"
                   + (providers.IF_BLOCKED_REVIEW if reviewer else providers.IF_BLOCKED_RULE))
    return "\n\n" + "\n\n".join(out) if out else ""


class _Pass:
    """What the checks of one pass over the queue read: the sheet and how the items hang together, each read once."""
    def __init__(self, eng):
        self.eng, self._sheet, self._rows = eng, None, None

    @property
    def sheet(self):
        self._sheet = self._sheet or self.eng.abilities_sheet()
        return self._sheet

    @property
    def rows(self):
        if self._rows is None:
            # Under its own name, so the store does not read thousands of empty lists.
            rows = self.eng.store.query("SELECT id, parent_id, status, undelivered, NULLIF(depends_on, '[]') AS waits_for "
                                        "FROM work_items ORDER BY id")
            self._rows = {r["id"]: r for r in rows}
            self.kid = {r["parent_id"]: r["id"] for r in rows if r["parent_id"]}
            self.behind = {}
            for r in rows:
                if r["waits_for"]:
                    self.behind.setdefault(self.root(r["id"]), set()).update(self.root(d) for d in json.loads(r["waits_for"]))
        return self._rows

    def root(self, i):
        rows = self.rows
        while i in rows and rows[i]["parent_id"]:
            i = rows[i]["parent_id"]
        return i

    def latest(self, i):
        rows, seen, last = self.rows, set(), None
        while i in rows and i not in seen:
            seen.add(i)
            last, i = rows[i], self.kid.get(i)
        return last


class CanMeetMixin:
    @contextlib.contextmanager
    def canmeet_pass(self):
        """Within it, on this thread, the checks read the sheet and the items once."""
        kept = _pass.__dict__.setdefault("by", {})
        if self in kept:
            yield
            return
        kept[self] = _Pass(self)
        try:
            yield
        finally:
            del kept[self]

    def _reads(self):
        return _pass.__dict__.get("by", {}).get(self) or _Pass(self)

    # ---------------------------------------------------------------- one item
    def fields_of(self, w, files, tt, planned=True):
        """A planned item's fields as they will be stored, with the entries for what AOS adds to a planned pass mark.
        Returns (item for cannot() and asks(), how many entries it should have with AOS's)."""
        own = str(w.get("pass_mark", ""))
        full, added = self._game_pass_mark(tt, str(w.get("title", "")), str(w.get("description", "")), own) if planned \
            else (own, [])
        by = settled(w.get("settled_by"))
        count = expected(own, by) + len(added)
        if by and added:
            by += [{"by": "run", "with": "unity", "changes": []} if self._runs_unity(self.cfg["task_types"].get(tt) or {})
                   else {"by": "read", "with": "", "changes": []}] * len(added)
        tier = w.get("tier") if w.get("tier") in (self.cfg["task_types"][tt].get("tiers") or {}) \
            else self.cfg["task_types"][tt]["default_tier"]
        return ({"task_type": tt, "tier": tier, "files": files, "settled_by": by, "limits": texts(w.get("limits")),
                 "if_blocked": str(w.get("if_blocked") or "").strip()[:2000]}, count)

    def _may(self, item, grants=None):
        """What an item of this type may do, with what the item itself was granted."""
        sheet = self._reads().sheet
        tier = (self.cfg["task_types"][item["task_type"]].get("tiers") or {}).get(item["tier"]) or {}
        can = sheet.can(item["task_type"])
        g = grants or {}
        return dict(can, text=bool(sheet.text(tier.get("provider"))), gpu=can["gpu"] or g.get("gpu_gb") or 0,
                    services=can["services"] or g.get("services") or [], later=sheet.later())

    def _may_change(self, item):
        """owned() for an item: no files declared means any."""
        from .engine import DEPENDENCY_TYPE, owns
        files = item["files"]
        if item["task_type"] == DEPENDENCY_TYPE:
            files = self._with_dependency_files(files)
        return lambda p: not files or owns(p, files)

    def cannot_meet(self, item):
        """The problems of a stored item, as texts. [] for an item without the fields."""
        if not item.get("settled_by") or item["task_type"] not in self.cfg["task_types"]:
            return []
        why = cannot(item, self._may(item, self._grants(item)), item["tier"], self._may_change(item),
                     lambda name: self._settler_missing(item, name))
        return [f"condition {n}: {w}" for n, w in why]

    # ---------------------------------------------------------------- the item another one's condition is left to
    def _settler(self, name):
        """The latest attempt of the item a stored entry names, or None."""
        return self._reads().latest(_number(name))

    def _settler_missing(self, item, name):
        if self.workspace_role():
            return ""                               # it may be an item of another member
        other = self._settler(name)
        if not other:
            return f'it is left to "{name}", which is no item here'
        if gave_up(other):
            return f"it is left to #{other['id']}{LEFT}"
        if other["status"] in DEP_DONE:
            return ""
        if other["status"] == "cancelled":
            return f"it is left to #{other['id']}, which was cancelled"
        now = self._reads()
        a, b = now.root(item["id"]), now.root(other["id"])
        return "" if a == b or _reaches(now.behind, a, b) or _reaches(now.behind, b, a) else \
            f"it is left to #{other['id']}, and neither item waits for the other"

    def _settler_state(self, name):
        other = self._settler(name)
        if gave_up(other):
            return f"by #{other['id']}{LEFT}: {' '.join(other['undelivered'].split())[:300]}"
        if other and other["status"] in DEP_DONE:
            return f"by #{other['id']}, which is done: name what it found"
        return (f"by {'#' + str(other['id']) if other else name}, another item: put it under NOT RUN HERE; it is not held "
                "against this item")

    def fields_brief(self, item, reviewer=False):
        return brief(item, reviewer, self._settler_state, self._own_unity(item))

    def _own_unity(self, item):
        return self._runs_unity(self.cfg["task_types"].get(item["task_type"]) or {})

    # ---------------------------------------------------------------- plans and consult replies
    def cannot_meet_plan(self, items, default=None, ask=True):
        """Problem lines for the items of a plan or a split, as they will be stored. default: the item a split's parts
        take their type and files from. ask: also the lines that are only asked for."""
        types = self.cfg["task_types"]
        rows = [w for w in items if isinstance(w, dict)] if isinstance(items, list) else []
        title = lambda w: str(w.get("title", "untitled"))[:200].strip().lower()
        graph = {}
        for k, w in enumerate(rows):
            deps = [str(d).strip().lower() for d in w.get("depends_on") or []] if isinstance(w.get("depends_on"), list) else []
            graph.setdefault(title(w), set()).update(deps)
            if default and k:
                graph[title(w)].add(title(rows[k - 1]))         # parts run one after another
        flight = {r["title"].strip().lower(): r["id"] for r in self.store.query(
            "SELECT id, title FROM work_items WHERE status NOT IN ('merged','applied','cancelled') ORDER BY id")}

        def key(ref):
            ref = str(ref).strip().lower()
            if ref in graph:
                return ref
            return "#" + str(flight[ref]) if ref in flight else "#" + ref.lstrip("#") if re.fullmatch(r"#?\d+", ref) else ref
        graph = {k: {key(d) for d in v} for k, v in graph.items()}
        out = []
        for w in rows:
            tt = w.get("task_type") if w.get("task_type") in types else default["task_type"] if default else next(iter(types))
            files = [str(f).strip() for f in w.get("files") or [] if str(f).strip()] or (list(default["files"]) if default else [])
            item, count = self.fields_of(w, files, tt, planned=not default)
            me = title(w)

            def link(name):
                if self.workspace_role():
                    return ""
                other = key(name)
                if other not in graph:
                    known = self._latest_attempt(int(other[1:])) if re.fullmatch(r"#\d+", other) else None
                    if not known or known["status"] == "cancelled":
                        return f'it is left to "{name}", which is no item in this plan or in flight'
                    if gave_up(known):
                        return f"it is left to #{known['id']}{LEFT}"
                    if known["status"] in DEP_DONE:
                        return ""
                if other == me:
                    return "it is left to the item itself"
                return "" if _reaches(graph, me, other) or _reaches(graph, other, me) else \
                    f'it is left to "{name}", and neither item depends on the other'
            who = f'Item "{str(w.get("title", "untitled"))[:200]}"'
            out += [f"{who}: condition {n} cannot be met: {why}" for n, why in
                    cannot(item, self._may(item), item["tier"], self._may_change(item), link)]
            if ask:
                out += [f"{who}: {line}" for line in asks(item, count, self.abilities_sheet().with_names(),
                                                              self._own_unity(item))]
        return out

    def consult_problems(self, got, item):
        """Problem lines for a consult's reply that writes items or changes this one's pass mark."""
        action = str(got.get("action", ""))
        if action in ("split", "add_items"):
            return self.cannot_meet_plan(got.get("items"), item)
        if action not in ("rewrite", "widen", "keep", "retry"):
            return []
        upd = self.fields_changed(item, got)
        if "settled_by" not in upd and "pass_mark" not in upd:
            return []
        new = {**item, **upd}
        out = [f"condition {n} cannot be met: {why}" for n, why in cannot(
            new, self._may(new, self._grants(item)), new["tier"], self._may_change(new),
            lambda name: self._settler_missing(item, name))]
        return out + asks(new, expected(new["pass_mark"], new["settled_by"]), self.abilities_sheet().with_names(),
                          self._own_unity(new))

    def fields_changed(self, item, got):
        """The columns a consult's reply changes: pass_mark, files and the fields. A new pass mark without its own
        settled_by drops the old one, which was about other conditions."""
        upd = {}
        pm = str(got.get("pass_mark") or "").strip()
        if pm and pm != item["pass_mark"]:
            upd["pass_mark"] = pm
            upd["settled_by"] = []
        if got.get("settled_by"):
            upd["settled_by"] = settled(got["settled_by"])
        if got.get("limits"):
            upd["limits"] = texts(got["limits"])
        if str(got.get("if_blocked") or "").strip():
            upd["if_blocked"] = str(got["if_blocked"]).strip()[:2000]
        if str(got.get("action")) in ("widen", "rewrite") and isinstance(got.get("files"), list):
            files = [str(f) for f in got["files"] if str(f).strip()][:50]
            if files:
                upd["files"] = files
        return {k: v for k, v in upd.items() if v != item.get(k)}

    def part_fields(self, w, item=None):
        """create_item's fields for an item a consult writes: its own limits and if_blocked, else those of the item it is
        a part of."""
        limits, blocked = texts(w.get("limits")), str(w.get("if_blocked") or "").strip()[:2000]
        return {"settled_by": settled(w.get("settled_by")), "limits": limits or (item or {}).get("limits") or [],
                "if_blocked": blocked or (item or {}).get("if_blocked") or ""}

    def name_settlers(self, by_title, iid):
        """After a plan or a split made its items: an entry that names one by title names its number instead."""
        item = self.store.get("work_items", iid)
        by, changed = item["settled_by"], False
        for s in by:
            n = by_title.get(s["with"].lower()) if s["by"] == "item" and s["with"] else None
            if n is not None and s["with"] != f"#{n}":
                s["with"], changed = f"#{n}", True
        if changed:
            self.store.update("work_items", iid, settled_by=by)

    def _repoint_settlers(self, old, new_ids):
        """old was replaced: a condition left to it is left to the last of the items that took its place."""
        if not new_ids:
            return
        for it in self.store.query(f"SELECT id, settled_by FROM work_items WHERE settled_by LIKE '%\"item\"%' AND status "
                                   f"NOT IN ({','.join('?' * len(SETTLED_ITEM))})", SETTLED_ITEM):
            hit = [s for s in it["settled_by"] if s["by"] == "item" and re.fullmatch(r"#\d+", s["with"])
                   and self._root_of(int(s["with"][1:]), old)]
            for s in hit:
                s["with"] = f"#{new_ids[-1]}"
            if hit and it["id"] not in new_ids:
                self.store.update("work_items", it["id"], settled_by=it["settled_by"])

    # ---------------------------------------------------------------- the hold and its card
    def _unmet(self, item):
        """The problems that hold a queued item: those you have not let it start with."""
        found = self.cannot_meet(item)
        if not found:
            return []
        ok, at = set(), item
        while at:
            ok.update(self._kv_json(f"canmeet_ok:{at['id']}", []))
            at = self.store.get("work_items", at["parent_id"]) if at["parent_id"] else None
        return [p for p in found if p not in ok]

    def canmeet_hold(self, item):
        """The wait text that holds a queued item whose pass mark cannot be met; '' when none."""
        found = self._unmet(item)
        return HOLD + "; ".join(found) + HOLD_END if found else ""

    def canmeet_needs(self):
        out = []
        if not self.cfg.trusted:
            return out
        with self.canmeet_pass():
            held = [(it, self._unmet(it)) for it in self.store.query(
                "SELECT * FROM work_items WHERE status='queued' AND settled_by<>'[]' ORDER BY id")
                if it["id"] not in self.consulting]
        stuck = self.stuck_items() if any(p.endswith(LEFT) for _, found in held for p in found) else {}
        for it, found in held:
            # Held only for an item that could not be done: the orchestrator is asked about that one first (deadlock.py).
            if not found or it["id"] in stuck and all(p.endswith(LEFT) for p in found):
                continue
            about, said = self._kv_json(f"canmeet_said:{it['id']}", ["", ""])
            text = f"Item #{it['id']} has not started, because its pass mark cannot be met: " + "; ".join(found) + "."
            out.append({"who": f"#{it['id']} {it['title']}", "key": f"cm{it['id']}", "kind": "cannot_meet", "item": it["id"],
                        "ts": it["updated"], "problems": found, "said": said if about == found else "",
                        "acts": [{"id": "fix", "label": "Fix it"}, {"id": "start", "label": "Start as it is"},
                                 {"id": "cancel", "label": "Cancel the item"}],
                        "act": "canmeet_fix", "decline": "canmeet_cancel", "text": text})
        return out

    def keep_left_open(self, iid, dead):
        """The orchestrator was asked about dead, and a condition of item iid that was left to it is still open: from now
        on the item is held for that condition, with its own card."""
        item, now = self.store.get("work_items", iid), self._reads()
        hit = [s for s in item["settled_by"] if s["by"] == "item" and (now.latest(_number(s["with"])) or {}).get("id") == dead]
        for s in hit:
            s["asked"] = True
        if hit:
            self.store.update("work_items", iid, settled_by=item["settled_by"])

    def _asked_away(self, item):
        """The kv that counts the consults Work without me started about an item (or its id) and its other attempts."""
        item = item if isinstance(item, dict) else self.store.get("work_items", item)
        return f"canmeet_away:{self._root(item)['id']}"

    def canmeet_act(self, iid, what):
        """A button of the card, pressed by the user."""
        item = self.store.get("work_items", iid)
        if not item or item["status"] != "queued":
            raise ValueError("the item is not waiting to start")
        found = self._unmet(item)
        if what == "cancel":
            self.item_action(iid, "cancel")
        elif not found or iid in self.consulting:
            raise ValueError("the item is no longer held for this")
        elif what == "start":
            self.store.kv_set(f"canmeet_ok:{iid}", json.dumps(self._kv_json(f"canmeet_ok:{iid}", []) + found))
            self.store.update("work_items", iid, notes="You let it start as it is.")
            self.log("item", f"#{iid}: you let it start as it is: {'; '.join(found)}"[:400])
        elif what == "fix":
            self._consult(item, "cannot_meet", "\n".join(f"- {p}" for p in found))
        else:
            raise ValueError("unknown action")
        return {"ok": True}

    def _apply_cannot_meet(self, item, action, reason, data):
        """The orchestrator's answer to Fix it: the item changed in place, or cancelled while you are away. Anything else
        leaves it held, with what was said on the card. It never lets the item start as it is."""
        iid = item["id"]
        if item["status"] != "queued":
            return
        from .engine import _request_text
        said = ""
        if action == "drop" and self.away:
            self.store.update("work_items", iid, status="cancelled", notes=f"Cancelled by the orchestrator: {reason}"[:500])
            self.write_brief_file(iid)
            return
        if action == "rewrite":
            upd = self.fields_changed(item, dict(data, action="rewrite"))
            if data.get("task_type") in self.cfg["task_types"] and data["task_type"] != item["task_type"]:
                upd["task_type"] = data["task_type"]
            deps = [d for d in _numbers(data.get("depends_on")) if self._may_wait_for(item, d)]
            desc = str(data.get("description") or "").strip()
            old = _request_text(item["description"])
            if desc and desc != old:
                # What AOS added after the request (answers, the last attempt) stays behind the new text.
                upd["description"] = desc + (item["description"] or "")[len(old):]
            if item["resume"] and (upd or deps):
                # A session that goes on in its conversation is sent the last section only.
                upd["description"] = (upd.get("description") or item["description"] or "") + CHANGED_SECTION + (
                    "The item is no longer as it was: read its description, pass mark, files and limits again in the whole "
                    f"brief, with what you were last told. Why: {reason}")
            if upd or deps:
                self._record_changes(item, upd, "orchestrator", reason)
                self.store.update("work_items", iid, depends_on=item["depends_on"] + deps, **upd)
                self.write_brief_file(iid)
            left = self._unmet(self.store.get("work_items", iid))
            if not left:
                self.store.update("work_items", iid, notes=f"The orchestrator changed it so it can be met: {reason}"[:500])
                return
            said = "The orchestrator changed it, and it still cannot be met."
        elif action == "drop":
            said = f"The orchestrator advises cancelling it: {reason}"
        else:
            said = str(data.get("question") or "").strip() or f"The orchestrator could not fix it: {reason or 'it gave no reason'}"
        self.store.kv_set(f"canmeet_said:{iid}", json.dumps([self._unmet(self.store.get("work_items", iid)), said[:1500]]))

    def _may_wait_for(self, item, d):
        """Whether item can be made to wait for item d: d is there and does not itself wait for item."""
        if d in item["depends_on"] or not self.store.get("work_items", d) or self._root_of(d, item["id"]):
            return False
        todo, seen = [d], set()
        while todo:
            x = todo.pop()
            row = self.store.get("work_items", x) if x not in seen else None
            seen.add(x)
            if row and self._root_of(item["id"], x):
                return False
            todo += (row or {}).get("depends_on") or []
        return True


def _numbers(raw):
    return [int(str(d).strip("# ")) for d in raw if str(d).strip("# ").isdigit()] if isinstance(raw, list) else []


def _number(name):
    m = re.fullmatch(r"#?(\d+)", name.strip())
    return int(m.group(1)) if m else None


def _reaches(graph, a, b):
    todo, seen = [a], set()
    while todo:
        x = todo.pop()
        for d in graph.get(x, ()):
            if d == b:
                return True
            if d not in seen:
                seen.add(d)
                todo.append(d)
    return False
