"""Chapters, records and curation: the parts of the orchestrator's memory that outlive one conversation.

A chapter is the span one orchestrator conversation covers (engine._orch_call). This module decides when a
chapter ends (the user's chosen way of breaking up work, or AOS's default rule), runs the close-out
(the outgoing orchestrator writes its summary and curates the records; the incoming one reads back what
it understood), keeps the records (aos/records.py) up to date from accepted work, and gives each
orchestrator request the records section of its brief.

Mixed into Engine; it uses the engine's store, config, log and orchestrator call.
"""
import json
import os
import re
import threading
import time

from . import providers
from .policy import cut_section
from .records import (HARD_FACTOR, LESSONS, RULES, WORKSPACE, WORKSPACE_SECTION, Records, slug, split_by_member,
                      today, workspace_records)
from .rulekeep import RulesMixin

MODES = ("epics", "goals", "auto")

# Knowledge-file headings (lowercased) that hold the planner's list of what to do next: no worker gets them.
PLANNER_HEADINGS = frozenset({"open items in order", "open items", "open", "open items and active findings"})

# Room kept under the refusal limit for the count line that closes a close-out file.
CLOSE_MARGIN = 100
SUMMARY_CUT = "\n(the summary is cut here to fit the file)"
NOTES_CUT = "\n... (the rest of the notes did not fit this file)"


def cut_at_sentence(text, limit):
    """The text up to its last sentence end within `limit` characters; empty when there is none."""
    if len(text) <= limit:
        return text
    ends = [m.end() for m in re.finditer(r"[.!?](?=\s|$)", text[:limit])]
    return text[:ends[-1]] if ends else ""


def chapter_text(head, summary, notes, merged, budget, cap):
    """A chapter's close-out file. The header, the summary and the notes come first: the summary is cut at a
    sentence end when they are over the budget, and the notes are cut at a line only when they alone pass the
    cap (the records refusal limit). Then merged lines while the file stays within the budget, then a count line
    for the rest. `merged` holds the lines, one per merged item."""
    summary = summary or "(the outgoing orchestrator wrote none)"
    notes_text = "\n".join(f"{i + 1}. {n}" for i, n in enumerate(notes)) or "(none)"

    def frame(s, n):
        return head + f"## Summary\n{s}\n\n## Notes for the next orchestrator\n{n}\n\n## Merged in this chapter\n"

    room = budget - len(frame("", notes_text)) - len(SUMMARY_CUT)
    if len(summary) > room:
        summary = cut_at_sentence(summary, max(room, 0)) + SUMMARY_CUT
    limit = cap - CLOSE_MARGIN
    room = limit - len(frame(summary, ""))
    if len(notes_text) > room:
        keep = notes_text[:max(room - len(NOTES_CUT), 0)]
        cut = keep.rfind("\n")
        notes_text = (keep[:cut] if cut > 0 else keep) + NOTES_CUT

    def body(k):
        rows = "".join(f"{line}\n" for line in merged[:k]) or ("(none)\n" if not merged else "")
        more = f"and {len(merged) - k} more: see STATE.md\n" if k < len(merged) else ""
        return frame(summary, notes_text) + rows + more

    k = 0
    while k < len(merged) and len(body(k + 1)) <= budget:
        k += 1
    return body(k)

# The records part of every orchestrator request: in full at the start of a conversation, after that
# only what is new (work to fold in) and a reminder of the format.
RECORDS_BRIEF = """
## Project records
Curated records live in {root} (read them with your file tools when they bear on the request; nobody
else keeps them for you):
{index}
The state generated from AOS's database: {state}
This chapter's knowledge file: {knowledge}

Your JSON reply may also carry:
- "records": edits to the records, each {{"file": "knowledge/<name>.md" | "LESSONS.md" | "chapters/<n>.md" |
  "archive/<name>.md", "op": "append" | "replace" | "write" | "move", "text": "...", "old": "...", "to": "..."}}.
  "replace" swaps "old" (which must occur once) for "text"; "move" moves "file" to "to" (into archive/).
  Every fact cites its evidence (a report path, an item id); every lesson carries a date and a review date.
  A new ruling names the one it replaces. Keep each file within its budget: move closed parts to archive/.
- "proposals": changes to {rules} for the user to approve, each {{"text": "...", "old": "...", "why": "..."}}
  (without "old", the text is added at the end; "text": "" removes "old"). To rewrite the whole file, send {{"text": "<the whole new
  file>", "whole": true, "why": "..."}}. Keep each proposal within twice the rules budget. Never write the
  rules yourself. {check}
"""

# Before a rule is proposed: what may do or say it already.
CHECK_FIRST = ("Before you propose a rule, search {guidance} for a setting or built-in guidance that does it already "
               "(then tell the user which setting instead), and RULES.md and the proposals waiting in STATE.md for "
               "one that says the same (then change that rule, or leave it).")

RECORDS_AGAIN = """
## Project records
As before: {root}; your reply may carry "records" and "proposals". Before proposing a rule,
check ../guidance.md, RULES.md and STATE.md there for what does or says it already.
"""

FOLD_BRIEF = """
## Accepted work to fold into the records
These items were merged or reported since the records last took them in. Read each one's report or
outcome and add to {knowledge} what it established (with the evidence path) and what was tried and
dropped, and update the open items. Reply with "records" (an empty list if there is nothing worth
keeping), so AOS knows they are folded in. Trim every file named over budget below in the same reply.
Over budget now: {over}
{items}
"""

CURATE_BRIEF = """## Curate the project records
No request is waiting; AOS asks you to keep the records in order now. {why}
1. Fold in the accepted work listed below, if any.
2. Keep every file within its budget: move closed parts to archive/, merge duplicates, drop what is no
   longer true (with "replace" or "write").
3. Review LESSONS.md: retire lessons past their review date that no longer apply; propose promoting the
   lasting ones to {rules} (as "proposals").
Over budget now: {over}

Reply with ONLY a JSON object: {{"records": [...], "proposals": [...], "summary": "one line on what you changed"}}
"""

