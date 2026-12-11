#!/usr/bin/env python3
"""Small command-line client for the Video Game Asset Creator (VGAC) backend.

Standard library only. Talks to http://127.0.0.1:8765 (override with the VGAC_URL environment variable).
Run with:  python -X utf8 vgac.py <command> [options]      (python vgac.py -h lists the commands)

Commands
  health                         Is VGAC up? Cards, queues, free memory.
  setup                          The "Is everything ready?" list: what is missing and how to fix it.
  looks                          The looks (style presets), platforms and asset categories.
  projects [--unity PATH]        List projects with their look, platform and Unity project (filter by Unity project).
  assets PROJECT                 List a project's assets: id, name, category, kept steps, Hand off date, Unity import.
  find-in-unity FOLDER           Which VGAC assets a Unity game holds, how that is known, where the game uses them.
  item-check --category C --prompt P   Which carried items VGAC recognises in a prompt (and which it would paint in).
  project-create                 Make a project with a look, a platform and (optionally) a Unity project.
  project-unity                  Associate an existing project with a Unity project, or change where assets land.
  folders PROJECT [--add NAME]   The project's folders (with by-folder on, each is a subfolder in Unity); --add makes one.
  asset-folder ASSET --folder F  Put an asset in a project folder (its next import lands there).
  make                           Create an asset and start the automatic build (autopilot).
  status ASSET                   Where the build is, and every failed check with its fix.
  wait ASSET [ASSET ...]         Wait until each build finishes, pauses or fails (prints progress).
  resume ASSET                   Continue a paused build (optionally applying one fix).
  redo ASSET --from STAGE        Go back to a step and rebuild it and every later step.
  result ASSET                   The finished files, where they were delivered, and the Unity how-to lines.
  resend ASSET                   Check where a re-import would land, then import the finished asset into Unity again.
  adjust ASSET --stage S         Change settings on the kept clean-up (prep) or skeleton (rig) and keep the result.
  moves ASSET                    A character's moves; --add / --remove to change them.

Under AOS (Agent Orchestration Station) the environment names the game's one VGAC project
(AOS_VGAC_PROJECT): make uses it when --project is left out and refuses any other, and project-create
and project-unity are refused unless AOS asked this session to set the project up (AOS_VGAC_SETUP=1).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

BASE = os.environ.get("VGAC_URL", "http://127.0.0.1:8765").rstrip("/")
STAGES = ["concept", "turnaround", "mesh", "prep", "rig", "export"]
# The game's one VGAC project, when AOS runs this session (see the module notes).
LOCKED = os.environ.get("AOS_VGAC_PROJECT", "").strip()
SETUP = os.environ.get("AOS_VGAC_SETUP", "").strip() == "1"
PLAIN = {"concept": "1 Describe", "turnaround": "2 Check all sides", "mesh": "3 Build the 3D model",
         "prep": "4 Clean up", "rig": "5 Make it move", "export": "6 Hand off"}


class ApiError(RuntimeError):
    pass


def call(method: str, path: str, body: Any = None, timeout: float = 60) -> Any:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(detail).get("detail", detail)
        except ValueError:
            pass
        raise ApiError(f"{method} {path} -> {e.code}: {json.dumps(detail) if not isinstance(detail, str) else detail}") from None
    except urllib.error.URLError as e:
        raise ApiError(f"VGAC is not answering at {BASE} ({e.reason}). Start it with VGAC.exe --start "
                       "(or ask the user to open the VGAC app).") from None
    return json.loads(raw) if raw else None


def get(path: str) -> Any:
    return call("GET", path)


def post(path: str, body: Any = None) -> Any:
    return call("POST", path, {} if body is None else body)


def out(obj: Any) -> None:
    print(json.dumps(obj, indent=1, ensure_ascii=False))


def data_url(path: str) -> str:
    p = Path(path)
    kind = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}.get(p.suffix.lower())
    if not kind:
        raise SystemExit(f"{path}: use a PNG, JPEG or WebP picture")
    return f"data:image/{kind};base64," + base64.b64encode(p.read_bytes()).decode("ascii")


NOTES = ("paint_even", "wheels_left", "views_even")  # the app's notes: shown, never a failure, never stop a build


def failed_checks(version: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for c in (version.get("metrics") or {}).get("checks") or []:
        if c.get("passed", c.get("ok", True)):
            continue
        row = {k: c.get(k) for k in ("id", "severity", "tier", "message", "help", "fix") if c.get(k) not in (None, "")}
        if (c.get("id") or c.get("name")) in NOTES:
            row["note"] = True
        rows.append(row)
    return rows


def kept(asset: dict[str, Any], stage: str) -> dict[str, Any] | None:
    vid = (asset.get("selected") or {}).get(stage)
    for v in (asset.get("stages") or {}).get(stage) or []:
        if v.get("id") == vid:
            return v
    return None


def newest(asset: dict[str, Any], stage: str) -> dict[str, Any] | None:
    vs = (asset.get("stages") or {}).get(stage) or []
    return vs[-1] if vs else None


# ---------------------------------------------------------------- Unity project reading

# Hand off names every file "<asset name cut short>_<first 8 characters of the asset id>".
EXPORT_STEM = re.compile(r"^(?P<stem>.+_(?P<id8>[0-9a-f]{8}))(?: \((?:equipped|drive)\))?$")
TYPE_FOLDERS = {"humanoid": "Characters", "quadruped": "Creatures", "winged": "Creatures", "serpent": "Creatures",
                "multileg": "Creatures", "prop_rigid": "Props", "prop_articulated": "Props", "vehicle": "Vehicles",
                "environment": "Environment", "foliage": "Environment"}
GUID = re.compile(r"guid: ([0-9a-f]{32})")
SCRIPT = re.compile(r"m_Script: \{fileID: -?\d+, guid: ([0-9a-f]{32})")
REFERRERS = (".unity", ".prefab", ".asset", ".controller", ".overridecontroller", ".playable", ".mat")


def same_path(a: str | None, b: str | None) -> bool:
    norm = lambda p: os.path.normcase(os.path.abspath(p))
    return bool(a and b) and norm(a) == norm(b)


def read_text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def meta_guid(p: Path) -> str | None:
    m = GUID.search(read_text(p.with_name(p.name + ".meta")))
    return m.group(1) if m else None


def scan_unity(root: Path) -> dict[str, Any]:
    """Every file under Assets that carries a VGAC export name, plus what the importer left in its inbox."""
    assets = root / "Assets"
    if not assets.is_dir():
        raise SystemExit(f"{root} has no Assets folder: give the Unity project folder")
    found: dict[str, dict[str, Any]] = {}
    requests: dict[str, dict[str, Any]] = {}
    referrers: list[Path] = []
    scripts: dict[str, str] = {}
    code: list[Path] = []
    for dirpath, dirs, files in os.walk(assets):
        here = Path(dirpath)
        if here.name == "_incoming":
            for f in ("vgac_import.done.json", "vgac_import.json"):  # a pending request wins over the last done one
                if f in files:
                    try:
                        req = json.loads(read_text(here / f))
                    except ValueError:
                        continue
                    requests[str(req.get("name"))] = {**req, "pending": f == "vgac_import.json"}
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d != "_Showcase"]
        for f in files:
            p = here / f
            ext = p.suffix.lower()
            if ext in REFERRERS:
                referrers.append(p)
            if ext == ".cs" and not f.startswith("Vgac"):
                code.append(p)
            if f.endswith(".cs.meta"):
                g = GUID.search(read_text(p))
                if g:
                    scripts[g.group(1)] = p.relative_to(root).as_posix()[:-5]
            if ext not in (".fbx", ".prefab"):
                continue
            m = EXPORT_STEM.match(p.stem)
            # Only the asset's own folder counts: <stem>/<stem>.fbx and its prefabs.
            if not m or here.name != m["stem"]:
                continue
            entry = found.setdefault(m["stem"], {"id8": m["id8"], "folders": {}})
            entry["folders"].setdefault(here, []).append(p)
    return {"found": found, "requests": requests, "referrers": referrers, "scripts": scripts, "code": code}


def vgac_index() -> dict[str, list[tuple[dict[str, Any], dict[str, Any]]]]:
    index: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for p in get("/api/projects"):
        for row in get(f"/api/projects/{p['id']}/assets"):
            index.setdefault(row["id"][:8], []).append((p, row))
    return index


def which_version(asset: dict[str, Any], fbx: Path) -> dict[str, Any] | None:
    """The finished Hand off whose FBX is byte for byte the one in the game."""
    want = hashlib.sha256(fbx.read_bytes()).digest()
    for v in reversed((asset.get("stages") or {}).get("export") or []):
        rel = (v.get("files") or {}).get("fbx")
        if not rel:
            continue
        try:
            with urllib.request.urlopen(f"{BASE}/api/library/{urllib.parse.quote(rel)}", timeout=120) as r:
                if hashlib.sha256(r.read()).digest() == want:
                    return v
        except urllib.error.URLError:
            continue
    return None


def used_by(root: Path, scan: dict[str, Any], folder: Path, files: list[Path]) -> list[str]:
    guids = {g for g in (meta_guid(p) for p in files) if g}
    out = []
    for p in scan["referrers"]:
        if folder in p.parents:
            continue
        text = read_text(p)
        if any(g in text for g in guids):
            out.append(p.relative_to(root).as_posix())
    return sorted(out)


def added_scripts(scan: dict[str, Any], files: list[Path]) -> list[str]:
    """Scripts on the VGAC prefabs that VGAC did not put there; a re-import rebuilds the prefab without them."""
    out = set()
    for p in files:
        if p.suffix.lower() != ".prefab":
            continue
        for g in SCRIPT.findall(read_text(p)):
            path = scan["scripts"].get(g)
            if path is None:
                out.add(f"{p.name}: a package or unknown script (guid {g[:8]})")
            elif not path.startswith("Assets/VgacScripts/"):
                out.add(f"{p.name}: {path}")
    return sorted(out)


def landing(project: dict[str, Any], asset: dict[str, Any], name: str) -> str:
    """Where the next import puts this export, from the project's Unity settings (the app's own rule)."""
    s = project.get("unity_settings") or {}
    parts = ["Assets", (s.get("folder") or "VGAC").strip("/")]
    if s.get("by_folder") and asset.get("folder_id"):
        for f in get(f"/api/projects/{project['id']}/folders"):
            if f["id"] == asset["folder_id"]:
                clean = re.sub(r"[^\w .-]", "_", f["name"]).strip(" .")
                reserved = ("editor", "editor default resources", "gizmos", "plugins", "streamingassets", "resources",
                            "con", "prn", "aux", "nul")
                if clean.lower() in reserved or re.match(r"(?i)(com|lpt)[1-9](\.|$)", clean):
                    clean += "_"
                parts.append(clean)
    if s.get("by_type"):
        parts.append(TYPE_FOLDERS.get(asset.get("category") or "", ""))
    return "/".join([p for p in parts if p] + [name])


def newer_than_export(asset: dict[str, Any], export: dict[str, Any]) -> list[str]:
    """Kept steps the Hand off was not built from (changed since)."""
    by_id = {v["id"]: v for vs in (asset.get("stages") or {}).values() for v in vs}
    built_from: set[str] = set()
    v = export
    while v and v["id"] not in built_from:
        built_from.add(v["id"])
        v = by_id.get(v.get("parent_version_id"))
    return [PLAIN[s] for s in STAGES[:-1] if (k := kept(asset, s)) and k["id"] not in built_from]


def cmd_find_in_unity(a: argparse.Namespace) -> None:
    root = Path(a.folder).resolve()
    scan = scan_unity(root)
    projects = get("/api/projects")
    linked = [p for p in projects if same_path(p.get("unity_project_path"), str(root))]
    print("VGAC projects linked to this folder:", "none" if not linked else "")
    for p in linked:
        print(f"  {p['id']}  {p['name']!r}  look={(p.get('style_lock') or {}).get('preset')}  "
              f"platform={p.get('platform_target')}  settings={json.dumps(p.get('unity_settings'))}")
    index = vgac_index()
    print(f"VGAC assets in the game: {len(scan['found'])}")
    seen: set[str] = set()
    code = [(p, read_text(p)) for p in scan["code"]]
    for stem, entry in sorted(scan["found"].items()):
        print(f"\n{stem}")
        for folder, files in entry["folders"].items():
            print(f"  folder: {folder.relative_to(root).as_posix()}  ({', '.join(sorted(p.name[len(stem):] or p.name for p in files))})")
        req = scan["requests"].get(stem)
        if req:
            print(f"  importer record: {'WAITING for Unity' if req['pending'] else 'imported'}, export version "
                  f"{req.get('source_version')}, sent {str(req.get('created_at'))[:16]}")
        matches = index.get(entry["id8"]) or []
        if not matches:
            print("  VGAC: no asset with this id here (made on another PC, or deleted)")
        for project, row in matches:
            seen.add(row["id"])
            asset = get(f"/api/assets/{row['id']}")
            print(f"  VGAC: asset {asset['id']} {asset['name']!r} ({asset['category']}) in project {project['name']!r} {project['id']}")
            ex = kept(asset, "export")
            if not ex:
                print("  state: no kept Hand off (a rebuild is unfinished or was set aside)")
            for folder, files in entry["folders"].items():
                fbx = folder / f"{stem}.fbx"
                if not fbx.is_file() or a.no_hash:
                    continue
                v = which_version(asset, fbx)
                if v is None:
                    print("  game's FBX: matches no Hand off kept in this VGAC")
                elif ex and v["id"] == ex["id"]:
                    print(f"  game's FBX: the kept Hand off ({str(v.get('created_at'))[:10]})")
                else:
                    print(f"  game's FBX: an earlier Hand off {v['id']} ({str(v.get('created_at'))[:10]}), "
                          f"not the kept one")
            if ex and (newer := newer_than_export(asset, ex)):
                print(f"  note: the Hand off was not built from the kept result of {', '.join(newer)}")
        named = [p.relative_to(root).as_posix() for p, text in code if stem in text]
        if named:
            print(f"  named in code: {', '.join(named[:5])}")
        for folder, files in entry["folders"].items():
            uses = used_by(root, scan, folder, files)
            print(f"  used by {len(uses)} file(s)" + (": " + ", ".join(uses[:8]) + (" ..." if len(uses) > 8 else "") if uses else ""))
            for line in added_scripts(scan, files):
                print(f"  LOST ON RE-IMPORT: {line}")
    missing = [(p, r) for pairs in index.values() for p, r in pairs
               if r["id"] not in seen and p["id"] in {x["id"] for x in linked}]
    if missing:
        print(f"\nAssets in the linked project(s) with no files in the game: {len(missing)}")
        for p, r in missing:
            print(f"  {r['id']}  {r['name']!r}  {r['category']}  ({p['name']})")


def wait_job(job_id: str, minutes: float = 30) -> dict[str, Any]:
    deadline = time.time() + minutes * 60
    last = ""
    while True:
        job = get(f"/api/jobs/{job_id}")
        line = f"{job.get('status')} {job.get('message') or ''}"
        if line != last:
            print(time.strftime("%H:%M:%S"), line, flush=True)
            last = line
        if job.get("status") not in ("queued", "running"):
            return job
        if time.time() > deadline:
            raise SystemExit(f"job {job_id} is still {job.get('status')} after {minutes:g} minutes")
        time.sleep(3)


# ---------------------------------------------------------------- commands

def cmd_health(a: argparse.Namespace) -> None:
    h = get("/api/health")
    rows = {"ok": h.get("ok"), "version": h.get("version")}
    for name, inst in (h.get("instances") or {}).items():
        rows[f"card {name}"] = {k: inst.get(k) for k in ("gpu", "url", "reachable", "enabled", "stale") if k in inst}
    for k in ("queues", "queue", "host", "ram"):
        if k in h:
            rows[k] = h[k]
    out(rows)


def cmd_setup(a: argparse.Namespace) -> None:
    s = get("/api/setup" + ("?refresh=1" if a.refresh else ""))
    print("summary:", json.dumps(s.get("summary")))
    if not a.all:
        print(f"({sum(1 for i in s.get('items') or [] if i.get('state') == 'ok')} checks ok; --all lists them)")
    for it in s.get("items") or []:
        if a.all or it.get("state") in ("fail", "warn"):
            print(f"- [{it.get('state')}] {it.get('label')}: {it.get('detail') or ''}" + (f"  FIX: {it['fix']}" if it.get("fix") else ""))


def cmd_looks(a: argparse.Namespace) -> None:
    print("Looks (pass the id as --look):")
    for p in get("/api/style-presets"):
        print(f"  {p['id']:14} {p['label']:18} e.g. {p.get('example_prompt', '')}")
    print("Platforms (--platform):")
    for p in get("/api/platforms"):
        print(f"  {p['id']:14} {p['label']:18} characters {p.get('triangles_character')} tris, props {p.get('triangles_prop')} tris, textures {p.get('texture')} px")
    print("Categories (--category):")
    for c in get("/api/categories"):
        rig = "skeleton" if c.get("rig_engine") not in (None, "none") else "no skeleton"
        skips = f", skips {','.join(c['skips'])}" if c.get("skips") else ""
        still = ", still unless make_it_move" if c.get("moves_by_default") is False else ""
        print(f"  {c['id']:17} {c['label']:28} {rig}, default size {c.get('size_m')} m{skips}{still}")


def cmd_projects(a: argparse.Namespace) -> None:
    want = os.path.normcase(os.path.normpath(a.unity)) if a.unity else None
    for p in get("/api/projects"):
        if want and os.path.normcase(os.path.normpath(p.get("unity_project_path") or "")) != want:
            continue
        lock = p.get("style_lock") or {}
        print(f"{p['id']}  {p['name']!r}  look={lock.get('preset')}  platform={p.get('platform_target')}  "
              f"assets={p.get('asset_count')}  unity={p.get('unity_project_path')}")


def cmd_assets(a: argparse.Namespace) -> None:
    for row in get(f"/api/projects/{a.project}/assets"):
        asset = get(f"/api/assets/{row['id']}")
        done = [st for st in STAGES if kept(asset, st)]
        ap = (asset.get("autopilot") or {}).get("status")
        line = f"{asset['id']}  {asset['name']!r}  {asset['category']}  kept={','.join(done) or '-'}  autopilot={ap}"
        ex = kept(asset, "export")
        if ex and ex.get("status") == "done":
            m = ex.get("metrics") or {}
            imp = m.get("unity_project_import") or {}
            state = imp.get("state") or {True: "imported", False: "failed"}.get(imp.get("ok"), "not sent")
            n = sum(1 for s in done for c in failed_checks(kept(asset, s)) if not c.get("note"))
            line += f"  handoff={str(ex.get('created_at'))[:10]}  unity={state}  failed_checks={n}"
        print(line)


def cmd_item_check(a: argparse.Namespace) -> None:
    r = post("/api/items/detect", {"prompt": a.prompt, "category": a.category})
    found = [{k: i.get(k) for k in ("type", "label", "phrase", "socket")} for i in r.get("items") or []]
    out({"recognised_items": found, "worn": r.get("worn"),
         "note": "Recognised items are made as separate assets and put in the hand. Anything carried that is NOT listed "
                 "here stays in the picture and is fused into the body: take it out of the prompt and make it another way."})


def _pinned(given: str | None) -> str:
    """The project to use: the one AOS pinned for this game when it pinned one, else the one given."""
    if LOCKED and not SETUP:
        if given and given != LOCKED:
            raise SystemExit(f"this game's VGAC project is {LOCKED} (set by AOS); every asset goes in it. "
                             f"Use --project {LOCKED} or leave --project out.")
        return LOCKED
    if not given:
        raise SystemExit("give --project <id> (vgac.py projects lists them)")
    return given


def _no_project_changes(what: str) -> None:
    if LOCKED and not SETUP:
        raise SystemExit(f"{what} is refused: AOS keeps this game on one VGAC project ({LOCKED}) with fixed Unity "
                         "settings, so assets land in the same folders every time. Make assets in it with "
                         "make --folder <folder>; if its settings look wrong, say so in your report.")


def _folders(pid: str) -> list[dict[str, Any]]:
    return get(f"/api/projects/{pid}/folders") or []


def _folder_id(pid: str, name: str, create: bool = False) -> str:
    """The id of the project's folder with this name (case ignored); made first when create is set."""
    rows = _folders(pid)
    for f in rows:
        if f["name"].lower() == name.strip().lower():
            return f["id"]
    if not create:
        names = ", ".join(f["name"] for f in rows) or "(none yet)"
        raise SystemExit(f"the project has no folder {name!r}; its folders: {names}. Use one of them, or add "
                         f"--new-folder when none fits (and say why in your report).")
    return post(f"/api/projects/{pid}/folders", {"name": name.strip()})["id"]


