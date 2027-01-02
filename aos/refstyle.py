"""Colours and style words read from the owner's reference pictures by VGAC (wizard step 2). The colours come from
/api/palette-from-image, which uses no graphics card; the words from /api/projects/{pid}/style-from-image, a job on
VGAC's card, put in VGAC's own queue behind any other work. VGAC needs a project to hold that job: the game's pinned
one, else one named PROJECT that every game shares and nothing pins. Each result is kept on the reference's row of
the board: palette, swatches, style, job, edited (the owner's words are never written over), note, and state,
since, ahead and why (where the reading stands; reading() turns them into what the card shows). One short call a tick at most per reference, so nothing blocks the wizard. Standard library only."""
import base64
import json
import time
import urllib.error
from datetime import datetime

from . import pictures

PROJECT = "AOS style reading"
RETRY_SECONDS = 60
COLOURS = 8
# VGAC's own style readings took 4 to 6.5 minutes of card time (three on record, 2026-12-31), so ten is clearly wrong.
# Waiting in VGAC's queue has no limit: other work ahead of it can rightly take hours.
STUCK_RUNNING = 600
STUCK_NEW = 120             # AOS looks every 10 s, so a picture not sent on after two minutes is not moving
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
            wait = _mark(eng, ref, "down", note=DOWN) if e.code >= 500 else _mark(
                eng, ref, "failed", why=f"VGAC refused it ({e.code}): {said}",
                note=f"VGAC refused it ({e.code}): {said} AOS tries again.")
        except ERRORS:
            wait = _mark(eng, ref, "down", note=DOWN)
        if wait:
            tried[ref["id"]] = time.time()


def _done(ref):
    return "swatches" in ref and bool(ref.get("style") or ref.get("edited"))


def reading(ref, now=None):
    """Where one reference's reading stands, for its card: {state: new|queued|running|stuck|failed|down|done,
    since (epoch seconds the state began, 0 if unknown), ahead (jobs before it in VGAC's queue, or None), why}."""
    if _done(ref):
        return {"state": "done", "since": 0, "ahead": None, "why": ""}
    state, since = ref.get("state") or "new", ref.get("since") or 0
    why = ref.get("why") or ""
    limit = {"running": STUCK_RUNNING, "new": STUCK_NEW}.get(state)
    if limit and since and (now or time.time()) - since > limit:
        why = (f"VGAC has been reading it for over {limit // 60} minutes." if state == "running"
               else f"AOS has not sent it to VGAC after {limit // 60} minutes.")
        state = "stuck"
    return {"state": state, "since": since, "ahead": ref.get("ahead"), "why": why}


def view(eng, ref):
    """reading() for the board. A row from before `since` was kept counts from when AOS first showed it, so it can
    still turn stuck if no tick ever takes it."""
    if not ref.get("since"):
        ref = {**ref, "since": eng.__dict__.setdefault("_refstyle_seen", {}).setdefault(ref["id"], time.time())}
    return reading(ref)


def retry(eng, rid):
    """The owner's Retry: drop the old job and read the picture again at the next tick."""
    ref = next((r for r in eng.look_board().get("refs") or [] if r["id"] == rid), None)
    if not ref:
        raise ValueError("that is not a reference picture")
    if ref.get("job"):
        try:
            eng._vgac_call("POST", f"/api/jobs/{ref['job']}/cancel", {})
        except ERRORS:
            pass                                        # gone already, or VGAC is away: nothing to stop
    _mark(eng, ref, "new", since=time.time(), job="", note="")
    eng.__dict__.setdefault("_refstyle_tried", {}).pop(rid, None)


def _mark(eng, ref, state, why="", since=None, ahead=None, **more):
    """Keep where the reading stands; `since` stays while the state does. True, as _set."""
    if since is None:
        since = (ref.get("state") == state and ref.get("since")) or time.time()
    new = dict(state=state, why=why, since=since, ahead=ahead, **more)
    if any(ref.get(k) != v for k, v in new.items()):
        _set(eng, ref, **new)
    return True


def _set(eng, ref, **changes):
    """Write onto the reference's row, if it is still there. True, so a caller can say "wait a while"."""
    def change(board):
        for row in board.get("refs") or []:
            # A job that changed meanwhile (Retry, the owner's own words) makes this news stale.
            if row["id"] == ref["id"] and (row.get("job") or "") == (ref.get("job") or ""):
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
    pid, note = _project(eng)
    try:
        got = eng._vgac_call("POST", f"/api/projects/{pid}/style-from-image",
                             {"image": _image(eng, ref), "colors": COLOURS})
    except urllib.error.HTTPError as e:
        if e.code == 404:                               # the project was deleted: looked up again
            eng._look_change(lambda board: board.pop("style_project", None))
        raise
    if not got.get("job"):
        why = got.get("message") or "VGAC cannot write the style words now."
        return _mark(eng, ref, "failed", why=why, note=why + " AOS tries again.")
    _mark(eng, ref, "queued", since=time.time(), job=got["job"]["id"], note="VGAC is writing the style words." + note)
    return False


def _collect(eng, ref):
    try:
        job = eng._vgac_call("GET", f"/api/jobs/{ref['job']}")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        return _mark(eng, ref, "new", since=time.time(), job="", note="VGAC lost the job; AOS asks again.")
    if job["status"] == "done":
        _set(eng, ref, style=str(job["result"]["description"]), job="", note="", state="", why="", ahead=None)
    elif job["status"] in ("error", "cancelled"):
        said = job.get("error") or job["status"]
        return _mark(eng, ref, "failed", why=str(said)[:300], job="",
                     note=f"VGAC could not write the style words ({said}); AOS tries again.")
    elif job["status"] == "running":
        _mark(eng, ref, "running", since=_epoch(job.get("started_at")))
    else:
        _mark(eng, ref, "queued", since=_epoch(job.get("created_at")), ahead=_ahead(eng, job),
              why=str(job.get("message") or "")[:200])
    return False


def _epoch(iso):
    """VGAC's ISO time as epoch seconds; None (keep what was there) when it has none."""
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def _ahead(eng, job):
    """How many jobs VGAC has before this one on its card: the running ones and the older queued ones. None if it
    will not say."""
    try:
        running = eng._vgac_call("GET", "/api/jobs?status=running&limit=500")
        queued = eng._vgac_call("GET", "/api/jobs?status=queued&limit=500")
        return (sum(j["instance"] == job["instance"] for j in running)
                + sum(j["instance"] == job["instance"] and j["created_at"] < job["created_at"] for j in queued))
    except ERRORS:
        return None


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
