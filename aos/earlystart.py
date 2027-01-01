"""Starting a dependent on reviewed work (batch.start_on_ready).

A building item may start once each dependency it still waits for has passed review and waits for a batch
(status ready or merging), not only once it has merged. Its worktree is the base branch with those prerequisites'
branches merged in, in dependency order (Engine.start_session merges them as it merges a change set's held mates).
If they do not merge cleanly onto the base together, the item waits for their merge as before. What an attempt was
built on is kept in kv early_deps:<id> as {prerequisite attempt id: its branch commit}.

The batch never lands a dependent without its prerequisites: early_batch() leaves a dependent out of a batch unless
every prerequisite it was built on has merged or is in the same batch, and orders the batch prerequisites first. The
culprit search (BatchMixin._batch) drops a dependent whose prerequisite was blamed or conflicted; it goes back to
ready, unblamed.

When a prerequisite it was built on is sent back, fails its batch, is replaced or cancelled (anything but ready,
merging or merged), early_deps_check() stops the dependent's session, or takes back its finished attempt, and queues a
new attempt that starts on the new state. The failure was not the dependent's, so the new attempt stays on its tier
and uses no round (PREREQ_KIND). The building time lost is recorded as an item_waits row with reason
"prerequisite_restart" on the new attempt, from the old attempt's start to the restart; the saving is kept in kv
early_start:<id> (when it started, and the prerequisites it did not wait for). optdata.time_by_day shows both."""
import json
import time

from . import git_ops
from .status import DEP_DONE, MERGED

PREREQ_KIND = "prerequisite"            # a restart for a prerequisite: same tier, no round used, nobody consulted
EARLY_OK = ("ready", "merging")         # a prerequisite a dependent may start on
STILL_GOOD = ("ready", "merging", *DEP_DONE)     # a prerequisite a dependent built on it may keep
RESTARTABLE = ("running", "review", "ready", "needs_input")


