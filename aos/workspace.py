"""A workspace: several repositories that make one product, held above their engines.

The folder holds workspace.json (members and settings), state.db, records/ and logs/. Each working member
stays an ordinary repository with its own Engine (opened through App); a reference member is context only
and gets no engine. workspace.json is trusted like a repository config (aos/trust.py, kind "workspace"):
a change made outside AOS untrusts it, an untrusted workspace still loads but opens no members and its
`integration` commands are not used."""
import json
import os
import re
import time
import uuid

from . import changesets, setlanding, survey, trust
from . import contracts as C
from .contracting import sections_of, stub_text
from .deadlock import DEP_DONE
from .policy import cut_section

FILE = "workspace.json"
KIND = "workspace"
CONTRACTS_FILE = "contracts.json"
MAP_FILE = "MAP.md"
LINE_SUFFIX = re.compile(r":\d+(?:-\d+)?$")
# A dependency in another member lets its dependents start once it is accepted by review (not merged).
ACCEPTED = ("ready", "merging", "held") + DEP_DONE
UNMERGED = ("ready", "merging", "held")          # accepted, and its change may still be in its worktree
PLAN_RULES = """This plan covers a workspace of several repositories that make one product. Every work item gets
"member": the role (below) of the one repository it changes; its files are relative to that repository. A change that
needs two repositories is two items. depends_on names items of the same member. An item that needs another member's
item first gives "depends_on_external": [{"member": "<role>", "item": "<title, or #id of one in flight>"}]; it starts
once that item is accepted by review and reads its changes. Never make dependencies go in a circle between members.
Plan items only for working members."""


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def contract_doc_writes(contracts, roles, report, touched=None):
    """Where each `## Contract <name>` section of a member's report is written. The doc's place comes from
    contracts.json: "role:records/..." is that member's records, anything else is the workspace's own records.
    touched: the item's changed files; a contract they do not touch is skipped (None: no filter).
    Returns [{"where": role or "", "rel": path inside the records, "name", "text"}]."""
    sections = sections_of(report)
    hit = None if touched is None else {c.get("name") for c in C.touching(contracts, touched)}
    out = []
    for c in contracts if isinstance(contracts, (list, tuple)) else []:
        if not isinstance(c, dict):
            continue
        name = c.get("name")
        if name not in sections or (hit is not None and name not in hit):
            continue
        doc = (c.get("doc") or "").strip() or f"{C.DOC_DIR}/{C.slug(name)}.md"
        role, path = C.split_ref(doc, roles)
        path = path.replace("\\", "/")
        if not path.startswith("records/") or ".." in path.split("/"):
            continue
        out.append({"where": role, "rel": path[len("records/"):], "name": name,
                    "text": f"# Contract: {name}\n\n{sections[name]}\n"})
    return out


def _norm_members(members):
    """Validated, normalised member dicts. Raises ValueError naming the first problem."""
    out, seen = [], set()
    if not isinstance(members, (list, tuple)):
        raise ValueError("members must be a list")
    for m in members:
        if isinstance(m, str):
            m = {"path": m}
        if not isinstance(m, dict) or not str(m.get("path") or "").strip():
            raise ValueError("each member needs a path")
        raw = str(m["path"]).strip().strip('"')
        if not os.path.isabs(os.path.expanduser(raw)):
            raise ValueError(f"member path must be absolute: {raw}")
        path = os.path.normpath(os.path.expanduser(raw))
        if not os.path.exists(os.path.join(path, ".git")):
            raise ValueError(f"{path} is not a git repository")
        k = _key(path)
        if k in seen:
            raise ValueError(f"{path} is listed twice")
        seen.add(k)
        out.append({"path": path, "role": str(m.get("role") or "").strip(),
                    "about": str(m.get("about") or "").strip(), "reference": bool(m.get("reference"))})
    return out