def cmd_folders(a: argparse.Namespace) -> None:
    pid = _pinned(a.project)
    for name in a.add or []:
        fid = _folder_id(pid, name, create=True)
        print(f"folder {fid} {name!r} ready")
    proj = get(f"/api/projects/{pid}")
    s = proj.get("unity_settings") or {}
    root = "Assets/" + (s.get("folder") or "VGAC").strip("/")
    print(f"project {pid} {proj['name']!r}  unity={proj.get('unity_project_path')}  lands under {root}"
          f"{'/<folder>' if s.get('by_folder') else ''}{'/<type>' if s.get('by_type') else ''}/<Name>_<id8>")
    if not s.get("by_folder"):
        print("  by-folder is off: the folders below sort assets in the VGAC window only, not in Unity")
    for f in _folders(pid):
        print(f"  {f['name']:24} assets={f.get('asset_count', '?')}")


def cmd_asset_folder(a: argparse.Namespace) -> None:
    asset = get(f"/api/assets/{a.asset}")
    pid = _pinned(asset["project_id"])          # under AOS, only the game's own project's assets
    fid = None if a.folder.lower() in ("", "none") else _folder_id(pid, a.folder, create=a.new_folder)
    call("PUT", f"/api/assets/{a.asset}", {"folder_id": fid})
    proj = get(f"/api/projects/{pid}")
    asset = get(f"/api/assets/{a.asset}")
    ex = kept(asset, "export")
    name = ({**((ex or {}).get("params") or {}), **((ex or {}).get("resolved") or {})}).get("export_name") \
        or f"<Name>_{a.asset[:8]}"
    print(f"asset {a.asset} now in folder {a.folder!r}; its next import lands at {landing(proj, asset, name)}")
    print("Files the game already holds stay where they are: move the Unity folder (with its .meta) to that "
          "place in Unity or with git mv, or a re-import makes a second copy.")