CLOSE_BRIEF = """## This chapter ends: {reason}
A fresh orchestrator takes over from you after this reply, with the records and AOS's generated state
but not this conversation. Do these, then stop:
1. Bring the records up to date for your successor: fold in the accepted work below, update the open
   items in {knowledge}, keep each file within its budget, and review LESSONS.md (propose lasting ones
   for {rules}).
2. Write the summary for your successor: what this chapter decided and why, and at most ten lines of
   judgement in progress and cautions: things a fresh reader of the records and the state could not
   infer. No history: the log has it.

Reply with ONLY a JSON object: {{"summary": "...", "notes": ["...", "..."], "records": [...], "proposals": [...]}}
"""

READBACK_BRIEF = """## You take over as the orchestrator: {title}
You are a fresh orchestrator for this project. Your predecessor's conversation is gone; what carries over
is in the records and the state. Read, in this order, and nothing else yet:
1. {rules} (the project's rules), if it exists.
2. {state} (the current state, generated from AOS's database).
3. {summary_path} (your predecessor's summary and notes).
4. The knowledge files listed under Project records, as far as they bear on the work in flight.

Then give your read-back, so the user (or AOS) can correct it before you act:
- the rules you are most likely to break here, each with its reason;
- the state in brief: the work in flight and its next events, what waits on the user, checks owed;
- your first three actions.

Reply with ONLY a JSON object: {{"rules_at_risk": ["..."], "state": "...", "first_actions": ["...", "...", "..."],
 "items": [item ids you mention]}}
"""

# The read-back's records part: the files with their sizes and paths, not their text. RULES.md and STATE.md
# are read first with the file tools (step 1 and 2 above). Capped at READBACK_RECORDS_CAP characters.
READBACK_RECORDS = """
## Project records
Curated records live in {root}. Read RULES.md and STATE.md with your file tools before the read-back.
This chapter's knowledge file: {knowledge}
The other files, with their sizes; read the ones the work in flight concerns:
{index}
"""
READBACK_RECORDS_CAP = 2000
# A close-out or read-back call that cannot reach the model (an API outage) is tried again from chapter_tick.
CALL_TRIES = 3
CALL_RETRY_SECONDS = 300

STATE_TEMPLATE = """# State ({now})

## Orchestrator
{chapter}

## Work in flight
{items}

## Waiting on you
{needs}

## Recent activity
{events}
"""


# Requests sent without the accepted work to fold in (the first two place it themselves).
NO_FOLD = ("curate", "close", "trim", "rules_review")


