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
NOT_ASSET_TYPES = frozenset({"research", "survey", "code-review", "security-review", "triage", "pillar-review",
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