class Workspace:
    def __init__(self, folder):
        self.folder = os.path.abspath(os.path.expanduser(str(folder).strip().strip('"')))
        path = os.path.join(self.folder, FILE)
        if not os.path.isfile(path):
            raise ValueError(f"{self.folder} has no {FILE}")
        try:
            with open(path, "rb") as f:
                raw = f.read()
            data = json.loads(raw.decode("utf-8"))
        except (OSError, ValueError) as e:
            raise ValueError(f"{path} could not be read: {e}")
        if not isinstance(data, dict):
            raise ValueError(f"{path} is not a workspace file")
        self.name = str(data.get("name") or "").strip() or os.path.basename(self.folder)
        self.local_mode = bool(data.get("local_mode"))
        self.members = _norm_members(data.get("members") or [])
        integ = data.get("integration")
        self.integration = integ if isinstance(integ, dict) else {}

    # ---- creating and saving
    @classmethod
    def create(cls, folder, name, members):
        folder = os.path.abspath(os.path.expanduser(str(folder).strip().strip('"')))
        if os.path.exists(os.path.join(folder, FILE)):
            raise ValueError(f"{folder} already holds a workspace")
        members = _norm_members(members)
        if not str(name or "").strip():
            raise ValueError("a workspace needs a name")
        os.makedirs(os.path.join(folder, "logs"), exist_ok=True)
        from .store import Store
        from .records import Records
        Store(os.path.join(folder, "state.db")).db.close()
        Records(folder).ensure()
        ws = object.__new__(cls)
        ws.folder, ws.name, ws.local_mode = folder, str(name).strip(), False
        ws.members, ws.integration = members, {}
        ws._write(record=True)
        return ws

    def _data(self):
        return {"name": self.name, "local_mode": self.local_mode, "members": self.members,
                "integration": self.integration}

    def _write(self, record):
        path = os.path.join(self.folder, FILE)
        raw = json.dumps(self._data(), indent=2).encode("utf-8")
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, path)
        if record:
            trust.record(self.folder, trust.digest(raw), KIND)

    def save(self):
        """AOS's own save: recorded as trusted, but only if the file was trusted as it stood."""
        if not self.trusted:
            raise ValueError("this workspace file changed outside AOS and is not trusted yet")
        self._write(record=True)

    # ---- trust
    def _digest(self):
        try:
            with open(os.path.join(self.folder, FILE), "rb") as f:
                return trust.digest(f.read())
        except OSError:
            return None

    @property
    def trusted(self):
        d = self._digest()
        return d is not None and trust.recorded(self.folder, KIND) == d

    def trust(self):
        """The user trusts the file as it is now."""
        d = self._digest()
        if d is None:
            raise ValueError("workspace.json is missing")
        trust.record(self.folder, d, KIND)

    @property
    def commands(self):
        """The integration block, only while trusted (it names commands AOS would run)."""
        return self.integration if self.trusted else {}

    # ---- members
    @property
    def working(self):
        return [m for m in self.members if not m["reference"]]

    @property
    def references(self):
        return [m for m in self.members if m["reference"]]

    def set_members(self, members):
        new = _norm_members(members)
        if not self.trusted:
            raise ValueError("this workspace file changed outside AOS and is not trusted yet")
        self.members = new
        self.save()

    def set_local_mode(self, on, app=None):
        """Set the workspace flag and, for every open working member, local_mode in its config through
        the engine's normal config update. Nothing changes if a member refuses (untrusted config)."""
        on = bool(on)
        engines = []
        if app is not None:
            for m in self.working:
                eng = app.engines.get(_key(m["path"]))
                if eng:
                    if not eng.cfg.trusted:
                        raise ValueError(f"{m['path']}: its config is not trusted yet")
                    engines.append(eng)
        self.local_mode = on
        self.save()
        for eng in engines:
            if bool(eng.cfg["local_mode"]) != on:
                eng.cfg.update(dict(eng.cfg.data, local_mode=on))

    # ---- roles
    @staticmethod
    def _role(m):
        return m["role"] or os.path.basename(m["path"])

    @property
    def roles(self):
        return [self._role(m) for m in self.members]

    def role_of(self, path):
        """The role of the working member at this path, or ''."""
        return next((self._role(m) for m in self.working if _key(m["path"]) == _key(path)), "")

    def path_of(self, role):
        return next((m["path"] for m in self.members if self._role(m).lower() == role.lower()), "")

    def user_roles(self, contract):
        return list(dict.fromkeys(C.split_ref(u, self.roles)[0] or u for u in contract.get("used_by") or []))

    # ---- the workspace's own kv (state.db) and records
    def _kv(self, key, value=None):
        """Read the JSON at key (None when unset), or write it when value is given."""
        from .store import Store
        store = Store(os.path.join(self.folder, "state.db"))
        try:
            if value is not None:
                store.kv_set(key, json.dumps(value))
                return value
            try:
                return json.loads(store.kv_get(key) or "null")
            except ValueError:
                return None
        finally:
            store.db.close()

    def _write_records(self, writes, message):
        from .records import Records
        records = Records(self.folder).ensure()
        with records.lock:
            for rel, text in writes:
                records._write(rel, text)
            records.commit(message)

    def _need_trust(self):
        if not self.trusted:
            raise ValueError("this workspace file changed outside AOS and is not trusted yet")

    # ---- the workspace map
    def map_path(self):
        return os.path.join(self.folder, "records", MAP_FILE)

    def map_item(self, app):
        """(member path, item id) of a map survey still waiting, running or failed, or None."""
        for m in self.working:
            eng = app.engines.get(_key(m["path"]))
            iid = eng.map_item_open(self.folder) if eng else None
            if iid:
                return m["path"], iid
        return None

    def map_run(self, app):
        """Map the workspace: a survey item in the first open working member."""
        self._need_trust()
        if len(self.members) < 2:
            raise ValueError("a workspace map needs two or more members")
        waiting = self.map_item(app)
        if waiting:
            return {"member": waiting[0], "id": waiting[1]}
        eng = next((app.engines[_key(m["path"])] for m in self.working if _key(m["path"]) in app.engines), None)
        if not eng:
            raise ValueError("open a working member first")
        previous = None
        if os.path.isfile(self.map_path()):
            with open(self.map_path(), encoding="utf-8", errors="replace") as f:
                previous = f.read()
        brief = survey.map_brief(self.name, [dict(m, role=self._role(m)) for m in self.members], previous)
        return {"member": eng.repo, "id": eng.map_survey_run(self.folder, self.name, brief)}

    def map_write(self, text, candidates):
        """The map's report: MAP.md into the records, the candidates into state.db."""
        self._write_records([(MAP_FILE, text)], "Workspace map")
        self._kv("map:candidates", candidates)
        self._kv("map:at", time.time())

    def map_dismiss(self):
        self._kv("map:hidden", True)
        return {"ok": True}

    # ---- contracts between members (<folder>/contracts.json)
    def contracts_path(self):
        return os.path.join(self.folder, CONTRACTS_FILE)

    def contracts_loaded(self):
        return C.load(self.contracts_path())

    def contracts_list(self):
        return self.contracts_loaded()[0]

    def contract_candidates(self):
        have = {c["name"] for c in self.contracts_list()}
        have |= set(self._kv("contracts:dropped") or [])
        return [c for c in self._kv("map:candidates") or [] if c.get("name") not in have]

    def _stubs(self, contracts, message):
        writes = []
        for c in contracts:
            doc = c.get("doc") or ""
            if doc.startswith(C.DOC_DIR + "/") and ".." not in doc.split("/") \
                    and not os.path.exists(os.path.join(self.folder, *doc.split("/"))):
                writes.append((doc[len("records/"):], stub_text(c)))
        if writes:
            self._write_records(writes, message)

    def contracts_accept(self, names=None):
        self._need_trust()
        pending = [c for c in self.contract_candidates() if names is None or c.get("name") in names]
        fresh = C.from_candidates(pending, self.contracts_list())
        for c in fresh:                       # "role:path:12" -> "role:path"
            c["files"] = [LINE_SUFFIX.sub("", f) for f in c["files"]]
        if fresh:
            C.save(self.contracts_path(), self.contracts_list() + fresh)
            self._stubs(fresh, "Contracts accepted: " + ", ".join(c["name"] for c in fresh))
        return {"accepted": [c["name"] for c in fresh]}

    def contracts_drop(self, names=None):
        pending = [c["name"] for c in self.contract_candidates()]
        names = pending if names is None else [n for n in names if n in pending]
        self._kv("contracts:dropped", list(dict.fromkeys((self._kv("contracts:dropped") or []) + names)))
        return {"dropped": names}

    def contract_set(self, data, old_name=None):
        """Add a contract, or edit the one called old_name."""
        self._need_trust()
        warnings = []
        entry = C._entry(data, warnings)
        if entry is None:
            raise ValueError("; ".join(warnings) or "not a contract")
        entry["files"] = [LINE_SUFFIX.sub("", f) for f in entry["files"]]
        items = self.contracts_list()
        if any(c["name"] == entry["name"] and c["name"] != old_name for c in items):
            raise ValueError(f"there is already a contract called {entry['name']}")
        before = next((c for c in items if c["name"] == old_name), None)
        entry["doc"] = entry["doc"] or (before or {}).get("doc") or f"{C.DOC_DIR}/{C.slug(entry['name'])}.md"
        C.save(self.contracts_path(), [entry if c is before else c for c in items] if before else items + [entry])
        self._stubs([entry], f"Contract saved: {entry['name']}")
        return entry

    def contract_remove(self, name):
        self._need_trust()
        items = self.contracts_list()
        if not any(c["name"] == name for c in items):
            raise ValueError("no such contract")
        C.save(self.contracts_path(), [c for c in items if c["name"] != name])
        return {"ok": True}

    # ---- Needs you (the workspace's own cards)
    def needs(self, app):
        if not self.trusted:
            return []
        out = []
        base = {"who": "workspace " + self.name, "member": ""}
        opened = sum(1 for m in self.working if _key(m["path"]) in app.engines)
        if opened >= 2 and not os.path.isfile(self.map_path()) and not self._kv("map:hidden") \
                and not self.map_item(app):
            out.append(dict(base, key="wm" + self.folder, kind="ws_map", ts=time.time(),
                            acts=[{"id": "map", "label": "Map"}, {"id": "dismiss", "label": "Not now"}],
                            text="Map the workspace: an agent reads the members and writes MAP.md, how they talk "
                                 "to each other, with candidate contracts between them. It changes nothing in them."))
        names = [c["name"] for c in self.contract_candidates()]
        if names:
            out.append(dict(base, key="wc" + "-".join(names)[:60], kind="ws_candidates", names=names,
                            ts=float(self._kv("map:at") or time.time()),
                            acts=[{"id": "accept", "label": "Accept all"}, {"id": "dismiss", "label": "Dismiss"}],
                            text=f"{len(names)} candidate contracts between members: " + ", ".join(names)
                                 + ". Accepted ones are kept in the workspace's contracts.json."))
        return out + setlanding.cards(self)

    # ---- the engines of the open working members (the engine sets and clears its own entry)
    def attach(self, engine):
        self.__dict__.setdefault("engines", {})[_key(engine.repo)] = engine

    def detach(self, engine):
        engines = self.__dict__.get("engines", {})
        if engines.get(_key(engine.repo)) is engine:
            del engines[_key(engine.repo)]

    def engine_of(self, role):
        """The open engine of the working member with this role, or None."""
        path = next((m["path"] for m in self.working if self._role(m).lower() == str(role).lower()), None)
        return self.__dict__.get("engines", {}).get(_key(path)) if path else None

    def host(self):
        """The member engine that holds the workspace's orchestrator (its chapter and orch_lock): the first
        open working member."""
        return next((e for e in (self.engine_of(self._role(m)) for m in self.working) if e), None)

    def require_open(self):
        roles = [self._role(m).lower() for m in self.working]
        if len(set(roles)) != len(roles):
            raise ValueError("two members of the workspace share a role: give each its own to plan")
        closed = [self._role(m) for m in self.working if not self.engine_of(self._role(m))]
        if closed:
            raise ValueError("open these workspace members first: " + ", ".join(closed))

    # ---- planning
    def plan_text(self, brief=False):
        """The repository part of a workspace plan request. brief: a conversation that already holds it gets
        only the rules and each member's work in flight and dropped ideas."""
        from . import git_ops
        from .engine import IN_FLIGHT, repo_overview
        n = max(1, len(self.working))
        parts = [PLAN_RULES]
        if not brief:
            if os.path.isfile(self.map_path()):
                with open(self.map_path(), encoding="utf-8", errors="replace") as f:
                    parts.append(cut_section("## Workspace map\n" + f.read().strip(), 3000, self.map_path()))
            lines = [f"- {c['name']} ({c['kind']}); owner: {c.get('owner') or 'not set'}; used_by: "
                     f"{', '.join(c.get('used_by') or []) or 'none'}; files: {', '.join(c.get('files') or []) or 'none'}; "
                     f"change: {c['change']} ({C.CHANGE_RULES.get(c['change'], '')})" for c in self.contracts_list()]
            if lines:
                parts.append(cut_section("## Contracts between members\n" + "\n".join(lines), 2000,
                                         self.contracts_path()))
        for m in self.members:
            role = self._role(m)
            eng = None if m["reference"] else self.engine_of(role)
            head = (f"## Member {role}: {m['path']}"
                    + (" (reference only: never plan items for it)" if m["reference"] else "")
                    + (f"\n{m['about']}" if m["about"] else ""))
            if not eng:
                parts.append(head)
                continue
            body = [head]
            if not brief:
                body.append("Task types: " + ", ".join(k for k, v in eng.plan_types().items() if v["in"]))
                body.append(cut_section(eng.survey_plan_text(), 3000 // n, eng.survey_path()))
                body.append(repo_overview(git_ops.git(eng.repo, "ls-files").splitlines(), limit=4000 // n,
                                          list_under=1500 // n))
                if eng.records_on() and os.path.isdir(eng.records.root):
                    body.append(cut_section("Records:\n" + eng.records.index(), 1200 // n, eng.records.root))
            rows = eng.store.query(f"SELECT id,title,status,files FROM work_items WHERE archived=0 AND "
                                   f"status IN {IN_FLIGHT} ORDER BY id")
            flight = "\n".join(f"- #{r['id']} [{r['status']}] {r['title']} ({', '.join(r['files'][:6])})"
                               for r in rows) or "(none)"
            body.append("Work in flight:\n" + cut_section(flight, 3000 // n, eng.briefs_dir))
            dropped = eng.policy.tried_and_dropped(eng.store)
            if dropped:
                body.append("Tried and dropped:\n" + cut_section(dropped, 1500 // n))
            parts.append("\n".join(body))
        return "\n\n".join(parts)

    def read_plan(self, work_items):
        """(rows, refusals) for a parsed plan. rows, one per item: {"member": role, "deps": [refs in the same
        member], "ext": [(role, ref)]}, a ref being a title or an id. refusals: what stops the plan being made
        (an unknown member, a dependency circle between members)."""
        roles = {self._role(m).lower(): self._role(m) for m in self.working}
        work_items = [w if isinstance(w, dict) else {} for w in work_items]

        def title(v):
            return str(v).strip().lower()

        known = {}                                      # title -> the roles that have an item called that
        for w in work_items:
            known.setdefault(title(w.get("title", "untitled"))[:200], []).append(roles.get(title(w.get("member"))))
        for role in roles.values():
            eng = self.engine_of(role)
            if eng:
                for r in eng.store.query("SELECT title FROM work_items WHERE status NOT IN "
                                         "('merged','applied','cancelled')"):
                    known.setdefault(title(r["title"]), []).append(role)
        rows, refusals, graph = [], [], {}
        for w in work_items:
            name = str(w.get("title", "untitled"))[:200]
            member = roles.get(title(w.get("member")))
            if not member:
                refusals.append(f"Item \"{name}\" needs \"member\", one of: {', '.join(roles.values())}.")
            deps, ext = [], []
            for d in w.get("depends_on") or []:
                owners = known.get(title(d), [])
                if owners and member not in owners and owners[0]:
                    ext.append((owners[0], d))
                else:
                    deps.append(d)
            for e in w.get("depends_on_external") or []:
                role = roles.get(title(e.get("member"))) if isinstance(e, dict) else None
                ref = e.get("item") if isinstance(e, dict) else None
                if not role or ref in (None, ""):
                    refusals.append(f"Item \"{name}\": each depends_on_external needs a working member and an item.")
                elif role == member:
                    deps.append(ref)
                else:
                    ext.append((role, ref))
            rows.append({"member": member, "deps": deps, "ext": ext})
            graph[(member, title(name))] = [(member, title(d)) for d in deps] + [(r, title(d)) for r, d in ext]
        cycle = changesets.cross_cycle(graph)
        if cycle:
            refusals.append("Dependencies go in a circle between members: "
                            + " -> ".join(f"{m}: \"{t}\"" for m, t in cycle) + ".")
        return rows, refusals

    def plan_check(self, data):
        """For _orch_call: every problem of a parsed workspace plan, [] when it is fine. Each member's own
        contracts are checked over its own items. A check across members belongs here."""
        items = (data or {}).get("work_items")
        if not isinstance(items, list):
            return []
        rows, problems = self.read_plan(items)
        for m in self.working:
            eng = self.engine_of(self._role(m))
            if eng:
                problems += eng._plan_problems([w for w, r in zip(items, rows) if r["member"] == self._role(m)],
                                               (data or {}).get("contract_notes"))
        return problems + self._cross_problems(items, rows)

    def _cross_problems(self, items, rows):
        """Problems of the workspace's with-users contracts over the whole plan (items across members)."""
        if not self.contracts_list():
            return []
        def t(v):
            return str(v).strip().lower()[:200]
        plan = []
        for i, (w, r) in enumerate(zip(items, rows)):
            if not r.get("member"):
                continue
            name = str(w.get("title", "untitled"))[:200] if isinstance(w, dict) else "untitled"
            plan.append({"key": i, "id": f'Item "{name}"', "member": r["member"], "title": t(name),
                         "files": C._strs(w.get("files") if isinstance(w, dict) else None),
                         "ext": r["ext"], "linked": []})
        for a in plan:                                  # a depends_on_external link joins two plan items, both ways
            for role, ref in a["ext"]:
                for b in plan:
                    if b["member"] == role and b["title"] == t(ref) and b["key"] != a["key"]:
                        if b["key"] not in a["linked"]:
                            a["linked"].append(b["key"])
                        if a["key"] not in b["linked"]:
                            b["linked"].append(a["key"])
        return C.cross_plan_check(self.contracts_list(), self.roles, plan)

    def plan_warn(self, data, made):
        """After a plan is made: the cross-member contract problems go on each made item's notes (as a single
        repository does). made: [(role, item id)]. Returns the problems."""
        items = (data or {}).get("work_items")
        if not isinstance(items, list):
            return []
        rows, _refusals = self.read_plan(items)
        problems = self._cross_problems(items, rows)
        if problems:
            for role, iid in made:
                eng = self.engine_of(role)
                row = eng.store.get("work_items", iid) if eng else None
                if row:
                    eng.store.update("work_items", iid, notes=((row["notes"] or "") + " Contract warning: "
                                                               + " ".join(problems))[:1000])
        return problems

    def contract_docs_after_merge(self, role, item_id, report, touched=None):
        """An item of member role merged: write its report's `## Contract <name>` sections to their docs (see
        contract_doc_writes). Other repositories are not touched. Returns {"written", "skipped"}; never raises."""
        from .records import Records
        done = {"written": [], "skipped": []}
        try:
            groups = {}
            for w in contract_doc_writes(self.contracts_list(), self.roles, report, touched):
                groups.setdefault(w["where"], []).append(w)
            for where, writes in groups.items():
                records = None
                if not where:
                    records = Records(self.folder).ensure()
                else:
                    eng = self.engine_of(where)
                    if eng and eng.records_on():
                        records = eng.records
                if records is None:
                    done["skipped"] += [w["name"] for w in writes]
                    continue
                with records.lock:
                    for w in writes:
                        records._write(w["rel"], w["text"])
                    records.commit(f"Contract docs from {role} #{item_id}: " + ", ".join(w["name"] for w in writes))
                done["written"] += [w["name"] for w in writes]
        except Exception as e:                                       # noqa: BLE001
            done["error"] = str(e)[:300]
        return done

    # ---- dependencies on other members
    def _external(self, dep):
        """(role, engine or None, latest attempt or None) for one {"member", "item"}."""
        eng = self.engine_of(dep.get("member"))
        return dep.get("member"), eng, eng._latest_attempt(dep.get("item")) if eng else None

    def external_wait(self, deps):
        """Why an item with these external dependencies cannot start yet; '' when all are accepted."""
        pending = []
        for d in deps:
            role, eng, last = self._external(d)
            if not eng:
                return f"waits for {role} #{d.get('item')}, but the {role} member is not open in this workspace"
            if not last:
                return f"waits for {role} #{d.get('item')}, which does not exist: remove the dependency"
            if last["status"] == "cancelled":
                return f"waits for {role} #{last['id']}, which was cancelled: remove the dependency or re-queue it"
            if last["status"] not in ACCEPTED:
                pending.append(f"{role} #{last['id']}")
        return ("waits for " + ", ".join(pending) + " to be accepted") if pending else ""

    def external_note(self, dep):
        _, _, last = self._external(dep)
        return (f"{dep.get('member')} #{dep.get('item')}"
                + (f" via retry #{last['id']}" if last and last["id"] != dep.get("item") else "")
                + (f" [{last['status']}]" if last else ""))

    def external_brief(self, deps):
        """For a dependent item's brief: where each dependency's change is, and the files it changed."""
        from . import git_ops
        out = []
        for d in deps:
            role, eng, last = self._external(d)
            if not last:
                continue
            s = eng.store.get("sessions", last["session_id"]) if last["session_id"] else None
            wt = (s or {}).get("worktree")
            here = bool(wt and last["status"] in UNMERGED and os.path.isdir(wt))
            changed = (s or {}).get("touched") or []
            if here and last["start_from"] and not eng.cfg["local_mode"]:   # every attempt's files, not one round's
                mb = git_ops.git(wt, "merge-base", eng.cfg["base_branch"], "HEAD", check=False).stdout.strip()
                changed = git_ops.changed_since(wt, mb) if mb else changed
            where = (f"in its worktree {wt} (if that folder is gone, the change has landed in {eng.repo})"
                     if here else f"in {eng.repo}")
            more = f" and {len(changed) - 60} more" if len(changed) > 60 else ""
            out.append(f"- {role} #{last['id']} {last['title']}: {where}\n  Files it changed: "
                       + (", ".join(changed[:60]) or "(none)") + more)
        if not out:
            return ""
        return ("## Work in other members that this item builds on\nRead it, and run against it where you can. It is "
                "read-only: change nothing there.\n" + "\n".join(out))

    def repoint(self, role, old, new_ids):
        """Items of any member that wait for role's item old (or an attempt that led to it) wait for new_ids."""
        from .engine import SETTLED_ITEM
        target = self.engine_of(role)
        for m in self.working:
            eng = self.engine_of(self._role(m))
            if not eng or not target:
                continue
            for it in eng.store.query("SELECT id, depends_on_external FROM work_items WHERE status NOT IN "
                                      f"({','.join('?' * len(SETTLED_ITEM))})", SETTLED_ITEM):
                deps, moved = [], False
                for d in it["depends_on_external"]:
                    hit = d["member"].lower() == role.lower() and target._root_of(d["item"], old)
                    moved = moved or hit
                    for n in ([{"member": d["member"], "item": i} for i in new_ids] if hit else [d]):
                        if n not in deps:
                            deps.append(n)
                if moved:
                    eng.store.update("work_items", it["id"], depends_on_external=deps)
                    eng.write_brief_file(it["id"])

    # ---- change sets: stored as work_items.change_set in each member
    def change_sets(self):
        """{change set id: [{"member", "id", "status"}]}: the latest attempts, cancelled ones left out."""
        out = {}
        for m in self.working:
            eng = self.engine_of(self._role(m))
            if not eng:
                continue
            for r in eng.store.query("SELECT id, status, change_set FROM work_items WHERE change_set IS NOT NULL "
                                     "AND status NOT IN ('cancelled','retried') AND id NOT IN (SELECT parent_id "
                                     "FROM work_items WHERE parent_id IS NOT NULL) ORDER BY id"):
                out.setdefault(r["change_set"], []).append(
                    {"member": self._role(m), "id": r["id"], "status": r["status"]})
        return out

    def link_change_sets(self, made):
        """Group one plan's items [(role, id)] by external links and with-users contracts, joining the sets the
        linked items are already in, and write each set's id on its items."""
        def row(k):
            eng = self.engine_of(k[0])
            return eng.store.get("work_items", k[1]) if eng else None

        items = [{"key": k, "member": k[0], "files": row(k)["files"]} for k in made]
        links = changesets.contract_links(items, self.contracts_list(), self.roles)
        for k in made:
            for d in row(k)["depends_on_external"]:
                _, _, last = self._external(d)
                if last:
                    links.append((k, (d["member"], last["id"])))
        old = self.change_sets()
        for k in {k for pair in links for k in pair}:
            have = (row(k) or {}).get("change_set")
            links += [(k, (x["member"], x["id"])) for x in old.get(have, []) if (x["member"], x["id"]) != k]
        for keys in changesets.group(links):
            have = sorted({(row(k) or {}).get("change_set") for k in keys} - {None})
            sid = have[0] if have else "cs-" + uuid.uuid4().hex[:8]
            for role, iid in keys:
                self.engine_of(role).store.update("work_items", iid, change_set=sid)

    # ---- the combined view
    def state(self, app):
        members, needs, items = [], [], []
        for m in self.members:
            eng = None if m["reference"] else app.engines.get(_key(m["path"]))
            members.append(dict(m, open=eng is not None, busy=bool(eng and eng.busy())))
            if not eng:
                continue
            for n in eng.needs_you():
                needs.append(dict(n, member=m["path"]))
            for r in eng.store.query("SELECT id, title, status, task_type, files FROM work_items WHERE archived=0 "
                                     "ORDER BY id DESC LIMIT 500"):
                items.append(dict(r, member=m["path"]))
        contracts, warnings = self.contracts_loaded()
        waiting = self.map_item(app)
        needs += self.needs(app)
        return {"map": {"exists": os.path.isfile(self.map_path()), "running": waiting[1] if waiting else None},
                "contracts": {"items": contracts, "warnings": warnings},
                "name": self.name, "folder": self.folder, "trusted": self.trusted, "local_mode": self.local_mode,
                "members": members, "needs_you": needs, "items": items}
