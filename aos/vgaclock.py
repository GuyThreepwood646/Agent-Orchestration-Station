"""The locked look in VGAC (VgacLockMixin, mixed into LookMixin). Once a locked docs/look/style.json is in the
repository, the wizard's tick makes the game's VGAC project with that look and pins it with the engine's
set_vgac_project. A pinned project with another look is never changed: the lock refuses, because assets already
made keep the old look. VGAC not answering never stops the lock; the tick tries again. Standard library only."""
import json
import os
import re
import time

from . import git_ops, stylerecord

RETRY_SECONDS = 60
STATE, MADE, ERROR = "vgac_look:state", "vgac_look:made", "vgac_look:error"
CHANGING = "vgac_look:changing"        # the committed look, once another was refused: never made again by itself
FOLDERS = ("VGAC", "Art/Generated")     # under Assets, without an art folder: the first git does not ignore
ART_NAMES = ("art", "models", "prefabs")    # the game's art folder, the best kind of name first
# Not art folders, and never category folders: VGAC's own, Unity's special ones and folders of parts.
NOT_ART = {"vgac", "vgacscripts", "vgacshaders", "editor", "plugins", "resources", "textmesh pro", "generated",
           "materials", "textures", "shaders", "scripts", "animations"}
ERRORS = (OSError, ValueError, KeyError, TypeError)


def _same_key(lock):
    """What makes two style locks the same look, as text. VGAC collapses spaces in rules; the painter and its
    add-ons are not part of the comparison."""
    words = lambda s: " ".join(str(s or "").split())  # noqa: E731
    lock = lock or {}
    return json.dumps([lock.get("preset") or lock.get("based_on") or "", words(lock.get("prompt_block")),
                       sorted(str(h).lower() for h in lock.get("palette") or []), words(lock.get("negative")),
                       sorted([r.get("scope") or "all", words(r.get("add")), words(r.get("avoid"))]
                              for r in lock.get("rules") or [])])


