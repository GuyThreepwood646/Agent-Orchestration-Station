"""A12 and A15: a partial whose only gap is a compile, run or render a Unity-barred session cannot do goes to
review, a failed run of a Unity-running type goes to review, other partials still go back; the reach clause
reads for a barred type and plays for a running one; the session capacity counts the providers the work goes to.
No network, no real Unity.
Run: python tests/test_barred_partial.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import engine, providers  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "barred_partial")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
run("git", "init", "-q", "-b", "main")
open(os.path.join(repo, "a.py"), "w").write("# a\n")
run("git", "add", "-A")
run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
e = Engine(repo)
e.tools.unity_project = lambda: "6000.4"
e.packs_active = lambda: ["software", "game-unity"]
tts = e.cfg["task_types"]
assert not e._runs_unity(tts["ui"]) and e._runs_unity(tts["unity-editor"]), "default types changed"

sent = []
e._send_back = lambda item, findings, why, kind=None: sent.append(why)


def partial(task_type, report):
    """True when the report was sent back; the item is a fresh one each time, so the send-back count starts at 0."""
    it = e.create_item("x " + str(len(sent)) + report[:8], task_type=task_type, files=["a.py"], pass_mark="p")
    n = len(sent)
    return e._send_partial(e.store.get("work_items", it), report) and len(sent) == n + 1


ui = {"task_type": "ui"}
# A12 (2): only a compile, run or render it is barred from: review, with the not-run note filled in.
for what in ("Unity cannot run here, so PlayMode is unconfirmed", "the Unity compile was not run",
             "PlayMode check not run", "Unity compile not verified", "PlayMode verification pending",
             "unverified in Unity"):
    rep = "STATUS: partial - " + what + "\nthe code is done"
    assert not partial("ui", rep), what
    assert e._not_run(ui, rep), what
# Another missing part still goes back, alone or beside a Unity part, and so does a Unity word that is work.
for what in ("the retry button is not wired", "Unity compile not run, and the retry button is not wired",
             "Unity scene wiring missing", "", "no test for the render helper",
             "tests for the PlayMode input path are not written", "Unity checkpoints not placed",
             "the Unity test assembly is missing", "render test missing",
             "the check for the compile symbol is not implemented"):
    assert partial("ui", "STATUS: partial" + (" - " + what if what else "") + "\ndone"), what
assert partial("ui", "STATUS: partial - Unity compile not run\nOTHER GAPS: the docs")
assert not partial("ui", "STATUS: partial - Unity compile not run\nOTHER GAPS: none")
# A type that runs Unity is not barred: its "Unity not run" is work it could have done.
assert partial("unity-editor", "STATUS: partial - the Unity compile was not run")
# A12 (3): a run item that ran and failed goes to review; a partial without a result line goes back.
assert not partial("unity-editor", "STATUS: partial - tests fail\nRESULT: FAIL: Hub.Deposit")
assert partial("unity-editor", "STATUS: partial - tests fail")
assert partial("ui", "STATUS: partial - the docs\nRESULT: FAIL: x"), "only a type that runs Unity"
# A12 (1) and (4): the rule lines.
assert providers.BARRED_STATUS_RULE in e._report_extra(ui) and providers.RESULT_FAIL_RULE not in e._report_extra(ui)
ed = e._report_extra({"task_type": "unity-editor"})
assert providers.RESULT_FAIL_RULE in ed and providers.BARRED_STATUS_RULE not in ed
assert "{report_extra}" in providers.IMPLEMENTER_RULES
assert "result FAIL" in providers.REVIEW_BRIEF
# A12 (5): reading clause for a barred type, PlayMode clause for one that runs Unity.
assert e._game_pass_mark("ui", "Menu", "", "tests pass")[0].endswith(engine.REACH_CLAUSE_READ)
assert e._game_pass_mark("unity-editor", "Menu", "", "tests pass")[0].endswith(engine.REACH_CLAUSE)

# A15: capacity counts the providers the work goes to, not every provider a default tier names.
c = e.cfg.data
c["providers"]["big"] = {"kind": "text", "cmd": ["x"], "local": False, "max_concurrent": 4}
c["providers"]["other"] = {"kind": "text", "cmd": ["x"], "local": False, "max_concurrent": 3}
base = {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0}
c["task_types"] = {f"t{i}": dict(base, tiers={t: {"provider": "big", "model": "m"} for t in ("cheap", "mid", "top")})
                   for i in range(32)}
c["task_types"]["odd"] = dict(base, tiers={t: {"provider": "other", "model": "m"} for t in ("cheap", "mid", "top")})
c["limits"]["max_sessions"] = 6
e.cfg.update(c)
assert e.capacity_by_provider() == {"big": 4} and e.session_capacity() == 4 and e._capacity_split() == ""
e.create_item("big work", task_type="t1", files=["c.py"], pass_mark="p")
odd = e.create_item("odd work", task_type="odd", files=["b.py"], pass_mark="p")
assert e.capacity_by_provider() == {"big": 4, "other": 3} and e.session_capacity() == 6   # 7 cut to max_sessions
assert e._capacity_split() == " (big 4, other 3)"
# Free slots per provider: the queue waits on "big", whose 4 are all running: nothing could start.
e.store.update("work_items", odd, archived=1)
e._per_provider = lambda: {"big": 4, "other": 1}
assert e.free_session_slots(True) == 0
e._per_provider = lambda: {"big": 2}
assert e.free_session_slots(True) == 2
print("test_barred_partial: ok")
