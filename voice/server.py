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

# The model files are fetched at this exact Hugging Face commit, so a later install gets the same weights.
MODEL_REPO = "ResembleAI/chatterbox"
MODEL_REVISION = "5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18"
MODEL_FILES = ["ve.safetensors", "t3_cfg.safetensors", "s3gen.safetensors", "tokenizer.json", "conds.pt"]


def load_model(device):
    """Download (once) the pinned model files and load Chatterbox from them."""
    from pathlib import Path
    from huggingface_hub import hf_hub_download
    from chatterbox.tts import ChatterboxTTS
    local = None
    for f in MODEL_FILES:
        local = hf_hub_download(repo_id=MODEL_REPO, filename=f, revision=MODEL_REVISION)
    return ChatterboxTTS.from_local(Path(local).parent, device)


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


NEEDS_GB = 3.0        # what the model takes on a graphics card (2.4 GB at its peak), with room to work


def pick_device(torch):
    """The graphics card with the most free memory. When none has room, refuse: on a full card the
    model spills into system memory and runs about 40 times slower, too slow to talk."""
    if not torch.cuda.is_available():
        return "cpu"
    free = [(torch.cuda.mem_get_info(i)[0] / 2**30, i) for i in range(torch.cuda.device_count())]
    gb, i = max(free)
    if gb < NEEDS_GB:
        raise SystemExit(f"voice: no graphics card has {NEEDS_GB:g} GB free (most is {gb:.1f} GB); "
                         "close other GPU work, or set AOS_VOICE_DEVICE=cpu to run slowly on the processor")
    print(f"voice: using graphics card {i} ({gb:.1f} GB free)", flush=True)
    return f"cuda:{i}"


class Voice:
    def __init__(self, reference, device, voices_dir=None):
        import torch
        self.torch = torch
        if device == "auto":
            device = pick_device(torch)
        self.device = device
        self._on_card()
        self.voices_dir = voices_dir
        # On a graphics card, the main model (text to speech tokens) runs in bfloat16: 2.4 GB at its
        # peak instead of 3.3, a little faster, every word kept. The stages that make the sound stay
        # in full precision: halving those too garbled the words. AOS_VOICE_PRECISION=full turns it off.
        self.half = (device.startswith("cuda") and torch.cuda.is_bf16_supported()
                     and os.environ.get("AOS_VOICE_PRECISION", "") != "full")
        if self.half:
            # Load on the processor and halve it there, so the card never holds the full-size copy.
            m = load_model("cpu")
            m.t3.to(dtype=torch.bfloat16)
            for part in (m.t3, m.s3gen, m.ve):
                part.to(device)
            m.device = device
            if m.conds is not None:
                m.conds = m.conds.to(device)
            self.model = m
        else:
            self.model = load_model(device)
        self.conds = {}               # (path, mtime) -> conditioning, so switching voices is quick
        self.lock = threading.Lock()
        if reference:
            self.use(reference)

    def warm(self):
        """Work out every voice and say one short line, while loading: the first real request
        otherwise pays for both (about 12 seconds)."""
        if not self.voices_dir:
            return
        vids = sorted(f[:-4] for f in os.listdir(self.voices_dir) if f.endswith(".wav"))
        for vid in vids:
            try:
                with self._amp():
                    self.use(self.voice_path(vid))
            except Exception as e:                      # a bad recording should not stop the rest
                print(f"voice: could not prepare {vid}: {e}", flush=True)
        if vids:
            self.wav("Ready.")

    def _amp(self):
        """bfloat16 where the main model needs it; full precision everywhere else."""
        import contextlib
        return (self.torch.autocast("cuda", dtype=self.torch.bfloat16) if self.half
                else contextlib.nullcontext())

    def _on_card(self):
        """The speech package makes some tensors on plain "cuda", which is card 0 unless set, and the
        setting is per thread: set it in every thread that runs the model."""
        if self.device.startswith("cuda:"):
            self.torch.cuda.set_device(int(self.device.split(":")[1]))

    def use(self, path):
        """Condition the model on a recording; each recording is worked out once."""
        self._on_card()
        key = (path, os.path.getmtime(path))
        if key not in self.conds:
            with self._amp():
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
        with self.lock, self.torch.inference_mode(), self._amp():
            self._on_card()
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
    voice.warm()
    httpd.RequestHandlerClass = make_handler(voice, a.port)
    print(f"voice: ready on 127.0.0.1:{a.port} ({voice.device})", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
