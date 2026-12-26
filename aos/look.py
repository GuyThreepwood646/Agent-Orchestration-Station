"""Look at an image without putting it in the session's context.

A session runs this instead of opening a screenshot itself. The image goes to a cheap vision model in a
separate, one-off call, and only a few lines of text come back:

    python -X utf8 <AOS>/aos/look.py check shot.png --check "HUD visible" --check "no text clipped"
    python -X utf8 <AOS>/aos/look.py ask shot.png "Which screen is this?"
    python -X utf8 <AOS>/aos/look.py diff shot.png baseline.png [--tolerance 0.001]
    python -X utf8 <AOS>/aos/look.py shrink shot.png [--max-edge 960]
    python -X utf8 <AOS>/aos/look.py sheet a.png b.png ... [--frames] [--name phone] [--cols 4] [--width 360]
    python -X utf8 <AOS>/aos/look.py contrast shot.png 120,340 140,352 [TEXT BACKGROUND ...]
    python -X utf8 <AOS>/aos/look.py judge shot.png [--rubric art.txt] [--ref target.png ...]
    python -X utf8 <AOS>/aos/look.py colors <files or folders> [--tokens tokens.json] [--max-rows 40]

check: one PASS / FAIL / UNSURE line per check. Exit 0 when all pass, 1 when any fails or is unsure.
ask:   a short answer to one question. Exit 0.
diff:  compares two images pixel by pixel, with no model at all. Prints the share of changed pixels and the
       boxes around the changed areas, and writes a picture with the changes marked. Exit 0 when the share
       is within the tolerance, 1 when it is not. Under AOS, --out must be inside the folder sheet writes to.
shrink: writes a smaller copy and prints its path, for the rare case the session must open the image.
sheet: tiles pictures, numbered and named, into one image in the evidence folder (no model). --frames is
       for a burst: ordered by the number in each name, which the tile shows, and sampled evenly past the cap.
contrast: the WCAG contrast ratio of each TEXT BACKGROUND pair (no model). Each is a point x,y, a region
       x,y,w,h (its median colour) of the image, or a colour #RRGGBB (then the image may be left out).
judge: scores each row of a rubric 0-10 with the stronger vision model, and ends with a VERDICT line.
       Exit 0 on PASS, 1 on FAIL or UNSURE. A rubric file is lines "- name: what to look for", with
       optional "pass: 7" (average needed) and "floor: 5" (lowest any row may score).
colors: every colour literal in some source files (hex, Color(...), Color32(...), Unity YAML), with the count
       and where each is, as a table. No model, reads only. --tokens marks the colours of a token file and
       names the nearest token for the rest. Capped at --max-rows (default 40) colours.
Exit 2 on any error (missing file, no Pillow, the vision call failed).

The coordinator sets the model, the size limit and the folders in the environment:
AOS_LOOK_MODEL, AOS_LOOK_JUDGE_MODEL (judge only), AOS_EVIDENCE, AOS_LOOK_MAX_EDGE, AOS_LOOK_CMD (a JSON list; {model} is filled in, the prompt goes on
stdin), AOS_SCRATCH (the session's scratch folder) and AOS_LOOK_LOG (one JSON line per vision call).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_MAX_EDGE = 1280
# judge weighs looks, not facts, so it runs on a stronger model than check and ask.
DEFAULT_JUDGE_MODEL = "claude-sonnet-5-5"
# A sheet's limits: more tiles or pixels than this and nothing on it can be made out.
MAX_TILES = 48
MAX_SHEET_EDGE = 4096
# Claude Code started lean: only the Read tool, no MCP servers, skills, settings or saved session, and a
# one-line system prompt. Its full default context is about 47k tokens; this way a call is about 2.5k
# plus the image (measured: $0.0009 against $0.0103 per check on Haiku 5.5).
LOOK_SYSTEM = ("You look at one image file with the Read tool and answer exactly in the format asked, briefly "
               "and only from what is visible.")
DEFAULT_CMD = ["claude", "-p", "--model", "{model}", "--output-format", "json", "--tools", "Read",
               "--allowedTools", "Read", "--strict-mcp-config", "--disable-slash-commands",
               "--no-session-persistence", "--setting-sources", "", "--system-prompt", LOOK_SYSTEM]
CALL_TIMEOUT = 300
# Per-channel difference (0-255) below which a pixel counts as unchanged: absorbs compression noise.
PIXEL_THRESHOLD = 24
GRID = 16          # changed areas are found on a grid of GRID x GRID pixel cells
COLOUR_ROWS = 40   # colours printed by look colors; the rest are counted, not listed
# The colour script the art-director skill ships. look colors reuses its parser, so there is one copy of it.
COLOUR_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "aos-skills", "skills",
                             "art-director", "scripts", "color_inventory.py")


class LookError(Exception):
    pass


def _pil():
    try:
        from PIL import Image, ImageChops, ImageDraw
    except ImportError:
        raise LookError("Pillow is not installed for this Python (pip install Pillow).")
    return Image, ImageChops, ImageDraw


def _work_dir():
    base = os.environ.get("AOS_SCRATCH") or tempfile.gettempdir()
    d = os.path.join(base, "look")
    os.makedirs(d, exist_ok=True)
    return d


def _open(path):
    Image, _, _ = _pil()
    if not os.path.isfile(path):
        raise LookError(f"No image at {path}")
    try:
        img = Image.open(path)
        img.load()
    except Exception as e:
        raise LookError(f"Cannot read {path} as an image: {e}")
    return img


def shrink(path, max_edge=None, tag=""):
    """A copy whose long edge is at most max_edge, as PNG in the scratch folder. Returns its path.
    tag keeps apart copies of files that share a name."""
    Image, _, _ = _pil()
    max_edge = int(max_edge or os.environ.get("AOS_LOOK_MAX_EDGE") or DEFAULT_MAX_EDGE)
    img = _open(path)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    w, h = img.size
    if max(w, h) > max_edge:
        k = max_edge / max(w, h)
        img = img.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
    stem = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(_work_dir(), f"{stem}{tag}-{img.size[0]}x{img.size[1]}.png")
    img.save(out)
    return out


def visual_tokens(w, h):
    """What the image costs a Claude model: one token per 28x28 block."""
    return -(-w // 28) * -(-h // 28)


def _log(rec):
    path = os.environ.get("AOS_LOOK_LOG")
    if not path:
        return
    rec.update(ts=time.time(), sid=os.environ.get("AOS_SESSION_ID"))
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def _call_model(image, prompt, kind="ask", refs=()):
    """Send one image (and any reference images) and a prompt to the vision model in a fresh one-off
    session. Returns its reply."""
    if kind == "judge":
        model = os.environ.get("AOS_LOOK_JUDGE_MODEL") or DEFAULT_JUDGE_MODEL
    else:
        model = os.environ.get("AOS_LOOK_MODEL") or DEFAULT_MODEL
    raw = os.environ.get("AOS_LOOK_CMD")
    try:
        tmpl = json.loads(raw) if raw else DEFAULT_CMD
    except ValueError:
        raise LookError("AOS_LOOK_CMD is not a JSON list")
    cmd = [str(a).replace("{model}", model) for a in tmpl]
    exe = shutil.which(cmd[0])
    if not exe:
        raise LookError(f"'{cmd[0]}' was not found, so no vision model can be called.")
    cmd[0] = exe
    also = "".join(f"\nReference image {i}: {r}" for i, r in enumerate(refs, 1))
    if also:
        also = f"\nRead these reference images too, to compare with:{also}"
    full = (f"Read the image file at {image} and look at it.{also}\nDo not open any other file and do not run "
            f"commands.\n\n{prompt}")
    started = time.time()
    try:
        p = subprocess.run(cmd, input=full, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=CALL_TIMEOUT, cwd=os.path.dirname(image))
    except subprocess.TimeoutExpired:
        raise LookError(f"The vision model did not answer within {CALL_TIMEOUT} seconds.")
    out = p.stdout.strip()
    reply, usage, cost = out, {}, None
    try:
        data = json.loads(out.splitlines()[-1] if out else "{}")
        if isinstance(data, dict):
            reply = str(data.get("result") or "").strip()
            usage = data.get("usage") or {}
            cost = data.get("total_cost_usd")
            if data.get("is_error"):
                raise LookError(f"The vision model failed: {reply[:300]}")
    except ValueError:
        pass
    _log({"model": model, "image": image, "seconds": round(time.time() - started, 1), "exit": p.returncode,
          "kind": kind, "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
          "cache_read": usage.get("cache_read_input_tokens"), "cache_write": usage.get("cache_creation_input_tokens"),
          "cost_usd": cost})
    if p.returncode != 0 or not reply:
        raise LookError(f"The vision call exited with {p.returncode}: {(p.stderr or out)[-400:].strip()}")
    return reply


CHECK_PROMPT = """You are checking a screenshot for someone who cannot see it. Answer each numbered check with
exactly one line in this form, and nothing before them:
<n>. PASS|FAIL|UNSURE - <what you see, at most 20 words>
Say UNSURE when the image does not show enough to decide; never guess. After the checks, add one line
"Other: <any obvious defect the checks did not ask about: clipped or overlapping text, missing images,
placeholder art, error messages; or 'none'>".

