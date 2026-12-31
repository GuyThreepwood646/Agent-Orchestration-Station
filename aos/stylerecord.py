"""The style record, docs/look/style.json: one description of a game's look, checked here, and every other
look file built from it, so none of them drifts. build() writes the art bible, its rubric and docs/look/built.json
(the VGAC style lock, the picture prompt, the modelling settings and the viewer lighting). The Unity palette is
a work item, not built here; sending the style lock to VGAC is not done here either.

A built art bible section carries "<!-- built xxxxxxxx -->", a fingerprint of the text written there. A section
whose text no longer matches it, or has no such line, is someone's own: it is kept, or with take_over=True
replaced after its text is copied into docs/look/art-bible-before-v<N>.md. Standard library only (look.py's
contrast measure aside)."""
import hashlib
import json
import os
import re

from . import look, planform, planstages, projectdocs

RECORD = "docs/look/style.json"
BUILT = "docs/look/built.json"
# The look ids of VGAC's backend/vgac/data/styles.yaml (tests/test_stylerecord.py compares them).
VGAC_LOOKS = ("painted", "cel", "retro64", "lowpoly_flat", "realistic_pbr", "clay")
MAKERS = ("vgac", "blender")
SECTIONS = ("Palette", "Shapes", "Lighting", "Camera", "Scale", "UI tokens", "References")    # the template's
REQUIRED = ("version", "feel", "avoid", "camera", "vgac_look", "style_words", "palette", "shapes",
            "lighting", "modelling")
OPTIONAL = ("name", "contrast_pairs", "makers", "refs", "approved", "scale", "ui")
CONTRAST_MIN = 3.0                       # look.py's bar for large text and UI
RULE_MAX, RULES_MAX = 200, 30            # VGAC's limits on a style_lock's rules
OPEN = "<!-- open -->"
# VGAC's asset category ids (backend/vgac/data/categories/*.yaml) a shape rule reaches, by the words in the
# shape's name. A name with none of these words gets no VGAC rule: scope "all" would give a crate the player's shape.
_CREATURES = ("quadruped", "winged", "serpent", "multileg")
_PROPS = ("prop_rigid", "prop_articulated")
SHAPE_SCOPES = ((("player", "character", "hero", "npc", "villager", "person", "people"), ("humanoid",)),
                (("creature", "animal", "pet", "monster", "enemy", "enemies", "danger"), _CREATURES),
                (("prop", "reward", "item", "pickup", "object"), _PROPS),
                (("building", "house", "scenery", "environment"), ("environment",)),
                (("plant", "tree", "foliage"), ("foliage",)),
                (("vehicle", "boat", "car"), ("vehicle",)))

_HEX = re.compile(r"#[0-9a-fA-F]{6}")
_MARK = re.compile(r"<!-- built ([0-9a-f]{8}) -->")
_TOP = re.compile(r"<!-- built from docs/look/style\.json v\d+ -->")
_RUBRIC_MARK = re.compile(r"# built from docs/look/style\.json v\d+ ([0-9a-f]{8})")
_KEPT_AT = "Hand-written text replaced by the wizard is kept in "
_COMMENT = re.compile(r"<!--.*?-->", re.S)


class StyleError(Exception):
    """A record that cannot be read or built from; the message names every problem."""


