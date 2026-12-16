"""CPU-only streaming cloned-voice engine powered by Kyutai Pocket TTS.

Runs in its own lightweight environment (voice\\.venv-pocket, ~180 MB) with 0 GB GPU VRAM and
~150-200 ms time-to-first-audio. Stays warm in ~350 MB RAM so there are no cold-start waits.

  POST /speak         {"text": "...", "voice": "<id>"}  -> complete audio/wav
  POST /speak-stream  {"text": "...", "voice": "<id>"}  -> streaming audio/wav (24 kHz 16-bit mono PCM)
  GET  /health                                          -> {"ready": true, "device": "cpu", "engine": "pocket-tts"}

Every call must carry the X-Voice-Token that AOS passed in AOS_VOICE_TOKEN.
"""
import argparse
import hmac
import io
import json
import os
import re
import struct
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = os.environ.get("AOS_VOICE_TOKEN", "")
MAX_CHARS = 50000
PARA_MAX = 400       # Keep Pocket TTS chunks at paragraph/sentence scale for steady prosody


def split_paragraphs(text):
    """Split text into natural paragraphs/sentences up to PARA_MAX chars."""
    out = []
    for para in re.split(r"\n+", text):
        para = para.strip()
        if not para:
            continue
        if len(para) <= PARA_MAX:
            out.append(para)
            continue
        cur = ""
        for s in re.split(r"(?<=[.!?])\s+", para):
            s = s.strip()
            if not s:
                continue
            if cur and len(cur) + 1 + len(s) > PARA_MAX:
                out.append(cur)
                cur = s
            else:
                cur = f"{cur} {s}".strip()
        if cur:
            out.append(cur)
    return out


def streaming_wav_header(sr, channels=1, bits=16):
    """44-byte RIFF/WAVE header with 0xFFFFFFFF sizes for progressive HTTP streaming."""
    byte_rate = sr * channels * (bits // 8)
    block_align = channels * (bits // 8)
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 0xFFFFFFFF, b"WAVE",
        b"fmt ", 16, 1, channels, sr, byte_rate, block_align, bits,
        b"data", 0xFFFFFFFF,
    )


class PocketVoice:
    def __init__(self, voices_dir=None):
        import torch
        from pocket_tts import TTSModel

        # Cap CPU threads so Pocket TTS stays fast (~2x RT) without starving other workloads.
        torch.set_num_threads(min(4, max(2, (os.cpu_count() or 4) // 4)))
        self.device = "cpu"
        self.voices_dir = voices_dir
        self.model = TTSModel.load_model()
        self.sr = self.model.sample_rate
        if not getattr(self.model, "has_voice_cloning", True):
            raise SystemExit(
                "voice: pocket-tts loaded without voice cloning; accept terms at "
                "https://huggingface.co/kyutai/pocket-tts and restart"
            )
        self.states = {}        # (path, mtime) -> pocket-tts voice state
        self.lock = threading.Lock()

    def warm(self):
        """Pre-compute voice states for every saved voice so the first request starts in ~200 ms."""
        if not self.voices_dir:
            return
        vids = sorted(f[:-4] for f in os.listdir(self.voices_dir) if f.endswith(".wav"))
        for vid in vids:
            try:
                self.state_for(self.voice_path(vid))
                print(f"voice: prepared {vid}", flush=True)
            except Exception as e:
                print(f"voice: could not prepare {vid}: {e}", flush=True)

    def voice_path(self, vid):
        if not (self.voices_dir and re.fullmatch(r"[a-z0-9-]{1,40}", vid or "")):
            raise ValueError("unknown voice")
        p = os.path.join(self.voices_dir, vid + ".wav")
        if not os.path.exists(p):
            raise ValueError("unknown voice")
        return p

    def state_for(self, path):
        mtime = os.path.getmtime(path)
        key = (path, mtime)
        if key not in self.states:
            self.states[key] = self.model.get_state_for_audio_prompt(path)
        return self.states[key]

    def stream_pcm(self, text, vid, cancel_event=None):
        """Yield 16-bit mono PCM byte chunks as Pocket TTS generates them."""
        import numpy as np

        paras = split_paragraphs(text)
        if not paras:
            return
        gap = (np.zeros(int(self.sr * 0.22), dtype=np.int16)).tobytes()
        with self.lock:
            state = self.state_for(self.voice_path(vid))
            for idx, para in enumerate(paras):
                if cancel_event and cancel_event.is_set():
                    return
                for chunk in self.model.generate_audio_stream(state, para, copy_state=True):
                    if cancel_event and cancel_event.is_set():
                        return
                    samples = chunk.detach().cpu().numpy().reshape(-1)
                    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
                    yield pcm
                if idx + 1 < len(paras):
                    yield gap

    def wav(self, text, vid):
        pcm = b"".join(self.stream_pcm(text, vid))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.sr)
            w.writeframes(pcm)
        return buf.getvalue()


def make_handler(voice, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            try:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                self.close_connection = True

        def _refused(self):
            if self.headers.get("Host", "") not in hosts or self.headers.get("Origin"):
                return True
            return not (TOKEN and hmac.compare_digest(self.headers.get("X-Voice-Token", ""), TOKEN))

        def do_GET(self):
            if self._refused():
                return self._send(403, {"error": "refused"})
            if self.path == "/health":
                return self._send(200, {"ready": True, "device": voice.device, "engine": "pocket-tts", "sr": voice.sr})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if self._refused():
                return self._send(403, {"error": "refused"})
            if self.path not in ("/speak", "/speak-stream"):
                return self._send(404, {"error": "not found"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                text = str(body.get("text", "")).strip()[:MAX_CHARS]
                vid = body.get("voice")
                if not text:
                    return self._send(400, {"error": "no text"})
                voice.voice_path(vid)   # validate before sending streaming headers
                if self.path == "/speak":
                    return self._send(200, voice.wav(text, vid), "audio/wav")

                # Streaming WAV response: audio starts playing in ~200 ms.
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(streaming_wav_header(voice.sr))
                self.wfile.flush()
                for pcm in voice.stream_pcm(text, vid):
                    self.wfile.write(pcm)
                    self.wfile.flush()
                self.close_connection = True
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                self.close_connection = True
            except ValueError as e:
                self._send(400, {"error": str(e)})
            except Exception as e:
                self._send(500, {"error": f"{type(e).__name__}: {e}"})

    return Handler


def exit_with(pid):
    """Quit when AOS does, even if it was killed without stopping us."""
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
    ap.add_argument("--parent", type=int, default=0, help="AOS's process id: quit when it ends")
    a = ap.parse_args()
    if not TOKEN:
        sys.exit("voice: AOS_VOICE_TOKEN is not set")
    if a.parent and os.name == "nt":
        threading.Thread(target=exit_with, args=(a.parent,), daemon=True).start()
    httpd = ThreadingHTTPServer(("127.0.0.1", a.port), None)
    voice = PocketVoice(a.voices)
    voice.warm()
    httpd.RequestHandlerClass = make_handler(voice, a.port)
    print(f"voice: ready on 127.0.0.1:{a.port} (pocket-tts cpu)", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
