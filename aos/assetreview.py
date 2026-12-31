"""Rules for the review of made 3D assets (characters, first-person hands and arms, held items).

A game run once let primitive-built "balloon" hands through: the maker's own judge said FAIL, the reviewer accepted
"passable caricatures", integration-check screenshots were read as look approval, and each round tuned the same
tubes again. The engine applies these rules (aos/engine.py):

- The maker never approves its own asset: `look critic` is a separate one-off call with fresh context, and only its
  CRITIC line (and the geometry gate's GEOM line) counts, never the maker's own reading of a picture.
- A maker's failing GEOM, CRITIC or (for an asset) judge VERDICT line cannot be downgraded: an accept is turned into a
  send-back (maker_failures).
- Integration-check screenshots prove a route, never a look.
- After two failed rounds with the same method, the next round must switch method (switch_note).
"""
import re

# Task types that make 3D assets by their nature; other items count when their title or description names one.
ASSET_TYPES = frozenset({"asset-3d", "vgac"})
ASSET_WORDS = re.compile(r"\b(characters?|hands?|arms?|first[- ]person|gloves?|held items?|grip|creatures?|"
                         r"npcs?|player model|avatars?|gardeners?|meshe?s?|3d models?|rigs?|rigged)\b", re.I)
# Task types whose items make nothing seen: the words above in them mean something else.
NOT_ASSET_TYPES = frozenset({"art-2d", "research", "survey", "code-review", "security-review", "triage", "pillar-review",
                             "playtest", "integration-check", "balance", "audio", "creative-writing", "copy"})

GEOM_LINE = re.compile(r"^\W*GEOM:\s*(PASS|FAIL)\b.*$", re.M | re.I)
CRITIC_LINE = re.compile(r"^\W*CRITIC:\s*(pass|repair|regenerate|replace_with_library)\b.*$", re.M | re.I)
VERDICT_LINE = re.compile(r"^\W*VERDICT:\s*(PASS|FAIL|UNSURE)\b.*$", re.M | re.I)
METHOD_LINE = re.compile(r"^\W*METHOD:\s*(.+?)\s*$", re.M | re.I)
# The skill for judging 3D assets (aos-skills/skills/asset-review-3d), and the check types that get it for 3D work.
REVIEW_SKILL = "asset-review-3d"
REVIEW_SKILL_TYPES = ("visual-check", "scene-check")
SWITCH_AFTER = 2            # failed rounds with one method before the next must use another


def is_asset_item(task_type, title="", description=""):
    """Whether an item makes or changes a 3D character, hands or arms, or a held item."""
    if task_type in ASSET_TYPES:
        return True
    if task_type in NOT_ASSET_TYPES:
        return False
    return bool(ASSET_WORDS.search(f"{title or ''}\n{description or ''}"))


def _last(rx, text):
    found = list(rx.finditer(text or ""))
    return found[-1] if found else None


def maker_failures(report, asset=True):
    """The maker's own failing audit lines in its report, the last of each kind: a GEOM: FAIL, a CRITIC line other
    than pass, and for an asset a judge VERDICT: FAIL or UNSURE. A reviewer may not accept past them."""
    out = []
    g = _last(GEOM_LINE, report)
    if g and g.group(1).upper() == "FAIL":
        out.append(g.group(0).strip())
    c = _last(CRITIC_LINE, report)
    if c and c.group(1).lower() != "pass":
        out.append(c.group(0).strip())
    v = _last(VERDICT_LINE, report)
    if asset and v and v.group(1).upper() != "PASS":
        out.append(v.group(0).strip())
    return out


def method_of(report):
    """The build method a maker's report names on its METHOD line, normalised, or None."""
    m = _last(METHOD_LINE, report)
    return re.sub(r"\s+", " ", m.group(1).strip().lower())[:80] if m else None


def switch_note(history):
    """history: [(method or None, failed)] for the attempts so far, oldest first. When the last SWITCH_AFTER all failed
    with the same method (or named none), the text that tells the next round to switch, else ""."""
    if len(history) < SWITCH_AFTER:
        return ""
    tail = history[-SWITCH_AFTER:]
    if not all(failed for _, failed in tail):
        return ""
    methods = {m for m, _ in tail}
    if len(methods) != 1:
        return ""
    method = next(iter(methods))
    named = f"with the method \"{method}\"" if method else "without a change of method"
    return (f"\n\n## Switch method\nThe last {SWITCH_AFTER} rounds failed the look audit {named}. This round must not "
            "repeat it: regenerate the asset by a different route (a sculpted or generated mesh instead of code-built "
            "shapes, another generator or prompt route), or replace it with a library or base asset and adapt that. "
            "Do not tune the same parts again and do not lower the bar to accept. Name the new method on a line "
            "`METHOD: <method>` in your report.")


