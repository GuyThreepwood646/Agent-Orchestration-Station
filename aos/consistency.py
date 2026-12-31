"""The consistency sheet (plan 3.3): does a new 3D model look like it belongs with the ones already approved?

The new version is drawn beside the newest approved versions of other assets and one critic call compares them.
A difference is a warning on that version in the 3D review tab and in the log. It never holds anything."""
import json
import os
import re
import shutil
import uuid

from . import geom, look, modelreview, planstages

COUNT = 6                       # approved assets on the sheet
MIN_PEERS = 2                   # with fewer there is no house style to compare with
ASKED = ("EDGES", "DETAIL", "PALETTE", "PROPORTIONS")
PROMPT = """The image is a sheet of 3D models from one game. Tile 1, labelled new, is a new one; tiles 2 to {last}
were approved. All have the same light and camera angle. Each model is framed to fill its tile, so judge size only
from the heights in the labels. Compared with the approved tiles, does tile 1 have the same edges, detail, palette
and proportions? Being a different object is not a difference.
{rubric}
Answer with exactly these four lines and nothing else:
EDGES: same|differs - <reason, at most 20 words>
DETAIL: same|differs - <reason>
PALETTE: same|differs - <reason>
PROPORTIONS: same|differs - <reason>"""


def peers(repo, asset, digest):
    """[hash] of the newest approved version of each other asset under the current look, latest approval first."""
    now = modelreview.style(repo)["version"]
    found = []
    for name in (r["asset"] for r in modelreview.listing(repo)["assets"]):
        if name == asset:
            continue
        said = [(v["verdict"]["at"], v["n"], v["hash"]) for v in modelreview.detail(repo, name)["versions"]
                if v["verdict"] and v["verdict"]["word"] == "approve" and v["verdict"]["look"] == now
                and v["hash"] != digest]
        if said:
            found.append(max(said))
    return [h for _, _, h in sorted(found, reverse=True)[:COUNT]]


def render(models, folder, exe):
    """[(picture, height in metres)] of the GLB files, in order (aos/blender_review.py, peers)."""
    listing = os.path.join(folder, "models.json")
    with open(listing, "w", encoding="utf-8") as f:
        json.dump(models, f)
    geom.run_blender(["peers", listing, folder], exe=exe)
    with open(os.path.join(folder, "heights.json"), encoding="utf-8") as f:
        return [(os.path.join(folder, f"{i}.png"), h) for i, h in enumerate(json.load(f))]


def parse(reply):
    """[(question, reason)] of those answered "differs", or None when not every question was answered."""
    got = {}
    for q, word, why in re.findall(r"^\W*(\w+)\W*:\W*(same|differs)\b[\s:.,*\u2013\u2014-]*(.*)$", reply, re.M | re.I):
        got[q.upper()] = (word.lower(), why.strip())
    if not all(q in got for q in ASKED):
        return None
    return [(q.lower(), got[q][1]) for q in ASKED if got[q][0] == "differs"]


def _rubric(repo):
    try:
        with open(os.path.join(repo, os.path.splitext(planstages.ART_BIBLE)[0] + "-rubric.txt"),
                  encoding="utf-8") as f:
            return "The game's art rubric:\n" + f.read().strip()[:3000]
    except OSError:
        return ""


def check(repo, asset, digest, vision, exe, look_log):
    """The warning for this version ("" when it matches), or None when nothing was asked."""
    version = next(v for v in modelreview.detail(repo, asset)["versions"] if v["hash"] == digest)
    if "consistency" in version or (version["verdict"] or {}).get("word") == "approve":
        return None
    others = peers(repo, asset, digest)
    if len(others) < MIN_PEERS:
        return None
    work = os.path.join(repo, ".aos", "models", "incoming", uuid.uuid4().hex)
    os.makedirs(work)
    try:
        tiles = []
        for i, (picture, height) in enumerate(render([modelreview.blob_path(repo, h) for h in [digest] + others],
                                                     work, exe)):
            named = os.path.join(work, f"{f'approved {i}' if i else 'new'} - {height:.2f} m tall.png")
            os.replace(picture, named)
            tiles.append(named)
        # The sheet is kept: the owner judges from it whether the critic is fair.
        image = look.sheet(tiles, digest, cols=4, width=380,
                           folder=os.path.join(repo, ".aos", "models", "consistency"))[0]
        env = {"AOS_LOOK_LOG": look_log}
        if vision.get("cmd"):
            env["AOS_LOOK_CMD"] = json.dumps(vision["cmd"])
        reply = look._call_model(image, PROMPT.format(last=len(tiles), rubric=_rubric(repo)), "critic",
                                 model=vision.get("judge_model"), env=env)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    differs = parse(reply)
    if differs is None:
        raise look.LookError(f"the critic's answer could not be read: {reply[:200]}")
    warning = "; ".join(f"{q}: {why}" for q, why in differs)
    warning = warning and f"CONSISTENCY WARNING (beside {len(others)} approved models): {warning}"
    modelreview.set_consistency(repo, asset, digest, warning)
    return warning


def run(repo, asset, digest, vision, exe, look_log, log):
    """check for the engine: never raises and never holds anything."""
    try:
        warning = check(repo, asset, digest, vision, exe, look_log)
        if warning:
            log(f"{asset}: {warning}")
    except Exception as e:                                           # noqa: BLE001
        log(f"{asset}: the consistency sheet could not be checked: {e}")
