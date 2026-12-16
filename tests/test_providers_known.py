"""A saved config whose "providers" predates a built-in provider gets it on load; one the user took out
after being offered it stays out. Run: python tests/test_providers_known.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import copy
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "providers_known")

from aos import trust  # noqa: E402
from aos.config import DEFAULTS, Config  # noqa: E402


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def make_repo(name, cfg):
    repo = os.path.join(WORK, name)
    os.makedirs(os.path.join(repo, ".aos"))
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True, capture_output=True)
    raw = json.dumps(cfg).encode("utf-8")
    with open(os.path.join(repo, ".aos", "config.json"), "wb") as f:
        f.write(raw)
    trust.record(repo, trust.digest(raw))          # the user trusted this config, as AOS records on save
    return repo


def base_cfg():
    return {"task_types_version": DEFAULTS["task_types_version"], "skills_seeded": True}


def test_old_config_gets_new_provider():
    cfg = base_cfg()
    cfg["providers"] = {k: copy.deepcopy(v) for k, v in DEFAULTS["providers"].items() if k != "chatgpt"}
    repo = make_repo("old", cfg)
    c = Config(repo)
    assert c.trusted
    assert "chatgpt" in c.data["providers"], sorted(c.data["providers"])
    path = os.path.join(repo, ".aos", "config.json")
    assert "chatgpt" not in json.load(open(path, encoding="utf-8"))["providers"]   # loading writes nothing
    c.update(json.loads(json.dumps(c.data)))                                        # a save from Settings
    saved = json.load(open(path, encoding="utf-8"))
    assert "chatgpt" in saved["providers"]
    assert saved["providers_known"] == sorted(DEFAULTS["providers"])
    assert "chatgpt" in Config(repo).data["providers"]


def test_removed_provider_stays_out():
    cfg = base_cfg()
    cfg["providers"] = {k: copy.deepcopy(v) for k, v in DEFAULTS["providers"].items() if k != "ollama"}
    cfg["providers_known"] = sorted(DEFAULTS["providers"])
    repo = make_repo("removed", cfg)
    c = Config(repo)
    assert c.trusted
    assert "ollama" not in c.data["providers"], sorted(c.data["providers"])


def test_saved_provider_settings_kept():
    cfg = base_cfg()
    cfg["providers"] = {"claude": dict(copy.deepcopy(DEFAULTS["providers"]["claude"]), max_concurrent=7)}
    repo = make_repo("kept", cfg)
    c = Config(repo)
    assert c.data["providers"]["claude"]["max_concurrent"] == 7
    assert set(c.data["providers"]) == set(DEFAULTS["providers"])


if __name__ == "__main__":
    if os.path.exists(WORK):
        shutil.rmtree(WORK, onexc=force)
    os.makedirs(WORK)
    failed = []
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:
                failed.append(name)
                print("FAIL", name, repr(e))
    shutil.rmtree(WORK, onexc=force)
    if failed:
        sys.exit(1)
    print("all passed")
