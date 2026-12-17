"""A workspace: several repositories that make one product, held above their engines.

The folder holds workspace.json (members and settings), state.db, records/ and logs/. Each working member
stays an ordinary repository with its own Engine (opened through App); a reference member is context only
and gets no engine. workspace.json is trusted like a repository config (aos/trust.py, kind "workspace"):
a change made outside AOS untrusts it, an untrusted workspace still loads but opens no members and its
`integration` commands are not used."""
import json
import os

from . import trust

FILE = "workspace.json"
KIND = "workspace"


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
        return {"name": self.name, "folder": self.folder, "trusted": self.trusted, "local_mode": self.local_mode,
                "members": members, "needs_you": needs, "items": items}
