"""Inline skill briefs paste only what a worker needs (aos/skills.py inline_text): a skill's "Rules under AOS"
section alone when it has one, else a digest of its sections. Uses the real bundled skills and fake ones.
No agents, no store."""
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
SIZE_CAP = 7000
FAKE = """---
name: fake
description: a fake skill
---
# Fake

Intro line.

## Who you are
Role text.

## The job and its definition of done
Done body.

## How to think
Think body.

## Not your job
Hand-off body.
"""


def skill_text(name):
    text = open(os.path.join(skills.BUNDLED, name, "SKILL.md"), encoding="utf-8").read()
    return re.sub(r"^---.*?---\s*", "", text, flags=re.S)


def brief(repo, name, text_mode=False, inline=True, workflow=False):
    return skills.brief_section([name], repo, WORK, "claude", text_mode, inline=inline, workflow=workflow)


def skill_block(out, name):
    """The part of a brief after this skill's heading line."""
    return out.split(f"### Skill: {name}\n", 1)[1]


def fake_repo(name, text):
    repo = os.path.join(WORK, f"repo-{name}")
    folder = os.path.join(repo, ".claude", "skills", name)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "SKILL.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return repo, folder.replace("\\", "/")


def test_a_skill_with_the_section_gets_it_alone_in_lean_and_text_mode():
    repo = os.path.join(WORK, "repo-bundled")
    folder = os.path.join(skills.BUNDLED, "unity-engineer").replace("\\", "/")
    rules = sections(skill_text("unity-engineer"))["Rules under AOS"]
    want = (f"## Rules under AOS\n{rules}\n\n"
            f"The whole skill, with its workflow and references, is in {folder}/SKILL.md.")
    lean = skill_block(brief(repo, "unity-engineer"), "unity-engineer")
    assert lean == f"Its folder is {folder}: paths in it such as scripts/ or references/ are under that folder " \
                   f"(the skill dir).\n\n{want}", lean
    text = skill_block(brief(repo, "unity-engineer", text_mode=True), "unity-engineer")
    assert text.startswith(f"## Rules under AOS\n{rules}\n\n## Workflow\n"), "text mode lost the section or workflow"


def test_haiku_and_local_models_also_get_the_workflow_within_the_cap():
    assert "workflow" in skills.KEEP_RANKS[skills.WORKFLOW_RANK]
    repo = os.path.join(WORK, "repo-bundled")
    qa = sections(skill_text("qa-engineer"))
    block = skill_block(brief(repo, "qa-engineer", workflow=True), "qa-engineer")
    assert f"## Rules under AOS\n{qa['Rules under AOS']}\n\n## Workflow\n{qa['Workflow']}\n\nThe whole skill" in block
    assert "## Workflow" not in skill_block(brief(repo, "qa-engineer"), "qa-engineer"), "lean without workflow"
    skip = skill_block(brief(repo, "senior-fullstack-engineer", workflow=True), "senior-fullstack-engineer")
    assert "## Workflow" not in skip, "a skill in WORKFLOW_SKIP got its workflow"
    for name in sorted(os.listdir(skills.BUNDLED)):
        text = skill_text(name)
        if skills.aos_section(text):
            out = skills.inline_text(text, os.path.join(skills.BUNDLED, name).replace("\\", "/"), workflow=True)
            assert len(out) <= skills.INLINE_CAP, f"{name}: {len(out)}"
            assert ("\n\n## " in out.split("## Rules under AOS\n", 1)[1]) != (name in skills.WORKFLOW_SKIP), name


def test_a_skill_without_it_keeps_the_digest_without_hand_offs():
    repo, folder = fake_repo("fake", FAKE)
    block = skill_block(brief(repo, "fake"), "fake")
    assert "## What good looks like for this craft (the item's pass mark decides done)\nDone body." in block
    assert "definition of done" not in block and "Hand-off body." not in block and "## Not your job" not in block
    assert "## How to think\nThink body." in block
    assert block.index("## What good looks like") < block.index("## How to think")
    text = skill_block(brief(repo, "fake", text_mode=True), "fake")
    assert text.startswith("# Fake") and "## Not your job" in text, "text mode without the section changed"


