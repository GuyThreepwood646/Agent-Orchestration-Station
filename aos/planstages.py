"""The planning stages of the New project wizard: the table, the templates each stage starts from,
and the instruction text of a stage. Standard library only."""
import os
import re

from . import projectdocs

BUNDLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "aos-planning")

PATHS = ("app", "game")
DEPTHS = ("quick", "standard", "thorough")
_FULL = ("standard", "thorough")

BRIEF = "docs/planning/brief.md"
PRODUCT = "docs/planning/product.md"
UX = "docs/planning/ux.md"
UI_GUIDE = "docs/ui-guide.md"
DESIGN_BRIEF = "docs/design-brief.md"
ART_BIBLE = "docs/art-bible.md"
ARCHITECTURE = "docs/planning/architecture.md"
EPICS = "docs/planning/epics.md"
LIVING = (UI_GUIDE, ART_BIBLE)     # the build adds to these as it makes shared parts

# A document's template in aos-planning/templates/; {path} is "app" or "game".
TEMPLATES = {BRIEF: "brief.md", PRODUCT: "product.{path}.md", UX: "ux.md", UI_GUIDE: "ui-guide.md",
             DESIGN_BRIEF: "design-brief.md", ART_BIBLE: "art-bible.md", ARCHITECTURE: "architecture.md",
             EPICS: "epics.md"}
# Template sections a Quick plan does without; raising the depth adds them.
QUICK_LEAVES_OUT = {PRODUCT: ("Users and needs", "Measures", "Controls and camera", "First ten minutes",
                              "Progression and difficulty", "Content for version 1")}

STAGE_LIMIT = 6000          # characters of a stage's instructions
TOPICS_LIMIT = 3000         # characters of the topic blocks together

_OPUS, _SONNET = "claude-opus-5-5", "claude-sonnet-5-5"


def _stage(label, needs, depths, writes, reads=(), refs=(), default=_OPUS, turns=15, optional=False, critic=(), **more):
    """One row. writes, reads and refs are {path: tuple}; a plain tuple means the same for both paths. critic: the
    depths at which a critic reads the stage's documents."""
    both = lambda v: v if isinstance(v, dict) else {p: v for p in PATHS}  # noqa: E731
    return {"label": label, "needs": needs, "optional": optional, "depths": depths, "writes": both(writes),
            "reads": both(reads), "refs": both(refs), "default": default, "effort": "medium",
            "max_user_turns": turns, "critic": critic, **more}


_GENRE = "gds/game-types/{genre}.md"
_STORY = "gds/narrative-template.md"
_PLAN_DOCS = (PRODUCT, UX, ARCHITECTURE)
# Every document that says what version 1 has: where a requirement can be missing.
_EVERY = {"app": (BRIEF,) + _PLAN_DOCS + (UI_GUIDE,), "game": (BRIEF, DESIGN_BRIEF) + _PLAN_DOCS + (ART_BIBLE,)}

# In the order the stages are done. "after_launch" rows are not part of the strip of stages.
STAGES = {
    "quick": _stage("Quick plan", (), ("quick",),
                    {"app": (PRODUCT, ARCHITECTURE, EPICS), "game": (PRODUCT, DESIGN_BRIEF, ARCHITECTURE, EPICS)},
                    refs={"app": (), "game": (_GENRE,)}, turns=20),
    "explore": _stage("Explore", (), _FULL, (BRIEF,), default=_SONNET, optional=True),
    "brief": _stage("Brief", (), _FULL, (BRIEF,), reads=(BRIEF,), refs=("bmod/template-brief.md",),
                    default=_SONNET),
    "product": _stage("Design", ("brief",), _FULL, {"app": (PRODUCT,), "game": (PRODUCT, DESIGN_BRIEF)},
                      reads=(BRIEF,),
                      refs={"app": ("bmod/guidance-method.md",), "game": ("gds/gdd-purpose.md", _GENRE, _STORY)}, turns=20,
                      critic=("thorough",)),
    "look": _stage("Look", ("product",), _FULL, {"app": (UX, UI_GUIDE), "game": (UX, ART_BIBLE)},
                   reads=(BRIEF, PRODUCT),
                   refs={"app": ("bmod/design-md-spec.md", "bmod/design-example-shadcn.md"),
                         "game": ("bmod/design-md-spec.md", "gds/design-example-game.md")},
                   default=_SONNET, optional=True),          # skippable for a tool with no screen
    "technical": _stage("Technical", ("product", "look"), _FULL, (ARCHITECTURE,), reads=(BRIEF, PRODUCT, UX),
                        refs={"app": ("bmod/rubric-architecture.md",), "game": ("gds/unity-engine.md",)},
                        critic=("thorough",)),
    # Epics also writes the product file: its coverage pass gives a requirement to whatever another document promises.
    "epics": _stage("Epics", ("product", "technical"), _FULL, (EPICS, PRODUCT), reads=_EVERY,
                    refs=("bmod/epic-sizing-and-inception.md",), turns=10),
    "ready": _stage("Readiness", ("epics",), _FULL, (), turns=5, critic=_FULL,
                    reads={p: docs + (EPICS,) for p, docs in _EVERY.items()}),
    "epic": _stage("Next epic", ("epics",), DEPTHS, (EPICS,), reads=_EVERY, turns=5, after_launch=True),
    "change": _stage("Change the plan", (), DEPTHS, (), reads=_PLAN_DOCS + (EPICS,), turns=10, after_launch=True),
}


