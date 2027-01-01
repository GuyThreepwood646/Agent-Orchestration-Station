"""The deadlock watchdog: queued items that can never start. An item waits for its dependencies; when one of
them is cancelled, failed with no later attempt, missing, itself stuck, or the items wait on each other in a
circle, nothing will ever start the item, and nothing else notices (the queue looks busy, so AOS neither plans
more work nor tells you). stuck_items() finds them; deadlock_tick() (from the scheduler loop) gives them
autonomy.deadlock_minutes to resolve, then asks the orchestrator once per dead dependency what to do; what it
cannot settle shows under Needs you (and so on Telegram). goalrun.py does not count stuck items as progress."""
import contextlib
import json
import threading
import time
import zlib

from .status import ACCEPTED, DEP_DONE, gave_up

KV = "deadlock"
# A finished attempt with no later attempt that left its work undone: nothing will pick it up by itself.
DEAD_END = {"failed": "failed", "conflict": "hit a merge conflict", "test_failed": "failed its tests",
            "sent_back": "was sent back"}


def _could_not(row):
    return "could not be done: " + " ".join(row["undelivered"].split())[:160]


_scanning = threading.local()           # the engines this thread is scanning, so members do not recurse


def left_to_ids(settled_by):
    """The items (numbers) a condition is left to, but for those the orchestrator was already asked about."""
    return tuple(int(s["with"].strip("# ")) for s in settled_by if s["by"] == "item" and not s.get("asked")
                 and s["with"].strip("# ").isdigit())


