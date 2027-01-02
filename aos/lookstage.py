"""The Look stage of a game (LookMixin): the board the wizard's steps work on, the coach's picture requests, the
critic that reads each direction, the owner's choices and the lock. The stage's chat is an ordinary planning stage
(aos/planner.py); the pictures are aos/pictures.py's jobs; the record is aos/stylerecord.py's.

The board is the stage's entry "board" in the wizard record:
  {step: refs|styles|words|choose|refine|test|questions|lock (the guided steps; a new board starts at refs, and
   nothing is drawn while it is at refs or styles), reached: the furthest step so far,
   styles: {picked: [art style ids], for_me, proposed, why} (the owner's art styles, ART_STYLES), record: {base style record}, named: [{name, take, ignore}],
   directions: {key: {title, record, pics: {subject: {ids, current}}, critique}}, test: {subject: {ids, current}},
   chosen, proposal, changes: {picture id: what changed}, rejected, pending: [picture requests], flags,
   refs: [{id, take, ignore}] (the owner's reference pictures, kept in .aos/look/pictures until the lock),
   first: {camera, player} as first recorded}
A direction's "palette_at" is the newest picture's id when its colours last changed: up to it, pictures are old.
The coach and the critic only advise: the owner's choose, test and lock calls are the only way forward.
Standard library only."""
import base64
import json
import os
import re
import threading
import time
import traceback

from . import pictures, planform, planstages, refstyle, stylerecord
from .vgaclock import VgacLockMixin

STAGE = "look"
KEYS = ("a", "b", "c", "d")             # three directions, and a fourth for a combination
FOUR = ("hero", "prop", "building", "game_view")
SEVEN = FOUR + ("creature", "wide_scene", "menu")
# The same seed and size for a subject in every direction, so only the look differs.
SEEDS = {"hero": 1101, "creature": 1102, "prop": 1103, "building": 1104, "wide_scene": 1105, "game_view": 1106,
         "menu": 1107}
SIZES = {s: [1344, 768] if s in ("game_view", "wide_scene", "menu") else [1024, 1024] for s in SEVEN}
STEPS = ("refs", "styles", "words", "choose", "refine", "test", "questions", "lock")
HELD = ("refs", "styles")               # the steps before any picture is drawn
# The art styles the owner picks from. The first six are VGAC's looks; the rest are common game looks VGAC has no
# preset for, made with the nearest one. "words" lead every picture request of a direction in that style.
ART_STYLES = (
    {"id": "painted", "name": "Painted", "vgac": "painted",
     "about": "Hand-painted textures and soft brush light. Warm, storybook, rich in colour.",
     "words": "painterly game graphics that look like a living oil painting, thick visible brush strokes and dabs of "
              "paint on every surface, soft lost edges, glowing painterly light"},
    {"id": "cel", "name": "Cel shaded", "vgac": "cel",
     "about": "Flat bands of colour with dark outlines, like a cartoon that moves.",
     "words": "cel-shaded anime game graphics, every surface two or three perfectly flat tones split by hard sharp edges, "
              "thick clean black ink outlines, vivid colour"},
    {"id": "lowpoly_flat", "name": "Low poly", "vgac": "lowpoly_flat",
     "about": "Few large faces and flat colours, no texture. Clean and quick to read.",
     "words": "low-poly 3D game graphics, few large flat triangle facets, one solid colour per facet, crisp clean light"},
    {"id": "retro64", "name": "Retro 3D", "vgac": "retro64",
     "about": "Chunky late-1990s console 3D with small, blurry textures.",
     "words": "late-1990s 64-bit console 3D game graphics, rounded low-polygon characters with faceted round heads, "
              "smooth vertex-lit shading, soft blurry low-resolution textures, short draw distance with pale fog"},
    {"id": "realistic_pbr", "name": "Realistic", "vgac": "realistic_pbr",
     "about": "Real-world materials and light. The most work to keep consistent.",
     "words": "modern photorealistic 3D game graphics, physically based materials, natural sunlight, atmospheric haze"},
    {"id": "clay", "name": "Clay", "vgac": "clay",
     "about": "Soft rounded forms with a matte handmade surface, like stop-motion.",
     "words": "claymation game graphics, hand-sculpted plasticine with deep thumbprints and tool cuts, bold saturated "
              "colours, bright even game lighting, everything in sharp focus"},
    {"id": "pixel", "name": "Pixel art", "vgac": "retro64", "added": True,
     "about": "Square pixels, a small fixed palette and crisp edges. For 2D or sprite-like games.",
     "words": "16-bit pixel art game graphics, large crisp square pixels on one grid, small fixed palette, sprites and "
              "tiles"},
    {"id": "voxel", "name": "Voxel", "vgac": "lowpoly_flat", "added": True,
     "about": "Everything built from small cubes. Blocky, toy-like, easy to build and change.",
     "words": "voxel game graphics, everything built from small visible cubes, flat colours"},
    {"id": "ink", "name": "Hand-drawn ink", "vgac": "cel", "added": True,
     "about": "Line art with ink and a watercolour wash, like a sketchbook come to life.",
     "words": "hand-drawn game graphics, black ink pen line art with cross-hatching and loose watercolour washes, the "
              "artwork bleeding off all four edges of the screen"},
    {"id": "silhouette", "name": "Silhouette", "vgac": "cel", "added": True,
     "about": "Dark shapes against bright, simple backgrounds. Moody, few colours, strong outlines.",
     "words": "silhouette game graphics, solid black shapes with crisp outlines and a thin golden rim light against "
              "a huge glowing sunset sky, pale mist behind the things that matter"},
)
STYLE = {s["id"]: s for s in ART_STYLES}
# The pictures a direction's playable character appears in; its one description ("character") goes into each.
WITH_CHARACTER = ("hero", "building", "game_view", "creature", "wide_scene", "menu")
# What makes each picture of a direction look like it comes from the game, said in front of the coach's words. A
# picture model draws what is named, so these say what is there and never what to leave out.
FRAMING = {
    "hero": "In-game screenshot of the playable character during play: full body, seen by the third-person game camera "
            "from behind and a little to one side, standing on the ground of a level with scenery all around.",
    "prop": "In-game screenshot of one object as it appears in play: it rests on the ground in its place in a level, "
            "lit by the level's light with a soft pickup glow, seen from the game camera, level scenery around it.",
    "building": "In-game screenshot of a level piece the player walks up to: a path leads to it through the level, and "
                "the small playable character stands at its entrance to show its scale.",
    "game_view": "Gameplay screenshot from the game camera: the playable character on a path with an enemy ahead and "
                 "pickups to collect, a simple game interface with health icons in the top left corner and a coin "
                 "icon in the top right corner.",
    "creature": "In-game screenshot of a creature met during play, facing the playable character in its level.",
    "wide_scene": "In-game view across a whole level the player will travel, with the way through it and its landmarks "
                  "in the distance.",
    "menu": "Title menu screen of a video game, laid over a view of its game world.",
}
# The guided steps as the board names them, each with the board steps it covers (the page's LB_GUIDE).
GUIDE = (("References", ("refs",)), ("Art style", ("styles",)), ("Directions", ("words", "choose")),
         ("Refine", ("refine",)), ("Style test", ("test",)), ("Open questions", ("questions",)), ("Lock", ("lock",)))
STYLES_MAX = 4
SAY_MAX = 2000
PARTS = {"palette": ("palette", "contrast_pairs"), "shapes": ("shapes",), "lighting": ("lighting",),
         "detail": ("vgac_look", "style_words", "modelling")}
