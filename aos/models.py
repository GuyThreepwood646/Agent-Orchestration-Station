"""Lists the models each provider offers, for the Settings dropdowns.

A provider entry may have:
  models_cmd  a command whose output lists models, one per line, id first (`agy models`, `ollama list`)
  models      a fixed list, used when there is no command or it fails (Claude Code has no list command)
Results are cached for five minutes; refresh=True asks again.
"""
import re
import shutil
import subprocess
import threading
import time

from .config import DEFAULTS

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SIZE = re.compile(r"\b(\d+(?:\.\d+)?\s*[GMK]B)\b")
SKIP = re.compile(r"^(NAME\b|Fetching|Available|Usage|Error|Warning)", re.I)


def parse_json_listing(text):
    """A JSON model catalog (`codex debug models`): a list, or an object holding one, of model entries."""
    import json
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [])
    out = []
    for m in data if isinstance(data, list) else []:
        if isinstance(m, str):
            out.append({"id": m, "label": ""})
        elif isinstance(m, dict):
            mid = m.get("slug") or m.get("id") or m.get("model") or m.get("name")
            if mid and m.get("visibility") != "hide":            # Codex marks internal models "hide"
                label = m.get("display_name") or m.get("label") or ""
                entry = {"id": str(mid), "label": str(label) if label != mid else ""}
                levels = [x.get("effort") if isinstance(x, dict) else x for x in m.get("supported_reasoning_levels") or []]
                if levels:
                    entry["efforts"] = [x for x in levels if isinstance(x, str)]
                out.append(entry)
    return out


def parse_listing(text):
    if text.lstrip().startswith(("[", "{")):
        js = parse_json_listing(text)
        if js is not None:
            return js
    out = []
    for line in text.splitlines():
        line = line.rstrip()
        if not line.strip() or SKIP.match(line.strip()):
            continue
        mid = line.split(None, 1)
        mid_id = mid[0]
        if "\t" in line:
            label = line.split("\t", 1)[1].strip()
        else:
            m = SIZE.search(line[len(mid_id):])
            label = m.group(1) if m else ""
        out.append({"id": mid_id, "label": label})
    return out


class ModelCatalog:
    TTL = 300

    def __init__(self, service_running=None):
        self.service_running = service_running   # name -> bool; None means do not check
        self.cache = {}            # provider name -> (time, models, error)
        self.lock = threading.Lock()

    def _entry(self, name, prov):
        base = DEFAULTS["providers"].get(name, {})
        cmd = prov.get("models_cmd", base.get("models_cmd")) or []
        fixed = prov.get("models", base.get("models")) or []
        models, err = [], ""
        if cmd and base.get("service") and self.service_running and not self.service_running(name):
            # `ollama list` starts the Ollama app when it is not running; never wake a stopped service.
            return time.time(), [{"id": m, "label": ""} for m in fixed], f"{name} is stopped; start it to list its models"
        if cmd:
            if not shutil.which(cmd[0]):
                err = f"not installed ('{cmd[0]}' is not on PATH)"
            else:
                try:
                    p = subprocess.run([shutil.which(cmd[0]), *cmd[1:]], capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", timeout=60, creationflags=NO_WINDOW)
                    models = parse_listing(p.stdout)
                    if not models:
                        err = (p.stderr or p.stdout).strip().splitlines()[-1:] or ["no models listed"]
                        err = err[0][:200]
                except subprocess.TimeoutExpired:
                    err = "listing models timed out"
        seen = {m["id"] for m in models}
        models += [{"id": m, "label": ""} for m in fixed if m not in seen]
        return time.time(), models, err

    def get(self, providers, refresh=False):
        out = {}
        threads = []
        for name, prov in providers.items():
            with self.lock:
                hit = self.cache.get(name)
            if hit and not refresh and time.time() - hit[0] < self.TTL:
                continue

            def work(n=name, pv=prov):
                entry = self._entry(n, pv)
                with self.lock:
                    self.cache[n] = entry
            t = threading.Thread(target=work, daemon=True)
            t.start()
            threads.append(t)
        for t in threads:
            t.join(70)
        with self.lock:
            for name in providers:
                _, models, err = self.cache.get(name, (0, [], "still loading"))
                out[name] = {"models": models, "error": err}
        return out
