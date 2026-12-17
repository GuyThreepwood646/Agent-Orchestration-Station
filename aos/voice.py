"""Read aloud in cloned voices: optional. Settings installs the engine (voice/setup.ps1, about
8 GB, in its own environment) and takes recordings, one per voice (voice/voices/<id>.wav, named in
voice/voices/voices.json). AOS starts voice/server.py the first time the dashboard asks for it, and
stops it after a quiet spell so the speech model does not hold GPU memory while nobody is listening.

If the engine is missing or there is no voice, `available()` is False and the dashboard falls back
to the browser's own voice.
"""
import hashlib
import json
import os
import re
import secrets
import shutil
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
POCKET_PYTHON = os.path.join(ROOT, ".venv-pocket", "Scripts", "python.exe")
POCKET_SERVER = os.path.join(ROOT, "pocket_server.py")
VOICES = os.path.join(ROOT, "voices")
INDEX = os.path.join(VOICES, "voices.json")
OLD_REFERENCE = os.path.join(ROOT, "reference", "me.wav")         # the single voice of the first version
READY_MARK = os.path.join(ROOT, ".venv", "aos-voice-ready")      # written by setup.ps1 when it finishes
SETUP = os.path.join(ROOT, "setup.ps1")
TMP = os.path.join(os.path.dirname(ROOT), ".tmp")
SETUP_LOG = os.path.join(TMP, "voice-setup.log")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ABOVE_NORMAL = getattr(subprocess, "ABOVE_NORMAL_PRIORITY_CLASS", 0)
IDLE_STOP = int(os.environ.get("AOS_VOICE_IDLE_STOP", 2 * 60 * 60))  # seconds without a request before the model is unloaded
MAX_RECORDING = 8 * 1024 * 1024
MAX_VOICES = 20
CACHE = os.path.join(ROOT, "cache")    # speech already made, so a replay never needs the engine
CACHE_MB = 300
CACHE_MAX_FILES = 10                   # keep only the most recently played messages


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
        self.vlock = threading.Lock()
        self.last_used = 0.0
        self.error = ""
        self.setup_proc = None
        self.setup_error = ""
        self._streams = {}       # one-time sid -> (vid, text, expires_ts)
        self._slock = threading.Lock()
        self._migrate()
        threading.Thread(target=self._idle_watch, daemon=True).start()

    @staticmethod
    def _use_pocket():
        return os.path.exists(POCKET_PYTHON) and os.path.exists(POCKET_SERVER)

    # ---- voices
    @staticmethod
    def _load():
        try:
            with open(INDEX, encoding="utf-8") as f:
                return [v for v in json.load(f) if os.path.exists(os.path.join(VOICES, v["id"] + ".wav"))]
        except (OSError, ValueError):
            return []

    @staticmethod
    def _save(voices):
        os.makedirs(VOICES, exist_ok=True)
        with open(INDEX + ".tmp", "w", encoding="utf-8") as f:
            json.dump(voices, f, indent=2)
        os.replace(INDEX + ".tmp", INDEX)

    def _migrate(self):
        """The first version kept one recording at voice/reference/me.wav: make it a named voice."""
        if not os.path.exists(INDEX) and os.path.exists(OLD_REFERENCE):
            os.makedirs(VOICES, exist_ok=True)
            shutil.copyfile(OLD_REFERENCE, os.path.join(VOICES, "me.wav"))
            self._save([{"id": "me", "name": "My voice"}])

    def voices(self):
        return self._load()

    def path(self, vid):
        if not any(v["id"] == vid for v in self._load()):
            raise ValueError("there is no voice with that id")
        return os.path.join(VOICES, vid + ".wav")

    def recording(self, vid):
        """A voice's recording (WAV bytes), or None."""
        try:
            with open(self.path(vid), "rb") as f:
                return f.read()
        except (OSError, ValueError):
            return None

    def add_voice(self, name, data):
        """Save a WAV as a new voice. The dashboard converts any recording to WAV first."""
        name = re.sub(r"\s+", " ", str(name or "")).strip()[:40]
        if not name:
            raise ValueError("give the voice a name")
        if not data or len(data) > MAX_RECORDING or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
            raise ValueError("the recording must be a WAV file under 8 MB")
        with self.vlock:
            voices = self._load()
            if len(voices) >= MAX_VOICES:
                raise ValueError(f"there are already {MAX_VOICES} voices; remove one first")
            if any(v["name"].lower() == name.lower() for v in voices):
                raise ValueError(f"there is already a voice called {name}")
            base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "voice"
            vid, n = base, 2
            while any(v["id"] == vid for v in voices):
                vid, n = f"{base}-{n}", n + 1
            os.makedirs(VOICES, exist_ok=True)
            dest = os.path.join(VOICES, vid + ".wav")
            with open(dest + ".tmp", "wb") as f:
                f.write(data)
            os.replace(dest + ".tmp", dest)
            self._save(voices + [{"id": vid, "name": name}])
        return vid

    def remove_voice(self, vid):
        with self.vlock:
            p = self.path(vid)
            self._save([v for v in self._load() if v["id"] != vid])
            os.remove(p)

    # ---- engine install
    @classmethod
    def installed(cls):
        return cls._use_pocket() or (os.path.exists(READY_MARK) and os.path.exists(PYTHON))

    def available(self):
        return self.installed() and bool(self._load())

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

    # ---- engine process
    def _alive(self):
        return self.proc is not None and self.proc.poll() is None

    def _call(self, method, path, body=None, timeout=5):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Voice-Token": self.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    def ready(self):
        """True once the engine has loaded, for as long as it runs. Asked only until then: a busy
        engine can be slow to answer, which is no reason to think it is not ready."""
        if not self._alive():
            self._was_ready = False
            return False
        if getattr(self, "_was_ready", False):
            return True
        try:
            self._was_ready = json.loads(self._call("GET", "/health", timeout=3)).get("ready", False)
        except (OSError, ValueError):
            self._was_ready = False
        return self._was_ready

    @staticmethod
    def _why_stopped():
        """The engine's own last 'voice:' line, such as no graphics card having room."""
        try:
            with open(os.path.join(TMP, "voice-server.log"), encoding="utf-8", errors="replace") as f:
                lines = [ln.strip() for ln in f.read().replace("\r", "\n").splitlines()
                         if ln.startswith("voice: ") and not ln.startswith(("voice: using", "voice: ready"))]
            return lines[-1][len("voice: "):] if lines else ""
        except OSError:
            return ""

    def status(self):
        return {"available": self.available(), "installed": self.installed(), "installing": self.installing(),
                "setup_error": self.setup_error, "voices": self.voices(),
                "running": self._alive(), "ready": self.ready(), "error": self.error,
                "engine": "pocket-tts" if self._use_pocket() else "chatterbox-turbo",
                "streaming": self._use_pocket()}

    def start(self):
        """Start the engine if it is not running. Returns at once; loading takes a few seconds."""
        if not self.installed():
            raise ValueError("the voice engine is not installed: install it in Settings, Read aloud voice")
        if not self._load():
            raise ValueError("there is no voice yet: add one in Settings, Read aloud voice")
        with self.lock:
            if self._alive():
                return "running"
            self.port = _free_port()
            use_pocket = self._use_pocket()
            py = POCKET_PYTHON if use_pocket else PYTHON
            srv = POCKET_SERVER if use_pocket else SERVER
            env = dict(os.environ, AOS_VOICE_TOKEN=self.token, HF_HOME=os.path.join(ROOT, "models"),
                       HF_HUB_CACHE=os.path.join(ROOT, "models", "hub"),
                       HF_HUB_OFFLINE="1", PYTHONIOENCODING="utf-8", TEMP=TMP, TMP=TMP)
            os.makedirs(TMP, exist_ok=True)
            log = open(os.path.join(TMP, "voice-server.log"), "w", encoding="utf-8")
            self.proc = subprocess.Popen([py, srv, "--port", str(self.port), "--voices", VOICES,
                                          "--parent", str(os.getpid())],
                                         cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                                         creationflags=NO_WINDOW | ABOVE_NORMAL)
            self.error = ""
            self.last_used = time.time()
            return "starting"

    @classmethod
    def _has_onnx(cls, vid):
        if not vid:
            return False
        p = os.path.join(VOICES, f"{vid}.onnx")
        return os.path.exists(p) and os.path.exists(p + ".json")

    @classmethod
    def _cache_path(cls, vid, text):
        """Where this text in this voice is kept once spoken: a new recording/model for the voice,
        or other words, give another file."""
        try:
            if cls._has_onnx(vid):
                stamp = os.path.getmtime(os.path.join(VOICES, f"{vid}.onnx"))
                tag = "piper"
            else:
                stamp = os.path.getmtime(os.path.join(VOICES, f"{vid}.wav"))
                tag = "pocket3" if cls._use_pocket() else "turbo"
        except OSError:
            return None
        key = hashlib.sha256(f"{tag}\n{vid}\n{stamp}\n{text}".encode("utf-8")).hexdigest()[:32]
        return os.path.join(CACHE, key + ".wav")

    @staticmethod
    def _prune_cache():
        """Keep at most CACHE_MAX_FILES and under CACHE_MB, dropping the least recently played first."""
        try:
            files = [os.path.join(CACHE, f) for f in os.listdir(CACHE) if f.endswith(".wav")]
            files.sort(key=os.path.getatime)
            total = sum(os.path.getsize(f) for f in files)
            while files and (len(files) > CACHE_MAX_FILES or total > CACHE_MB * 1024 * 1024):
                f = files.pop(0)
                total -= os.path.getsize(f)
                os.remove(f)
        except OSError:
            pass

    def speak(self, text, vid=None):
        """WAV bytes for text in a voice (the first one if not given). Text spoken before is played
        from the cache, so a replay never needs the engine; otherwise this starts the engine and
        waits for it to load if need be."""
        voices = self._load()
        vid = vid if any(v["id"] == vid for v in voices) else (voices[0]["id"] if voices else None)
        cached = self._cache_path(vid, text) if vid else None
        if cached and os.path.exists(cached):
            with open(cached, "rb") as f:
                data = f.read()
            os.utime(cached)                       # recently played: kept longest
            return data
        data = self._speak(text, vid)
        if cached:
            os.makedirs(CACHE, exist_ok=True)
            with open(cached + ".tmp", "wb") as f:
                f.write(data)
            os.replace(cached + ".tmp", cached)
            self._prune_cache()
        return data

    def cached(self, text, vid):
        """True when this text in this voice can be played without the engine."""
        p = self._cache_path(vid, text) if vid else None
        return bool(p and os.path.exists(p))

    def _wait_ready(self):
        self.start()
        deadline = time.time() + 180
        while not self.ready():
            if not self._alive():
                self.error = self._why_stopped() or "the voice engine stopped while loading; see .tmp\\voice-server.log"
                raise ValueError(self.error)
            if time.time() > deadline:
                raise ValueError("the voice engine took too long to load")
            time.sleep(0.25)

    def _speak(self, text, vid):
        self._wait_ready()
        self.last_used = time.time()
        try:
            return self._call("POST", "/speak", {"text": text, "voice": vid}, timeout=300)
        except urllib.error.HTTPError as e:
            raise ValueError(f"the voice engine failed: {e.read().decode('utf-8', 'replace')[:300]}")
        finally:
            self.last_used = time.time()

    def create_stream(self, text, vid=None):
        """Issue a one-time stream id for GET /api/voice/stream so <audio> can stream progressively."""
        text = str(text or "").strip()[:50000]
        if not text:
            raise ValueError("no text")
        voices = self._load()
        vid = vid if any(v["id"] == vid for v in voices) else (voices[0]["id"] if voices else None)
        if not vid:
            raise ValueError("there is no voice yet")
        is_cached = self.cached(text, vid)
        if not is_cached:
            self.start()
        now = time.time()
        sid = secrets.token_urlsafe(24)
        with self._slock:
            # Prune any expired unused stream tickets.
            self._streams = {k: v for k, v in self._streams.items() if v[2] > now}
            self._streams[sid] = (vid, text, now + 60)
        return {"id": sid, "ready": self.ready(), "cached": is_cached, "fast": self._has_onnx(vid)}

    def iter_stream(self, sid):
        """Yield WAV bytes for a one-time stream id (from cache if present, else live from the engine)."""
        with self._slock:
            item = self._streams.pop(sid, None)
        if not item or item[2] < time.time():
            raise ValueError("stream expired or unknown")
        vid, text, _ = item
        cached = self._cache_path(vid, text)
        if cached and os.path.exists(cached):
            with open(cached, "rb") as f:
                data = f.read()
            os.utime(cached)
            yield data
            return
        self._wait_ready()
        self.last_used = time.time()
        if not self._use_pocket():
            data = self._speak(text, vid)
            if cached:
                os.makedirs(CACHE, exist_ok=True)
                with open(cached + ".tmp", "wb") as f:
                    f.write(data)
                os.replace(cached + ".tmp", cached)
                self._prune_cache()
            yield data
            return
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/speak-stream",
            method="POST",
            data=json.dumps({"text": text, "voice": vid}).encode(),
            headers={"X-Voice-Token": self.token, "Content-Type": "application/json"},
        )
        raw_parts = []
        completed = False
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                read_fn = getattr(r, "read1", r.read)
                while True:
                    chunk = read_fn(4096)
                    if not chunk:
                        break
                    raw_parts.append(chunk)
                    yield chunk
            completed = True
        finally:
            self.last_used = time.time()
            if not completed and self._use_pocket() and self._alive():
                try:
                    self._call("POST", "/cancel", {}, timeout=1)
                except Exception:
                    pass
            if completed and cached and raw_parts:
                # Fix up the 44-byte RIFF/data sizes so the cached WAV is a standard playable file.
                import struct
                blob = b"".join(raw_parts)
                if len(blob) > 44 and blob[:4] == b"RIFF":
                    data_len = len(blob) - 44
                    fixed = b"RIFF" + struct.pack("<I", 36 + data_len) + blob[8:40] + struct.pack("<I", data_len) + blob[44:]
                    os.makedirs(CACHE, exist_ok=True)
                    with open(cached + ".tmp", "wb") as f:
                        f.write(fixed)
                    os.replace(cached + ".tmp", cached)
                    self._prune_cache()

    def stop(self):
        with self.lock:
            if self._alive():
                Hardware.kill_tree(self.proc.pid)
            self.proc = None

    def _idle_watch(self):
        while True:
            time.sleep(60)
            # Pocket TTS uses 0 GB VRAM and ~350 MB RAM, so keep it warm to avoid cold starts.
            if not self._use_pocket() and self._alive() and time.time() - self.last_used > IDLE_STOP:
                self.stop()
