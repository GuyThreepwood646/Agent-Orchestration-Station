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
    python -X utf8 <AOS>/aos/look.py geom <mesh.glb|obj|fbx> --type character|hands|item|prop|building|vehicle|plant [--item tool.glb] [--held RE]
    python -X utf8 <AOS>/aos/look.py views <mesh> --type character|hands|item [--ref ref.png] [--prev best.png]
    python -X utf8 <AOS>/aos/look.py critic [pictures] [--views DIR] --type T --ref ref.png [--prev best.png] [--mesh F]
    python -X utf8 <AOS>/aos/look.py crop shot.png x,y,w,h --name hands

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
judge --rubric also takes a built-in name (general, character, hands, item), and --rubric-text the rows inline, so a
       session that may not write files can still judge. character and hands need --ref.
geom:  the geometry gate (aos/geom.py), no model: scale, triangle and island budget, primitive assembly, skeleton and
       finger bones, sockets, head units, and for a held pairing the palm gap, penetration and wrap. Exit 1 on a
       hard failure, with the reasons and the fix for each.
views: the standard review set of a mesh, rendered by headless Blender (aos/blender_review.py): six neutral views on
       grey, hand and face crops at full resolution, a black silhouette, a sheet and a panel beside the reference
       and the previous best. Exit 0.
critic: the critic protocol: the geometry gate first when --mesh is given (a hard failure stops there), then a
       blind "what is this" look, then defects and a counted checklist from a fresh call (the code decides pass or
       fail from the answers), then pairwise comparison with the reference and the previous best in both orders.
       Ends with CRITIC: pass|repair|regenerate|replace_with_library. Exit 0 only on pass.
crop:  a region of a picture at full resolution into the evidence folder (never shrunk).
Exit 2 on any error (missing file, no Pillow, the vision call failed).

The coordinator sets the model, the size limit and the folders in the environment:
AOS_LOOK_MODEL, AOS_LOOK_JUDGE_MODEL (judge and critic; --model overrides it per call), AOS_BLENDER (views, and geom
for FBX), AOS_EVIDENCE, AOS_LOOK_MAX_EDGE, AOS_LOOK_CMD (a JSON list; {model} is filled in, the prompt goes on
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


def _log(rec, env):
    path = env.get("AOS_LOOK_LOG")
    if not path:
        return
    rec.update(ts=time.time(), sid=os.environ.get("AOS_SESSION_ID"))
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def _call_model(image, prompt, kind="ask", refs=(), intro=None, model=None, env=None):
    """Send one image (and any reference images) and a prompt to the vision model in a fresh one-off
    session. Returns its reply. intro: the lines that name the images, in place of the usual ones (the critic
    names each image itself). model: this call's model, in place of the configured one. env: AOS_LOOK_*
    values for a caller inside AOS, which has no session environment."""
    env = {**os.environ, **(env or {})}
    if model:
        pass
    elif kind in ("judge", "critic"):
        model = env.get("AOS_LOOK_JUDGE_MODEL") or DEFAULT_JUDGE_MODEL
    else:
        model = env.get("AOS_LOOK_MODEL") or DEFAULT_MODEL
    raw = env.get("AOS_LOOK_CMD")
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
    head = intro if intro is not None else f"Read the image file at {image} and look at it.{also}"
    full = f"{head}\nDo not open any other file and do not run commands.\n\n{prompt}"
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
          "cost_usd": cost}, env)
    if p.returncode != 0 or not reply:
        raise LookError(f"The vision call exited with {p.returncode}: {(p.stderr or out)[-400:].strip()}")
    return reply


