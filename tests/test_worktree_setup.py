"""Preparing each worktree (aos/wtsetup.py): copied git-ignored files, the AOS-run install with its shared cache,
ports and the per-worktree environment, a failed install as an infrastructure failure, and the setup_command
migration. A fake install script and a fake agent stand in for npm and a CLI."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import config, wtsetup  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "wtsetup")
CALLS = os.path.join(WORK, "calls")
PY = sys.executable
INSTALL_LOG = os.path.join(WORK, "install.log")
FAIL_FLAG = os.path.join(WORK, "fail-install")
START = 47310


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def wait(e, cond, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.4)
    raise AssertionError("timed out; events:\n" + "\n".join(x["message"] for x in e.state()["events"][:25]))


def installs():
    if not os.path.exists(INSTALL_LOG):
        return []
    return [json.loads(l) for l in open(INSTALL_LOG, encoding="utf-8") if l.strip()]


def calls():
    return [json.load(open(os.path.join(CALLS, f), encoding="utf-8")) for f in sorted(os.listdir(CALLS))]


def call_for(title):
    return next(c for c in calls() if c["title"] == title)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
os.makedirs(CALLS)
os.environ["AOS_TEST_CALLS"] = CALLS
os.environ["FAKE_INSTALL_LOG"] = INSTALL_LOG
os.environ["FAKE_INSTALL_FAIL"] = FAIL_FLAG
sh(repo, "git", "init", "-q", "-b", "main")
for n in "abcdef":
    open(os.path.join(repo, f"{n}.py"), "w").write(f"# module {n}\n")
open(os.path.join(repo, "package-lock.json"), "w").write('{"lock": 1}\n')
open(os.path.join(repo, "tracked.txt"), "w").write("tracked\n")
open(os.path.join(repo, "notes.txt"), "w").write("not ignored\n")
open(os.path.join(repo, ".gitignore"), "w").write(".env.local\nconfig/dev.json\ndata/\nnode_modules/\n")
os.makedirs(os.path.join(repo, "data"))
os.makedirs(os.path.join(repo, "config"))
open(os.path.join(repo, ".env.local"), "w").write("SECRET=1\n")
open(os.path.join(repo, "config", "dev.json"), "w").write("{}\n")
open(os.path.join(repo, "data", "a.bin"), "w").write("bin")
open(os.path.join(repo, "data", "keep.txt"), "w").write("force-added")
sh(repo, "git", "add", "-A")
sh(repo, "git", "add", "-f", "data/keep.txt")
sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

open(os.path.join(repo, "loose.txt"), "w").write("untracked, not ignored\n")

# 1. Which paths may be copied: only git-ignored ones inside the repo, never .git or .aos, nothing tracked.
items, bad = wtsetup.vet_copy_files(repo, [".env.local", "config/dev.json", "data/*.bin"])
assert sorted(r for r, _ in items) == [".env.local", "config/dev.json", "data/a.bin"] and not bad, (items, bad)
for spec, word in [("loose.txt", "not git-ignored"), ("tracked.txt", "not git-ignored"), (".git/config", ".git"),
                   (".git", ".git"), (".aos/config.json", ".aos"), ("../outside.txt", "leaves the repository"),
                   ("a/../../x", "leaves the repository"), (os.path.join(WORK, "x"), "absolute"),
                   ("data", "git")]:
    items, bad = wtsetup.vet_copy_files(repo, [spec])
    assert not items and len(bad) == 1 and word in bad[0], (spec, items, bad)
assert wtsetup.vet_copy_files(repo, ["missing.env"]) == ([], [])          # nothing there: not an error
assert "worktree_setup" in config.GATED                                   # the trust rule covers it

# 2. Defaults change nothing: no preparing, no PORT, nothing recorded on the session.
e = Engine(repo)
cfg = e.cfg.data
cfg["providers"]["fake"] = {"kind": "text", "cmd": [PY, os.path.join(HERE, "fake_envagent.py"), "3"],
                            "prompt_via": "stdin", "local": False, "max_concurrent": 10}
fake = {"provider": "fake", "model": "fake"}
cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                           "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
cfg["review"]["enabled"] = False
cfg["routing_log"] = ""
cfg["autonomy"]["consult_orchestrator"] = False
cfg["autonomy"]["infra_retries"] = 1
cfg["test_command"] = f'"{PY}" -c "pass"'
cfg["allowed_test_prefixes"] = ["python"]
cfg["batch"] = {"auto": False, "min_items": 99, "max_wait_minutes": 999, "max_items": 8}
cfg["auto_approve_plans"] = True
e.cfg.update(cfg)
assert e.cfg["worktree_setup"]["copy_files"] == [] and e.cfg["worktree_setup"]["install_command"] == ""
assert not e._ws_active()
i0 = e.create_item("add plain", task_type="t", files=["a.py"])
wait(e, lambda: e.store.get("work_items", i0)["status"] in ("ready", "review"))
c0 = call_for("add plain")
assert c0["env"]["PORT"] is None and c0["env"]["npm_config_cache"] is None and not c0["brief_ports"], c0
assert not c0["dotenv"] and set(json.loads(e.store.get("sessions", e.store.get("work_items", i0)["session_id"])["prep"])) == {"wt_start"}
assert installs() == [] and e.wt_setup_view()["worktrees"] == []
e._free_worktree(e.store.get("sessions", e.store.get("work_items", i0)["session_id"]), keep_branch=False)

# 3. Turned on: copied files, the install, ports and environment.
cache = os.path.join(WORK, "cache")
cfg = e.cfg.data
cfg["worktree_setup"] = {
    "copy_files": [".env.local", "config/dev.json", "loose.txt"],
    "install_command": f'"{PY}" "{os.path.join(HERE, "fake_install.py")}" ci',
    "cache_dir": cache, "ports": {"enabled": True, "start": START, "per_worktree": 2},
    "env": {"WT_DB": "{worktree}\\dev.db", "WT_ITEM": "item{item}", "WT_P": "{port}-{port1}", "WT_REPO": "{repo}"},
    "install_cpu": 1, "install_ram_gb": 0.1}
e.cfg.update(cfg)
assert e._ws_active()
a = e.create_item("add fb", task_type="t", files=["b.py"])
b = e.create_item("add fc", task_type="t", files=["c.py"])
wait(e, lambda: all(e.store.get("work_items", i)["status"] in ("ready", "review") for i in (a, b)))
ca, cb = call_for("add fb"), call_for("add fc")
sa, sb = (e.store.get("sessions", e.store.get("work_items", i)["session_id"]) for i in (a, b))
# own folder, own ports, never shared
assert os.path.normcase(ca["cwd"]) != os.path.normcase(cb["cwd"])
pa, pb = int(ca["env"]["PORT"]), int(cb["env"]["PORT"])
assert {pa, pa + 1}.isdisjoint({pb, pb + 1}) and pa >= START and pb >= START, (pa, pb)
assert ca["env"]["AOS_PORT"] == str(pa) and ca["env"]["AOS_PORT_1"] == str(pa + 1)
assert ca["brief_ports"] and cb["brief_ports"]
# placeholders filled
assert ca["env"]["WT_DB"] == os.path.join(ca["cwd"], "dev.db").replace("/", "\\") or ca["env"]["WT_DB"].startswith(ca["cwd"])
assert ca["env"]["WT_ITEM"] == f"item{a}" and ca["env"]["WT_P"] == f"{pa}-{pa + 1}" and ca["env"]["WT_REPO"] == repo
# copied files arrived; the unignored one was refused and said so on the item
assert ca["dotenv"] == "SECRET=1\n" and ca["dev_json"]
assert not os.path.exists(os.path.join(ca["cwd"], "loose.txt"))
prep = json.loads(sa["prep"])
assert prep["ok"] and prep["ran"] and prep["copied"] == 2 and prep["log"] and len(prep["refused"]) == 1 \
    and "loose.txt" in prep["refused"][0] and prep["ports"] == [pa, pa + 1], prep
assert "loose.txt" in " ".join(e.wt_setup_view()["problems"])
# copies are never committed
assert ".env.local" not in subprocess.run(["git", "status", "--porcelain"], cwd=ca["cwd"], capture_output=True,
                                          text=True).stdout
assert ".env.local" not in subprocess.run(["git", "ls-files"], cwd=ca["cwd"], capture_output=True, text=True).stdout
# the install ran once per new worktree, with the caches under cache_dir and TEMP in the scratch folder
runs = installs()
assert len(runs) == 2 and {os.path.normcase(r["cwd"]) for r in runs} == {os.path.normcase(ca["cwd"]), os.path.normcase(cb["cwd"])}
for r in runs:
    for k, sub in (("npm_config_cache", "npm"), ("YARN_CACHE_FOLDER", "yarn"), ("npm_config_store_dir", "pnpm-store"),
                   ("PIP_CACHE_DIR", "pip")):
        assert os.path.normcase(r[k]) == os.path.normcase(os.path.join(cache, sub)), (k, r[k])
    assert os.path.normcase(r["TEMP"]) == os.path.normcase(os.path.join(r["cwd"], ".aos-scratch", "tmp")) == os.path.normcase(r["TMP"])
assert e.prep_log(sa["id"]) and "installed" in open(e.prep_log(sa["id"])).read()
view = e.wt_setup_view()
assert sorted(w["ports"][0] for w in view["worktrees"]) == sorted([pa, pb]) and all(w["installed"] for w in view["worktrees"])
# no cache or temp path defaults to C: (the default cache is beside the worktrees)
assert wtsetup.cache_root(e.cfg, {"cache_dir": ""}) == os.path.join(e.cfg.worktree_root, "_cache")

# 4. Removing the worktrees removes the copies and frees the ports; the next worktree reuses the lowest one.
for s in (sa, sb):
    e._free_worktree(e.store.get("sessions", s["id"]), keep_branch=False)
assert not os.path.exists(ca["cwd"]) and not os.path.exists(os.path.join(cb["cwd"], ".env.local"))
assert e.wt_setup_view()["worktrees"] == []
c = e.create_item("add fd", task_type="t", files=["d.py"])
wait(e, lambda: e.store.get("work_items", c)["status"] in ("ready", "review"))
assert int(call_for("add fd")["env"]["PORT"]) == min(pa, pb), (call_for("add fd")["env"], pa, pb)
# a port something else listens on is skipped
import socket  # noqa: E402
held = socket.socket()
held.bind(("127.0.0.1", START + 20))
try:
    assert wtsetup.pick_ports(set(), START + 20, 2) == [START + 21, START + 22]
    assert wtsetup.pick_ports({START + 21}, START + 20, 2) == [START + 22, START + 23]
finally:
    held.close()

# 5. A reused worktree (a lane, the integration worktree): installs again only when a lockfile changed.
lane = os.path.join(e.cfg.worktree_root, "_lane-demo")
sh(repo, "git", "worktree", "add", "-f", "--detach", lane, "main")
n0 = len(installs())
e._prepare_worktree(lane, "9", os.path.join(WORK, "lane.log"), "lane")
assert len(installs()) == n0 + 1
e._prepare_worktree(lane, "9", os.path.join(WORK, "lane.log"), "lane")
assert len(installs()) == n0 + 1                                   # same lockfile: not again
open(os.path.join(lane, "unrelated.txt"), "w").write("x")
e._prepare_worktree(lane, "9", os.path.join(WORK, "lane.log"), "lane")
assert len(installs()) == n0 + 1                                   # a file not in install_when_changed: not again
open(os.path.join(lane, "package-lock.json"), "w").write('{"lock": 2}\n')
e._prepare_worktree(lane, "9", os.path.join(WORK, "lane.log"), "lane")
assert len(installs()) == n0 + 2                                   # the lockfile changed: again
open(os.path.join(lane, "requirements-dev.txt"), "w").write("pytest\n")
e._prepare_worktree(lane, "9", os.path.join(WORK, "lane.log"), "lane")
assert len(installs()) == n0 + 3                                   # requirements*.txt is a glob
# the shell is refused: the install runs the program itself
saved = e.cfg.data["worktree_setup"]["install_command"]
e.cfg.data["worktree_setup"]["install_command"] = "npm ci && npm run build"
try:
    e._prepare_worktree(lane, "9", os.path.join(WORK, "lane.log"), "lane")
    raise AssertionError("a command with && must be refused")
except wtsetup.SetupError as err:
    assert "without a shell" in str(err)
e.cfg.data["worktree_setup"]["install_command"] = saved

# 6. A failed install is an infrastructure failure: the session never starts, the item is retried.
open(FAIL_FLAG, "w").write("x")
n_calls, n_inst = len(calls()), len(installs())
f = e.create_item("add fe", task_type="t", files=["e.py"])
wait(e, lambda: [r["status"] for r in e.store.query("SELECT status FROM work_items WHERE title='add fe' ORDER BY id")]
     == ["retried", "failed"])
rows = e.store.query("SELECT * FROM work_items WHERE title='add fe' ORDER BY id")
assert rows[1]["tier_reason"].startswith("infra retry"), rows[1]["tier_reason"]
assert "install failed (exit 7)" in rows[0]["notes"] and "FAKE INSTALL BROKE" in rows[0]["notes"], rows[0]["notes"]
assert len(calls()) == n_calls, "the agent must not start after a failed install"
assert len(installs()) == n_inst + 2                                # the first attempt and its one retry
bad_s = e.store.get("sessions", rows[0]["session_id"])
bp = json.loads(bad_s["prep"])
assert bad_s["status"] == "failed" and bp["ok"] is False and bp["log"] and "FAKE INSTALL BROKE" in bp["error"]
assert "FAKE INSTALL BROKE" in open(e.prep_log(bad_s["id"])).read()
assert not [w for w in e.wt_setup_view()["worktrees"] if "item%d" % rows[0]["id"] in w["path"]]
assert not [n for n in os.listdir(e.cfg.worktree_root) if n.endswith(f"item{rows[0]['id']}")]
os.remove(FAIL_FLAG)

# 7. The batch tests use the install rule for the integration worktree, not a run before every test.
for r in e.store.query("SELECT id FROM work_items WHERE status IN ('ready','review')"):      # earlier items freed their branches
    e.store.update("work_items", r["id"], status="cancelled")
n_inst = len(installs())
h1 = e.create_item("add fh1", task_type="t", files=["f.py"])
wait(e, lambda: e.store.get("work_items", h1)["status"] in ("ready", "review"))
n_inst = len(installs())
bid = e.run_batch()
wait(e, lambda: e.store.get("batches", bid)["status"] in ("done", "error"))
assert e.store.get("batches", bid)["status"] == "done", open(e.store.get("batches", bid)["log_path"]).read()
assert e.store.get("work_items", h1)["status"] == "merged"
integ = [r for r in installs()[n_inst:] if os.path.normcase(r["cwd"]).endswith("_integration")]
assert len(integ) == 1, installs()[n_inst:]                         # once, in the integration worktree
h2 = e.create_item("add fh2", task_type="t", files=["a.py"])
wait(e, lambda: e.store.get("work_items", h2)["status"] in ("ready", "review"))
n_inst = len(installs())
bid = e.run_batch()
wait(e, lambda: e.store.get("batches", bid)["status"] in ("done", "error"))
assert e.store.get("batches", bid)["status"] == "done" and e.store.get("work_items", h2)["status"] == "merged"
assert not [r for r in installs()[n_inst:] if os.path.normcase(r["cwd"]).endswith("_integration")], \
    "the integration worktree installed again with no lockfile change"
assert "installed in" not in open(e.store.get("batches", bid)["log_path"]).read()
# a failed install there holds the batch (items go back to ready), it never blames the items
h3 = e.create_item("add fh3", task_type="t", files=["b.py"])
wait(e, lambda: e.store.get("work_items", h3)["status"] in ("ready", "review"))
open(FAIL_FLAG, "w").write("x")
open(os.path.join(repo, "package-lock.json"), "w").write('{"lock": 3}\n')
sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "lock 3")
bid = e.run_batch()
wait(e, lambda: e.store.get("batches", bid)["status"] in ("done", "error"))
assert e.store.get("batches", bid)["status"] == "error" and e.store.get("work_items", h3)["status"] == "ready"
assert "preparing the integration worktree failed" in open(e.store.get("batches", bid)["log_path"]).read()
os.remove(FAIL_FLAG)

# 7b. Where the install runs (install_in): a new config installs everywhere; one migrated from setup_command
#     only in the integration worktree, so existing projects do not start paying an install per item.
assert config.DEFAULTS["worktree_setup"]["install_in"] == ["work", "lane", "integration"]
ws = e.cfg.data["worktree_setup"]
ws["install_in"] = ["integration"]
n_inst = len(installs())
j = e.create_item("add fj", task_type="t", files=["c.py"])
wait(e, lambda: e.store.get("work_items", j)["status"] in ("ready", "review"))
pj = json.loads(e.store.get("sessions", e.store.get("work_items", j)["session_id"])["prep"])
assert len(installs()) == n_inst and not pj["ran"], "a work worktree installed though install_in is integration only"
ws["install_in"] = ["work"]
e._prepare_worktree(lane, "9", os.path.join(WORK, "lane.log"), "lane")
assert len(installs()) == n_inst, "the lane installed though install_in is work only"
k = e.create_item("add fk", task_type="t", files=["d.py"])
wait(e, lambda: e.store.get("work_items", k)["status"] in ("ready", "review"))
assert len(installs()) == n_inst + 1 and json.loads(e.store.get("sessions", e.store.get("work_items", k)["session_id"])["prep"])["ran"]
ws["install_in"] = ["work", "lane", "integration"]
# without anything else set, an integration-only install leaves item worktrees entirely alone
ws2 = {**ws, "copy_files": [], "env": {}, "ports": {**ws["ports"], "enabled": False}, "install_in": ["integration"]}
e.cfg.data["worktree_setup"] = ws2
assert not e._ws_active("work") and not e._ws_active("lane") and e._ws_active("integration")
e.cfg.data["worktree_setup"] = ws

# 8. setup_command migrates to install_command once; one that needs a shell stays where it is.
def load_with(setup, version=11, install="", trusted=True):
    from aos import trust
    sub = os.path.join(WORK, f"mig-{abs(hash((setup, version, install, trusted)))}")
    os.makedirs(os.path.join(sub, ".aos"), exist_ok=True)
    sh(sub, "git", "init", "-q", "-b", "main")
    d = {"task_types_version": version, "setup_command": setup}
    if install:
        d["worktree_setup"] = {"install_command": install}
    path = os.path.join(sub, ".aos", "config.json")
    json.dump(d, open(path, "w"))
    if trusted:
        trust.record(sub, trust.digest(open(path, "rb").read()))
    c = config.Config(sub)
    assert c.trusted == trusted
    return c.data if trusted else c

# an untrusted repo's worktree_setup is held back like its other commands
u = load_with("npm ci --prefer-offline", trusted=False)
assert u.data["worktree_setup"]["install_command"] == "" and u.data["setup_command"] == ""
assert "worktree_setup.install_command" in {c["key"] for c in u.trust_info["changes"]}, u.trust_info["changes"]
d = load_with("npm ci --prefer-offline")
assert d["worktree_setup"]["install_in"] == ["integration"], d["worktree_setup"]["install_in"]
assert d["worktree_setup"]["install_command"] == "npm ci --prefer-offline" and d["setup_command"] == "npm ci --prefer-offline"
assert d["task_types_version"] == config.DEFAULTS["task_types_version"] >= 12
assert load_with("npm ci && npm run build")["worktree_setup"]["install_command"] == ""      # needs a shell
assert load_with("npm ci", install="pnpm i")["worktree_setup"]["install_in"] == ["work", "lane", "integration"]
assert load_with("npm ci", install="pnpm i")["worktree_setup"]["install_command"] == "pnpm i"  # never overwritten
assert load_with("npm ci", version=12)["worktree_setup"]["install_command"] == ""            # only once, at the bump
assert load_with("")["worktree_setup"]["install_command"] == ""
# the old key still works on its own: a config that never migrated runs it as the install
e2 = e.cfg.data
e2["worktree_setup"]["install_command"] = ""
e2["setup_command"] = "npm ci"
assert e._ws_install() == ("npm ci", False)
e2["setup_command"] = "npm ci && npm test"
assert e._ws_install() == ("npm ci && npm test", True)           # batch only, through a shell, as before
print("worktree setup ok")
