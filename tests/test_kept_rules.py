"""Rules kept for other projects (aos/records.py, aos/rulekeep.py): "Also keep for other projects" on a rule
approval writes the AOS library; a project with the same pack gets one card; Adopt makes proposals, never
rules; Not now is remembered. The AOS folder is a folder under .tmp. Nothing calls a model."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from aos.records import RULES, keep_rule  # noqa: E402
from aos.telegram import Telegram  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "kept-rules")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
os.makedirs(WORK)
# The AOS folder (the one holding .aos-app.json) is a folder under .tmp, so the library is too.
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app", ".aos-app.json")
LESSONS = os.path.join(WORK, "app", "aos-library", "lessons")
UNITY, WEB = ["software", "game-unity"], ["software", "web"]
KEEP = "- Keep one scene per level under 40 objects."
LOCAL = "- Name the HUD atlas after its screen."


def project(name, packs):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init"],
                   cwd=repo, check=True)
    e = Engine(repo)
    c = e.cfg.data
    c["packs"] = packs
    e.cfg.update(c)
    e.paused = True
    return e


def propose(e, text):
    """A rule proposal from the orchestrator; returns its id."""
    e._take_records({"proposals": [{"text": text, "why": "a lesson from a game"}]}, "talk", [])
    return e.records_proposals()[-1]["id"]


def kept(e):
    return [n for n in e.needs_you() if n["kind"] == "kept_rules"]


def texts(card):
    return [r["text"] for r in card["rules"]]


def lessons(pack):
    try:
        with open(os.path.join(LESSONS, f"{pack}.md"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


alpha, beta, gamma, delta = project("alpha", UNITY), project("beta", UNITY), project("gamma", WEB), project("delta", UNITY)

# 1. Ticked: the rule is kept for its pack, and applied in the project that approved it (not offered back to it).
pid = propose(alpha, KEEP)
alpha.decide_proposal(pid, True, keep=True)
assert KEEP in alpha.records.read(RULES)
assert "- Keep one scene per level under 40 objects. (from alpha, " in lessons("game-unity"), lessons("game-unity")
assert not os.path.exists(os.path.join(LESSONS, "software.md")), "a project with more than software keeps under its packs"
assert not kept(alpha), "the project a rule came from is not asked about it"

# 2. A second project with the same pack sees one card listing the kept rule.
cards = kept(beta)
assert len(cards) == 1 and texts(cards[0]) == ["Keep one scene per level under 40 objects."], cards

# 3. Unticked: nothing is kept, so nothing is offered for that rule.
pid = propose(alpha, LOCAL)
alpha.decide_proposal(pid, True)
assert "Name the HUD" not in lessons("game-unity") and "Name the HUD" in alpha.records.read(RULES)
assert texts(kept(beta)[0]) == ["Keep one scene per level under 40 objects."]

# 4. A project with other packs (web here) is never offered a unity rule.
assert not kept(gamma), kept(gamma)

# 5. Not now: the card goes, does not come back, and makes no proposal.
beta.decide_kept(False, cards[0]["keys"])
assert not kept(beta) and beta.records_proposals() == []

# 6. Adopt: each rule becomes a proposal in the project; the rules are not written. A rule over the proposal size
# limit is not taken, so it stays on the card and is not marked offered.
LONG = "Long rule. " + "x" * 17000
keep_rule(LESSONS, ["game-unity"], LONG, "alpha", "2026-12-22")
cards = kept(delta)
assert len(cards) == 1 and texts(cards[0]) == ["Keep one scene per level under 40 objects.", LONG], cards
before = delta.records.read(RULES)
delta.decide_kept(True, cards[0]["keys"])
assert [p["text"] for p in delta.records_proposals()] == [KEEP], delta.records_proposals()
assert delta.records.read(RULES) == before, "Adopt proposes; nothing enters the rules directly"
left = kept(delta)
assert len(left) == 1 and texts(left[0]) == [LONG], "the rule that was not taken stays on the card"

# 7. The phone card offers Adopt and Not now, and Not now goes to the same call.
assert [b[1] for b in Telegram._buttons(left[0])] == ["adopt", "not now"]
assert Telegram._act(None, delta, Telegram._msg_meta(None, delta, left[0]), "not now", "not now") == "Set aside."
assert not kept(delta), "a rule set aside is not offered again"

# 8. The library holds one entry per rule, whatever the spacing or bullet of a repeat.
assert keep_rule(LESSONS, ["game-unity"], "Keep  one scene per level under 40 objects.", "gamma", "2026-12-22") == []
assert lessons("game-unity").count("Keep one scene per level") == 1

print("OK kept rules")
sys.stdout.flush()
os._exit(0)
