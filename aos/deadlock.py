"""The deadlock watchdog: queued items that can never start. An item waits for its dependencies; when one of
them is cancelled, failed with no later attempt, missing, itself stuck, or the items wait on each other in a
circle, nothing will ever start the item, and nothing else notices (the queue looks busy, so AOS neither plans
more work nor tells you). stuck_items() finds them; deadlock_tick() (from the scheduler loop) gives them
autonomy.deadlock_minutes to resolve, then asks the orchestrator once per dead dependency what to do; what it
cannot settle shows under Needs you (and so on Telegram). goalrun.py does not count stuck items as progress."""
import json
import time
import zlib

KV = "deadlock"
# What lets the items that wait on an item start: it, or a later attempt at it, merged, gave its report, or
# found its work already on the base branch (no_changes is only set when the session said ALREADY DONE).
DEP_DONE = ("merged", "applied", "reported", "no_changes")
# A finished attempt with no later attempt that left its work undone: nothing will pick it up by itself.
DEAD_END = {"failed": "failed", "conflict": "hit a merge conflict", "test_failed": "failed its tests",
            "sent_back": "was sent back"}


class DeadlockMixin:
    def stuck_items(self):
        """Queued, non-archived items that can never start on their own, mapped to a plain reason."""
        return dict(self._stuck_scan()[0])

    def _stuck_scan(self):
        """(reasons, roots): reasons maps each stuck item to why; roots maps it to the id of the dead item at
        the bottom of its chain (None for a missing dependency or a circle, which have no item to retry).
        One query and no more; the answer is kept while the items have not changed."""
        rows = self.store.query("SELECT id, parent_id, status, depends_on, archived FROM work_items")
        deps_of = {}
        for r in rows:
            d = r["depends_on"]
            deps_of[r["id"]] = tuple(json.loads(d or "[]") if isinstance(d, str) else (d or ()))
        key = (tuple((r["id"], r["parent_id"], r["status"], deps_of[r["id"]], r["archived"]) for r in rows),
               frozenset(list(self.consulting)))
        hit = self.__dict__.get("_stuck_cache")
        if hit and hit[0] == key:
            return hit[1], hit[2]
        by_id = {r["id"]: r for r in rows}
        kid = {}
        for r in rows:
            if r["parent_id"]:
                kid[r["parent_id"]] = max(kid.get(r["parent_id"], 0), r["id"])

        def chain(i):
            seen, out = set(), []
            while i and i not in seen:
                seen.add(i)
                out.append(i)
                i = kid.get(i)
            return out

        merged_ids = {r["id"] for r in rows if r["status"] in DEP_DONE}

        def satisfied(d):
            return any(i in merged_ids for i in chain(d))

        def latest(d):
            last = None
            for i in chain(d):
                if i not in by_id:
                    break
                last = by_id[i]
            return last

        queued = {r["id"] for r in rows if r["status"] == "queued" and not r["archived"]}
        # What each queued item waits on: a dead dependency (why, dead item id) or a queued one.
        dead, edges = {}, {}
        for x in queued:
            edges[x] = []
            for d in deps_of[x]:
                if satisfied(d) or x in dead:
                    continue
                last = latest(d)
                if last is None:
                    dead[x] = (f"waits for #{d}, which does not exist", None)
                    continue
                via = f", whose latest attempt #{last['id']}" if last["id"] != d else f", which"
                if last["status"] == "cancelled":
                    dead[x] = (f"waits for #{d}{via} was cancelled", last["id"])
                elif last["status"] in DEAD_END and last["id"] not in self.consulting:
                    dead[x] = (f"waits for #{d}{via} {DEAD_END[last['status']]}", last["id"])
                elif last["id"] in queued:
                    edges[x].append((d, last["id"]))
        # Items that wait on each other in a circle.
        def reach(x):
            seen, todo = set(), [t for _, t in edges.get(x, ())]
            while todo:
                t = todo.pop()
                if t not in seen:
                    seen.add(t)
                    todo += [u for _, u in edges.get(t, ())]
            return seen
        reaches = {x: reach(x) for x in queued if edges[x]}
        reasons, roots = {}, {}
        for x in sorted(queued):
            if x in reaches and x in reaches[x]:
                ring = sorted({x} | {y for y in reaches[x] if x in reaches.get(y, ())})
                reasons[x] = "is in a dependency cycle: " + ", ".join(f"#{y}" for y in ring)
                roots[x] = None
        memo = {}

        def verdict(x):
            if x in reasons:
                return reasons[x], roots[x]
            if x in memo:
                return memo[x]
            memo[x] = None
            out = dead.get(x)
            if not out:
                for d, t in edges[x]:
                    sub = verdict(t)
                    if sub:
                        out = (f"waits for #{d}, which can never start" if t == d else
                               f"waits for #{d}, whose latest attempt #{t} can never start", sub[1])
                        break
            memo[x] = out
            return out

        for x in sorted(queued):
            v = verdict(x)
            if v:
                reasons[x], roots[x] = v
        self._stuck_cache = (key, reasons, roots)
        return reasons, roots

    # ------------------------------------------------------------------ state
    def _deadlock_state(self):
        st = json.loads(self.store.kv_get(KV) or "null") or {}
        return {"seen": st.get("seen") or {}, "logged": st.get("logged") or [], "asked": st.get("asked") or []}

    def _deadlock_save(self, st):
        st["logged"], st["asked"] = st["logged"][-200:], st["asked"][-200:]
        self.store.kv_set(KV, json.dumps(st))

    # ------------------------------------------------------------------ the scheduler's check
    def deadlock_tick(self):
        """From the scheduler loop. Once an item has been stuck for autonomy.deadlock_minutes (0: never), log
        it and ask the orchestrator what to do about each dead dependency, once. One consult per tick."""
        mins = float((self.cfg["autonomy"] or {}).get("deadlock_minutes", 10) or 0)
        if mins <= 0 or not self.cfg.trusted:
            return
        stuck, roots = self._stuck_scan()
        st = self._deadlock_state()
        now = time.time()
        seen = {int(k): v for k, v in st["seen"].items() if int(k) in stuck}
        for i in stuck:
            seen.setdefault(i, now)
        due = sorted(i for i, t in seen.items() if now - t >= mins * 60)
        groups = {}
        for i in due:
            groups.setdefault(roots[i] if roots[i] is not None else "x:" + stuck[i], []).append(i)
        changed = {str(k): v for k, v in seen.items()} != st["seen"]
        st["seen"] = {str(k): v for k, v in seen.items()}
        consult = None
        for g, ids in groups.items():
            if g not in st["logged"]:
                st["logged"].append(g)
                changed = True
                self.log("item", "deadlock: " + ", ".join(f"#{i}" for i in ids) + " can never start: "
                         + stuck[ids[0]])
            if isinstance(g, int) and g not in st["asked"] and g not in self.consulting and consult is None:
                consult = g
        if consult is not None and not (self.paused or self.store.query(
                "SELECT 1 FROM consults WHERE root_id=? AND situation='blocked_dependency'",
                (self._root(self.store.get("work_items", consult))["id"],))):
            st["asked"].append(consult)
            self._deadlock_save(st)
            self._consult(self.store.get("work_items", consult), "blocked_dependency",
                          self.deadlock_detail(consult))
            return
        if changed:
            self._deadlock_save(st)

    def deadlock_detail(self, dead_id):
        """What the orchestrator is told about a dead item and the queued items that wait on it."""
        dead = self.store.get("work_items", dead_id)
        stuck, roots = self._stuck_scan()
        path, i = [], dead
        while i and len(path) < 20:                           # the attempts from the first to the dead one
            path.insert(0, i)
            i = self.store.get("work_items", i["parent_id"]) if i["parent_id"] else None
        lines = [f"#{dead_id} ({dead['status']}) can never finish, and these queued items wait on it, so they "
                 "can never start:"]
        for x in sorted(i for i, r in roots.items() if r == dead_id):
            it = self.store.get("work_items", x)
            lines.append(f"- #{x} {it['title']} ({it['task_type']}; files: {', '.join(it['files']) or 'any'}): "
                         f"{stuck[x]}. {(it['description'] or '')[:300]}")
        lines.append("Its chain: " + " -> ".join(f"#{p['id']} {p['status']}" for p in path)
                     + f". Its last note: {(dead['notes'] or '')[:300]}")
        return "\n".join(lines)

    def apply_blocked_dependency(self, item, action, reason, data):
        """The orchestrator's answer for a dead dependency: retry it, drop the dependency from the items that
        wait on it, or drop those items. True when it was done, False when the answer was not usable."""
        dead = item["id"]
        stuck, roots = self._stuck_scan()
        waiting = sorted(i for i, r in roots.items() if r == dead)
        if action == "retry":
            tier = str(data.get("tier") or "")
            new = self._next_attempt(item, f"orchestrator: the items that wait on it cannot start: {reason}"[:200],
                                     f"The orchestrator advised a retry, because the items waiting on it cannot "
                                     f"start without it: {reason}", None, force=True,
                                     tier_override=tier if tier in ("cheap", "mid", "top") else None,
                                     description=str(data.get("description") or "").strip() or None)
            if new:
                self.log("item", f"#{new} retries #{dead}, so the items that wait on it can start")
            return bool(new)
        if not waiting:
            return False
        if action == "drop_dependency":
            for x in waiting:
                it = self.store.get("work_items", x)
                keep = []
                for d in it["depends_on"]:
                    last = self._latest_attempt(d)
                    if not (last and last["id"] == dead):
                        keep.append(d)
                if keep != it["depends_on"]:
                    self.store.update("work_items", x, depends_on=keep)
                    self.log("item", f"#{x} no longer waits for #{dead}: the orchestrator dropped the dependency. "
                                     f"{reason[:150]}")
            return True
        if action == "drop":
            for x in waiting:
                self.store.update("work_items", x, status="cancelled",
                                  notes=f"Dropped by the orchestrator: #{dead} can never finish. {reason}"[:500])
                self.log("item", f"#{x} dropped by the orchestrator: it waits on #{dead}, which can never finish")
            return True
        return False

    # ------------------------------------------------------------------ Needs you
    def deadlock_needs(self):
        """One entry per stuck item the orchestrator is not working on. Held back until the orchestrator has
        been asked about its dead dependency (a cancelled dependency usually resolves by itself), unless
        the watchdog is off or there is nothing to ask about (a missing dependency, a circle)."""
        stuck, roots = self._stuck_scan()
        if not stuck:
            return []
        mins = float((self.cfg["autonomy"] or {}).get("deadlock_minutes", 10) or 0)
        st = self._deadlock_state()
        out = []
        for x, why in sorted(stuck.items(), reverse=True):
            r = roots[x]
            if r is not None and (r in self.consulting or (mins > 0 and r not in st["asked"])):
                continue
            it = self.store.get("work_items", x)
            out.append({"who": "work that can never start", "key": f"bd{x}-{zlib.crc32(why.encode()):x}",
                        "kind": "blocked_dependency", "item": x, "ts": it["updated"],
                        "text": f"#{x} {it['title']} can never start: {why}. Retry the dependency, edit or "
                                "cancel this item."})
        return out
