"""Escalation depends on why the reviewer sent an attempt back: bug, tests and other send-backs count toward
the move up a tier; spec send-backs do not and consult the orchestrator after review.spec_rounds; scope
consults once; style counts once; a hard cap stops any loop on one tier; no kind counts as before."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "escalate-reasons")
PY = sys.executable


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
sh(repo, "git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
sh(repo, "git", "add", "-A")
sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

e = Engine(repo)
e.set_paused(True)
c = e.cfg.data
f = {"provider": "fake", "model": "m"}
c["providers"]["fake"] = {"kind": "agent", "cmd": [PY, "-c", "pass"], "prompt_via": "stdin", "local": False,
                          "max_concurrent": 10}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {"cheap": f, "mid": f, "top": f}}}
c["orchestrator"] = {"provider": "fake", "model": "m"}
c["review"] = {"enabled": False, "max_rounds_per_tier": 3}      # escalate_on and spec_rounds: the defaults
c["routing_log"] = ""
e.cfg.update(c)

consults = []
e._consult_run = lambda iid, sit, det, rt: consults.append((iid, sit))


def start():
    consults.clear()
    return e.store.get("work_items", e.create_item("x", "Do x.", "t", ["a.py"]))


def back(item, kind, n=1):
    """Send item back n times with the reviewer's kind; each send-back reviews the newest attempt.
    Returns the newest item (the one a send-back queued), or the last one reviewed if none was queued."""
    for _ in range(n):
        e.store.update("work_items", item["id"], review_kind=kind)
        new = e._send_back(e.store.get("work_items", item["id"]), ["1. fix it"], "review: fix it", kind=kind)
        if not new:
            return item
        item = e.store.get("work_items", new)
    return item


# 1. Bug send-backs: two stay on the tier, the third moves up, and the reason says why.
it = start()
it = back(it, "bug", 2)
assert it["tier"] == "cheap" and it["round"] == 3, (it["tier"], it["round"])
it = back(it, "bug")
assert it["tier"] == "mid", it["tier"]
assert it["tier_reason"] == "escalate after 3 rounds", it["tier_reason"]
assert "moved up: 3 send-backs (3 bug)" in (it["notes"] or ""), it["notes"]
esc = e.store.query("SELECT reason FROM escalations ORDER BY id DESC LIMIT 1")[0]["reason"]
assert esc.startswith("moved up: 3 send-backs"), esc
assert not consults, consults

# 2. Tests and other count the same way.
it = start()
it = back(back(back(it, "tests"), "other"), "tests")
assert it["tier"] == "mid", it["tier"]

# 3. Spec send-backs never move up a tier; the second consults the orchestrator, and the item waits.
it = start()
it = back(it, "spec")
assert it["tier"] == "cheap" and not consults and "kept on tier: spec" in (it["notes"] or ""), (it["tier"], it["notes"])
last = back(it, "spec")
assert last["id"] == it["id"], "the second spec send-back should wait for the orchestrator, not queue an attempt"
assert [s for _, s in consults] == ["unclear_pass_mark"], consults
assert "orchestrator consulted" in (e.store.get("work_items", it["id"])["notes"] or "")

# 4. A scope send-back consults once; later ones just retry on the tier.
it = start()
same = back(it, "scope")
assert same["id"] == it["id"] and [s for _, s in consults] == ["scope_creep"], consults
nxt = e._next_attempt(e.store.get("work_items", it["id"]), "scope advised", "Stay inside it.", None,
                      tier_override="cheap")
nxt = back(e.store.get("work_items", nxt), "scope", 2)
assert nxt["tier"] == "cheap" and len(consults) == 1, (nxt["tier"], consults)

# 5. Style counts once per tier: it cannot move an item up by itself.
it = start()
it = back(it, "style", 3)
assert it["tier"] == "cheap", it["tier"]
it = start()                       # one style send-back counts (once), so two bugs after it reach three
it = back(back(back(back(it, "style"), "style"), "bug"), "bug")
assert it["tier"] == "mid", it["tier"]

# 6. The hard cap: a tier never runs more than twice max_rounds_per_tier rounds, whatever the kinds.
c["review"]["spec_rounds"] = 20          # no spec consult gets in the way
e.cfg.update(c)
it = start()
it = back(it, "spec", 5)
assert it["tier"] == "cheap" and it["round"] == 6, (it["tier"], it["round"])
it = back(it, "spec")
assert it["tier"] == "mid", f"six rounds on one tier must move up, got {it['tier']}"
assert "hard cap" in it["tier_reason"] and "hard cap" in (it["notes"] or ""), (it["tier_reason"], it["notes"])
c["review"]["spec_rounds"] = 2
e.cfg.update(c)

# 7. No kind (a failed check, an old reviewer) counts exactly as before.
it = start()
it = back(it, None, 2)
assert it["tier"] == "cheap", it["tier"]
it = back(it, None)
assert it["tier"] == "mid" and "moved up" in (it["notes"] or ""), (it["tier"], it["notes"])

# 8. escalate_on is a setting: with spec listed, spec send-backs move up like bugs and do not consult.
c["review"]["escalate_on"] = ["bug", "tests", "other", "spec"]
e.cfg.update(c)
it = start()
it = back(it, "spec", 3)
assert it["tier"] == "mid" and not consults, (it["tier"], consults)
print("ok")
