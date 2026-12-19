"""Imported first by every test, before anything from aos: points AOS's own files at a folder under
.tmp, so a test can never change the real list of open repos (.aos-app.json) or the real trust
records (.aos-trust.json) of the AOS installed in this folder. A test that sets its own paths
afterwards still wins."""
import os

_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".tmp", "isolated")
os.makedirs(_ROOT, exist_ok=True)
os.environ.setdefault("AOS_SETTINGS", os.path.join(_ROOT, "app.json"))
os.environ.setdefault("AOS_TRUST", os.path.join(_ROOT, "trust.json"))
# The routing log is the owner's real model-router log by default. Tests run as scripts, one process each,
# so one file per script keeps every test's rows out of the real log and out of the other tests' files.
import sys  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aos import config as _config  # noqa: E402  (reads its settings from the environment when used, not at import)
_config.DEFAULTS["routing_log"] = os.path.join(_ROOT, "routing-" + os.path.splitext(os.path.basename(sys.argv[0]))[0] + ".log")