def _unity_settings(a: argparse.Namespace) -> dict[str, Any] | None:
    s: dict[str, Any] = {}
    if a.unity_folder:
        s["folder"] = a.unity_folder
    for key, value in (("by_type", a.by_type), ("by_folder", a.by_folder), ("preview_scene", a.showcase)):
        if value is not None:
            s[key] = value
    return s or None


def cmd_project_create(a: argparse.Namespace) -> None:
    _no_project_changes("project-create")
    presets = {p["id"]: p for p in get("/api/style-presets")}
    if a.look not in presets:
        raise SystemExit(f"unknown look {a.look!r}; one of {', '.join(presets)}")
    lock = dict(presets[a.look]["style_lock"])
    lock["preset"] = a.look
    if a.rule:
        lock["rules"] = [{"scope": "all", "add": r, "avoid": ""} for r in a.rule]
    body: dict[str, Any] = {"name": a.name, "style_lock": lock, "platform_target": a.platform}
    if a.unity:
        body["unity_project_path"] = a.unity
    us = _unity_settings(a)
    if us:
        body["unity_settings"] = us
    p = post("/api/projects", body)
    print(f"project {p['id']} {p['name']!r} look={a.look} platform={p.get('platform_target')} unity={p.get('unity_project_path')}")


def cmd_project_unity(a: argparse.Namespace) -> None:
    _no_project_changes("project-unity")
    body: dict[str, Any] = {}
    if a.unlink:
        body["unity_project_path"] = ""
    elif a.unity:
        body["unity_project_path"] = a.unity
    us = _unity_settings(a)
    if us:
        cur = get(f"/api/projects/{a.project}").get("unity_settings") or {}
        body["unity_settings"] = {**cur, **us}
    if not body:
        raise SystemExit("nothing to change: give --unity or --unlink, and/or --unity-folder/--by-type/--by-folder/--showcase (each has a --no- form)")
    p = call("PUT", f"/api/projects/{a.project}", body)
    print(f"project {p['id']} unity={p.get('unity_project_path')} settings={json.dumps(p.get('unity_settings'))}")