CHECK_PROMPT = """You are checking a screenshot for someone who cannot see it. Each check is a claim to test, not a
fact: many are false. For each, first look for what would make it false, then decide. Answer each numbered check
with exactly one line in this form, and nothing before them:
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


def sheet(images, name="sheet", cols=None, width=360, frames=False, folder=None):
    """Tile pictures into one PNG in the evidence folder (folder: there instead, for AOS's own calls). Returns (path, (w, h), tiles used, pictures given)."""
    Image, _, ImageDraw = _pil()
    folder = folder or _sheet_folder()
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


def judge(image, rubric=DEFAULT_RUBRIC, refs=(), model=None):
    """(verdict, [one line per row], summary). A row with no readable score makes the verdict UNSURE."""
    need, floor, rows = read_rubric(rubric)
    small = shrink(image)
    copies = [shrink(r, tag=f"-ref{i}") for i, r in enumerate(refs, 1)]
    numbered = "\n".join(f"{i}. {name}" + (f": {what}" if what else "") for i, (name, what) in enumerate(rows, 1))
    about = "Compare it with the reference images where a row calls for it. " if copies else ""
    reply = _call_model(small, JUDGE_PROMPT.format(refs=about, rows=numbered), "judge", copies, model=model)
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


# ------------------------------------------------------------------------------------------ built-in rubrics
# For `judge --rubric <name>`: a reviewer that may not write files can still judge against a fixed rubric.
RUBRICS = {
    "general": DEFAULT_RUBRIC,
    "character": """pass: 7
floor: 6
- anatomy: limbs, hands and head have joints, tapers and volumes of a body, not tubes and balls of even width
- proportion: head, torso and limbs keep the proportions of the reference and the style sheet
- continuity: the body reads as one surface; no visible seams or gaps at neck, shoulders, wrists or hips
- hands: each hand shows a palm, a thumb and separate fingers with knuckle bends
- silhouette: the black silhouette alone reads as the intended figure from the front and the side
- finish: materials, edges and detail match the reference's level; no placeholder look""",
    "hands": """pass: 7
floor: 6
- palm: a palm broader than the wrist, with the fingers starting from its edge
- fingers: separate fingers of the counted number, each with knuckle bends and a taper to the tip
- thumb: the thumb starts low on the side of the palm and opposes the fingers
- grip: fingers curl round a held handle and meet it, with no gap and no handle through the hand
- wrist: the hand joins a wrist or sleeve with no gap or seam
- finish: skin or glove material and detail match the reference; no tube or balloon look""",
    "item": """pass: 7
floor: 5
- identity: a stranger would name the object correctly from the picture alone
- proportion: handle thickness and length suit a hand of the game's scale
- contact: where it is held, the hand meets it, with no gap and no part through the hand
- silhouette: the outline reads at play distance
- finish: material and detail match the reference and the art bible""",
    "prop": """pass: 7
floor: 5
- identity: a stranger would name the object from the picture alone
- parts: each part (lid, handle, rim, leaves, panel) is attached where it should be, with no loose piece in the air
- silhouette: the outline reads at play distance and matches the reference
- surfaces: faces point outward; no part looks hollow, dark or turned inside out
- finish: material, wear and detail match the reference and the art bible""",
    "building": """pass: 7
floor: 6
- structure: walls, roof and floor read as one building; the roof sits on the walls with no gap
- ground: the walls meet the ground or a base; nothing hangs in the air
- proportion: storeys, doors and windows keep the proportions of the reference and the style sheet
- detail: windows, doors and trim are placed on the walls, not floating or sunk in
- finish: material and wear match the reference; no placeholder box look""",
    "vehicle": """pass: 7
floor: 6
- identity: a stranger would name the vehicle from the picture alone
- wheels: if it has wheels, every wheel touches the ground and sits in its arch; none is loose or missing
- proportion: body, cab and wheels keep the proportions of the reference and the style sheet
- silhouette: the outline reads at play distance, with the front and back told apart
- finish: paint, glass and trim match the reference; no seam between body and wheels""",
    "plant": """pass: 7
floor: 5
- identity: a stranger would name the plant from the picture alone
- attachment: leaves and petals sit on a stem or branch; none hangs in the air
- form: the trunk or stem tapers and branches; it is not a stack of identical parts
- silhouette: the outline reads at play distance and matches the reference
- finish: colour and leaf detail match the reference; no flat card or tube look""",
}
REF_REQUIRED = ("character", "hands")
KINDS = ("character", "hands", "item", "prop", "building", "vehicle", "plant")  # = geom.THRESHOLDS (a test checks)


def rubric_text(name_or_path=None, inline=None):
    """A rubric's text from --rubric-text, a built-in name, or a file."""
    if inline:
        return inline.replace("\\n", "\n")
    if not name_or_path:
        return DEFAULT_RUBRIC
    if name_or_path in RUBRICS:
        return RUBRICS[name_or_path]
    try:
        return open(name_or_path, encoding="utf-8", errors="replace").read()
    except OSError as e:
        raise LookError(f"Cannot read the rubric (built-in names: {', '.join(RUBRICS)}): {e}")


# ------------------------------------------------------------------------------------------ the critic
# Questions of fact, phrased so the answer is not suggested; the code, not the model, decides pass or fail from
# the answer. kind: count (a number), choice (one of the options), yesno. fail: when the answer fails the check,
# and the decision the failure calls for.
CHECKLISTS = {
    "character": [
        {"id": "fingers_left", "q": "How many separate fingers, thumb included, can you count on the figure's left hand? "
                                    "A number, or 'not visible'.", "kind": "count", "expect": "fingers",
         "decision": "regenerate", "region": "left hand"},
        {"id": "fingers_right", "q": "How many separate fingers, thumb included, can you count on the figure's right "
                                     "hand? A number, or 'not visible'.", "kind": "count", "expect": "fingers",
         "decision": "regenerate", "region": "right hand"},
        {"id": "head_units", "q": "How many head heights fit into the figure's full standing height? A number to one "
                                  "decimal.", "kind": "count", "expect": "head_units", "decision": "repair",
         "region": "whole body"},
        {"id": "joints", "q": "Elbows and knees: are they shaped (a bend, a narrowing or a bulge at the joint), or are "
                              "the limbs tubes of even width? Answer: shaped / even tubes / not visible.",
         "kind": "choice", "good": ("shaped",), "decision": "regenerate", "region": "limbs"},
        {"id": "primitive_parts", "q": "How many body parts look like simple geometric shapes (spheres, eggs, capsules, "
                                       "cylinders) joined at their ends without blending? A number.",
         "kind": "count", "max": 2, "decision": "regenerate", "region": "whole body"},
        {"id": "seams", "q": "How many visible gaps or seams are there where parts should join (neck, shoulders, "
                             "wrists, hips)? A number.", "kind": "count", "max": 0, "decision": "repair",
         "region": "joins"},
        {"id": "silhouette", "q": "From the black silhouette alone (or the outline if there is none), what does the "
                                  "shape read as? Answer: a person / a toy or balloon figure / an abstract shape / "
                                  "cannot tell.", "kind": "choice", "good": ("a person", "person"),
         "decision": "regenerate", "region": "silhouette"},
    ],
    "hands": [
        {"id": "fingers_left", "q": "How many separate fingers, thumb included, can you count on the left hand? A "
                                    "number, or 'not visible'.", "kind": "count", "expect": "fingers",
         "decision": "regenerate", "region": "left hand"},
        {"id": "fingers_right", "q": "How many separate fingers, thumb included, can you count on the right hand? A "
                                     "number, or 'not visible'.", "kind": "count", "expect": "fingers",
         "decision": "regenerate", "region": "right hand"},
        {"id": "knuckles", "q": "How many bends or segments does a typical finger show from base to tip? A number "
                                "(1 means a straight tube).", "kind": "count", "min": 2, "decision": "regenerate",
         "region": "fingers"},
        {"id": "palm", "q": "Is there a palm broader than the wrist, with the fingers starting from its edge? "
                            "Answer: yes / no / not visible.", "kind": "yesno", "good": ("yes",),
         "decision": "regenerate", "region": "palm"},
        {"id": "thumb", "q": "Where does the thumb start: from the side of the palm below the fingers, or in a row "
                             "with the fingers? Answer: side / in a row / not visible.", "kind": "choice",
         "good": ("side",), "decision": "regenerate", "region": "thumb"},
        {"id": "primitive_parts", "q": "How many parts of the hands look like simple geometric shapes (spheres, eggs, "
                                       "capsules, tubes) joined at their ends without blending? A number.",
         "kind": "count", "max": 1, "decision": "regenerate", "region": "hands"},
        {"id": "wrist", "q": "Where the hand meets the wrist or sleeve, is there a visible gap or seam? Answer: yes / "
                             "no / not visible.", "kind": "yesno", "good": ("no",), "decision": "repair",
         "region": "wrist"},
    ],
    "item": [
        {"id": "silhouette", "q": "From the outline alone, could a stranger name this object? Answer: yes / no.",
         "kind": "yesno", "good": ("yes",), "decision": "regenerate", "region": "silhouette"},
    ],
    "prop": [
        {"id": "silhouette", "q": "From the outline alone, could a stranger name this object? Answer: yes / no.",
         "kind": "yesno", "good": ("yes",), "decision": "regenerate", "region": "silhouette"},
        {"id": "loose_parts", "q": "Is any part floating in the air, apart from the rest of the object? Answer: yes / "
                                   "no / not visible.", "kind": "yesno", "good": ("no",), "decision": "repair",
         "region": "parts"},
        {"id": "inside_out", "q": "Do any surfaces look dark, hollow or turned inside out, as if seen from inside? "
                                  "Answer: yes / no / not visible.", "kind": "yesno", "good": ("no",),
         "decision": "repair", "region": "surfaces"},
    ],
    "building": [
        {"id": "roof_joined", "q": "Is the roof joined to the walls with no gap or space between them? Answer: yes / no "
                                   "/ not visible.", "kind": "yesno", "good": ("yes",), "decision": "repair",
         "region": "roof"},
        {"id": "ground", "q": "Do the walls meet the ground or a base, with nothing hanging in the air? Answer: yes / "
                              "no / not visible.", "kind": "yesno", "good": ("yes",), "decision": "repair",
         "region": "base"},
        {"id": "storeys", "q": "How many storeys (floors) can you count on the front? A number, or 'not visible'.",
         "kind": "count", "min": 1, "decision": "repair", "region": "walls"},
        {"id": "silhouette", "q": "From the outline alone, could a stranger name this as a building? Answer: yes / no.",
         "kind": "yesno", "good": ("yes",), "decision": "regenerate", "region": "silhouette"},
    ],
    "vehicle": [
        {"id": "wheels_touch", "q": "If it has wheels, does every wheel touch the ground? Answer: yes / no / no wheels / "
                                    "not visible.", "kind": "yesno", "good": ("yes", "no wheels"), "decision": "repair",
         "region": "wheels"},
        {"id": "wheel_count", "q": "How many wheels can you count? A number (0 if it has none, for a boat or a sled), or "
                                   "'not visible'.", "kind": "count", "min": 0, "decision": "repair", "region": "wheels"},
        {"id": "silhouette", "q": "From the outline alone, could a stranger name this vehicle? Answer: yes / no.",
         "kind": "yesno", "good": ("yes",), "decision": "regenerate", "region": "silhouette"},
    ],
    "plant": [
        {"id": "attached", "q": "Are the leaves or petals all attached to a stem or branch, with none hanging in the "
                              "air? Answer: yes / no / not visible.", "kind": "yesno", "good": ("yes",),
         "decision": "repair", "region": "leaves"},
        {"id": "stem", "q": "Is the trunk or stem one continuous, tapering shape, or a row of parts joined at their "
                            "ends? Answer: continuous / parts / not visible.", "kind": "choice",
         "good": ("continuous",), "decision": "regenerate", "region": "stem"},
        {"id": "silhouette", "q": "From the outline alone, could a stranger name this plant? Answer: yes / no.",
         "kind": "yesno", "good": ("yes",), "decision": "regenerate", "region": "silhouette"},
    ],
}
# Asked whenever the picture shows a hand holding something (--held).
GRIP_CHECKLIST = [
    {"id": "wrap", "q": "Do the fingers curl round the handle so that part of the handle is hidden behind them? "
                        "Answer: yes / no / not visible.", "kind": "yesno", "good": ("yes",), "decision": "repair",
     "region": "grip"},
    {"id": "gap", "q": "Is there empty space between the palm or fingers and the handle? Answer: yes / no / "
                       "not visible.", "kind": "yesno", "good": ("no",), "decision": "repair", "region": "grip"},
    {"id": "penetration", "q": "Does the handle pass into or through the fingers or palm? Answer: yes / no / not "
                               "visible.", "kind": "yesno", "good": ("no",), "decision": "repair", "region": "grip"},
]

BLIND_PROMPT = """Say what this is, as if to someone who cannot see it. Answer with exactly these two lines:
OBJECT: <what it is, in a few words>
BUILT FROM: <the shapes it seems made of, or 'one continuous form'>"""

CRITIC_PROMPT = """You are a strict art critic reviewing a 3D game asset for someone who cannot see it. The maker
did not write this review and will not see your reasoning; do not give it the benefit of the doubt.
What it should be: {expect}
A first look by someone told nothing said: {blind}

First, list every defect you can see, worst first: anatomy, proportion, how parts join, contact with held items,
silhouette, finish. Then answer each numbered question with what you see, not with what the asset is meant to
be. Then judge whether it is what it should be.

Images:
{images}

Questions:
{questions}

Reply with ONLY a JSON object, no prose and no code fence:
{{"defects": [{{"region": "...", "severity": "critical|major|minor", "evidence_view": "<image name>",
"description": "what is wrong, as seen", "suggested_fix": "what to change"}}],
"answers": {{"<question id>": "<answer>"}},
"identified": "yes|no",
"decision": "pass|repair|regenerate|replace_with_library"}}
decision: pass only with no critical or major defect; repair for local fixes; regenerate when the build method
itself shows (primitives, tubes, balloons); replace_with_library when a ready base asset would serve better."""

PAIR_PROMPT = """Two images of a game asset ({kind}) are named above as A and B. Which shows the better-made asset:
anatomy and proportion, how the parts join, how it holds anything it holds, finish? Ignore the background and the
camera. Answer with exactly one line:
BETTER: A | B | same"""

DECISIONS = ("pass", "repair", "regenerate", "replace_with_library")


def _stronger(a, b):
    return a if DECISIONS.index(a) >= DECISIONS.index(b) else b


def _count(ans):
    m = re.search(r"-?\d+(?:\.\d+)?", str(ans or ""))
    return float(m.group(0)) if m else None


def evaluate_checklist(items, answers, fingers=5, head_units=0.0, head_tol=1.0):
    """[(item, answer, expected, result)] where result is pass, fail or unsure. The code decides, from the answer."""
    out = []
    for it in items:
        ans = str(answers.get(it["id"], "")).strip()
        low = ans.lower()
        if not ans or "not visible" in low or "cannot" in low or "unsure" in low:
            out.append((it, ans or "(no answer)", _expected(it, fingers, head_units, head_tol), "unsure"))
            continue
        if it["kind"] == "count":
            n = _count(ans)
            if n is None:
                res = "unsure"
            elif it.get("expect") == "fingers":
                res = "pass" if n == fingers else "fail"
            elif it.get("expect") == "head_units":
                res = "pass" if not head_units or abs(n - head_units) <= head_tol else "fail"
            elif "max" in it:
                res = "pass" if n <= it["max"] else "fail"
            elif "min" in it:
                res = "pass" if n >= it["min"] else "fail"
            else:
                res = "pass"
        else:
            first = re.split(r"[\s,.;:!()-]+", low)[0]
            good = it.get("good", ())
            res = "pass" if any(low == g or first == g or (" " in g and low.startswith(g)) for g in good) else "fail"
        out.append((it, ans, _expected(it, fingers, head_units, head_tol), res))
    return out


def _expected(it, fingers, head_units, head_tol):
    if it.get("expect") == "fingers":
        return str(fingers)
    if it.get("expect") == "head_units":
        return f"{head_units:g} +/- {head_tol:g}" if head_units else "(any: no target set)"
    if "max" in it:
        return f"at most {it['max']}"
    if "min" in it:
        return f"at least {it['min']}"
    return " / ".join(it.get("good", ()))


def _pair(a, b, kind, model):
    """One pairwise call: 'A', 'B' or 'same'."""
    intro = (f"Read image A at {a} and image B at {b} with the Read tool and look at both.")
    reply = _call_model(a, PAIR_PROMPT.format(kind=kind), "critic", intro=intro, model=model)
    m = re.search(r"BETTER:\s*\**\s*(A|B|same)\b", reply, re.I)
    return m.group(1).upper() if m and m.group(1).lower() != "same" else "same"


def compare(current, other, kind, model=None):
    """Pairwise in both orders: 'better', 'worse' or 'similar' (the two orders disagree, or both say the same)."""
    first = _pair(current, other, kind, model)          # current is A
    second = _pair(other, current, kind, model)         # current is B
    if first == "A" and second == "B":
        return "better"
    if first == "B" and second == "A":
        return "worse"
    return "similar"


def critic(images, asset_type, refs=(), prev=None, expect="", crops=(), silhouette=None, held=False,
           fingers=5, head_units=0.0, head_tol=1.0, geometry=None, model=None, textured=()):
    """The critic protocol: geometry first (a hard failure ends it), a blind look, defects and a counted checklist
    from a fresh call, then pairwise comparison with the reference and the previous best in both orders. Returns
    the structured result; the code, not the model, has the last word on the decision."""
    result = {"decision": "pass", "defects": [], "checklist": [], "compared_to_reference": None,
              "compared_to_previous": None, "blind": None, "geometry": None, "type": asset_type}
    if geometry is not None:
        result["geometry"] = {"failed": geometry["failed"], "decision": geometry["decision"]}
        if geometry["failed"]:
            result["decision"] = geometry["decision"]
            result["defects"] = [{"region": c["name"], "severity": "critical", "evidence_view": "geometry gate",
                                  "description": c["detail"], "suggested_fix": c["fix"]}
                                 for c in geometry["checks"] if c["status"] == "FAIL"]
            result["skipped_vision"] = True
            return result
    if asset_type in REF_REQUIRED and not refs:
        raise LookError(f"A {asset_type} is judged against a reference: give --ref (the art bible's picture or a "
                        "library asset of the target quality).")
    if not images:
        raise LookError("Give at least one picture of the asset.")
    main = [shrink(p, tag=f"-v{i}") for i, p in enumerate(images)]
    full = [_full_copy(p, f"-c{i}") for i, p in enumerate(crops)]     # crops go at full resolution
    sil = shrink(silhouette, tag="-sil") if silhouette else None
    ref_copies = [shrink(r, tag=f"-ref{i}") for i, r in enumerate(refs, 1)]
    tex_copies = [shrink(t, tag=f"-tex{i}") for i, t in enumerate(textured, 1)]
    blind = _call_model(main[0], BLIND_PROMPT, "critic", model=model)
    result["blind"] = " ".join(l.strip() for l in blind.splitlines() if l.strip())[:300]
    named = []
    for i, p in enumerate(main, 1):
        named.append((f"view{i}", p))
    for i, p in enumerate(full, 1):
        named.append((f"crop{i}", p))
    if sil:
        named.append(("silhouette", sil))
    for i, p in enumerate(ref_copies, 1):
        named.append((f"reference{i}", p))
    for i, p in enumerate(tex_copies, 1):
        named.append((f"texture{i}", p))
    items = list(CHECKLISTS.get(asset_type, [])) + (GRIP_CHECKLIST if held else [])
    questions = "\n".join(f"{it['id']}: {it['q']}" for it in items)
    images_text = "\n".join(f"- {n}: {p}" + (" (the target to compare with)" if n.startswith("reference") else "")
                            + (" (the same asset with its textures on: judge texture faults here, such as stretched,"
                               " seamed or smeared textures; judge the shape from the view pictures)"
                               if n.startswith("texture") else "")
                            for n, p in named)
    intro = "Read each of these image files with the Read tool and look at them:\n" + images_text
    reply = _call_model(named[0][1], CRITIC_PROMPT.format(expect=expect or f"a game-ready {asset_type}",
                                                          blind=result["blind"], images=images_text,
                                                          questions=questions), "critic", intro=intro, model=model)
    data = _json_reply(reply)
    defects = [d for d in data.get("defects") or [] if isinstance(d, dict)]
    for d in defects:
        d["severity"] = str(d.get("severity") or "major").lower()
        for k in ("region", "evidence_view", "description", "suggested_fix"):
            d[k] = str(d.get(k) or "")
    rows = evaluate_checklist(items, data.get("answers") or {}, fingers, head_units, head_tol)
    result["checklist"] = [{"id": it["id"], "question": it["q"], "answer": ans, "expected": exp, "result": res}
                           for it, ans, exp, res in rows]
    decision = str(data.get("decision") or "repair").lower()
    decision = decision if decision in DECISIONS else "repair"
    for it, ans, exp, res in rows:
        if res == "fail":
            decision = _stronger(_stronger(decision, "repair"), it["decision"])
            defects.append({"region": it["region"], "severity": "critical" if it["decision"] != "repair" else "major",
                            "evidence_view": "checklist", "description": f"{it['id']}: answered {ans!r}, expected {exp}",
                            "suggested_fix": _fix_for(it["id"])})
    if str(data.get("identified") or "").lower().startswith("n"):
        decision = _stronger(decision, "regenerate")
        defects.append({"region": "whole", "severity": "critical", "evidence_view": "view1",
                        "description": f"not recognised as what it should be; seen as: {result['blind']}",
                        "suggested_fix": "regenerate it so it reads as what it should be"})
    if refs:
        result["compared_to_reference"] = compare(main[0], ref_copies[0], asset_type, model)
        if result["compared_to_reference"] == "worse":
            defects.append({"region": "whole", "severity": "minor", "evidence_view": "reference1",
                            "description": "worse made than the reference in both orders",
                            "suggested_fix": "close the gap to the reference first where the defects above say"})
    if prev:
        result["compared_to_previous"] = compare(main[0], shrink(prev, tag="-prev"), asset_type, model)
        if result["compared_to_previous"] == "worse":
            decision = _stronger(decision, "repair")
            defects.append({"region": "whole", "severity": "major", "evidence_view": "previous",
                            "description": "worse than the previous best in both orders",
                            "suggested_fix": "keep the previous best; change method rather than repeat this one"})
    if decision == "pass" and any(d["severity"] in ("critical", "major") for d in defects):
        decision = "repair"
    order = {"critical": 0, "major": 1, "minor": 2}
    result["defects"] = sorted(defects, key=lambda d: order.get(d["severity"], 3))
    result["decision"] = decision
    return result


CHECK_FIXES = {
    "fingers_left": "model or generate the hand with the right finger count; a code-built hand cannot be counted on",
    "fingers_right": "model or generate the hand with the right finger count; a code-built hand cannot be counted on",
    "head_units": "rescale the head against the body to the style sheet's head units",
    "joints": "regenerate with modelled joints (elbows, knees) instead of even tubes",
    "primitive_parts": "regenerate as one continuous sculpted or generated mesh, or take a library base mesh",
    "seams": "join the parts into one surface (remesh) or hide joins under clothing by design",
    "silhouette": "regenerate: the outline must read as the figure at play distance",
    "knuckles": "fingers need knuckle bends: use a rigged hand mesh posed by bones, not tubes",
    "palm": "give the hand a real palm (a library hand mesh is the quickest)",
    "thumb": "move the thumb root to the side of the palm, below the fingers",
    "wrist": "close the gap at the wrist: one mesh, or a cuff that overlaps",
    "wrap": "pose the fingers round the handle (curl until they meet it)",
    "gap": "move the grip socket onto the palm, or close the fingers on the handle",
    "penetration": "open the grip pose or move the handle out of the palm",
}


def _fix_for(cid):
    return CHECK_FIXES.get(cid, "")


def _json_reply(text):
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except ValueError:
        pass
    start, end = t.find("{"), t.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(t[start:end + 1])
        except ValueError:
            pass
    raise LookError(f"The critic's reply was not JSON: {t[:200]}")


def _full_copy(path, tag=""):
    """A copy at full resolution (crops must not be shrunk), as PNG in the scratch folder."""
    img = _open(path)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    stem = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(_work_dir(), f"{stem}{tag}-full-{img.size[0]}x{img.size[1]}.png")
    img.save(out)
    return out


def format_critic(r):
    lines = []
    if r.get("geometry") and r["geometry"]["failed"]:
        lines.append(f"Geometry gate failed ({', '.join(r['geometry']['failed'])}): no vision call was made.")
    if r.get("blind"):
        lines.append(f"Blind look: {r['blind']}")
    for i, d in enumerate(r["defects"], 1):
        lines.append(f"DEFECT {i} [{d['severity']}] {d['region']} ({d['evidence_view']}): {d['description']}"
                     + (f" -> fix: {d['suggested_fix']}" if d.get("suggested_fix") else ""))
    for c in r["checklist"]:
        lines.append(f"CHECK {c['id']}: {c['result'].upper()} - answered {c['answer']!r}, expected {c['expected']}")
    if r.get("compared_to_reference"):
        lines.append(f"Against the reference (both orders): {r['compared_to_reference']}")
    if r.get("compared_to_previous"):
        lines.append(f"Against the previous best (both orders): {r['compared_to_previous']}")
    fails = sum(1 for c in r["checklist"] if c["result"] == "fail")
    lines.append(f"CRITIC: {r['decision']} ({len(r['defects'])} defects, {fails} checklist failures)")
    return lines


def crop(image, box, name):
    """A region of a picture at full resolution, saved in the evidence folder (for hand and face crops of an
    engine capture). box: x,y,w,h in pixels."""
    folder = _sheet_folder() or _work_dir()
    if not re.fullmatch(r"[\w .-]+", name):
        raise LookError("--name is a plain file name, with no folders.")
    v = [int(n) for n in box.split(",")] if _POINT.match(box) and box.count(",") == 3 else None
    if not v:
        raise LookError("The box is x,y,w,h in pixels.")
    img = _open(image)
    x, y, w, h = v
    if w < 1 or h < 1 or x < 0 or y < 0 or x + w > img.width or y + h > img.height:
        raise LookError(f"{box} is outside the {img.width}x{img.height} image.")
    out = os.path.join(folder, (name[:-4] if name.lower().endswith(".png") else name) + ".png")
    os.makedirs(folder, exist_ok=True)
    img.crop((x, y, x + w, y + h)).save(out)
    return out


# ------------------------------------------------------------------------------------------ the review sheet
VIEW_NAMES = ("front", "back", "left", "right", "front_three_quarter", "back_three_quarter")


def views(mesh, asset_type="character", out=None, refs=(), prev=None, game_shot=None, size=1024, crop_size=1024):
    """The standard review set of a mesh file, rendered by headless Blender: six neutral views on grey, full-size
    crops of the hands and face, a black silhouette, then a sheet of the views and a side-by-side panel with the
    reference and the previous best. Returns the manifest (paths)."""
    geom = _geom()
    folder = out or os.path.join(_sheet_folder() or _work_dir(), os.path.splitext(os.path.basename(mesh))[0] + "-review")
    base = _sheet_folder()
    if out and base and not _inside(os.path.join(out, "x"), base):
        raise LookError(f"views --out writes only inside {base} (the evidence or scratch folder).")
    os.makedirs(folder, exist_ok=True)
    try:
        geom.run_blender(["render", os.path.abspath(mesh), os.path.abspath(folder), "--type", asset_type,
                          "--size", str(size), "--crop-size", str(crop_size)])
    except geom.GeomError as e:
        raise LookError(str(e))
    path = os.path.join(folder, "manifest.json")
    try:
        man = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise LookError(f"Blender wrote no manifest: {e}")
    return finish_review_set(man, folder, refs, prev, game_shot)


def finish_review_set(man, folder, refs=(), prev=None, game_shot=None):
    """Add the sheet and the panel to a review set's manifest (also for engine captures given as files)."""
    Image, _, ImageDraw = _pil()
    shots = [man["views"][k] for k in VIEW_NAMES if man.get("views", {}).get(k)]
    if shots:
        man["sheet"] = _tile(shots + ([man["silhouette"]] if man.get("silhouette") else []),
                             os.path.join(folder, "sheet.png"), cols=4)
    current = (man.get("views") or {}).get("front_three_quarter") or (shots[0] if shots else None)
    panel = [p for p in ([refs[0]] if refs else []) + ([current] if current else []) + ([prev] if prev else [])
             + ([game_shot] if game_shot else []) if p]
    if len(panel) > 1:
        man["panel"] = _tile(panel, os.path.join(folder, "panel.png"), cols=len(panel),
                             labels=(["reference"] if refs else []) + ["current"] + (["previous best"] if prev else [])
                             + (["in game"] if game_shot else []))
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, indent=2)
    return man


