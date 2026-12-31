"""Task loadouts: named snapshots of the routing settings.

A loadout holds only how work is routed: each task type's default tier, tiers and skills, the provider,
model and effort of the orchestrator, reviewer, optimizer and planning stages, whether review is on, and
which task types plans use. Everything that goes in or out passes through clean(), so a hand-edited config
or pasted JSON can never set anything else.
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


def _stage(v):
    """A planning stage's own choice. It may name only some of the keys: the stage's defaults fill the rest."""
    out = {k: v[k] for k in ("provider", "model") if isinstance(v.get(k), str) and v[k]} if isinstance(v, dict) else {}
    if isinstance(v, dict) and v.get("effort") in EFFORTS:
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
        if isinstance(s["orchestrator"].get("consult_model"), str):
            out["orchestrator"]["consult_model"] = s["orchestrator"]["consult_model"]
    rv = s.get("review")
    if isinstance(rv, dict):
        r = _route(rv)
        if isinstance(rv.get("enabled"), bool):
            r = dict(enabled=rv["enabled"], **r)
        if r:
            out["review"] = r
    op = s.get("optimizer")
    if isinstance(op, dict):
        r = _route(op)
        if isinstance(op.get("same_as_orchestrator"), bool):
            r = dict(same_as_orchestrator=op["same_as_orchestrator"], **r)
        if r:
            out["optimizer"] = r
    pl = s.get("planning")
    if isinstance(pl, dict) and isinstance(pl.get("stages"), dict):
        out["planning"] = {"stages": {k: _stage(v) for k, v in pl["stages"].items() if _stage(v)}}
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


def _routes(settings):
    """(path, route) of every model choice in settings, cleaned or not."""
    def sub(v, k):
        v = v.get(k) if isinstance(v, dict) else None
        return v if isinstance(v, dict) else {}
    for name in sub(settings, "task_types"):
        for t, r in sub(sub(sub(settings, "task_types"), name), "tiers").items():
            yield f"task_types.{name}.tiers.{t}", r
    for sect in ("orchestrator", "review", "optimizer"):
        yield sect, sub(settings, sect)
    for name, r in sub(sub(settings, "planning"), "stages").items():
        yield f"planning.stages.{name}", dict({"provider": "claude"}, **r) if isinstance(r, dict) else r


def check(settings, data, offered=None):
    """ValueError when settings name an effort that does not exist, or a model its provider does not offer.
    offered: {provider: {"models": [{"id", "efforts"}], "error"}} as ModelCatalog.get returns it. A model this
    config already uses is accepted. Returns warnings for providers whose list could not be read; a provider that
    is not configured is left to apply(), which skips it."""
    used = {(r.get("provider"), r.get("model")) for _, r in _routes(data) if isinstance(r, dict)}
    wrong, unread = [], {}
    for path, r in _routes(settings):
        if not isinstance(r, dict):
            continue
        name, model, effort = r.get("provider"), r.get("model"), r.get("effort")
        if effort not in (None, "", *EFFORTS):
            wrong.append(f"{path}: there is no effort '{effort}'")
        prov = data["providers"].get(name) if isinstance(name, str) else None
        if not prov or not isinstance(model, str) or not model:
            continue
        got = (offered or {}).get(name) or {}
        listed = {m["id"]: m.get("efforts") for m in got.get("models") or []}
        for m in (prov.get("models") or []) + (DEFAULTS["providers"].get(name, {}).get("models") or []):
            listed.setdefault(m, None)
        live = prov.get("models_cmd", DEFAULTS["providers"].get(name, {}).get("models_cmd"))
        if model in listed:
            if listed[model] and effort in EFFORTS and effort not in listed[model]:
                wrong.append(f"{path}: {model} does not take the effort '{effort}'")
        elif (name, model) in used:
            pass
        elif not listed or (live and (got.get("error") or not got.get("models"))):
            if offered is not None:
                unread[name] = got.get("error") or "it lists none"
        else:
            wrong.append(f"{path}: {name} does not offer the model '{model}'")
    if wrong:
        more = f"; and {len(wrong) - 5} more" if len(wrong) > 5 else ""
        raise ValueError("nothing was changed: " + "; ".join(wrong[:5]) + more)
    return [f"the {n} models could not be checked ({why}): they are used as written" for n, why in unread.items()]


# AOS: Researched. The model and effort chosen for each tier (cheap, mid, top) from benchmarks, prices, user
# reports and AOS's own records, on the date below; docs/configuration.md has the reasons. "sonnet medium" is
# a Claude model and its effort; an Antigravity model's name already carries its level.
RESEARCHED_ON = "2026-12-24"
# Opus and Sonnet are 5.5; the art types (storyboard, audio, asset-3d, vgac) name 5.6.
_CLAUDE = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5",
           "sonnet-5.6": "claude-sonnet-5-6", "opus-5.6": "claude-opus-5-6"}
RESEARCHED = {
    "feature":           ("haiku high", "sonnet medium", "opus high"),
    "bugfix":            ("haiku medium", "sonnet medium", "opus high"),
    "tests":             ("haiku high", "sonnet medium", "opus high"),
    "refactor":          ("sonnet low", "opus low", "opus high"),
    "design":            ("sonnet medium", "opus medium", "opus xhigh"),
    "docs":              ("haiku medium", "sonnet low", "opus low"),
    "trivial":           ("haiku medium", "sonnet low", "opus low"),
    "visual-check":      ("gemini-4-neon-medium", "opus low", "opus high"),
    "feature-review":    ("sonnet medium", "opus low", "opus high"),
    "code-review":       ("haiku medium", "sonnet medium", "opus high"),
    "security-review":   ("sonnet medium", "opus low", "opus high"),
    "research":          ("gemini-helium-high", "gemini-4-neon-high", "opus low"),
    "survey":            ("haiku high", "sonnet medium", "opus low"),
    "creative-writing":  ("gemini-4-neon-high", "opus medium", "opus high"),
    "storyboard":        ("sonnet-5.6 medium", "gemini-4-neon-high", "opus-5.6 high"),
    "audio":             ("sonnet-5.6 medium", "opus-5.6 low", "opus-5.6 high"),
    "art-2d":            ("sonnet-5.6 medium", "opus-5.6 medium", "opus-5.6 high"),
    "asset-3d":          ("sonnet-5.6 medium", "opus-5.6 medium", "opus-5.6 high"),
    "vgac":              ("haiku medium", "sonnet-5.6 medium", "opus-5.6 high"),
    "debugging":         ("sonnet low", "sonnet medium", "opus xhigh"),
    "ui":                ("haiku high", "sonnet medium", "opus high"),
    "e2e":               ("haiku high", "sonnet medium", "opus high"),
    "migration":         ("sonnet medium", "opus low", "opus high"),
    "dependency":        ("haiku medium", "sonnet medium", "opus high"),
    "unity-scene":       ("sonnet medium", "opus medium", "opus high"),
    "unity-editor":      ("sonnet medium", "opus medium", "opus high"),
    "build-config":      ("haiku medium", "sonnet medium", "opus high"),
    "balance":           ("sonnet medium", "opus medium", "opus high"),
    "copy":              ("haiku medium", "sonnet medium", "opus medium"),
    "integration-check": ("sonnet medium", "opus low", "opus high"),
    "playtest":          ("sonnet medium", "opus medium", "opus high"),
    "scene-check":       ("sonnet medium", "opus low", "opus high"),
    "pillar-review":     ("sonnet medium", "opus low", "opus high"),
    "triage":            ("sonnet medium", "opus low", "opus high"),
}
RESEARCHED_STAGES = {"quick": "opus medium", "explore": "sonnet medium", "brief": "sonnet medium",
                     "product": "opus medium", "look": "opus medium", "technical": "opus medium",
                     "epics": "opus medium", "ready": "opus medium", "epic": "opus medium", "change": "opus medium"}


def _pick(text):
    model, _, effort = text.partition(" ")
    if not effort:
        return {"provider": "antigravity", "model": model}
    return {"provider": "claude", "model": _CLAUDE[model], "effort": effort}


def _researched():
    """Models and efforts only: it names no default tier, skills, review switch or plan types, so those stay."""
    return {"task_types": {n: {"tiers": {t: _pick(x) for t, x in zip(TIERS, row)}} for n, row in RESEARCHED.items()},
            "orchestrator": _pick("opus medium"), "review": _pick("sonnet medium"),
            "optimizer": dict(same_as_orchestrator=True, **_pick("opus medium")),
            "planning": {"stages": {n: _pick(x) for n, x in RESEARCHED_STAGES.items()}}}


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
        "AOS: Researched": (f"The model and effort that suited each kind of work best on {RESEARCHED_ON}, from benchmarks, "
                            "prices, user reports and AOS's own records. Changes models and efforts only", _researched()),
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


def before_apply(data, name):
    """(name, settings) to keep the current choices under before loadout name replaces them, or None when one of
    the user's loadouts already holds exactly these."""
    now, stored = capture(data), data.get("loadouts") or {}
    if any(isinstance(e, dict) and clean(e.get("settings")) == now for e in stored.values()):
        return None
    base = "Before " + name.removeprefix(BUILTIN_PREFIX)
    out, n = base[:MAX_NAME].strip(), 1
    while same_name(stored, out):
        n += 1
        out = f"{base[:MAX_NAME - len(str(n)) - 1].strip()} {n}"
    return out, now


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
        return True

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

    for sect in ("orchestrator", "review", "optimizer"):
        want = settings.get(sect)
        if not want:
            continue
        cur = new[sect] = dict(data.get(sect) or {})
        for k in ("enabled", "same_as_orchestrator"):
            if k in want:
                put(cur, k, want[k], f"{sect}.{k}")
        if put_route(cur, _route(want), sect) and "consult_model" in want:
            put(cur, "consult_model", want["consult_model"], f"{sect}.consult_model")
    if "planning" in settings:                      # the whole table: a stage it does not name goes back to its default
        cur = new["planning"] = dict(data.get("planning") or {})
        want, stages = settings["planning"]["stages"], dict(cur.get("stages") or {})
        cur["stages"] = stages
        for k in sorted(set(stages) | set(want)):
            pname = (want.get(k) or {}).get("provider")
            if pname and pname not in providers:
                warnings.append(f"planning.stages.{k}: provider '{pname}' is not configured, so it is left as it is")
            else:
                put(stages, k, want.get(k), f"planning.stages.{k}")
    if "plan_types" in settings:
        cur = new["plan_types"] = dict(data.get("plan_types") or {})
        for k, v in settings["plan_types"].items():
            put(cur, k, list(v), f"plan_types.{k}")
    return new, changes, warnings
