"""Upkeep of the project's rules (.aos/records/RULES.md), which only the user's approval changes.

Proposals from the orchestrator wait here with the size the file would have after each. "Trim and approve"
has the orchestrator fold one into the existing rules within the budget; the user sees the result before it
is written. When AOS's built-in guidance changes, a review is offered once: its findings (rules AOS now
covers, rules a setting could replace, duplicates) come back as ordinary proposals.

Part of ChapterMixin (aos/chapters.py); it uses the engine's store, config, log and orchestrator call.
"""
import datetime
import difflib
import hashlib
import json
import os
import threading
import time

from . import packs, providers
from .policy import REVIEW_RULES, cut_section
from .records import RULES, keep_rule, kept_offers, mark_offered, project_name

# Raise this when built-in guidance outside the task types changes enough to make project rules obsolete.
# A rise here or in task_types_version offers the rules review once in every project.
GUIDANCE_VERSION = 1
GUIDANCE_FILE = "guidance.md"           # in .aos: what AOS tells its sessions, and its settings, to search
REVIEW_FROM = 1000                      # size of the rules below which there is nothing worth a review
REPLY_PROPOSALS, REVIEW_PROPOSALS = 5, 12       # most proposals taken from one reply, and from a review's

TRIM_BRIEF = """## Fold one change into the project's rules
The user wants the change below in {rules}, within the file's budget of {budget} characters (it has {now}
now). Read the file, then write it again whole with the change folded in, in at most {aim} characters.
- Keep every rule's meaning and its exact paths, names and numbers, and keep the headings: AOS finds sections by them.
- Make room by merging rules that say the same and by cutting history, examples and wording. Drop a rule only
  when another one or this change replaces it.
The user reads the result before it is written.
{again}
The change ({why}):
{change}

Reply with ONLY a JSON object: {{"rules": "<the whole new file>", "note": "each rule you merged, shortened or dropped, one line each"}}
"""

RULES_REVIEW_BRIEF = """## Check the project's rules against AOS
AOS's built-in guidance changed since these rules were last checked. Read {rules}, then {guidance}: what AOS
now tells its planner, implementers and reviewers, and its settings. Search it for what each rule is about.
Find:
1. rules AOS now covers by itself;
2. rules a setting can replace;
3. rules that say the same as another one, or contradict it.
Leave a rule that adds anything specific to this project, and one you are not sure of.
Each finding is one proposal, at most {limit}, the clearest first. "old" is the rule's exact text, which must
occur once in the file; "text" replaces it, or is "" to remove it. "why" begins "AOS covers this:", "A setting
does this:" or "Duplicate:" and says where; for a setting, name it and the value the user must set first.
Already waiting for the user, so do not repeat them:
{pending}

Reply with ONLY a JSON object: {{"summary": "one or two sentences for the user", "proposals": [{{"old": "...", "text": "...", "why": "..."}}]}}
"""


def _same(text):
    """A rule's text with spacing, case and its bullet left out, to tell repeats."""
    return " ".join(str(text or "").split()).strip("- ").lower()


def proposal_change(p):
    """A proposal in words, for the phone."""
    if p["old"]:
        return f"Replaces:\n{p['old']}\n\nWith:\n{p['text']}" if p["text"].strip() else f"Removes:\n{p['old']}"
    return f"{'The whole file becomes' if p.get('whole') else 'Adds'}:\n{p['text']}"


