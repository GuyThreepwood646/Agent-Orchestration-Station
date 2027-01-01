"""Voice playtests: the owner presses Record on the dashboard while playing and talks; AOS keeps the recording in
<repo>/.aos/playtests/<id>/, turns the speech into text on this PC (voice/stt, faster-whisper, optional), takes one
frame of the screen before each sentence when a window was recorded too, and writes report.md: findings with the
time, the owner's exact words, the frame and "possibly already reported (Nx)". One model call groups the sentences
into findings; the transcript and frames go to the model provider for it. The findings are raised for planning
(findings.raise_landing, source "owner playtest voice").

AOS never deletes a recording by itself: only the owner's Delete on the dashboard does.
"""
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import traceback

from . import judgements, providers
from .findings import LANDING_KV, OWNER_SOURCE, VOICE_SOURCE

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STT = os.path.join(HERE, "voice", "stt")
STT_PYTHON = os.path.join(STT, ".venv", "Scripts", "python.exe")
STT_SCRIPT = os.path.join(STT, "transcribe.py")
STT_SETUP = os.path.join(STT, "setup.ps1")
STT_MARK = os.path.join(STT, ".venv", "aos-stt-ready")      # written by setup.ps1 when it finishes
TMP = os.path.join(HERE, ".tmp")
STT_LOG = os.path.join(TMP, "stt-setup.log")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BELOW_NORMAL = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)

RECORDING = "recording.webm"
META = "meta.json"
REPORT = "report.md"
FINDINGS = "findings.json"            # the report's findings for the page: time, words, clip
CLIP_NAME = re.compile(r"^c\d{3}\.mp4$")
CLIP_LEAD = 8.0                       # seconds of play before the owner starts talking: what they react to
CLIP_TAIL = 1.5                       # after they stop
CLIP_MAX = 30.0
ID = re.compile(r"^\d{8}-\d{6}(-[0-9a-f]{4})?$")
CHUNK_MAX = 32 * 1024 * 1024          # one upload piece (the page sends one every few seconds)
RECORDING_MAX = 8 * 1024 * 1024 * 1024
FRAME_LEAD = 1.5                      # seconds before a sentence starts: what the owner was reacting to
FINDING_CAP = 5                       # findings one playtest raises for planning; the report lists them all
PROMPT_SENTENCES = 400
STT_TIMEOUT = 45 * 60     # the small model takes about 0.2x real time; a run this long is stuck, so it fails
_LOCK = threading.Lock()
_setup = {"proc": None, "error": ""}
_running = {}                         # (repo, id) -> thread, while a report is made

GROUP_PROMPT = """You group a game owner's spoken playtest notes into findings.

Below are the sentences the owner said while playing, numbered, with the time each began{frames_note}.

Rules:
- A finding is one thing the owner noticed: a problem, a confusion, a wish, or something they liked. Put every
  sentence about the same subject in one finding, in order, even when the owner comes back to it minutes later.
  Leave out sentences that note nothing (thinking aloud, counting, greetings).
- "kind": "praise" when the owner only says something works or they like it ("so far so good", "watering
  works"); otherwise "problem".
- "subject": what the finding is about, in 2 to 5 words.
- Use only what the owner said{frames_rule}. Give no causes, no fixes and no ideas.
- "seen": {seen_rule}

Reply with ONLY one JSON object and nothing else:
{{"findings": [{{"sentences": [3, 4], "kind": "problem", "subject": "jump height", "seen": ""}}]}}

Sentences:
{sentences}
"""
FRAMES_NOTE = (", and a picture of the game's window taken 1.5 s before it began (the frame files are in your "
               "working folder; open one with Read only when the words point at something on screen)")
FRAMES_RULE = " and what is visible in the frame"
SEEN_FRAME = "what the frame shows that the words are about, in at most 15 words, or \"\" when nothing applies."
SEEN_NONE = "always \"\" (no pictures were recorded)."
CARD = ("You read a playtest transcript and group the owner's sentences into findings. You only read; "
        "you change no files and run nothing.")
