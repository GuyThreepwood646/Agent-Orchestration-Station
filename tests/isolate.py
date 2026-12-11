"""Imported first by every test, before anything from aos: points AOS's own files at a folder under
.tmp, so a test can never change the real list of open repos (.aos-app.json) or the real trust
records (.aos-trust.json) of the AOS installed in this folder. A test that sets its own paths
afterwards still wins."""
import os

_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".tmp", "isolated")
os.makedirs(_ROOT, exist_ok=True)
os.environ.setdefault("AOS_SETTINGS", os.path.join(_ROOT, "app.json"))
os.environ.setdefault("AOS_TRUST", os.path.join(_ROOT, "trust.json"))