FLAGS_MAX = 20
BEFORE = ("reference", "reread", "style", "refs", "styles", "say", "back")     # what the board does before the stage starts
REFERENCE = "reference"                # the subject of an owner's reference picture
NOTE_MAX = 500
SHORT = "AOS: your reply asked for too few pictures."      # starts the follow-up to the coach
THREE = KEYS[:3]                        # the directions a Standard or Thorough plan is offered
CAMERA = ("kind", "distance_m", "pitch_deg", "player_screen_share")


def new_board():
    return {"step": "refs", "reached": "refs", "styles": {"picked": []}, "record": {}, "named": [], "directions": {}, "test": {}, "chosen": "", "proposal": None,
            "changes": {}, "rejected": [], "pending": [], "flags": [], "refs": [], "first": {}}


def edit_flags(prompt, size):
    """What the edit rules find wrong: an edit that does not say what to keep loses most of the picture."""
    flags = []
    if "image 1" not in str(prompt).lower():
        flags.append("an edit must call the picture \"image 1\"")
    if not re.search(r"\bkeep\b", str(prompt), re.I):
        flags.append("an edit must list what to keep, such as \"Keep the handle and base exactly the same as in image 1\"")
    if not 700_000 <= size[0] * size[1] <= 1_500_000:
        flags.append("edits run near 1 megapixel")
    return flags


def _say(board, *flags):
    board["flags"] = (board["flags"] + [f for f in flags if f not in board["flags"]])[-FLAGS_MAX:]


def _said(record):
    """The camera and player size a record holds: {name: value}."""
    camera = record.get("camera") if isinstance(record.get("camera"), dict) else {}
    scale = record.get("scale") if isinstance(record.get("scale"), dict) else {}
    out = {f"camera {k}": camera[k] for k in CAMERA if k in camera}
    if "player" in scale:
        out["player size"] = scale["player"]
    return out


def _colours(record):
    palette = record.get("palette") if isinstance(record.get("palette"), list) else []
    return [str(c.get("hex")).lower() for c in palette if isinstance(c, dict)]


def _go(board, step):
    """Move the board to a step, and remember the furthest one reached."""
    if board.get("step") != step:
        board["since"] = time.time()          # the coach's messages before this belong to an earlier step
    # A board from before the guided steps has no "reached": the step it stood at is as far as it got.
    reached = STEPS[_reached(board)] if board.get("step") in STEPS else "refs"
    board["step"] = step
    board["reached"] = step if STEPS.index(step) > STEPS.index(reached) else reached


def _reached(board):
    r = board.get("reached")
    return max(STEPS.index(r) if r in STEPS else 0, STEPS.index(board["step"]))


def _style_of(board, key):
    """The art style a direction is drawn in: its own, else the one the owner picked when there is only one."""
    picked = [s for s in (board.get("styles") or {}).get("picked") or [] if s in STYLE]
    own = (board["directions"].get(key) or {}).get("art_style")
    if own in picked or own in STYLE and not picked:
        return STYLE[own]
    return STYLE[picked[0]] if len(picked) == 1 else None


def _styles_text(ids):
    return "; ".join(f"{STYLE[i]['name']} (\"{i}\", nearest VGAC look {STYLE[i]['vgac']}): {STYLE[i]['words']}"
                     for i in ids)


def _lines(text):
    """A note as typed, its line breaks kept, its spacing tidied."""
    return "\n".join(" ".join(x.split()) for x in str(text or "").splitlines()).strip()[:NOTE_MAX]


def _basis(board):
    """What directions are drawn from: the owner's art styles and reference pictures with their own words."""
    return {"styles": sorted((board.get("styles") or {}).get("picked") or []),
            "refs": sorted([r["id"], r.get("take", ""), r.get("ignore", ""), r.get("style", "") if r.get("edited") else ""]
                           for r in board.get("refs") or [])}


def _stale(board):
    """Whether the directions were drawn before the references or styles changed."""
    return bool(board["directions"]) and board.get("basis", _basis(board)) != _basis(board)


def _retire(board):
    """Take the directions and the style test off the board before a redraw. Their pictures become the earlier
    versions of whatever is drawn in their place."""
    earlier = board.setdefault("earlier", {})
    for key, slots in [*((k, d["pics"]) for k, d in board["directions"].items()), ("test", board["test"])]:
        for subject, slot in slots.items():
            earlier.setdefault(key, {})[subject] = slot["ids"]
    board["cut"] = max((i for slots in earlier.values() for ids in slots.values() for i in ids), default=0)
    board["flags"] = [f for f in board["flags"] if not f.startswith("direction ")]
    board["directions"], board["test"] = {}, {}
    board.pop("short", None)


def _dir(board, key):
    return board["directions"].setdefault(key, {"title": "", "record": {}, "pics": {}, "critique": None})


