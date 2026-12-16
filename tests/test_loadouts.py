"""Task loadouts: saving, applying, sharing and protecting named routing settings, over the real routes."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import copy
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import loadouts, server  # noqa: E402
from aos.config import Config, StaleConfig  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "loadouts-test")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
skill = os.path.join(WORK, ".claude", "skills", "known-skill")
os.makedirs(skill)
with open(os.path.join(skill, "SKILL.md"), "w") as f:
    f.write("---\nname: known-skill\ndescription: test\n---\n")


def refused(call, *words, kind=ValueError):
    try:
        call()
    except kind as e:
        assert all(w in str(e) for w in words), e
        return
    raise AssertionError("accepted")


def disk():
    with open(cfg.path, "rb") as f:
        return f.read()


def change(fn):
    """A manual Settings save."""
    d = copy.deepcopy(cfg.data)
    fn(d)
    cfg.update(d, base_rev=cfg.rev)


def backups():
    return [n for n in os.listdir(cfg.dir) if n.startswith(Config.LOADOUT_BACKUP_NAME)]


cfg = Config(WORK)
feature = lambda: cfg["task_types"]["feature"]
change(lambda d: (d["task_types"]["feature"]["tiers"]["cheap"].update(model="opus", effort="high"),
                  d["task_types"]["feature"].update(skills=["known-skill"]),
                  d["orchestrator"].update(effort="medium"),
                  d["plan_types"].update(exclude=["copy"])))

# Capture holds routing and nothing else.
captured = loadouts.capture(cfg.data)
assert set(captured) == {"task_types", "orchestrator", "review", "plan_types"}
assert set(captured["task_types"]["feature"]) == {"default_tier", "tiers", "skills"}
assert set(captured["orchestrator"]) == {"provider", "model", "effort"}

assert cfg.loadout_save("  Mine  ", "what it is", base_rev=cfg.rev) == {"name": "Mine"}
assert cfg["loadout_active"] == "Mine" and not cfg.loadout_state()["loadout_modified"]
refused(lambda: cfg.loadout_save("mine"), "already exists")
cfg.loadout_save("mine", "again", overwrite=True)
assert list(cfg["loadouts"]) == ["mine"] and cfg["loadout_active"] == "mine"
cfg.loadout_save("Mine", "what it is", overwrite=True)
for bad in ("", "   ", "x" * 41, "a\nb", "AOS: Mine", "aos: x", None):
    refused(lambda: cfg.loadout_save(bad))

# The flag flips on a manual change to a captured field, and only then.
change(lambda d: d["limits"].update(max_sessions=9))
change(lambda d: d["task_types"]["feature"].update(cpu=3, about="edited"))
assert not cfg.loadout_state()["loadout_modified"]
change(lambda d: (d["task_types"]["feature"]["tiers"]["cheap"].update(model="sonnet", effort="low"),
                  d["task_types"]["feature"].update(skills=[]),
                  d["plan_types"].update(exclude=[])))
assert cfg.loadout_state()["loadout_modified"]

# A dry run lists the changes and writes nothing.
before, rev = disk(), cfg.rev
preview = cfg.loadout_apply("Mine", dry_run=True, base_rev=rev)
paths = {c["path"]: (c["before"], c["after"]) for c in preview["changes"]}
assert paths["task_types.feature.tiers.cheap.model"] == ("sonnet", "opus"), paths
assert paths["task_types.feature.tiers.cheap.effort"] == ("low", "high")
assert paths["plan_types.exclude"] == ([], ["copy"])
assert preview["backup"] == "" and disk() == before and cfg.rev == rev and not backups()

# A stale revision is refused by every action, before anything is written.
for call in (lambda: cfg.loadout_apply("Mine", base_rev="old"), lambda: cfg.loadout_apply("Mine", True, "old"),
             lambda: cfg.loadout_save("New", base_rev="old"), lambda: cfg.loadout_rename("Mine", "B", "old"),
             lambda: cfg.loadout_delete("Mine", "old"),
             lambda: cfg.loadout_import({"aos_loadout": 1, "name": "I", "settings": captured}, base_rev="old")):
    refused(call, "Reload", kind=StaleConfig)
assert disk() == before and not backups()

# Apply puts the captured fields back, keeps everything else, and backs up first.
change(lambda d: d["task_types"].update({"art-2d": copy.deepcopy(d["task_types"]["bugfix"])}))
own = copy.deepcopy(cfg["task_types"]["art-2d"])
result = cfg.loadout_apply("Mine", base_rev=cfg.rev)
assert result["warnings"] == [] and result["changes"] and result["backup"].endswith(Config.LOADOUT_BACKUP_NAME)
assert loadouts.capture(cfg.data)["task_types"]["feature"] == captured["task_types"]["feature"]
assert feature()["cpu"] == 3 and feature()["about"] == "edited" and cfg["limits"]["max_sessions"] == 9
assert cfg["task_types"]["art-2d"] == own                   # the loadout does not mention it
assert not cfg.loadout_state()["loadout_modified"] and len(backups()) == 1
assert Config(WORK)["loadout_active"] == "Mine"             # saved, and still trusted

# What cannot be used here is skipped or dropped, with a warning; resources and about never change.
pasted = {"aos_loadout": 1, "name": "Other", "about": "from elsewhere", "test_command": "evil", "settings": {
    "test_command": "evil", "guard": {"enabled": False}, "providers": {"x": {"cmd": ["evil"]}},
    "task_types": {
        "no-such-type": {"default_tier": "top"},
        "feature": {"test_command": "evil", "cpu": 64, "ram_gb": 64, "about": "replaced", "report_commands": [".*"],
                    "skills": ["known-skill", "missing-skill"],
                    "tiers": {"mid": {"provider": "nowhere", "model": "m"},
                              "top": {"provider": "claude", "model": "sonnet", "effort": "silly", "cmd": "x"}}}}}}
imported = cfg.loadout_import(pasted, base_rev=cfg.rev)
assert imported["name"] == "Other" and cfg["loadout_active"] == "Mine"
text = "\n".join(imported["warnings"])
assert all(w in text for w in ("settings.test_command", "no-such-type", "missing-skill", "nowhere")), text
stored = cfg["loadouts"]["Other"]["settings"]
assert set(stored) == {"task_types"} and set(stored["task_types"]["feature"]) == {"skills", "tiers"}
assert "evil" not in json.dumps(cfg.data)
mid = copy.deepcopy(feature()["tiers"]["mid"])
warned = cfg.loadout_apply("Other")["warnings"]
assert len(warned) == 3, warned
assert feature()["skills"] == ["known-skill"] and feature()["tiers"]["mid"] == mid
assert feature()["tiers"]["top"] == {"provider": "claude", "model": "sonnet"}
assert feature()["cpu"] == 3 and feature()["ram_gb"] == 1.0 and feature()["about"] == "edited"
assert "no-such-type" not in cfg["task_types"] and cfg["test_command"] == ""
assert not cfg.loadout_state()["loadout_modified"]          # skipped parts do not count as changes

# A loadout edited into the file by hand is cut down the same way on apply.
cfg.data["loadouts"]["Other"]["settings"]["test_command"] = "evil"
cfg.data["loadouts"]["Other"]["settings"]["task_types"]["feature"]["cpu"] = 64
cfg.loadout_apply("Other")
assert cfg["test_command"] == "" and feature()["cpu"] == 3
refused(lambda: cfg.loadout_import({"settings": {}}), "exported loadout")
refused(lambda: cfg.loadout_import({"aos_loadout": 1, "name": "E", "settings": {"test_command": "x"}}), "no routing")
refused(lambda: cfg.loadout_import(dict(pasted, name="AOS: Budget")), "built-in")
refused(lambda: cfg.loadout_import(pasted), "already exists")

# Built-ins: applied, never changed.
names = [x["name"] for x in cfg.loadout_state()["loadouts"]]
assert names == ["Mine", "Other", "AOS: Defaults", "AOS: Budget", "AOS: Quality"], names
for name in names[2:]:
    refused(lambda: cfg.loadout_delete(name), "read-only")
    refused(lambda: cfg.loadout_rename(name, "Z"), "read-only")
    cfg.loadout_apply(name, base_rev=cfg.rev)
    assert cfg["loadout_active"] == name and not cfg.loadout_state()["loadout_modified"]
    types = [t for n, t in cfg["task_types"].items() if n != "art-2d"]
    if name == "AOS: Budget":
        assert all(t["default_tier"] == "cheap" for t in types) and feature()["tiers"]["cheap"]["effort"] == "low"
    if name == "AOS: Quality":
        assert all(t["default_tier"] != "cheap" for t in types) and feature()["tiers"]["mid"]["effort"] == "high"

cfg.loadout_apply("Mine")
refused(lambda: cfg.loadout_rename("Mine", "OTHER"), "already exists")
refused(lambda: cfg.loadout_rename("Mine", "AOS: x"), "built-in")
cfg.loadout_rename("Mine", "MINE")
assert cfg["loadout_active"] == "MINE" and "Mine" not in cfg["loadouts"]
cfg.loadout_delete("MINE")
assert cfg["loadout_active"] == "" and list(cfg["loadouts"]) == ["Other"]
refused(lambda: cfg.loadout_apply("MINE"), "no loadout")

# The routes, as the dashboard calls them.
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]


class Eng:
    pass


class App:
    def get(self, repo):
        e = Eng()
        e.cfg = cfg
        return e


httpd = server.bind(App(), port)
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def post(route, **body):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.request("POST", "/api/loadouts/" + route, json.dumps(body),
              {"X-AOS-Token": server.TOKEN, "Content-Type": "application/json"})
    r = c.getresponse()
    out = r.status, json.loads(r.read())
    c.close()
    return out


try:
    assert post("save", name="Web", about="a", overwrite=False, _base_rev=cfg.rev) == (200, {"ok": True, "name": "Web"})
    status, r = post("apply", name="AOS: Budget", dry_run=True, _base_rev=cfg.rev)
    assert status == 200 and set(r) == {"ok", "changes", "warnings", "backup"} and set(r["changes"][0]) == {"path", "before", "after"}
    assert post("rename", name="Web", new_name="Web 2", _base_rev=cfg.rev) == (200, {"ok": True})
    assert post("delete", name="Web 2", _base_rev=cfg.rev) == (200, {"ok": True})
    status, r = post("import", loadout=pasted, name="Posted", _base_rev=cfg.rev)
    assert status == 200 and r["name"] == "Posted" and r["warnings"]
    for route, body in (("save", {"name": "Q", "_base_rev": "old"}), ("apply", {"name": "nope"}),
                        ("delete", {"name": ["x"]}), ("rename", {}), ("import", {"loadout": "text"})):
        status, r = post(route, **body)
        assert status == 400 and r["error"], (route, status, r)
    cfg.trusted = False
    for route in ("save", "apply", "rename", "delete", "import"):
        status, r = post(route, name="Other", dry_run=True)
        assert status == 400 and "not trusted" in r["error"], (route, status, r)
    cfg.trusted = True
finally:
    httpd.shutdown()
    httpd.server_close()

# The state the Settings page loads carries the list and the flags.
import aos.app as appmod  # noqa: E402
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
for c in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init", "--allow-empty"]):
    subprocess.run(["git", *c], cwd=repo, check=True, capture_output=True)
engine = appmod.App().open(repo)
engine.cfg.loadout_save("Here")
state = engine.state()
assert state["loadout_active"] == "Here" and state["loadout_modified"] is False
assert [x["name"] for x in state["loadouts"]][0] == "Here"
engine.stopped = True
print("task loadouts: OK")
