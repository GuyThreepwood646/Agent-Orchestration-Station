"""Apply and Decline on optimizer suggestions: a planner note reaches its task type only, outlasts a Settings save
and a reload, a declined suggestion stays away until its sample doubles, and a stale list is refused.
Run: python tests/test_optimizer_apply.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.config import Config, planner_notes  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "optimizer-apply")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def note(task, text, sample=20):
    return {"title": text, "target": "plan_notes", "task_type": task, "change": {"add": text}, "sample": sample}


def main():
    if os.path.exists(WORK):
        shutil.rmtree(WORK, onexc=force)
    repo = os.path.join(WORK, "repo")
    os.makedirs(repo)
    for cmd in (["git", "init", "-q", "-b", "main"], ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit",
                                                      "-q", "--allow-empty", "-m", "init"]):
        subprocess.run(cmd, cwd=repo, check=True, capture_output=True)
    e = Engine(repo)
    wording, other = "Give the gap in pixels.", "Name the screen."
    e.store.kv_set("optimize_last", json.dumps({"ts": 1.5, "suggestions": [note("refactor", wording), note("refactor", other)]}))

    try:
        e.apply_suggestion(0, 0.5)
        raise AssertionError("acted on a list the owner did not see")
    except ValueError:
        pass
    e.apply_suggestion(0, 1.5)
    e.decline_suggestion(1, 1.5)

    e.cfg.update(json.loads(json.dumps(e.cfg.data)))              # a Settings save
    types = Config(repo).data["task_types"]                       # a reload
    assert types["refactor"]["added_notes"] == [wording]
    assert [k for k, v in types.items() if v.get("added_notes")] == ["refactor"]
    assert planner_notes(types["refactor"]) == wording            # a type with no plan_notes of its own
    assert f"- refactor: {wording}" in e._plan_body("a goal")

    counts = {"refactor": {"landed": 20, "named": 0, "likely": 0}}
    assert e._declined(note("refactor", other.upper(), 39), counts)     # same change, not yet twice the sample
    assert not e._declined(note("refactor", other, 40), counts)
    assert not e._declined(note("docs", other), counts)
    assert [h["action"] for h in e._optimize_history()] == ["applied", "declined"]
    e.store.db.close()
    print("optimizer apply ok")


if __name__ == "__main__":
    main()
