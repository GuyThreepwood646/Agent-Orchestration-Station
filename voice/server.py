"""The cloned-voice engine for Read aloud. Runs in its own environment (voice\\.venv, made by
setup.ps1) because the speech model needs PyTorch, which AOS itself does not.

AOS starts this on demand and talks to it over 127.0.0.1. It loads Chatterbox once, conditions
it on a voice recording (each one worked out once, then kept), and turns text into a WAV.

  POST /speak   {"text": "...", "voice": "<id>"}  -> audio/wav (a recording in --voices)
  GET  /health                   -> {"ready": true, "device": "cuda"}

Every call must carry the X-Voice-Token that AOS passed in AOS_VOICE_TOKEN.
"""
import argparse
import hmac
import io
import json
import os
import re
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = os.environ.get("AOS_VOICE_TOKEN", "")
MAX_CHARS = 2000
CHUNK = 280           # Chatterbox keeps its quality best on a sentence or two at a time


def chunks(text):
    """Split into sentence groups of up to CHUNK characters."""
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    out, cur = [], ""
    for p in (p.strip() for p in parts):
        if not p:
            continue
        while len(p) > CHUNK:                       # a very long sentence: break at a comma or space
            cut = max(p.rfind(", ", 0, CHUNK), p.rfind(" ", 0, CHUNK))
            cut = cut if cut > 40 else CHUNK
            if cur:
                out.append(cur)
                cur = ""
            out.append(p[:cut].strip(" ,"))
            p = p[cut:].strip(" ,")
        if cur and len(cur) + 1 + len(p) > CHUNK:
            out.append(cur)
            cur = p
        else:
            cur = f"{cur} {p}".strip()
    if cur:
        out.append(cur)
    return out


class Voice:
    def __init__(self, reference, device, voices_dir=None):
        import torch
        from chatterbox.tts import ChatterboxTTS
        self.torch = torch
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        self.voices_dir = voices_dir
        self.model = ChatterboxTTS.from_pretrained(device=device)
        self.conds = {}               # (path, mtime) -> conditioning, so switching voices is quick
        self.lock = threading.Lock()
        if reference:
            self.use(reference)

    def use(self, path):
        """Condition the model on a recording; each recording is worked out once."""
        key = (path, os.path.getmtime(path))
        if key not in self.conds:
            self.model.prepare_conditionals(path, exaggeration=0.5)
            self.conds[key] = self.model.conds
        self.model.conds = self.conds[key]

    def voice_path(self, vid):
        if not (self.voices_dir and re.fullmatch(r"[a-z0-9-]{1,40}", vid or "")):
            raise ValueError("unknown voice")
        p = os.path.join(self.voices_dir, vid + ".wav")
        if not os.path.exists(p):
            raise ValueError("unknown voice")
        return p

    def wav(self, text, vid=None):
        import numpy as np
        sr = self.model.sr
        gap = np.zeros(int(sr * 0.18), dtype=np.float32)
        pieces = []
        with self.lock, self.torch.inference_mode():
            if vid:
                self.use(self.voice_path(vid))
            for c in chunks(text):
                a = self.model.generate(c, exaggeration=0.5, cfg_weight=0.5, temperature=0.7)
                pieces += [a.squeeze(0).detach().cpu().float().numpy(), gap]
        audio = np.concatenate(pieces) if pieces else gap
        pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(pcm)
        return buf.getvalue()


def make_handler(voice, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _refused(self):
            if self.headers.get("Host", "") not in hosts or self.headers.get("Origin"):
                return True
            return not (TOKEN and hmac.compare_digest(self.headers.get("X-Voice-Token", ""), TOKEN))

        def do_GET(self):
            if self._refused():
                return self._send(403, {"error": "refused"})
            if self.path == "/health":
                return self._send(200, {"ready": True, "device": voice.device})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if self._refused():
                return self._send(403, {"error": "refused"})
            if self.path != "/speak":
                return self._send(404, {"error": "not found"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                text = str(body.get("text", "")).strip()[:MAX_CHARS]
                if not text:
                    return self._send(400, {"error": "no text"})
                self._send(200, voice.wav(text, body.get("voice")), "audio/wav")
            except ValueError as e:
                self._send(400, {"error": str(e)})
            except Exception as e:
                self._send(500, {"error": f"{type(e).__name__}: {e}"})

    return Handler


def exit_with(pid):
    """Quit when AOS does, even if it was killed without stopping us, so the model frees the GPU."""
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x00100000, False, pid)          # SYNCHRONIZE
    if not h:
        os._exit(0)
    k.WaitForSingleObject(h, 0xFFFFFFFF)
    os._exit(0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8879)
    ap.add_argument("--voices", help="folder of voice recordings, <id>.wav; /speak picks one by id")
    ap.add_argument("--reference", help="a recording to load at start")
    ap.add_argument("--device", default=os.environ.get("AOS_VOICE_DEVICE", "auto"))
    ap.add_argument("--parent", type=int, default=0, help="AOS's process id: quit when it ends")
    a = ap.parse_args()
    if not TOKEN:
        sys.exit("voice: AOS_VOICE_TOKEN is not set")
    if a.parent and os.name == "nt":
        threading.Thread(target=exit_with, args=(a.parent,), daemon=True).start()
    httpd = ThreadingHTTPServer(("127.0.0.1", a.port), None)   # claim the port before the slow load
    voice = Voice(a.reference, a.device, a.voices)
    httpd.RequestHandlerClass = make_handler(voice, a.port)
    print(f"voice: ready on 127.0.0.1:{a.port} ({voice.device})", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
