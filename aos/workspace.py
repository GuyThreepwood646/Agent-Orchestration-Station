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

from . import contracts as C
from . import survey, trust
from .contracting import stub_text

FILE = "workspace.json"
KIND = "workspace"
CONTRACTS_FILE = "contracts.json"
MAP_FILE = "MAP.md"
LINE_SUFFIX = re.compile(r":\d+(?:-\d+)?$")


def _key(path):
    return os.path.normcase(os.path.abspath(path))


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
        return out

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
