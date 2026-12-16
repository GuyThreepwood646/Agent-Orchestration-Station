"""Task loadouts: named snapshots of the routing settings (docs/plan-task-loadouts.md).

A loadout holds only how work is routed: each task type's default tier, tiers and skills, the
orchestrator's and reviewer's provider, model and effort, whether review is on, and which task types plans
use. Everything that goes in or out passes through clean(), so a hand-edited config or pasted JSON can
never set anything else.
"""
import unicodedata

from .config import DEFAULTS, EFFORTS, TIERS

BUILTIN_PREFIX = "AOS: "
MAX_NAME = 40
MAX_ABOUT = 500
ROUTE_KEYS = ("provider", "model", "effort")


def _strings(v):
    return [x for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else None


def _route(v):
    """{provider, model[, effort]} from v, or {} when v names no provider and model."""
    if not isinstance(v, dict):
        return {}
    p, m = v.get("provider"), v.get("model")
    if not (isinstance(p, str) and p and isinstance(m, str) and m):
        return {}
    out = {"provider": p, "model": m}
    if v.get("effort") in EFFORTS:
        out["effort"] = v["effort"]
    return out


def clean(settings):
    """settings reduced to the fields a loadout holds, each of the right type. A field that is missing or
    malformed is left out, and apply leaves what it would have set alone."""
    s = settings if isinstance(settings, dict) else {}
    out = {}
    types = {}
    for name, tt in (s.get("task_types") or {}).items() if isinstance(s.get("task_types"), dict) else []:
        if not isinstance(tt, dict):
            continue
        t = {}
        if tt.get("default_tier") in TIERS:
            t["default_tier"] = tt["default_tier"]
        tiers = tt.get("tiers") if isinstance(tt.get("tiers"), dict) else {}
        tiers = {k: _route(tiers.get(k)) for k in TIERS if _route(tiers.get(k))}
        if tiers:
            t["tiers"] = tiers
        if _strings(tt.get("skills")) is not None:
            t["skills"] = _strings(tt["skills"])
        if t:
            types[name] = t
    if types:
        out["task_types"] = types
    if _route(s.get("orchestrator")):
        out["orchestrator"] = _route(s["orchestrator"])
    rv = s.get("review")
    if isinstance(rv, dict):
        r = _route(rv)
        if isinstance(rv.get("enabled"), bool):
            r = dict(enabled=rv["enabled"], **r)
        if r:
            out["review"] = r
    pt = s.get("plan_types")
    if isinstance(pt, dict):
        p = {k: _strings(pt.get(k)) for k in ("include", "exclude") if _strings(pt.get(k)) is not None}
        if p:
            out["plan_types"] = p
    return out


def capture(data):
    """The routing settings of a config."""
    return clean(data)


def dropped_fields(settings, prefix="settings"):
    """Paths in settings that clean() leaves out, so an import can say what it ignored."""
    def walk(a, b, path):
        if isinstance(a, dict) and isinstance(b, dict):
            out = []
            for k, v in a.items():
                out += walk(v, b[k], f"{path}.{k}") if k in b else [f"{path}.{k}"]
            return out
        return [] if a == b else [path]
    return walk(settings, clean(settings), prefix)


def _builtins():
    """Computed from DEFAULTS each time, never stored."""
    takes_effort = {n for n, p in DEFAULTS["providers"].items() if p.get("effort_args")}

    def make(tier_of, effort):
        s = capture(DEFAULTS)
        for tt in s["task_types"].values():
            tt["default_tier"] = tier_of(tt["default_tier"])
            for r in tt["tiers"].values():
                if effort and r["provider"] in takes_effort:
                    r["effort"] = effort
        return s

    return {
        "AOS: Defaults": ("The shipped routing", make(lambda t: t, None)),
        "AOS: Budget": ("Every task type starts on its cheap tier, at low effort",
                        make(lambda t: "cheap", "low")),
        "AOS: Quality": ("Every task type starts on at least the mid tier, at high effort",
                         make(lambda t: "mid" if t == "cheap" else t, "high")),
    }


def builtin(name):
    """(about, settings) of a built-in loadout, or None."""
    return _builtins().get(name)


def listing(stored):
    """The dashboard's list: the user's loadouts by name, then the built-ins."""
    out = [{"name": n, "about": str(e.get("about") or ""), "saved": str(e.get("saved") or ""), "builtin": False}
           for n, e in sorted(stored.items(), key=lambda kv: kv[0].casefold()) if isinstance(e, dict)]
    return out + [{"name": n, "about": about, "saved": "", "builtin": True}
                  for n, (about, _) in _builtins().items()]


def check_name(name):
    """name trimmed, or ValueError."""
    if not isinstance(name, str):
        raise ValueError("a loadout needs a name")
    name = name.strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise ValueError(f"a loadout name is 1 to {MAX_NAME} characters")
    if any(unicodedata.category(c).startswith("C") for c in name):
        raise ValueError("a loadout name cannot hold control characters")
    if name.casefold().startswith(BUILTIN_PREFIX.casefold()):
        raise ValueError(f"names starting '{BUILTIN_PREFIX}' are kept for built-in loadouts")
    return name


def same_name(stored, name):
    """The stored name equal to name ignoring case, or None."""
    return next((n for n in stored if n.casefold() == name.casefold()), None)


def parse_import(obj, name=None):
    """(name, about, settings, ignored paths) from an exported loadout, or ValueError."""
    if not (isinstance(obj, dict) and obj.get("aos_loadout") == 1 and isinstance(obj.get("settings"), dict)):
        raise ValueError('this is not an exported loadout: it needs "aos_loadout": 1 and "settings"')
    settings = clean(obj["settings"])
    if not settings:
        raise ValueError("this loadout holds no routing settings")
    about = obj.get("about")
    about = about.strip()[:MAX_ABOUT] if isinstance(about, str) else ""
    ignored = [k for k in obj if k not in ("aos_loadout", "name", "about", "settings")]
    return check_name(name or obj.get("name")), about, settings, ignored + dropped_fields(obj["settings"])


def apply(data, settings, installed_skills, providers):
    """(new_data, changes, warnings): data with the loadout's settings put over it. data is not changed;
    the parts of new_data that apply does not touch are shared with it. What cannot be used here is left
    as it is and named in warnings."""
    settings = clean(settings)
    changes, warnings = [], []
    new = dict(data)

    def put(target, key, value, path):
        """Set target[key] (None: remove it), recording a change."""
        before = target.get(key)
        if before == value:
            return
        changes.append({"path": path, "before": before, "after": value})
        if value is None:
            del target[key]
        else:
            target[key] = value

    def put_route(target, route, path):
        if not route:
            return
        if route["provider"] not in providers:
            warnings.append(f"{path}: provider '{route['provider']}' is not configured, so it is left as it is")
            return
        for k in ROUTE_KEYS:
            put(target, k, route.get(k), f"{path}.{k}")

    types = dict(data.get("task_types") or {})
    for name, want in settings.get("task_types", {}).items():
        if name not in types:
            warnings.append(f"task type '{name}' is not in this project, so it is skipped")
            continue
        tt = types[name] = dict(types[name])
        if "default_tier" in want:
            put(tt, "default_tier", want["default_tier"], f"task_types.{name}.default_tier")
        if "tiers" in want:
            tiers = tt["tiers"] = dict(tt.get("tiers") or {})
            for t, route in want["tiers"].items():
                tiers[t] = dict(tiers.get(t) or {})
                put_route(tiers[t], route, f"task_types.{name}.tiers.{t}")
        if "skills" in want:
            missing = [s for s in want["skills"] if s not in installed_skills]
            if missing:
                warnings.append(f"task type '{name}': skills not installed are left out: {', '.join(missing)}")
            put(tt, "skills", [s for s in want["skills"] if s in installed_skills], f"task_types.{name}.skills")
    new["task_types"] = types

    for sect in ("orchestrator", "review"):
        want = settings.get(sect)
        if not want:
            continue
        cur = new[sect] = dict(data.get(sect) or {})
        if "enabled" in want:
            put(cur, "enabled", want["enabled"], f"{sect}.enabled")
        put_route(cur, _route(want), sect)
    if "plan_types" in settings:
        cur = new["plan_types"] = dict(data.get("plan_types") or {})
        for k, v in settings["plan_types"].items():
            put(cur, k, list(v), f"plan_types.{k}")
    return new, changes, warnings
