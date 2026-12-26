"""Something outside an item must be done before the item can meet its pass mark.

A reviewer says so in its verdict (needs_first), a session by ending its report blocked. The orchestrator then writes the
item that comes first, with its own pass mark and fields, or names one that is there already; a reviewer's line is not
enough to work from. The blocked item waits for it like for any dependency and then goes on, with no attempt used up. When
the first one fails, is cancelled or could not do it, deadlock.py asks what to do, as for every dead dependency.

Limits: an item waits this way at most twice (all attempts counted), an item made this way may ask for one more and that
one for none, and no item is made for files whose own item already waits for this one.

What is stored: kv first:<root item id> = {"for": the root of the item it was made for, "waits": {item id: why}, "times": how often it was made to wait}; kv
first_ask:<item id>, what the orchestrator is told once you have answered the question on that item, and first_found:<item
id>, what the review found, which the question replaces on the item.
"""
import json
import time

from .canmeet import _numbers
from .status import gave_up

KIND = "needs_first"        # the review_kind of an attempt that waited: no round used
WHAT = "What must come first: "
NOTE = "Something else has to be done first: "      # begins the note of an item left to the user for that reason
MOST = 2                    # times one item may wait this way
DEPTH = 2                   # items made one for the other: the blocked one's, and one more
OPEN = ("queued", "proposed", "running", "review", "ready", "merging", "needs_input", "waiting_vgac", "held")


def need_of(raw):
    """A verdict's needs_first as {"what", "files", "why", "user_decides"}, or None when it names nothing."""
    if not isinstance(raw, dict) or not str(raw.get("what") or "").strip():
        return None
    files = raw.get("files") if isinstance(raw.get("files"), list) else []
    return {"what": str(raw["what"]).strip()[:600], "why": str(raw.get("why") or "").strip()[:600],
            "files": [str(f).strip().replace("\\", "/")[:300] for f in files if str(f).strip()][:20],
            "user_decides": raw.get("user_decides") is True}


