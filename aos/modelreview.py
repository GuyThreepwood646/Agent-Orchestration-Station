"""The 3D review tab's storage and routes: the owner looks at a model and approves it or sends words back.
(aos/models.py and /api/models are something else: the list of LLM models.)

Under <repo>/.aos/models/: blobs/<sha256 of the GLB>.glb, and index.json with, per asset, its versions (one
per distinct GLB), each version's verdict and pinned comments, and which version is current. A verdict belongs
to a version, so a changed GLB is unreviewed again, and bytes seen before bring their own verdict back."""
import hashlib
import json
import math
import os
import re
import threading
import time

VERDICTS = ("approve", "fix", "rethink")
EVIDENCE = "evidence/"                  # names of models a session only left as evidence (aos/modelwork.py)
MAX_MANY = 500                          # models approved in one go
MAX_NOTE = 4000
MAX_CRITIC = 20_000
_LOCK = threading.Lock()                # one server process writes the index


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _root(repo):
    return os.path.join(repo, ".aos", "models")


def _load(repo):
    try:
        with open(os.path.join(_root(repo), "index.json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"assets": {}}
    except ValueError:
        # Never start over on top of it: the verdicts in it are the owner's.
        raise ValueError("cannot read .aos/models/index.json: repair or move it first")


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _save(repo, index):
    _write(os.path.join(_root(repo), "index.json"), json.dumps(index, indent=1).encode("utf-8"))


def style(repo):
    """What the viewer and the verdicts take from docs/look/style.json. Each is None when there is none."""
    try:
        with open(os.path.join(repo, "docs", "look", "style.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = None
    data = data if isinstance(data, dict) else {}
    return {k: data.get(k) for k in ("version", "camera", "lighting", "palette")}


def _text(value, limit):
    return str(value or "").strip()[:limit]


def _numbers(value):
    if (isinstance(value, list) and len(value) == 3
            and all(type(n) in (int, float) and math.isfinite(n) for n in value)):
        return value
    raise ValueError("a point is three numbers")


def _pin(point, camera):
    """The spot on the model and the view it was seen from."""
    if not isinstance(camera, dict):
        raise ValueError("a pinned note needs the camera view")
    view = {"position": _numbers(camera.get("position")), "target": _numbers(camera.get("target"))}
    aspect = camera.get("aspect")           # width over height of the canvas, so a narrower one can step back
    if type(aspect) in (int, float) and math.isfinite(aspect) and aspect > 0:
        view["aspect"] = aspect
    return {"point": _numbers(point), "camera": view}


def _find(index, asset, digest=None):
    a = index["assets"].get(str(asset or ""))
    if not a or not a["versions"]:
        raise ValueError("no such asset")
    if digest is None:
        return a
    for v in a["versions"]:
        if v["hash"] == digest:
            return a, v
    raise ValueError("no such version of this asset")


def _view(name, a):
    """An asset as the page gets it. status is the current version's verdict."""
    cur = next(v for v in a["versions"] if v["hash"] == a["current"])
    word = cur["verdict"]["word"] if cur["verdict"] else "to_review"
    # Current but not the newest: the file went back to an earlier version, approval included.
    again = word == "approve" and cur["n"] < a["versions"][-1]["n"]
    folder, _, base = name.rpartition("/")
    # Back: it waits again after the owner's own Fix or Rethink of an earlier version.
    back = word == "to_review" and any((v["verdict"] or {}).get("word") in ("fix", "rethink") for v in a["versions"])
    return {"asset": name, "current": cur["hash"], "version": cur["n"], "before": a["before"], "status": word,
            "approved_before": cur["n"] if again else None, "published": a["published"], "folder": folder,
            "name": base, "item": cur.get("item"), "back": back, "later": a.get("later") == cur["hash"]}


def publish(repo, path, name=None, critic=None, item=None, source=None):
    """Keep the GLB at path (inside the project) as the asset's current version. item: the work item (the
    attempt) that made it. source: the hash of the file it was converted from, when it was."""
    full = os.path.realpath(os.path.join(repo, str(path or "")))
    base = os.path.normcase(os.path.realpath(repo))
    if not os.path.normcase(full).startswith(os.path.join(base, "")):
        raise ValueError("the model must be a file inside the project")
    if not full.lower().endswith(".glb") or not os.path.isfile(full):
        raise ValueError("no .glb file at that path")
    with open(full, "rb") as f:
        data = f.read()
    if data[:4] != b"glTF":
        raise ValueError("that file is not a binary glTF")
    # By default the path, not the file name: crate.glb in two folders is two assets.
    name = _text(name, 200) or os.path.splitext(os.path.relpath(full, os.path.realpath(repo)))[0].replace(os.sep, "/")
    digest = hashlib.sha256(data).hexdigest()
    with _LOCK:
        index = _load(repo)
        a = index["assets"].setdefault(name, {"versions": [], "current": None, "before": None, "published": None})
        v = next((v for v in a["versions"] if v["hash"] == digest), None)
        if not v:
            _write(os.path.join(_root(repo), "blobs", digest + ".glb"), data)
            v = {"n": len(a["versions"]) + 1, "hash": digest, "at": _now(), "size": len(data), "critic": "",
                 "verdict": None, "comments": []}
            a["versions"].append(v)
        if critic is None:
            critic = a.get("critics", {}).get(source or digest)      # it came before the version did
        if critic is not None:
            v["critic"] = _text(critic, MAX_CRITIC)
        if item is not None:
            v["item"] = item
        if source and source != digest and source not in v.setdefault("sources", []):
            v["sources"].append(source)
        if a["current"] != digest:
            a["before"], a["current"], a["published"] = a["current"], digest, _now()
        _save(repo, index)
        return _view(name, a)


def _of_source(a, source):
    """The versions made from the file with this hash: the GLB itself, or what was converted from it."""
    return [v for v in a["versions"] if v["hash"] == source or source in v.get("sources", [])]


def approved(repo, asset, source):
    """The number of the version of exactly these bytes the owner approved, or None."""
    with _LOCK:
        a = _load(repo)["assets"].get(asset)
    for v in _of_source(a, source) if a else []:
        if (v["verdict"] or {}).get("word") == "approve":
            return v["n"]
    return None


def set_critic(repo, asset, source, text):
    """The critic's lines on the model in the file with this hash, kept also for a version still converting."""
    with _LOCK:
        index = _load(repo)
        a = index["assets"].setdefault(asset, {"versions": [], "current": None, "before": None, "published": None})
        a.setdefault("critics", {})[source] = _text(text, MAX_CRITIC)
        for v in _of_source(a, source):
            v["critic"] = _text(text, MAX_CRITIC)
        _save(repo, index)


def blob_path(repo, digest):
    return os.path.join(_root(repo), "blobs", digest + ".glb")


def set_consistency(repo, asset, digest, text):
    """What the consistency sheet said about this version (aos/consistency.py): its warning, "" for none."""
    with _LOCK:
        index = _load(repo)
        _find(index, asset, digest)[1]["consistency"] = _text(text, MAX_CRITIC)
        _save(repo, index)


def verdict(repo, asset, digest, word, note="", point=None, camera=None):
    if word not in VERDICTS:
        raise ValueError("the verdict is approve, fix or rethink")
    got = {"word": word, "note": _text(note, MAX_NOTE), "at": _now(), "look": style(repo)["version"]}
    if point is not None:
        got.update(_pin(point, camera))
    with _LOCK:
        index = _load(repo)
        a, v = _find(index, asset, str(digest or ""))
        v["verdict"] = got
        _save(repo, index)
        return _view(asset, a)


def set_later(repo, asset, digest, on):
    """Put this version aside until a newer one arrives, or bring it back. Nothing waits on it either way."""
    with _LOCK:
        index = _load(repo)
        a, v = _find(index, asset, str(digest or ""))
        a["later"] = v["hash"] if on else None
        _save(repo, index)
        return _view(asset, a)


def approve_many(repo, pairs):
    """Approve each (asset, version) the owner saw, where that version is still current and has no verdict.
    Returns the approved pairs and how many were left alone."""
    if not isinstance(pairs, list) or not pairs or len(pairs) > MAX_MANY:
        raise ValueError(f"send 1 to {MAX_MANY} models to approve")
    look, done, left = style(repo)["version"], [], 0
    with _LOCK:
        index = _load(repo)
        for p in pairs:
            a = index["assets"].get(str((p or {}).get("asset") or "")) if isinstance(p, dict) else None
            v = a and next((v for v in a["versions"] if v["hash"] == p.get("version")), None)
            if not v or a["current"] != v["hash"] or v["verdict"]:
                left += 1
                continue
            v["verdict"] = {"word": "approve", "note": "", "at": _now(), "look": look, "many": True}
            done.append((p["asset"], v["hash"]))
        if done:
            _save(repo, index)
    return done, left


def comment(repo, asset, digest, text, point, camera):
    got = dict(_pin(point, camera), text=_text(text, MAX_NOTE), at=_now())
    if not got["text"]:
        raise ValueError("write the comment first")
    with _LOCK:
        index = _load(repo)
        v = _find(index, asset, str(digest or ""))[1]
        v["comments"].append(got)
        _save(repo, index)
        return {"comments": v["comments"]}


def listing(repo):
    """Every asset, those to review first and, among them, the longest waiting first. A model left as evidence
    whose name matches a model in the project folds into that one's row as a copy."""
    with _LOCK:
        rows = [_view(name, a) for name, a in _load(repo)["assets"].items() if a["versions"]]
    rows.sort(key=lambda r: (r["status"] != "to_review", r["published"], r["asset"]))
    real = {}
    for r in rows:
        r["copies"] = []
        if not r["asset"].startswith(EVIDENCE):
            real.setdefault(r["name"].lower(), r)
    kept = []
    for r in rows:
        home = real.get(r["name"].lower()) if r["asset"].startswith(EVIDENCE) else None
        if home:
            home["copies"].append(r["asset"])
        else:
            kept.append(r)
    waiting = [r for r in kept if r["status"] == "to_review"]
    return {"assets": kept, "to_review": sum(not r["later"] for r in waiting),
            "later": sum(r["later"] for r in waiting), "style": style(repo)}


def detail(repo, asset):
    with _LOCK:
        a = _find(_load(repo), asset)
    for v in a["versions"]:                  # shown under the critic's own lines, which may be written again
        if v.get("consistency"):
            v["critic"] = f"{v['critic']}\n{v['consistency']}".strip()
    return dict(_view(asset, a), versions=a["versions"])


def glb(repo, digest):
    if not re.fullmatch(r"[0-9a-f]{64}", digest or ""):
        raise ValueError("no such model")
    try:
        with open(os.path.join(_root(repo), "blobs", digest + ".glb"), "rb") as f:
            return f.read()
    except FileNotFoundError:
        raise ValueError("no such model")


def handle(repo, method, path, query, body):
    """The /api/review3d routes: (status, body) or (status, bytes, content type), None for another path."""
    if method == "GET":
        if path == "/api/review3d":
            return 200, listing(repo)
        if path == "/api/review3d/asset":
            return 200, detail(repo, query.get("asset", ""))
        if path == "/api/review3d/file":
            return 200, glb(repo, query.get("v", "")), "model/gltf-binary"
        return None
    if not isinstance(body, dict):
        raise ValueError("send the request as a JSON object")
    b = body
    if path == "/api/review3d/publish":
        return 200, publish(repo, b.get("path"), b.get("name"), b.get("critic"))
    if path == "/api/review3d/verdict":
        return 200, verdict(repo, b.get("asset"), b.get("version"), b.get("verdict"), b.get("note"),
                            b.get("point"), b.get("camera"))
    if path == "/api/review3d/later":
        return 200, set_later(repo, b.get("asset"), b.get("version"), bool(b.get("on")))
    if path == "/api/review3d/approve_many":
        done, left = approve_many(repo, b.get("models"))
        return 200, {"approved": [{"asset": a, "version": h} for a, h in done], "left": left}
    if path == "/api/review3d/comment":
        return 200, comment(repo, b.get("asset"), b.get("version"), b.get("text"), b.get("point"), b.get("camera"))
    return None