def cmd_make(a: argparse.Namespace) -> None:
    a.project = _pinned(a.project)
    proj = get(f"/api/projects/{a.project}")
    folder_id = None
    if a.folder:
        folder_id = _folder_id(a.project, a.folder, create=a.new_folder and not a.dry_run)
    elif (proj.get("unity_settings") or {}).get("by_folder") and _folders(a.project):
        names = ", ".join(f["name"] for f in _folders(a.project))
        if LOCKED and not SETUP:
            raise SystemExit(f"give --folder: this game's assets land in Unity by folder. One of: {names}")
        print(f"note: no --folder, so this asset lands loose in the project's Unity folder (folders: {names})",
              file=sys.stderr)
    look = (proj.get("style_lock") or {}).get("preset") or "painted"
    body: dict[str, Any] = {"name": a.name, "category": a.category, "style_preset": look,
                            "prompt": a.prompt or "", "platform_target": a.platform or proj.get("platform_target")}
    if a.image:
        body["image"] = data_url(a.image)
    if a.make_it_move is not None:
        body["make_it_move"] = a.make_it_move
    if a.items:
        body["items"] = a.items
    if a.size:
        body["size"] = {"size_m": a.size, **({"axis": a.size_axis} if a.size_axis else {})}
    if a.movement:
        body["movement"] = a.movement
    if a.parts:
        body["parts"] = json.loads(a.parts)
    if folder_id:
        body["folder_id"] = folder_id
    if a.dry_run:
        shown = dict(body)
        if "image" in shown:
            shown["image"] = shown["image"][:40] + "..."
        ap_body: dict[str, Any] = {"until_stage": a.until, "stop_on": a.stop_on}
        if a.stage_params:
            ap_body["stage_params"] = json.loads(a.stage_params)
        cats = {c["id"] for c in get("/api/categories")}
        if a.category not in cats:
            raise SystemExit(f"unknown category {a.category!r}; one of {', '.join(sorted(cats))}")
        out({"project": proj["name"], "1 POST": f"/api/projects/{a.project}/assets", "body": shown,
             "2 POST": None if a.no_build else "/api/assets/<new id>/autopilot", "autopilot_body": None if a.no_build else ap_body,
             "note": "items left out means 'separate' (carried items the app recognises become their own assets)"})
        return
    asset = post(f"/api/projects/{a.project}/assets", body)
    print(f"asset {asset['id']} {asset['name']!r} ({a.category}, look {look}"
          f"{', folder ' + a.folder if a.folder else ''})")
    if a.no_build:
        return
    ap: dict[str, Any] = {"until_stage": a.until, "stop_on": a.stop_on}
    if a.stage_params:
        ap["stage_params"] = json.loads(a.stage_params)
    st = post(f"/api/assets/{asset['id']}/autopilot", ap)
    print(f"autopilot {st.get('status')} at {st.get('stage')}; follow with: vgac.py wait {asset['id']}")