def banned_method(history):
    """The method a switch note forbids, or None."""
    return history[-1][0] if switch_note(history) and history[-1][0] else None


# Added to the brief of a session that makes or changes a 3D asset. {look} is the look command's path.
MAKER_RULES = """## Auditing a 3D asset you made
You do not approve your own asset. Your own reading of a picture is not approval; only these count:
1. The geometry gate, before any picture is judged (no model, seconds):
    python -X utf8 {look} geom <asset file> --type character|hands|item [--item <held item file>] [--style <style sheet>]
   For code-built or engine-built meshes, export the mesh from a capture test first (OBJ or GLB, see docs/game-dev.md)
   and run the gate on that. A hard failure ends the round: fix its causes, do not ask the critic.
2. The review set (headless Blender): python -X utf8 {look} views <asset file> --type <type> --ref <reference> [--prev <previous best>]
   For engine captures: six neutral views, crops of the hands and face (`look crop`, never shrunk), the in-game camera
   view and a black silhouette.
3. The critic, a separate call with fresh context:
    python -X utf8 {look} critic --views <review set folder> --type <type> --ref <reference> [--prev <previous best>] [--mesh <asset file>] [--held]
   --ref is required for characters and hands: the asset's concept turnaround (docs/look/concept/<asset>/front.png,
   hands.png for hands, unless the art bible names another folder), else a library asset of the target quality.
   Its sheet.md there (head units, height, triangle budget) is the --style for geom.
Copy into your report, exactly as printed, the last GEOM line and the last CRITIC line, and add a line
`METHOD: <how the asset was built>` (for example: code-built shapes, Blender sculpt, TRELLIS via VGAC, library base mesh).
A GEOM: FAIL or a CRITIC other than pass is a failed audit: say so, and report the defects and fixes it gave; never
describe the asset as acceptable past it. Screenshots from an integration check prove a route, not a look."""

# Added to the brief of a 2D art item (task type art-2d): a picture, judged by the art bible and the approved
# direction, with no geometry gate and no critic (those are for a 3D model).
ART_2D_RULES = """## Making 2D art
This item makes pictures, not a 3D model: there is no geometry gate and no critic run.
- Save each picture the item asks for in your evidence folder (see the pictures section below), under the file name
  the item gives.
- Check each picture yourself against the art bible (palette, shapes, materials, ui tokens) and against the approved
  direction pictures listed in your brief. Say in your report which of them it matches and where it departs.
- A picture that breaks the art bible or the approved direction is not done: make a new one."""

# Art types whose finished items must carry a picture (0.5). A vgac session can run only its helper, which saves no
# picture, so its pictures come from the asset check AOS adds after it (CHECK_BRIEF).
PICTURE_TYPES = frozenset({"asset-3d", "art-2d"})
ART_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".fbx", ".glb", ".gltf", ".obj", ".blend")
TEXTURE_NAME = re.compile(r"(albedo|base_?colou?r|diffuse|normal|rough|metal|smooth|occlusion|emissi|specular|height|"
                          r"mask|_orm|_ao)", re.I)
_BEFORE = re.compile(r"(?:^|[-_ .])before(?![a-z])", re.I)
_AFTER = re.compile(r"(?:^|[-_ .])after(?![a-z])", re.I)

# Added to the brief of a session that makes or changes art.
EVIDENCE_RULES = """## Pictures of your work
Your result must show the work. Save the pictures in your evidence folder; with none, AOS sends the item back
before any review.
- Frame each picture closely, so the thing you made fills most of it and its details can be read.
- If you changed or replaced art the game already has, save the old look as a file whose name starts with
  `before` and the new one as a file whose name starts with `after` (before-lantern.png, after-lantern.png), from
  the same angle, distance and light, so they can be read side by side. Both are required.
- In your report, give each picture a one-line caption: the file name, what it shows and from where."""

# A question about how something should look is answered from pictures (aos/pickq.py reads the OPTION lines).
MOCKUP_RULE = """## Questions about looks
A question about how something should look comes with one mockup picture per answer: the same view, size and light,
so only the asked thing differs. Save them in your evidence folder and name each at the end of its answer:
OPTION: <the answer> (picture: <file name>). AOS makes the side-by-side sheet and a button per answer from them."""
EVIDENCE_RULES += "\n\n" + MOCKUP_RULE


