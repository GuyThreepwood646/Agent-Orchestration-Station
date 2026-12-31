"""Which items are about how a game feels: they get the game-feel skill (aos-skills/skills/game-feel) and the
measured targets in docs/feel/targets.md (aos/projectdocs.py)."""
import re

SKILL = "game-feel"
DOC = "docs/feel/targets.md"
PACKS = ("game-unity", "game-3d")
# Task types that build or judge what is seen, heard or played, plus the two that find and measure references.
TYPES = ("feature", "bugfix", "ui", "audio", "art-2d", "asset-3d", "vgac", "unity-scene", "unity-editor",
         "playtest", "visual-check", "scene-check", "feature-review", "design", "research")
WORDS = re.compile(
    r"\b(?:(?:game[- ]?)?feels?|feeling|juic[ey]|impacts?|(?<!side )(?<!side-)effects|(?:visual|hit|particle) effect|"
    r"vfx|particles?|camera|screen ?shake|hit[- ]?stop|knock ?back|animat(?:e|es|ed|ing|ions?)|dash(?:es|ing)?|"
    r"jump(?:s|ing)?|attack(?:s|ing)?|swing(?:s|ing)?|slash(?:es|ing)?|punch(?:es|ing)?|dodg(?:e|es|ing)|"
    r"shoot(?:s|ing)?|explosions?|explode[sd]?|recoil|movement|character controller|reference clips?)\b", re.I)


def is_feel(title, description=""):
    """Whether an item concerns feel, impact, effects, camera, animation or a core action."""
    return bool(WORDS.search(f"{title or ''}\n{description or ''}"))
