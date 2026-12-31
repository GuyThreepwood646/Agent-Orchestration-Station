"""What keeps the work going with nobody at the screen.

orphan_tick(): an item marked running whose session is over would hold its files, and everything that waits on it,
for good. It happens when AOS stops between a session's end and the last step of its finish (a restart during the
targeted tests, for example). The finish is run again from the session's log, or the item is tried again.

chat_actions_tick(): the actions the orchestrator suggests in the chat wait for a click. The ones the settings
already allow without you (chat_auto_types) are carried out here instead."""
import json
import os
import threading
import time

ORPHAN_SECONDS = 120          # how long an item must look orphaned before it is acted on while AOS runs
CHAT_ACTION_SECONDS = 1800    # an older suggestion may no longer fit the work: it stays a button
# never cancel, pause or resume
AWAY_TYPES = ("plan", "retry", "answer", "approve_all", "merge", "note", "later", "reorder", "change", "send_back")


class UnattendedMixin:
    # ------------------------------------------------------------------ items whose session is gone
    def _orphans(self):
        """[(item, its last session or None)] of the items marked running that no session is working on."""
        out = []
        for it in self.store.query("SELECT * FROM work_items WHERE status='running'"):
            live = self.store.query("SELECT id FROM sessions WHERE work_item_id=? AND role IN ('implementer','report') "
                                    "AND status IN ('starting','running')", (it["id"],))
            sid = it["session_id"]
            if live or sid in self._finishing or sid in self.procs:
                continue
            out.append((it, self.store.get("sessions", sid) if sid else None))
        return out

    def orphan_tick(self, after=ORPHAN_SECONDS):
        if self.stopped or self._draining or not self.cfg.trusted:
            return
        seen, now = self.__dict__.setdefault("_orphan_seen", {}), time.time()
        found = self._orphans()
        for gone in set(seen) - {it["id"] for it, _ in found}:
            del seen[gone]
        for it, s in found:
            if now - seen.setdefault(it["id"], now) < after:
                continue
            del seen[it["id"]]
            self._settle_orphan(it, s)

    def _settle_orphan(self, item, s):
        again = f"refinish:{s['id']}" if s else ""
        if (s and s["status"] == "done" and not self.store.kv_get(again) and s["log_path"]
                and os.path.isfile(s["log_path"]) and s["worktree"] and os.path.isdir(s["worktree"])):
            self.store.kv_set(again, "1")                # once: a finish that fails twice is tried again as new work
            self.log("item", f"#{item['id']} was left running after s{s['id']} ended: finishing it now")
            with self._crit_lock:
                self._crit_n += 1
                self._finishing.add(s["id"])
            threading.Thread(target=self._refinish, args=(s["id"], s["exit_code"] or 0), daemon=True).start()
            return
        self.log("item", f"#{item['id']} was left running with no session working on it: trying it again")
        self._failed(item, "its session ended without the item being finished", "infra",
                     start_from=self._carry(s) if s and s["status"] == "done" else None)

    def _refinish(self, sid, code):
        try:
            self._finish_guarded(sid, code)
        finally:
            with self._crit_lock:
                self._finishing.discard(sid)
                self._crit_n -= 1

    # ------------------------------------------------------------------ chat suggestions
    def chat_auto_types(self):
        """The kinds of chat suggestion carried out without a click: with Work without me on, what moves the work
        forward; otherwise a merge, when automatic batches are on (it is reviewed and tested like any batch)."""
        if self.away:
            return AWAY_TYPES
        return ("merge",) if self.cfg["batch"]["auto"] else ()

    def chat_auto_line(self):
        return ", ".join(self.chat_auto_types()) or "none"

    def _auto_merge(self):
        """A suggested merge without a click: every hold of the automatic batches still counts."""
        if not self.store.query("SELECT id FROM work_items WHERE status='ready' LIMIT 1"):
            return None
        bid = self.maybe_auto_batch(now=True)
        if not bid:
            raise ValueError("automatic batches are held or one is running")
        return bid

    def chat_actions_tick(self):
        kinds = self.chat_auto_types()
        if not kinds or self.paused or self.stopped or self._draining or self.talking or not self.cfg.trusted:
            return
        told = self.__dict__.setdefault("_chat_told", set())
        for m in reversed(self._orch_chat()):
            if m.get("who") == "you" or time.time() - m.get("ts", 0) > CHAT_ACTION_SECONDS:
                return                                   # answered since, or too old
            for a in m.get("actions") or []:
                if a.get("status") != "pending" or a.get("type") not in kinds:
                    continue
                if a.get("type") == "plan":
                    self.mark_owner_plan(str(a.get("goal") or ""))     # your chat request, carried out for you
                try:
                    with self._action_lock:
                        self._talk_action(m["ts"], a["id"], True, auto=True)
                except Exception as e:                   # noqa: BLE001  (tried again at the next tick)
                    if (m["ts"], a["id"]) not in told:
                        told.add((m["ts"], a["id"]))
                        self.log("orchestrator", f"chat suggestion waits: {a['label'][:120]}: {e}")
