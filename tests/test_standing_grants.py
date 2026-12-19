"""A task type's standing grants (task_types.<type>.grants) give every item of that type its GPU and local
services from the first attempt, so no session stops to ask and no consult runs. They are a gated key: an
untrusted config cannot grant itself anything."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import config  # noqa: E402
from aos.engine import Engine  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "standing-grants")
PY = sys.executable


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
repo = os.path.join(WORK, "repo")
os.makedirs(repo)
for cmd in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"]):
    subprocess.run(cmd, cwd=repo, check=True, capture_output=True)
open(os.path.join(repo, "a.py"), "w").write("# a\n")
subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], cwd=repo,
               check=True, capture_output=True)

# 1. tidy keeps a clean grants block and drops junk; gate removes it from an untrusted config.
d = {"task_types": {"art": {"grants": {"gpu_gb": "10", "services": ["http://127.0.0.1:8188", 5, " "]}},
                    "bad": {"grants": {"gpu_gb": 500, "services": "x"}}}}
t = config.tidy(json.loads(json.dumps(d)))
assert t["task_types"]["art"]["grants"] == {"gpu_gb": 10.0, "services": ["http://127.0.0.1:8188"]}, t
assert t["task_types"]["bad"]["grants"] == {"gpu_gb": 0, "services": []}, t
safe = config.gate(t)
assert "grants" not in safe["task_types"]["art"], safe["task_types"]["art"]
assert any(c["key"] == "task_types.art.grants" for c in config.differences(t, safe)), config.differences(t, safe)

# 2. An item of a type with standing grants has them before anyone grants anything; other types do not.
e = Engine(repo)
e.set_paused(True)
c = e.cfg.data
f = {"provider": "fake", "model": "m"}
c["providers"]["fake"] = {"kind": "agent", "cmd": [PY, "-c", "pass"], "prompt_via": "stdin", "local": False,
                          "max_concurrent": 10}
tt = {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0, "tiers": {"cheap": f, "mid": f, "top": f}}
c["task_types"] = {"art": dict(tt, grants={"gpu_gb": 10, "services": [
                       "http://localhost:8188/prompt", "http://127.0.0.1:8189", "https://example.com"]}),
                   "t": dict(tt)}
c["orchestrator"] = {"provider": "fake", "model": "m"}
c["review"]["enabled"] = False
c["routing_log"] = ""
e.cfg.update(c)
a = e.create_item("icons", "", "art", ["i.py"])
g = e._grants(e.store.get("work_items", a))
assert g == {"gpu_gb": 10.0, "services": ["http://127.0.0.1:8188", "http://127.0.0.1:8189"]}, g
o = e.create_item("plain", "", "t", ["p.py"])
assert e._grants(e.store.get("work_items", o)) == {"gpu_gb": 0.0, "services": []}

# 3. A grant on the item adds to the standing ones without copying them into the item.
e.grant(e.store.get("work_items", a), {"gpu_gb": 12, "services": ["http://127.0.0.1:7860"]}, "you")
kept = json.loads(e.store.get("work_items", a)["grants"])
assert kept == {"gpu_gb": 12.0, "services": ["http://127.0.0.1:7860"]}, kept
g = e._grants(e.store.get("work_items", a))
assert g["gpu_gb"] == 12.0 and set(g["services"]) == {"http://127.0.0.1:8188", "http://127.0.0.1:8189",
                                                       "http://127.0.0.1:7860"}, g

# 4. A retry (a child item) inherits the standing grants through its task type.
r = e.create_item("icons again", "", "art", ["i.py"])
e.store.update("work_items", r, parent_id=a)
assert e._grants(e.store.get("work_items", r))["gpu_gb"] == 12.0

# 5. A session reporting NEEDS lines for what the type already grants does not stop to ask.
from aos.engine import _needs  # noqa: E402
want = _needs("NEEDS_GPU: 10\nNEEDS_SERVICE: http://127.0.0.1:8188/system_stats")
have = e._grants(e.store.get("work_items", o))
assert want["gpu_gb"] > have["gpu_gb"], "control: the plain type still lacks it"
have = e._grants(e.store.get("work_items", e.create_item("more icons", "", "art", ["m.py"])))
assert want["gpu_gb"] <= have["gpu_gb"] and all(u in have["services"] for u in want["services"]), (want, have)

# 6. A grant the orchestrator gives with a retry applies to the next attempt.
x = e.create_item("needs the gpu", "", "t", ["g.py"])
e.store.update("work_items", x, status="failed")
e._apply_consult(e.store.get("work_items", x), "exhausted", "", "retry", "it has no GPU",
                 {"description": "use ComfyUI", "gpu_gb": 8, "services": ["http://127.0.0.1:8188"]})
kid = e.store.query("SELECT * FROM work_items WHERE parent_id=?", (x,))[0]
assert e._grants(kid) == {"gpu_gb": 8.0, "services": ["http://127.0.0.1:8188"]}, e._grants(kid)

e.shutdown() if hasattr(e, "shutdown") else None
print("standing grants: ok")