def stage_rows(path, depth):
    """The stages of this path and depth up to launch, in order, each with its "id"."""
    if path not in PATHS or depth not in DEPTHS:
        raise ValueError(f"unknown path or depth: {path!r}, {depth!r}")
    return [dict(row, id=sid, writes=row["writes"][path], reads=row["reads"][path], refs=row["refs"][path])
            for sid, row in STAGES.items() if depth in row["depths"] and not row.get("after_launch")]


def _written(stage, path):
    return any(os.path.isfile(os.path.join(BUNDLE, "stages", name)) for name in (f"{stage}.{path}.md", f"{stage}.md"))


def ready_depths(path):
    """The depths that can be planned for this path: every one of their stages has its instructions file."""
    return [d for d in DEPTHS if all(_written(r["id"], path) for r in stage_rows(path, d))]


def later_ready(stage, path):
    """Whether a stage of after the launch can be used: "epic" writes a thin epic in full, "change" the plan."""
    return _written(stage, path)


def _read(*parts):
    try:
        with open(os.path.join(BUNDLE, *parts), encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


def template_text(doc, path, depth, stage=None):
    """The draft a document starts from, or "" when it has no template. Explore starts only the brief's Concept."""
    name = TEMPLATES.get(doc)
    text = _read("templates", name.format(path=path)) if name else None
    if text is None:
        return ""
    out, skip = [], False
    for line in text.split("\n"):
        if line.startswith("## "):
            name = line[3:].strip()
            skip = name != "Concept" if stage == "explore" else (
                depth == "quick" and name in QUICK_LEAVES_OUT.get(doc, ()))
        elif line.startswith("<!-- Add "):          # the hint that follows a left-out section stays
            skip = False
        if not skip:
            out.append(line)
    return "\n".join(out) + "\n"


def add_missing(text, doc, path, depth):
    """The draft with the template's sections it does not have, each in its place and open: a draft begun by Explore
    or by a Quick plan has fewer than the stage that goes on with it."""
    parts = re.split(r"^(?=## )", template_text(doc, path, depth), flags=re.M)[1:]
    names = [p.split("\n", 1)[0][3:].strip() for p in parts]
    key = lambda s: projectdocs._key(s)  # noqa: E731
    for i, (name, part) in enumerate(zip(names, parts)):
        lines = text.split("\n")
        have = {key(h[1]): h[2] for h in projectdocs.headings(text) if h[0] == 2}
        if "<" in name or key(name) in have:
            continue
        part = "\n".join(x for x in part.rstrip().split("\n") if not x.startswith("<!-- Add ")).rstrip()
        at = next((have[key(n)] for n in names[i + 1:] if key(n) in have), None)
        text = text.rstrip() + "\n\n" + part + "\n" if at is None else "\n".join(lines[:at] + [part, ""] + lines[at:])
    return text


def critic_text():
    """What a critic is asked: it reads the documents of a stage, or of the whole plan, and changes nothing."""
    return _cut(_read("critic.md") or "", STAGE_LIMIT, os.path.join(BUNDLE, "critic.md"))


def _cut(text, limit, where):
    if len(text) <= limit:
        return text
    note = f"\n... (cut here; read the rest in {where})"
    head = text[:limit - len(note)]
    return (head[:head.rfind("\n")] if "\n" in head else head).rstrip() + note


def instructions(stage, path, depth, topics, variant=None):
    """The stage's instructions plus the blocks of the topics that are on. topics: {name: "yes"|"no"|"unsure"}.
    variant is accepted and ignored: a document always starts from its template."""
    short = stage == "look" and depth == "quick"          # art only: the Look stage's short form
    if stage not in STAGES or path not in PATHS or depth not in STAGES[stage]["depths"] and not short:
        raise ValueError(f"no stage {stage!r} for {path!r} at depth {depth!r}")
    for name in (f"{stage}.{path}.md", f"{stage}.md"):
        text = _read("stages", name)
        if text is not None:
            break
    else:
        raise ValueError(f"the stage {stage!r} has no instructions in aos-planning/stages yet")
    out = [_cut(text, STAGE_LIMIT, os.path.join(BUNDLE, "stages", name))]
    blocks, ruled_out = [], []
    for topic, answer in (topics or {}).items():
        if answer == "no":
            ruled_out.append(topic)
        elif answer in ("yes", "unsure"):
            block = _read("topics", os.path.basename(topic) + ".md") or f"The topic {topic} applies."
            blocks.append(("Ask this first.\n" if answer == "unsure" else "") + block)
    if ruled_out:
        blocks.insert(0, "Ruled out, do not ask again: " + ", ".join(ruled_out) + ".")
    if blocks:
        out.append(_cut("\n\n".join(blocks), TOPICS_LIMIT, os.path.join(BUNDLE, "topics")))
    return "\n\n".join(out)
