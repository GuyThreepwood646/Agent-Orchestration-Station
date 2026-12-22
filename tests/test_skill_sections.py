"""Inline skill briefs paste only the sections a worker needs (aos/skills.py inline_text).
Uses the real unity-engineer skill, and a fake skill with no '## ' headings. No agents, no store."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from aos import skills  # noqa: E402
from aos.policy import sections  # noqa: E402

WORK = os.path.join(ROOT, ".tmp", "skill-sections")
SKILL_DIR = os.path.join(skills.BUNDLED, "unity-engineer").replace("\\", "/")
SKILL_TEXT = open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
SKILL_TEXT = re.sub(r"^---.*?---\s*", "", SKILL_TEXT, flags=re.S)
SIZE_CAP = 7000


def inline_brief(repo, name="unity-engineer", text_mode=False, inline=True):
    return skills.brief_section([name], repo, WORK, "claude", text_mode, inline=inline)


def skill_block(out, name):
    """The part of a brief from this skill's heading to the end of the brief."""
    return out.split(f"### Skill: {name}", 1)[1]


def first_line(body):
    return next(line for line in body.splitlines() if line.strip())


def test_unity_engineer_inline_is_small_and_keeps_needed_sections():
    out = inline_brief(os.path.join(WORK, "repo-unity"))
    block = skill_block(out, "unity-engineer")
    assert len(block) <= SIZE_CAP, f"inline unity-engineer is {len(block)} characters, cap {SIZE_CAP}"
    secs = sections(SKILL_TEXT)
    for h in ("The job and its definition of done", "How to think", "Not your job"):
        assert secs[h] in block, f"craft section not whole: {h}"
    assert block.index("## How to think") < block.index("## Not your job")
    other = [line for line in block.splitlines() if line.startswith("Other sections of this skill")]
    assert len(other) == 1, "missing the other-sections line"
    assert f"(read {SKILL_DIR}/SKILL.md when the task needs them): " in other[0]
    assert "Who you are" in other[0] and "Workflow" in other[0]
    assert "How to think" not in other[0], "a kept section is named as other"
    assert f"Its folder is {SKILL_DIR}:" in block, "the existing folder line is gone"


def test_every_bundled_skill_keeps_its_craft_under_the_cap():
    for name in sorted(os.listdir(skills.BUNDLED)):
        text = open(os.path.join(skills.BUNDLED, name, "SKILL.md"), encoding="utf-8").read()
        text = re.sub(r"^---.*?---\s*", "", text, flags=re.S)
        out = skills.inline_text(text, "F")
        assert len(out) <= SIZE_CAP, f"{name}: {len(out)}"
        for h in sections(text):
            if h.lower().startswith(("how to think", "quality bar", "not your job")):
                assert f"## {h}\n" in out, f"{name} lost {h}"


def test_a_long_workflow_does_not_push_out_the_craft_and_cuts_fall_between_parts():
    steps = "".join(f"{i}. step {i} " + "w" * 200 + "\n" for i in range(1, 60))
    think = "".join(f"- idea {i} " + "t" * 200 + "\n" for i in range(1, 60))
    text = ("# Fake\n\n## Workflow\n" + steps + "\n## How to think\n" + think +
            "\n## Quality bar\nBar body.\n\n## Not your job\nNot body.\n")
    out = skills.inline_text(text, "F")
    assert len(out) <= SIZE_CAP
    assert "Bar body." in out and "Not body." in out and "- idea 1 " in out
    assert out.index("## How to think") < out.index("## Quality bar")
    for line in out.splitlines():
        if line.startswith("- idea "):
            assert line.endswith("t" * 200), "cut inside a list item"
    assert "Cut short above (the rest is in F/SKILL.md): How to think" in out
    assert "Other sections of this skill (read F/SKILL.md when the task needs them): Workflow" in out


def test_the_nearly_empty_skills_now_carry_their_method():
    repo = os.path.join(WORK, "repo-empty")
    wanted = {"product-reviewer": ["## Method"],
              "project-survey": ["## What you do", "## Output: the exact format", "## Candidate contracts",
                                 "- **Candidate contracts.**", "## Read in this order"],
              "vgac-unity-assets": ["`vgac.py health`", "## Quality bar"]}
    for name, parts in wanted.items():
        block = skill_block(inline_brief(repo, name=name), name)
        assert len(block) <= SIZE_CAP, f"{name}: {len(block)}"
        for part in parts:
            assert part in block, f"{name} lost {part}"


def test_skill_without_headings_is_cut_with_its_path():
    repo = os.path.join(WORK, "repo-plain")
    folder = os.path.join(repo, ".claude", "skills", "plain").replace("\\", "/")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "SKILL.md"), "w", encoding="utf-8") as f:
        f.write("---\nname: plain\ndescription: a plain skill\n---\n" + "plain text line\n" * 900)
    out = inline_brief(repo, name="plain")
    block = skill_block(out, "plain")
    assert f"(shortened; the rest is in {folder}/SKILL.md)" in block
    assert len(block) < 6000 + 1000, f"no-heading skill was not cut: {len(block)} characters"
    assert "Other sections of this skill" not in block


def test_non_inline_briefs_are_unchanged():
    repo = os.path.join(WORK, "repo-unity")
    lean = inline_brief(repo, inline=False)
    assert "### Skill:" not in lean
    assert "- `aos-skills:unity-engineer`: load it with the Skill tool first and follow it." in lean
    text = inline_brief(repo, text_mode=True, inline=True)
    assert "## How to think" in text and "Other sections of this skill" not in text, "text mode changed"
    assert "...(shortened)" in text and len(text) > 6000, "text mode should still paste the body up to 6000"


def test_game_skills_keep_their_unattended_rules_in_a_lean_brief():
    """A session cannot ask anyone, so each game skill says what to do instead, and the cut keeps all of it."""
    for name in ("art-director", "game-mechanics-designer", "game-playtester", "game-playtest-harness",
                 "narrative-designer", "qa-engineer", "release-triage", "systems-balance-analyst",
                 "unity-engineer", "vgac-unity-assets"):
        text = open(os.path.join(skills.BUNDLED, name, "SKILL.md"), encoding="utf-8").read()
        rules = sections(text)["Rules under AOS"]
        assert "cannot ask" in rules and "assumption" in rules and "finding" in rules, name
        assert f"## Rules under AOS\n{rules}" in skills.inline_text(text, "F"), f"{name} lost its AOS rules"
    harness = open(os.path.join(skills.BUNDLED, "game-playtest-harness", "SKILL.md"), encoding="utf-8").read()
    assert "AOS_EVIDENCE" in harness and "into `AOS_SCRATCH`" not in harness   # captures outlive the session


def test_art_director_colour_table_is_look_colors_under_aos():
    """Under AOS the colour inventory is `look colors`; the script stays for use outside AOS."""
    text = open(os.path.join(skills.BUNDLED, "art-director", "SKILL.md"), encoding="utf-8").read()
    rules = sections(text)["Rules under AOS"]
    assert "`look colors <ui source roots>" in rules and "color_inventory.py" not in rules, rules
    assert "under AOS, `look colors" in text and "under AOS use `look sheet`, `look contrast` and `look colors`" in text
    assert "`look colors <ui source roots>" in skills.inline_text(text, "F"), "the AOS rule was cut from the brief"


if __name__ == "__main__":
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK, exist_ok=True)
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all skill section tests passed")
