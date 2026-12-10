"""Read aloud in a cloned voice: optional. Settings installs the engine (voice/setup.ps1, about
8 GB, in its own environment) and takes the user's recording (voice/reference/me.wav). AOS starts
voice/server.py the first time the dashboard asks for it, and stops it after a quiet spell so the
speech model does not hold GPU memory while nobody is listening.

If the engine or the recording is missing, `available()` is False and the dashboard falls back to
the browser's own voice.
"""
import json
import os
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from .hardware import Hardware

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "voice")
PYTHON = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
SERVER = os.path.join(ROOT, "server.py")
REFERENCE = os.path.join(ROOT, "reference", "me.wav")
READY_MARK = os.path.join(ROOT, ".venv", "aos-voice-ready")      # written by setup.ps1 when it finishes
SETUP = os.path.join(ROOT, "setup.ps1")
TMP = os.path.join(os.path.dirname(ROOT), ".tmp")
SETUP_LOG = os.path.join(TMP, "voice-setup.log")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IDLE_STOP = 20 * 60          # seconds without a request before the model is unloaded
MAX_RECORDING = 8 * 1024 * 1024


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Voice:
    def __init__(self):
        self.proc = None
        self.port = None
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.last_used = 0.0
        self.error = ""
        self.setup_proc = None
        self.setup_error = ""
        threading.Thread(target=self._idle_watch, daemon=True).start()

    @staticmethod
    def installed():
        return os.path.exists(READY_MARK) and os.path.exists(PYTHON)

    @classmethod
    def available(cls):
        return cls.installed() and os.path.exists(REFERENCE)

    def installing(self):
        if self.setup_proc is not None and self.setup_proc.poll() is not None:
            if self.setup_proc.returncode != 0 or not self.installed():
                self.setup_error = self._log_tail() or f"setup stopped with code {self.setup_proc.returncode}"
            self.setup_proc = None
        return self.setup_proc is not None

    @staticmethod
    def _log_tail():
        try:
            with open(SETUP_LOG, encoding="utf-8", errors="replace") as f:
                lines = [ln.strip() for ln in f if ln.strip() and "warn" not in ln.lower()]
            return " ".join(lines[-3:])[-400:]
        except OSError:
            return ""

    def install(self):
        """Run voice/setup.ps1 in the background: PyTorch, the speech package and the model."""
        if self.installing():
            return "installing"
        self.setup_error = ""
        os.makedirs(TMP, exist_ok=True)
        env = dict(os.environ, TEMP=TMP, TMP=TMP)
        log = open(SETUP_LOG, "w", encoding="utf-8")
        self.setup_proc = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", SETUP],
                                           cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                                           creationflags=NO_WINDOW)
        return "installing"

    def recording(self):
        """The current reference recording (WAV bytes), or None."""
        try:
            with open(REFERENCE, "rb") as f:
                return f.read()
        except OSError:
            return None

    def set_recording(self, data):
        """Save a WAV as the voice to clone. The dashboard converts any recording to WAV first."""
        if not data or len(data) > MAX_RECORDING or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
            raise ValueError("the recording must be a WAV file under 8 MB")
        os.makedirs(os.path.dirname(REFERENCE), exist_ok=True)
        tmp = REFERENCE + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, REFERENCE)
        self.stop()                   # the next request loads the engine with the new recording

    def remove_recording(self):
        self.stop()
        if os.path.exists(REFERENCE):
            os.remove(REFERENCE)

    def _alive(self):
        return self.proc is not None and self.proc.poll() is None

    def _call(self, method, path, body=None, timeout=5):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Voice-Token": self.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    def ready(self):
        if not self._alive():
            return False
        try:
            return json.loads(self._call("GET", "/health", timeout=1)).get("ready", False)
        except (OSError, ValueError):
            return False

    def status(self):
        return {"available": self.available(), "installed": self.installed(), "installing": self.installing(),
                "setup_error": self.setup_error, "has_recording": os.path.exists(REFERENCE),
                "running": self._alive(), "ready": self.ready(), "error": self.error}

    def start(self):
        """Start the engine if it is not running. Returns at once; loading takes a while."""
        if not self.installed():
            raise ValueError("the voice engine is not installed: install it in Settings, Read aloud voice")
        if not os.path.exists(REFERENCE):
            raise ValueError("there is no recording to clone: add one in Settings, Read aloud voice")
        with self.lock:
            if self._alive():
                return "running"
            self.port = _free_port()
            env = dict(os.environ, AOS_VOICE_TOKEN=self.token, HF_HOME=os.path.join(ROOT, "models"),
                       HF_HUB_OFFLINE="1", PYTHONIOENCODING="utf-8")
            tmp = os.path.join(os.path.dirname(ROOT), ".tmp")
            os.makedirs(tmp, exist_ok=True)
            env["TEMP"] = env["TMP"] = tmp
            log = open(os.path.join(tmp, "voice-server.log"), "w", encoding="utf-8")
            self.proc = subprocess.Popen([PYTHON, SERVER, "--port", str(self.port), "--reference", REFERENCE,
                                          "--parent", str(os.getpid())],
                                         cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                                         creationflags=NO_WINDOW)
            self.error = ""
            self.last_used = time.time()
            return "starting"

    def speak(self, text):
        """WAV bytes for text, starting the engine and waiting for it to load if need be."""
        self.start()
        deadline = time.time() + 180
        while not self.ready():
            if not self._alive():
                self.error = "the voice engine stopped while loading; see .tmp\\voice-server.log"
                raise ValueError(self.error)
            if time.time() > deadline:
                raise ValueError("the voice engine took too long to load")
            time.sleep(0.5)
        self.last_used = time.time()
        try:
            return self._call("POST", "/speak", {"text": text}, timeout=300)
        except urllib.error.HTTPError as e:
            raise ValueError(f"the voice engine failed: {e.read().decode('utf-8', 'replace')[:300]}")
        finally:
            self.last_used = time.time()

    def stop(self):
        with self.lock:
            if self._alive():
                Hardware.kill_tree(self.proc.pid)
            self.proc = None

    def _idle_watch(self):
        while True:
            time.sleep(60)
            if self._alive() and time.time() - self.last_used > IDLE_STOP:
                self.stop()
