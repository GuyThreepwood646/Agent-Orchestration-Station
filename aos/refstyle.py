"""Colours and style words read from the owner's reference pictures by VGAC (wizard step 2). The colours come from
/api/palette-from-image, which uses no graphics card; the words from /api/projects/{pid}/style-from-image, a job on
VGAC's card, which waits while that card has other work. VGAC needs a project to hold that job: the game's pinned
one, else one named PROJECT that every game shares and nothing pins. Each result is kept on the reference's row of
the board: palette, swatches, style, job, edited (the owner's words are never written over) and note (what it waits
for). One short call a tick at most per reference, so nothing blocks the wizard. Standard library only."""
import base64
import json
import time
import urllib.error

from . import pictures

PROJECT = "AOS style reading"
RETRY_SECONDS = 60
COLOURS = 8
DOWN = "VGAC is not answering; AOS tries again."
ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError)


def tick(eng):
    """Take each reference one step on. From the Look stage's tick."""
    tried = eng.__dict__.setdefault("_refstyle_tried", {})
    for ref in list(eng.look_board().get("refs") or []):
        if _done(ref) or time.time() - tried.get(ref["id"], 0) < RETRY_SECONDS:
            continue
        try:
            wait = _step(eng, ref)
        except urllib.error.HTTPError as e:
            said = e.read().decode("utf-8", "replace")[:300]
            wait = _set(eng, ref, note=DOWN if e.code >= 500 else f"VGAC refused it ({e.code}): {said} AOS tries again.")
        except ERRORS:
            wait = _set(eng, ref, note=DOWN)
        if wait:
            tried[ref["id"]] = time.time()


def _done(ref):
    return "swatches" in ref and bool(ref.get("style") or ref.get("edited"))


def _set(eng, ref, **changes):
    """Write onto the reference's row, if it is still there. True, so a caller can say "wait a while"."""
    def change(board):
        for row in board.get("refs") or []:
            if row["id"] == ref["id"]:
                if row.get("edited"):
                    changes.pop("style", None)
                row.update(changes)
                ref.update(row)
    eng._look_change(change)
    return True


def _image(eng, ref):
    data, mime = pictures.image(eng, ref["id"])
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def _step(eng, ref):
    """One step for one reference. True: leave it for RETRY_SECONDS."""
    if "swatches" not in ref:
        got = eng._vgac_call("POST", "/api/palette-from-image", {"image": _image(eng, ref), "colors": COLOURS})
        _set(eng, ref, palette=got["palette"], swatches=got["swatches"], note="")
    if _done(ref):
        return False
    if ref.get("job"):
        return _collect(eng, ref)
    why = _card_busy(eng)
    if why:
        _set(eng, ref, note=f"The style words wait: {why}.")
        return False                                    # asked again at the next tick
    pid, note = _project(eng)
    try:
        got = eng._vgac_call("POST", f"/api/projects/{pid}/style-from-image",
                             {"image": _image(eng, ref), "colors": COLOURS})
    except urllib.error.HTTPError as e:
        if e.code == 404:                               # the project was deleted: looked up again
            eng._look_change(lambda board: board.pop("style_project", None))
        raise
    if not got.get("job"):
        return _set(eng, ref, note=(got.get("message") or "VGAC cannot write the style words now.")
                    + " AOS tries again.")
    _set(eng, ref, job=got["job"]["id"], note="VGAC is writing the style words." + note)
    return False


def _collect(eng, ref):
    try:
        job = eng._vgac_call("GET", f"/api/jobs/{ref['job']}")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        return _set(eng, ref, job="", note="VGAC lost the job; AOS asks again.")
    if job["status"] == "done":
        _set(eng, ref, style=str(job["result"]["description"]), job="", note="")
    elif job["status"] in ("error", "cancelled"):
        return _set(eng, ref, job="", note=f"VGAC could not write the style words ({job.get('error') or job['status']}"
                                           "); AOS tries again.")
    return False


def _card_busy(eng):
    """As pictures._busy asks it: nothing of AOS's drawing, and VGAC with no job of its own."""
    if pictures._job.locked():
        return "AOS is drawing a picture"
    health = eng._vgac_call("GET", "/api/health") or {}
    for lane in (health.get("queue") or {}).values():
        if any(lane.get(k) for k in ("current_job_id", "queued", "lent_to", "in_use")):
            return "VGAC is using the graphics card"
    return ""


def _project(eng):
    """(the VGAC project id to hold the job, a sentence for the owner when a project appeared because of this)."""
    pinned = eng.vgac_project().get("id")
    if pinned:
        return pinned, ""
    kept = eng.look_board().get("style_project")
    if kept:
        return kept, ""
    pid = next((p["id"] for p in eng._vgac_call("GET", "/api/projects") or [] if p.get("name") == PROJECT), None)
    note = ""
    if not pid:
        pid = eng._vgac_call("POST", "/api/projects", {"name": PROJECT})["id"]
        note = f" AOS made a VGAC project named \"{PROJECT}\" to hold these readings."
    eng._look_change(lambda board: board.update(style_project=pid))
    return pid, note


def lines(ref):
    """What the coach is told of one reference's reading."""
    out = []
    if ref.get("palette"):
        out.append("  colours VGAC read, most used first: " + ", ".join(ref["palette"]))
    if ref.get("style"):
        out.append("  style words" + (" (the owner's)" if ref.get("edited") else " (VGAC's)") + f": {ref['style']}")
    return out


def save_style(board, rid, style):
    """The owner's own words for one reference."""
    ref = next((r for r in board.get("refs") or [] if r["id"] == rid), None)
    if not ref:
        raise ValueError("that is not a reference picture")
    ref.update(style=" ".join(str(style or "").split())[:1000], edited=True, job="")
    ref["note"] = ""