Checks:
{checks}"""

ASK_PROMPT = """Answer this question about the image in at most three short sentences, stating only what is
visible. If the image does not show it, say so.

Question: {question}"""


def check(image, checks):
    small = shrink(image)
    numbered = "\n".join(f"{i}. {c}" for i, c in enumerate(checks, 1))
    reply = _call_model(small, CHECK_PROMPT.format(checks=numbered), "check")
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    verdicts = []
    for i in range(1, len(checks) + 1):
        line = next((l for l in lines if l.lstrip("*# ").startswith(f"{i}.")), None)
        word = next((w for w in ("PASS", "FAIL", "UNSURE") if line and w in line.upper()), "UNSURE")
        verdicts.append((word, line or f"{i}. UNSURE - no answer for this check"))
    other = next((l for l in lines if l.lower().lstrip("*# ").startswith("other")), "Other: (not given)")
    return verdicts, other


def ask(image, question):
    return _call_model(shrink(image), ASK_PROMPT.format(question=question))


def _number(path):
    """The last number in a file's name (frame_0012.png is 12), or None."""
    found = re.findall(r"\d+", os.path.splitext(os.path.basename(path))[0])
    return int(found[-1]) if found else None


def _sheet_folder():
    """The only folder under AOS that sheet writes to: the evidence folder, else the scratch folder. None when
    neither is set (look used by hand, outside AOS)."""
    return os.environ.get("AOS_EVIDENCE") or os.environ.get("AOS_SCRATCH")