def _status(asset_id: str) -> dict[str, Any]:
    asset = get(f"/api/assets/{asset_id}")
    ap = asset.get("autopilot") or {}
    rows = []
    for s in STAGES:
        v = kept(asset, s) or newest(asset, s)
        if v is None:
            continue
        rows.append({"step": PLAIN[s], "stage": s, "version": v["id"], "status": v.get("status"),
                     "kept": bool(v.get("selected")), "error": v.get("error"), "failed_checks": failed_checks(v)})
    return {"asset": asset["id"], "name": asset["name"], "category": asset["category"],
            "autopilot": {k: ap.get(k) for k in ("status", "stage", "reason", "stages_done", "until_stage", "stop_on") if ap.get(k) is not None},
            "steps": rows}


def cmd_status(a: argparse.Namespace) -> None:
    out(_status(a.asset))


def cmd_wait(a: argparse.Namespace) -> None:
    pending = list(a.asset)
    deadline = time.time() + a.timeout * 60
    last: dict[str, str] = {}
    while pending and time.time() < deadline:
        for aid in list(pending):
            asset = get(f"/api/assets/{aid}")
            ap = asset.get("autopilot") or {}
            status, stage = ap.get("status"), ap.get("stage")
            job = None
            if ap.get("job_id"):
                try:
                    job = get(f"/api/jobs/{ap['job_id']}")
                except ApiError:
                    job = None
            line = f"{asset['name']}: {status} {PLAIN.get(stage or '', stage or '')}"
            if job:
                line += f" {int(100 * (job.get('progress') or 0))}% {job.get('message') or ''}"
            if line != last.get(aid):
                print(time.strftime("%H:%M:%S"), line, flush=True)
                last[aid] = line
            if status in ("done", "paused", "error", "idle"):
                if ap.get("reason"):
                    print("   reason:", ap["reason"], flush=True)
                pending.remove(aid)
        if pending:
            time.sleep(a.every)
    if pending:
        print("still running after the time limit:", ", ".join(pending))
        sys.exit(2)