STOP = set("the and for are but not you all any can had her was one our out has him his how its may new now old see "
           "two way who did get got let put say she too use that this with have from they will what when your just "
           "like then than them there their here into some very really about would could should which while where "
           "been were also only even much more most such over again feel feels felt kind sort okay yeah well "
           "owner words scored playtest said possibly already reported seen".split())


# ---- the optional speech-to-text engine (Settings installs it)
def stt_installed():
    return os.path.isfile(STT_MARK) and os.path.isfile(STT_PYTHON)


def stt_status():
    with _LOCK:
        p = _setup["proc"]
        if p is not None and p.poll() is not None:
            if p.returncode != 0 or not stt_installed():
                _setup["error"] = _log_tail() or f"setup stopped with code {p.returncode}"
            _setup["proc"] = None
        return {"installed": stt_installed(), "installing": _setup["proc"] is not None, "error": _setup["error"]}


def _log_tail():
    try:
        with open(STT_LOG, encoding="utf-8", errors="replace") as f:
            lines = [ln.strip() for ln in f if ln.strip() and "warn" not in ln.lower()]
        return " ".join(lines[-3:])[-400:]
    except OSError:
        return ""


def stt_install():
    """Run voice/stt/setup.ps1 in the background. Only the owner's Install button calls this."""
    if stt_status()["installing"]:
        return "installing"
    os.makedirs(TMP, exist_ok=True)
    with _LOCK:
        _setup["error"] = ""
        log = open(STT_LOG, "w", encoding="utf-8")
        _setup["proc"] = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", STT_SETUP],
                                          cwd=STT, env=dict(os.environ, TEMP=TMP, TMP=TMP), stdout=log,
                                          stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
    return "installing"


def whisper(audio, work):
    """Sentences [{start, end, text}] of a recording, from the local engine."""
    if not stt_installed():
        raise RuntimeError("the speech to text engine is not installed (Settings, Read aloud voice)")
    out = os.path.join(work, "transcript.json")
    log = os.path.join(work, "transcribe.log")
    with open(log, "w", encoding="utf-8") as fh:
        code = subprocess.run([STT_PYTHON, STT_SCRIPT, audio, out], cwd=STT, stdout=fh, stderr=subprocess.STDOUT,
                              env=dict(os.environ, TEMP=TMP, TMP=TMP, HF_HUB_OFFLINE="1"), timeout=STT_TIMEOUT,
                              creationflags=NO_WINDOW | BELOW_NORMAL).returncode
    if code or not os.path.isfile(out):
        with open(log, encoding="utf-8", errors="replace") as fh:
            tail = " ".join(fh.read().split())[-300:]
        raise RuntimeError(f"speech to text failed: {tail or f'code {code}'}")
    with open(out, encoding="utf-8") as fh:
        return json.load(fh)["sentences"]


# ---- the playtests on disk
def root(eng):
    return os.path.join(eng.cfg.dir, "playtests")


def _dir(eng, pid):
    if not ID.match(str(pid or "")):
        raise ValueError("no such playtest")
    d = os.path.join(root(eng), pid)
    if not os.path.isfile(os.path.join(d, META)):
        raise ValueError("no such playtest")
    return d


def _meta(d):
    with open(os.path.join(d, META), encoding="utf-8") as fh:
        return json.load(fh)


