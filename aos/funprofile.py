"""The criteria a game's fun is judged by: defaults, its genre, its traits and its own design brief, in that order.

A profile is one file in aos/fun_profiles. general holds every value; a genre or a trait holds only what differs, each
with its reason (why) and a source or "judgement" (from). resolve() puts them together, value by value, and notes
where each came from. The design item, the playtest, the estimate and the goal run's gate all use that one result
(goalrun.fun_criteria keeps it fixed). A profile that is missing or broken never stops a run: its values are left out
and the notes say so.
"""
import json
import os
import re

from . import funsheet

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fun_profiles")
_TOP = {"name", "version", "kind", "about", "guide", "traits", "questions", "measures", "playtest"}
_WHY = {"why", "from"}
_WORDS = lambda name: re.compile(rf"^\W*{name}\W*:\s*(.+?)\s*$", re.M | re.I)
_GENRE, _TRAITS, _LENGTH = _WORDS("genre"), _WORDS("traits"), re.compile(r"^\W*session length\W*:\s*(\d+)", re.M | re.I)
_NOT_AIMED = _WORDS("not aimed for")
_MEASURE = re.compile(r"^\W*measure\s+([a-z_]+)\W*:\s*(.+?)\s*$", re.M | re.I)
_QUESTION = re.compile(r"^\W*question\s+([a-z]+)\W*:\s*(.+?)\s*$", re.M | re.I)
_LESS = {m[0]: m[3] for m in funsheet.MEASURES}
OWN_FOLDER = os.path.join("docs", "fun-profiles")      # a project's own profiles, used only once the owner accepted them
UNRESOLVED = "the general profile is used"
# Words in a design brief that point to a genre: only a proposal, which the owner answers.
_HINTS = {"tending": "grow|growing|plants?|harvest|farm|farming|garden|greenhouse|idle|incremental|crops?|tend|sow",
          "action": "shoot|shooter|platformer|jump|dodge|boss|enemies|combat|bullets?|sword",
          "card": "cards?|deck|draw pile|discard|suits?",
          "puzzle": "puzzles?|match-3|solve|logic|riddles?",
          "roguelite": "roguelite|roguelike|runs|permadeath|meta-progression"}
_BARE = {"weight": 1, "floor": 3, "core": False, "aimed": True}      # when AOS's own general profile cannot be used


def _whole(v, low, high):
    return isinstance(v, int) and not isinstance(v, bool) and low <= v <= high


def _in_order(key, vals):
    return (isinstance(vals, list) and len(vals) == 4 and all(isinstance(v, (int, float)) and not isinstance(v, bool)
            for v in vals) and vals == sorted(vals, reverse=_LESS[key]))


_CHECKS = {"weight": lambda k, v: _whole(v, 1, 3), "floor": lambda k, v: _whole(v, 0, 4),
           "core": lambda k, v: isinstance(v, bool), "aimed": lambda k, v: isinstance(v, bool),
           "values": _in_order, "whose": lambda k, v: isinstance(v, str), "used": lambda k, v: isinstance(v, bool),
           "players": lambda k, v: isinstance(v, list) and v and all(isinstance(x, str) for x in v),
           "minutes": lambda k, v: _whole(v, 5, 600), "seeds": lambda k, v: _whole(v, 1, 50)}
_FIELDS = {"questions": ("weight", "floor", "core", "aimed"), "measures": ("values", "whose", "used"),
           "playtest": ("players", "minutes", "seeds")}


def problems(p, name):
    """What is wrong with a profile's content, in words; "" when it can be used."""
    if not isinstance(p, dict) or p.get("name") != name or not _whole(p.get("version"), 1, 10 ** 6) \
            or p.get("kind") not in ("general", "genre", "trait") or (p["kind"] == "general") != (name == "general"):
        return "its name, version or kind is wrong"
    if set(p) - _TOP:
        return "unknown part: " + ", ".join(sorted(set(p) - _TOP))
    if not isinstance(p.get("traits", []), list) or not isinstance(p.get("guide", ""), str):
        return "its traits or guide are wrong"
    for part, rows in ((k, p.get(k, {})) for k in ("questions", "measures")):
        keys = funsheet.KEYS if part == "questions" else tuple(_LESS)
        if not isinstance(rows, dict) or set(rows) - set(keys):
            return f"unknown name in {part}"
        for key, row in rows.items():
            bad = _row_problem(part, key, row, name)
            if bad:
                return bad
        if name == "general" and (set(rows) != set(keys) or any(set(r) != set(_FIELDS[part]) for r in rows.values())):
            return f"{part} must hold every value"
    bad = _row_problem("playtest", "playtest", p["playtest"], name) if "playtest" in p else ""
    return bad or ("playtest must hold every value" if name == "general" and set(p.get("playtest", {})) != set(
        _FIELDS["playtest"]) else "")


