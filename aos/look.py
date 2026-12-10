"""Look at an image without putting it in the session's context.

A session runs this instead of opening a screenshot itself. The image goes to a cheap vision model in a
separate, one-off call, and only a few lines of text come back:

    python -X utf8 <AOS>/aos/look.py check shot.png --check "HUD visible" --check "no text clipped"
    python -X utf8 <AOS>/aos/look.py ask shot.png "Which screen is this?"
    python -X utf8 <AOS>/aos/look.py diff shot.png baseline.png [--tolerance 0.001]
    python -X utf8 <AOS>/aos/look.py shrink shot.png [--max-edge 960]

check: one PASS / FAIL / UNSURE line per check. Exit 0 when all pass, 1 when any fails or is unsure.
ask:   a short answer to one question. Exit 0.
diff:  compares two images pixel by pixel, with no model at all. Prints the share of changed pixels and the
       boxes around the changed areas, and writes a picture with the changes marked. Exit 0 when the share
       is within the tolerance, 1 when it is not.
shrink: writes a smaller copy and prints its path, for the rare case the session must open the image.
Exit 2 on any error (missing file, no Pillow, the vision call failed).

The coordinator sets the model, the size limit and the folders in the environment:
AOS_LOOK_MODEL, AOS_LOOK_MAX_EDGE, AOS_LOOK_CMD (a JSON list; {model} is filled in, the prompt goes on
stdin), AOS_SCRATCH (the session's scratch folder) and AOS_LOOK_LOG (one JSON line per vision call).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_MAX_EDGE = 1280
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


def shrink(path, max_edge=None):
    """A copy whose long edge is at most max_edge, as PNG in the scratch folder. Returns its path."""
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
    out = os.path.join(_work_dir(), f"{stem}-{img.size[0]}x{img.size[1]}.png")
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


def _call_model(image, prompt, kind="ask"):
    """Send one image and a prompt to the vision model in a fresh one-off session. Returns its reply."""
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
    full = (f"Read the image file at {image} and look at it. Do not open any other file and do not run "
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


def diff(image, baseline, tolerance=0.001, out=None):
    """(changed share, [(x0, y0, x1, y1)...], path of the marked picture or None, note)."""
    Image, ImageChops, ImageDraw = _pil()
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
