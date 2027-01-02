"""The owner's verdicts in the 3D review tab, and the models that reach the tab (aos/modelreview.py).

Every model a building attempt made (any task type) or a vgac attempt made is published there. Nothing waits on
the owner's verdict: work goes on as if the model were good. A Fix or a Rethink goes back to the item that made
that version, or becomes a new item when that one is closed. Approve is the owner's last word on the version and
starts nothing."""
import hashlib
import json
import os
import queue
import shutil
import threading
import uuid

from . import assetreview, consistency, geom, git_ops, judgements, modelreview, rounds, shots, verdicts

OWNER_KIND = "owner"                    # a send-back the owner asked for: same tier, no round used, nobody consulted
MODEL_EXT = (".glb", ".gltf", ".fbx", ".obj")           # best first, when one model is saved in several
BESIDE = (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".webp", ".mtl", ".bin")       # what a model may refer to
ART_TYPES = ("asset-3d", "vgac", "art-2d")             # whose verdicts are kept, and whose briefs get them
PICTURE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
MAX_MODELS = 20                         # published from one attempt
# By the latest attempt's status: sent back now, or told before it starts, or followed by an item of its own.
SEND = ("review", "ready", "reported", "failed", "no_changes", "conflict", "test_failed", "sent_back")
TELL = ("queued", "proposed")
AFTER = ("running", "needs_input", "waiting_vgac", "merging")
_SENDING = threading.Lock()             # a double tap arrives on two server threads
_JOBS = queue.Queue()
_WORKER = None


def _convert_all():
    while True:
        job = _JOBS.get()
        try:
            job()
        except Exception:                                            # noqa: BLE001 (the engine may have stopped)
            pass
        finally:
            _JOBS.task_done()


def _background(job):
    """Run job on the one background thread, after the jobs before it."""
    global _WORKER
    with _SENDING:
        if not _WORKER:
            _WORKER = threading.Thread(target=_convert_all, name="model-convert", daemon=True)
            _WORKER.start()
    _JOBS.put(job)


def wait_for_conversions():
    _JOBS.join()


def _hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _copy_beside(src, folder):
    """A copy of the model with the files next to it that it may refer to: the worktree it came from is freed
    before a conversion runs, and Blender writes a model's embedded textures out beside the file it reads."""
    here = os.path.dirname(src)
    os.makedirs(folder, exist_ok=True)
    shutil.copy2(src, folder)
    for base, dirs, files in os.walk(here):
        deeper = os.path.relpath(base, here)
        if deeper != ".":
            dirs[:] = []                                   # one folder down: textures/, <name>.fbm/
        for n in files:
            if n.lower().endswith(BESIDE):
                os.makedirs(os.path.join(folder, deeper), exist_ok=True)
                shutil.copy2(os.path.join(base, n), os.path.join(folder, deeper, n))
    return os.path.join(folder, os.path.basename(src))


