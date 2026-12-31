"""Speech to text for voice playtests, run in voice/stt/.venv (setup.ps1 makes it). AOS (aos/playtalk.py)
calls it as a command and reads the JSON it writes:

    python transcribe.py <recording> <out.json> [--model small]
    python transcribe.py --download [--model small]

The output is {"model": ..., "seconds": <audio length>, "took": <seconds spent>, "sentences": [{"start", "end",
"text"}]}: one row per sentence, cut at the end of a sentence from the words' own times. Everything runs on the
CPU (int8); models live in voice/stt/models (HF_HOME), never downloaded while AOS runs unless asked.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("HF_HOME", os.path.join(HERE, "models"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
DEFAULT_MODEL = "small"         # medium took 1.9x real time on this CPU; small, beam 1, about 0.2x
ENDS = (".", "?", "!")


def load(name):
    from faster_whisper import WhisperModel
    return WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=max(1, (os.cpu_count() or 2) - 2))


def sentences(segments):
    """Sentence rows from faster-whisper segments with word times. A segment without words stays whole."""
    out, cur = [], []

    def flush():
        text = "".join(w.word for w in cur).strip()
        if text:
            out.append({"start": round(cur[0].start, 2), "end": round(cur[-1].end, 2), "text": text})
        cur.clear()

    for seg in segments:
        if not seg.words:
            if seg.text.strip():
                out.append({"start": round(seg.start, 2), "end": round(seg.end, 2), "text": seg.text.strip()})
            continue
        for w in seg.words:
            cur.append(w)
            if w.word.strip().endswith(ENDS):
                flush()
        flush()                     # a segment's end is a pause: never join across it
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("audio", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--download", action="store_true", help="fetch the model and stop")
    a = ap.parse_args(argv)
    t0 = time.time()
    model = load(a.model)
    if a.download:
        print(f"stt: model {a.model} ready")
        return 0
    if not (a.audio and a.out):
        ap.error("give a recording and an output file")
    segs, info = model.transcribe(a.audio, vad_filter=True, word_timestamps=True, beam_size=1)
    rows = sentences(segs)
    tmp = a.out + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"model": a.model, "seconds": round(info.duration, 1), "took": round(time.time() - t0, 1),
                   "sentences": rows}, f, indent=1)
    os.replace(tmp, a.out)
    print(f"stt: {len(rows)} sentences from {info.duration:.0f} s of audio in {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