def _row_problem(part, key, row, name):
    if not isinstance(row, dict) or set(row) - set(_FIELDS[part]) - _WHY:
        return f"unknown field at {key}"
    for f, v in row.items():
        if f not in _WHY and not _CHECKS[f](key, v):
            return f"{key}: {f} is out of range or in the wrong order"
    if name != "general" and not all(isinstance(row.get(w), str) and row[w].strip() for w in _WHY):
        return f"{key} has no reason or source"
    return ""


def names(kind="genre"):
    """The profiles AOS ships of one kind."""
    found = sorted(f[:-5] for f in os.listdir(FOLDER) if f.endswith(".json")) if os.path.isdir(FOLDER) else []
    return [n for n in found if (load(n)[0] or {}).get("kind") == kind]


def _plain(brief):
    """The brief without the template's advice, which names the same lines."""
    return re.sub(r"<!--.*?-->", "", brief or "", flags=re.S)


def propose(brief):
    """(genre, the words of the brief that point to it), or ("", []) when none has two different ones, or two tie."""
    text = _plain(brief).lower()
    found = sorted(((sorted(set(re.findall(rf"\b(?:{words})\b", text))), g) for g, words in _HINTS.items()),
                   key=lambda x: -len(x[0]))
    return (found[0][1], found[0][0]) if len(found[0][0]) > max(1, len(found[1][0])) else ("", [])


def asked(brief):
    """The genre a design brief names, or ""."""
    m = _GENRE.search(_plain(brief))
    return re.sub(r"[*`]", "", m.group(1)).strip(" .").lower() if m else ""


