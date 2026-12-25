"""Contracts in the engine: contracts.json, the candidates card, the planner's contracts block and plan check, the
approval hold, the briefs, the docs kept true after a merge, drift in a batch, and the dashboard's calls.
The pure functions are in aos/contracts.py; this mixin only stores, asks and writes.

What is stored, and where:
- <repo>/.aos/contracts.json: the contracts (contracts.load / save), read again only when the file changed.
- <repo>/.aos/records/contracts/<slug>.md: each contract's doc, committed with the records.
- kv contracts:dropped: JSON list of candidate names the user dropped (the survey's kv survey:candidates stays as is).
- kv contract_ok:<item id>: JSON list of contract names approved for a change by that item and its later attempts.
- kv contracts:plan_warning: JSON {"ts", "items", "problems"} for the latest plan that still broke the contracts.
- kv plan_sid:<item id>: the orchestrator session that planned the item (only written when contracts exist), so a
  reviewer is told about the other items of the same plan.
"""
import json
import os
import re
import time

from . import contracts as C
from .policy import cut_section
from .status import SETTLED

CONTRACTS_FILE = "contracts.json"
STUB_HEAD = "# Contract: {name}\n"
SECTION_RE = re.compile(r"^## Contract[ \t]+(.+?)[ \t]*$", re.M)
LINE_SUFFIX = re.compile(r":\d+(?:-\d+)?$")

RESEND_CONTRACTS = """Your plan breaks these rules:
{problems}
Send the whole plan again, as ONLY one JSON object and nothing else, with the missing items added (or the claimed
files changed). When a contract's users need no change, add "contract_notes": {{"<contract name>": "<why>"}}
beside "work_items" instead of an item. Do not read any files or run anything first."""

IMPLEMENTER_NOTE = ("You cannot write under .aos, so the contract docs are updated by AOS from your report. Your change "
                    "touches the contracts above: end your final report with one section per contract you changed, "
                    "headed `## Contract <name>` (the name as listed above), holding the contract's updated doc text "
                    "(what it now promises). Without that section the reviewer sends the change back.")
REVIEWER_NOTE = ("A change to a contract must end its report with a section `## Contract <name>` holding the updated "
                 "doc text. Send the change back if that section is missing.")


def _slug_doc(contract):
    return contract.get("doc") or f"{C.DOC_DIR}/{C.slug(contract['name'])}.md"


def _clean_files(files):
    return [LINE_SUFFIX.sub("", f) for f in files]


def stub_text(contract):
    """The doc a new contract starts with, from what is known of it."""
    rule = C.CHANGE_RULES.get(contract.get("change"), "")
    lines = [STUB_HEAD.format(name=contract["name"]).rstrip("\n"), "",
             f"Kind: {contract.get('kind')}",
             f"Owner: {contract.get('owner') or 'not set'}",
             f"Used by: {', '.join(contract.get('used_by') or []) or 'none listed'}",
             f"Files: {', '.join(contract.get('files') or []) or 'none listed'}",
             f"Change rule: {contract.get('change')} ({rule})",
             f"Evidence: {contract.get('evidence') or 'none recorded'}", "",
             "## What it promises", "",
             "(Not written yet: the first item that changes this contract writes it in its report.)", ""]
    return "\n".join(lines)


def sections_of(report):
    """{contract name: doc text} for each `## Contract <name>` section of a report."""
    text = report or ""
    marks = list(SECTION_RE.finditer(text))
    out = {}
    for i, m in enumerate(marks):
        end = len(text)
        nxt = re.search(r"^## (?!Contract[ \t])", text[m.end():], re.M)
        if nxt:
            end = m.end() + nxt.start()
        if i + 1 < len(marks):
            end = min(end, marks[i + 1].start())
        body = text[m.end():end].strip()
        if body:
            out.setdefault(m.group(1).strip().strip("`"), body)
    return out