def cmd_resume(a: argparse.Namespace) -> None:
    body: dict[str, Any] = {}
    if a.fix_stage:
        fix: dict[str, Any] = {"stage": a.fix_stage, "params": json.loads(a.fix_params or "{}")}
        if a.instruction:
            fix.update(op="refine", instruction=a.instruction)
        body["fix"] = fix
    out(post(f"/api/assets/{a.asset}/autopilot", body))


def cmd_redo(a: argparse.Namespace) -> None:
    body: dict[str, Any] = {"from_stage": a.from_stage, "until_stage": a.until}
    if a.params:
        body["stage_params"] = {a.from_stage: json.loads(a.params)}
    out(post(f"/api/assets/{a.asset}/autopilot", body))


def cmd_result(a: argparse.Namespace) -> None:
    asset = get(f"/api/assets/{a.asset}")
    v = kept(asset, "export") or newest(asset, "export")
    if not v or v.get("status") != "done":
        raise SystemExit("no finished Hand off (export) yet: " + json.dumps(_status(a.asset)["autopilot"]))
    m = v.get("metrics") or {}
    out({"export_version": v["id"], "delivered_to": m.get("delivered_to"),
         "delivered_files": m.get("delivered_files"),
         "unity_project_import": m.get("unity_project_import"),
         "unity_howto": m.get("unity_howto"), "clips": m.get("clips"), "dims_m": m.get("dims"),
         "failed_checks": failed_checks(v)})