class LookMixin(VgacLockMixin):
    # ---------------------------------------------------------------- where the board is
    def _look_on(self, w):
        return bool(w) and w.get("path") == "game"

    def look_board(self, w=None):
        w = w or self.wizard_record() or {}
        return ((w.get("stages") or {}).get(STAGE) or {}).get("board") or new_board()

    def _look_change(self, fn):
        def change(w):
            st = w["stages"].setdefault(STAGE, {"status": "todo"})
            board = st.get("board") or new_board()
            if board["directions"]:                       # a board from before this was recorded
                board.setdefault("basis", _basis(board))
            out = fn(board)
            st["board"] = board
            return out
        return self.wizard_update(change)

    def look_used(self, w):
        """Whether the Look stage of this project goes through the board, which its approval then locks."""
        return self._look_on(w) and bool(w.get("art_only") or self.look_board(w)["directions"])

    # ---------------------------------------------------------------- the record
    def _look_version(self):
        path = os.path.join(self.repo, *stylerecord.RECORD.split("/"))
        try:
            return int(stylerecord.load(path)["version"]) + 1
        except (stylerecord.StyleError, KeyError, TypeError, ValueError):
            return 1

    def look_record(self, w, key):
        """The style record of one direction: the shared words and references, and the direction's own parts."""
        board = self.look_board(w)
        base = board["record"]
        own = (board["directions"].get(key) or {}).get("record") or {}
        out = {"version": self._look_version(), **base, **own}
        avoid = [*(base.get("avoid") or []), *(own.get("avoid") or [])]
        if avoid:
            out["avoid"] = list(dict.fromkeys(str(a) for a in avoid))
        out.setdefault("name", w.get("name") or "The project")
        return out

    # ---------------------------------------------------------------- the coach's reply
    def look_take(self, w, said, sent=""):
        """Fit what the coach's reply says about the look into the record (inside wizard_update)."""
        if not isinstance(said, dict) or not said:
            return
        st = w["stages"].setdefault(STAGE, {"status": "open"})
        board = st.get("board") or new_board()
        st["board"] = board
        if isinstance(said.get("record"), dict):
            board["record"].update({k: v for k, v in said["record"].items() if k != "version"})
        first = board.setdefault("first", {})
        for name, value in _said(board["record"]).items():
            first.setdefault(name, value)
        newest = max((r["id"] for r in pictures.rows(self)), default=0)
        if isinstance(said.get("named"), list):
            board["named"] = [{k: str(n.get(k) or "") for k in ("name", "take", "ignore")}
                              for n in said["named"] if isinstance(n, dict) and n.get("name")]
        given = said.get("directions")
        for key, value in (given if isinstance(given, dict) else {}).items():
            if key not in KEYS or not isinstance(value, dict):
                _say(board, f"direction \"{key}\" was ignored: directions are {', '.join(KEYS)}")
                continue
            own = _dir(board, key)
            own["title"] = str(value.get("title") or own["title"])[:80]
            if value.get("art_style") in STYLE:
                own["art_style"] = value["art_style"]
            had = _colours(own["record"])
            own["record"].update({k: v for k, v in value.items() if k not in ("title", "version", "art_style")})
            if had and _colours(own["record"]) != had:
                own["palette_at"] = newest
            board["flags"] = [f for f in board["flags"] if not f.startswith(f"direction {key}: ")]   # checked afresh
            _say(board, *[f"direction {key}: {p}" for p in
                          stylerecord.check({**board["record"], **own["record"]}, final=False)[0]])
        if board["directions"]:
            board.setdefault("basis", _basis(board))
        offered = said.get("styles")
        if isinstance(offered, list) and (board.get("styles") or {}).get("for_me"):
            ids = [str(x) for x in offered if str(x) in STYLE][:STYLES_MAX]
            if ids:
                board["styles"].update(proposed=ids, why=str(said.get("styles_why") or "")[:600])
        wanted = said.get("pictures")
        wanted = [p for p in wanted if isinstance(p, dict)] if isinstance(wanted, list) else []
        if sent.startswith(SHORT):                  # asked for the missing ones: never a second copy of the others
            wanted = [p for p in wanted if str(p.get("subject")) not in
                      ((board["directions"].get(str(p.get("direction"))) or {}).get("pics") or {})]
        if wanted and w.get("depth") == "quick":
            _say(board, "the Quick plan draws no pictures; the picture requests were dropped")
        else:
            board["pending"] += wanted
            board["pending"].sort(key=lambda p: p.get("subject") != "hero")     # each direction's hero shows first
        if board["directions"] and board["step"] == "words":
            _go(board, "choose")
        if w.get("depth") == "quick" and len(board["directions"]) == 1:
            board["chosen"] = next(iter(board["directions"]))

    # ---------------------------------------------------------------- too few picture requests
    @staticmethod
    def _look_missing(w, board):
        """[(direction, [subjects])] that have neither a picture nor a waiting request."""
        if w.get("depth") == "quick" or not board["directions"]:
            return []
        waiting = {(str(p.get("direction")), str(p.get("subject"))) for p in board["pending"]}
        out = []
        for key in dict.fromkeys((*THREE, *board["directions"])):
            have = (board["directions"].get(key) or {}).get("pics") or {}
            lack = [s for s in FOUR if s not in have and (key, s) not in waiting]
            if lack:
                out.append((key, lack))
        return out

    @staticmethod
    def _look_short_text(missing):
        return (f"{SHORT} Every direction needs all four requests: {', '.join(FOUR)}. Missing: "
                + ". ".join(f"direction {k}: {', '.join(s)}" for k, s in missing)
                + ". Send the missing requests, and any of these directions you have not sent yet, and nothing else.")

    def look_short(self, w, said, sent):
        """After a coach turn (inside wizard_update): a reply that asks for too few pictures gets one follow-up,
        sent by look_tick. If that falls short too, the stage screen offers the button."""
        board = (w["stages"].get(STAGE) or {}).get("board")
        if not board or board["step"] in HELD:      # requests written before the styles are dropped anyway
            return
        if not self._look_missing(w, board):
            board.pop("short", None)
        elif sent.startswith(SHORT) or board.get("short"):
            board["short"] = {"send": False}
        elif isinstance(said, dict) and (said.get("directions") or said.get("pictures")):
            board["short"] = {"send": True}

    def _look_ask_again(self):
        w = self.wizard_record()
        board = self.look_board(w)
        if not (board.get("short") or {}).get("send") or self.planner_busy():
            return
        self._look_change(lambda b: b.update(short={"send": False}))
        missing = self._look_missing(w, board)
        if missing:
            try:
                self.planner_send(STAGE, self._look_short_text(missing))
            except ValueError as e:                 # the button on the stage screen is left
                self.log("planner", f"look: the missing pictures could not be asked for: {e}")

    # ---------------------------------------------------------------- what is happening, for the stage screen
    def look_progress(self, w):
        """{lines, see: there is something on the board, busy: pictures are on their way, so it is not yet the
        owner's turn, ask: the message that asks for missing pictures}."""
        out = {"lines": [], "see": False, "busy": False, "ask": "", "guide": None}
        status, board = (w["stages"].get(STAGE) or {}).get("status", "todo"), self.look_board(w)
        guide = [g for g in GUIDE if not (w.get("depth") == "quick" and g[0] in ("Refine", "Style test"))]
        at = next((i for i, g in enumerate(guide) if board["step"] in g[1]), 2)
        out["guide"] = {"n": at + 1, "of": len(guide), "label": guide[at][0]}
        if status in ("todo", "open") and board["step"] in HELD:
            out["see"] = True
            out["lines"].append("Your turn: on the look board, add any reference pictures and pick the art styles. "
                                "Nothing is drawn before that.")
            return out
        if status != "open":
            return out
        lines = out["lines"]
        if _stale(board):
            out["see"] = True
            lines.append("Your turn: the references or art styles changed, so the directions are out of date. "
                         "Redraw them on the board.")
            return out
        rows = {r["id"]: r for r in pictures.rows(self, STAGE)}
        slots = [s for d in board["directions"].values() for s in d["pics"].values()] + list(board["test"].values())
        now = [rows[s["current"]] for s in slots if s["current"] in rows]
        n = {k: sum(r["status"] == k for r in now) for k in ("done", "drawing", "pending", "failed")}
        queued = [r for r in now if r["status"] == "drawing" and str(r.get("note")).startswith("Queued")]
        n["drawing"] -= len(queued)
        waiting = n["pending"] + len(queued) + len(board["pending"])
        total = len(now) + len(board["pending"])
        out["see"] = bool(board["directions"])
        if n["drawing"] or waiting:
            lines.append(f"{'Drawing ' if n['drawing'] else ''}{total} pictures: {n['done']} done, "
                         + (f"{n['drawing']} drawing, " if n["drawing"] else "")
                         + f"{waiting} waiting" + (f", {n['failed']} failed" if n["failed"] else "") + ".")
            first = next((r for r in now if r["status"] == "pending"), None)
            upload = first is not None and first.get("tool") == "upload"
            out["busy"] = bool(n["drawing"] or queued) or not upload
            if not n["drawing"]:                    # never a count of waiting pictures without the reason
                if queued:
                    lines.append(f"{min(queued, key=lambda r: r['id'])['note']}.")
                elif upload:
                    lines.append("Your turn: upload the waiting pictures on the board.")
                elif first and first.get("note"):
                    lines.append(f"Waiting for the picture tool: {first['note']}.")
                else:
                    lines.append("Not started yet.")
        elif n["failed"]:
            lines.append(f"{n['failed']} of {total} pictures failed. Your turn: try them again on the board.")
        elif now:
            lines.append(f"All {total} pictures are drawn. Your turn: " + (
                f"go on with direction {board['chosen']} on the board." if board["chosen"]
                else "pick a direction on the board."))
        missing = self._look_missing(w, board)
        if missing and (board.get("short") or {}).get("send"):
            lines.append("The coach asked for too few pictures. AOS is asking it for the rest.")
        elif missing and not self.planner_busy():
            lines.append("No picture was asked for: " + "; ".join(
                f"direction {k} ({'all four' if len(s) == len(FOUR) else ', '.join(s).replace('_', ' ')})"
                for k, s in missing) + ".")
            out["ask"] = self._look_short_text(missing)
        bad = [k for k, d in board["directions"].items() if (m := d["record"].get("modelling"))
               and isinstance(m, dict) and (m.get("edges") not in ("soft", "hard")
                                            or m.get("shading") not in ("smooth", "flat"))]
        if bad:
            one = len(bad) == 1
            names = bad[0] if one else ", ".join(bad[:-1]) + " and " + bad[-1]
            lines.append(f"Direction{'' if one else 's'} {names} {'has' if one else 'have'} edge or shading settings "
                         "AOS does not know; the coach will need to fix them before you can lock.")
        return out

    def look_draw(self):
        """Send the coach's waiting picture requests to pictures.add, one at a time. A request leaves the board
        only once it is stored, so a restart in between loses none."""
        with self.__dict__.setdefault("_look_drawing", threading.Lock()):
            while True:
                w = self.wizard_record()
                board = self.look_board(w)
                pending = board["pending"]
                if not self._look_on(w) or not pending or not self.cfg.trusted or board["step"] in HELD:
                    return
                self._look_one(w, pending[0])

    def _look_one(self, w, req):
        board = self.look_board(w)
        key, subject = str(req.get("direction") or ""), str(req.get("subject") or "")
        prompt = str(req.get("prompt") or "").strip()
        test = key == "test"
        of = board["chosen"] if test else key
        row, why = None, ""
        if of not in board["directions"]:
            why = "choose a direction before the test set" if test else f"there is no direction \"{key}\""
        elif subject not in (SEVEN if test else FOUR):
            why = f"\"{subject}\" is not one of the subjects {', '.join(SEVEN if test else FOUR)}"
        else:
            record = self.look_record(w, of)
            try:
                said = stylerecord.picture_prompt(record)
            except (KeyError, TypeError):
                said, why = {"prefix": "", "avoid": ""}, f"direction {of} has no style words, feel and palette yet"
            style = _style_of(board, of)
            if style and style["words"].lower() not in said["prefix"].lower():
                said["prefix"] = style["words"] + (", " + said["prefix"] if said["prefix"] else "")
            said["prefix"] = " ".join(x for x in (said["prefix"], FRAMING[subject]) if x)
            character = " ".join(str(record.get("character") or "").split()).rstrip(". ")
            if character and subject in WITH_CHARACTER:
                said["prefix"] += f" The playable character, the same in every picture: {character}."
            flags = pictures.check(subject, prompt)
            try:
                row = pictures.add(self, STAGE, {"subject": subject, "prompt": prompt, "seed": SEEDS[subject],
                                                 "size": SIZES[subject]}, said["prefix"], said["avoid"])
                flags += [f for f in row["flags"] if f not in flags]
                if why:
                    flags.append(why)
                why = ""
            except ValueError as e:
                why = str(e)

        def done(board):
            board["pending"].pop(0)
            if not row:
                _say(board, f"a picture request for {key} {subject} was dropped: {why}")
                return
            pics = board["test"] if test else board["directions"][of]["pics"]
            before = (board.get("earlier") or {}).get(key, {}).get(subject, [])
            slot = pics.setdefault(subject, {"ids": list(before), "current": 0})
            slot["ids"].append(row["id"])
            slot["current"] = row["id"]
            _say(board, *[f"{key} {subject}: {f}" for f in flags])
        self._look_change(done)

    def look_note(self, w):
        """What the coach is told of the board at each message."""
        if not self._look_on(w):
            return ""
        board = self.look_board(w)
        refs = self._look_refs_note(board) + self._look_styles_note(board)
        if not board["directions"] and not board["record"]:
            return refs
        have = ", ".join(f"{k} ({d['title'] or 'no title'})" for k, d in board["directions"].items()) or "none yet"
        out = [f"The board: step {board['step']}; directions: {have}; chosen: {board['chosen'] or 'none'}."]
        if board["flags"]:
            out += ["AOS flagged these; put them right when you next write a request:"] + \
                   [f"- {f}" for f in board["flags"]]
        return "\n".join(out) + "\n\n" + refs

    @staticmethod
    def _look_styles_note(board):
        """The art styles the owner chose, which every direction must use."""
        styles = board.get("styles") or {}
        picked = [s for s in styles.get("picked") or [] if s in STYLE]
        if board["step"] in HELD and not styles.get("for_me"):
            return ("The owner has not picked the art styles yet: ask your words questions if you need to, but write "
                    "no directions and no picture requests until they have.\n\n")
        if not picked:
            return ""
        return ("The owner's art styles; every direction uses one of them and names it in \"art_style\": "
                + _styles_text(picked) + ".\n\n")

    def _look_refs_note(self, board):
        """The owner's reference pictures, copied into the coach's folder so it can open them."""
        out = []
        for ref in board.get("refs") or []:
            got = pictures.image(self, ref["id"])
            if not got:
                continue
            rel = f"board/refs/{ref['id']}.{got[1].split('/')[1]}"
            self._look_put(self.plan_home, rel, got[0])
            out.append(f"- {rel}: take {ref['take'] or 'not said'}; ignore {ref['ignore'] or 'not said'}")
            out += refstyle.lines(ref)
        if out:
            return "\n".join(["The owner's reference pictures, all they have now; read them:", *out]) + "\n\n"
        return "The owner has no reference pictures now; use no earlier ones.\n\n" if board.get("earlier") else ""

    # ---------------------------------------------------------------- the critic
    def _look_done_pics(self, slots, subjects):
        """{subject: picture id} when every subject's current picture is drawn, else None."""
        out = {}
        for subject in subjects:
            row = pictures.get(self, (slots.get(subject) or {}).get("current"))
            if not row or row["status"] != "done":
                return None
            out[subject] = row["id"]
        return out

    def _look_critic_due(self, w):
        """(direction, {subject: picture id}) for the next direction the critic has not read as it is, or None."""
        board = self.look_board(w)
        if not self.cfg["planning"].get("critic", True) or w.get("depth") == "quick" or board["pending"]:
            return None
        keys = [board["chosen"]] if board["step"] == "refine" else list(board["directions"]) \
            if board["step"] == "choose" else []
        for key in keys:
            own = board["directions"].get(key)
            have = own and self._look_done_pics(own["pics"], FOUR)
            if have and (own["critique"] or {}).get("pics") != have:
                return key, have
        return None

    def look_tick(self):
        """From the wizard's tick: draw what waits, then let the critic read the next finished direction."""
        w = self.wizard_record()
        if not self._look_on(w) or w["state"] != "planning" or not self.cfg.trusted \
                or (w["stages"].get(STAGE) or {}).get("status", "todo") not in ("open", "todo"):
            return
        refstyle.tick(self)     # reference pictures can be added before the stage opens, so they are read then too
        if (w["stages"].get(STAGE) or {}).get("status") != "open":
            return
        self.look_draw()
        if not self._draining:
            self._look_ask_again()
            self._look_tell_later()
        if self._draining or self.paused and not w.get("art_only"):
            return
        limit = self.wizard_limit()
        due = self._look_critic_due(self.wizard_record())
        if not due or limit > 0 and self.wizard_spend() >= limit:
            return
        if not self._planner_lock.acquire(blocking=False):
            return
        started = False
        try:
            started = self._look_critic_start(*due)
        finally:
            if not started:
                self._planner_lock.release()

    def _look_critic_start(self, key, have):
        row = dict(planstages.STAGES[STAGE], id="look_critic", label="Look critic")
        t = {"stage": STAGE, "row": dict(row, id=STAGE), "look": key, "pics": have, "critic": True, "auto": True,
             "conv": None, "text": "", "turn": None}
        try:
            t["pname"], t["prov"], t["model"], t["effort"] = self._planner_model(row)
            if self.auth_blocked(t["pname"]):
                return False                    # the next tick tries again
        except ValueError as e:
            self.look_critic_failed(t, str(e))
            return False
        folder = os.path.join(self.plan_home, "board", key)
        os.makedirs(folder, exist_ok=True)
        t["files"] = {}
        for subject, rid in have.items():
            data, mime = pictures.image(self, rid)
            path = os.path.join(folder, f"{subject}.{mime.split('/')[1]}")
            with open(path, "wb") as f:
                f.write(data)
            t["files"][subject] = path
        t["sid"] = self._planner_session(t)
        self._planner_now = {"stage": STAGE, "sid": t["sid"], "partial": f"The critic is reading direction {key}.",
                             "stop": False}
        threading.Thread(target=self._look_critic_thread, args=(t,), daemon=True, name="look-critic").start()
        return True

    def _look_critic_thread(self, t):
        try:
            self._planner_run(t)
        except Exception as e:                  # noqa: BLE001
            self.log("error", "look critic: " + traceback.format_exc(limit=3))
            if self.store.get("sessions", t["sid"])["status"] in ("starting", "running"):
                self.store.update("sessions", t["sid"], status="failed", ended=time.time(), summary=str(e)[:2000])
            if not (self._closed or self._handover):
                self.look_critic_failed(t, str(e)[:300] or "it failed")
        finally:
            self._planner_now = None
            self._planner_lock.release()

    def look_critic_first(self, t):
        """The whole request of a direction's critic, which has not seen the conversation."""
        w = self.wizard_record()
        with open(os.path.join(planstages.BUNDLE, "critic.look.md"), encoding="utf-8") as f:
            text = f.read().strip()
        record = self.look_record(w, t["look"])
        return "\n\n".join([
            *filter(None, (text, planstages._cut(self._planner_basics(w), 2000, "basics.md"), self._planner_kept())),
            f"## Direction {t['look']}: its style record\n" + json.dumps(record, indent=1),
            "## Its pictures, read all of them\n" + "\n".join(f"- {s}: {p}" for s, p in t["files"].items())])

    def look_criticised(self, t, result):
        said = planform.parse_critique(result)
        key, biggest = t["look"], said["biggest"]
        if biggest:
            biggest["flags"] = edit_flags(biggest["prompt"], SIZES.get(biggest["subject"], [0, 0]))

        def done(board):
            own = _dir(board, key)
            own["critique"] = {"pics": t["pics"], "ok": said["ok"], "summary": said["summary"],
                               "checks": said["checks"], "biggest": biggest}
            if board["chosen"] == key and board["step"] == "refine":
                board["proposal"] = self._look_proposal(key, biggest)
        self._look_change(done)
        self.log("planner", f"look: the critic read direction {key}" if said["ok"]
                 else f"look: the critic's reply on direction {key} had no readable block")

    def look_critic_failed(self, t, reason):
        def done(board):
            _dir(board, t["look"])["critique"] = {"pics": t.get("pics"), "ok": False, "error": reason[:500],
                                                 "summary": "", "checks": {}, "biggest": None}
        self._look_change(done)
        self.log("planner", f"look: no critic for direction {t['look']}: {reason}")

    @staticmethod
    def _look_proposal(key, biggest):
        if not biggest or biggest["subject"] not in FOUR:
            return None
        return {"direction": key, **biggest}

    # ---------------------------------------------------------------- what the owner does
    def look_view(self):
        """GET /api/plan/look."""
        w = self.wizard_record()
        if not self._look_on(w):
            raise ValueError("this project has no Look board")
        board = self.look_board(w)
        rows = {r["id"]: r for r in pictures.rows(self, STAGE)}

        def shown(slots, palette_at=0):
            out = {}
            for subject, slot in slots.items():
                row = rows.get(slot["current"]) or {}
                out[subject] = {"id": slot["current"], "status": row.get("status", ""), "flags": row.get("flags", []),
                                "note": row.get("note", ""), "error": row.get("error", ""),
                                "made_by": row.get("made_by"), "tool": row.get("tool", ""), "prompt": row.get("prompt", ""),
                                "old_palette": bool(row) and row.get("tool") != "upload" and slot["current"] <= palette_at,
                                "versions": [{"id": i, "change": board["changes"].get(str(i))
                                              or ("Before the redraw" if i <= board.get("cut", 0) else "")}
                                             for i in slot["ids"]]}
            return out

        def contrast(key):
            try:
                warned = stylerecord.check(self.look_record(w, key), final=False)[1]
            except (KeyError, TypeError, AttributeError):
                return []
            return [x for x in warned if "too close in brightness" in x]

        chosen_at = (board["directions"].get(board["chosen"]) or {}).get("palette_at", 0)
        return {**self._look_guide(board),
                "quick": w.get("depth") == "quick", "busy": self.planner_busy(), "refs": [{**r, "read": refstyle.view(self, r)} for r in board.get("refs") or []],
                "camera_changes": self._look_camera_changes(board), "stale": _stale(board),
                "step": board["step"], "status": (w["stages"].get(STAGE) or {}).get("status", "todo"),
                "record": board["record"], "named": board["named"], "chosen": board["chosen"],
                "proposal": board["proposal"], "flags": board["flags"], "waiting": len(board["pending"]),
                "rejected": board["rejected"], "test": shown(board["test"], chosen_at),
                "directions": {k: {"title": d["title"], "record": d["record"], "critique": d["critique"],
                                   "art_style": d.get("art_style", ""),
                                   "pictures": shown(d["pics"], d.get("palette_at", 0)), "contrast": contrast(k),
                                   "from": d.get("from")} for k, d in board["directions"].items()}}

    def _look_guide(self, board):
        """What the guided steps need: the art styles to pick from, the owner's choice, the furthest step reached, and
        the coach's last message."""
        last = self.store.query("SELECT text, tail, ts FROM plan_turns WHERE stage=? AND who='coach' "
                                "ORDER BY id DESC LIMIT 1", (STAGE,))
        coach = None
        if last:
            try:
                ask = json.loads(last[0]["tail"]).get("ask") if last[0]["tail"] else None
            except (ValueError, AttributeError):
                ask = None
            coach = {"text": str(last[0]["text"])[:3000], "ask": ask if isinstance(ask, dict) else None,
                     "fresh": (last[0]["ts"] or 0) >= (board.get("since") or float("inf"))}
        return {"catalogue": [dict({k: s[k] for k in ("id", "name", "about", "vgac")}, added=bool(s.get("added")))
                              for s in ART_STYLES],
                "styles": board.get("styles") or {"picked": []}, "reached": STEPS[_reached(board)],
                "coach": coach, "untold": bool(board.get("untold"))}

    @staticmethod
    def _look_camera_changes(board):
        """Where the camera or player size now differs from what was first recorded, per direction that differs."""
        first, out = board.get("first") or {}, []
        for key, own in [("", None), *board["directions"].items()]:
            now = _said({**board["record"], **(own["record"] if own else {})})
            for name, was in first.items():
                if now.get(name) != was and not any(c["what"] == name and c["now"] == now.get(name) for c in out):
                    out.append({"what": name, "was": was, "now": now.get(name), "direction": key})
        return out

    def look_action(self, b):
        """POST /api/plan/look. action: choose, combine, accept, reword, reject, restore, back, test, critique,
        reference, style, palette, redraw, lock."""
        self._need_trust()
        w = self.wizard_record()
        if not self._look_on(w):
            raise ValueError("this project has no Look board")
        action = b.get("action")
        if action == "lock":
            return self.planner_approve(STAGE, b.get("keep") or "")
        status = (w["stages"].get(STAGE) or {}).get("status", "todo")
        if status != "open" and not (status == "todo" and action in BEFORE):
            raise ValueError("the Look stage is not open; reopen it first")
        fn = getattr(self, f"_look_act_{action}", None)
        if not fn:
            raise ValueError("action must be choose, combine, accept, reword, reject, restore, back, test, critique, "
                             "reference, reread, style, palette, redraw, refs, styles, say, answers or lock")
        return fn(w, self.look_board(w), b) or {"ok": True}

    def _look_key(self, board, b):
        key = str(b.get("direction") or "")
        if key not in board["directions"]:
            raise ValueError(f"there is no direction \"{key}\"")
        return key

    def _look_act_choose(self, w, board, b):
        key = self._look_key(board, b)

        def choose(board):
            own = board["directions"][key]
            board["chosen"] = key
            _go(board, "questions" if w.get("depth") == "quick" else "refine")
            crit = own["critique"] or {}
            now = {s: v["current"] for s, v in own["pics"].items()}
            board["proposal"] = self._look_proposal(key, crit.get("biggest")) if crit.get("pics") == now else None
        self._look_change(choose)

    def _look_act_combine(self, w, board, b):
        take = b.get("take")
        if not isinstance(take, dict) or not take or any(
                k not in PARTS or v not in board["directions"] or v == "d" for k, v in take.items()):
            raise ValueError(f"take must name a direction for {', '.join(PARTS)}")
        if self.planner_busy():
            raise ValueError("the coach is still working; wait for it, or stop it")
        first = board["directions"][next(iter(take.values()))]["record"]
        record = dict(first)
        for part, key in take.items():
            for field in PARTS[part]:
                have = board["directions"][key]["record"]
                if field in have:
                    record[field] = have[field]

        def combine(board):
            board["directions"]["d"] = {"title": "Combined", "record": record, "pics": {}, "critique": None,
                                        "from": take}
            board["step"] = "choose"
            board["chosen"], board["proposal"] = "", None
        self._look_change(combine)
        parts = ", ".join(f"{p} from {k}" for p, k in take.items())
        sid = self.planner_send(STAGE, f"Combine into direction d: {parts}. Rewrite its style_words so the parts agree, "
                                       "return it as directions.d, and write four new picture requests for d. Draw from "
                                       "words; never combine pictures.")
        return {"ok": True, "sid": sid}

    def _look_act_accept(self, w, board, b):
        p = board["proposal"]
        if not p:
            raise ValueError("there is no change to accept")
        prompt = str(b.get("prompt") or p["prompt"]).strip()
        key, subject = p["direction"], p["subject"]
        slot = board["directions"][key]["pics"][subject]
        old = pictures.get(self, slot["current"])
        if not old or old["status"] != "done":
            raise ValueError("the picture to change is not drawn yet")
        size = old.get("size") or SIZES[subject]
        said = stylerecord.picture_prompt(self.look_record(w, key))
        row = pictures.add(self, STAGE, {"subject": subject, "prompt": prompt, "op": "edit",
                                         "refs": [f"picture:{old['id']}"], "seed": SEEDS[subject], "size": size},
                           said["prefix"], said["avoid"])
        flags = row["flags"] + edit_flags(prompt, size)

        def accept(board):
            s = board["directions"][key]["pics"][subject]
            s["ids"].append(row["id"])
            s["current"] = row["id"]
            board["changes"][str(row["id"])] = str(b.get("change") or p["change"])[:500]
            board["proposal"] = None
            _say(board, *[f"{key} {subject} edit: {f}" for f in flags])
        self._look_change(accept)
        return {"ok": True, "picture": row["id"], "flags": flags}

    def _look_act_reword(self, w, board, b):
        p = board["proposal"]
        prompt = str(b.get("prompt") or "").strip()
        if not p or not prompt:
            raise ValueError("there is no change to reword, or no new wording")

        def reword(board):
            board["proposal"].update(prompt=prompt, flags=edit_flags(prompt, SIZES[p["subject"]]),
                                     change=str(b.get("change") or p["change"])[:500])
        self._look_change(reword)

    def _look_act_reject(self, w, board, b):
        if not board["proposal"]:
            raise ValueError("there is no change to reject")

        def reject(board):
            board["rejected"].append(board["proposal"]["change"])
            board["proposal"] = None
        self._look_change(reject)

    def _look_act_restore(self, w, board, b):
        key, subject = self._look_key(board, b), str(b.get("subject") or "")
        slot = board["directions"][key]["pics"].get(subject)
        if not slot or b.get("picture") not in slot["ids"]:
            raise ValueError("that is not a version of this picture")

        def restore(board):
            board["directions"][key]["pics"][subject]["current"] = b["picture"]
            board["proposal"] = None
        self._look_change(restore)

    def _look_act_back(self, w, board, b):
        """Go to any step reached before, or on to the next one; every earlier answer is kept."""
        step, quick = b.get("step"), w.get("depth") == "quick"
        if step == "choose" and not board["directions"]:
            step = "words"
        if step not in STEPS:
            raise ValueError("step must be one of " + ", ".join(STEPS))
        to = STEPS.index(step)
        nxt = {"refs": "styles", "refine": "test", "test": "questions", "questions": "lock"}.get(board["step"])
        if quick and step in ("refine", "test"):
            raise ValueError("the Quick plan has no refine or style test step")
        if to > _reached(board) and step != nxt and not (quick and board["step"] in ("choose", "words")
                                                          and step == "questions"):
            raise ValueError("finish this step first")
        if step in ("refine", "test", "questions", "lock") and not board["chosen"]:
            raise ValueError("choose a direction first")
        if step == "test" and not board["test"]:
            raise ValueError("run the style test from Refine first")

        def back(board):
            _go(board, step)
            board["proposal"] = None if step != "refine" else board["proposal"]
        self._look_change(back)
        return {"ok": True, "step": step}

    def _look_act_refs(self, w, board, b):
        """The references are done, or skipped: on to the art styles."""
        self._look_change(lambda board: _go(board, "styles"))
        return {"ok": True, "step": "styles"}

    def _look_act_styles(self, w, board, b):
        """The owner's art styles: "pick" ([ids]) draws directions in them; "for_me" asks the coach to suggest some;
        "keep" goes on with the directions already drawn. Picking clears requests written before it."""
        if b.get("keep"):
            if not board["directions"]:
                raise ValueError("there are no directions yet; pick the styles to draw them in")
            self._look_change(lambda board: (_go(board, "choose"), board.update(basis=_basis(board))))
            return {"ok": True, "step": "choose", "said": "Kept the directions you have."}
        if self.planner_busy():
            raise ValueError("the coach is still working; wait for it, or stop it")
        self._planner_may_talk(w, self._planner_row(w, STAGE))       # says why before anything changes
        quick = w.get("depth") == "quick"
        if b.get("for_me"):
            text = ("Suggest the art styles for this game: pick 1 to 3 of these ids and reply with them in "
                    "look.styles (a list), and say why in one or two plain sentences in look.styles_why. Use the "
                    "owner's reference pictures and words. Write no directions and no picture requests yet. The "
                    "styles: " + _styles_text([s["id"] for s in ART_STYLES]) + ".")
            self._look_change(lambda board: board.setdefault("styles", {"picked": []}).update(
                for_me=True, proposed=[], why=""))
            return {"ok": True, "sid": self._look_tell(text),
                    "said": "Asked the coach to suggest art styles. Its suggestion appears here to confirm or change."}
        pick = b.get("pick")
        if not isinstance(pick, list) or not pick or any(str(x) not in STYLE for x in pick):
            raise ValueError("pick one or more art styles: " + ", ".join(STYLE))
        pick = list(dict.fromkeys(str(x) for x in pick))[:STYLES_MAX]
        again = bool(board["directions"])
        text = ("The owner picked the art style" + ("s" if len(pick) > 1 else "") + ": " + _styles_text(pick) + ". "
                + ("Give one direction a in this style, with no picture requests."
                   if quick else "Write three directions a, b, c in "
                   + ("these styles, spread across them" if len(pick) > 1 else "this style, differing in shape, colour "
                      "and detail") + "; each names its style in \"art_style\" and has its four picture requests.")
                + (" These replace the earlier directions; their pictures stay as earlier versions." if again else "")
                + " If you still need answers to your words questions, ask them first, one at a time.")

        def choose(board):
            _retire(board)
            board["styles"] = {"picked": pick}
            board["basis"] = _basis(board)
            board["pending"], board["proposal"], board["chosen"] = [], None, ""
            board["reached"] = "words"
            _go(board, "words")
        self._look_change(choose)
        names = ", ".join(STYLE[i]["name"] for i in pick)
        return {"ok": True, "sid": self._look_tell(text), "step": "words",
                "said": f"Asked the coach for {'one direction' if quick else 'three directions'} in {names}. "
                        + ("" if quick else "AOS draws them as soon as they are written.")}

    def _look_act_say(self, w, board, b):
        """The owner's own words from the board, sent to the coach with the step they were written at."""
        text = " ".join(str(b.get("text") or "").split())[:SAY_MAX]
        if not text:
            raise ValueError("type a message first")
        if self.planner_busy():
            raise ValueError("the coach is still working; wait for it, or stop it")
        where = {"refs": "reference pictures", "styles": "art style", "words": "directions", "choose": "directions",
                 "refine": "refine", "test": "style test", "questions": "open questions", "lock": "lock"}
        if b.get("answer"):                     # a button answering the coach's own question
            return {"ok": True, "sid": self.planner_send(STAGE, text),
                    "said": f"Answered: {text}. The coach's next message appears below."}
        sid = self.planner_send(STAGE, f"From the look board, at the {where[board['step']]} step: {text}\n\n"
                                       "Act on it: change the record or the directions as it asks, with new picture "
                                       "requests for any direction whose look changes. Start your message with one "
                                       "line saying what you changed.")
        return {"ok": True, "sid": sid, "said": "Sent to the coach. Its answer appears below, and any direction it "
                                                "changes is drawn again."}

    def _look_act_answers(self, w, board, b):
        """The owner's answers to the open questions, kept in the shared record; the coach reads them next time."""
        got = b.get("record")
        if not isinstance(got, dict):
            raise ValueError("record must hold the answers")
        clean = {}
        for k in ("feel", "avoid"):
            if k in got:
                items = got[k] if isinstance(got[k], list) else str(got[k]).split(",")
                clean[k] = [" ".join(str(x).split())[:80] for x in items if str(x).strip()][:8]
        for k, fields in (("camera", CAMERA), ("scale", ("player",)), ("ui", ("font",))):
            part = got.get(k)
            if not isinstance(part, dict):
                continue
            out = {}
            for f in fields:
                v = part.get(f)
                if v in (None, ""):
                    continue
                if f in ("distance_m", "pitch_deg", "player_screen_share"):
                    try:
                        v = float(v)
                    except (TypeError, ValueError):
                        raise ValueError(f"{k} {f.replace('_', ' ')} must be a number") from None
                    v = int(v) if v == int(v) else v
                out[f] = v if not isinstance(v, str) else " ".join(v.split())[:200]
            if out:
                clean[k] = out

        def keep(board):
            rec = board["record"]
            for k, v in clean.items():
                rec[k] = {**rec[k], **v} if isinstance(v, dict) and isinstance(rec.get(k), dict) else v
            if b.get("next"):
                _go(board, "lock")
        self._look_change(keep)
        return {"ok": True, "said": "Saved. The coach reads these with its next message."}

    def _look_tell(self, text):
        """Send the coach a message from the board; when it cannot start now it waits on the board, and the stage's
        tick sends it."""
        try:
            return self.planner_send(STAGE, text)
        except ValueError as e:
            if "still working" not in str(e):
                raise
            self._look_change(lambda board: board.update(untold=text))
            return 0

    def _look_tell_later(self):
        w = self.wizard_record()
        text = self.look_board(w).get("untold")
        if not text or self.planner_busy():
            return
        self._look_change(lambda board: board.pop("untold", None))
        try:
            self.planner_send(STAGE, text)
        except ValueError as e:
            self.log("planner", f"look: the board's message could not be sent: {e}")

    def _look_act_test(self, w, board, b):
        key = board["chosen"]
        if not key or w.get("depth") == "quick":
            raise ValueError("choose a direction first" if not key else "the Quick plan has no test set")
        if not self._look_done_pics(board["directions"][key]["pics"], FOUR):
            raise ValueError("the chosen direction still has pictures that are not drawn")
        if self.planner_busy():
            raise ValueError("the coach is still working; wait for it, or stop it")

        def start(board):
            _go(board, "test")
            board["test"], board["proposal"] = {}, None
        self._look_change(start)
        done = [board["changes"][str(i)] for s in board["directions"][key]["pics"].values() for i in s["ids"]
                if str(i) in board["changes"] and board.get("cut", 0) < i <= s["current"]]
        sid = self.planner_send(STAGE, f"Style test of direction {key}: write one picture request for each of "
                                       f"{', '.join(SEVEN)}, with \"direction\": \"test\"." + (
                                           f" First fold these accepted changes into directions.{key}: "
                                           + "; ".join(done) if done else ""))
        return {"ok": True, "sid": sid}

    def _look_act_critique(self, w, board, b):
        key = self._look_key(board, b)

        def again(board):
            board["directions"][key]["critique"] = None
        self._look_change(again)

    def _look_act_reference(self, w, board, b):
        """Add a reference picture ("data", base64), change its notes, or take it off the board ("remove")."""
        rid = b.get("picture")
        notes = {k: _lines(b.get(k)) for k in ("take", "ignore")}
        if rid:
            if not any(r["id"] == rid for r in board.get("refs") or []):
                raise ValueError("that is not a reference picture")
        else:
            try:
                data = base64.b64decode(str(b.get("data") or "").split(",")[-1], validate=True)
            except ValueError:
                raise ValueError("the picture did not arrive whole; upload it again") from None
            rid = pictures.upload(self, STAGE, REFERENCE, data)["id"]

        def change(board):
            refs = board.setdefault("refs", [])
            old = next((r for r in refs if r["id"] == rid), None)
            if b.get("remove"):
                refs.remove(old)
            elif old:
                old.update(notes)
            else:
                name = " ".join(str(b.get("name") or "").split())[:NOTE_MAX]      # the uploaded file's own name
                refs.append({"id": rid, "state": "new", "since": time.time(), **notes, **({"name": name} if name else {})})
        self._look_change(change)
        return {"ok": True, "picture": rid}

    def _look_act_reread(self, w, board, b):
        """Retry reading one reference picture."""
        refstyle.retry(self, b.get("picture"))

    def _look_act_style(self, w, board, b):
        """Keep the owner's words for a reference picture; VGAC's never write over them. Take and ignore notes sent
        with them are kept too, so saving the words never loses notes typed beside them."""
        notes = {k: _lines(b[k]) for k in ("take", "ignore") if k in b}

        def save(board):
            refstyle.save_style(board, b.get("picture"), b.get("style"))
            next(r for r in board["refs"] if r["id"] == b.get("picture")).update(notes)
        self._look_change(save)

    def _look_act_palette(self, w, board, b):
        """Check an edited palette, and with "save" keep it. Nothing is drawn: the pictures are marked old."""
        key, palette = self._look_key(board, b), b.get("palette")
        if not isinstance(palette, list) or not all(isinstance(c, dict) for c in palette):
            raise ValueError("palette must be a list of colours, each with hex, name and job")
        palette = [{k: str(c.get(k) or "").strip()[:80] for k in ("hex", "name", "job")} for c in palette]
        bad, warn = stylerecord.check({**self.look_record(w, key), "palette": palette}, final=False)
        bad = [x for x in bad if "alette" in x or "contrast_pairs" in x]
        warn = [x for x in warn if "alette" in x or "too close in brightness" in x]
        if not b.get("save"):
            return {"ok": True, "saved": False, "problems": bad, "warnings": warn}
        if bad:
            raise ValueError(" ".join(bad))
        newest = max((r["id"] for r in pictures.rows(self)), default=0)

        def save(board):
            own = board["directions"][key]
            if _colours(own["record"]) != _colours({"palette": palette}):
                own["palette_at"] = newest
            own["record"]["palette"] = palette
            board["flags"] = [f for f in board["flags"] if not f.startswith(f"direction {key}: ")]
        self._look_change(save)
        return {"ok": True, "saved": True, "problems": [], "warnings": warn}

    def _look_act_redraw(self, w, board, b):
        """Draw one picture again from its words, with the record as it is now. Earlier versions are kept."""
        test = b.get("direction") == "test"
        key = board["chosen"] if test else self._look_key(board, b)
        subject = str(b.get("subject") or "")
        slot = (board["test"] if test else (board["directions"].get(key) or {}).get("pics", {})).get(subject)
        if not slot:
            raise ValueError("there is no picture to draw again")
        asked = ""
        for rid in slot["ids"]:
            row = pictures.get(self, rid)
            if row and row["op"] == "draw" and row["asked"] and rid <= slot["current"]:
                asked = row["asked"]
        if not asked:
            raise ValueError("this picture was not drawn from words; upload a new one instead")

        def queue(board):
            board["pending"].append({"direction": "test" if test else key, "subject": subject, "prompt": asked})
            board["proposal"] = None
        self._look_change(queue)
        self.look_draw()

    # ---------------------------------------------------------------- the lock
    def _look_not_drawn(self, label, slots, subjects):
        out = []
        for subject in subjects:
            row = pictures.get(self, (slots.get(subject) or {}).get("current"))
            status = row["status"] if row else "not asked for"
            if status != "done":
                out.append(f"{label} {subject} ({status})")
        return out

    def look_lock(self, w):
        """Build the final record and what follows from it in the planning home. Returns the other files to
        commit with the stage's documents: {path: text or bytes}. ValueError says why it cannot lock."""
        board, quick = self.look_board(w), w.get("depth") == "quick"
        key = board["chosen"]
        if _stale(board):
            raise ValueError("The look cannot be locked: the references or art styles changed after the directions "
                             "were drawn. Redraw them, or keep them, on the board.")
        if not key:
            raise ValueError("The look cannot be locked: choose a direction first.")
        pics = {}
        if not quick:
            slots = board["directions"][key]["pics"]
            missing = self._look_not_drawn(f"direction {key}", slots, FOUR) \
                + self._look_not_drawn("test set", board["test"], SEVEN) \
                + [f"{p.get('direction')} {p.get('subject')} (not sent yet)" for p in board["pending"]]
            if missing:
                raise ValueError("The look cannot be locked yet; these pictures are not drawn: "
                                 + ", ".join(missing) + ".")
        record = self.look_record(w, key)
        lacks = [k for k in ("scale", "ui") if k not in record]
        if lacks:
            raise ValueError(f"The look cannot be locked: the record has no {' and no '.join(lacks)}; ask the coach.")
        made = set()
        if not quick:
            for folder, slots, subjects in (("directions/" + key, board["directions"][key]["pics"], FOUR),
                                            ("test", board["test"], SEVEN)):
                for subject in subjects:
                    row = pictures.get(self, slots[subject]["current"])
                    data, mime = pictures.image(self, row["id"])
                    ext = {"image/jpeg": "jpg"}.get(mime, mime.split("/")[1])
                    pics[f"docs/look/{folder}/{subject}.{ext}"] = data
                    by = row.get("made_by") or {}
                    models = sorted({n.split("\\")[-1] for names in (by.get("models") or {}).values() for n in names})
                    made.add(f"{by.get('tool', row['tool'])}" + (f" ({', '.join(models)})" if models else ""))
        record["approved"] = {"at": time.strftime("%Y-%m-%d")}
        if not quick:
            record["approved"].update(direction=f"directions/{key}/", test_set="test/",
                                      made_by="; ".join(sorted(made)))
        own = []
        for ref in board.get("refs") or []:
            got = pictures.image(self, ref["id"])
            if not got:
                raise ValueError(f"The look cannot be locked: reference picture {ref['id']} is missing; remove it.")
            data, mime = got
            name = f"refs/{ref['id']}.{ {'image/jpeg': 'jpg'}.get(mime, mime.split('/')[1])}"
            pics[f"docs/look/{name}"] = data
            own.append({"file": name, **{k: ref[k] for k in ("take", "ignore") if ref[k]}})
        if board["named"] or own:
            record["refs"] = list(record.get("refs") or []) + [
                {k: v for k, v in n.items() if v} for n in board["named"]] + own
        home, rubric = self.plan_home, "docs/art-bible-rubric.txt"
        mine = os.path.join(self.repo, *rubric.split("/"))
        if os.path.isfile(mine):                # a hand-written rubric must be seen, so it is kept
            self._look_put(home, rubric, open(mine, "rb").read())
        try:
            built = stylerecord.build(home, record)
        except stylerecord.StyleError as e:
            raise ValueError(str(e)) from None
        self.vgac_look_check(record)
        text = json.dumps(record, indent=2) + "\n"
        self._look_put(home, stylerecord.RECORD, text.encode("utf-8"))
        extras = {stylerecord.RECORD: text, **pics}
        for rel in built["written"]:
            if rel != planstages.ART_BIBLE:
                with open(os.path.join(home, *rel.split("/")), encoding="utf-8") as f:
                    extras[rel] = f.read()
        for line in built["problems"]:
            self.log("planner", f"look: {line}")
        return extras

    @staticmethod
    def _look_put(root, rel, data):
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