class ModelWorkMixin:
    # ------------------------------------------------------------------ publishing
    def publish_model(self, item, path, name, critic=None):
        """Put the model at path in the review tab as name. FBX and OBJ are converted by Blender, its own process,
        on one thread of their own. Never raises: a model that cannot be shown is a note in the log."""
        folder = os.path.join(self.repo, ".aos", "models", "incoming", uuid.uuid4().hex)
        try:
            repo, iid, source, log = self.repo, item["id"], _hash(path), self.log
            copy = _copy_beside(path, folder)
            ext = os.path.splitext(path)[1].lower()
            exe = None if ext == ".glb" else self._blender_exe()
            if ext != ".glb" and not exe:
                shutil.rmtree(folder, ignore_errors=True)
                log("item", f"#{iid}: {name} ({ext}) is not in the review tab: converting it needs Blender")
                return
            vision = dict(self.cfg["vision"])
            if vision.get("consistency_check") is True:     # plan 3.3, off by default
                blender, look_log = exe or self._blender_exe(), os.path.join(self.logs, "look.log")
        except Exception as e:                                       # noqa: BLE001
            shutil.rmtree(folder, ignore_errors=True)
            self.log("item", f"#{item['id']}: {name} could not be published to the review tab: {e}")
            return

        def job():
            try:
                out = copy
                if exe:
                    out = os.path.join(folder, "converted.glb")
                    geom.run_blender(["convert", copy, out], exe=exe)
                got = modelreview.publish(repo, out, name, critic, item=iid, source=source)
                log("item", f"#{iid}: {name} is in the 3D review tab")
                if vision.get("consistency_check") is True:     # a model call: never on the engine's thread
                    _background(lambda: consistency.run(repo, got["asset"], got["current"], vision, blender,
                                                        look_log, lambda t: log("review", f"#{iid}: {t}"[:500])))
            except Exception as e:                                   # noqa: BLE001
                log("item", f"#{iid}: {name} could not be published to the review tab: {e}")
            finally:
                shutil.rmtree(folder, ignore_errors=True)

        if not exe:
            return job()
        _background(job)

    def publish_made_models(self, item, wt, changed, report):
        """After any building session, whatever its task type: the models it added or changed, else those it left as
        evidence. The tab is for the owner's feedback when they have time: nothing waits on a verdict there."""
        if not wt:
            return
        try:
            def pick(paths, base):
                best = {}
                for p in paths:
                    stem, ext = os.path.splitext(os.path.relpath(p, base).replace(os.sep, "/"))
                    if ext.lower() in MODEL_EXT and os.path.isfile(p):
                        old = best.get(stem)
                        if not old or MODEL_EXT.index(ext.lower()) < MODEL_EXT.index(os.path.splitext(old)[1].lower()):
                            best[stem] = p
                return sorted(best.items())

            found = pick([os.path.join(wt, f) for f in changed], wt)
            if not found:
                # "evidence/": its own folder in the tab, and folded into the project's model of the same name.
                evidence = os.path.join(wt, git_ops.SCRATCH_DIR, "evidence")
                found = [(modelreview.EVIDENCE + n, p) for n, p in
                         pick([os.path.join(base, n) for base, _, names in os.walk(evidence) for n in names], evidence)]
            lines = [m.group(0).strip() for m in (assetreview._last(rx, report) for rx in
                     (assetreview.GEOM_LINE, assetreview.CRITIC_LINE)) if m]
            for name, path in found[:MAX_MODELS]:
                self.publish_model(item, path, name, "\n".join(lines) or None)
            if len(found) > MAX_MODELS:
                self.log("item", f"#{item['id']}: {len(found) - MAX_MODELS} more model(s) were not published "
                                 "to the review tab")
        except Exception as e:                                       # noqa: BLE001
            self.log("item", f"#{item['id']}: its models could not be published to the review tab: {e}")

    def publish_vgac_models(self, item):
        try:
            models = self._vgac_models(self.store.get("work_items", item["id"]))
            for name, path in sorted(models.items())[:MAX_MODELS]:
                self.publish_model(item, path, "vgac/" + name)
        except Exception as e:                                       # noqa: BLE001
            self.log("item", f"#{item['id']}: its models could not be published to the review tab: {e}")

    def owner_overrides_check(self, check, vgac, report, failed):
        """Give each model's critic lines to its version in the tab, and drop from failed those whose exact bytes
        the owner approved, saying so in the log and on the check item."""
        try:
            paths = self._vgac_models(vgac)
            blocks = assetreview.asset_blocks(report)
            said, kept = [], []
            for name, path in paths.items():
                lines = [m.group(0).strip() for m in (assetreview._last(rx, blocks.get(name.lower(), "")) for rx in
                         (assetreview.GEOM_LINE, assetreview.CRITIC_LINE)) if m]
                if lines:
                    modelreview.set_critic(self.repo, "vgac/" + name, _hash(path), "\n".join(lines))
            for name, line in failed:
                n = modelreview.approved(self.repo, "vgac/" + name, _hash(paths[name])) if name in paths else None
                if n:
                    said.append(f"You approved version {n} of vgac/{name}, so this check's failure of it does not "
                                f"count ({line}).")
                else:
                    kept.append((name, line))
        except Exception as e:                                       # noqa: BLE001
            self.log("error", f"#{check['id']}: the review tab could not be read for this check: {e}")
            return failed
        if said:
            text = " ".join(said)
            self.store.update("work_items", check["id"], notes=text[:500])
            self.log("review", f"#{vgac['id']}: {text}"[:500])
        return kept

    # ------------------------------------------------------------------ the tab's order
    def order_models(self, rows):
        """Rank the models that wait (Next up) and say why, from what AOS knows: back after the owner's own Fix or
        Rethink first, then the work that made it (its priority, then how many other items build on it), then the
        longest waiting. rank: 0 first; None for a model that does not wait."""
        ids = {r["item"] for r in rows if r.get("item")}
        made, built_on = {}, {}
        if ids:
            for it in self.store.query("SELECT id, priority, depends_on FROM work_items"):
                if it["id"] in ids:
                    made[it["id"]] = it["priority"]
                deps = it["depends_on"]
                for d in (json.loads(deps) if isinstance(deps, str) else deps) or []:
                    if d in ids:
                        built_on[d] = built_on.get(d, 0) + 1
        waiting = [r for r in rows if r["status"] == "to_review"]
        for r in rows:
            r["rank"], r["why"] = None, ""
        key = lambda r: (r["later"], not r["back"], made.get(r.get("item"), 5), -built_on.get(r.get("item"), 0),
                         r["published"] or "")
        for n, r in enumerate(sorted(waiting, key=key)):
            count = built_on.get(r.get("item"), 0)
            r["rank"] = n
            r["why"] = ("Back from your Fix or Rethink" if r["back"] else
                        f"{count} other item{' builds' if count == 1 else 's build'} on it" if count else
                        "High priority work" if made.get(r.get("item"), 5) < 5 else "")
        return rows

    # ------------------------------------------------------------------ the owner's verdict
    def model_verdict(self, asset, digest):
        """What a saved verdict on this version starts: a line for the owner, "" for an approval."""
        d = modelreview.detail(self.repo, asset)
        v = next(v for v in d["versions"] if v["hash"] == digest)
        got = v["verdict"]
        if got:
            self._remember_model(asset, v, got)
        if not got or got["word"] == "approve":
            return ""
        with _SENDING:
            key = f"model_sent:{asset}:{digest}:{v.get('item')}"
            sent = json.loads(self.store.kv_get(key) or "null")
            said = [got["word"], got["note"], got.get("point")]
            if sent and sent["said"] == said:
                return f"Already sent to #{sent['item']}."
            start = (sent or {}).get("item") or v.get("item")
            last = self._latest_attempt(start) if start else None
            if not last:
                self.log("item", f"3D review: no work item made {asset} version {v['n']}, so nothing was sent back")
                return "No work item made this version, so nothing was sent back."
            iid, message = self._owner_send(last, asset, v, got)
            self.store.kv_set(key, json.dumps({"item": iid, "said": said}))
        return message

    def model_work(self, asset, digest, item):
        """The work item the Fix or Rethink on this version became, where it stands now, or None. item: the
        work item that made the version. Follows the item's later attempts, so a retry still shows."""
        sent = json.loads(self.store.kv_get(f"model_sent:{asset}:{digest}:{item}") or "null")
        last = self._latest_attempt(sent["item"]) if sent else None
        if not last:
            return None
        return {"item": last["id"], "sent": sent["item"], "status": last["status"], "notes": last["notes"] or "",
                "word": sent["said"][0]}

    # ------------------------------------------------------------------ verdict memory (aos/verdicts.py)
    def _art_kinds(self, item, name=None):
        """The asset kinds of an art item, or of the model name it made: what its reports' KIND lines say (latest
        attempt first), else its "kind:" lines, else, for 3D work, the words of the name or title."""
        for it in reversed(self._chain(self._root(item)["id"])):
            s = self.store.get("sessions", it["session_id"]) if it.get("session_id") else None
            said = {n: k.lower() for n, k in verdicts.KIND_LINE.findall((s or {}).get("summary") or "")
                    if k.lower() in geom.THRESHOLDS}
            if not said:
                continue
            if not name:
                return sorted(set(said.values()))
            kind = assetreview.kind_for(name.rsplit("/", 1)[-1], said)
            if kind or len(set(said.values())) == 1:
                return [kind or next(iter(said.values()))]
        found = verdicts.stated(item["description"])
        if found:
            return found
        if item["task_type"] == "art-2d":
            return [verdicts.ART_2D]                     # "an icon of a tree" is not a plant
        return (name and verdicts.guessed(name.rsplit("/", 1)[-1])) or verdicts.guessed(item["title"])

    def _verdict_pictures(self, ids, name=""):
        """The kept evidence pictures of these items, those of the model name first and "before" ones last."""
        found = []
        for iid in ids:
            d = os.path.join(self.evidence_dir, f"item{iid}")
            found += [os.path.join(base, n).replace("\\", "/") for base, _, names in os.walk(d) for n in names
                      if n.lower().endswith(PICTURE_EXT)]
        stem = name.rsplit("/", 1)[-1].lower()
        rank = lambda p: (os.path.basename(p).lower().startswith("before"),
                          bool(stem) and stem not in os.path.basename(p).lower(),
                          not os.path.basename(p).lower().startswith("after"), p)
        return sorted(found, key=rank)

    def _remember_model(self, asset, v, got):
        try:
            item = self.store.get("work_items", v["item"]) if v.get("item") else None
            if item:
                task_type, kinds, ids = item["task_type"], self._art_kinds(item, asset), [item["id"]]
                check = json.loads(self.store.kv_get(f"asset_check:{item['id']}") or "null")
                if check and check.get("check"):            # a vgac item's pictures come from its asset check
                    ids.append((self._latest_attempt(check["check"]) or {}).get("id", check["check"]))
            else:
                task_type = "vgac" if asset.startswith("vgac/") else "asset-3d"
                kinds, ids = verdicts.guessed(asset.rsplit("/", 1)[-1]), []
            verdicts.record(self.repo, f"model:{asset}:{v['hash']}", got["word"], got["note"],
                            self._verdict_pictures(ids, asset), task_type, kinds, got.get("look"), asset)
        except Exception as e:                                       # noqa: BLE001 (the verdict itself stands)
            self.log("error", f"3D review: the verdict on {asset} was not kept for later briefs: {e}")

    def remember_send_back(self, item, note):
        """The owner sent an art item back: keep that as a verdict."""
        if item["task_type"] not in ART_TYPES:
            return
        try:
            verdicts.record(self.repo, f"item:{item['id']}", "sent back", note,
                            self._verdict_pictures([item["id"]]), item["task_type"], self._art_kinds(item),
                            modelreview.style(self.repo)["version"], item["title"])
        except Exception as e:                                       # noqa: BLE001
            self.log("error", f"#{item['id']}: your send-back was not kept for later briefs: {e}")

    # ------------------------------------------------------------------ kept rounds (plan 2.5, aos/rounds.py)
    def _rounds_key(self, root):
        """Where the versions of the chain starting at item `root` are kept: a follow-up item made for a closed one
        goes on with that one's versions."""
        return int(self.store.kv_get(f"rounds_root:{root}") or root)

    def _attempt_pictures(self, item):
        """The pictures of one attempt, those of its asset check included (a vgac item saves none itself)."""
        ids = [item["id"]]
        check = json.loads(self.store.kv_get(f"asset_check:{item['id']}") or "null")
        if check and check.get("check"):
            ids.append((self._latest_attempt(check["check"]) or {}).get("id", check["check"]))
        return [x for i in ids for x in self._item_shots(i) if not x["older"]]

    def keep_round(self, item, note, spot=None):
        """The owner sent an art item back: keep its pictures and summary as the next version. Returns the line that
        tells the next maker about the marked spot, or "". Never stops the send-back."""
        if item["task_type"] not in ART_TYPES:
            return ""
        spot, line = rounds.spot(spot), ""
        try:
            pictures = self._attempt_pictures(item)
            marked = next((x for x in pictures if spot and x["id"] == spot["id"]), None)
            if marked:
                where = f"{spot['x']:g}% from the left, {spot['y']:g}% from the top"
                line = f"Marked spot: {marked['path']}, {where}. Open that picture and look there."
            elif spot:
                self.log("review", f"#{item['id']}: the picture you marked is gone; the spot was not kept")
            s = self.store.get("sessions", item["session_id"]) if item["session_id"] else None
            key = self._rounds_key(self._root(item)["id"])
            rec, paths = rounds.keep(self.repo, key, item["id"], pictures, (s or {}).get("summary"), note, spot)
            copy = next((p for p in paths if marked and os.path.basename(p) == marked["name"]), None)
            if copy:
                line = line.replace(marked["path"], copy)
            self.log("review", f"#{item['id']}: kept version {rec['n']}, {len(rec['pictures'])} picture(s)"
                     + (f", {rec['skipped']} left out (missing, damaged or past {rounds.KEEP})"
                        if rec["skipped"] else ""))
        except Exception as e:                                       # noqa: BLE001 (the send-back itself stands)
            self.log("error", f"#{item['id']}: its pictures were not kept as a version: {e}")
        return line.replace("\\", "/")

    def item_rounds(self, iid):
        """What the card and the note box show: the kept versions, this attempt's pictures, and (for a later
        attempt) the column for the version being made now."""
        item = self.store.get("work_items", int(iid))
        if not item:
            raise ValueError(f"no item {iid}")
        key = self._rounds_key(self._root(item)["id"])
        versions = []
        for r in rounds.load(self.repo, key):
            pics = [{"id": f"{key}.{r['n']}.{k}", "name": name} for k, name in enumerate(r["pictures"])]
            mark = r.get("spot")
            if mark:
                mark = dict(mark, id=next((p["id"] for p in pics if p["name"] == mark["picture"]), ""))
            versions.append({"n": r["n"], "item": r["item"], "at": r["at"], "note": r["note"],
                             "summary": r["summary"], "skipped": r.get("skipped", 0), "spot": mark, "pictures": pics})
        now = self._attempt_pictures(item) if item["task_type"] in ART_TYPES else []
        newest = {x["name"]: dict(shots.public(x), item=item["id"]) for x in sorted(now, key=lambda x: x["at"])}
        current = sorted(newest.values(), key=lambda x: (x["name"].lower().startswith("before"), x["name"].lower()))
        # _attempt_pictures may come from the asset check: the page asks for each by the item that holds it.
        for x in current:
            x["item"] = next((i for i in self._round_holders(item) if any(y["id"] == x["id"]
                             for y in self._item_shots(i))), item["id"])
        return {"item": item["id"], "versions": versions, "current": current,
                "later": bool(versions) and all(v["item"] != item["id"] for v in versions)}

    def _round_holders(self, item):
        check = json.loads(self.store.kv_get(f"asset_check:{item['id']}") or "null")
        return [item["id"]] + ([(self._latest_attempt(check["check"]) or {}).get("id", check["check"])]
                               if check and check.get("check") else [])

    def _count_rounds(self, items, needs):
        """"rounds" on each item and card: how many versions are kept for its chain. "art": it takes the note box."""
        try:
            have = set(os.listdir(os.path.join(self.repo, ".aos", "rounds")))
        except OSError:
            have = set()
        parent = {i["id"]: i["parent_id"] for i in items}
        counts, by_item = {}, {}
        for i in items:
            i["art"] = i["task_type"] in ART_TYPES
            root, seen = i["id"], set()
            while parent.get(root) and root not in seen:
                seen.add(root)
                root = parent[root]
            if have:
                key = self._rounds_key(root)
                if str(key) in have:
                    if key not in counts:
                        counts[key] = len(rounds.load(self.repo, key))
                    by_item[i["id"]] = i["rounds"] = counts[key]
        for n in needs:
            if by_item.get(n.get("item")):
                n["rounds"] = by_item[n["item"]]

    def _verdict_part(self, item):
        """The owner's past verdicts and judgements for an item's brief; "" when there is none, so no heading."""
        return "\n\n".join(p for p in (self._art_verdicts(item), self._judgement_part(item)) if p)

    def _judgement_part(self, item):
        """What the owner rejected or praised about the game that this item names (aos/judgements.py)."""
        if item.get("task_type") not in judgements.TYPES or not set(judgements.GAME_PACKS) & set(self.packs_active()):
            return ""
        try:
            return judgements.section(self.repo, item.get("title"), item.get("description"))
        except Exception as e:                                       # noqa: BLE001
            self.log("error", f"#{item['id']}: your judgements are not in its brief: {e}")
            return ""

    def _art_verdicts(self, item):
        if item.get("task_type") not in ART_TYPES:          # vgac is a report type, and a builder
            return ""
        try:
            return verdicts.section(verdicts.relevant(self.repo, item["task_type"], self._art_kinds(item),
                                                      modelreview.style(self.repo)["version"]))
        except Exception as e:                                       # noqa: BLE001
            self.log("error", f"#{item['id']}: your past verdicts are not in its brief: {e}")
            return ""

    def _owner_send(self, item, asset, v, got):
        rethink = got["word"] == "rethink"
        lines = [f"The owner looked at the model {asset} (version {v['n']}) in the 3D review tab: "
                 f"{got['word'].upper()}.",
                 "The approach is wrong: do not repair this model. Make it afresh in a different way (a new prompt, "
                 "another method or generator)." if rethink else
                 "Repair this model: keep what is right and change what the note says.",
                 f"Owner's note: {got['note'] or '(none)'}"]
        if got.get("point"):
            cam = got["camera"]
            lines.append(f"Pinned spot on the model (metres, Y up, +Z front): {got['point']}. Camera view it was "
                         f"seen from: position {cam['position']}, looking at {cam['target']}.")
        if item["task_type"] == "vgac":
            lines.append("Keep the asset's id (vgac.py redo), so the new files replace the old.")
        text, word, status = "\n".join(lines), got["word"], item["status"]
        if status in SEND:
            why = f"the owner asked for a {word} of {asset}"
            self.keep_round(item, got["note"] or word.capitalize())
            s = self.store.get("sessions", item["session_id"]) if item["session_id"] else None
            start = None if rethink or status == "reported" else self._carry(s) or item["start_from"]
            if rethink and s:
                self._free_worktree(s, keep_branch=True)
                s = None
            self.store.update("work_items", item["id"], status="sent_back", review=text[:4000],
                              notes=f"Sent back: {why}"[:500])
            self.log("review", f"#{item['id']} sent back: {why}"[:300])
            new = self._next_attempt(self.store.get("work_items", item["id"]), why, text, start, force=True,
                                     session=s, kind=OWNER_KIND, findings=text)
            return new, f"Sent back as #{new}."
        if status in TELL:
            # "###": it stays inside the last section, the one a resumed session is sent.
            upd = {"description": f"{item['description']}\n\n### Owner's verdict\n{text}"}
            if rethink:
                upd.update(start_from=None, resume=None)
            self.store.update("work_items", item["id"], **upd)
            self.write_brief_file(item["id"])
            self.log("item", f"#{item['id']} has not started: it got the owner's {word} of {asset}")
            return item["id"], f"Added to #{item['id']}, which has not started yet."
        root = self._root(item)
        self.keep_round(item, got["note"] or word.capitalize())
        title = self._agreed(root, "title")
        new = self.create_item(
            f"Owner's {word} for #{item['id']}: {title}",
            f"{self._agreed(root, 'description')}\n\n## Owner's verdict\n{text}", item["task_type"], item["files"],
            [item["id"]] if status in AFTER else [], item["priority"],
            "queued" if self.cfg.data.get("auto_queue_follow_ups", True) else "proposed",
            tier=item["tier"], pass_mark=item["pass_mark"], tests=item["tests"])
        self.store.kv_set(f"rounds_root:{new}", self._rounds_key(root["id"]))
        return new, f"Added #{new}" + (f", which waits for #{item['id']}." if status in AFTER else ".")