class ContractMixin:
    """Engine methods for contracts."""

    workspace = None          # set by App while this repository is a working member of an open, trusted workspace

    # ---------------------------------------------------------------- contracts between workspace members
    def _workspace_views(self):
        """(owned, used): the workspace's contracts rewritten in this repository's own paths. owned are those
        defined here, used those this repository relies on. Both empty outside a workspace."""
        ws = self.workspace
        me = ws.role_of(self.repo) if ws else ""
        if not me:
            return [], []

        def name(role):
            path = ws.path_of(role)
            return f"the {role} member ({path})" if path else f"the {role} member"

        owned, used = [], []
        for c, files, uses in C.member_view(ws.contracts_list(), me, ws.roles):
            owner = name(c["owner"]) if c.get("owner") else ""
            doc = os.path.join(ws.folder, *c["doc"].split("/")) if c.get("doc") else ""
            if files:
                others = [name(r) for r in ws.user_roles(c) if r.lower() != me.lower()]
                owned.append(dict(c, files=files, used_by=others, doc=doc, owner=owner))
            if uses:
                if not os.path.isfile(doc):
                    doc = ", ".join(c.get("files") or []) or "the contract's files"
                used.append(dict(c, files=files, used_by=uses, doc=doc, owner=owner))
        return owned, used

    def _workspace_brief(self, files, role):
        owned, used = self._workspace_views()
        parts = []
        mine = C.brief_part(owned, files, "implementer")
        if mine:
            parts.append("Between the members of this workspace:\n" + mine)
            if role == "reviewer":
                parts.append("Check that the change still agrees with how the other members named above use it.")
        if role == "implementer":
            parts.append(C.user_part(used, files))
        return "\n\n".join(p for p in parts if p)

    # ---------------------------------------------------------------- storage
    def contracts_path(self):
        return os.path.join(self.cfg.dir, CONTRACTS_FILE)

    def contracts_loaded(self):
        """(contracts, warnings), read again only when the file changed."""
        try:
            stamp = os.stat(self.contracts_path())
        except OSError:
            return [], []
        key = (stamp.st_mtime_ns, stamp.st_size)
        hit = self.__dict__.get("_contracts_cache")
        if not hit or hit[0] != key:
            hit = (key, C.load(self.contracts_path()))
            self.__dict__["_contracts_cache"] = hit
        return hit[1]

    def contracts_list(self):
        return self.contracts_loaded()[0]

    def _contracts_save(self, items):
        C.save(self.contracts_path(), items)
        self.__dict__.pop("_contracts_cache", None)

    def _kv_json(self, key, default):
        raw = self.store.kv_get(key)
        try:
            return json.loads(raw) if raw else default
        except ValueError:
            return default

    def _doc_rel(self, contract):
        """The doc's path inside the records folder, or '' when the doc is not under records/."""
        doc = (contract.get("doc") or "").replace("\\", "/")
        return doc[len("records/"):] if doc.startswith("records/") and ".." not in doc.split("/") else ""

    def _write_docs(self, writes, message):
        """writes: [(path inside the records, text)]. Written and committed together; a failure is logged."""
        if not writes:
            return
        try:
            with self.records.lock:
                for rel, text in writes:
                    self.records._write(rel, text)
                self.records.commit(message)
        except Exception as e:                                      # noqa: BLE001
            self.log("contracts", f"contract docs not written: {e}"[:300])

    # ---------------------------------------------------------------- candidates
    def contract_candidates(self):
        """The survey's candidate contracts that are not contracts yet and were not dropped."""
        cands = self._kv_json("survey:candidates", [])
        if not isinstance(cands, list):
            return []
        have = {c["name"] for c in self.contracts_list()}
        dropped = set(self._kv_json("contracts:dropped", []))
        return [c for c in cands if isinstance(c, dict) and c.get("name") not in have and c.get("name") not in dropped]

    def contracts_accept(self, names=None):
        """Accept candidates (all of them, or the named ones) into contracts.json, with a doc stub each."""
        self._need_trust()
        pending = self.contract_candidates()
        if names is not None:
            pending = [c for c in pending if c.get("name") in set(names)]
        existing = self.contracts_list()
        fresh = C.from_candidates(pending, existing)
        for c in fresh:
            c["files"] = _clean_files(c["files"])
        if not fresh:
            return {"accepted": []}
        self._contracts_save(list(existing) + fresh)
        writes = []
        for c in fresh:
            rel = self._doc_rel(c)
            if rel and not os.path.exists(os.path.join(self.records.root, rel)):
                writes.append((rel, stub_text(c)))
        self._write_docs(writes, "Contracts accepted: " + ", ".join(c["name"] for c in fresh))
        self.log("contracts", "accepted " + ", ".join(c["name"] for c in fresh))
        return {"accepted": [c["name"] for c in fresh]}

    def contracts_drop(self, names=None):
        """Drop candidates (all, or the named ones): they are not offered again."""
        pending = [c.get("name") for c in self.contract_candidates()]
        names = pending if names is None else [n for n in names if n in pending]
        dropped = self._kv_json("contracts:dropped", [])
        self.store.kv_set("contracts:dropped", json.dumps(list(dict.fromkeys(dropped + names))))
        return {"dropped": names}

    def contract_set(self, data, old_name=None):
        """Add a contract, or edit the one called old_name. Validated as contracts.load does."""
        self._need_trust()
        warnings = []
        entry = C._entry(data, warnings)
        if entry is None:
            raise ValueError("; ".join(warnings) or "not a contract")
        entry["files"] = _clean_files(entry["files"])
        items = list(self.contracts_list())
        old = old_name or entry["name"]
        clash = [c for c in items if c["name"] == entry["name"] and c["name"] != old_name]
        if clash or (old_name is None and any(c["name"] == entry["name"] for c in items)):
            raise ValueError(f"there is already a contract called {entry['name']}")
        if not entry["doc"]:
            before = next((c for c in items if c["name"] == old), None)
            entry["doc"] = (before or {}).get("doc") or f"{C.DOC_DIR}/{C.slug(entry['name'])}.md"
        items = [entry if c["name"] == old else c for c in items] if any(c["name"] == old for c in items) \
            else items + [entry]
        self._contracts_save(items)
        rel = self._doc_rel(entry)
        if rel and not os.path.exists(os.path.join(self.records.root, rel)):
            self._write_docs([(rel, stub_text(entry))], f"Contract added: {entry['name']}")
        self.log("contracts", f"contract {entry['name']} saved")
        return entry

    def contract_remove(self, name):
        self._need_trust()
        items = self.contracts_list()
        if not any(c["name"] == name for c in items):
            raise ValueError("no such contract")
        self._contracts_save([c for c in items if c["name"] != name])
        self.log("contracts", f"contract {name} removed (its doc is kept in the records)")
        return {"ok": True}

    def contracts_status(self):
        items, warnings = self.contracts_loaded()
        return {"items": items, "warnings": warnings, "candidates": self.contract_candidates(),
                "plan_warning": self._plan_warning()}

    def _plan_warning(self):
        """The warning on the latest plan, while any of its items (or a later attempt) is still unfinished."""
        w = self._kv_json("contracts:plan_warning", None)
        if not w:
            return None
        last = [self._latest_attempt(i) for i in w.get("items") or []]
        return w if any(i and not i["archived"] and i["status"] not in SETTLED for i in last) else None

    def contracts_plan_warning(self, act):
        """Your answer to that warning: "plan" has the orchestrator plan the missing items, "dismiss" hides it."""
        w = self._plan_warning()
        if act == "plan" and w:
            self.plan("Items " + ", ".join(f"#{i}" for i in w["items"]) + " change contracts without matching work for "
                      "their users. Plan only the missing matching items, or none if the users need no change:\n"
                      + "\n".join(f"- {p}" for p in w["problems"]))
        self.store.kv_set("contracts:plan_warning", "")
        return {"ok": True}

    # ---------------------------------------------------------------- the planner
    def contracts_plan_text(self):
        """For the planner: one line per contract, cut to plan_budgets.contracts. '' when there are none."""
        items = self.contracts_list()
        if not items:
            return ""
        lines = ["## Contracts (.aos/contracts.json)",
                 "Other work relies on these staying as they are. An item that claims a contract's files needs, for "
                 "'with-users', matching items for every user in the same plan, or \"contract_notes\": "
                 "{\"<name>\": \"<why its users need no change>\"} beside work_items; for 'approve', the user approves it "
                 "before it starts."]
        for c in items:
            lines.append(f"- {c['name']} ({c['kind']}); owner: {c.get('owner') or 'not set'}; "
                         f"used_by: {', '.join(c.get('used_by') or []) or 'none'}; "
                         f"files: {', '.join(c.get('files') or []) or 'none'}; "
                         f"change: {c['change']} ({C.CHANGE_RULES.get(c['change'], '')})")
        budget = int((self.cfg.data.get("plan_budgets") or {}).get("contracts") or 2000)
        return cut_section("\n".join(lines), budget, self.contracts_path())

    def _contracts_plan_part(self):
        text = self.contracts_plan_text()
        return "\n\n" + text if text else ""

    def _plan_problems(self, work_items, notes=None):
        """Problem lines for a parsed plan's work_items (items are named by their titles, as they have no ids yet)."""
        items = self.contracts_list()
        if not items or not isinstance(work_items, list):
            return []
        # A contract whose users need no change, with the planner's reason.
        notes = notes if isinstance(notes, dict) else {}
        items = [c for c in items if len(str(notes.get(c["name"]) or "").strip()) < 12]
        plan = []
        for w in work_items:
            if isinstance(w, dict):
                title = str(w.get("title", "untitled"))[:200]
                plan.append({"id": f'"{title}"', "files": [str(f) for f in (w.get("files") or [])]})
        return [re.sub(r'^#("[^"]*")', r"Item \1", p) for p in C.plan_check(items, plan)]

    def contracts_plan_check(self, data):
        """For _orch_call: the problems of a parsed plan reply, [] when it is fine."""
        data = data or {}
        return self._plan_problems(data.get("work_items"), data.get("contract_notes"))

    def contracts_plan_done(self, data, made, sid):
        """After a plan is made: remember which session planned the items, and set or clear the plan warning."""
        if not self.contracts_list():
            self.store.kv_set("contracts:plan_warning", "")
            return
        for iid in made:
            self.store.kv_set(f"plan_sid:{iid}", str(sid))
        problems = self._plan_problems(data.get("work_items"), data.get("contract_notes"))
        if problems:
            # Only the items the problems name, not the whole plan.
            made = [i for i in made if any(f'"{(self.store.get("work_items", i) or {}).get("title")}"' in p
                                           for p in problems)] or made
            self.store.kv_set("contracts:plan_warning", json.dumps({"ts": time.time(), "items": made,
                                                                    "problems": problems}))
            for iid in made:
                row = self.store.get("work_items", iid)
                if row:
                    self.store.update("work_items", iid, notes=(row["notes"] + " Contract warning: "
                                                                + " ".join(problems))[:1000])
            self.log("contracts", f"the plan still breaks {len(problems)} contract rule(s): " + " ".join(problems)[:300])
        else:
            self.store.kv_set("contracts:plan_warning", "")

    # ---------------------------------------------------------------- approval
    def _approve_needed(self, item):
        """The names of the approve contracts the item's claim touches that are not approved for it. A report item
        changes no files, so it needs none. An approval holds for every later attempt at the same work: a retry
        asks only about a contract its earlier attempts were not approved for."""
        if self.is_report(item):
            return []
        items = self.contracts_list() + self._workspace_views()[0]
        if not items:
            return []
        ok, at = set(), item
        while at:
            ok.update(self._kv_json(f"contract_ok:{at['id']}", []))
            at = self.store.get("work_items", at["parent_id"]) if at["parent_id"] else None
        return [c["name"] for c in C.needs_approval(items, item["files"] or []) if c["name"] not in ok]

    def contract_hold(self, item):
        """The wait text that holds a queued item until you approve its change to a contract; '' when none."""
        need = self._approve_needed(item)
        return ("your approval to change contract " + ", ".join(need) + " (Needs you)") if need else ""

    def contract_approve(self, iid, names=None, by=""):
        """names: only these contracts (None: every one the item is held for). by: who approved, when not you."""
        item = self.store.get("work_items", iid)
        if not item:
            raise ValueError("no such item")
        have = self._kv_json(f"contract_ok:{iid}", [])
        self.store.kv_set(f"contract_ok:{iid}", json.dumps(list(dict.fromkeys(
            have + (self._approve_needed(item) if names is None else names)))))
        self.store.update("work_items", iid, notes=f"Contract change approved{' by ' + by if by else ''}."[:500])
        self.log("contracts", f"#{iid}: change to its contracts approved{' by ' + by if by else ''}"[:400])
        return {"ok": True}

    def contract_refuse(self, iid):
        item = self.store.get("work_items", iid)
        if not item:
            raise ValueError("no such item")
        need = self._approve_needed(item)
        self.item_action(iid, "cancel")
        self.store.update("work_items", iid, notes="Cancelled: you refused the change to contract "
                                                   + (", ".join(need) or "(unknown)") + ".")
        self.log("contracts", f"#{iid}: cancelled, you refused its change to a contract")
        return {"ok": True}

    # ---------------------------------------------------------------- Needs you
    def contract_needs(self):
        out = []
        if not self.cfg.trusted:
            return out
        cands = self.contract_candidates()
        if cands:
            names = [c.get("name") for c in cands]
            out.append({"who": "project survey", "key": "cc" + "-".join(names)[:60], "kind": "contract_candidates",
                        "ts": float(self._kv_json("survey:meta", {}).get("at") or time.time()), "names": names,
                        "acts": [{"id": "accept", "label": "Accept all"}, {"id": "dismiss", "label": "Dismiss"}],
                        "act": "contracts_accept", "decline": "contracts_drop",
                        "text": f"{len(cands)} candidate contracts from the survey: " + ", ".join(names)
                                + ". Accepted ones are kept in .aos/contracts.json and shown to planners and agents."})
        items = self.contracts_list() + self._workspace_views()[0]
        if items:
            for it in self.store.query("SELECT * FROM work_items WHERE status='queued' ORDER BY id"):
                need = self._approve_needed(it) if it["id"] not in self.consulting else []
                if need:
                    kinds = {c["name"]: c["kind"] for c in items}
                    out.append({"who": f"#{it['id']} {it['title']}", "key": f"ca{it['id']}", "kind": "contract_approve",
                                "item": it["id"], "ts": it["updated"], "names": need,
                                "acts": [{"id": "approve", "label": "Approve"}, {"id": "refuse", "label": "Refuse"}],
                                "act": "contract_approve", "decline": "contract_refuse",
                                "text": "; ".join(f"#{it['id']} would change contract {n} ({kinds.get(n, '')})"
                                                  for n in need)})
        return out

    # ---------------------------------------------------------------- briefs
    def contracts_brief_text(self, item, role):
        """The repository's contracts for this item, then those between workspace members."""
        parts = [self._repo_brief_text(item, role), self._workspace_brief(item["files"] or [], role)]
        return "\n\n".join(p for p in parts if p)

    def _repo_brief_text(self, item, role):
        """For an implementer or reviewer brief: the contracts the item touches, those it only uses, and (for the
        reviewer) the items of the same plan that cover the users. '' when the item touches none."""
        items = self.contracts_list()
        if not items:
            return ""
        files = item["files"] or []
        parts = []
        mine = C.brief_part(items, files, role)
        if mine:
            parts.append(mine)
            parts.append(REVIEWER_NOTE if role == "reviewer" else IMPLEMENTER_NOTE)
            if role == "reviewer":
                parts.append(self._contract_users_text(item, items))
        elif role == "implementer":
            pass
        use = C.user_part(items, files) if role == "implementer" else ""
        if use:
            parts.append(use)
        return "\n\n".join(p for p in parts if p)

    def _contract_users_text(self, item, items):
        sid = self.store.kv_get(f"plan_sid:{item['id']}")
        sibs = []
        if sid:
            for r in self.store.query("SELECT * FROM work_items WHERE id<>? AND status<>'cancelled'", (item["id"],)):
                if self.store.kv_get(f"plan_sid:{r['id']}") == sid:
                    sibs.append(r)
        plan = [{"id": r["id"], "files": r["files"] or []} for r in sibs]
        by_id = {r["id"]: r for r in sibs}
        lines = []
        for c in C.touching(items, item["files"] or []):
            for pattern, ids in C.users_of(c, plan).items():
                found = "; ".join(f"#{i} {by_id[i]['title']} ({by_id[i]['status']})" for i in ids) \
                    or "no item in this plan covers it"
                lines.append(f"Users of {c['name']} in {pattern}: {found}")
        return "\n".join(lines)

    # ---------------------------------------------------------------- docs after a merge
    def contracts_stash_docs(self, item, report):
        """At session finish, with the whole report in hand: keep its `## Contract <name>` sections in kv
        contract_docs:<item id> (a JSON map, name to text). The session summary is cut, so it cannot be relied on."""
        try:
            if not self.contracts_list():
                return
            found = sections_of(report or "")
            if found:
                self.store.kv_set(f"contract_docs:{item['id']}", json.dumps(found))
        except Exception as e:                                      # noqa: BLE001
            self.log("contracts", f"#{item['id']}: contract sections not kept: {e}"[:300])

    def contracts_after_merge(self, item, s):
        """An item that touched contracts and ended its report with `## Contract <name>` sections: write each to
        that contract's doc and commit the records. Never raises."""
        try:
            items = self.contracts_list()
            if not items:
                return
            touched = C.touching(items, list((s or {}).get("touched") or item["files"] or []))
            sections = self._kv_json(f"contract_docs:{item['id']}", {})
            self.store.kv_set(f"contract_docs:{item['id']}", "")
            writes, names = [], []
            for c in touched:
                text = sections.get(c["name"])
                rel = self._doc_rel(c) if c.get("doc") else self._doc_rel({"doc": _slug_doc(c)})
                if text and rel:
                    writes.append((rel, f"# Contract: {c['name']}\n\n{text}\n"))
                    names.append(c["name"])
            self._write_docs(writes, f"Contract docs from #{item['id']}: " + ", ".join(names))
            if names:
                self.log("contracts", f"#{item['id']}: contract doc updated for " + ", ".join(names))
            missing = [c["name"] for c in touched if c["name"] not in sections]
            if missing:
                self.log("contracts", f"#{item['id']}: its report has no '## Contract' section for "
                                      + ", ".join(missing) + "; the doc was not updated")
        except Exception as e:                                      # noqa: BLE001
            self.log("contracts", f"#{item['id']}: contract docs not updated: {e}"[:300])

    # ---------------------------------------------------------------- drift
    def contracts_drift(self, items, sessions, note):
        """For each item in a batch: contracts its changed files touch that its claim did not cover. Written to the
        batch log and added to the item's notes. Never raises."""
        try:
            contracts = self.contracts_list()
            if not contracts:
                return
            for it in items:
                s = sessions.get(it["id"]) or {}
                found = C.drift(contracts, list(s.get("touched") or []), list(it["files"] or []))
                if not found:
                    continue
                text = "; ".join(f"contract {d['name']} changed outside the item's claim ({', '.join(d['files'][:5])})"
                                 for d in found)
                note(f"DRIFT #{it['id']}: {text}")
                row = self.store.get("work_items", it["id"])
                self.store.update("work_items", it["id"], notes=((row["notes"] or "") + " Drift: " + text)[:1000])
        except Exception as e:                                      # noqa: BLE001
            note(f"drift check failed: {e}")