def _save(d, meta):
    tmp = os.path.join(d, META + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    os.replace(tmp, os.path.join(d, META))


def _set(d, **kw):
    with _LOCK:
        m = _meta(d)
        m.update(kw)
        _save(d, m)
        return m


def start(eng, screen=False):
    """A new playtest folder, waiting for the recording's pieces. Returns its id."""
    pid = time.strftime("%Y%m%d-%H%M%S")
    if os.path.exists(os.path.join(root(eng), pid)):
        pid += "-" + secrets.token_hex(2)
    d = os.path.join(root(eng), pid)
    os.makedirs(d)
    _save(d, {"id": pid, "state": "recording", "screen": bool(screen), "started": time.time(), "parts": 0,
              "bytes": 0, "error": ""})
    return pid


def append(eng, pid, seq, stream, n):
    """Write piece number seq (n bytes read from stream) to the end of the recording. Pieces come in order."""
    d = _dir(eng, pid)
    if not 0 < n <= CHUNK_MAX:
        raise ValueError("a recording piece must be 1 byte to 32 MB")
    with _LOCK:
        m = _meta(d)
        if m["state"] != "recording":
            raise ValueError("this playtest is not recording")
        if int(seq) != m["parts"]:
            raise ValueError(f"piece {seq} came out of order; expected {m['parts']}")
        if m["bytes"] + n > RECORDING_MAX:
            raise ValueError("the recording is too large")
        left = n
        with open(os.path.join(d, RECORDING), "ab") as fh:
            while left:
                got = stream.read(min(left, 1 << 20))
                if not got:
                    raise ValueError("the recording piece ended early")
                fh.write(got)
                left -= len(got)
        m["parts"] += 1
        m["bytes"] += n
        _save(d, m)
    return {"parts": m["parts"], "bytes": m["bytes"]}


def stop(eng, pid):
    d = _dir(eng, pid)
    with _LOCK:
        m = _meta(d)
        if m["state"] == "recording":
            m.update(state="recorded" if m["bytes"] else "empty", stopped=time.time())
            _save(d, m)
    return m


def listed(eng):
    """Every playtest, newest first, as the dashboard shows them."""
    out = []
    try:
        names = sorted((n for n in os.listdir(root(eng)) if ID.match(n)), reverse=True)
    except OSError:
        return out
    for n in names:
        d = os.path.join(root(eng), n)
        try:
            m = _meta(d)
        except (OSError, ValueError):
            continue
        m["report"] = os.path.isfile(os.path.join(d, REPORT))
        m["running"] = (eng.repo, n) in _running
        if m.get("state") in ("transcribing", "grouping") and not m["running"]:
            # its job ended with the AOS process that ran it (a restart): offer Make report and Delete again
            m.update(state="failed", error=m.get("error") or "the report stopped before it finished (AOS restarted); "
                                                               "press Make report again")
        out.append(m)
    return out


def delete(eng, pid):
    """The owner's Delete: the whole folder, recording, frames and report. Not while a report is being made."""
    d = _dir(eng, pid)
    if (eng.repo, pid) in _running:
        raise ValueError("the report for this playtest is being made; delete it after it ends")
    if _meta(d).get("state") == "recording":
        raise ValueError("this playtest is still recording; stop it first")
    shutil.rmtree(d)


def report_text(eng, pid):
    p = os.path.join(_dir(eng, pid), REPORT)
    if not os.path.isfile(p):
        raise ValueError("no report yet")
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def report_findings(eng, pid):
    """The report's findings with their clips, for the page; [] for a report made before clips."""
    try:
        with open(os.path.join(_dir(eng, pid), FINDINGS), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return []


# ---- the report
def make_report(eng, pid):
    """Start the report job for a stopped playtest in the background."""
    d = _dir(eng, pid)
    with _LOCK:
        if (eng.repo, pid) in _running:
            return "running"
        if _meta(d)["state"] in ("recording", "empty"):
            raise ValueError("there is no finished recording to report on")
        th = threading.Thread(target=_job, args=(eng, pid), daemon=True, name=f"playtalk-{pid}")
        _running[(eng.repo, pid)] = th
    th.start()
    return "running"


def _job(eng, pid):
    try:
        run_report(eng, pid)
    except Exception as e:                       # noqa: BLE001
        try:
            _set(_dir(eng, pid), state="failed", error=str(e)[:400])
        except (OSError, ValueError):
            pass
        if hasattr(eng, "log"):
            eng.log("playtest", f"voice playtest {pid}: the report failed: {e}")
            if not isinstance(e, RuntimeError):
                eng.log("error", "playtalk: " + traceback.format_exc(limit=3))
    finally:
        _running.pop((eng.repo, pid), None)


def run_report(eng, pid, transcribe=None, group=None):
    """Transcribe, take frames, group, write report.md and raise the findings. Returns the report's path.
    transcribe(audio, folder) -> sentences; group(prompt, folder) -> the model's reply text (both replaceable)."""
    d = _dir(eng, pid)
    meta = _set(d, state="transcribing", error="")
    audio = os.path.join(d, RECORDING)
    have_video = meta.get("screen") and os.path.isfile(audio)
    kept = os.path.join(d, "transcript.json")
    if os.path.isfile(kept) and not os.path.isfile(audio):
        # the full recording was deleted after the first report: the words, frames and clips it left are reused
        with open(kept, encoding="utf-8") as fh:
            sents = json.load(fh)["sentences"]
    else:
        sents = (transcribe or whisper)(audio, d)
        if not os.path.isfile(kept):
            with open(kept, "w", encoding="utf-8") as fh:
                json.dump({"sentences": sents}, fh, indent=1)
    sents = [s for s in sents if str(s.get("text", "")).strip()]
    frames = _frames(audio, d, sents) if have_video else _kept(d, "frames", range(len(sents)), "s{:03d}.jpg")
    _set(d, state="grouping")
    check = f"playtest {pid}"
    earlier = earlier_owner_findings(eng, exclude=check)
    grouped, why = [], ""
    if sents:
        try:
            reply = (group or (lambda text, cwd: ask_model(eng, text, cwd)))(group_prompt(sents, frames), d)
            grouped = merge_same(parse_groups(reply, len(sents)), sents)
            if not grouped:
                why = "the model's grouping named no sentence"
        except Exception as e:                   # noqa: BLE001
            why = f"the model's grouping failed: {e}"
    found, liked = [], []
    for g in grouped:
        words = quote(sents, g["sentences"])
        first = g["sentences"][0]
        if g["praise"]:
            liked.append({"at": float(sents[first]["start"]), "words": words, "subject": g["subject"]})
            continue
        found.append({"at": float(sents[first]["start"]), "words": words, "frame": frames.get(first, ""),
                      "clip": _clip(audio, d, sents, g["sentences"]) if have_video
                      else _kept(d, "clips", [first], "c{:03d}.mp4", first).get(first, ""),
                      "seen": g["seen"] if frames.get(first) else "", "repeats": repeats(words, earlier)})
    path = os.path.join(d, REPORT)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render(pid, meta, sents, found, why, liked))
    with open(os.path.join(d, FINDINGS), "w", encoding="utf-8") as fh:
        json.dump([{k: f[k] for k in ("at", "words", "clip", "repeats")} for f in found], fh, indent=1)
    keep_praise(eng, pid, liked)
    raised = raise_findings(eng, check, found) if found else []
    gone = {}
    if have_video and not why and os.path.isfile(kept) and all(f["clip"] for f in found):
        # The owner's choice: only the clips are kept (every finding has one). The words stay in transcript.json for a report made again.
        os.remove(audio)
        gone = {"video_deleted": True}
    _set(d, state="done", findings=len(found), raised=len(raised), error=why, **gone)
    if hasattr(eng, "log"):
        eng.log("playtest", f"voice playtest {pid}: {len(found)} finding(s) in {path}; {len(raised)} raised for planning")
    return path


def _frames(audio, d, sents):
    """{sentence index: "frames/sNNN.jpg"}: one picture FRAME_LEAD seconds before each sentence starts."""
    ff = shutil.which("ffmpeg")
    if not ff:
        return {}
    os.makedirs(os.path.join(d, "frames"), exist_ok=True)
    out = {}
    for i, s in enumerate(sents):
        name = f"s{i + 1:03d}.jpg"
        t = max(0.0, float(s["start"]) - FRAME_LEAD)
        r = subprocess.run([ff, "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", audio, "-frames:v", "1", "-vf",
                            "scale='min(1280,iw)':-2", "-q:v", "4", os.path.join(d, "frames", name)],
                           capture_output=True, timeout=120, creationflags=NO_WINDOW)
        if r.returncode == 0 and os.path.isfile(os.path.join(d, "frames", name)):
            out[i] = f"frames/{name}"
    return out


def _kept(d, sub, idx, pattern, offset=None):
    """{sentence index: "sub/name"} for files an earlier report left, when there is no recording to cut again."""
    out = {}
    for i in idx:
        k = i if offset is None else offset
        name = pattern.format(k + 1)
        if os.path.isfile(os.path.join(d, sub, name)):
            out[k] = f"{sub}/{name}"
    return out


def _clip(audio, d, sents, idx):
    """"clips/cNNN.mp4": the finding's moment at 720p, from CLIP_LEAD seconds before the owner starts talking
    to just after the first run of sentences ends (at most CLIP_MAX seconds). "" if ffmpeg cannot make it."""
    ff = shutil.which("ffmpeg")
    if not ff:
        return ""
    first, end = idx[0], idx[0]
    while end + 1 in idx:
        end += 1
    t0 = max(0.0, float(sents[first]["start"]) - CLIP_LEAD)
    t1 = min(float(sents[end].get("end") or sents[end]["start"]) + CLIP_TAIL, t0 + CLIP_MAX)
    name = f"c{first + 1:03d}.mp4"
    os.makedirs(os.path.join(d, "clips"), exist_ok=True)
    out = os.path.join(d, "clips", name)
    r = subprocess.run([ff, "-v", "error", "-y", "-ss", f"{t0:.2f}", "-i", audio, "-t", f"{max(1.0, t1 - t0):.2f}",
                        "-vf", "scale=-2:'min(720,ih)',fps=15", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", out],
                       capture_output=True, timeout=300, creationflags=NO_WINDOW | BELOW_NORMAL)
    return f"clips/{name}" if r.returncode == 0 and os.path.isfile(out) else ""


def clip_bytes(eng, pid, name):
    """A clip's file, for the page's player."""
    if not CLIP_NAME.match(str(name or "")):
        raise ValueError("no such clip")
    p = os.path.join(_dir(eng, pid), "clips", name)
    if not os.path.isfile(p):
        raise ValueError("no such clip")
    with open(p, "rb") as fh:
        return fh.read()


def stamp(sec):
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60:02d}:{sec % 60:02d}"


def group_prompt(sents, frames):
    lines = []
    for i, s in enumerate(sents[:PROMPT_SENTENCES]):
        text = " ".join(str(s["text"]).split()).replace('"', "'")
        lines.append(f"{i + 1}. [{stamp(s['start'])}] \"{text}\"" + (f" (frame: {frames[i]})" if i in frames else ""))
    return GROUP_PROMPT.format(frames_note=FRAMES_NOTE if frames else "", frames_rule=FRAMES_RULE if frames else "",
                               seen_rule=SEEN_FRAME if frames else SEEN_NONE, sentences="\n".join(lines))


def parse_groups(reply, n):
    """[{"sentences": [0-based indexes], "seen": str}] from the model's reply, in time order. A sentence counts
    once; numbers out of range are dropped."""
    data = providers.extract_json(reply or "") or {}
    used, out = set(), []
    for f in data.get("findings") or []:
        if not isinstance(f, dict):
            continue
        idx = []
        for k in f.get("sentences") or []:
            try:
                k = int(k) - 1
            except (TypeError, ValueError):
                continue
            if 0 <= k < min(n, PROMPT_SENTENCES) and k not in used:
                used.add(k)
                idx.append(k)
        if idx:
            out.append({"sentences": sorted(idx), "seen": " ".join(str(f.get("seen") or "").split())[:160],
                        "praise": str(f.get("kind") or "").strip().lower() == "praise",
                        "subject": " ".join(str(f.get("subject") or "").split())[:judgements.MAX_SUBJECT]})
    return sorted(out, key=lambda g: g["sentences"][0])


def merge_same(groups, sents):
    """One finding per subject in a playtest: a problem whose words share the subject of an earlier one (as
    repeats() counts it) joins that one, even if the model kept them apart."""
    kept = []
    for g in groups:
        words = " ".join(sents[i]["text"] for i in g["sentences"])
        same = next((k for k in kept if not g["praise"] and not k["praise"]
                     and repeats(words, [" ".join(sents[i]["text"] for i in k["sentences"])])), None)
        if same:
            same["sentences"] = sorted(same["sentences"] + g["sentences"])
            same["seen"] = same["seen"] or g["seen"]
        else:
            kept.append(dict(g))
    return kept


def quote(sents, idx):
    """The owner's sentences, verbatim; a later return to the subject is marked with its time."""
    out = []
    for n, i in enumerate(idx):
        text = sents[i]["text"].strip()
        out.append(f"(at {stamp(sents[i]['start'])}) {text}" if n and i - idx[n - 1] > 2 else text)
    return " ".join(out)


def _tokens(text):
    return {w for w in re.findall(r"[a-z][a-z']+", text.lower()) if len(w) > 2 and w not in STOP}


def _subject(text):
    """The owner's own words in a stored finding: the quote of a voice finding, the notes of a score finding."""
    q = re.search(r'"(.+)"', text)
    if q:
        return q.group(1)
    return text.split("): ", 1)[1] if "): " in text else text.split(": ", 1)[-1]


def earlier_owner_findings(eng, exclude=""):
    """The text of every owner finding raised so far (score notes and voice playtests), open or not."""
    st = json.loads(eng.store.kv_get(LANDING_KV) or "{}")
    return [_subject(f["text"]) for f in st.get("open") or []
            if f.get("source") in (OWNER_SOURCE, VOICE_SOURCE) and not (exclude and f["text"].startswith(exclude + ":"))]


def repeats(words, earlier):
    """How many earlier findings share the subject: at least two content words, and half of the shorter one's."""
    mine = _tokens(words)
    n = 0
    for e in earlier:
        theirs = _tokens(e)
        both = len(mine & theirs)
        if both >= 2 and both * 2 >= min(len(mine), len(theirs)):
            n += 1
    return n


def finding_line(f):
    more = f" possibly already reported ({f['repeats']}x)" if f["repeats"] else ""
    seen = f" Seen: {f['seen']}." if f["seen"] else ""
    return f"at {stamp(f['at'])} the owner said \"{f['words']}\"{seen}{more}"


def keep_praise(eng, pid, liked):
    """What the owner liked goes to their judgements (PRAISED, keep it as it is), not to the planner's findings.
    Making the report again replaces this playtest's rows rather than adding them twice."""
    context = f"voice playtest {pid}"
    rows = [{"verdict": "praised", "quote": f["words"][:judgements.MAX_QUOTE],
             "subject": f["subject"] or " ".join(f["words"].split()[:5])[:judgements.MAX_SUBJECT]} for f in liked]
    judgements.replace(eng.cfg.repo, VOICE_SOURCE, context, rows)


def render(pid, meta, sents, found, why, liked=()):
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(meta.get("started") or time.time()))
    lines = [f"# Voice playtest {pid}", "",
             f"Recorded {when}" + (", with the game's window" if meta.get("screen") else ", voice only") + ". "
             "The words are the owner's own, as the speech to text heard them; nothing here is a cause or a fix.", ""]
    if why:
        lines += [f"Note: {why}. The transcript is below; press Make report again to retry.", ""]
    lines += [f"## Findings ({len(found)})", ""]
    if not found:
        lines += ["None." if not why else "None grouped.", ""]
    for n, f in enumerate(found, 1):
        lines.append(f"{n}. **{stamp(f['at'])}** \"{f['words']}\"")
        if f["seen"]:
            lines.append(f"   - Seen: {f['seen']}")
        if f.get("clip"):
            lines.append(f"   - Clip: {f['clip']}")
        elif f["frame"]:
            lines.append(f"   - Frame: {f['frame']}")
        if f["repeats"]:
            lines.append(f"   - possibly already reported ({f['repeats']}x)")
        lines.append("")
    if liked:
        lines += [f"## What you liked ({len(liked)})", "", "Kept in your judgements as praised, not sent to the plan "
                  "as findings.", ""]
        lines += [f"- **{stamp(f['at'])}** \"{f['words']}\"" for f in liked] + [""]
    lines += ["## Transcript", ""]
    lines += [f"- {stamp(s['start'])} {' '.join(str(s['text']).split())}" for s in sents] or ["(no speech heard)"]
    return "\n".join(lines) + "\n"