def cmd_resend(a: argparse.Namespace) -> None:
    asset = get(f"/api/assets/{a.asset}")
    project = get(f"/api/projects/{asset['project_id']}")
    root = project.get("unity_project_path")
    if not root:
        raise SystemExit("this VGAC project has no Unity project: vgac.py project-unity <project> --unity <folder>")
    v = kept(asset, "export")
    if not v or v.get("status") != "done":
        raise SystemExit("no kept, finished Hand off: vgac.py redo <asset> --from export")
    name = ({**(v.get("params") or {}), **(v.get("resolved") or {})}).get("export_name")
    if not name or not (v.get("files") or {}).get("fbx"):
        raise SystemExit("this Hand off has no FBX to import (a material, or fbx was left out of formats)")
    scan = scan_unity(Path(root))
    target = landing(project, asset, name)
    print(f"project:  {root}\nexport:   {v['id']} ({str(v.get('created_at'))[:10]})\nlands in: {target}")
    stop = []
    held = {stem: e for stem, e in scan["found"].items() if e["id8"] == asset["id"][:8]}
    if not held:
        print("in game:  not there yet (first import)")
    for stem, e in held.items():
        for folder, files in e["folders"].items():
            rel = folder.relative_to(root).as_posix()
            uses = used_by(Path(root), scan, folder, files)
            print(f"in game:  {rel}, used by {len(uses)} file(s)")
            if rel.lower() != target.lower():
                stop.append(f"{rel} would stay as it is and a second copy would appear at {target}; the game's "
                            "references stay on the old copy (the asset or its folder was renamed, or the Unity "
                            "folder settings changed)")
            else:
                stop += [f"re-import rebuilds the prefab without {line}" for line in added_scripts(scan, files)]
    newer = newer_than_export(asset, v)
    if newer:
        stop.append(f"the Hand off was not built from the kept {', '.join(newer)}: vgac.py redo <asset> --from export")
    for line in stop:
        print("CHECK:", line)
    if a.dry_run:
        return
    if stop and not a.force:
        raise SystemExit("not sent. Settle each CHECK line, or pass --force to send anyway.")
    job = wait_job(post(f"/api/versions/{v['id']}/send-to-unity")["id"])
    asset = get(f"/api/assets/{a.asset}")
    got = next(x for x in asset["stages"]["export"] if x["id"] == v["id"])
    out({"job": job.get("status"), "error": job.get("error"), "unity_project_import": (got.get("metrics") or {}).get("unity_project_import")})
    if job.get("status") != "done":
        sys.exit(1)


def cmd_adjust(a: argparse.Namespace) -> None:
    asset = get(f"/api/assets/{a.asset}")
    parent = kept(asset, a.stage)
    if not parent:
        raise SystemExit(f"no kept {a.stage} version")
    r = post(f"/api/versions/{parent['id']}/adjust", {"params": json.loads(a.params)})
    version = r["version"]["id"]
    if wait_job(r["job"]["id"], 60).get("status") != "done":
        raise SystemExit(f"the new version {version} failed; the earlier one is still kept")
    post(f"/api/versions/{version}/select")
    print(f"kept {a.stage} version {version} (was {parent['id']}; POST /api/versions/{parent['id']}/select goes back)")
    nxt = "vgac.py resume <asset>  (rebuilds the skeleton and Hand off)" if a.stage == "prep" else "vgac.py redo <asset> --from export"
    print("next:", nxt)