def _inside(path, folder):
    """True when path is a file inside folder, once .., links and letter case are resolved."""
    base = os.path.normcase(os.path.realpath(folder))
    target = os.path.normcase(os.path.realpath(path))
    try:
        return target != base and os.path.commonpath([base, target]) == base
    except ValueError:                           # on another drive
        return False


def sheet(images, name="sheet", cols=None, width=360, frames=False):
    """Tile pictures into one PNG in the evidence folder. Returns (path, (w, h), tiles used, pictures given)."""
    Image, _, ImageDraw = _pil()
    folder = _sheet_folder()
    if not folder:
        raise LookError("sheet writes only to AOS_EVIDENCE or AOS_SCRATCH, and neither is set.")
    stem = name[:-4] if name.lower().endswith(".png") else name
    if not re.fullmatch(r"[\w .-]+", stem) or stem.strip(". ") == "":
        raise LookError("--name is a plain file name, with no folders.")
    images = list(images)
    given = len(images)
    if frames:
        images.sort(key=lambda p: (_number(p) is None, _number(p) or 0, os.path.basename(p)))
    tiles = [(n if not frames or _number(p) is None else _number(p), p) for n, p in enumerate(images, 1)]
    if given > MAX_TILES:
        if not frames:
            raise LookError(f"{given} pictures, at most {MAX_TILES} on a sheet: make more than one.")
        tiles = [tiles[round(i * (given - 1) / (MAX_TILES - 1))] for i in range(MAX_TILES)]
    sizes = [_open(p).size for _, p in tiles]
    cols = max(1, min(cols or (6 if frames else 4), len(tiles)))
    rows = -(-len(tiles) // cols)
    gap, label = 12, 20
    width = max(16, width)
    tall = max(h / w for w, h in sizes)         # the tallest tile, per pixel of width
    # Narrow the tiles until the whole sheet is within the edge cap.
    width = max(1, int(min(width, (MAX_SHEET_EDGE - gap) / cols - gap,
                           ((MAX_SHEET_EDGE - gap) / rows - gap - label) / tall)))
    cell = max(1, round(tall * width))
    canvas = Image.new("RGB", (cols * (width + gap) + gap, rows * (cell + label + gap) + gap), (30, 30, 30))
    draw = ImageDraw.Draw(canvas)
    for i, (number, path) in enumerate(tiles):
        img = _open(path).convert("RGB")
        img = img.resize((width, max(1, round(img.height * width / img.width))), Image.LANCZOS)
        x, y = gap + (i % cols) * (width + gap), gap + (i // cols) * (cell + label + gap)
        canvas.paste(img, (x, y + label))
        text = f"{number}. {os.path.basename(path)}".encode("latin-1", "replace").decode("latin-1")
        draw.text((x, y + 4), text[:max(4, width // 6)], fill=(230, 230, 230))
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, stem + ".png")
    canvas.save(out)
    return out, canvas.size, len(tiles), given


_POINT = re.compile(r"\d+,\d+(,\d+,\d+)?$")
_HEX = re.compile(r"#[0-9a-fA-F]{6}$")


def _colour(img, spec):
    if _HEX.match(spec):
        return tuple(int(spec[i:i + 2], 16) for i in (1, 3, 5))
    if not _POINT.match(spec):
        raise LookError(f"'{spec}' is not a point x,y, a region x,y,w,h or a colour #RRGGBB.")
    if img is None:
        raise LookError(f"Give the image before the point {spec}.")
    v = [int(n) for n in spec.split(",")]
    x, y, w, h = v if len(v) == 4 else v + [1, 1]
    if w < 1 or h < 1 or x + w > img.width or y + h > img.height:
        raise LookError(f"{spec} is outside the {img.width}x{img.height} image.")
    hist, half = img.crop((x, y, x + w, y + h)).histogram(), (w * h + 1) // 2
    median = []
    for band in range(3):                        # per channel: the value half the pixels are at or under
        seen = 0
        for value in range(256):
            seen += hist[band * 256 + value]
            if seen >= half:
                break
        median.append(value)
    return tuple(median)


def _luminance(rgb):
    r, g, b = (c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(items):
    """One line per TEXT BACKGROUND pair. items may start with the image the points are on."""
    items = list(items)
    img = None
    if items and not _POINT.match(items[0]) and not items[0].startswith("#"):
        img = _open(items.pop(0)).convert("RGB")
    if not items or len(items) % 2:
        raise LookError("Give pairs: TEXT BACKGROUND [TEXT BACKGROUND ...].")
    lines = []
    for a, b in zip(items[::2], items[1::2]):
        ca, cb = _colour(img, a), _colour(img, b)
        hi, lo = sorted((_luminance(ca), _luminance(cb)), reverse=True)
        r = (hi + 0.05) / (lo + 0.05)
        r = int(r * 100) / 100                   # cut, not rounded: 4.497 does not meet 4.5
        lines.append(f"{a} #{'%02X%02X%02X' % ca} on {b} #{'%02X%02X%02X' % cb}: {r:.2f}:1  "
                     f"body text (4.5) {'PASS' if r >= 4.5 else 'FAIL'}, large text and UI (3) "
                     f"{'PASS' if r >= 3 else 'FAIL'}")
    return lines


DEFAULT_RUBRIC = """pass: 7
floor: 5
- palette: the colours belong together and suit one style
- value structure: light and dark still separate what matters in greyscale
- focal point: the eye lands first on the most important thing
- silhouette: key shapes read apart from each other and the background
- readability: text and icons can be read at this size, nothing clipped or overlapping
- finish: no placeholder art, seams, stray artefacts or mismatched styles"""
MAX_ROWS = 12

JUDGE_PROMPT = """You are judging how this image looks, for someone who cannot see it. Score every row of the
rubric from 0 to 10 (5 is weak but usable, 7 is good, 9 is excellent). {refs}Judge only what is visible.
Answer each row with exactly one line in this form, and nothing before them:
<n>. <score> - <evidence, at most 15 words>

Rubric:
{rows}"""


def read_rubric(text):
    """(average needed, floor, [(name, what to look for)]) from a rubric's lines."""
    bars, rows = {"pass": 7.0, "floor": 5.0}, []
    for line in text.splitlines():
        line = line.strip()
        bar = re.match(r"(pass|floor)\s*:\s*(\d+(?:\.\d+)?)\s*(#.*)?$", line, re.I)
        if bar:
            bars[bar.group(1).lower()] = float(bar.group(2))
        elif line.startswith(("- ", "* ")):
            name, _, what = line[2:].partition(":")
            rows.append((name.strip(), what.strip()))
    if not rows or len(rows) > MAX_ROWS:
        raise LookError(f"A rubric has 1 to {MAX_ROWS} rows, each a line '- name: what to look for'.")
    if not (0 <= bars["floor"] <= 10 and 0 <= bars["pass"] <= 10):
        raise LookError("A rubric's pass and floor are from 0 to 10.")
    return bars["pass"], bars["floor"], rows


def judge(image, rubric=DEFAULT_RUBRIC, refs=()):
    """(verdict, [one line per row], summary). A row with no readable score makes the verdict UNSURE."""
    need, floor, rows = read_rubric(rubric)
    small = shrink(image)
    copies = [shrink(r, tag=f"-ref{i}") for i, r in enumerate(refs, 1)]
    numbered = "\n".join(f"{i}. {name}" + (f": {what}" if what else "") for i, (name, what) in enumerate(rows, 1))
    about = "Compare it with the reference images where a row calls for it. " if copies else ""
    reply = _call_model(small, JUDGE_PROMPT.format(refs=about, rows=numbered), "judge", copies)
    lines, scores = [], []
    for i, (name, _) in enumerate(rows, 1):
        found = re.findall(rf"^[\s*#-]*{i}\.\s*\**(\d+(?:\.\d+)?)\**(?:\s*/\s*10)?\s*(?:[-:\u2013\u2014]\s*(.*))?$",
                           reply, re.M)
        score = float(found[0][0]) if len(found) == 1 else None
        if score is None or score > 10:
            lines.append(f"{name}: UNSURE - no readable score")
            continue
        scores.append(score)
        lines.append(f"{name}: {score:g}/10 - {found[0][1].strip()[:160]}")
    bar = f"needs average {need:g}, no row under {floor:g}"
    if len(scores) != len(rows):
        return "UNSURE", lines, f"{len(rows) - len(scores)} of {len(rows)} rows unreadable; {bar}"
    mean = sum(scores) / len(scores)
    verdict = "PASS" if mean >= need and min(scores) >= floor else "FAIL"
    return verdict, lines, f"average {mean:.1f}, lowest {min(scores):g}; {bar}"


def diff(image, baseline, tolerance=0.001, out=None):
    """(changed share, [(x0, y0, x1, y1)...], path of the marked picture or None, note)."""
    Image, ImageChops, ImageDraw = _pil()
    folder = _sheet_folder()
    if out and folder and not _inside(out, folder):
        raise LookError(f"diff --out writes only inside {folder} (the evidence or scratch folder), not {out}.")
    a, b = _open(image).convert("RGB"), _open(baseline).convert("RGB")
    if a.size != b.size:
        return 1.0, [], None, f"sizes differ: {a.size[0]}x{a.size[1]} against baseline {b.size[0]}x{b.size[1]}"
    w, h = a.size
    d = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > PIXEL_THRESHOLD else 0)
    changed = d.histogram()[255]
    share = changed / float(w * h)
    if not changed:
        return 0.0, [], None, "identical within the pixel threshold"
    # Mark grid cells with any change, then join touching cells into boxes.
    cols, rows = -(-w // GRID), -(-h // GRID)
    small = d.resize((cols, rows), Image.BOX)
    px = small.load()
    hot = {(x, y) for y in range(rows) for x in range(cols) if px[x, y] > 0}
    boxes, seen = [], set()
    for cell in sorted(hot, key=lambda c: (c[1], c[0])):
        if cell in seen:
            continue
        stack, x0, y0, x1, y1 = [cell], cell[0], cell[1], cell[0], cell[1]
        seen.add(cell)
        while stack:
            cx, cy = stack.pop()
            x0, y0, x1, y1 = min(x0, cx), min(y0, cy), max(x1, cx), max(y1, cy)
            for nx in (cx - 1, cx, cx + 1):
                for ny in (cy - 1, cy, cy + 1):
                    if (nx, ny) in hot and (nx, ny) not in seen:
                        seen.add((nx, ny))
                        stack.append((nx, ny))
        boxes.append((x0 * GRID, y0 * GRID, min(w, (x1 + 1) * GRID), min(h, (y1 + 1) * GRID)))
    boxes.sort(key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), reverse=True)
    marked = a.copy()
    draw = ImageDraw.Draw(marked)
    for r in boxes:
        draw.rectangle([r[0], r[1], r[2] - 1, r[3] - 1], outline=(255, 0, 255), width=3)
    out = out or os.path.join(_work_dir(), os.path.splitext(os.path.basename(image))[0] + "-diff.png")
    marked.save(out)
    return share, boxes, out, ""


def _colour_script():
    """The colour parser from the art-director skill, loaded from its bundled folder."""
    import importlib.util
    if not os.path.isfile(COLOUR_SCRIPT):
        raise LookError(f"The colour script is missing: {COLOUR_SCRIPT}")
    spec = importlib.util.spec_from_file_location("color_inventory", COLOUR_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _shown(path):
    """The path as the table prints it: relative when it can be, absolute when it is on another drive."""
    try:
        return os.path.relpath(path)
    except ValueError:              # Windows: no relative path between two drives
        return os.path.abspath(path)


def colors(paths, tokens=(), max_rows=COLOUR_ROWS):
    """Markdown lines for every colour literal under paths (files or folders). Reads only; calls no model.
    Returns the lines, one table row per colour up to max_rows, then a total."""
    ci = _colour_script()
    if not paths:
        raise LookError("Give at least one file or folder.")
    for p in paths:
        if not os.path.exists(p):
            raise LookError(f"No file or folder at {p}")
    token_set, token_paths = set(), set()
    for t in tokens:
        if not os.path.isfile(t):
            raise LookError(f"No token file at {t}")
        token_paths.add(os.path.abspath(t))
        token_set.update(k for _, k, _ in ci.scan_text(ci.read(t) or "", True) if k.startswith("#"))
    hits, scanned = {}, 0
    for path in ci.walk(paths, set(ci.DEFAULT_EXT)):
        if os.path.abspath(path) in token_paths:
            continue
        text = ci.read(path)
        if text is None:
            continue
        scanned += 1
        for ln, key, kind in ci.scan_text(text, True):
            hits.setdefault(key, []).append((_shown(path), ln, kind))
    rows = sorted(hits.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    solid = [t for t in token_set if len(t) in (7, 9)]
    lines = [f"{len(rows)} distinct colours, {sum(len(v) for _, v in rows)} occurrences in {scanned} files."]
    if rows:
        lines += ["| colour | count | files | kinds | token | nearest token (dE) | locations |", "|---|---|---|---|---|---|---|"]
    for key, locs in rows[:max_rows]:
        token = ("yes" if key in token_set else "no") if token_set else ""
        near = ""
        if solid and key.startswith("#") and key not in token_set:
            best = min(solid, key=lambda t: ci.dist(key[:7], t[:7]))
            near = f"{best} ({ci.dist(key[:7], best[:7]):.1f})"
        shown = ", ".join(f"{p}:{l}" for p, l, _ in locs[:3])
        if len(locs) > 3:
            shown += f", +{len(locs) - 3} more"
        kinds = ",".join(sorted({k for _, _, k in locs}))
        files = len({p for p, _, _ in locs})
        lines.append(f"| {key} | {len(locs)} | {files} | {kinds} | {token} | {near} | {shown} |")
    if len(rows) > max_rows:
        left = sum(len(v) for _, v in rows[max_rows:])
        lines.append(f"... {len(rows) - max_rows} more colours ({left} occurrences); raise --max-rows to list them.")
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(prog="look", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="PASS/FAIL per check from a cheap vision model")
    c.add_argument("image")
    c.add_argument("--check", action="append", default=[], help="one thing that must be true (repeatable)")
    c.add_argument("--checks-file", help="a text file with one check per line")
    q = sub.add_parser("ask", help="a short answer to one question about the image")
    q.add_argument("image")
    q.add_argument("question")
    df = sub.add_parser("diff", help="pixel comparison against a baseline, no model")
    df.add_argument("image")
    df.add_argument("baseline")
    df.add_argument("--tolerance", type=float, default=0.001,
                    help="share of changed pixels allowed (default 0.001 = 0.1%%; raise it for animated scenes)")
    df.add_argument("--out", help="where to write the marked picture")
    s = sub.add_parser("shrink", help="a smaller copy to open yourself, only when you must")
    s.add_argument("image")
    s.add_argument("--max-edge", type=int)
    sh = sub.add_parser("sheet", help="tile pictures into one, in the evidence folder, no model")
    sh.add_argument("images", nargs="+")
    sh.add_argument("--name", default="sheet", help="the sheet's file name")
    sh.add_argument("--cols", type=int)
    sh.add_argument("--width", type=int, default=360, help="width of each tile")
    sh.add_argument("--frames", action="store_true", help="a burst: order and number by the number in each name")
    co = sub.add_parser("contrast", help="measured contrast ratio, no model")
    co.add_argument("items", nargs="+", metavar="image | x,y | x,y,w,h | #RRGGBB")
    cl = sub.add_parser("colors", help="every colour literal in some files, with where: no model, reads only")
    cl.add_argument("paths", nargs="+", metavar="file_or_folder")
    cl.add_argument("--tokens", action="append", default=[], help="a token file: marks its colours (repeatable)")
    cl.add_argument("--max-rows", type=int, default=COLOUR_ROWS, help="colours to list (default 40)")
    j = sub.add_parser("judge", help="score how an image looks against a rubric")
    j.add_argument("image")
    j.add_argument("--rubric", help="a text file of rows; without it a short general rubric")
    j.add_argument("--ref", nargs="+", action="extend", default=[], help="reference image(s) to compare with")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            checks = list(a.check)
            if a.checks_file:
                checks += [l.strip() for l in open(a.checks_file, encoding="utf-8") if l.strip()]
            if not checks:
                raise LookError("Give at least one --check (or --checks-file).")
            verdicts, other = check(a.image, checks)
            for _, line in verdicts:
                print(line)
            print(other)
            failed = sum(1 for v, _ in verdicts if v != "PASS")
            print(f"{len(checks) - failed} of {len(checks)} passed.")
            return 0 if not failed else 1
        if a.cmd == "ask":
            print(ask(a.image, a.question))
            return 0
        if a.cmd == "diff":
            share, boxes, marked, note = diff(a.image, a.baseline, a.tolerance, a.out)
            if note and not boxes:
                print(("MATCH: " if share == 0 else "DIFFERENT: ") + note)
                return 0 if share == 0 else 1
            ok = share <= a.tolerance
            print(f"{'MATCH' if ok else 'DIFFERENT'}: {share:.2%} of pixels changed (tolerance {a.tolerance:.2%}), "
                  f"{len(boxes)} changed area(s).")
            for r in boxes[:8]:
                print(f"  area x={r[0]}..{r[2]} y={r[1]}..{r[3]} ({r[2] - r[0]}x{r[3] - r[1]} px)")
            if len(boxes) > 8:
                print(f"  ... and {len(boxes) - 8} smaller area(s)")
            print(f"Marked picture: {marked}")
            return 0 if ok else 1
        if a.cmd == "sheet":
            out, (w, h), used, given = sheet(a.images, a.name, a.cols, a.width, a.frames)
            sampled = f", {used} of {given} frames sampled evenly" if used < given else ""
            print(f"Sheet: {out} ({w}x{h}, {used} tiles{sampled})")
            return 0
        if a.cmd == "contrast":
            print("\n".join(contrast(a.items)))
            return 0
        if a.cmd == "judge":
            rubric = DEFAULT_RUBRIC
            if a.rubric:
                try:
                    rubric = open(a.rubric, encoding="utf-8", errors="replace").read()
                except OSError as e:
                    raise LookError(f"Cannot read the rubric: {e}")
            verdict, lines, summary = judge(a.image, rubric, a.ref)
            print("\n".join(lines))
            print(f"VERDICT: {verdict} ({summary})")
            return 0 if verdict == "PASS" else 1
        if a.cmd == "colors":
            if a.max_rows < 1:
                raise LookError("--max-rows is at least 1.")
            print("\n".join(colors(a.paths, a.tokens, a.max_rows)))
            return 0
        if a.cmd == "shrink":
            out = shrink(a.image, a.max_edge)
            Image, _, _ = _pil()
            w, h = Image.open(out).size
            print(f"{out} ({w}x{h}, about {visual_tokens(w, h)} tokens if opened)")
            return 0
    except LookError as e:
        print(f"look: {e}")
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
