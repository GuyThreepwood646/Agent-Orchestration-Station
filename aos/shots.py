"""The pictures sessions keep as evidence, for the dashboard: listing them, thumbnails, and which step of a
log each belongs to. They go to the browser only; nothing here is put in a brief or a session's context.

A picture is named to the page by its id, made of its time, size and name. The id stays the same when the file
moves from the session's scratch folder to .aos/evidence/item<id>, and the page never sends a path.
"""
import io
import os
import re
import zlib
from functools import lru_cache

from .browse import OLDER, keep_older

TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
         ".gif": "image/gif", ".bmp": "image/bmp"}
THUMB = 360             # longest edge of a thumbnail
STEP_SHOTS = 12         # pictures listed under one log step
# What browse.py prints for each picture it saves ("Saved <path> (n bytes)", "Step 2 shot: <path> (n bytes)").
SAVED = re.compile(r"(?:^Saved |^Step \d+ shot: )(.+) \(\d+ bytes\)\s*$", re.M)

_seen = {}              # folder -> (its and its older folder's mtime, the pictures in it)


def _mtime(p):
    try:
        return os.stat(p).st_mtime_ns
    except OSError:
        return 0


def _read(folder, older):
    out = []
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return out
    for e in entries:
        ext = os.path.splitext(e.name)[1].lower()
        try:
            if ext not in TYPES or not e.is_file(follow_symlinks=False):
                continue
            st = e.stat()
        except OSError:                         # moved or deleted meanwhile
            continue
        name = re.sub(r"\.v\d+(?=\.\w+$)", "", e.name) if older else e.name
        tag = zlib.crc32(name.lower().removeprefix("scratch-").encode())       # the prefix a move may add
        out.append({"id": f"{st.st_mtime_ns}-{st.st_size}-{tag:x}", "name": name, "at": st.st_mtime, "older": older,
                    "path": e.path})
    return out


def scan(folder, live=False):
    """The pictures in an evidence folder, oldest first, with the earlier versions of reused names. live: the
    folder is still written to, where a file can grow without its folder changing, so it is read each time."""
    old = os.path.join(folder, OLDER)
    stamp = (_mtime(folder), _mtime(old))
    if not stamp[0]:
        _seen.pop(folder, None)
        return []
    hit = _seen.get(folder)
    if hit and hit[0] == stamp and not live:
        return hit[1]
    out = sorted(_read(folder, False) + _read(old, True), key=lambda s: s["at"])
    if not live:
        _seen[folder] = (stamp, out)
    return out


def public(shot):
    """A picture as the page gets it: no path."""
    return {k: v for k, v in shot.items() if k != "path"}


def flatten(src):
    """Pictures a session saved in subfolders of its evidence folder (burst frames) move up, named
    <folder>-<name>, so they are kept like the rest. The earlier-versions folder stays. Returns how many."""
    n = 0
    for d in [e for e in os.scandir(src) if e.is_dir(follow_symlinks=False) and e.name != OLDER]:
        for e in os.scandir(d.path):
            try:
                if e.is_file(follow_symlinks=False) and os.path.splitext(e.name)[1].lower() in TYPES:
                    to, k = os.path.join(src, f"{d.name}-{e.name}"), 1
                    while os.path.exists(to):                     # never over a file already there
                        k += 1
                        to = os.path.join(src, f"{d.name}-{k}-{e.name}")
                    os.replace(e.path, to)
                    n += 1
            except OSError:
                pass
    return n


def keep(src, dest):
    """Move an evidence folder's earlier versions into dest's (a name taken there gets the next number)."""
    old = os.path.join(src, OLDER)
    if not os.path.isdir(old):
        return
    for s in _read(old, True):
        keep_older(s["path"], dest, s["name"])


@lru_cache(maxsize=256)
def _thumb(path, id_):
    from PIL import Image
    with Image.open(path) as img:
        img.thumbnail((THUMB, THUMB * 4))       # a full-page picture is tall: the page shows its top
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=80)
    return buf.getvalue()


def data(shot, thumb=False):
    """(bytes, content type) of a picture. A thumbnail that cannot be made is the picture itself."""
    if thumb:
        try:
            return _thumb(shot["path"], shot["id"]), "image/jpeg"
        except Exception:                       # no Pillow, or a file it cannot read
            pass
    with open(shot["path"], "rb") as f:
        return f.read(), TYPES[os.path.splitext(shot["path"])[1].lower()]


def attach(steps, shots):
    """Put each picture on the log steps that made or used it ("shots" on the step). A step gets a picture
    when its input names it, when browse.py saved it there, or when it is the first to mention it (so a later
    folder listing does not repeat them all). Returns the pictures no step names.

    A reused name has several versions. The k-th save of a name is its k-th version, and a step that names it
    without saving means the version saved last before it."""
    by_name = {}
    for s in shots:
        by_name.setdefault(s["name"].lower(), []).append(s)
    pats = {n: re.compile(r"(?<![\w.-])" + re.escape(n) + r"(?![\w-])", re.I) for n in by_name}
    tools = [s for s in steps if s.get("kind") == "tool"]
    saves = [[re.split(r"[\\/]", p)[-1].lower() for p in SAVED.findall(s.get("output") or "")] for s in tools]
    total = {n: sum(x.count(n) for x in saves) for n in by_name}
    done, used = dict.fromkeys(by_name, 0), set()
    for step, saved in zip(tools, saves):
        got = []
        for n, versions in by_name.items():
            # A log cut at its start is missing the first saves, so count from the last version back.
            first = max(0, len(versions) - total[n])
            pick = lambda k: versions[min(len(versions) - 1, max(0, first + k - 1))]
            for _ in range(saved.count(n)):
                done[n] += 1
                got.append(pick(done[n]))
            if n in saved:
                continue
            seen = any(v["id"] in used for v in versions)
            if pats[n].search(step.get("input") or "") or (not seen and pats[n].search(step.get("output") or "")):
                got.append(pick(done[n]))
        got = list({s["id"]: s for s in got}.values())
        used.update(s["id"] for s in got)
        if got:
            step["shots"] = [public(s) for s in got[:STEP_SHOTS]]
            if len(got) > STEP_SHOTS:
                step["shots_more"] = len(got) - STEP_SHOTS
    return [public(s) for s in shots if s["id"] not in used]