def load(name, folder=None, own=None):
    """(profile, "") or (None, why it cannot be used). own: the project's folder, for a name AOS has no profile of."""
    if not re.fullmatch(r"[a-z][a-z0-9-]*", name):
        return None, f"there is no profile '{name[:40]}'"
    path = os.path.join(folder or FOLDER, name + ".json")
    if own and not os.path.isfile(path):
        path = os.path.join(own, name + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            p = json.load(f)
    except FileNotFoundError:
        return None, f"there is no profile '{name}'"
    except (OSError, ValueError):
        return None, f"the profile '{name}' cannot be read"
    bad = problems(p, name)
    return (None, f"the profile '{name}' is broken ({bad})") if bad else (p, "")


def _harder(key, field, a, b):
    """The stricter of two traits' values."""
    if field == "values":
        return [(min if _LESS[key] else max)(x, y) for x, y in zip(a, b)]
    if field in ("weight", "floor", "minutes", "seeds"):
        return max(a, b)
    return a or b if isinstance(a, bool) else a


def _because(text):
    """(what a line says, its reason)."""
    said, _, why = re.sub(r"[*`]", "", text).partition(" because ")
    return said.strip(" ,;."), why.strip()


def _own(brief):
    """[(part, key, field, value, reason)] from the design brief's lines, and notes on lines that cannot be used."""
    out, notes = [], []
    for text in _NOT_AIMED.findall(brief):
        said, why = _because(text)
        out += [("questions", k, "aimed", False, why) for k in funsheet.KEYS if re.search(rf"\b{k}\b", said.lower())]
    for key, text in _MEASURE.findall(brief):
        said, why = _because(text)
        vals = [float(v) if "." in v else int(v) for v in re.findall(r"\d+(?:\.\d+)?", said)]
        if key.lower() in _LESS and _in_order(key.lower(), vals):
            out.append(("measures", key.lower(), "values", vals, why))
        else:
            notes.append(f"the brief's line for measure {key[:30]} is not usable")
    for key, text in _QUESTION.findall(brief):
        said, why = _because(text)
        found = re.findall(r"\b(weight|floor)\s+(\d)\b", said, re.I)
        if key.lower() not in funsheet.KEYS or not found or any(not _CHECKS[f.lower()]("", int(v)) for f, v in found):
            notes.append(f"the brief's line for question {key[:30]} is not usable")
            continue
        out += [("questions", key.lower(), f.lower(), int(v), why) for f, v in found]
    for part, key, field, _, why in out:
        if not why:
            notes.append(f"the brief's change to {key} is left out: it gives no reason (\"... because ...\")")
    return [x for x in out if x[4]], notes


def resolve(brief="", folder=None, own=None, chosen=""):
    """The criteria for a design brief (chosen: the genre the owner picked, before the one it names): {"genre", "profiles": {name: version}, "guide", "questions", "measures",
    "playtest", "from": {"question or measure.field": where it came from and why}, "notes"}."""
    brief = _plain(brief)
    base, bad = load("general", folder)
    if bad:                 # an incomplete copy of AOS: judge without measures, every question to level 3, and say so
        return {"genre": "general", "profiles": {}, "guide": "", "from": {},
                "notes": [f"{bad}, which AOS needs: nothing is measured and every question has to reach level 3"],
                "questions": {k: dict(_BARE) for k in funsheet.KEYS},
                "measures": {m[0]: {"values": [0, 0, 0, 0], "whose": "", "used": False} for m in funsheet.MEASURES},
                "playtest": {"players": ["sensible", "slow"], "minutes": 30, "seeds": 3}}
    out = {"genre": "general", "profiles": {"general": base["version"]}, "guide": "", "from": {}, "notes": [],
           **{part: {k: dict(v) for k, v in base[part].items()} for part in ("questions", "measures")},
           "playtest": dict(base["playtest"])}
    traits = [t for m in _TRAITS.findall(brief) for t in re.split(r"[,;]| and ", m.lower())]
    genre = None
    name = chosen or asked(brief)
    if name:
        genre, bad = load(name, folder, own)
        if genre and genre["kind"] != "genre" and name != "general":
            genre, bad = None, f"'{name}' is not a genre"
        if bad:
            out["notes"].append(f"{bad}: {UNRESOLVED}")
    else:
        out["notes"].append("the design brief names no genre: " + UNRESOLVED)
    if genre and genre["name"] != "general":
        out["genre"], out["guide"] = genre["name"], genre.get("guide", "")
        out["profiles"][genre["name"]] = genre["version"]
        _lay(out, genre)
        traits = genre.get("traits", []) + traits
    seen = {}
    for name in dict.fromkeys(t.strip(" .*`") for t in traits):
        trait, bad = load(name, folder, own) if name else (None, "")
        if trait and trait["kind"] != "trait":
            trait, bad = None, f"'{name}' is not a trait"
        if bad:
            out["notes"].append(bad + ": left out")
        if trait:
            out["profiles"][name] = trait["version"]
            _lay(out, trait, seen)
    own, notes = _own(brief)
    out["notes"] += notes
    for part, key, field, v, why in own:
        out[part][key][field] = v
        out["from"][f"{key}.{field}"] = f"the design brief: {why}"
    length = _LENGTH.search(brief)
    if length and _CHECKS["minutes"]("", int(length.group(1))):
        out["playtest"]["minutes"] = int(length.group(1))
        out["from"]["playtest.minutes"] = "the design brief: session length"
    return out


def _lay(out, p, seen=None):
    """Lay a profile's values over out. seen (traits only): what an earlier trait set, where the stricter one stays."""
    rows = [(part, k, row) for part in ("questions", "measures") for k, row in p.get(part, {}).items()]
    rows += [("playtest", "playtest", p["playtest"])] if "playtest" in p else []
    for part, key, row in rows:
        at = out["playtest"] if part == "playtest" else out[part][key]
        for field, v in row.items():
            if field in _WHY:
                continue
            spot = f"{key}.{field}"
            if seen is not None and spot in seen:
                v = _harder(key, field, seen[spot], v)
                if v == seen[spot]:
                    continue
            at[field] = v
            out["from"][spot] = f"{p['name']}: {row['why']} ({row['from']})"
            if seen is not None:
                seen[spot] = v


def judged_as(crit):
    """Which profiles the criteria come from, for every result."""
    names = ", ".join(f"{k} {v}" for k, v in crit["profiles"].items() if k != "general") or "general " + str(
        crit["profiles"].get("general", "profile missing"))
    why = next((n for n in crit["notes"] if n.endswith(UNRESOLVED) or not crit["profiles"]), "")
    return names + (f"; {why}" if why else "")


def values(crit):
    """{spot: value} of everything that decides a level, an estimate or readiness, for comparing two criteria."""
    return {f"{k}.{f}": v for part in ("questions", "measures") for k, row in crit[part].items() for f, v in row.items()}


def differences(old, new):
    """What changes from old to new, in words."""
    a, b = ({**values(c), **{f"playtest.{k}": v for k, v in c["playtest"].items()}} for c in (old, new))
    said = lambda v: ", ".join(map(str, v)) if isinstance(v, list) else {True: "yes", False: "no"}.get(v, str(v)) \
        if isinstance(v, bool) else str(v)
    out = ["profiles: " + " becomes ".join(judged_as(dict(c, notes=[])) for c in (old, new))] if old["profiles"] != new["profiles"] else []
    return out + [f"{k.replace('.', ' ')}: {said(a[k])} becomes {said(b[k])}" for k in a if a[k] != b[k]]


def table(crit):
    """Every value in use with where it came from, as text for the owner."""
    said = lambda v: ", ".join(map(str, v)) if isinstance(v, list) else ("yes" if v else "no") if isinstance(v, bool) else str(v)
    rows = {**values(crit), **{f"playtest.{k}": v for k, v in crit["playtest"].items()}}
    return "\n".join([f"Judged as: {judged_as(crit)}", ""] + [f"- Note: {n}" for n in crit["notes"]]
                     + [f"- {k.replace('.', ' ')}: {said(v)} ({crit['from'].get(k, 'general: a starting judgement of AOS')})"
                        for k, v in rows.items() if v != ""]) + "\n"