def test_every_shipped_section_fits_and_holds_only_craft():
    with_section = 0
    for name in sorted(os.listdir(skills.BUNDLED)):
        rules = skills.aos_section(skill_text(name))
        if rules:
            with_section += 1
            assert len(rules) <= skills.AOS_SECTION_CAP, f"{name}: {len(rules)} characters"
            assert not re.search(r"not your job|definition of done|you are a", rules, re.I), name
    assert with_section >= 12, with_section


def test_digest_skills_keep_their_craft_under_the_cap():
    for name in sorted(os.listdir(skills.BUNDLED)):
        text = skill_text(name)
        if skills.aos_section(text):
            continue
        out = skills.inline_text(text, "F")
        assert len(out) <= SIZE_CAP, f"{name}: {len(out)}"
        for h in sections(text):
            if h.lower().startswith(("how to think", "quality bar")):
                assert f"## {h}\n" in out, f"{name} lost {h}"


def test_a_long_workflow_does_not_push_out_the_craft_and_cuts_fall_between_parts():
    steps = "".join(f"{i}. step {i} " + "w" * 200 + "\n" for i in range(1, 60))
    think = "".join(f"- idea {i} " + "t" * 200 + "\n" for i in range(1, 60))
    text = "# Fake\n\n## Workflow\n" + steps + "\n## How to think\n" + think + "\n## Quality bar\nBar body.\n"
    out = skills.inline_text(text, "F")
    assert len(out) <= SIZE_CAP
    assert "Bar body." in out and "- idea 1 " in out
    assert out.index("## How to think") < out.index("## Quality bar")
    for line in out.splitlines():
        if line.startswith("- idea "):
            assert line.endswith("t" * 200), "cut inside a list item"
    assert "Cut short above (the rest is in F/SKILL.md): How to think" in out
    assert "Other sections of this skill (read F/SKILL.md when the task needs them): Workflow" in out


def test_the_tool_skills_keep_their_method():
    repo = os.path.join(WORK, "repo-bundled")
    wanted = {"project-survey": ["## What you do", "## Output: the exact format", "## Candidate contracts",
                                 "- **Candidate contracts.**", "## Read in this order"],
              "vgac-unity-assets": ["`vgac.py health`", "## Quality bar", "## Rules when unattended"]}
    for name, parts in wanted.items():
        block = skill_block(brief(repo, name), name)
        assert len(block) <= SIZE_CAP, f"{name}: {len(block)}"
        for part in parts:
            assert part in block, f"{name} lost {part}"


def test_skill_without_headings_is_cut_with_its_path():
    repo, folder = fake_repo("plain", "---\nname: plain\ndescription: a plain skill\n---\n" + "plain text line\n" * 900)
    block = skill_block(brief(repo, "plain"), "plain")
    assert f"(shortened; the rest is in {folder}/SKILL.md)" in block
    assert len(block) < 6000 + 1000, f"no-heading skill was not cut: {len(block)} characters"
    assert "Other sections of this skill" not in block


def test_non_inline_briefs_are_unchanged():
    repo = os.path.join(WORK, "repo-bundled")
    lean = brief(repo, "unity-engineer", inline=False)
    assert "### Skill:" not in lean
    assert "- `aos-skills:unity-engineer`: load it with the Skill tool first and follow it." in lean


def test_art_director_colour_table_is_look_colors_under_aos():
    """Under AOS the colour inventory is `look colors`; the script stays for use outside AOS."""
    text = skill_text("art-director")
    rules = sections(text)["Rules under AOS"]
    assert "`look colors <ui source roots>" in rules and "color_inventory.py" not in rules, rules
    assert "under AOS, `look colors" in text and "under AOS use `look sheet`, `look contrast` and `look colors`" in text
    harness = skill_text("game-playtest-harness")
    assert "AOS_EVIDENCE" in harness and "into `AOS_SCRATCH`" not in harness   # captures outlive the session


if __name__ == "__main__":
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK, exist_ok=True)
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all skill section tests passed")