def _tile(paths, out, cols=4, width=512, labels=None):
    Image, _, ImageDraw = _pil()
    imgs = [_open(p).convert("RGB") for p in paths]
    cell_h = max(round(i.height * width / i.width) for i in imgs)
    rows = -(-len(imgs) // cols)
    canvas = Image.new("RGB", (cols * width, rows * (cell_h + 20)), (128, 128, 128))
    draw = ImageDraw.Draw(canvas)
    for n, img in enumerate(imgs):
        img = img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)
        x, y = (n % cols) * width, (n // cols) * (cell_h + 20)
        canvas.paste(img, (x, y + 20))
        text = labels[n] if labels and n < len(labels) else os.path.splitext(os.path.basename(paths[n]))[0]
        draw.text((x + 4, y + 4), text[:60], fill=(255, 255, 255))
    canvas.save(out)
    return out


def texture_views_from_manifest(folder):
    """The textured views of a review set (made by Blender with the textures on), in view order; [] if there are none."""
    try:
        man = json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise LookError(f"No review set in {folder}: {e}")
    t = man.get("texture_views") or {}
    return [t[k] for k in VIEW_NAMES if t.get(k)]


def views_from_manifest(folder):
    """(views, crops, silhouette) from a review set folder made by `look views`."""
    try:
        man = json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise LookError(f"No review set in {folder}: {e}")
    v = man.get("views") or {}
    shots = [v[k] for k in VIEW_NAMES if v.get(k)]
    crops = [p for group in (man.get("crops") or {}).values() for p in (group if isinstance(group, list) else [group])]
    return ([man["sheet"]] if man.get("sheet") else []) + shots[:2], crops, man.get("silhouette")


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


def _geom():
    """aos/geom.py, also when look.py runs as a script."""
    try:
        from aos import geom
    except ImportError:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from aos import geom
    return geom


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
    j.add_argument("--rubric", help="a built-in rubric (general, character, hands, item) or a text file of rows")
    j.add_argument("--rubric-text", help="the rubric itself, rows separated by \\n (no file needed)")
    j.add_argument("--ref", nargs="+", action="extend", default=[], help="reference image(s) to compare with")
    j.add_argument("--model", help="the judge model for this call (default: the configured judge model)")
    g = sub.add_parser("geom", help="geometry gate for a 3D asset file, no model")
    g.add_argument("mesh")
    g.add_argument("--type", default="character", choices=KINDS)
    g.add_argument("--item", help="a held item's file, placed at the hand socket by its grip socket")
    g.add_argument("--held", help="regex of the node or group names that are the held item, when posed in the file")
    g.add_argument("--style", help="a style sheet: JSON or 'name: value' lines (head_units, fingers, max_tris ...)")
    g.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="override one threshold")
    g.add_argument("--up", default="y", choices=("y", "z"))
    g.add_argument("--json", action="store_true")
    v = sub.add_parser("views", help="render the standard review set of a mesh with headless Blender")
    v.add_argument("mesh")
    v.add_argument("--type", default="character", choices=KINDS)
    v.add_argument("--out", help="folder (default: <evidence>/<name>-review)")
    v.add_argument("--ref", action="append", default=[], help="reference picture for the side-by-side panel")
    v.add_argument("--prev", help="the previous best attempt's picture, for the panel")
    v.add_argument("--game-shot", help="the in-game camera capture, for the panel")
    v.add_argument("--size", type=int, default=1024)
    v.add_argument("--crop-size", type=int, default=1024)
    cr = sub.add_parser("critic", help="the critic protocol for a 3D asset: geometry, blind look, defects, "
                                       "counted checklist, pairwise comparison")
    cr.add_argument("images", nargs="*", help="pictures of the asset (the first is the main one)")
    cr.add_argument("--views", help="a review set folder made by look views")
    cr.add_argument("--type", required=True, choices=KINDS)
    cr.add_argument("--ref", action="append", default=[], help="the reference picture (required for character, hands)")
    cr.add_argument("--prev", help="the previous best attempt's picture")
    cr.add_argument("--crop", action="append", default=[], help="a hand or face crop, sent at full resolution")
    cr.add_argument("--silhouette", help="the black silhouette picture")
    cr.add_argument("--expect", default="", help="what the asset should be, in a few words")
    cr.add_argument("--held", action="store_true", help="the pictures show a hand holding an item: ask the grip checks")
    cr.add_argument("--fingers", type=int, default=5, help="fingers per hand the style asks for, thumb included")
    cr.add_argument("--head-units", type=float, default=0.0, help="the style sheet's head units (0: no target)")
    cr.add_argument("--head-tolerance", type=float, default=1.0)
    cr.add_argument("--mesh", help="the asset file: run the geometry gate first, and stop there on a hard failure")
    cr.add_argument("--item", help="geometry gate: the held item's file")
    cr.add_argument("--style", help="geometry gate: style sheet")
    cr.add_argument("--model", help="the critic model for this call (default: the configured judge model)")
    cr.add_argument("--json", action="store_true", help="print the structured result as JSON")
    cp = sub.add_parser("crop", help="a region at full resolution, into the evidence folder (hand or face crops)")
    cp.add_argument("image")
    cp.add_argument("box", metavar="x,y,w,h")
    cp.add_argument("--name", required=True)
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
            rubric = rubric_text(a.rubric, a.rubric_text)
            if a.rubric in REF_REQUIRED and not a.ref:
                raise LookError(f"The {a.rubric} rubric judges against a reference: give --ref.")
            verdict, lines, summary = judge(a.image, rubric, a.ref, a.model)
            print("\n".join(lines))
            print(f"VERDICT: {verdict} ({summary})")
            return 0 if verdict == "PASS" else 1
        if a.cmd == "geom":
            geom = _geom()
            over = {}
            for kv in a.set:
                k, eq, val = kv.partition("=")
                if not eq:
                    raise LookError(f"--set takes NAME=VALUE, not {kv}")
                over[k.strip()] = val.strip()
            try:
                r = geom.gate(a.mesh, a.type, a.item, a.held, a.style, over, a.up)
            except geom.GeomError as e:
                raise LookError(str(e))
            print(json.dumps(r, indent=1, default=str) if a.json else "\n".join(geom.format_result(r)))
            return 1 if r["failed"] else 0
        if a.cmd == "views":
            man = views(a.mesh, a.type, a.out, a.ref, a.prev, a.game_shot, a.size, a.crop_size)
            for k, p in sorted((man.get("views") or {}).items()):
                print(f"view {k}: {p}")
            for k, group in sorted((man.get("crops") or {}).items()):
                for p in (group if isinstance(group, list) else [group]):
                    print(f"crop {k}: {p} (full resolution)")
            for k, p in sorted((man.get("texture_views") or {}).items()):
                print(f"texture view {k}: {p}")
            for k in ("silhouette", "sheet", "panel"):
                if man.get(k):
                    print(f"{k}: {man[k]}")
            for note in man.get("notes") or []:
                print(f"note: {note}")
            return 0
        if a.cmd == "critic":
            images, crops, sil = list(a.images), list(a.crop), a.silhouette
            textured = []
            if a.views:
                v_imgs, v_crops, v_sil = views_from_manifest(a.views)
                images, crops, sil = images + v_imgs, crops + v_crops, sil or v_sil
                textured = texture_views_from_manifest(a.views)
            geometry = None
            if a.mesh:
                geom = _geom()
                try:
                    geometry = geom.gate(a.mesh, a.type, a.item, None, a.style)
                except geom.GeomError as e:
                    raise LookError(str(e))
                print("\n".join(geom.format_result(geometry)))
            r = critic(images, a.type, a.ref, a.prev, a.expect, crops, sil, a.held, a.fingers, a.head_units,
                       a.head_tolerance, geometry, a.model, textured=textured)
            if a.json:
                print(json.dumps(r, indent=1))
            print("\n".join(format_critic(r)))
            return 0 if r["decision"] == "pass" else 1
        if a.cmd == "crop":
            print(f"Crop: {crop(a.image, a.box, a.name)} (full resolution)")
            return 0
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