class DeadlockMixin:
    def _held(self):
        """The items the orchestrator is being asked about, which no scan counts as dead yet; but for one whose
        answer is being carried out (deciding), so the items that wait on it are found."""
        return frozenset(self.consulting) - frozenset(self.__dict__.get("_unheld") or ())

    @contextlib.contextmanager
    def deciding(self, dead):
        """While the orchestrator's answer about this dead item is carried out. It is still in self.consulting
        then (so no card shows meanwhile), and without this every scan would pass over it and find nothing
        waiting on it: a drop_dependency or drop would change nothing, and its cards would come back."""
        unheld = self.__dict__.setdefault("_unheld", set())
        mine = dead not in unheld
        unheld.add(dead)
        try:
            yield
        finally:
            if mine:
                unheld.discard(dead)

    def stuck_items(self):
        """Queued, non-archived items that can never start on their own, mapped to a plain reason."""
        return dict(self._stuck_scan()[0])

    def _stuck_scan(self):
        """(reasons, roots): reasons maps each stuck item to why; roots maps it to the id of the dead item at
        the bottom of its chain ((role, id) when that item is another workspace member's; None for a missing
        dependency or a circle, which have no item to retry).
        One query and no more; the answer is kept while the items have not changed."""
        held = self._held()
        rows = self.store.query("SELECT id, parent_id, status, depends_on, archived, depends_on_external, undelivered, "
                                "CASE WHEN status='queued' AND settled_by LIKE '%\"item\"%' THEN settled_by END "
                                "AS left_to FROM work_items")
        outside = self._dead_outside(rows)
        deps_of = {}
        for r in rows:
            d = r["depends_on"]
            deps_of[r["id"]] = tuple(json.loads(d or "[]") if isinstance(d, str) else (d or ()))
        # The items a queued one left a condition to, until the orchestrator was asked about them (then the item is
        # held for the condition itself, see canmeet.py).
        left_to = {r["id"]: left_to_ids(json.loads(r["left_to"])) for r in rows if r["left_to"]}
        key = (tuple((r["id"], r["parent_id"], r["status"], deps_of[r["id"]], r["archived"], r["undelivered"],
                      left_to.get(r["id"])) for r in rows),
               held, tuple(sorted(outside.items())))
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

        merged_ids = {r["id"] for r in rows if r["status"] in DEP_DONE and not r["undelivered"]}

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
                elif last["status"] in DEAD_END and last["id"] not in held:
                    dead[x] = (f"waits for #{d}{via} {DEAD_END[last['status']]}", last["id"])
                elif gave_up(last) and last["id"] not in held:
                    dead[x] = (f"waits for #{d}{via} {_could_not(last)}", last["id"])
                elif last["id"] in queued:
                    edges[x].append((d, last["id"]))
            for d in left_to.get(x, ()):
                last = latest(d)
                if x not in dead and gave_up(last) and last["id"] not in held:
                    dead[x] = (f"left a condition to #{last['id']}, which {_could_not(last)}", last["id"])
            if x not in dead and x in outside:
                dead[x] = outside[x]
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

    def _dead_outside(self, rows):
        """{queued item id: (why, (role, dead id) or None)} for dependencies on other members that can never
        finish. A member that is not open is waited for, not judged."""
        waiting = [r for r in rows if r["status"] == "queued" and not r["archived"]
                   and r["depends_on_external"] not in (None, "", "[]", [])]
        if not waiting or not self.workspace_role():
            return {}
        busy = _scanning.__dict__.setdefault("engines", set())
        busy.add(self)
        out = {}
        try:
            for r in waiting:
                deps = r["depends_on_external"]
                for d in json.loads(deps) if isinstance(deps, str) else deps:
                    role, eng = d["member"], self.workspace.engine_of(d["member"])
                    if not eng:
                        continue
                    wait = f"waits for {role} #{d['item']}"
                    last = eng._latest_attempt(d["item"])
                    if last is None:
                        out[r["id"]] = (wait + ", which does not exist", None)
                        break
                    via = f", whose latest attempt #{last['id']}" if last["id"] != d["item"] else ", which"
                    if last["status"] == "cancelled":
                        out[r["id"]] = (f"{wait}{via} was cancelled", (role, last["id"]))
                        break
                    if last["undelivered"] and last["status"] in ACCEPTED and last["id"] not in eng._held():
                        out[r["id"]] = (f"{wait}{via} {_could_not(last)}", (role, last["id"]))
                        break
                    if last["status"] in DEAD_END and last["id"] not in eng._held():
                        out[r["id"]] = (f"{wait}{via} {DEAD_END[last['status']]}", (role, last["id"]))
                        break
                    if last["status"] == "queued" and eng not in busy:
                        reasons, roots = eng._stuck_scan()
                        if last["id"] in reasons:
                            root = roots[last["id"]]
                            out[r["id"]] = (f"{wait}{via} can never start",
                                            (role, root) if isinstance(root, int) else root)
                            break
        finally:
            busy.discard(self)
        return out

    def _dead_owner(self, root):
        """(engine, item id) of a root from _stuck_scan; (None, id) when its member is not open."""
        if isinstance(root, tuple):
            return (self.workspace.engine_of(root[0]) if self.workspace_role() else None), root[1]
        return self, root

    def _waiting_on(self, dead):
        """[(engine, item id)] of every queued item, in any member, that can never start because of dead."""
        role = self.workspace_role()
        out = []
        for _, eng in self.workspace_members():
            roots = eng._stuck_scan()[1]
            want = dead if eng is self else (role, dead)
            out += [(eng, i) for i, r in sorted(roots.items()) if r == want]
        return out

    def _ask_about_dead(self, dead):
        """Ask the orchestrator about this repository's dead item, once. True when it was asked now."""
        with self.__dict__.setdefault("_deadlock_lock", threading.Lock()):
            st = self._deadlock_state()
            if dead in st["asked"] or dead in self.consulting or self.paused:
                return False
            st["asked"].append(dead)
            consulted = self.store.query(
                "SELECT 1 FROM consults WHERE root_id=? AND situation='blocked_dependency'",
                (self._root(self.store.get("work_items", dead))["id"],))
            self._deadlock_save(st)
            if consulted:                # the root was consulted about another dead item: its card shows, no consult
                return False
        self._consult(self.store.get("work_items", dead), "blocked_dependency", self.deadlock_detail(dead))
        return True

    def advise_drop(self, dead, said):
        """Put the orchestrator's advice to cancel on the card of every item that waits for this dead one."""
        for eng, x in self._waiting_on(dead):
            eng.store.kv_set(f"drop_advised:{x}", json.dumps([self.repo, dead, said]))

    def _drop_advice(self, x, owner, dead):
        """That advice, while the item still waits for the same dead one: a new attempt at it makes the advice void."""
        rec = json.loads(self.store.kv_get(f"drop_advised:{x}") or "null")
        if rec and owner and rec[:2] == [owner.repo, dead]:
            return rec[2]
        if rec:
            self.store.kv_set(f"drop_advised:{x}", "")
        return ""

    def ask_again_about_dead(self, x):
        """Work without me: a card that holds such advice from before you left goes to the orchestrator once more, which
        now decides. What it did, or "" when there is nothing to ask."""
        root = self._stuck_scan()[1].get(x)
        owner, dead = self._dead_owner(root) if root is not None else (None, None)
        if not owner or dead in owner.consulting or not self._drop_advice(x, owner, dead):
            return ""
        detail = owner.deadlock_detail(dead)
        for eng, y in owner._waiting_on(dead):
            eng.store.kv_set(f"drop_advised:{y}", "")
        owner._consult(owner.store.get("work_items", dead), "blocked_dependency", detail)
        return f"asked the orchestrator again about #{dead}, which #{x} waits for"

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
            r = roots[i]
            g = f"{r[0]}:{r[1]}" if isinstance(r, tuple) else r if r is not None else "x:" + stuck[i]
            groups.setdefault(g, []).append(i)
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
        if changed:
            self._deadlock_save(st)
        if consult is not None and self._ask_about_dead(consult):
            return
        for i in due:               # a dead item of another member is asked about there, where it can be retried
            owner, dead = self._dead_owner(roots[i])
            if isinstance(roots[i], tuple) and owner and owner._ask_about_dead(dead):
                return

    def deadlock_detail(self, dead_id):
        """What the orchestrator is told about a dead item and the queued items that wait on it."""
        dead = self.store.get("work_items", dead_id)
        path, i = [], dead
        while i and len(path) < 20:                           # the attempts from the first to the dead one
            path.insert(0, i)
            i = self.store.get("work_items", i["parent_id"]) if i["parent_id"] else None
        role = self.workspace_role()
        name = f"{role + ' ' if role else ''}#{dead_id}"
        lines = [(f"{name} followed what it says for work that cannot be done, and left conditions of its pass mark open. What "
                  f"stopped it: {dead['undelivered']}\nIts pass mark:\n{(dead['pass_mark'] or '')[:1500]}\nThese queued items wait on "
                  "it, so they do not start:") if gave_up(dead) else
                 f"{name} ({dead['status']}) can never finish, and these queued items wait on it, so they can never start:"]
        for eng, x in self._waiting_on(dead_id):
            it = eng.store.get("work_items", x)
            name = f"{eng.workspace_role()} #{x}" if eng.workspace_role() else f"#{x}"
            lines.append(f"- {name} {it['title']} ({it['task_type']}; files: {', '.join(it['files']) or 'any'}): "
                         f"{eng._stuck_scan()[0].get(x, 'waits on it')}. {(it['description'] or '')[:300]}")
            why = eng.first_why(it, dead_id) if eng is self else ""
            if why:
                lines.append(f"  It was made to wait for it because: {why}")
        lines.append("Its chain: " + " -> ".join(f"#{p['id']} {p['status']}" for p in path)
                     + f". Its last note: {(dead['notes'] or '')[:300]}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ a cancelled dependency with no replacement
    # A replaced or split item hands its dependents to the new items at once (_apply_replaces, _repoint_deps). One
    # cancelled with nothing in its place gets a card at once, one per cancelled item, without waiting for the
    # watchdog: Plan the follow-up asks the orchestrator, Drop the dependency lets the waiting items start without it.
    def _dropped_needs(self, stuck, roots, asked):
        """One "dropped_dependency" card per cancelled item of this repository that queued items wait on, until the
        orchestrator has been asked about it: what it could not settle then shows as blocked_dependency cards."""
        by_dead = {}
        for x in stuck:
            r = roots[x]
            if isinstance(r, int) and r not in self.consulting and r not in asked:
                by_dead.setdefault(r, []).append(x)
        out = []
        for dead, xs in sorted(by_dead.items(), reverse=True):
            it = self.store.get("work_items", dead)
            if not it or it["status"] != "cancelled":
                continue
            xs = sorted(xs)
            names = ", ".join(f"#{x}" for x in xs[:8]) + (f" and {len(xs) - 8} more" if len(xs) > 8 else "")
            out.append({"who": "work that waits on a cancelled item", "key": f"dd{dead}-{','.join(map(str, xs))}",
                        "kind": "dropped_dependency", "item": dead, "dead": dead, "waiting": xs, "ts": it["updated"],
                        "text": f"#{dead} {it['title']} was cancelled and nothing replaces it, so {names} cannot "
                                "start. Plan the follow-up asks the orchestrator for the work they need in its place; "
                                "Drop the dependency lets them start without it."})
        return out

    def dropped_dep_plan(self, dead):
        """Plan the follow-up: ask the orchestrator what the items waiting on this cancelled one need instead."""
        if dead in self.consulting:
            return f"the orchestrator is already on #{dead}"
        item = self.store.get("work_items", dead)
        if not item or item["status"] != "cancelled":
            raise ValueError(f"#{dead} is no longer a cancelled item")
        st = self._deadlock_state()
        if dead not in st["asked"]:
            st["asked"].append(dead)
            self._deadlock_save(st)
        self._consult(item, "blocked_dependency", "The owner asked you to plan the follow-up: the work the waiting "
                      "items need in place of the cancelled one.\n" + self.deadlock_detail(dead))
        return f"asked the orchestrator to plan the follow-up to #{dead}"

    def dropped_dep_drop(self, dead):
        """Drop the dependency: the items that wait on this cancelled one no longer do."""
        item = self.store.get("work_items", dead)
        if not item or item["status"] != "cancelled":
            raise ValueError(f"#{dead} is no longer a cancelled item")
        with self.deciding(dead):
            if not self.apply_blocked_dependency(item, "drop_dependency", "You dropped it.", {}, by="you"):
                raise ValueError(f"nothing waits on #{dead} any more")
        return f"dropped #{dead} from the items that waited on it"

    def apply_blocked_dependency(self, item, action, reason, data, by="the orchestrator"):
        """The orchestrator's answer for a dead dependency: retry it, drop the dependency from the items that
        wait on it, or drop those items. True when it was done, False when the answer was not usable."""
        dead = item["id"]
        waiting = self._waiting_on(dead)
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
            role = self.workspace_role()
            for eng, x in waiting:
                it = eng.store.get("work_items", x)

                def ends_here(d):
                    last = self._latest_attempt(d)
                    return bool(last and last["id"] == dead)

                upd = {}
                keep = [d for d in it["depends_on"] if not (eng is self and ends_here(d))]
                if keep != it["depends_on"]:
                    upd["depends_on"] = keep
                links = it.get("depends_on_external") or []
                kept = [d for d in links if not (role and d["member"].lower() == role.lower() and ends_here(d["item"]))]
                if kept != links:
                    upd["depends_on_external"] = kept
                if upd:
                    eng.store.update("work_items", x, **upd)
                    eng.log("item", f"#{x} no longer waits for #{dead}: {by} dropped the dependency. "
                                    f"{reason[:150]}")
                eng.keep_left_open(x, dead)
            return True
        if action == "drop":
            for eng, x in waiting:
                eng.store.update("work_items", x, status="cancelled",
                                 notes=f"Dropped by the orchestrator: #{dead} can never finish. {reason}"[:500])
                eng.log("item", f"#{x} dropped by the orchestrator: it waits on #{dead}, which can never finish")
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
        out, dropped = self._dropped_needs(stuck, roots, st["asked"]), set()
        for c in out:
            dropped.update(c["waiting"])
        for x, why in sorted(stuck.items(), reverse=True):
            if x in dropped:
                continue                    # its cancelled dependency has a card of its own, below
            r = roots[x]
            owner, dead = self._dead_owner(r)
            if r is not None and owner and (dead in owner.consulting or (
                    mins > 0 and dead not in (st if owner is self else owner._deadlock_state())["asked"])):
                continue
            it = self.store.get("work_items", x)
            said = self._drop_advice(x, owner, dead)
            out.append({"who": "work that can never start", "key": f"bd{x}-{zlib.crc32(why.encode()):x}",
                        "kind": "blocked_dependency", "item": x, "ts": it["updated"],
                        "dead": dead if owner is self and r is not None else None,
                        "text": f"#{x} {it['title']} can never start: {why}. " + (said + " " if said else "")
                                + "Retry the dependency, edit or "
                                "cancel this item."})
        return out