def cmd_moves(a: argparse.Namespace) -> None:
    if a.add or a.remove:
        r = post(f"/api/assets/{a.asset}/moves", {"add": a.add or [], "remove": a.remove or []})
        if wait_job(r["job"]["id"]).get("status") != "done":
            raise SystemExit("the moves could not be made; the earlier skeleton is still kept")
        print("done. next: vgac.py redo <asset> --from export  (puts them in the Animator and imports into Unity)")
    m = get(f"/api/assets/{a.asset}/moves")
    if not m.get("can_add"):
        print(m.get("reason"), "creature moves:", ", ".join(m.get("instead") or []))
        return
    print("moves:", ", ".join(x["name"] for x in m.get("moves") or []))
    if a.library:
        for c in get("/api/moves/library")["clips"]:
            print(f"  {c['id']:34} {c['label']}{' (loops)' if c.get('loop') else ''}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health").set_defaults(fn=cmd_health)
    s = sub.add_parser("setup"); s.add_argument("--all", action="store_true"); s.add_argument("--refresh", action="store_true"); s.set_defaults(fn=cmd_setup)
    sub.add_parser("looks").set_defaults(fn=cmd_looks)
    s = sub.add_parser("projects"); s.add_argument("--unity", help="only projects tied to this Unity project folder"); s.set_defaults(fn=cmd_projects)
    s = sub.add_parser("assets"); s.add_argument("project"); s.set_defaults(fn=cmd_assets)
    s = sub.add_parser("item-check"); s.add_argument("--category", required=True); s.add_argument("--prompt", required=True); s.set_defaults(fn=cmd_item_check)

    def unity_opts(p: argparse.ArgumentParser) -> None:
        p.add_argument("--unity", help="Unity project folder (the one holding Assets and ProjectSettings)")
        p.add_argument("--unity-folder", help="folder under Assets, default VGAC (e.g. Art/Characters)")
        p.add_argument("--by-type", action=argparse.BooleanOptionalAction, help="subfolder per type: Characters, Creatures, Props, Vehicles, Environment")
        p.add_argument("--by-folder", action=argparse.BooleanOptionalAction, help="subfolder named after the asset's folder in the VGAC project")
        p.add_argument("--showcase", action=argparse.BooleanOptionalAction, help="the preview scene in Assets/VGAC/_Showcase")

    s = sub.add_parser("project-create"); s.add_argument("--name", required=True); s.add_argument("--look", required=True)
    s.add_argument("--platform", default="pc_mid", help="mobile_low | pc_mid | high")
    s.add_argument("--rule", action="append", help="words added to every asset's picture prompt (repeatable)")
    unity_opts(s); s.set_defaults(fn=cmd_project_create)
    s = sub.add_parser("folders"); s.add_argument("project", nargs="?"); s.add_argument("--add", nargs="+", help="make these folders")
    s.set_defaults(fn=cmd_folders)
    s = sub.add_parser("asset-folder"); s.add_argument("asset"); s.add_argument("--folder", required=True, help="folder name, or none")
    s.add_argument("--new-folder", action="store_true"); s.set_defaults(fn=cmd_asset_folder)
    s = sub.add_parser("project-unity"); s.add_argument("project"); unity_opts(s)
    s.add_argument("--unlink", action="store_true", help="no Unity project: later builds are not imported anywhere")
    s.set_defaults(fn=cmd_project_unity)

    s = sub.add_parser("make")
    s.add_argument("--project", help="the VGAC project (under AOS: the game's own, the default)")
    s.add_argument("--name", required=True); s.add_argument("--category", required=True)
    s.add_argument("--folder", help="the project folder to put it in (with by-folder on, its Unity subfolder)")
    s.add_argument("--new-folder", action="store_true", help="make --folder first when the project has none by that name")
    s.add_argument("--prompt", default=""); s.add_argument("--image", help="start from this picture (PNG/JPEG/WebP)")
    s.add_argument("--platform", help="override the project's platform for this asset (rarely right)")
    s.add_argument("--make-it-move", dest="make_it_move", action="store_true", default=None)
    s.add_argument("--still", dest="make_it_move", action="store_false", help="no skeleton or moves")
    s.add_argument("--items", choices=["separate", "keep"], help="separate: carried items become their own assets, attached to sockets")
    s.add_argument("--size", type=float, help="real size in metres"); s.add_argument("--size-axis", choices=["height", "horizontal", "longest"], help="which way --size is measured; default the category's")
    s.add_argument("--movement", nargs="+", help="vehicles: wheels tracks hover jets legs rails water wings rotors none")
    s.add_argument("--parts", help='JSON list, e.g. [{"name":"lid","kind":"separate"}]')
    s.add_argument("--stage-params", help='JSON {stage: {param: value}} for each step\'s first build')
    s.add_argument("--until", default="export"); s.add_argument("--stop-on", default="block", choices=["block", "warn", "never"])
    s.add_argument("--no-build", action="store_true"); s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_make)

    s = sub.add_parser("status"); s.add_argument("asset"); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("wait"); s.add_argument("asset", nargs="+")
    s.add_argument("--every", type=float, default=20); s.add_argument("--timeout", type=float, default=90, help="minutes")
    s.set_defaults(fn=cmd_wait)
    s = sub.add_parser("resume"); s.add_argument("asset"); s.add_argument("--fix-stage"); s.add_argument("--fix-params")
    s.add_argument("--instruction", help="a refine instruction (picture steps)"); s.set_defaults(fn=cmd_resume)
    s = sub.add_parser("redo"); s.add_argument("asset"); s.add_argument("--from", dest="from_stage", required=True, choices=STAGES)
    s.add_argument("--params", help="JSON settings for that step")
    s.add_argument("--until", default="export", choices=STAGES, help="stop after this step (before Hand off imports into Unity)")
    s.set_defaults(fn=cmd_redo)
    s = sub.add_parser("result"); s.add_argument("asset"); s.set_defaults(fn=cmd_result)
    s = sub.add_parser("resend", aliases=["send-to-unity"]); s.add_argument("asset")
    s.add_argument("--dry-run", action="store_true"); s.add_argument("--force", action="store_true"); s.set_defaults(fn=cmd_resend)
    s = sub.add_parser("find-in-unity"); s.add_argument("folder")
    s.add_argument("--no-hash", action="store_true", help="skip matching the game's FBX files to Hand off versions")
    s.set_defaults(fn=cmd_find_in_unity)
    s = sub.add_parser("adjust"); s.add_argument("asset"); s.add_argument("--stage", required=True, choices=["prep", "rig"])
    s.add_argument("--params", required=True, help="JSON settings"); s.set_defaults(fn=cmd_adjust)
    s = sub.add_parser("moves"); s.add_argument("asset"); s.add_argument("--add", nargs="+"); s.add_argument("--remove", nargs="+")
    s.add_argument("--library", action="store_true", help="also list every clip id"); s.set_defaults(fn=cmd_moves)

    a = ap.parse_args()
    try:
        a.fn(a)
    except ApiError as e:
        print("ERROR:", e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
