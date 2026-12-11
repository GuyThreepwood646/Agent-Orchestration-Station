"""A Settings save from a page loaded before the settings last changed is refused, so it cannot quietly
undo that change (it once dropped two task types added from another tab)."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import copy
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.config import Config, StaleConfig  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "config-rev-test")
shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)

cfg = Config(WORK)
tab_a = (copy.deepcopy(cfg.data), cfg.rev)          # two pages load the settings
tab_b = (copy.deepcopy(cfg.data), cfg.rev)

added = copy.deepcopy(tab_a[0])
added["task_types"]["art-2d"] = copy.deepcopy(added["task_types"]["feature"])
cfg.update(added, base_rev=tab_a[1])                # page A adds a task type
assert "art-2d" in cfg["task_types"]
assert cfg.rev != tab_b[1]

try:                                                # page B still has the old list
    cfg.update(tab_b[0], base_rev=tab_b[1])
    raise AssertionError("a stale save was accepted")
except StaleConfig as e:
    assert "Reload" in str(e), e
assert "art-2d" in cfg["task_types"]                # nothing was lost

fresh = copy.deepcopy(cfg.data)                     # after Reload, page B saves fine
fresh["limits"]["max_sessions"] = 7
cfg.update(fresh, base_rev=cfg.rev)
assert cfg["limits"]["max_sessions"] == 7 and "art-2d" in cfg["task_types"]

cfg.update(copy.deepcopy(cfg.data))                 # callers that send no revision are not checked
shutil.rmtree(WORK, ignore_errors=True)
print("config revision guard: OK")