class ChapterMixin(RulesMixin):
    # ------------------------------------------------------------------ settings and records
    def chapter_cfg(self):
        c = dict(self.cfg.data.get("chapters") or {})
        c.setdefault("mode", "")
        c.setdefault("epic", "")
        c.setdefault("trigger_weight", 15)
        c.setdefault("heavy_types", [])
        c.setdefault("cost_limit", 300000)
        return c

    def chapter_mode(self):
        m = self.chapter_cfg()["mode"]
        return m if m in MODES else "auto"

    @property
    def records(self):
        r = self.__dict__.get("_records")
        rc = self.cfg.data.get("records") or {}
        if r is None:
            r = Records(self.cfg.dir, rc.get("budgets"), self.log)
            # The training document moves in as RULES.md unless it is set elsewhere or git tracks it (an
            # .aos folder that came with a clone stays as it is).
            training = None
            if not (self.cfg["training_doc"] or "").strip():
                cand = os.path.join(self.cfg.dir, "TRAINING.md")
                from . import trust
                if os.path.isfile(cand) and not any(p.endswith("TRAINING.md") for p in trust.aos_tracked(self.repo)):
                    training = cand
            r.ensure(training=training)
            self.__dict__["_records"] = r
        r.budgets.update(rc.get("budgets") or {})
        return r

    INLINE_KNOWLEDGE = 6000

    def worker_records_note(self, item=None, inline=False):
        """For implementer and report briefs: where the project's curated knowledge is, to read only. It
        names the chapter's knowledge file, so it is the same for every brief of one chapter. inline (an
        Antigravity session, which headless mode refuses to let read a file outside its worktree): the parts
        of that file that bear on the item are pasted into the brief instead, up to INLINE_KNOWLEDGE characters."""
        root = os.path.join(self.cfg.dir, "records")
        if not self.records_on() or not os.path.isdir(root):
            return ""
        across = ""
        if self.workspace_role():
            shared = os.path.join(self.workspace.folder, "records", LESSONS)
            if os.path.isfile(shared):
                across = f" Lessons about how the workspace's repositories fit together are in {shared}."
        rows = self.store.query("SELECT title FROM chapters WHERE ended IS NULL ORDER BY id DESC LIMIT 1")
        know = os.path.join(root, "knowledge", slug(rows[0]["title"]) + ".md") if rows else ""
        if inline and know and os.path.isfile(know) and item is not None:
            return ("\n\nThe project's curated records are kept outside your worktree, which you cannot read. What "
                    "earlier work established and what was tried and dropped, the parts that bear on your item:\n\n"
                    + self._bearing_knowledge(know, item) + across)
        return ("\n\nThe project's curated records are in " + root + " (read them; never change them: AOS keeps them). "
                + (f"{know} holds what earlier work established and what was tried and dropped. " if know and
                   os.path.isfile(know) else "")
                + "Read the parts that bear on your item before you start." + across)

    def _bearing_knowledge(self, path, item):
        """The sections of a knowledge file that share the most words with the item's title, description and files,
        in file order, whole, until INLINE_KNOWLEDGE characters; the start of the file when none shares a word.
        The planner's to-do sections (PLANNER_HEADINGS) and their subsections are left out of both."""
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            return "(unreadable)"
        parts, below = [], 0                # below: the level of the to-do heading being left out
        for part in re.split(r"(?m)^(?=#{1,3} )", text):
            head = re.match(r"(#{1,3}) +(.*)", part)
            if head and not (below and len(head.group(1)) > below):
                below = len(head.group(1)) if head.group(2).strip().lower() in PLANNER_HEADINGS else 0
            if not below:
                parts.append(part)
        text = "".join(parts)
        want = set(re.findall(r"[a-z][a-z0-9_]{3,}", " ".join(
            [item["title"] or "", item["description"] or ""] + [str(f) for f in item["files"] or []]).lower()))
        scored = sorted(((len(want & set(re.findall(r"[a-z][a-z0-9_]{3,}", p.lower()))), -i, i) for i, p in enumerate(parts)),
                        reverse=True)
        chosen, used = [], 0
        for score, _, i in scored:
            if score and used + len(parts[i]) <= self.INLINE_KNOWLEDGE:
                chosen.append(i)
                used += len(parts[i])
        if not chosen:
            return text[:self.INLINE_KNOWLEDGE].rstrip() + ("\n(cut)" if len(text) > self.INLINE_KNOWLEDGE else "")
        return "\n".join(parts[i].rstrip() + "\n" for i in sorted(chosen)).rstrip()

    def records_on(self):
        return (self.cfg.data.get("records") or {}).get("enabled", True)

    def knowledge_file(self, ch=None):
        ch = ch or self.chapter()
        return f"knowledge/{slug(ch['title'])}.md"

    def write_state_view(self):
        """The generated STATE.md: the open chapter, the work in flight, what waits on you, recent events."""
        if not self.records_on():
            return ""
        ch = self.chapter_info() or {}
        w = self.chapter_weight()
        chap = (f"- {ch.get('title', '?')} (chapter {ch.get('id', '?')}), on {ch.get('model') or '?'}; "
                f"merged-item weight {w} of {self.chapter_cfg()['trigger_weight']}; "
                f"break-up: {self.chapter_mode()}"
                + (f", epic {self.chapter_cfg()['epic']}" if self.chapter_mode() == "epics" else ""))
        run = self.goal_run_line()
        if run:
            chap += f"\n- Goal run: {run}"
        rows = self.store.query("SELECT id, title, status, task_type, tier, files, depends_on FROM work_items "
                                "WHERE archived=0 AND status NOT IN ('merged','cancelled','reported','retried') "
                                "ORDER BY id")
        items = "\n".join(f"- #{r['id']} [{r['status']}] {r['title']} ({r['task_type']}, {r['tier'] or '?'} tier; "
                          f"{', '.join(r['files'][:4])}){self._retried_note(r)}{self._dep_note(r)}"
                          for r in rows) or "(none)"
        if rows:
            items += ("\n\nA dependency counts once the item or a retry of it merges: AOS follows retries itself. "
                      f"Every item's full brief, cancelled ones included, is in {self.briefs_dir}{os.sep}<id>.md.")
        try:
            needs = "\n".join(f"- {n['kind']}: {n['text'][:200]}{self._waiting_rule(n)}" for n in self.needs_you(grouped=False)) or "(nothing)"
        except Exception:
            needs = "(not available)"
        ev = self.store.query("SELECT ts, kind, message FROM events ORDER BY id DESC LIMIT 20")
        events = "\n".join(f"- {time.strftime('%Y-%m-%d %H:%M', time.localtime(e['ts']))} {e['kind']}: "
                           f"{e['message'][:160]}" for e in reversed(ev)) or "(none)"
        text = STATE_TEMPLATE.format(now=time.strftime("%Y-%m-%d %H:%M"), chapter=chap, items=items,
                                     needs=needs, events=events) + self.feedback_brief()
        self.records.write_state(text)
        return text

    @staticmethod
    def _waiting_rule(n):
        """A waiting rule proposal's own text, so the orchestrator can see that it is proposed already."""
        if n["kind"] != "records_proposal":
            return ""
        return f" | {'replaces a rule with' if n['old'] else 'adds'}: {' '.join(n['new'].split())[:300] or '(nothing)'}"

    def records_section(self, resumed, kind, about=None):
        """The records part of an orchestrator request (empty with records off). about: the workspace member
        the request concerns, when this engine holds the workspace's conversation."""
        about = about or self
        if not about.records_on() or kind == "readback" or (kind == "trim" and resumed):
            return ""
        if self.workspace_role() and about.workspace_role():
            return self._workspace_records_section(resumed, kind, about)
        r = self.records
        self.write_state_view()
        know = r.path(self.knowledge_file())
        if resumed:
            self.guidance_file()                   # written again when AOS or the settings changed
            text = RECORDS_AGAIN.format(root=r.root)
        else:
            # The short list the read-back uses, cut to the same size: a first plan does not need every file.
            index = cut_section(r.readback_index(self.knowledge_file()), READBACK_RECORDS_CAP, r.root)
            text = RECORDS_BRIEF.format(root=r.root, index=index, state=r.path("STATE.md"), knowledge=know,
                                        rules=r.path(RULES), check=self._check_first())
        fold = self._fold_list()
        if fold and kind not in NO_FOLD:
            text += FOLD_BRIEF.format(knowledge=know, over=self._over_text(), items=self._fold_lines(fold))
        return text

    def _check_first(self):
        return CHECK_FIRST.format(guidance=self.guidance_file())

    def _workspace_records_section(self, resumed, kind, about):
        ws = self.workspace
        about.write_state_view()
        role = about.workspace_role()
        know = about.records.path(about.knowledge_file())
        members = "\n".join(f"- {r}: {e.records.root}" for r, e in self.workspace_members() if e.records_on())
        r = about.records
        if resumed:
            about.guidance_file()
            text = RECORDS_AGAIN.format(root=r.root)
        else:           # the reply format, over the records of the member the request concerns
            index = cut_section(r.readback_index(about.knowledge_file()), READBACK_RECORDS_CAP, r.root)
            text = RECORDS_BRIEF.format(root=r.root, index=index, state=r.path("STATE.md"), knowledge=know,
                                        rules=r.path(RULES), check=about._check_first())
        text += WORKSPACE_SECTION.format(members=members, root=workspace_records(ws.folder, self.log).root,
                                         about=role, knowledge=know)
        fold = about._fold_list()
        if fold and kind not in NO_FOLD:
            text += FOLD_BRIEF.format(knowledge=know, over=about._over_text(), items=about._fold_lines(fold))
        return text

    # ------------------------------------------------------------------ folding accepted work in
    def _fold_list(self):
        return json.loads(self.store.kv_get("records_fold") or "[]")

    def _over_text(self):
        return ", ".join(self.records.over_budget()) or "(nothing)"

    def _fold_lines(self, fold):
        lines = []
        for f in fold[:20]:
            it = self.store.get("work_items", f["id"])
            if not it:
                continue
            where = self._report_path(it) if it["status"] == "reported" else ""
            lines.append(f"- #{it['id']} [{it['status']}] {it['title']}" + (f": report {where}" if where else ""))
        if len(fold) > 20:
            lines.append(f"- and {len(fold) - 20} more, folded next time")
        return "\n".join(lines)

    def fold_scan(self):
        """Note items merged or reported since the last scan, for the records."""
        since = float(self.store.kv_get("records_fold_since") or 0)
        if not since:
            # The first scan starts now: work finished before records existed is not folded in.
            self.store.kv_set("records_fold_since", str(time.time()))
            return
        rows = self.store.query("SELECT id, title, ended FROM work_items WHERE status IN ('merged','reported') "
                                "AND ended > ? ORDER BY ended", (since,))
        if not rows:
            return
        fold = self._fold_list()
        have = {f["id"] for f in fold}
        fold += [{"id": r["id"], "title": r["title"], "ts": r["ended"]} for r in rows if r["id"] not in have]
        self.store.kv_set("records_fold", json.dumps(fold[-200:]))
        self.store.kv_set("records_fold_since", str(max(r["ended"] for r in rows)))

    def _take_records(self, data, kind, offered_fold, about=None):
        """Apply the records edits and proposals in an orchestrator reply. In a workspace each goes to the
        member it names, or to the workspace's records."""
        about = about or self
        if not isinstance(data, dict):
            return None
        if not (self.workspace_role() and about.workspace_role()):
            return about._take_own_records(data, kind, offered_fold)
        engines = dict(self.workspace_members())
        default = about.workspace_role()
        parts = split_by_member(data, list(engines), default)
        if "records" in data:           # the fold is done even when every edit went elsewhere
            parts.setdefault(default, {}).setdefault("records", [])
        shared = parts.pop(WORKSPACE, {})
        if shared.get("proposals"):     # workspace rules have no approval screen yet: the host's rules take them
            parts.setdefault(self.workspace_role(), {}).setdefault("proposals", []).extend(shared["proposals"])
        if shared.get("records"):
            res = workspace_records(self.workspace.folder, self.log).apply(shared["records"],
                                                                           who=f"orchestrator ({kind})")
            self.log("records", f"workspace records: {len(res['applied'])} change(s) applied"
                     + (f", {len(res['refused'])} refused" if res["refused"] else ""))
        for role, part in parts.items():
            eng = engines.get(role) or about
            eng._take_own_records(part, kind, offered_fold if eng is about else [])

    def _take_own_records(self, data, kind, offered_fold):
        if not self.records_on():
            return None
        res = None
        if "records" in data:
            res = self.records.apply(data.get("records") or [], who=f"orchestrator ({kind})")
            if offered_fold:
                done = {f["id"] for f in offered_fold[:20]}
                self.store.kv_set("records_fold", json.dumps([f for f in self._fold_list() if f["id"] not in done]))
            if res["applied"] or res["refused"]:
                self.log("records", f"{len(res['applied'])} change(s) applied"
                         + (f", {len(res['refused'])} refused" if res["refused"] else "")
                         + (f"; over budget: {', '.join(res['over'])}" if res["over"] else ""))
            notes = []
            if res["over"]:
                notes.append("over budget: " + ", ".join(res["over"]))
            if res["refused"]:
                # The orchestrator learns of a refusal in the next records call's reason.
                notes.append("AOS refused these edits, so make them smaller: " + "; ".join(
                    f"{r.get('file') or '?'}: {r['why']}" for r in res["refused"][:5]))
            if notes:
                self.store.kv_set("records_curate", " | ".join(notes))
        self._take_proposals(data, kind)
        return res

    # ------------------------------------------------------------------ when a chapter ends
    def chapter_weight(self, ch=None):
        """Merged work since the chapter began: an item counts 1, or 2 when its type is set as heavy or it
        took more than one round."""
        ch = ch or self.chapter_info()
        if not ch:
            return 0
        heavy = set(self.chapter_cfg()["heavy_types"] or [])
        rows = self.store.query("SELECT task_type, round FROM work_items WHERE status='merged' AND ended >= ?",
                                (ch["started"],))
        return sum(2 if (r["task_type"] in heavy or (r["round"] or 1) > 1) else 1 for r in rows)

    def chapter_due(self):
        """Why the open chapter should end now ('' when it should not)."""
        if self.store.kv_get("chapter_close"):
            return self.store.kv_get("chapter_close")
        ch = self.chapter_info()
        if not ch or not ch["resumes"]:
            return ""
        c = self.chapter_cfg()
        if self.chapter_mode() == "auto" and self.chapter_weight(ch) >= int(c["trigger_weight"] or 15):
            return f"{self.chapter_weight(ch)} merged-item weight reached (the trigger is {c['trigger_weight']})"
        if c["cost_limit"] and ch["last_input"] > int(c["cost_limit"]):
            return (f"the conversation's last call read {ch['last_input']:,} input tokens (the limit is "
                    f"{int(c['cost_limit']):,}), so each later call would re-read all of it")
        return ""

    def request_new_chapter(self, reason, title=""):
        """End the chapter at the next quiet point, with the close-out."""
        self.store.kv_set("chapter_close", reason[:300])
        if title:
            self.store.kv_set("chapter_next_title", title[:120])
        self.log("orchestrator", f"a new orchestrator is due: {reason}; it takes over at the next quiet point")

    def quiet(self):
        """No merge, test run, review, plan, consult or chat half done."""
        return not (self.batch_lock.locked() or self.reviewing or self.planning or self.talking
                    or self.consulting or self.orch_lock.locked() or self.optimizing
                    or getattr(self, "_closing", False))

    def chapter_tick(self):
        """Run from the scheduler loop: note finished work, and close the chapter or curate when due."""
        if not self.cfg.trusted:
            return
        lock = self.__dict__.setdefault("_tick_lock", threading.Lock())
        if not lock.acquire(blocking=False):
            return
        try:
            self._chapter_tick()
        finally:
            lock.release()

    def _chapter_tick(self):
        self.fold_scan()
        self.rules_review_tick()
        home = self.orch_home()
        if getattr(self, "_closing", False) or home.orch_lock.locked():
            return
        if home is not self:            # its conversation is the host's: only the records work is its own
            self._curate_when_due(home)
            return
        rb = self.readback_pending()
        if rb and rb.get("retry"):                 # the read-back could not reach the model: try again when due
            if self.quiet() and time.time() >= float(rb["retry"].get("next") or 0):
                self._closing = True
                threading.Thread(target=self._retry_readback, daemon=True).start()
            return
        due = self.chapter_due()
        if due and float(self.store.kv_get("chapter_close_next") or 0) > time.time():
            return                                 # the close-out could not reach the model: not yet
        if due and self.quiet() and not self.readback_pending():
            if not self.store.kv_get("chapter_close"):
                self.store.kv_set("chapter_close", due[:300])
            self._closing = True
            threading.Thread(target=self.close_chapter, args=(due, self.chapter()["id"]), daemon=True).start()
            return
        self._curate_when_due(self)

    def _curate_when_due(self, home):
        rc = self.cfg.data.get("records") or {}
        last = home.store.query("SELECT MAX(started) t FROM sessions WHERE role='orchestrator'")[0]["t"] or 0
        idle = float(rc.get("idle_curate_hours", 6)) * 3600
        why = self.store.kv_get("records_curate") or ""
        if self._fold_list() and time.time() - last > idle:
            why = why or f"accepted work has waited over {rc.get('idle_curate_hours', 6)} hours to be folded in"
        if why and self.quiet() and home.quiet() and self.records_on() and home.chapter_info() and \
                time.time() - float(self.store.kv_get("records_curated_at") or 0) > 3600:
            self.store.kv_set("records_curated_at", str(time.time()))
            self._closing = True
            threading.Thread(target=self.curate, args=(why,), daemon=True).start()

    def _retry_readback(self):
        try:
            self.readback()
        except Exception as e:
            self.log("error", f"the read-back retry: {e}")
        finally:
            self._closing = False

    # ------------------------------------------------------------------ curation and close-out calls
    def curate(self, why):
        """One curation call in the chapter's conversation."""
        try:
            fold = self._fold_list()
            with self.orch_session() as home:
                home.orch_busy = "the records"
                try:
                    def make_text(resumed, seen):
                        text = CURATE_BRIEF.format(why=why, rules=self.records.path(RULES),
                                                   over=self._over_text())
                        if fold:
                            text += FOLD_BRIEF.format(knowledge=self.records.path(self.knowledge_file()),
                                                      over=self._over_text(), items=self._fold_lines(fold))
                        return text, None
                    member = f"{self.workspace_role()}: " if home is not self else ""
                    r = home._orch_call("curate", make_text, f"records: {member}{why[:180]}", log_name="curate",
                                        max_turns=home.cfg["orchestrator"].get("max_turns", 15), about=self)
                finally:
                    home.orch_busy = ""
            if not r["killed"]:
                home.store.update("sessions", r["sid"], status="done" if r["code"] == 0 else "failed",
                                  ended=time.time(), exit_code=r["code"])
                self.store.kv_set("records_curate", "")
        except Exception as e:
            self.log("error", f"curating the records: {e}")
        finally:
            self._closing = False

    def _handover_lock(self):
        """Held for a whole handover, the read-back included, and while a plan decides whether it needs one."""
        return self.__dict__.setdefault("_handover_rlock", threading.RLock())

    def close_chapter(self, reason, chapter_id=None):
        """The close-out: the outgoing orchestrator curates and writes its summary; the chapter ends; the
        incoming orchestrator reads back. Runs at a quiet point. When the close-out call could not reach the
        model, the chapter stays open and chapter_tick tries again (up to CALL_TRIES calls in all).
        chapter_id: the chapter the reason is about; when another handover ended it first, nothing is closed."""
        with self._handover_lock():
            self._close_chapter(reason, chapter_id)

    def _close_chapter(self, reason, chapter_id):
        try:
            ch = self.chapter()
            if chapter_id is not None and ch["id"] != chapter_id:
                if self.store.kv_get("chapter_close") == reason[:300]:
                    self.store.kv_set("chapter_close", "")
                return
            summary, notes = "", []
            if ch["conv"]:
                fold = self._fold_list()
                with self.orch_lock:
                    self.orch_busy = "handing over to a new orchestrator"
                    try:
                        def make_text(resumed, seen):
                            text = CLOSE_BRIEF.format(reason=reason, knowledge=self.records.path(self.knowledge_file(ch)),
                                                      rules=self.records.path(RULES))
                            if fold:
                                text += FOLD_BRIEF.format(knowledge=self.records.path(self.knowledge_file(ch)),
                                                          over=self._over_text(), items=self._fold_lines(fold))
                            return text, None
                        r = self._orch_call("close", make_text, "chapter close: " + reason[:150], log_name="close",
                                            max_turns=self.cfg["orchestrator"].get("max_turns", 15))
                    finally:
                        self.orch_busy = ""
                if not r["killed"] and providers.api_error(r["out"]):
                    tries = int(self.store.kv_get("chapter_close_tries") or 0) + 1
                    self.store.update("sessions", r["sid"], status="failed", ended=time.time(), exit_code=r["code"])
                    if tries < CALL_TRIES:
                        self.store.kv_set("chapter_close_tries", str(tries))
                        self.store.kv_set("chapter_close_next", str(time.time() + CALL_RETRY_SECONDS))
                        self.log("orchestrator", "the close-out could not reach the model (API error); retrying in "
                                                 f"{CALL_RETRY_SECONDS // 60} minutes")
                        return
                    self.log("orchestrator", f"the close-out could not reach the model in {tries} tries; "
                                             "the chapter ends without a summary")
                elif not r["killed"]:
                    data = providers.extract_json(r["result"] or "") or providers.extract_json(r["out"]) or {}
                    summary = str(data.get("summary") or "").strip()
                    notes = [str(n).strip() for n in data.get("notes") or [] if str(n).strip()][:10]
                    self.store.update("sessions", r["sid"], status="done" if r["code"] == 0 else "failed",
                                      ended=time.time(), exit_code=r["code"], summary=summary[:2000])
            self._write_chapter_summary(ch, reason, summary, notes)
            title = self.store.kv_get("chapter_next_title") or ""
            self.store.kv_set("chapter_close", "")
            self.store.kv_set("chapter_close_tries", "")
            self.store.kv_set("chapter_close_next", "")
            self.store.kv_set("chapter_next_title", "")
            self.new_chapter(reason, title=title)
            self.readback()
        except Exception as e:
            self.log("error", f"handing over to a new orchestrator: {e}")
        finally:
            self._closing = False

    def _write_chapter_summary(self, ch, reason, summary, notes):
        if not self.records_on():
            return
        merged = self.store.query("SELECT id, title FROM work_items WHERE status='merged' AND ended >= ? ORDER BY id",
                                  (ch["started"],))
        head = (f"# {ch['title']} (chapter {ch['id']})\n\n"
                f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(ch['started']))} to "
                f"{time.strftime('%Y-%m-%d %H:%M')}. Ended: {reason}.\n\n")
        rel = f"chapters/{ch['id']}.md"
        budget = self.records.budget_of(rel)
        text = chapter_text(head, summary, notes, [f"- #{m['id']} {m['title']}" for m in merged], budget,
                            int(budget * HARD_FACTOR))
        res = self.records.apply([{"file": rel, "op": "write", "text": text}], who=f"{ch['title']} close-out")
        if res["refused"]:
            self.log("records", f"the chapter summary was not written: {res['refused'][0]['why']}")

    # ------------------------------------------------------------------ the read-back
    def readback_records_text(self, ch):
        """The read-back's records part: the top-level files, this chapter's knowledge file and the most recent
        other knowledge files, with sizes and paths; the other folders as counts. At most READBACK_RECORDS_CAP."""
        r = self.records
        know = self.knowledge_file(ch)
        text = READBACK_RECORDS.format(root=r.root, knowledge=r.path(know), index=r.readback_index(know))
        return cut_section(text, READBACK_RECORDS_CAP, r.root)

    def readback_pending(self):
        return json.loads(self.store.kv_get("readback_pending") or "null")

    def readback(self):
        """The new orchestrator's first request: read the records and the state, and say what it
        understood. With "Queue orchestrator plans without my approval" on, it goes on and shows the
        read-back; otherwise the read-back waits for the user's approval or correction."""
        ch = self.chapter()
        path, _ = self.records.last_chapter_summary() if self.records_on() else ("", "")
        self.write_state_view()
        with self.orch_lock:
            self.orch_busy = "reading back"
            try:
                def make_text(resumed, seen):
                    text = READBACK_BRIEF.format(
                        title=ch["title"], rules=self.records.path(RULES), state=self.records.path("STATE.md"),
                        summary_path=self.records.path(path) if path else "(no summary: this is the first chapter)")
                    if self.records_on():
                        text += self.readback_records_text(ch)
                    return text, None
                r = self._orch_call("readback", make_text, "read-back", log_name="readback",
                                    max_turns=self.cfg["orchestrator"].get("max_turns", 15))
            finally:
                self.orch_busy = ""
        if r["killed"]:
            return
        data = providers.extract_json(r["result"] or "") or providers.extract_json(r["out"]) or {}
        self.store.update("sessions", r["sid"], status="done" if r["code"] == 0 else "failed", ended=time.time(),
                          exit_code=r["code"])
        prior = self.readback_pending()
        tries = int(((prior or {}).get("retry") or {}).get("tries") or 0)
        if providers.api_error(r["out"]):
            tries += 1
            if tries < CALL_TRIES:
                # Held as a waiting read-back, so no plan starts in the new chapter without it (plan, the goal
                # run and the deferred consults all check readback_pending). chapter_tick tries again.
                self.store.kv_set("readback_pending", json.dumps({
                    "chapter": ch["id"], "title": ch["title"], "sid": r["sid"], "ts": time.time(), "mismatches": [],
                    "text": "The read-back could not reach the model (API error); AOS tries again in "
                            f"{CALL_RETRY_SECONDS // 60} minutes.",
                    "retry": {"tries": tries, "next": time.time() + CALL_RETRY_SECONDS}}))
                self.log("orchestrator", "the read-back could not reach the model (API error); retrying in "
                                         f"{CALL_RETRY_SECONDS // 60} minutes")
                return
            self.log("orchestrator", f"the read-back could not reach the model in {tries} tries; it goes on without one")
        if prior and prior.get("retry"):
            self.store.kv_set("readback_pending", "")
        text = self._readback_text(data, r["result"])
        mism = self._readback_mismatches(data, text)
        if mism:
            text += "\n\nAOS checked this against its records and found: " + "; ".join(mism) + "."
        if self.cfg["auto_approve_plans"] or self.away:
            self._save_orch_chat(self._orch_chat() + [{"who": "orchestrator", "ts": time.time(), "sid": r["sid"],
                                                       "chat": f"ch{ch['id']}", "text": text}])
            self.log("orchestrator", f"{ch['title']}: read-back given; it goes on (plans are queued without "
                                     "your approval)")
        else:
            self.store.kv_set("readback_pending", json.dumps({"chapter": ch["id"], "title": ch["title"], "text": text,
                                                              "sid": r["sid"], "ts": time.time(),
                                                              "mismatches": mism}))
            self.log("orchestrator", f"{ch['title']}: read-back waits for your approval or correction")
        if prior and prior.get("retry") and not self.readback_pending():
            self._release_held_work()           # a retry ended the wait: what was held for the read-back goes on

    @staticmethod
    def _readback_text(data, raw):
        if not isinstance(data, dict) or not data:
            return (raw or "(no read-back)").strip()[:4000]
        parts = []
        if data.get("rules_at_risk"):
            parts.append("Rules I am most likely to break:\n" + "\n".join(f"- {x}" for x in data["rules_at_risk"]))
        if data.get("state"):
            parts.append("The state:\n" + str(data["state"]))
        if data.get("first_actions"):
            parts.append("My first actions:\n" + "\n".join(f"{i + 1}. {x}" for i, x in enumerate(data["first_actions"])))
        return "\n\n".join(parts)[:6000] or "(no read-back)"

    def _readback_mismatches(self, data, text):
        """Item ids the read-back names that AOS does not know, or that are no longer in flight."""
        ids = set()
        for x in (data.get("items") if isinstance(data, dict) else None) or []:
            try:
                ids.add(int(str(x).strip("#")))
            except ValueError:
                pass
        ids |= {int(m) for m in re.findall(r"#(\d+)", text or "")}
        out = []
        for i in sorted(ids):
            it = self.store.get("work_items", i)
            if not it:
                out.append(f"#{i} does not exist")
            elif it["archived"] or it["status"] in ("merged", "cancelled", "retried"):
                out.append(f"#{i} is {('archived' if it['archived'] else it['status'])}, not in flight")
        return out[:8]

    def decide_readback(self, correction=""):
        """Approve the new orchestrator's read-back, with an optional correction sent into its conversation."""
        p = self.readback_pending()
        if not p:
            raise ValueError("no read-back is waiting")
        self.store.kv_set("readback_pending", "")
        thread = self._orch_chat() + [{"who": "orchestrator", "ts": p["ts"], "sid": p["sid"],
                                       "chat": f"ch{p['chapter']}", "text": p["text"]}]
        self._save_orch_chat(thread)
        self.log("orchestrator", f"{p['title']}: read-back approved" + (" with a correction" if correction.strip() else ""))
        if correction.strip():
            self.talk("A correction to your read-back, before you act: " + correction.strip())
        self._release_held_work()

    def _release_held_work(self):
        """The consults and the plan that waited for the read-back start."""
        self._run_deferred()
        goal = self.store.kv_get("plan_after_readback")
        if goal:
            self.store.kv_set("plan_after_readback", "")
            try:
                self.plan(goal)
            except ValueError as e:
                self.log("orchestrator", f"the plan held for the read-back could not start: {e}")

    # ------------------------------------------------------------------ the user's way of breaking up work
    def set_chapter_mode(self, mode, epic=""):
        if mode not in MODES:
            raise ValueError(f"pick one of {', '.join(MODES)}")
        d = json.loads(json.dumps(self.cfg.data))
        c = d.setdefault("chapters", {})
        c["mode"] = mode
        if mode == "epics":
            if not epic.strip():
                raise ValueError("name the epic you are working on")
            c["epic"] = epic.strip()[:120]
        self.cfg.update(d)
        if mode == "epics":
            ch = self.chapter()
            if not ch["conv"]:
                self.store.update("chapters", ch["id"], title=epic.strip()[:120])
            else:
                self.request_new_chapter(f"the epic {epic.strip()} begins", title=epic.strip())
        self.log("orchestrator", f"work is broken up by {mode}" + (f" (epic: {epic.strip()})" if epic.strip() else ""))

    def next_epic(self, epic):
        if not epic.strip():
            raise ValueError("name the next epic")
        d = json.loads(json.dumps(self.cfg.data))
        d.setdefault("chapters", {})["epic"] = epic.strip()[:120]
        d["chapters"]["mode"] = "epics"
        self.cfg.update(d)
        self.request_new_chapter(f"the epic {epic.strip()} begins", title=epic.strip())

    def plan_overflow(self, est):
        """Why a plan should start a fresh conversation: the open one's last call plus the new prompt (est(),
        in tokens) would pass the cost limit. '' when it should not, or there is no conversation to leave."""
        ch = self.chapter_info()
        limit = int(self.chapter_cfg()["cost_limit"] or 0)
        if not ch or not ch["resumes"] or not limit or not ch["last_input"]:
            return ""
        need = ch["last_input"] + int(est())
        if need > limit:
            return (f"the conversation's last call read {ch['last_input']:,} input tokens and this plan adds "
                    f"about {need - ch['last_input']:,}, which would pass the limit of {limit:,}")
        return ""

    def chapter_before_plan(self, goal, followup, est=None):
        """Before a plan (in its thread): in "goals" mode a new goal ends a chapter that has planned before.
        Returns False when the plan must wait for the new orchestrator's read-back (it starts once you
        approve it)."""
        if followup:
            return True                            # its answers belong in the conversation that asked
        # A handover under way ends first: judged before it, this plan would close the new orchestrator for the
        # size of the old one's conversation.
        with self._handover_lock():
            return self._chapter_before_plan(goal, est)

    def _chapter_before_plan(self, goal, est):
        if self.readback_pending():                # a handover that ended just now left it
            return self._hold_plan(goal)
        why = self.plan_overflow(est) if est else ""
        if why:
            self.store.kv_set("chapter_close", why[:300])
        elif self.chapter_mode() != "goals" or self.goal_run_continues(goal):
            return True                            # a goal run's next wave is the same goal, not a new one
        elif "plan" not in (self.chapter()["state"].get("kinds") or []):
            return True
        else:
            why = "a new goal"
            self.store.kv_set("chapter_close", why)
            self.store.kv_set("chapter_next_title", goal.splitlines()[0][:80])
        self.planning = False                      # the close-out's quiet check must not wait for this plan
        self._closing = True
        try:
            self.close_chapter(why)
        finally:
            self.planning = True
        return self._hold_plan(goal) if self.readback_pending() else True

    def _hold_plan(self, goal):
        self.store.kv_set("plan_after_readback", goal)
        self.log("orchestrator", "the plan starts once you approve the new orchestrator's read-back")
        return False

    def chapter_after_plan(self, made):
        """After a plan in "auto" mode: work far from the chapter's so far is a change of subject. The
        chapter then ends at the next quiet point; without "queue plans without my approval" AOS asks first."""
        if self.chapter_mode() != "auto" or not made:
            return
        ch = self.chapter_info()
        if not ch:
            return
        old = self.store.query(f"SELECT task_type, files FROM work_items WHERE created >= ? AND id NOT IN "
                               f"({','.join(str(int(i)) for i in made)})", (ch["started"],))
        if len(old) < 3:
            return
        top = lambda f: f.replace("\\", "/").split("/")[0] if "/" in f.replace("\\", "/") else "(root)"
        mark = lambda rows: {("type", r["task_type"]) for r in rows} | {("dir", top(f)) for r in rows for f in r["files"]}
        new_rows = [self.store.get("work_items", i) for i in made]
        a, b = mark([r for r in new_rows if r]), mark(old)
        if not a or len(a & b) / len(a) >= 1 / 3:
            return
        why = "a change of subject: the new plan's folders and task types overlap the chapter's by less than a third"
        if self.cfg["auto_approve_plans"] or self.away:
            self.request_new_chapter(why)
        else:
            self.store.kv_set("chapter_ask", json.dumps({"ts": time.time(), "why": why}))

    def decide_chapter_ask(self, yes):
        a = json.loads(self.store.kv_get("chapter_ask") or "null")
        self.store.kv_set("chapter_ask", "")
        if a and yes:
            self.request_new_chapter(a["why"])

    def chapter_needs(self):
        """Needs you entries: the setup question, the read-back, a change of subject, the rules (aos/rulekeep.py)."""
        out = []
        if not self.chapter_cfg()["mode"]:
            out.append({"who": "orchestrator: setup", "key": "chmode", "kind": "chapter_mode", "ts": 0,
                        "text": "How do you break up work? A new orchestrator takes over at each break, from the "
                                "records; until you answer, AOS decides (about 15 merged items, a change of "
                                "subject, or a conversation grown too costly to re-read).",
                        "options": [{"mode": "epics", "label": "Epics or milestones (name the current one)"},
                                    {"mode": "goals", "label": "Each goal I plan is its own piece of work"},
                                    {"mode": "auto", "label": "Decide for me"}]})
        p = self.readback_pending()
        if p:
            out.append({"who": f"orchestrator: {p['title']}", "key": f"rb{p['chapter']}", "kind": "readback",
                        "ts": p["ts"], "text": p["text"], "mismatches": p.get("mismatches") or []})
        a = json.loads(self.store.kv_get("chapter_ask") or "null")
        if a:
            out.append({"who": "orchestrator", "key": f"ca{int(a['ts'])}", "kind": "chapter_ask", "ts": a["ts"],
                        "text": f"This looks like new work ({a['why']}). Start a fresh orchestrator at the next "
                                "quiet point?"})
        return out + self.rules_needs()

    def records_overview(self):
        """The Records view: the files with their budgets, the history and the proposals waiting."""
        r = self.records
        chs = self.store.query("SELECT id, title, started, ended, end_reason, model FROM chapters ORDER BY id DESC LIMIT 50")
        return {"root": r.root, "files": r.files(), "history": r.history(), "proposals": self.proposals_view(),
                "fold": self._fold_list(), "chapters": chs, "enabled": self.records_on()}

    def chapter_view(self):
        """The dashboard's chapter bar and records summary."""
        ch = self.chapter_info()
        c = self.chapter_cfg()
        rec = None
        if self.records_on() and "_records" in self.__dict__:
            rec = {"root": self.records.root, "over": self.records.over_budget(),
                   "fold": len(self._fold_list()), "proposals": len(self.records_proposals())}
        return {"chapter": ch, "mode": self.chapter_mode(), "asked": bool(c["mode"]), "epic": c["epic"],
                "weight": self.chapter_weight(ch) if ch else 0, "trigger_weight": c["trigger_weight"],
                "cost_limit": c["cost_limit"], "due": self.chapter_due() if ch else "",
                "closing": bool(getattr(self, "_closing", False)), "records": rec}