class EarlyStartMixin:
    def early_type(self, task_type):
        """Whether items of task_type may start on reviewed but unmerged prerequisites.

        Run and check types wait for the merge. They run or judge the game as it is on the base branch, so what they
        find would be void if a prerequisite failed its batch, and they hold a shared resource while they run. They
        are: the report types (playtest, scene-check, integration-check, visual-check, the reviews, research:
        produces "report"); the lane types, which run in a shared Unity Editor folder rather than a worktree of their
        own (unity-editor and the Unity checks); and any type that needs a tool or a service to run (needs_tool,
        needs_service). Every other type builds code or content in its own worktree and may start early. A task
        type's own "early_start" (true or false) decides over this rule."""
        tt = self.cfg["task_types"].get(task_type) or {}
        if "early_start" in tt:
            return bool(tt["early_start"])
        return not (tt.get("produces") == "report" or tt.get("lane") or tt.get("needs_tool")
                    or tt.get("needs_service"))

    def early_on(self, item):
        """Whether item may start before its dependencies merge. Never in Local Mode (no branches to merge) or for
        a workspace change set's item (its set lands together by its own rules)."""
        return bool(self.cfg["batch"].get("start_on_ready", True) and not self.local_mode
                    and not item["change_set"] and self.early_type(item["task_type"]))

    def early_built_on(self, iid):
        """{prerequisite attempt id: branch commit} the attempt iid was started on, {} when it waited for merges."""
        try:
            return {int(k): v for k, v in json.loads(self.store.kv_get(f"early_deps:{iid}") or "{}").items()}
        except (ValueError, TypeError):
            return {}

    def _early_branch(self, row):
        s = self.store.get("sessions", row["session_id"]) if row["session_id"] else None
        return (s or {}).get("branch") or ""

    def early_order(self, rows):
        """rows (work items), each after the ones among them it was built on; otherwise in the order given."""
        ids = {r["id"] for r in rows}
        out, placed, todo = [], set(), list(rows)
        while todo:
            nxt = next((r for r in todo if not (set(self.early_built_on(r["id"])) & ids) - placed), todo[0])
            todo.remove(nxt)
            out.append(nxt)
            placed.add(nxt["id"])
        return out

    def _early_merges(self, branches):
        """Whether branches merge cleanly onto the base branch, one after another. git merge-tree: no worktree is
        touched; the probe commits it needs are loose objects nothing points to. Cached per commit."""
        base = git_ops.rev(self.repo, self.cfg["base_branch"])
        shas = tuple(git_ops.rev(self.repo, b) for b in branches)
        cache = self.__dict__.setdefault("_early_cache", {})
        key = (base, shas)
        if key not in cache:
            head, ok = base, True
            for sha in shas:
                r = git_ops.git(self.repo, "merge-tree", "--write-tree", head, sha, check=False)
                if r.returncode != 0:
                    ok = False
                    break
                tree = r.stdout.split()[0]
                head = git_ops.git(self.repo, "commit-tree", tree, "-p", head, "-p", sha, "-m", "probe",
                                   ident=not git_ops.has_identity(self.repo))
            if len(cache) > 500:
                cache.clear()
            cache[key] = ok
        return cache[key]

    def early_plan(self, item, pending):
        """For item, whose dependencies `pending` have not merged: (attempt rows to merge, in order, "") when it may
        start on them now; (None, why) when it waits for their merge for a reason worth naming; (None, "") when
        starting early does not apply (switched off, a run or check type, or a dependency not yet reviewed)."""
        if not pending or not self.early_on(item):
            return None, ""
        rows = []
        for d in pending:
            last = self._latest_attempt(d)
            if not last or last["status"] not in EARLY_OK or last["change_set"] or not self._early_branch(last):
                return None, ""
            rows.append(last)
        rows = self.early_order(sorted(rows, key=lambda r: (r["ready_at"] or 0, r["id"])))
        try:
            clean = self._early_merges([self._early_branch(r) for r in rows])
        except Exception:                                       # noqa: BLE001  (a branch gone: wait for the merge)
            clean = False
        if not clean:
            return None, "their changes do not merge cleanly onto the base together, so it starts once they merge"
        return rows, ""

    def early_start_rows(self, item):
        """The reviewed prerequisites to merge into item's new worktree (in order), [] when it waits for none."""
        merged = {r["id"] for r in self.store.query("SELECT id FROM work_items WHERE status IN "
                                                    f"{DEP_DONE} AND undelivered=''")}
        pending = [d for d in item["depends_on"] if not self._chain_merged(d, merged)]
        rows, _ = self.early_plan(item, pending)
        return rows or []

    def early_record(self, item, rows):
        """Keep what item's attempt was started on: the rows it merges, and what each of them was built on in turn
        (their commits are in its branch too). Cleared when it waits for nothing."""
        iid = item["id"]
        if not rows:
            self.store.kv_del(f"early_deps:{iid}")
            return
        built = {}
        for r in rows:
            built.update({str(k): v for k, v in self.early_built_on(r["id"]).items()})
            built[str(r["id"])] = git_ops.rev(self.repo, self._early_branch(r))
        self.store.kv_set(f"early_deps:{iid}", json.dumps(built))
        self.store.kv_set(f"early_start:{iid}", json.dumps({"at": time.time(), "deps": [r["id"] for r in rows]}))
        self.log("engine", f"#{iid} starts before " + ", ".join(f"#{r['id']}" for r in rows)
                 + " merge: they passed review; their branches are merged into its worktree")

    # ------------------------------------------------------------------ the batch
    def early_batch(self, items):
        """items for a batch, prerequisites first, without a dependent built on a prerequisite that has neither
        merged nor is in the batch (it stays ready for a later batch)."""
        keep = list(items)
        while True:
            ids = {i["id"] for i in keep}
            drop = [i["id"] for i in keep if any(
                p not in ids and (self.store.get("work_items", p) or {}).get("status") not in DEP_DONE
                for p in self.early_built_on(i["id"]))]
            if not drop:
                return self.early_order(keep)
            keep = [i for i in keep if i["id"] not in drop]

    # ------------------------------------------------------------------ a prerequisite that changed
    def early_deps_check(self):
        """Restart each dependent whose prerequisite it was built on is no longer ready, merging or merged. Called
        by schedule() under SCHED_LOCK. One kv query when nothing started early."""
        for r in self.store.query("SELECT k, v FROM kv WHERE k LIKE 'early_deps:%'"):
            try:
                iid = int(r["k"].split(":", 1)[1])
            except ValueError:
                continue
            item = self.store.get("work_items", iid)
            if not item or item["status"] not in RESTARTABLE:
                if not item or item["status"] != "merging":       # merging: its batch decides first
                    self.store.kv_del(r["k"])
                continue
            for p in self.early_built_on(iid):
                st = (self.store.get("work_items", p) or {}).get("status") or "gone"
                if st not in STILL_GOOD:
                    self.restart_for_prereq(item, p, st)
                    break

    def restart_for_prereq(self, item, pid, pstatus):
        """Set item's attempt aside because prerequisite pid changed, and queue a fresh one (no round used)."""
        iid = item["id"]
        word = {"retried": "being redone", "cancelled": "cancelled", "test_failed": "failed its batch",
                "conflict": "in conflict", "sent_back": "sent back", "gone": "gone"}.get(pstatus, pstatus)
        why = f"prerequisite #{pid}, which it was started on before it merged, is {word}"
        s = self.store.get("sessions", item["session_id"]) if item["session_id"] else None
        started = (s or {}).get("started") or item["updated"]
        self.store.kv_set(f"prereq_restart:{iid}", str(pid))
        self.store.kv_del(f"early_deps:{iid}")
        self.store.update("work_items", iid, status="retried", review_kind=PREREQ_KIND,
                          notes=f"Restarted: {why}."[:500])
        live = self.store.query("SELECT id FROM sessions WHERE work_item_id=? AND status IN ('starting','running')",
                                (iid,))
        for x in live:
            self.kill_session(x["id"])           # the implementer's or the reviewer's; it ends as stopped, no retry
        if s and s["id"] not in {x["id"] for x in live}:
            self._free_worktree(s, keep_branch=False)
        new = self._next_attempt(self.store.get("work_items", iid), f"restart: {why}",
                                 "A prerequisite this attempt was started on changed before it merged, so the attempt "
                                 "was set aside. Start the work again on the code as it is now; the earlier attempt's "
                                 "changes are not in your worktree.", None, kind=PREREQ_KIND)
        if new:
            self.store.note_wait(new, "prerequisite_restart", why, ts=started)
        self.log("item", f"#{iid} restarted" + (f" as #{new}" if new else "") + f": {why}")
        return new


def early_saving(store, since, now):
    """[(start, end)] of the time dependents ran before their prerequisites merged (batch.start_on_ready): from the
    start to the last such prerequisite's merge, or to now while one is still waiting for its batch. An attempt
    restarted for a prerequisite saved nothing: its lost time is its own wait reason, prerequisite_restart."""
    out = []
    for r in store.query("SELECT k, v FROM kv WHERE k LIKE 'early_start:%'"):
        iid = r["k"].split(":", 1)[1]
        try:
            rec = json.loads(r["v"] or "{}")
        except ValueError:
            continue
        if store.kv_get(f"prereq_restart:{iid}"):
            continue
        end = 0.0
        for d in rec.get("deps") or []:
            hit = store.query("SELECT ts FROM item_status WHERE item_id=? AND status IN "
                              f"{MERGED + ('applied',)} ORDER BY ts LIMIT 1", (d,))
            row = store.get("work_items", d) or {}
            if hit:
                end = max(end, hit[0]["ts"])
            elif row.get("status") in EARLY_OK:
                end = max(end, now)
            else:
                end = 0.0                       # it never merged: nothing was saved
                break
        lo = max(float(rec.get("at") or 0), since)
        if end > lo:
            out.append((lo, end))
    return out