def load(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            record = json.load(f)
    except (OSError, ValueError) as e:
        raise StyleError(f"Cannot read the style record {path}: {e}")
    if not isinstance(record, dict):
        raise StyleError(f"The style record {path} is not a JSON object.")
    return record


# ---------------------------------------------------------------- the check
def _line(v):
    """A one-line piece of text that cannot break a built file."""
    return isinstance(v, str) and bool(v.strip()) and "\n" not in v and "\r" not in v and "<!--" not in v


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _words(text):
    return re.findall(r"[a-z0-9]+", str(text).lower())


def _coloured(record, name):
    """The palette hexes whose job has the word(s) name."""
    want = f" {' '.join(_words(name))} "
    return [c["hex"] for c in record.get("palette") or []
            if isinstance(c, dict) and want.strip() and want in f" {' '.join(_words(c.get('job', '')))} "
            and _HEX.fullmatch(str(c.get("hex")))]


def check(record, final=True):
    """(problems, warnings), each a list of plain sentences. A draft (final=False) may leave fields out; what
    it has is checked all the same."""
    bad, warn = [], []
    if not isinstance(record, dict):
        return ["The style record is not a JSON object."], warn
    if final:
        bad += [f"'{k}' is missing." for k in REQUIRED if k not in record]
    warn += [f"'{k}' is not a field of the style record." for k in record if k not in REQUIRED + OPTIONAL]

    def has(key, kind, what):
        if key not in record:
            return False
        if not isinstance(record[key], kind) or not record[key]:
            bad.append(f"'{key}' must be {what}.")
            return False
        return True

    def lines(value, where):
        if not _line(value):
            bad.append(f"{where} must be one line of text.")

    if "version" in record and not (type(record["version"]) is int and record["version"] >= 1):
        bad.append("'version' must be a whole number from 1.")
    if "name" in record:
        lines(record["name"], "'name'")
    for key in ("feel", "avoid"):
        if has(key, list, "a list of words or phrases"):
            for i, v in enumerate(record[key], 1):
                lines(v, f"'{key}' entry {i}")
    if "vgac_look" in record and record["vgac_look"] not in VGAC_LOOKS:
        bad.append(f"'vgac_look' is '{record['vgac_look']}'; VGAC's looks are {', '.join(VGAC_LOOKS)}.")
    if "style_words" in record:
        lines(record["style_words"], "'style_words'")
    if has("palette", list, "a list of colours, each with 'hex' and 'job'"):
        jobs = []
        for i, c in enumerate(record["palette"], 1):
            if not isinstance(c, dict):
                bad.append(f"Palette colour {i} must have 'hex' and 'job'.")
                continue
            if not _HEX.fullmatch(str(c.get("hex"))):
                bad.append(f"Palette colour {i}: '{c.get('hex')}' is not a colour #RRGGBB.")
            if not _line(c.get("job")):
                bad.append(f"Palette colour {i} ({c.get('hex')}) has no job.")
            else:
                jobs.append(c["job"].strip().lower())
            if "name" in c:
                lines(c["name"], f"Palette colour {i} 'name'")
            elif final:
                warn.append(f"Palette colour {i} ({c.get('hex')}) has no name, so picture prompts leave it out.")
        bad += [f"Two palette colours have the job '{j}'." for j in sorted({j for j in jobs if jobs.count(j) > 1})]
        if not 5 <= len(record["palette"]) <= 8:
            warn.append(f"The palette has {len(record['palette'])} colours; 5 to 8 work best.")
    if "contrast_pairs" in record:
        pairs = record["contrast_pairs"]
        if not isinstance(pairs, list) or not all(isinstance(p, list) and len(p) == 2 and all(map(_line, p))
                                                  for p in pairs):
            bad.append("'contrast_pairs' must be a list of pairs of two names.")
        elif isinstance(record.get("palette"), list):
            for a, b in pairs:
                found = {name: _coloured(record, name) for name in (a, b)}
                bad += [f"No palette colour has the job '{n}', named in 'contrast_pairs'."
                        for n, hexes in found.items() if not hexes]
                for x in found[a]:
                    for y in found[b]:
                        ratio = float(re.search(r": (\d+\.\d+):1 ", look.contrast([x, y])[0]).group(1))
                        if ratio < CONTRAST_MIN:
                            warn.append(f"{a} ({x}) and {b} ({y}) are too close in brightness: {ratio:.2f}:1, "
                                        f"under {CONTRAST_MIN:g}:1.")
    for key, what in (("shapes", "names and their shapes"), ("scale", "things and their sizes"),
                      ("ui", "UI tokens and their values")):
        if has(key, dict, what):
            for name, v in record[key].items():
                if not _line(name) or ":" in name:
                    bad.append(f"'{key}' name '{name}' must be one line with no ':'.")
                lines(v, f"'{key}' for '{name}'")
    if has("camera", dict, "an object with at least 'kind'"):
        camera = record["camera"]
        lines(camera.get("kind"), "'camera.kind'")
        for key in ("distance_m", "pitch_deg", "player_screen_share"):
            if key in camera and not _number(camera[key]):
                bad.append(f"'camera.{key}' must be a number.")
        if _number(camera.get("player_screen_share")) and not 0 < camera["player_screen_share"] <= 1:
            bad.append("'camera.player_screen_share' is a share of the screen, above 0 and at most 1.")
    if has("lighting", dict, "an object with 'key', 'fill' and 'shadows'"):
        light = record["lighting"]
        for key in ("key", "fill", "shadows"):
            lines(light.get(key), f"'lighting.{key}'")
        for key in ("key_hex", "fill_hex", "ambient_hex"):
            if key in light and not _HEX.fullmatch(str(light[key])):
                bad.append(f"'lighting.{key}': '{light[key]}' is not a colour #RRGGBB.")
        for key in ("key_elevation_deg", "key_intensity"):
            if key in light and not _number(light[key]):
                bad.append(f"'lighting.{key}' must be a number.")
    if has("modelling", dict, "an object of modelling settings"):
        m = record["modelling"]
        if m.get("edges") not in ("soft", "hard"):
            bad.append("'modelling.edges' must be soft or hard.")
        if m.get("shading") not in ("smooth", "flat"):
            bad.append("'modelling.shading' must be smooth or flat.")
        r = m.get("edge_radius")
        if not (isinstance(r, list) and len(r) == 2 and all(map(_number, r)) and 0 <= r[0] <= r[1]):
            bad.append("'modelling.edge_radius' must be [smallest, largest] in metres.")
        if not (_number(m.get("texel_m")) and m["texel_m"] > 0):
            bad.append("'modelling.texel_m' must be a number above 0.")
        tris = m.get("max_tris")
        if not (isinstance(tris, dict) and tris and all(type(n) is int and n > 0 for n in tris.values())):
            bad.append("'modelling.max_tris' must give a triangle limit per kind, such as {\"prop\": 3000}.")
    if "makers" in record:
        if not (isinstance(record["makers"], list) and all(v in MAKERS for v in record["makers"])):
            bad.append(f"'makers' must be a list from {', '.join(MAKERS)}.")
    if "refs" in record:
        if not isinstance(record["refs"], list):
            bad.append("'refs' must be a list.")
        else:
            for i, ref in enumerate(record["refs"], 1):
                file = ref.get("file") if isinstance(ref, dict) else None
                if file is None and isinstance(ref, dict) and _line(ref.get("name")):     # a named game or film
                    file = "named"
                if not _line(file) or file.startswith(("/", "\\")) or ":" in file or ".." in re.split(r"[\\/]", file):
                    bad.append(f"Reference {i} needs 'file', a path inside docs/look.")
                    continue
                for key in ("take", "ignore"):
                    if key in ref:
                        lines(ref[key], f"Reference {i} '{key}'")
    if "approved" in record:
        if not isinstance(record["approved"], dict):
            bad.append("'approved' must be an object.")
        else:
            for key, v in record["approved"].items():
                lines(v, f"'approved.{key}'")
    if not bad:
        rules = _rules(record)
        if len(rules) > RULES_MAX:
            bad.append(f"The shapes make {len(rules)} VGAC rules; VGAC takes {RULES_MAX}.")
        bad += [f"'{r['add'][:60]}...' is over VGAC's {RULE_MAX} characters for a rule."
                for r in rules if len(r["add"]) > RULE_MAX]
    return bad, warn


# ---------------------------------------------------------------- the targets
def _pairs(record):
    return [f"{a} and {b}" for a, b in record.get("contrast_pairs") or []]


def _sections(record):
    """{heading: body} for the sections this record has something to say in."""
    camera, light = record["camera"], record["lighting"]
    out = {}
    out["Palette"] = [f"- {c['hex']}: {c['job']}" for c in record["palette"]]
    if _pairs(record):
        out["Palette"] += ["", f"Must differ in brightness, not only in hue: {'; '.join(_pairs(record))}."]
    out["Shapes"] = [f"Style: {record['style_words']}", ""] + [f"- {k}: {v}" for k, v in record["shapes"].items()]
    out["Lighting"] = [f"- Key: {light['key']}", f"- Fill: {light['fill']}", f"- Shadows: {light['shadows']}"]
    out["Camera"] = [f"- Kind: {camera['kind']}"]
    if "distance_m" in camera:
        out["Camera"].append(f"- Distance: {camera['distance_m']:g} m")
    if "pitch_deg" in camera:
        out["Camera"].append(f"- Pitch: {camera['pitch_deg']:g} degrees")
    if "player_screen_share" in camera:
        out["Camera"].append(f"- Player height: {camera['player_screen_share'] * 100:g} percent of screen height")
    for heading, key in (("Scale", "scale"), ("UI tokens", "ui")):
        if record.get(key):
            out[heading] = [f"- {k}: {v}" for k, v in record[key].items()]
    refs = [f"Feel: {', '.join(record['feel'])}."]
    for ref in record.get("refs") or []:
        notes = "; ".join(f"{k} {ref[k]}" for k in ("take", "ignore") if ref.get(k))
        what = f"[{ref['file']}](look/{ref['file']})" if ref.get("file") else ref["name"]
        refs.append(f"- {what}" + (f": {notes}" if notes else ""))
    approved = record.get("approved") or {}
    for label, key in (("Approved direction", "direction"), ("Approved test set", "test_set")):
        if approved.get(key):
            refs.append(f"- {label}: [{approved[key]}](look/{approved[key]})")
    out["References"] = refs + ["", "Avoid:"] + [f"- {a}" for a in record["avoid"]]
    return {k: "\n".join(v) for k, v in out.items()}


def _print(body):
    return hashlib.sha256(body.strip().encode("utf-8")).hexdigest()[:8]


def _split(text):
    """(text before the first section, [[heading line, body]]). A section starts at a '#' or '##' heading."""
    lines = text.split("\n")
    starts = [start for level, _name, start, _end in projectdocs.headings(text) if level <= 2]
    if starts and lines[starts[0]].startswith("# "):
        starts = starts[1:]                       # the title belongs to what comes before the first section
    ends = starts[1:] + [len(lines)]
    head = "\n".join(lines[:starts[0]] if starts else lines)
    return head.strip(), [[lines[s], "\n".join(lines[s + 1:e]).strip("\n")] for s, e in zip(starts, ends)]


def _art_bible(record, existing, take_over):
    """(text, kept, replaced): kept names the hand-written standard sections left alone, replaced is the
    [(heading line, text)] taken over, for the backup."""
    lines = (existing or "").replace("\r\n", "\n").split("\n")
    links = [ln for ln in lines if ln.startswith(_KEPT_AT)]
    head, sections = _split("\n".join(ln for ln in lines if not ln.startswith(_KEPT_AT) and not _TOP.fullmatch(ln)))
    new, kept, replaced, done = _sections(record), [], [], set()
    standard = {projectdocs._key(n): n for n in SECTIONS}
    for section in sections:
        heading, body = section
        name = standard.get(projectdocs._key(heading.lstrip("#"))) if heading.startswith("## ") else None
        if not name or name in done:
            continue
        done.add(name)
        first, _, rest = body.lstrip("\n").partition("\n")
        mark = _MARK.fullmatch(first.strip())
        ours = bool(mark) and mark.group(1) == _print(rest)
        if name not in new or not (ours or not _COMMENT.sub("", body).strip() or take_over):
            if name in new:
                kept.append(name)
            continue
        if not ours and _COMMENT.sub("", body).strip():
            replaced.append((heading, body))
        section[1] = f"<!-- built {_print(new[name])} -->\n{new[name]}"
    for name in SECTIONS:
        if name not in done:
            body = f"<!-- built {_print(new[name])} -->\n{new[name]}" if name in new else OPEN
            sections.append([f"## {name}", body])
    if not head:
        head = f"# {record['name']}: art bible" if record.get("name") else "# Art bible"
    parts = [f"<!-- built from {RECORD} v{record['version']} -->\n{head}"]
    parts += [f"{h}\n{b}".rstrip() for h, b in sections]
    return "\n\n".join(parts + links) + "\n", kept, replaced


def art_bible(record, existing="", take_over=False):
    """The art bible's text, from the record and the art bible there is. build() also backs up what a
    take-over replaces."""
    return _art_bible(record, existing, take_over)[0]


def rubric(record):
    """The critic's rubric for the art bible, in look.py's form."""
    shapes = [(f"shape of {k}", v) for k, v in record["shapes"].items()]
    pairs = [(f"{a} against {b}", "the two differ clearly in brightness, not only in colour")
             for a, b in record.get("contrast_pairs") or []]
    if 2 + len(shapes) + len(pairs) > look.MAX_ROWS:
        shapes = [("shapes", "; ".join(f"{k} is {v}" for k, v in record["shapes"].items()))]
    if 2 + len(shapes) + len(pairs) > look.MAX_ROWS:
        pairs = [("contrast", f"these differ clearly in brightness: {'; '.join(_pairs(record))}")]
    rows = [("feel", f"the picture reads as {', '.join(record['feel'])}"),
            ("avoid", f"shows none of: {'; '.join(record['avoid'])}")] + shapes + pairs
    body = "\n".join(["pass: 7", "floor: 5"] + [f"- {n}: {what}" for n, what in rows])
    return f"# built from {RECORD} v{record['version']} {_print(body)}\n{body}\n"


def shape_scopes(name):
    """The VGAC category ids a shape of this name is about."""
    said = {w for word in _words(name) for w in (word, word[:-1] if word.endswith("s") else word)}
    return [c for names, cats in SHAPE_SCOPES if said & set(names) for c in cats]


def _rules(record):
    """One rule per shape and category. What to avoid is the lock's negative, which VGAC applies to every asset."""
    return list({(c, f"{k} shapes: {v}"): {"scope": c, "add": f"{k} shapes: {v}", "avoid": ""}
                 for k, v in record.get("shapes", {}).items() for c in shape_scopes(k)}.values())


def vgac_lock(record):
    """The style_lock for a VGAC project. preset is the nearest VGAC look: vgac.py and VGAC read it for the
    asset's look, and an asset of that look is painted with the game's own words and palette."""
    return {"preset": record["vgac_look"], "prompt_block": record["style_words"],
            "palette": [c["hex"] for c in record["palette"]], "negative": ", ".join(record["avoid"]),
            "rules": _rules(record)}


def picture_prompt(record):
    """What goes in front of every picture request, and what to avoid."""
    words = record["style_words"].rstrip(". ")
    # Names only: a picture model cannot read hex and may draw it as lettering.
    colours = ", ".join(f"{c['name']} for {c['job']}" for c in record["palette"] if c.get("name"))
    said = f" Colours: {colours}." if colours else ""
    return {"prefix": f"{words}. Mood: {', '.join(record['feel'])}.{said}",
            "avoid": ", ".join(record["avoid"])}


def modelling(record):
    m = record["modelling"]
    out = {k: m[k] for k in ("edges", "edge_radius", "shading", "texel_m", "max_tris")}
    out["soften"] = m["edges"] == "soft" and record["vgac_look"] not in ("lowpoly_flat", "retro64")
    return out


# A lighting word's colour; of the words in the text, the one listed first here wins (the narrower ones lead).
# An explicit *_hex overrides it.
_LIGHT = {"teal": "#8FD0CC", "moon": "#9DB4E8", "warm": "#FFD8A8", "cool": "#B4CCFF"}


def viewer_lighting(record):
    """The 3D viewer's "Game light" preset."""
    light = record["lighting"]

    def colour(key):
        said = next((w for w in _LIGHT if w in _words(light[key])), None)
        return light.get(f"{key}_hex") or _LIGHT.get(said, "#FFFFFF")

    words = _words(light["key"])
    high = any(w in words for w in ("high", "noon", "overhead"))
    elevation = light.get("key_elevation_deg", 20 if "low" in words else 65 if high else 40)
    return {"key": {"color": colour("key"), "intensity": light.get("key_intensity", 2.0),
                    "elevation_deg": elevation, "azimuth_deg": 45},
            "fill": {"color": colour("fill"), "intensity": 0.6},
            "ambient": {"color": light.get("ambient_hex") or colour("fill"), "intensity": 0.4},
            "shadows": light["shadows"]}


# ---------------------------------------------------------------- writing
def _read(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read()
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeError) as e:
        raise StyleError(f"Cannot read {path}, so nothing was written: {e}")


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def build(repo, record, take_over=False, art_bible_path=planstages.ART_BIBLE):
    """Write every file target under repo. {"written": [paths], "problems": [what needs a person],
    "warnings": [...]}. Building the same record again changes no byte."""
    bad, warnings = check(record)
    if bad:
        raise StyleError("The style record cannot be built from:\n" + "\n".join(f"- {p}" for p in bad))
    stem = os.path.splitext(art_bible_path)[0]
    rubric_path, backup_path = f"{stem}-rubric.txt", f"docs/look/art-bible-before-v{record['version']}.md"
    at = lambda rel: os.path.join(repo, rel)  # noqa: E731
    problems = []

    old_rubric = _read(at(rubric_path))
    first, _, rest = old_rubric.partition("\n")
    mark = _RUBRIC_MARK.fullmatch(first.strip())
    own_rubric = bool(old_rubric.strip()) and not (mark and mark.group(1) == _print(rest))
    text, kept, replaced = _art_bible(record, _read(at(art_bible_path)), take_over)
    if own_rubric and take_over:
        replaced.append((f"## {os.path.basename(rubric_path)}", old_rubric.rstrip("\n")))
    problems += [f"The '{n}' section of {art_bible_path} is hand-written, so it was not rebuilt from the record."
                 for n in kept]
    if replaced:
        backup = _read(at(backup_path)) or f"# Hand-written text replaced at style version {record['version']}\n"
        for heading, body in replaced:
            block = f"\n{heading}\n{body}\n"
            if block not in backup:
                backup += block
        _write(at(backup_path), backup)              # before anything is overwritten
        link = os.path.relpath(backup_path, os.path.dirname(art_bible_path) or ".").replace("\\", "/")
        line = f"{_KEPT_AT}[{os.path.basename(backup_path)}]({link})."
        if line not in text.split("\n"):
            text += f"\n{line}\n"
    limit = planform.LIMITS[planstages.ART_BIBLE][1]
    if len(text) > limit:
        problems.append(f"{art_bible_path} has {len(text)} characters; the limit is {limit}.")

    _write(at(art_bible_path), text)
    written = [art_bible_path]
    if own_rubric and not take_over:
        problems.append(f"{rubric_path} is hand-written, so it was not rebuilt from the record.")
    else:
        _write(at(rubric_path), rubric(record))
        written.append(rubric_path)
    built = {"version": record["version"], "vgac_style_lock": vgac_lock(record),
             "picture_prompt": picture_prompt(record), "modelling": modelling(record),
             "viewer_lighting": viewer_lighting(record)}
    _write(at(BUILT), json.dumps(built, indent=2) + "\n")
    written.append(BUILT)
    if replaced:
        written.append(backup_path)
    return {"written": written, "problems": problems, "warnings": warnings}