def raise_findings(eng, check, found, cap=FINDING_CAP):
    """The findings for planning, at most cap (a line says how many more), each cut at 300 characters."""
    items = [(re.sub(r"\W+", " ", f["words"].lower()).strip()[:120], finding_line(f)) for f in found]
    return eng.raise_landing(check, items, source=VOICE_SOURCE, cap=cap)


# ---- the one model call
def model_for(cfg):
    """(provider name, provider, model, effort): the project's report model (the playtest type, else research)."""
    tts = cfg["task_types"]
    tt = next((t for t in ("playtest", "research") if t in tts), None)
    if tt:
        pname, model, tier = cfg.route(tt)
        effort = (tts[tt]["tiers"].get(tier) or {}).get("effort")
    else:
        o = cfg["orchestrator"]
        pname, model, effort = o["provider"], o["model"], o.get("effort")
    prov = cfg["providers"][pname]
    if providers.cli_missing(prov):
        raise RuntimeError(f"{pname} is not installed")
    return pname, prov, model, effort or None


def ask_model(eng, text, cwd):
    """One read-only session in the playtest folder; its reply text."""
    pname, prov, model, effort = model_for(eng.cfg)
    if eng.auth_blocked(pname):
        raise RuntimeError(f"{pname} needs a sign-in")
    sid = eng.store.insert("sessions", role="playtalk", provider=pname, model=model, status="starting", worktree=cwd,
                           started=time.time(), reason="voice playtest report",
                           effort=effort if providers.effort_args(prov) else None)
    brief = os.path.join(cwd, "group-brief.md")
    with open(brief, "w", encoding="utf-8") as fh:
        fh.write(text)
    tmp = os.path.join(cwd, "tmp")
    os.makedirs(tmp, exist_ok=True)
    eng._guard_session(sid, "adviser", cwd, CARD, more={"brief": brief, "web": False, "read_only": True, "read": [cwd]})
    log_path = os.path.join(eng.logs, f"playtalk-{sid}.log")
    eng.store.update("sessions", sid, log_path=log_path, status="running")
    cmd = providers.planner_command(prov, model, brief, effort=effort, max_turns=30, web=False, read_only=True)
    cmd = eng._lean(providers.inline_prompt(prov, cmd, text), prov, sid, providers.planner_tools(False, True),
                    skills_off=True)
    try:
        proc = eng._spawn(sid, cmd, cwd, log_path, text if prov.get("prompt_via") == "stdin" else None, None, prov,
                          extra_env={"TEMP": tmp, "TMP": tmp, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}, prompt=text)
        code = proc.wait()
        eng._sweep_leftovers(sid)
    finally:
        eng.procs.pop(sid, None)
        eng._guard_cleanup(sid, cwd)
        shutil.rmtree(tmp, ignore_errors=True)
    with open(log_path, encoding="utf-8", errors="replace") as fh:
        out = fh.read()
    if eng._guard_missed(sid, pname, out):
        raise RuntimeError(eng.auth_blocked(pname))
    eng._record_usage(sid, out)
    reply, _ = providers.parse_output(out.partition("\n\n")[2])
    ok = code == 0 and (reply or "").strip() and not providers.api_error(out)
    eng.store.update("sessions", sid, status="done" if ok else "failed", ended=time.time(), exit_code=code,
                     summary=(reply or "it gave no answer")[:2000])
    if not ok:
        raise RuntimeError((reply or "it gave no answer")[:200])
    return reply
