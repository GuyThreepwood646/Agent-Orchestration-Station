"""Picture questions: a choice on a Needs you card where every answer comes with a mockup picture.

A session asks as any choice is asked (a QUESTION: line, then OPTION: lines), and ends each option with the picture
that shows it: "OPTION: Warm lanterns (picture: warm.png)". When every option names a picture that can be found, the
card carries one picture per option and a numbered sheet of them side by side. Both are copied to
.aos/picks/item<id>/<hash of the question>/, so they stay when the item's worktree is gone. Otherwise the card is the
plain question it was."""
import hashlib
import json
import os
import re
import shutil

from . import advice, git_ops, shots

PICTURE = re.compile(r"\s*\(picture:\s*(.+?\.(?:png|jpe?g|webp|gif|bmp))\s*\)", re.I)
SHEET = "sheet.png"
TILE, GAP = 600, 16


def named(question):
    """[(answer without its picture, the picture it names)] for a picture question, else []."""
    out = []
    for answer in advice.answers(question)[1]:
        m = PICTURE.search(answer)
        if not m:
            return []
        out.append((PICTURE.sub("", answer).strip() or f"Option {len(out) + 1}", m.group(1).strip("`\"' ")))
    return out


def _roots(engine, iid):
    """Where a picture an item names may lie: its own and earlier attempts' worktrees and kept evidence first."""
    roots, seen = [], set()
    while iid and iid not in seen:
        seen.add(iid)
        item = engine.store.get("work_items", iid)
        if not item:
            break
        s = engine.store.get("sessions", item["session_id"]) if item.get("session_id") else None
        wt = s and s.get("worktree")
        if wt:
            scratch = os.path.join(wt, git_ops.SCRATCH_DIR)
            roots += [wt, os.path.join(scratch, "evidence"), scratch]
        roots.append(os.path.join(engine.evidence_dir, f"item{iid}"))
        iid = item.get("parent_id")
    return roots + [engine.repo, engine.evidence_dir, engine.pasted_dir]


def _lines(draw, text, font, width):
    """text in at most three lines no wider than width; what does not fit ends in "..."."""
    lines = [""]
    for word in text.split():
        joined = f"{lines[-1]} {word}".strip()
        if not lines[-1] or draw.textlength(joined, font=font) <= width:
            lines[-1] = joined
        else:
            lines.append(word)
    for n, line in enumerate(lines):
        cut = n == 2 and len(lines) > 3
        if cut or draw.textlength(line, font=font) > width:
            while line and draw.textlength(line + "...", font=font) > width:
                line = line[:-1]
            lines[n] = line + "..."
    return lines[:3]


def _sheet(folder, files, labels):
    """The pictures side by side in option order, each under its number and answer in letters that stay readable when a
    phone shows the whole sheet. (look.py's sheet command labels tiles with file names, in small letters.)"""
    from PIL import Image, ImageDraw, ImageFont
    cols = len(files) if len(files) <= 3 else 2 if len(files) == 4 else 3
    width = cols * (TILE + GAP) + GAP
    size = width // 24
    font = ImageFont.load_default(size=size)
    ruler = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    texts = [_lines(ruler, f"{n}. {t}", font, TILE) for n, t in enumerate(labels, 1)]
    head = max(len(t) for t in texts) * (size + size // 4) + GAP
    rows = -(-len(files) // cols)
    sheet = Image.new("RGB", (width, rows * (head + TILE + GAP) + GAP), (30, 30, 30))
    draw = ImageDraw.Draw(sheet)
    for i, (name, lines) in enumerate(zip(files, texts)):
        x, y = GAP + (i % cols) * (TILE + GAP), GAP + (i // cols) * (head + TILE + GAP)
        for n, line in enumerate(lines):
            draw.text((x, y + n * (size + size // 4)), line, font=font, fill=(255, 255, 255))
        with Image.open(os.path.join(folder, name)) as pic:
            pic = pic.convert("RGB")
            scale = TILE / max(pic.size)
            pic = pic.resize((max(1, round(pic.width * scale)), max(1, round(pic.height * scale))), Image.LANCZOS)
        sheet.paste(pic, (x + (TILE - pic.width) // 2, y + head))
    sheet.save(os.path.join(folder, SHEET))


def _stored(engine, iid, question, options):
    """(folder, manifest) of a question's pictures, made on the first call; None while one cannot be found."""
    mark = hashlib.sha1(question.encode("utf-8", "replace")).hexdigest()[:12]
    folder = os.path.abspath(os.path.join(engine.cfg.dir, "picks", f"item{iid}", mark))
    manifest = os.path.join(folder, "picks.json")
    try:
        with open(manifest, encoding="utf-8") as f:
            return folder, json.load(f)
    except (OSError, ValueError):
        pass
    roots = _roots(engine, iid)
    found = [shots.resolve([name], roots) for _, name in options]
    if not all(found):
        return None
    os.makedirs(folder, exist_ok=True)
    files = []
    for n, hit in enumerate(found, 1):
        files.append(f"{n}-{hit[0]['name']}")
        shutil.copyfile(hit[0]["path"], os.path.join(folder, files[-1]))
    try:
        _sheet(folder, files, [label for label, _ in options])
        ok = True
    except Exception as ex:                          # noqa: BLE001  (no Pillow, or a picture it cannot read)
        ok = False
        engine.log("error", f"#{iid}: the sheet of its picture question could not be made: {ex}")
    data = {"files": files, "sheet": SHEET if ok else ""}
    with open(manifest + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(manifest + ".tmp", manifest)
    return folder, data


def _shot(engine, folder, name):
    """A stored picture as the page gets it; /api/shot serves it under item "ref"."""
    got = shots.entry(os.path.join(folder, name))
    engine._ref_pics[got["id"]] = got["path"]
    return dict(shots.public(got), item="ref")


def attach(engine, card, options):
    """Give a picture question's card its pictures ("picks", one per option, and "sheet") and take the file names
    off the option labels. options: advice.options(card). Returns them, changed only for a picture question."""
    asked = named(card.get("question")) if card.get("kind") == "item_question" else []
    if not asked or len(asked) != len(options):
        return options
    got = _stored(engine, card["item"], card["question"], asked)
    if not got:
        return options
    folder, data = got
    card["picks"] = [{"id": o["id"], "shot": _shot(engine, folder, f)} for o, f in zip(options, data["files"])]
    card["sheet"] = _shot(engine, folder, data["sheet"]) if data["sheet"] else None
    return [dict(o, label=label) for o, (label, _) in zip(options, asked)]


def files(engine, card):
    """{"sheet": path or "", "picks": [paths]} of a card that has pictures, for the phone bridge."""
    path = lambda s: engine._ref_pics.get(s["id"], "") if s else ""  # noqa: E731
    return {"sheet": path(card.get("sheet")), "picks": [path(p["shot"]) for p in card.get("picks") or []]}