class NeedsFirstMixin:
    # ---------------------------------------------------------------- what is known of an item
    def _first(self, item):
        rec = self._kv_json(f"first:{self._root(item)['id']}", {})
        return {"for": rec.get("for"), "waits": rec.get("waits") or {}, "times": rec.get("times") or 0}

    def _first_save(self, item, **new):
        self.store.kv_set(f"first:{self._root(item)['id']}", json.dumps({**self._first(item), **new}))

    def first_why(self, item, dead):
        """Why item was made to wait for dead (or an earlier attempt at it), or ""."""
        return next((why for i, why in self._first(item)["waits"].items() if self._root_of(int(i), dead)), "")

    def _waits_on(self, d, item):
        """Whether item d is an attempt at item, or waits for one, however many items lie between."""
        root, todo, seen = self._root(item)["id"], [d], set()
        while todo:
            row = self._latest_attempt(todo.pop())
            if not row or row["id"] in seen:
                continue
            seen.add(row["id"])
            if self._root(row)["id"] == root:
                return True
            todo += row["depends_on"]
        return False

    def no_wait(self, item):
        """Why this item may not be made to wait for another one again, new or there already, or ""."""
        rec = self._first(item)
        return "it does this at most twice for one item, and this one has already waited for " + " and ".join(f"#{i}" for i in rec["waits"]) \
            if rec["times"] >= MOST else ""

    def _cannot_wait_for(self, item, d):
        """Why the item may not wait for item d, or "". One that is merged already is fine: the next attempt takes it in."""
        row = self._latest_attempt(d)
        if not row or row["status"] == "cancelled":
            return f"#{d} is no item here, or was cancelled"
        if gave_up(row):
            return f"#{row['id']} could not be done"
        if any(self._root_of(int(i), row["id"]) for i in self._first(item)["waits"]):
            return f"it has waited for #{row['id']} already"
        return f"#{row['id']} waits for this item itself" if self._waits_on(d, item) else ""

    def no_first(self, item, files=()):
        """Why no further item may be made to come before this one, or "". files: what it would have to change."""
        from .engine import owns
        rec, stop = self._first(item), self.no_wait(item)
        if stop:
            return stop
        depth, up = 0, rec["for"]
        while up and depth <= DEPTH:
            row = self.store.get("work_items", up)
            depth, up = depth + 1, self._first(row)["for"] if row else None
        if depth >= DEPTH:
            return f"this item was itself made for #{rec['for']}, which was made for another item"
        for r in self.store.query(f"SELECT id, files FROM work_items WHERE status IN ({','.join('?' * len(OPEN))}) "
                                  "AND files<>'[]'", OPEN) if files else []:
            if all(owns(f, r["files"]) for f in files) and self._root(self.store.get("work_items", r["id"]))["id"] \
                    != self._root(item)["id"] and self._waits_on(r["id"], item):
                return f"#{r['id']} may change these files and itself waits for this item, so it would go round in a circle"
        return ""

    # ---------------------------------------------------------------- a reviewer's verdict
    def _put_first(self, item, need, findings, session):
        """The reviewer sent item back because of something outside it. True when that was dealt with here."""
        from .engine import owns
        if not need or need["files"] and all(not item["files"] or owns(f, item["files"]) for f in need["files"]):
            return False                                    # its own files: an attempt like any other
        iid, text = item["id"], "\n".join(findings)[:4000]
        self.store.update("work_items", iid, status="sent_back", review=text, review_kind=KIND,
                          notes=f"Something else must come first: {need['what']}"[:500])
        self.log("review", f"#{iid}: something else must come first: {need['what']}"[:300])
        self._free_worktree(session, keep_branch=True)
        detail = (f"{WHAT}{need['what']}\nFiles: {', '.join(need['files']) or '(none named)'}\n"
                  f"Why: {need['why'] or '(not said)'}\nThe reviewer's findings:\n{text[:2000]}")
        holders = [f"#{r['id']} [{r['status']}] {r['title'][:120]}" for r in self.store.query(
            f"SELECT id, title, status, files FROM work_items WHERE status IN ({','.join('?' * len(OPEN))}) AND id<>? "
            "AND files<>'[]' ORDER BY id", (*OPEN, iid)) if any(owns(f, r["files"]) for f in need["files"])]
        if holders:
            detail += "\nOpen items that may change these files:\n" + "\n".join(holders[:20])
        stop = self.no_first(item, need["files"])
        if stop:
            detail += f"\nNo further item can be made for it by AOS: {stop}."
        if need["user_decides"]:
            detail += ("\nThe reviewer thinks it needs a choice of the user's. Look first whether the project settles it already "
                       "(its theme, documents, earlier answers); if not, choose ask_user.")
        self._consult(self.store.get("work_items", iid), KIND, detail)
        return True

    def _ask_first(self, item, detail, question):
        """Ask the user. The answer goes to the orchestrator (first_answered), not to a session, which could not act on it."""
        chat = json.loads(item["chat"] or "[]") + [{"who": "orchestrator", "text": question, "ts": time.time()}]
        self.store.kv_set(f"first_ask:{item['id']}", detail)
        self.store.kv_set(f"first_found:{item['id']}", self.store.kv_get(f"first_found:{item['id']}") or item["review"])
        self.store.update("work_items", item["id"], status="needs_input", review=question, chat=json.dumps(chat),
                          notes=f"Question for you: {question}"[:500])

    def first_answered(self, item, answer=""):
        """Send such a question back to the orchestrator, with your answer or, while you are away, without. False when the
        item holds none."""
        detail = self.store.kv_get(f"first_ask:{item['id']}")
        if not detail:
            return False
        self.store.kv_set(f"first_ask:{item['id']}", "")
        if answer:
            chat = json.loads(item["chat"] or "[]") + [{"who": "you", "text": answer, "ts": time.time()}]
            self.store.update("work_items", item["id"], chat=json.dumps(chat), description=self._answered_description(
                item["description"], item["review"], "The user", answer, ""))
            detail += f"\nThe user was asked: {item['review'][:1000]}\nThe user answered: {answer[:3000]}"
        self._consult(self.store.get("work_items", item["id"]), KIND, detail)
        return True

    # ---------------------------------------------------------------- the orchestrator's answer
    def _first_missing(self, got):
        """What a reply that writes the item that comes first leaves out, as problem lines."""
        rows = got.get("items")
        w = rows[0] if isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict) else None
        if not w:
            return ['"first" takes exactly one item in "items"']
        out = [f'the item in "items" has no "{k}"' for k in ("title", "description", "pass_mark", "files") if not w.get(k)]
        if w.get("task_type") not in self.cfg["task_types"]:
            out.append('the item in "items" needs a "task_type" from the list')
        return out

    def first_problems(self, got, item):
        return self._first_missing(got) or self.cannot_meet_plan(got["items"], item)

    def _apply_needs_first(self, item, situation, action, reason, data, detail):
        """first or depend: the item waits and then goes on. Any other answer is handled with the other consults."""
        if action not in ("first", "depend") or situation != KIND and action == "depend":
            return False
        iid, findings = item["id"], self.store.kv_get(f"first_found:{item['id']}") or item["review"]
        if action == "depend":
            named = {d: self._cannot_wait_for(item, d) for d in _numbers(data.get("depends_on"))}
            ids = [d for d, stop in named.items() if not stop]
            stop = self.no_wait(item) or "" if ids else "; ".join(named.values()) or "the orchestrator named no item"
            if stop:
                self._to_user(item, situation, detail, f"AOS did not make it wait again, because {stop}.")
                return True
        else:
            stop = "; ".join(self._first_missing(data)) or self.no_first(item, self._file_list(data["items"][0]["files"]))
            if stop:
                self._to_user(item, situation, detail, f"AOS did not create that item, because {stop}.")
                return True
            w = data["items"][0]
            ids = [self.create_item(str(w["title"])[:200], str(w["description"]), w["task_type"], self._file_list(w["files"]),
                                    [], max(1, item["priority"] - 1),
                                    "queued" if self.cfg["auto_approve_plans"] else "proposed",
                                    notes=f"Must come before #{iid}: {reason}"[:300], pass_mark=str(w["pass_mark"]),
                                    tests=str(w.get("tests") or ""), plan_of=item, **self.part_fields(w))]
            self._first_save(self.store.get("work_items", ids[0]), **{"for": self._root(item)["id"]})
            self.copy_item_docs(item, ids[0])
        rec = self._first(item)
        self._first_save(item, times=rec["times"] + 1, waits={**rec["waits"], **{str(d): reason[:600] for d in ids}})
        names = ", ".join(f"#{d}" for d in ids)
        self.log("item", f"#{iid} waits for {names}, which must come first")
        if situation != KIND:                               # the session is blocked: it goes on where it stopped
            self._add_dependency(item, ids, str(data.get("answer") or "").strip())
            return True
        self.store.update("work_items", iid, depends_on=item["depends_on"] + [d for d in ids if d not in item["depends_on"]])
        s = self.store.get("sessions", item["session_id"]) if item["session_id"] else None
        self._next_attempt(self.store.get("work_items", iid), f"goes on after {names}",
                           f"Your work so far is in your worktree. This attempt waited for {names}, because: {reason}\n"
                           f"Look first at what that changed. What the review found before:\n{findings}", self._carry(s),
                           session=s, kind=KIND)
        return True
