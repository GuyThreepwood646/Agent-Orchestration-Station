"""Kept rounds (plan step 2.5): what an art item looked like each time the owner sent it back.

<repo>/.aos/rounds/<first attempt's id>/v<N>/ holds that attempt's pictures, copied so that a later round cannot
overwrite them, and round.json: the version number, the attempt, the time, its report summary, the owner's note and
the spot they marked. Only pictures are copied, at most KEEP of them. A picture that is missing or
is not one is left out and counted; the rest of the version is kept."""
import json
import os
import shutil
import threading
import time

from . import shots

KEEP = 40
_LOCK = threading.Lock()                 # one server process writes these


def _base(repo):
    return os.path.join(repo, ".aos", "rounds")


def folder(repo, root):
    return os.path.join(_base(repo), str(int(root)))


def _record(path):
    try:
        with open(os.path.join(path, "round.json"), encoding="utf-8") as f:
            r = json.load(f)
        return r if isinstance(r, dict) and isinstance(r.get("pictures"), list) else None
    except (OSError, ValueError):
        return None


def load(repo, root):
    """The kept versions of one item, oldest first. A version whose record cannot be read is left out."""
    base = folder(repo, root)
    try:
        names = os.listdir(base)
    except OSError:
        return []
    got = []
    for name in names:
        if name[:1] == "v" and name[1:].isdigit():
            r = _record(os.path.join(base, name))
            if r:
                got.append(dict(r, n=int(name[1:])))
    return sorted(got, key=lambda r: r["n"])


def path(repo, root, n, name):
    return os.path.join(folder(repo, root), f"v{int(n)}", name)


def keep(repo, root, item, pictures, summary, note, spot=None):
    """Keep one version and return (its record, the paths copied). pictures: shots.scan entries of the attempt,
    newest wins for a repeated name. spot: {"id": a picture's id, "x": percent, "y": percent} or None. The same
    attempt sent back again replaces its own version."""
    with _LOCK:
        have = load(repo, root)
        same = next((r for r in have if r["item"] == item), None)
        # A version folder with an unreadable record is still taken: never write into it.
        try:
            taken = [int(d[1:]) for d in os.listdir(folder(repo, root)) if d[:1] == "v" and d[1:].isdigit()]
        except OSError:
            taken = []
        n = same["n"] if same else max(taken, default=0) + 1
        dest = os.path.join(folder(repo, root), f"v{n}")
        if same:
            shutil.rmtree(dest, ignore_errors=True)
        os.makedirs(dest, exist_ok=True)
        by_name = {p["name"]: p for p in sorted(pictures, key=lambda p: p["at"])}
        marked = next((p for p in pictures if spot and p["id"] == spot.get("id")), None)
        order = sorted(by_name.values(), key=lambda p: (not marked or p["name"] != marked["name"],
                                                        p["name"].lower().startswith("before"), p["name"].lower()))
        kept, skipped, paths = [], max(0, len(order) - KEEP), []
        for p in order[:KEEP]:
            to = os.path.join(dest, p["name"])
            try:
                with open(p["path"], "rb") as f:
                    if not shots.kind_of(f.read(16)):
                        raise OSError("not a picture")
                shutil.copy2(p["path"], to)
            except OSError:
                skipped += 1
                continue
            kept.append(p["name"])
            paths.append(to)
        mark = None
        if marked and marked["name"] in kept:
            mark = {"picture": marked["name"], "x": spot["x"], "y": spot["y"]}
        rec = {"item": item, "at": time.time(), "summary": str(summary or "")[:1500], "note": str(note or "")[:4000],
               "spot": mark, "pictures": kept, "skipped": skipped}
        with open(os.path.join(dest, "round.json"), "w", encoding="utf-8") as f:
            json.dump(rec, f, indent=1)
        return dict(rec, n=n), paths


def spot(value):
    """The spot a request named, cleaned, or None: a picture's id and where on it, in percent from the top left."""
    try:
        x, y = float(value["x"]), float(value["y"])
        if not (value["id"] and 0 <= x <= 100 and 0 <= y <= 100):
            return None
        return {"id": str(value["id"]), "x": round(x, 1), "y": round(y, 1)}
    except (KeyError, TypeError, ValueError):
        return None


def data(repo, key, thumb=False):
    """(bytes, content type) of a kept picture, or None. key: "<item>.<version>.<picture number>", never a path."""
    try:
        root, n, k = (int(x) for x in str(key).split("."))
        rec = next(r for r in load(repo, root) if r["n"] == n)
        p = path(repo, root, n, os.path.basename(rec["pictures"][k]))
        return shots.data(shots.entry(p), thumb)
    except (ValueError, IndexError, StopIteration, OSError, KeyError):
        return None