class VgacLockMixin:
    def _vgac_look_record(self):
        """The repository's locked style record, when VGAC makes art for it; else None."""
        path = os.path.join(self.repo, *stylerecord.RECORD.split("/"))
        if not os.path.isfile(path):
            return None
        try:
            record = stylerecord.load(path)
        except stylerecord.StyleError:
            return None
        if not record.get("approved") or stylerecord.check(record)[0] or "vgac" not in record.get("makers", ["vgac"]):
            return None
        return record

    def vgac_look_check(self, record):
        """At lock time: ValueError when the pinned VGAC project has another look than this record."""
        if "vgac" not in record.get("makers", ["vgac"]):
            return
        pinned = self.vgac_project()
        if not pinned:
            if self.store.kv_get(CHANGING) == _same_key(stylerecord.vgac_lock(record)):
                self.store.kv_set(CHANGING, "")             # the change was given up: the old look again
            return
        try:
            have = self._vgac_call("GET", f"/api/projects/{pinned['id']}")["style_lock"]
        except ERRORS:
            made = json.loads(self.store.kv_get(MADE) or "{}")
            if made.get("pid") != pinned["id"]:
                return                      # it cannot be compared now; the tick compares it later
            have = made["lock"]
        if _same_key(have) != _same_key(stylerecord.vgac_lock(record)):
            old = self._vgac_look_record()      # clearing the project must not bring the old look straight back
            self.store.kv_set(CHANGING, _same_key(stylerecord.vgac_lock(old)) if old else "")
            raise ValueError(f"The look cannot be locked: {self._vgac_look_refusal(pinned)}")

    def _vgac_look_refusal(self, pinned):
        return (f"the game's VGAC project {pinned.get('name')!r} has another look. Assets already made keep the old "
                "look, so a change of look needs a new VGAC project: clear the game's VGAC project in Settings, "
                "then approve the look again and AOS makes the new one.")

    def vgac_lock_tick(self):
        """From the wizard's tick: make and pin the project for the locked look, once. Safe to run often."""
        if not self.cfg.trusted:
            return
        record = self._vgac_look_record()
        if not record:
            return
        want, pinned = stylerecord.vgac_lock(record), self.vgac_project()
        key = _same_key(want)
        state = json.loads(self.store.kv_get(STATE) or "{}")
        if pinned and state == {"key": key, "pid": pinned["id"]} or not pinned and self.store.kv_get(CHANGING) == key:
            return
        tried = (key, pinned.get("id"))
        last = self.__dict__.get("_vgac_look_tried")
        if last and last[1] == tried and time.time() - last[0] < RETRY_SECONDS:
            return
        self.__dict__["_vgac_look_tried"] = (time.time(), tried)
        try:
            if pinned:
                pid = pinned["id"]
                if _same_key(self._vgac_call("GET", f"/api/projects/{pid}")["style_lock"]) != key:
                    self.log("error", f"VGAC keeps the old look: {self._vgac_look_refusal(pinned)}")
            else:
                pid = self._vgac_look_make(record, want)
            self.store.kv_set(STATE, json.dumps({"key": key, "pid": pid}))
            self.store.kv_set(ERROR, "")
        except ERRORS as e:
            why = str(e)
            if hasattr(e, "read"):              # VGAC's own words for a refused request
                why += " " + e.read().decode("utf-8", "replace")[:300]
            if why != self.store.kv_get(ERROR):
                self.store.kv_set(ERROR, why)
                self.log("error", f"The locked look is not in VGAC yet, AOS tries again: {why}")

    def _vgac_look_make(self, record, want):
        """Make the VGAC project (or take up one that already is this game's, with this look) and pin it."""
        preset = next(p["style_lock"] for p in self._vgac_call("GET", "/api/style-presets")
                      if p["id"] == want["preset"])
        lock = dict(want, model=preset.get("model"), loras=preset.get("loras") or [])
        unity_rel = self.tools.unity_project() or ""
        unity = os.path.normpath(os.path.join(self.repo, unity_rel))
        linked = all(os.path.isdir(os.path.join(unity, d)) for d in ("Assets", "ProjectSettings"))
        name = (record.get("name") or os.path.basename(os.path.normpath(self.repo)))[:200]
        art, categories = self._vgac_look_art(unity_rel)
        pid = None
        for p in self._vgac_call("GET", "/api/projects") or []:     # an answer lost last time, not a second one
            path = p.get("unity_project_path") or ""
            ours = os.path.normcase(os.path.normpath(path)) == self._vgac_unity_abs() if path else p.get("name") == name
            if ours and _same_key(p.get("style_lock")) == _same_key(lock):
                pid = p["id"]
                break
        if not pid:
            body = {"name": name, "style_lock": lock, "platform_target": "pc_mid",
                    "unity_settings": {"folder": art or self._vgac_look_folder(unity_rel), "by_folder": True,
                                       "by_type": False}}
            if linked:                                  # else the engine links it once the Unity project exists
                body["unity_project_path"] = unity
            pid = self._vgac_call("POST", "/api/projects", body)["id"]
        self._vgac_look_folders(pid, categories)
        self.store.kv_set(MADE, json.dumps({"pid": pid, "lock": lock}))
        self.set_vgac_project(pid, set_by="the locked look")
        self.store.kv_set("vgac:setup_item", "")        # no vgac item has a project to set up any more
        self.log("item", f"The locked look is the game's VGAC project {name!r}")
        unscoped = [k for k in record["shapes"] if not stylerecord.shape_scopes(k)]
        if unscoped:
            self.log("item", f"VGAC got no rule for these shapes (no asset type by that name): {', '.join(unscoped)}")
        return pid

    def _vgac_look_folder(self, unity_rel):
        return next((f for f in FOLDERS if not self._vgac_look_ignored(unity_rel, f)), FOLDERS[0])

    def _vgac_look_ignored(self, unity_rel, folder):
        path = "/".join(x for x in (unity_rel.strip("/\\").replace("\\", "/"), "Assets", folder, "x") if x)
        return git_ops.git(self.repo, "check-ignore", "-q", "--", path, check=False).returncode == 0

    def _vgac_look_art(self, unity_rel):
        """The game's own art folder under Assets and the category folders in it, or (None, []) without one."""
        found = [(kind, -len(dirs), rel.count("/"), rel, dirs) for kind, rel, dirs in self._vgac_art_dirs(unity_rel)]
        best = min(found, default=None)
        return (best[3], [d for d in best[4] if len(d) <= 60]) if best else (None, [])

    def _vgac_art_dirs(self, unity_rel):
        """(rank of its name in ART_NAMES, path under Assets, its folders) for each art folder of the game, in walk
        order. Used for the project's folder (_vgac_look_art) and the folders a setup session is shown."""
        assets = os.path.join(self.repo, unity_rel, "Assets")
        for root, dirs, _ in os.walk(assets):
            rel = os.path.relpath(root, assets).replace(os.sep, "/")
            dirs[:] = sorted(d for d in dirs if not d.startswith((".", "_")) and d.lower() not in NOT_ART
                             and not re.search(r"_[0-9a-f]{8}$", d))     # not an asset VGAC made
            words = [w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+", os.path.basename(root))]
            kind = next((i for i, n in enumerate(ART_NAMES) if n in words), None)
            if rel != "." and kind is not None and not self._vgac_look_ignored(unity_rel, rel):
                yield kind, rel, list(dirs)
            if rel.count("/") >= 2:
                dirs[:] = []

    def _vgac_look_folders(self, pid, names):
        """Add the category folders the project does not have yet. A refusal is one log line, never a stop."""
        if not names:
            return
        try:
            have = {f["name"].lower() for f in self._vgac_call("GET", f"/api/projects/{pid}/folders") or []}
            for name in names:
                if name.lower() not in have:
                    self._vgac_call("POST", f"/api/projects/{pid}/folders", {"name": name})
        except ERRORS as e:
            self.log("error", f"VGAC did not take the game's category folders: {e}")

    def vgac_look_wait(self):
        """For the engine's _vgac_project_wait: why a vgac item must not set up a project of its own yet, or ""."""
        if self.vgac_project() or not self._vgac_look_record():
            return ""
        why = self.store.kv_get(ERROR)
        return "waiting for AOS to make the game's VGAC project from the locked look" + (f" (last try: {why})" if why
                                                                                        else "")