def missing_pictures(names, replaced):
    """What an art item's pictures lack, or "". names: the picture file names it has; replaced: the art files of
    the game it changed or removed."""
    if not names:
        return "No picture shows the work. Save close pictures of it in your evidence folder, each with a caption."
    if replaced and not (any(_BEFORE.search(n) for n in names) and any(_AFTER.search(n) for n in names)):
        return ("It changes art the game already has (" + ", ".join(replaced[:5]) + ") without a before and an after "
                "picture. Save both in your evidence folder, named before-... and after-..., from the same view.")
    return ""


# The task of the check AOS adds after a vgac item (0.1). {look} is the look command's path.
CHECK_BRIEF = """Check the models VGAC made for #{iid} ({title}) before anything uses them. You judge; change no file.

The exported models, each with the kind to check it as:
{assets}

For each model, in this order (--set goes to geom only; when a model has it, run the critic without --mesh):
1. python -X utf8 {look} geom "<file>" --type <kind> <its --set, if any>
2. python -X utf8 {look} views "<file>" --type <kind>   (add --ref <concept front picture> when there is one)
3. python -X utf8 {look} critic --views <review set folder> --type <kind> --mesh "<file>"   (add --ref the same;
   characters and hands need one: docs/look/concept/<asset>/front.png, unless the art bible names another folder)
A geometry FAIL ends that model's check: do not ask the critic about it.
Keep the review pictures in your evidence folder: a check with no picture does not count.

End your report with one block per model, copying the two lines exactly as printed:
ASSET: <the model's name from the list above>
<the GEOM line>
<the CRITIC line>
If a command could not run (no Blender, no picture model), say so and leave the line out; never write one yourself.

What the assets are for:
{description}

The VGAC item's report:
{report}"""


def kind_for(name, kinds):
    """The kind a report's KIND lines give the model name (a file stem): the line naming it exactly (case and
    extension aside), else the one line whose name is part of it, when only one is. kinds: {line name: kind}."""
    bare = lambda n: re.sub(r"\.(fbx|glb|gltf|obj)$", "", n.strip("`*_ ").lower())
    by = {bare(k): v for k, v in kinds.items()}
    name = bare(name)
    # Hand off names a file <asset name>_<8 characters of its id>: the asset's own name is exact too.
    for exact in (name, re.sub(r"_[0-9a-f]{8}$", "", name)):
        if exact in by:
            return by[exact]
    part = [v for k, v in by.items() if k and k in name]
    return part[0] if len(part) == 1 else ""


def asset_blocks(report):
    """A check report's text under each of its ASSET lines, by lower-cased name."""
    parts = re.split(r"^\W*ASSET:[ \t]*(.+?)[ \t]*$", report or "", flags=re.M)
    return {name.strip("`*_ ").lower(): body for name, body in zip(parts[1::2], parts[2::2])}


def check_results(report, names):
    """A check report read per model: (failed, missing). failed: [(name, the failing line)]; missing: the names
    with no verdict. A model passes only with GEOM: PASS and CRITIC: pass in its own ASSET block."""
    blocks = asset_blocks(report)
    failed, missing = [], []
    for name in names:
        body = blocks.get(name.lower(), "")
        g, c = _last(GEOM_LINE, body), _last(CRITIC_LINE, body)
        if g and g.group(1).upper() == "FAIL":
            failed.append((name, g.group(0).strip()))
        elif c and c.group(1).lower() != "pass":
            failed.append((name, c.group(0).strip()))
        elif not g or not c:
            missing.append(name)
    return failed, missing


# Added to the review rules of an item that makes or changes a 3D asset.
REVIEWER_RULES = """- 3D asset: approval comes from the geometry gate and the critic (`look critic`, a fresh call), never from the
  maker's own reading of a picture and never from integration-check screenshots, which prove only a route.
- A failing GEOM line, a CRITIC line other than pass, or a judge VERDICT: FAIL in the maker's report stands: you may not
  downgrade it ("passable", "acceptable stylisation"). AOS turns an accept past one into a send-back.
- Check the evidence yourself with the critic when the report gives no CRITIC line: the rubrics and checklists are
  built in (`look critic --type character|hands|item --ref <reference>` or `look judge --rubric hands --ref ...`), so
  you need write no file. A missing CRITIC line on a character, hands or held item is a send-back.
- A held item: the hand meets it (no gap, nothing through the palm) and the fingers wrap it."""

# Added to every integration-check session.
INTEGRATION_LOOK_NOTE = """## Screenshots in this check
Your screenshots prove that a feature is reachable. They are never approval of how anything looks: do not say an
asset, character or hand looks right, and never cite your captures as look approval. Look is judged by the critic
in its own item."""
