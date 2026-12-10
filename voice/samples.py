"""Speak one test line with each reference clip in voice/reference, so you can hear which clip
clones your voice best. Writes voice/samples/<clip>.wav.

  voice\\.venv\\Scripts\\python.exe voice\\samples.py ["text to say"]

Copy the clip you like best to voice\\reference\\me.wav; that is the one Read aloud uses.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("HF_HOME", os.path.join(HERE, "models"))
sys.path.insert(0, HERE)
os.environ.setdefault("AOS_VOICE_TOKEN", "samples")

from server import Voice  # noqa: E402

TEXT = sys.argv[1] if len(sys.argv) > 1 else (
    "Item twelve is ready for review. The tests pass, but the reviewer wants to know whether "
    "the new save format should keep the old field names. Should I keep them, or rename them?")


def main():
    refs = sorted(f for f in os.listdir(os.path.join(HERE, "reference")) if f.endswith(".wav"))
    out = os.path.join(HERE, "samples")
    os.makedirs(out, exist_ok=True)
    v = None
    for f in refs:
        path = os.path.join(HERE, "reference", f)
        if v is None:
            v = Voice(path, "auto")
        else:
            v.model.prepare_conditionals(path, exaggeration=0.5)
        t = time.time()
        data = v.wav(TEXT)
        with open(os.path.join(out, f), "wb") as fh:
            fh.write(data)
        secs = (len(data) - 44) / 2 / v.model.sr
        print(f"{f}: {secs:.1f}s of speech made in {time.time() - t:.1f}s on {v.device}")


if __name__ == "__main__":
    main()