class RulesMixin:
    # ------------------------------------------------------------------ proposals
    def records_proposals(self):
        return json.loads(self.store.kv_get("records_proposals") or "[]")

    def _save_proposals(self, pend):
        self.store.kv_set("records_proposals", json.dumps(pend[-30:]))

    def _proposal(self, pid):
        p = next((x for x in self.records_proposals() if x["id"] == int(pid)), None)
        if not p:
            raise ValueError("no such proposal")
        return p

    def _take_proposals(self, data, kind):
        """Store the rule proposals of an orchestrator reply; they wait for the user."""
        props = [p for p in data.get("proposals") or [] if isinstance(p, dict) and (
            str(p.get("text") or "").strip() or (str(p.get("old") or "").strip() and p.get("whole") is not True))]
        if not props:
            return
        limit = 2 * self.records.budgets["rules"]
        stored = known = 0
        with self.records.lock:
            pend = self.records_proposals()
            have = {(_same(p["old"]), _same(p["text"])) for p in pend}
            lines = {_same(line) for line in self.records.read(RULES).splitlines()}
            # An id is never used again: a phone message about an earlier proposal must not decide a later one.
            n = max([p["id"] for p in pend] + [int(self.store.kv_get("records_proposal_last") or 0)])
            for p in props[:REVIEW_PROPOSALS if kind == "rules_review" else REPLY_PROPOSALS]:
                text, old = str(p.get("text") or ""), str(p.get("old") or "")
                if len(text) > limit or len(old) > limit:
                    # A cut proposal would apply as a partial change: refuse it whole instead.
                    self.log("records", f"a proposal for {RULES} was refused: {max(len(text), len(old))} characters "
                                        f"(limit {limit}); propose smaller changes")
                    continue
                whole = p.get("whole") is True
                old = "" if whole else old
                mark = (_same(old), _same(text))
                if mark in have or (not old and _same(text) in lines):
                    known += 1
                    continue
                have.add(mark)
                n += 1
                stored += 1
                pend.append({"id": n, "text": text, "old": old, "whole": whole,
                             "why": str(p.get("why") or "")[:600], "ts": time.time(), "kind": kind})
            if stored:
                self._save_proposals(pend)
                self.store.kv_set("records_proposal_last", str(n))
        if stored:
            self.log("records", f"{stored} change(s) to {RULES} proposed; they wait for your approval")
        if known:
            self.log("records", f"{known} proposed change(s) to {RULES} left out: already waiting or in the rules")

    def proposals_view(self):
        """The waiting proposals as the cards show them: the size RULES.md would have, and the trim's state."""
        pend = self.records_proposals()
        if not pend:
            return []
        out = []
        now, budget = self.records.read(RULES), self.records.budgets["rules"]
        busy = self.__dict__.setdefault("_trimming", set())
        for p in pend:
            after = self.records.rules_after(p)
            size = len(after.encode("utf-8")) if after is not None else 0      # counted as the Records tab does
            over = after is not None and size > budget
            if after is None:
                note = (f"The text it replaces is not in {RULES} (or not just once), so it cannot be approved as it "
                        "is. Trim and approve can still fold it in.")
            else:
                note = f"{RULES} would be {size:,} of {budget:,} characters" + (
                    f": {size - budget:,} over its budget." if over else ".")
            t = dict(p.get("trim") or {})
            if t.get("text"):
                t["size_text"] = f"{RULES} would be {t['size']:,} of {budget:,} characters."
                diff = list(difflib.unified_diff(now.splitlines(), t["text"].splitlines(), lineterm="", n=0))
                t["diff"] = "\n".join(diff[2:]) or "(no change)"
            out.append(dict(p, applies=after is not None, over=over, size=size, budget=budget, size_text=note,
                            trimming=p["id"] in busy, trim=t or None))
        return out

    def decide_proposal(self, pid, approve, trim_ts=None, keep=False):
        """Approve or reject a proposal. trim_ts: write the trimmed file the user saw (its time) instead.
        keep: also keep the rule for other projects with the same pack (the card's "Also keep" box)."""
        with self.records.lock:
            p = self._proposal(pid)
            if approve:
                edit = self.records.rule_edit(p)
                if trim_ts is not None:
                    t = p.get("trim") or {}
                    if not t.get("text") or abs(t["ts"] - float(trim_ts)) > 0.01:
                        raise ValueError("that trimmed version is not waiting any more; look at the proposal again")
                    if t["base"] != self._rules_mark():
                        self._set_trim(pid, None)
                        raise ValueError(f"{RULES} has changed since it was trimmed; trim it again")
                    edit = {"file": RULES, "op": "write", "text": t["text"]}
                res = self.records.apply([edit], who="you (approved proposal)", rules_too=True)
                if res["refused"]:
                    raise ValueError(f"the change could not be applied: {res['refused'][0]['why']} (edit {RULES} "
                                     "yourself, trim and approve it, or reject the proposal)")
                if keep and p["text"].strip() and not p.get("whole"):
                    try:
                        self._keep_rule(p["text"])
                    except OSError as e:
                        # The rules are already written; only the library failed. The proposal is decided anyway.
                        self.log("error", f"the rule was applied, but it could not be kept for other projects: {e}")
            self._save_proposals([x for x in self.records_proposals() if x["id"] != p["id"]])
        self.log("records", f"you {'approved' if approve else 'rejected'} a change to {RULES}"
                 + (" (trimmed)" if approve and trim_ts is not None else "") + f": {p['why'][:120]}")

    # ------------------------------------------------------------------ trim and approve
    def _rules_mark(self):
        return hashlib.sha1(self.records.read(RULES).encode("utf-8")).hexdigest()

    def _set_trim(self, pid, trim):
        with self.records.lock:
            pend = self.records_proposals()
            for p in pend:
                if p["id"] == int(pid):
                    p.pop("trim", None)
                    if trim:
                        p["trim"] = dict(trim, ts=time.time())
            self._save_proposals(pend)

    def discard_trim(self, pid):
        self._proposal(pid)
        self._set_trim(pid, None)

    def trim_proposal(self, pid):
        """Have the orchestrator fold a proposal into the rules within the budget. The result waits on the card."""
        self._need_trust()
        with self.records.lock:
            p = self._proposal(pid)
            busy = self.__dict__.setdefault("_trimming", set())
            if p["id"] in busy:
                raise ValueError("the orchestrator is trimming it already")
            busy.add(p["id"])
            self._set_trim(pid, None)
        threading.Thread(target=self._trim, args=(p,), daemon=True).start()

    def _trim(self, p):
        try:
            got = self._trim_result(p)
        except Exception as e:
            got = {"error": str(e)[:300]}
        self._set_trim(p["id"], got)
        self._trimming.discard(p["id"])
        self.log("records", f"the trimmed {RULES} waits for you to look at it" if got.get("text")
                 else f"a change to {RULES} was not trimmed: {got['error']}")

    def _trim_result(self, p):
        budget = self.records.budgets["rules"]
        if p.get("whole"):
            change = f"Replace the whole file with:\n{p['text']}"
        elif p["old"]:
            change = f"Replace:\n{p['old']}\nWith:\n{p['text'].strip() or '(nothing: remove it)'}"
        else:
            change = f"Add:\n{p['text']}"
        again, size = "", 0
        for _ in range(2):                  # a result over the budget is asked for once more
            base = self._rules_mark()

            def make_text(resumed, seen, again=again):
                return TRIM_BRIEF.format(rules=self.records.path(RULES), budget=budget, aim=int(budget * 0.95),
                                         now=len(self.records.read(RULES).encode("utf-8")), again=again,
                                         why=p["why"] or "no reason given", change=change), None
            _, data = self._rules_call("trim", make_text, f"rules: trim proposal {p['id']}")
            text = str(data.get("rules") or "").strip() + "\n"
            if not text.strip():
                raise ValueError("the orchestrator's reply had no rules in it")
            size = len(text.encode("utf-8"))
            if size <= budget:
                return {"text": text, "size": size, "base": base, "note": str(data.get("note") or "")[:2000]}
            again = f"Your last version had {size} characters, which is over the budget: make it shorter.\n"
        raise ValueError(f"the orchestrator's version has {size:,} characters, over the budget of {budget:,}")

    def _rules_call(self, kind, make_text, reason):
        """One orchestrator call about the rules: (the call, its JSON reply). Raises ValueError when it failed."""
        from .engine import _SignedOut
        with self.orch_session() as home:
            home.orch_busy = "the project's rules"
            try:
                r = home._orch_call(kind, make_text, reason, log_name="rules", about=self,
                                    max_turns=home.cfg["orchestrator"].get("max_turns", 15))
            except _SignedOut as e:
                raise ValueError(f"{e} cannot be used now (signed out or at its limit)") from None
            finally:
                home.orch_busy = ""
        if r["killed"]:
            raise ValueError("the call was stopped")
        failed = r["code"] != 0 or providers.api_error(r["out"])
        home.store.update("sessions", r["sid"], status="failed" if failed else "done", ended=time.time(),
                          exit_code=r["code"])
        data = providers.extract_json(r["result"] or "") or providers.extract_json(r["out"])
        if failed or not isinstance(data, dict):
            raise ValueError("the orchestrator's call failed" if failed else "the orchestrator's reply could not be read")
        return r, data

    # ------------------------------------------------------------------ the review when AOS's guidance changes
    @staticmethod
    def guidance_version():
        from .config import DEFAULTS
        return f"{DEFAULTS['task_types_version']}.{GUIDANCE_VERSION}"

    def guidance_text(self):
        """What AOS tells its sessions, and its settings, as one text to search."""
        def plain(t):
            return t.replace("{{", "{").replace("}}", "}").strip()
        parts = ["# What AOS already does\nWritten by AOS for the orchestrator to search before it proposes a rule. "
                 "Do not edit: changes are overwritten.",
                 "## What the planner is told\n" + plain(providers.PLAN_BRIEF)]
        active = self.packs_active()
        for name in packs.ORDER:
            if name in active and packs.PACKS[name].get("plan_notes"):
                parts.append(f"## Planning notes: {packs.PACKS[name]['label']}\n{packs.plan_notes_text(name, self.cfg['task_types'])}")
        for name, use in self.plan_types().items():
            tt = self.cfg["task_types"].get(name) or {}
            body = "\n".join(str(tt[k]).strip() for k in ("about", "plan_notes", "brief") if tt.get(k))
            if use["in"] and body:
                parts.append(f"## Task type {name}\n{body}")
        parts += ["## What an implementer is told\n" + plain(providers.IMPLEMENTER_RULES) + "\n"
                  + plain(providers.NOT_RUN_RULE),
                  "## What a report session is told\n" + plain(providers.REPORT_BRIEF),
                  "## What the reviewer is told\n" + plain(providers.REVIEW_BRIEF) + "\n\n"
                  + providers.review_checks() + "\n" + REVIEW_RULES.strip()]
        docs = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
        for name in ("configuration.md", "safety.md"):
            try:
                with open(os.path.join(docs, name), encoding="utf-8") as f:
                    parts.append(f"## Settings, from AOS's {name}\n{f.read().strip()}")
            except OSError:
                pass
        return "\n\n".join(parts) + "\n"

    def guidance_file(self):
        """The path of .aos/guidance.md, written again when its text has changed."""
        path, text = os.path.join(self.cfg.dir, GUIDANCE_FILE), self.guidance_text()
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() == text:
                    return path
        except OSError:
            pass
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def rules_review_tick(self):
        """Offer the review once per change of AOS's guidance, in a project with rules worth reviewing."""
        now, seen = self.guidance_version(), self.store.kv_get("rules_guidance_seen") or ""
        if seen == now or not self.records_on():
            return
        path = os.path.join(self.cfg.dir, "records", RULES)
        if os.path.isfile(path) and os.path.getsize(path) >= REVIEW_FROM:
            self.store.kv_set("rules_review", json.dumps({"version": now, "from": seen, "ts": time.time()}))
        self.store.kv_set("rules_guidance_seen", now)

    def rules_review_offer(self):
        return json.loads(self.store.kv_get("rules_review") or "null")

    def decide_rules_review(self, yes):
        o = self.rules_review_offer()
        if not o:
            raise ValueError("no rules review is offered")
        if yes:
            self._need_trust()
        with self.records.lock:
            if self.__dict__.get("_rules_reviewing"):
                raise ValueError("the review is running already")
            self._rules_reviewing = bool(yes)
        if yes:
            threading.Thread(target=self._review_rules, args=(o,), daemon=True).start()
            return
        self.store.kv_set("rules_review", "")
        self.log("records", f"you declined the review of {RULES}; it is offered again when AOS's guidance changes")

    def _review_rules(self, offer):
        """The review call. Its proposals are taken by _orch_call like any reply's; its summary goes to the chat.
        A failed call leaves the offer, with the reason, so it can be tried again."""
        try:
            since = time.time()

            def make_text(resumed, seen):
                pending = "\n".join(f"- {_same(p['old'])[:150]} => {_same(p['text'])[:150]}" if p["old"] else
                                    f"- add: {_same(p['text'])[:300]}" for p in self.records_proposals())
                return RULES_REVIEW_BRIEF.format(rules=self.records.path(RULES), guidance=self.guidance_file(),
                                                 limit=REVIEW_PROPOSALS, pending=cut_section(pending, 4000) or "(none)"), None
            r, data = self._rules_call("rules_review", make_text, "rules: review against AOS's guidance")
            made = [p for p in self.records_proposals() if p["ts"] >= since and p["kind"] == "rules_review"]
            self.store.kv_set("rules_review", "")
            text = "\n\n".join(x for x in (
                str(data.get("summary") or "").strip()[:2000],
                f"{len(made)} proposal(s) from the rules review wait in Needs you. Nothing has been changed." if made
                else "The rules review proposes no changes.") if x)
            home = self.orch_home()
            home._save_orch_chat(home._orch_chat() + [{"who": "orchestrator", "ts": time.time(), "sid": r["sid"],
                                                       "chat": f"ch{home.chapter()['id']}", "text": text}])
            self.log("records", f"{RULES} reviewed against AOS's guidance: {len(made)} change(s) proposed")
        except Exception as e:
            self.store.kv_set("rules_review", json.dumps(dict(offer, error=str(e)[:300], ts=time.time())))
            self.log("error", f"reviewing the rules: {e}")
        finally:
            self._rules_reviewing = False

    # ------------------------------------------------------------------ rules kept for other projects
    # The library (aos-library/lessons/<pack>.md, beside .aos-app.json) holds rules approved with "Also keep for
    # other projects". A project with the same pack is offered them once: Adopt makes each a proposal here, which
    # the user approves like any other; nothing enters the rules directly.
    @staticmethod
    def _lessons_dir():
        from .app import library_folder
        return os.path.join(library_folder(), "lessons")

    def kept_packs(self):
        """The packs a rule of this project is kept under and offered from: its packs other than software, or
        software alone when that is all it uses."""
        return [p for p in self.packs_active() if p != "software"] or ["software"]

    def _keep_rule(self, text):
        added = keep_rule(self._lessons_dir(), self.kept_packs(), text, project_name(self.repo),
                          datetime.date.today().isoformat())
        if added:
            self.log("records", f"kept for other projects ({', '.join(added)}): {' '.join(text.split())[:120]}")

    def kept_needs(self):
        """One card for the kept rules this project has not been offered yet: Adopt or Not now."""
        offers = kept_offers(self._lessons_dir(), self.kept_packs(), self.repo)
        if not offers:
            return []
        labels = ", ".join(sorted({packs.PACKS.get(o["pack"], {}).get("label", o["pack"]) for o in offers}))
        key = hashlib.sha1(" ".join(sorted(o["key"] for o in offers)).encode("utf-8")).hexdigest()[:12]
        return [{"who": "orchestrator: kept rules", "key": f"kr{key}", "kind": "kept_rules", "ts": 0,
                 "packs": labels, "rules": offers, "keys": [o["key"] for o in offers],
                 "text": f"Other projects that use {labels} kept these rules. A rule that is true for one project "
                         "can mislead another."}]

    def decide_kept(self, adopt, keys):
        """Adopt or Not now for the kept rules the card showed (keys). Both remember them, so the card does not come
        back. Adopt sends each rule through the rule proposal path: it waits in Needs you to be approved."""
        want = {str(k) for k in keys or []}
        offers = [o for o in kept_offers(self._lessons_dir(), self.kept_packs(), self.repo) if o["key"] in want]
        if not offers:
            raise ValueError("those kept rules are not waiting any more")
        if adopt:
            props = [{"text": f"- {o['text']}", "why": f"Kept for other projects by {o['project']} on {o['date']}. A rule "
                                                "true for that project may not fit this one."} for o in offers]
            # Chunks of REPLY_PROPOSALS, so the per-reply cap never drops one. _take_proposals still drops a rule
            # over the size limit (it logs that), and leaves out one already waiting or in the rules (a repeat).
            for i in range(0, len(props), REPLY_PROPOSALS):
                self._take_proposals({"proposals": props[i:i + REPLY_PROPOSALS]}, "kept")
            waiting = {_same(p["text"]) for p in self.records_proposals()} | \
                {_same(x) for x in self.records.read(RULES).splitlines()}
            # Only the rules that became a proposal, or are already in the rules, are marked offered; the rest stay
            # on the card, so a rule AOS refused is not lost.
            done = [o for o in offers if _same(o["text"]) in waiting]
            kept_left = len(offers) - len(done)
            mark_offered(self._lessons_dir(), self.repo, [o["key"] for o in done])
            self.log("records", f"{len(done)} rule(s) kept by other projects adopted as proposals"
                     + (f"; {kept_left} could not be taken (see the log above) and stay in Needs you" if kept_left else ""))
            return
        mark_offered(self._lessons_dir(), self.repo, [o["key"] for o in offers])
        self.log("records", f"{len(offers)} rule(s) kept by other projects set aside")

    # ------------------------------------------------------------------ Needs you
    def rules_needs(self):
        out = []
        for p in self.proposals_view():
            t = p["trim"]
            out.append({"who": "orchestrator: records", "kind": "records_proposal", "proposal": p["id"],
                        # A finished trim is a new card, so it alerts and reaches the phone.
                        "key": f"rp{p['id']}-{int(p['ts'])}" + (f"-t{int(t['ts'])}" if t else ""),
                        "ts": t["ts"] if t else p["ts"], "old": p["old"], "new": p["text"], "p": p,
                        "text": f"A change to the project rules ({RULES}): {p['why'] or 'no reason given'}"})
        o = self.rules_review_offer()
        if o and not self.__dict__.get("_rules_reviewing"):
            out.append({"who": "orchestrator: records", "key": f"rr{o['version']}-{int(o['ts'])}",
                        "kind": "rules_review", "ts": o["ts"],
                        "text": ("AOS's built-in guidance has changed. " if o["from"] else
                                 "This project's rules have not been checked against AOS's built-in guidance. ")
                        + f"The orchestrator can check {RULES} for rules AOS now covers, rules a setting could "
                          "replace, and duplicates. It costs one orchestrator call, and each finding is a proposal "
                          "you approve or reject." + (f" The last try failed: {o['error']}." if o.get("error") else "")})
        return out + self.kept_needs()
