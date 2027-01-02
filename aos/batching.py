"""The batch: the engine's merge step. _run_batch picks what waits to land, _batch merges it in the integration
worktree, runs the base and batch tests, searches for the culprit when they fail, and lands what passes;
_base_failed queues the one repair item for a base branch that fails its own tests. Moved out of engine.py unchanged."""
import os
import re
import subprocess
import threading
import time

from . import git_ops, remote, setlanding, wtsetup
from .config import batch_check_order
from .engine import (HOLD_WAITS, INTEGRATION_BRANCH, NO_WINDOW, _BaseFails, _BatchWaitsElsewhere, _RescuedBase,
                     _excerpt, _first_lines, claims_overlap, split_command)
from .gitsync import RemoteHold


class BatchMixin:
    def _run_batch(self):
        self._need_trust()
        blocker = self._main_checkout_blocker()
        if blocker:
            raise ValueError(blocker)
        self.batch_hold = None
        if not self.batch_lock.acquire(blocking=False):
            raise ValueError("a batch is already running")
        ready = self.store.query("SELECT * FROM work_items WHERE status='ready' ORDER BY ready_at")
        # The repair of a failing base goes by itself: nothing else can pass before it has landed.
        ready = [it for it in ready if self._is_base_fix(it)][:1] or ready[:int(self.cfg["batch"]["max_items"])]
        held = []
        for it in ready:
            bad = self._protect_unapproved(it)
            if bad:                  # it reached ready some other way: still only the user lets it through
                self._block_protected(it, bad)
                held.append(it["id"])
        ready = [it for it in ready if it["id"] not in held]
        # A dependent started on unmerged prerequisites lands with them or after them (earlystart.py).
        ready = self.early_batch(ready)
        if not ready:
            self.batch_lock.release()
            raise ValueError("nothing is ready to merge" + (
                f"; {', '.join(f'#{i}' for i in held)} changes protected files and waits for you in Needs you"
                if held else ""))
        for it in ready:
            self.store.update("work_items", it["id"], status="merging")
        bid = self.store.insert("batches", status="running", items=[i["id"] for i in ready], started=time.time())
        threading.Thread(target=self._batch, args=(bid, ready), daemon=True).start()
        return bid

    def _classify_failure(self, candidates, conflicted, good, failing, whole_ok, context, test):
        """The batch_failures row for a batch that did not merge cleanly, or None. Reads what the bisect
        did and changes nothing in it. An item that failed with nothing else merged failed alone. One that
        failed only with others merged is tried once on its own (batch.probe_interactions): if it passes,
        the failure needed those others, an interaction. If the whole batch failed and then everything
        passed, no item can be blamed: unknown. A flaky test that fails in the batch but passes on the probe
        is also recorded as an interaction: read the counts with that in mind."""
        by_id = {i["id"]: i for i in candidates + conflicted}
        involved, outcome = [], None
        if failing:
            probe = self.cfg["batch"].get("probe_interactions", True)
            outcome = "single_culprit"
            for it in failing:
                ctx = context.get(it["id"], [])
                alone = True if not ctx else None
                if alone is None and probe:
                    try:
                        alone = not test([it])          # fails alone: it is a culprit by itself
                    except Exception:                   # noqa: BLE001
                        alone = None
                if alone is None:
                    outcome = "unknown" if outcome == "single_culprit" else outcome
                    involved += [it["id"]]
                elif alone:
                    involved += [it["id"]]
                else:
                    outcome = "interaction"
                    involved += [it["id"], *ctx]
        elif candidates and whole_ok is False:
            outcome, involved = "unknown", [i["id"] for i in candidates]      # failed once, then all passed
        elif conflicted:
            outcome, involved = "conflict", [i["id"] for i in conflicted]
        if not outcome:
            return None
        involved = list(dict.fromkeys(involved))
        claims = [(by_id[i]["files"] or []) for i in involved if i in by_id]
        shared = any(claims_overlap(a, b) for n, ca in enumerate(claims) for cb in claims[n + 1:]
                     for a in ca for b in cb)
        return {"outcome": outcome, "items": involved, "shared_file": int(shared),
                "task_types": [by_id[i]["task_type"] for i in involved if i in by_id]}

    def _record_merge(self, it, s, new_head, base_head):
        """Record the size of an item's change and the base head it landed in. Runs before its branch is
        removed. The size is measured from the base before this batch, not from the session's base_commit:
        a retry that resumed an earlier attempt's work starts there, and would count only its own step.
        A failure is logged and never stops the merge."""
        fields = {"merge_sha": new_head}
        try:
            text = git_ops.git(self.repo, "diff", "--shortstat", f"{base_head}...{s['branch']}")
            files = re.search(r"(\d+) files? changed", text)
            added = re.search(r"(\d+) insertions?\(\+\)", text)
            removed = re.search(r"(\d+) deletions?\(-\)", text)
            fields.update(diff_files=int(files.group(1)) if files else 0,
                          diff_added=int(added.group(1)) if added else 0,
                          diff_removed=int(removed.group(1)) if removed else 0)
        except Exception as e:
            self.log("batch", f"#{it['id']}: change size not recorded: {e}"[:300])
        try:
            self.store.update("work_items", it["id"], **fields)
        except Exception as e:
            self.log("batch", f"#{it['id']}: merge record not saved: {e}"[:300])

    def _record_applied(self, it, patch):
        """Local Mode's record_merge: the size of the item's change, from its patch."""
        try:
            lines = patch.splitlines()
            self.store.update("work_items", it["id"], diff_files=len(git_ops.patch_files(patch)),
                              diff_added=sum(1 for l in lines if l.startswith("+") and not l.startswith("+++")),
                              diff_removed=sum(1 for l in lines if l.startswith("-") and not l.startswith("---")))
        except Exception as e:                                  # noqa: BLE001
            self.log("batch", f"#{it['id']}: change size not recorded: {e}"[:300])

    def _integration_wt(self, base_head):
        """The integration worktree, made at base_head when it is missing."""
        wt = os.path.join(self.cfg.worktree_root, "_integration")
        if not os.path.isdir(wt):
            git_ops.prune(self.repo)
            if self.local_mode:
                git_ops.add_detached_worktree(self.repo, wt, base_head)
            else:
                git_ops.git(self.repo, "worktree", "add", "-f", "-B", INTEGRATION_BRANCH, wt, base_head)
        return wt

    def _integration_ops(self, wt, base_head, sessions, note, bid=None):
        """(build, test, state) on the integration worktree. build(items) resets it to base_head and merges
        them, returning those that conflict; test(items) builds and runs the checks. state counts the runs
        and holds what the last one said: its "output", and its "fault" ("timeout" or "busy") when it was
        the machine that failed rather than a check's exit code."""
        local = self.local_mode
        state = {"runs": 0, "probing": False, "output": "", "fault": ""}
        lfs_checked = []
        said = []                                # the log of the run's latest command

        def say(msg):
            said.append(msg)
            note(msg)

        def build(subset):
            if local:
                git_ops.git(wt, "checkout", "-q", "-f", "--detach", base_head)
            else:
                git_ops.git(wt, "checkout", "-q", "-f", "-B", INTEGRATION_BRANCH, base_head)
            git_ops.git(wt, "clean", "-q", "-fd")
            conflicts = []
            for it in subset:
                if local:
                    patch = self._read_patch(it["id"])
                    ok, msg = git_ops.check_patch(wt, patch)
                    if ok:
                        git_ops.apply_patch(wt, patch)
                    else:
                        conflicts.append(it)
                        note(f"conflict applying #{it['id']}'s patch: {msg[:300]}")
                    continue
                br = sessions[it["id"]]["branch"]
                r = git_ops.git(wt, "merge", "--no-ff", "--no-edit", "-m", f"Merge #{it['id']} {it['title']}",
                                br, check=False, ident=not git_ops.has_identity(wt))
                if r.returncode != 0:
                    git_ops.git(wt, "merge", "--abort", check=False)
                    conflicts.append(it)
                    note(f"conflict merging #{it['id']} ({br})")
            if not lfs_checked:                  # once a batch: the checks must see real assets
                lfs_checked.append(True)
                line = self._fill_lfs(wt, "the integration worktree")
                if line:
                    note(line)
            return conflicts

        def test(subset):
            said.clear()
            state["fault"] = ""
            try:
                return test_run(subset)
            finally:
                state["output"] = "\n".join(said)
                self._stop_dev_server(0)       # the batch's dev server (for_batch) never outlives the checks

        def test_run(subset):
            if build(subset):
                return False
            checks = batch_check_order(self.cfg)       # fast checks first: a cheap failure stops before Unity
            if not checks:
                return True
            if bid and not state['probing']:
                state['runs'] += 1
                self.store.update("batches", bid, test_runs=state['runs'])
            ids = ", ".join(f"#{i['id']}" for i in subset)
            note(f"\n=== {'probe run (not counted)' if state['probing'] else 'test run ' + str(state['runs'])}: "
                 f"base + {ids or 'nothing'} ===")
            timeout = self.cfg["test_timeout_minutes"] * 60
            row = self.store.get("batches", bid) if bid else None
            tag = self._batch_tag(bid, row["started"]) if row else None
            cmd, legacy = self._ws_install()
            run_env = None
            if self._ws_active("integration"):
                # The install rule: once per new integration worktree, and again when a lockfile changed.
                try:
                    prep = self._prepare_worktree(wt, "integration", os.path.join(self.logs, "prep-integration.log"),
                                                  "integration")
                except wtsetup.SetupError as e:
                    note(f"preparing the integration worktree failed: {e}")
                    raise RuntimeError(f"preparing the integration worktree failed: {e}") from e
                if prep["info"]["ran"]:
                    note(f"installed in {prep['info']['secs']} s ({cmd})")
                run_env = {**os.environ, **prep["env"]}
                dv = self.cfg["dev_server"]
                if dv["for_batch"] and (dv["command"] or "").strip():
                    try:
                        self._start_dev_server(0, wt, prep, os.path.join(self.logs, "dev-integration.log"))
                    except wtsetup.SetupError as e:
                        note(f"the dev server did not start: {e}")
                        raise RuntimeError(f"the dev server did not start: {e}") from e
            for c in [cmd if legacy else "", *checks]:
                if not c:
                    continue
                said.clear()
                say(f"$ {c}")
                tool = self.tools.tool_of(split_command(c))
                if tool:
                    t = self.tools.spec(tool)
                    argv = split_command(c)
                    if (tool == "unity" and "-runTests" in argv and "-testFilter" not in argv
                            and int(t.get("shards", 1) or 1) > 1 and not local):      # shards copy HEAD
                        code, out = self._unity_sharded(argv, wt, int(t["shards"]), say, tag=tag)
                    else:
                        code, out = self.tools.run(tool, argv, wt, t.get("timeout_minutes", 15) * 60, self._fits_tool,
                                                   tag=tag, say=say, budget=True)
                    say(out[-20000:])
                    if code == -1:                    # aos.tools: timed out, stayed busy, or had no room
                        state["fault"] = "timeout" if "timed out" in out else "busy"
                    if tool == "unity":
                        st = git_ops.git(wt, "status", "--porcelain", "--untracked-files=all", check=False).stdout
                        metas = [l[3:] for l in st.splitlines() if l.startswith("??") and l.endswith(".meta")]
                        if metas:
                            note("WARNING: Unity made .meta files that are not in git. These assets get a new guid "
                                 "on every machine, so references to them can break:\n  " + "\n  ".join(metas[:30]))
                elif not local and remote.wanted(self.cfg, c) and (res := remote.run(self.cfg, self.repo, wt, c, timeout, say, store=self.store, batch_id=bid,
                                                                                    results_dir=os.path.join(self.logs, f"batch-{bid}-results"))):
                    code, out = res
                    say(out[-20000:])
                    if code == "timeout":
                        say(f"timed out after {timeout / 60:g} minutes")
                        state["fault"] = "timeout"
                        return False
                else:
                    try:
                        p = subprocess.run(c, shell=True, cwd=wt, capture_output=True, text=True,
                                           encoding="utf-8", errors="replace", timeout=timeout,
                                           creationflags=NO_WINDOW,
                                           env={**(run_env or os.environ), "AOS_SESSION_TAG": tag} if tag else run_env)
                    except subprocess.TimeoutExpired:
                        say(f"timed out after {timeout / 60:g} minutes")
                        state["fault"] = "timeout"
                        return False
                    say((p.stdout + p.stderr)[-20000:])
                    code = p.returncode
                if code != 0:
                    say(f"exit {code}: FAIL")
                    return False
            note("PASS")
            return True

        return build, test, state

    def _batch(self, bid, items):
        log_path = os.path.join(self.logs, f"batch-{bid}.log")
        self.store.update("batches", bid, log_path=log_path)
        logf = open(log_path, "a", encoding="utf-8")

        def note(msg):
            logf.write(msg + "\n")
            logf.flush()

        sessions = {i["id"]: self.store.get("sessions", i["session_id"]) for i in items}
        base = self.cfg["base_branch"]
        local = self.local_mode
        state = {"runs": 0, "probing": False}
        landed = False                     # the base branch moved: push it (remote.push) once the lock is free
        try:
            if not local:
                self._sync_before_batch(note)       # remote.sync: fast-forward to the remote, or hold if diverged
            # Local Mode: the integration worktree is detached at a snapshot of the checkout as it is now.
            base_head = git_ops.snapshot(self.repo) if local else git_ops.rev(self.repo, base)
            wt = self._integration_wt(base_head)

            # A workspace's change-set items are tested here but land with the rest of their set.
            units = self._set_units(items, sessions)
            build, test, state = self._integration_ops(wt, base_head, sessions, note, bid)

            # 1. Merge everything once; anything that conflicts drops out of the batch.
            items = self.early_order(items)          # prerequisites before the dependents started on them
            conflicted = build(items)
            # A dependent started on a prerequisite of this batch never lands without it: when the prerequisite
            # conflicts or is blamed, the dependent drops out unblamed and goes back to ready (an "orphan").
            ids = {i["id"] for i in items}
            early = {i["id"]: set(self.early_built_on(i["id"])) & ids for i in items}
            orphans = []

            def orphaned(it):
                gone = {o["id"] for o in conflicted + orphans} | set(blamed)
                return sorted(early.get(it["id"], set()) & gone)

            blamed = {}                     # failing item id -> the output of the run it is blamed for
            for it in items:
                if orphaned(it):
                    orphans.append(it)
            conflicted = [i for i in conflicted if i not in orphans]
            candidates = [i for i in items if i not in conflicted and i not in orphans]

            # 2. Test the whole batch once. Only if it fails, split it to find the culprits.
            seen = {"whole": None}          # for the failure record only: how the first test of everything went
            context = {}                    # failing item id -> ids merged with it when it failed

            results = {}                    # ids tested -> (ok, fault, output): no combination runs twice by chance
            # Set once the base has passed by itself. The repair of a failing base is judged on its own result:
            # the base is known to fail without it.
            base_ok = [True] if any(self._is_base_fix(i) for i in items) else []

            def run(subset, again=False):
                key = tuple(sorted(i["id"] for i in subset))
                if again or key not in results:
                    ok = test(subset)
                    results[key] = (ok, state["fault"], state["output"])
                return results[key]

            def check_base():
                """Before anything is blamed: does the base pass by itself? Raises when it does not."""
                key = (git_ops.rev(self.repo, f"{base_head}^{{tree}}"), self.cfg["test_command"],
                       tuple(self.cfg["batch_checks"]))
                if not self._base_checks.get(key):
                    ok, fault, out = run([])
                    if fault:
                        raise RuntimeError(f"the tests could not run on {base} alone: {_first_lines(out)}")
                    if not ok:
                        # Not remembered: the failure may have been the machine's, so the next batch asks again.
                        where = "your checkout" if local else f"{base} {base_head[:8]}"
                        err = _BaseFails(f"the base branch ({where}) fails its own tests: {_first_lines(out)}",
                                         key[0], out)
                        # Blame nobody, but an item whose own full run passes on this base may land (it can be
                        # the repair). One run per item and base; a run that fails or cannot run says nothing.
                        for it in alive:
                            if (key[0], it["id"]) in self._alone_tried or early.get(it["id"]):
                                continue            # one started on a prerequisite never lands alone
                            self._alone_tried.add((key[0], it["id"]))
                            ok1, fault1, _ = run([it])
                            if fault1:              # the machine said nothing about the item: stop, try it later
                                self._alone_tried.discard((key[0], it["id"]))
                                raise err
                            if ok1:
                                raise _RescuedBase(it, err)
                        raise err
                    self._base_checks[key] = True
                self._base_red.pop(key[0], None)
                base_ok.append(True)

            def resolve(good, cand):
                keep = []
                for unit in cand:           # the halves go in order, so a prerequisite is decided first
                    if any(orphaned(i) for i in unit):
                        orphans.extend(unit)
                    else:
                        keep.append(unit)
                cand = keep
                if not cand:
                    return good, []
                flat = [i for unit in cand for i in unit]
                ok, fault, out = run(good + flat)
                if seen["whole"] is None:
                    seen["whole"] = ok
                if ok:
                    return good + flat, []
                # Something that passed already shows the base does; otherwise ask it, once.
                if not good and not base_ok and fault != "busy":
                    check_base()
                if len(cand) == 1:                  # one item, or one change set's part: it stays together
                    first = fault
                    ok, fault, out = run(good + flat, again=True)
                    names = ", ".join(f"#{i['id']}" for i in flat)
                    if ok:
                        note(f"{names} passed when run again: the first failure was not repeatable")
                        return good + flat, []
                    # Twice out of time on a base that passes is the item's doing; any other machine
                    # fault says nothing about it.
                    if fault and not (fault == first == "timeout"):
                        raise RuntimeError(f"the tests could not run for {names}: {_first_lines(out)}")
                    if not good and not base_ok:
                        check_base()
                    for i in flat:
                        context[i["id"]] = [g["id"] for g in good]
                        blamed[i["id"]] = out
                    return good, flat
                if fault == "busy":                 # splitting would only wait for the same tool again
                    raise RuntimeError(f"the tests could not run: {_first_lines(out)}")
                mid = len(cand) // 2
                good, fa = resolve(good, cand[:mid])
                good, fb = resolve(good, cand[mid:])
                return good, fa + fb

            alive = [i for i in candidates if not i["change_set"] or i["change_set"] not in units]
            rescued = None
            try:
                good, failing = resolve([], [[i] for i in alive])
                # Then each change set's part (what is already held included), on top of what lands.
                parts = []
                for cs, held in units.items():
                    new = [i for i in candidates if i["change_set"] == cs]
                    if new:
                        parts.append(held + new)
                with_sets, set_failing = resolve(good, parts)
                set_good = with_sets[len(good):]
                failing += set_failing
            except _RescuedBase as r:       # a failing base: only this item lands, the rest wait unblamed
                rescued = r
                good, failing, set_good = [r.item], [], []
                note(f"\n#{r.item['id']} passes its own full test run although the base fails: it lands alone")
            def probe(subset):
                state["probing"] = True
                try:
                    ok, fault, _ = run(subset)
                    if fault:
                        raise RuntimeError("the probe could not run")
                    return ok
                finally:
                    state["probing"] = False

            try:                            # a record only: nothing below depends on it
                if rescued:
                    raise RuntimeError("a failing base, not the items")      # no reason recorded for a rescue
                failure = self._classify_failure(candidates, conflicted, good, failing, seen["whole"], context,
                                                 probe)
            except Exception as e:                                  # noqa: BLE001
                failure = None
                note(f"batch failure not classified: {e}")

            # 3. Fast-forward the base branch to the tested combination. (Local Mode: apply it to the checkout.)
            held_files, applied_ok = [], True
            if good and local:
                build(good)
                combined = git_ops.diff_patch(wt, base_head)
                bpatch = self._batch_patch_path(bid)
                self._write_patch_file(bpatch, combined)
                ok, msg = git_ops.check_patch(self.repo, combined)
                if ok:
                    git_ops.apply_patch(self.repo, combined)
                    note("\napplied to your checkout (unstaged, nothing committed)")
                else:
                    applied_ok = False
                    held_files = self._files_in_the_way(msg, combined)
                    note(f"\nHELD: the tested patch does not apply over your changes to: {', '.join(held_files)}\n{msg}")
                rows = self._local_batches()
                rows.append({"batch": bid, "at": time.time(), "status": "applied" if applied_ok else "held",
                             "items": [{"id": g["id"], "files": self._patch_files(g["id"])} for g in good],
                             "held_files": held_files, "patch": bpatch})
                self._save_local_batches(rows)
                new_head = None
            elif good:
                build(good)
                new_head = git_ops.rev(wt, "HEAD")
                if git_ops.rev(self.repo, base) != base_head:
                    raise _BatchWaitsElsewhere(f"{base} moved while the batch ran; items go back to ready")
                self._fast_forward_base(base, new_head, note)
                landed = True
                note(f"\n{base} advanced to {new_head[:10]}")
            for it in good:
                if local:
                    self.store.update("work_items", it["id"], status="applied" if applied_ok else "held",
                                      notes=(f"Applied to your checkout in batch {bid} (not committed)." if applied_ok
                                             else f"Batch {bid} is held: your changes are in the way of "
                                                  f"{', '.join(held_files[:5])}."))
                    s = sessions[it["id"]]
                    self._record_applied(it, self._read_patch(it["id"]))
                    if applied_ok:
                        self.contracts_after_merge(it, s)
                        self._workspace_contract_docs(it, s)
                    self._release_wt(s["worktree"], None)
                    self.store.update("sessions", s["id"], worktree=None)
                    continue
                self.store.update("work_items", it["id"], status="merged", notes=f"Merged in batch {bid}.")
                self.checks_ui_merged(it)
                s = sessions[it["id"]]
                self._record_merge(it, s, new_head, base_head)
                self.contracts_after_merge(it, s)
                self._workspace_contract_docs(it, s)
                self._release_wt(s["worktree"], s["branch"])
                self.store.update("sessions", s["id"], worktree=None)
                self._drop_ancestor_branches(it)
            if set_good:
                # The base as it is once the other items have landed: what the landing compares against.
                now = (git_ops.snapshot(self.repo) if local else base) if good and applied_ok else base_head
                tree = git_ops.rev(self.repo, f"{now}^{{tree}}")
                for it in set_good:
                    cs = it["change_set"]
                    self.store.kv_set(f"set_base:{cs}", tree)
                    self.store.update("work_items", it["id"], status="held",
                                      notes=f"Passed batch {bid}; waits for the rest of change set {cs} to land.")
                    s = sessions[it["id"]]
                    if s["worktree"] and git_ops.is_lane(s["worktree"]):
                        self._free_worktree(s, keep_branch=True)         # the lane serves the next item
            if rescued:
                for it in items:
                    if self.store.get("work_items", it["id"])["status"] == "merging":
                        self.store.update("work_items", it["id"], status="ready",
                                          notes=f"Batch {bid}: the base fails its own tests; waits unblamed.")
            # An item dropped for a conflict with work that did not land: if it merges cleanly onto what did land
            # (or the unchanged base), it is ready again, with no new attempt and no round used. Its next batch
            # tests it, so this never means landed.
            if conflicted and not local and not set_good:
                tip = new_head if good else base_head
                still = []
                for it in conflicted:
                    try:
                        clean = self._merges_onto(wt, tip, sessions[it["id"]]["branch"])
                    except Exception:                                   # noqa: BLE001  (the base has moved: any doubt is a conflict)
                        clean = False
                    if clean:
                        self.store.update("work_items", it["id"], status="ready",
                                          notes=f"Batch {bid}: its conflict was with work that did not land.")
                        note(f"#{it['id']} merges cleanly onto what landed: ready again, no new attempt")
                    else:
                        still.append(it)
                conflicted_redo = still
            else:
                conflicted_redo = conflicted
            for it in conflicted_redo:
                self._redo_after_conflict(it, sessions[it["id"]], bid)
            for it in orphans:
                if self.store.get("work_items", it["id"])["status"] == "merging":
                    gone = ", ".join(f"#{p}" for p in orphaned(it)) or "its prerequisite"
                    self.store.update("work_items", it["id"], status="ready",
                                      notes=f"Batch {bid}: not landed, because {gone}, which it was started on, did not land.")
                    note(f"#{it['id']} not landed: {gone}, which it was started on, did not land")
            for it in failing:
                self.store.update("work_items", it["id"], status="test_failed", notes=f"Batch {bid}: tests failed.",
                                  review="The full test suite failed with this item merged.")
                self._next_attempt(it, "tests failed in batch",
                                   "A previous attempt is already in your worktree. With it merged, the test suite "
                                   "failed. Fix it so the tests pass. The failing run's output:\n\n```\n"
                                   + _excerpt(blamed.get(it["id"], "")) + "\n```",
                                   self._carry(sessions[it["id"]]), session=sessions[it["id"]])
            self.contracts_drift(items, sessions, note)
            if rescued and applied_ok:
                self._base_red.pop(rescued.base_fails.tree, None)    # the item passed on it: the new base is tested
            elif rescued:                                            # nothing landed (a patch held): still red
                try:
                    self._base_failed(rescued.base_fails)
                except Exception as err:                        # noqa: BLE001
                    self.log("error", f"could not queue a repair of the base branch: {err}"[:300])
            if failure:
                try:
                    self.store.insert("batch_failures", batch_id=bid, ts=time.time(), **failure)
                except Exception as e:                              # noqa: BLE001
                    self.log("batch", f"batch {bid}: failure record not saved: {e}"[:300])
            self._hold_streak = 0
            self.store.update("batches", bid, status="done" if applied_ok else "held", merged=[i["id"] for i in good],
                              failed=[i["id"] for i in conflicted_redo + failing], ended=time.time(),
                              test_runs=state["runs"])
            self.log("batch", f"batch {bid}: merged {len(good)}, conflicts {len(conflicted_redo)}, "
                              f"test failures {len(failing)}, {state['runs']} test run(s)"
                              + (f", {len(set_good)} held for a change set" if set_good else "")
                              + (f", {len(orphans)} held back with a prerequisite that did not land" if orphans else ""))
        except Exception as e:
            note(f"ERROR: {e}")
            for it in items:
                if self.store.get("work_items", it["id"])["status"] == "merging":
                    self.store.update("work_items", it["id"], status="ready")
            self.store.update("batches", bid, status="error", ended=time.time(), test_runs=state["runs"])
            self.log("error", f"batch {bid}: {e}")
            # Do not rerun the whole batch every 2 seconds: wait for a manual run or 10 minutes, and longer each
            # time while nobody is there to look. (A sync hold has its own Needs you card and waits for it instead.)
            if not isinstance(e, (RemoteHold, _BatchWaitsElsewhere)):
                wait = HOLD_WAITS[min(self._hold_streak, len(HOLD_WAITS) - 1)] if self.away else HOLD_WAITS[0]
                self._hold_streak += 1
                self._hold_set_at = time.time()
                self.batch_hold = (self._hold_set_at + wait * 60, str(e))
            if isinstance(e, _BaseFails):
                try:
                    self._base_failed(e)
                except Exception as err:                            # noqa: BLE001
                    self.log("error", f"could not queue a repair of the base branch: {err}"[:300])
        finally:
            logf.close()
            self.batch_lock.release()
        if landed:
            self._after_landing()
            self.capture_screens_soon()
        if self.workspace_role():
            setlanding.advance(self.workspace)

    def _merges_onto(self, wt, head, branch):
        """Does branch merge cleanly onto head? Tried in the integration worktree; nothing is kept."""
        git_ops.git(wt, "checkout", "-q", "-f", "-B", INTEGRATION_BRANCH, head)
        git_ops.git(wt, "clean", "-q", "-fd")
        r = git_ops.git(wt, "merge", "--no-ff", "--no-edit", "-m", "probe", branch, check=False,
                        ident=not git_ops.has_identity(wt))
        if r.returncode != 0:
            git_ops.git(wt, "merge", "--abort", check=False)
        return r.returncode == 0

    # A base branch that fails its own tests blocks every merge. While you are away AOS queues one repair of it
    # (once per base commit's content), and that repair is merged by itself, ahead of what waits.
    def _base_failed(self, e):
        self._base_red[e.tree] = n = self._base_red.get(e.tree, 0) + 1
        if not self.away or self.paused or self._draining or self.local_mode or n < 2 \
                or self.store.kv_get(f"base_fix_for:{e.tree}"):
            return None
        types = self.cfg["task_types"]
        tool = self.tools.tool_of(split_command((e.output.strip().splitlines() or [""])[0].removeprefix("$ ")))
        kind = next((t for t in (["unity-editor"] if tool == "unity" else []) + ["bugfix", "debugging", "feature"]
                     if t in types), None)
        if not kind:
            return None
        base = self.cfg["base_branch"]
        iid = self.create_item(
            f"Repair {base}: it fails its own tests",
            f"The {base} branch fails the project's test command with nothing merged into it, {n} batches in a row, so "
            "no work can merge. Find the cause and fix it with the smallest change. Fix the code, or a test that is "
            "wrong; never delete, skip or weaken a test to make it pass. If the tests pass in your worktree as it is, "
            "change nothing and say so in your report.\n\nThe failing run's output:\n\n```\n" + _excerpt(e.output) + "\n```",
            kind, priority=1, pass_mark="The project's test command passes.")
        self.store.kv_set(f"base_fix:{iid}", e.tree)
        self.store.kv_set(f"base_fix_for:{e.tree}", str(iid))
        self.log("away", f"{base} failed its own tests {n} batches in a row: queued #{iid} to repair it")
        return iid

    def _is_base_fix(self, item):
        return bool(self.store.kv_get(f"base_fix:{self._root(item)['id']}"))

    def _set_units(self, items, sessions):
        """{change set id: its items already held here} for the sets this batch's items belong to. Adds those
        items' sessions. Empty outside a workspace."""
        if not self.workspace_role():
            return {}
        units = {}
        for cs in dict.fromkeys(i["change_set"] for i in items if i["change_set"]):
            units[cs] = setlanding.held_items(self, cs)
            for h in units[cs]:
                sessions[h["id"]] = self.store.get("sessions", h["session_id"])
        return units

