"""Reads the model-router skill and the project's training document at run time.

Only the sections each prompt needs are pasted in, so prompts stay small (skill section 11) and
edits to the skill or the training document take effect on the next plan, brief or review.
"""
import os
import re

# Used when the skill is not installed, so AOS still applies the same discipline.
FALLBACK = {
    "route": ("Default every item to the cheapest tier. Choose a higher tier only when the task is complex "
              "enough to need it, and name the specific way the cheaper model would fall short; a label such "
              "as 'debugging' is not a reason. Designs, interfaces and test oracles that later work is judged "
              "by warrant a higher tier."),
    "split": ("Piece size matters more than model choice. One item per small unit: a file, a module, a few "
              "pages of a doc. For coding, name the targeted test or build command that checks the item."),
    "review": ("Read the diff at the key functions and risky changes. Check scope: nothing outside the brief, "
               "no leftover debug flags, skipped tests or dead code. Check that new tests would fail without "
               "the change. Sniff-test every result, pass or fail. Send back numbered findings, each specific "
               "enough to act on without asking."),
}


def _expand(path):
    return os.path.abspath(os.path.expanduser(path)) if path else ""


def sections(text, level=2):
    """Heading -> body for every '## ' heading (or '### ' with level=3)."""
    marks = "#" * level + " "
    out, head, buf = {}, None, []
    for line in text.splitlines():
        if line.startswith(marks):
            if head is not None:
                out[head] = "\n".join(buf).strip()
            head, buf = line[len(marks):].strip(), []
        elif head is not None:
            buf.append(line)
    if head is not None:
        out[head] = "\n".join(buf).strip()
    return out


def _pick(secs, *needles):
    parts = []
    for n in needles:
        for h, body in secs.items():
            if n.lower() in h.lower():
                parts.append(f"### {h}\n{body}")
                break
    return "\n\n".join(parts)


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


class Policy:
    def __init__(self, cfg):
        self.cfg = cfg

    @property
    def skill_dir(self):
        """The model-router skill in use. "aos:<name>", and the old default ~/.claude/skills/model-router
        that configs made before skills were bundled still hold, mean the copy in aos-skills/."""
        from .skills import BUNDLED
        v = (self.cfg["skill_dir"] or "").strip()
        if v.startswith("aos:"):
            return os.path.join(BUNDLED, v[4:])
        if v.replace("\\", "/").rstrip("/") == "~/.claude/skills/model-router":
            return os.path.join(BUNDLED, "model-router")
        return _expand(v)

    def skill_found(self):
        return os.path.isfile(os.path.join(self.skill_dir, "SKILL.md"))

    def _skill(self, rel):
        return _read(os.path.join(self.skill_dir, rel))

    def plan_rules(self):
        """Routing and splitting rules for the orchestrator's plan prompt."""
        secs = sections(self._skill("SKILL.md"))
        text = _pick(secs, "Pick the route", "Split into small pieces")
        if not text:
            return FALLBACK["route"] + "\n\n" + FALLBACK["split"]
        # The skill's tables name Claude Code agent calls; in AOS the tiers stand in for them.
        return (text + "\n\nIn this application the model tiers are named cheap, mid and top for each task type; "
                "cheap stands for the skill's Haiku default. Ignore the 'Agent call' column: the app starts "
                "the sessions.")

    def review_rules(self):
        secs = sections(self._skill("references/review-and-trials.md"))
        text = _pick(secs, "Reviewing a helper", "Send-backs", "trustworthy test", "Sniff-test", "ways a result lies")
        return text or FALLBACK["review"]

    # ------------------------------------------------------------------ training document
    def training_path(self):
        p = os.path.expanduser(self.cfg["training_doc"] or "")
        if not p:
            # The records' RULES.md (aos/records.py), where the training document moves; before that, or
            # when git tracks .aos, .aos/TRAINING.md.
            rules = os.path.join(self.cfg.dir, "records", "RULES.md")
            return rules if os.path.isfile(rules) else os.path.join(self.cfg.dir, "TRAINING.md")
        return p if os.path.isabs(p) else os.path.join(self.cfg.repo, p)   # relative paths are from the repo

    def training(self, limit=12000):
        text = _read(self.training_path())
        return text[:limit] + ("\n... (truncated)" if len(text) > limit else "")

    def brief_background(self, limit=4000):
        """The training document's Briefs section: pasted, not paraphrased, into every brief."""
        secs = sections(_read(self.training_path()))
        body = next((b for h, b in secs.items() if re.search(r"\bbriefs?\b", h, re.I)), "")
        return body[:limit]

    def tried_and_dropped(self, store, limit=30):
        rows = store.query(
            "SELECT id, title, status, notes, review FROM work_items WHERE status IN "
            "('cancelled','failed','no_changes','test_failed','sent_back','conflict') ORDER BY id DESC LIMIT ?",
            (limit,))
        lines = []
        for r in rows:
            why = (r["review"] or r["notes"] or "").replace("\n", " ")[:200]
            lines.append(f"- #{r['id']} {r['title']} [{r['status']}]: {why}")
        return "\n".join(lines)
