"""Picture jobs: one interface over the tools that make concept pictures. A request is stored (kv "pictures")
with its stage before anything is sent, so a restart between request and result loses nothing. Its status is
pending, drawing, done or failed; "note" says what it waits for. Every pending job goes into ComfyUI's own queue
at once, in the order asked; "drawing" means it is there.

Tools: "comfyui" (Z-Image draws, Qwen-Image-Edit edits, on a ComfyUI on this computer) and "upload" (no tool:
the request waits until the owner drops in a picture). The setting "pictures" chooses the default.

Pictures are kept in <repo>/.aos/look/pictures/. Standard library only."""
import base64
import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import stylerecord

KV = "pictures"
DEFAULT_URL = "http://127.0.0.1:8189"
MIN_FREE_RAM_GB = 24                    # VGAC's own floor
POLL_SECONDS = 0.5
TIMEOUT_SECONDS = 900
REDRAWS = 1                             # times a job ComfyUI lost is sent again
TEXT_MAX = 4000
EDIT_REFS_MAX = 3                       # Qwen-Image-Edit takes image1 to image3

_job = threading.Lock()                 # one project's pass over its jobs at a time
_threads = threading.Lock()
# ComfyUI is on this computer: an HTTP proxy from the environment must not come between.
_web = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# ------------------------------------------------------------------ the prompt rules
_COMPARISON = (
    re.compile(r"\b(?:size|height|length|width|shape) of (?:a|an|the|his|her|their|my)\b", re.I),
    re.compile(r"\bas (?:big|large|small|tall|short|long|wide|high|thick) as (?:a|an|the|his|her|their|my)\b", re.I),
    re.compile(r"\b(?!(?:life|full|mid|medium|real|over|good|over-)-)[a-z]+-sized?\b", re.I),
    re.compile(r"\b(?:big|large|small|tall) enough (?:to|for)\b", re.I),
)
_SEVERAL = re.compile(r"\band\b|\bplus\b|[&,+/]|^(?:a )?(?:two|three|four|five|several|some|pair of|group of)\b", re.I)


def check(subject, prompt):
    """What the prompt rules find wrong with a request, as sentences. It flags; it does not refuse."""
    flags = []
    for rx in _COMPARISON:
        m = rx.search(prompt or "")
        if m:
            flags.append(f"comparison noun (\"{m.group(0)}\"): give the size in words or metres")
    if _SEVERAL.search((subject or "").strip()):
        flags.append("more than one subject: ask for one subject per picture")
    return flags


def full_prompt(prompt, prefix=""):
    """The text sent to the model: the style record's prefix, then the request's words. The avoid list stays out:
    at cfg 1 a model tends to draw what a prompt names, whatever it says about it."""
    return " ".join(x for x in (str(prefix or "").strip(), prompt.strip()) if x)


def _style(eng, prefix, avoid):
    """(prefix, avoid, warning). A request without a prefix takes both from the project's style record; a record
    with problems is skipped and the warning says why."""
    avoid = [avoid] if isinstance(avoid, str) else list(avoid or ())
    avoid = ", ".join(str(a).strip() for a in avoid if str(a).strip())
    path = os.path.join(eng.repo, *stylerecord.RECORD.split("/"))
    if str(prefix or "").strip() or not os.path.isfile(path):
        return prefix, avoid, ""
    try:
        record = stylerecord.load(path)
        bad = stylerecord.check(record, final=False)[0]
        if not bad:
            said = stylerecord.picture_prompt(record)
            return said["prefix"], avoid or said["avoid"], ""
        why = " ".join(bad)
    except stylerecord.StyleError as e:
        why = str(e)
    except (KeyError, TypeError) as e:          # a draft that does not have the words yet
        why = f"it has no {e} yet" if isinstance(e, KeyError) else str(e)
    return prefix, avoid, f"style record not used: {why}"[:500]


# ------------------------------------------------------------------ the stored rows
def rows(eng, stage=None):
    got = json.loads(eng.store.kv_get(KV) or "[]")
    return [r for r in got if stage is None or r["stage"] == stage]


def get(eng, rid):
    return next((r for r in rows(eng) if r["id"] == rid), None)


def _append(eng, row):
    with eng.store.lock:
        got = rows(eng)
        row["id"] = max((r["id"] for r in got), default=0) + 1
        got.append(row)
        eng.store.kv_set(KV, json.dumps(got))
    return row


def _set(eng, rid, **changes):
    with eng.store.lock:
        got = rows(eng)
        row = next(r for r in got if r["id"] == rid)
        row.update(changes)
        eng.store.kv_set(KV, json.dumps(got))
    return row


def _folder(eng):
    return os.path.join(eng.cfg.dir, "look", "pictures")


def _save(eng, rid, data, ext):
    name = f"{rid}{ext}"
    os.makedirs(_folder(eng), exist_ok=True)
    path = os.path.join(_folder(eng), name)
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return name


def _kind(data):
    """(extension, mime) of a picture's bytes, or None."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp", "image/webp"
    return None


def image(eng, rid):
    """(bytes, mime) of a finished picture, or None."""
    row = get(eng, rid)
    if not row or not row.get("file"):
        return None
    try:
        with open(os.path.join(_folder(eng), row["file"]), "rb") as f:
            data = f.read()
    except OSError:
        return None
    kind = _kind(data)
    return (data, kind[1]) if kind else None


def _ref_path(eng, ref):
    """A reference picture: "picture:<id>" (one on the board), or a picture file inside the repository."""
    ref = str(ref or "")
    m = re.fullmatch(r"picture:(\d+)", ref)
    if m:
        row = get(eng, int(m[1]))
        if not row or not row.get("file"):
            raise ValueError(f"{ref} is not a finished picture")
        return os.path.join(_folder(eng), row["file"])
    root = os.path.realpath(eng.repo)
    path = os.path.realpath(os.path.join(root, ref))
    if not os.path.normcase(path).startswith(os.path.normcase(root) + os.sep) or not os.path.isfile(path):
        raise ValueError(f"reference picture not found in the repository: {ref}")
    with open(path, "rb") as f:
        if not _kind(f.read(12)):
            raise ValueError(f"not a PNG, JPEG or WEBP picture: {ref}")
    return path


def _setting(eng):
    own = eng.cfg.data.get("pictures")
    own = own if isinstance(own, dict) else {}
    return str(own.get("tool") or "comfyui"), str(own.get("url") or DEFAULT_URL).rstrip("/")


def _size(value):
    if value in (None, ""):
        return [1024, 1024]
    if isinstance(value, str):
        value = value.lower().split("x")
    try:
        w, h = (int(v) for v in value)
    except (TypeError, ValueError):
        raise ValueError("size must be [width, height] or \"WIDTHxHEIGHT\"") from None
    if any(v < 256 or v > 2048 or v % 16 for v in (w, h)):
        raise ValueError("width and height must be 256 to 2048, in steps of 16")
    return [w, h]


def add(eng, stage, request, prefix="", avoid=()):
    """Store a picture request for a stage and start on it. request: {subject, prompt, refs, seed, size, tool, op};
    op is "draw" (default) or "edit" (changes the pictures in refs). prefix and avoid come from the style record,
    read from the project when no prefix is given. avoid is kept for the critic. Returns the row."""
    eng._need_trust()
    if not isinstance(request, dict):
        raise ValueError("a picture request is a JSON object")
    stage = str(stage or "").strip()
    subject = str(request.get("subject") or "").strip()
    prompt = str(request.get("prompt") or "").strip()
    if not stage or not subject or not prompt:
        raise ValueError("a picture request needs a stage, a subject and a prompt")
    if len(prompt) > TEXT_MAX:
        raise ValueError(f"the prompt is over {TEXT_MAX} characters")
    op = request.get("op") or "draw"
    if op not in ("draw", "edit"):
        raise ValueError("op must be draw or edit")
    tool = request.get("tool") or _setting(eng)[0]
    if tool not in PROVIDERS:
        raise ValueError(f"unknown picture tool {tool!r}; use {' or '.join(PROVIDERS)}")
    refs = request.get("refs") or []
    if not isinstance(refs, list):
        raise ValueError("refs must be a list")
    if tool == "comfyui":
        if op == "draw" and refs:
            raise ValueError("a draw works from words only; use op edit to change a picture")
        if op == "edit" and not 1 <= len(refs) <= EDIT_REFS_MAX:
            raise ValueError(f"an edit needs 1 to {EDIT_REFS_MAX} pictures in refs")
    for ref in refs:
        _ref_path(eng, ref)
    seed = request.get("seed")
    try:
        seed = random.randrange(1, 2 ** 31) if seed in (None, "") else int(seed)
    except (TypeError, ValueError):
        raise ValueError("seed must be a number") from None
    prefix, avoid, warning = _style(eng, prefix, avoid)
    row = _append(eng, {"stage": stage, "subject": subject[:200], "asked": prompt,
                        "prompt": full_prompt(prompt, prefix), "avoid": avoid, "refs": [str(r) for r in refs],
                        "seed": seed, "size": _size(request.get("size")), "tool": tool, "op": op,
                        "status": "pending", "flags": check(subject, prompt) + ([warning] if warning else []), "note": "", "error": "", "file": "",
                        "made_by": None, "pid": "", "url": "", "redraws": 0, "created": time.time()})
    tick(eng)
    return row


def upload(eng, stage, subject, data, rid=None):
    """A picture made elsewhere, put on the board like a drawn one. With rid it answers that waiting request."""
    eng._need_trust()
    kind = _kind(data or b"")
    if not kind:
        raise ValueError("upload a PNG, JPEG or WEBP picture")
    if rid:
        row = get(eng, int(rid))
        if not row or row["status"] not in ("pending", "failed"):
            raise ValueError("that request is not waiting for a picture")
    else:
        stage, subject = str(stage or "").strip(), str(subject or "").strip()
        if not stage or not subject:
            raise ValueError("an uploaded picture needs a stage and a subject")
        row = _append(eng, {"stage": stage, "subject": subject[:200], "asked": "", "prompt": "", "avoid": "", "refs": [],
                            "seed": None, "size": None, "op": "draw", "flags": [], "pid": "", "url": "",
                            "redraws": 0, "created": time.time(), "tool": "upload", "status": "pending",
                            "file": "", "made_by": None})
    name = _save(eng, row["id"], data, kind[0])
    return _set(eng, row["id"], tool="upload", status="done", file=name, note="", error="",
                made_by={"tool": "upload"}, done=time.time())


def retry(eng, rid):
    """Try a failed request again, or draw the same request once more after a failure."""
    eng._need_trust()
    row = get(eng, int(rid or 0))
    if not row or row["status"] != "failed":
        raise ValueError("only a failed picture can be tried again")
    row = _set(eng, row["id"], status="pending", error="", note="", pid="", redraws=0)
    tick(eng)
    return row


# ------------------------------------------------------------------ ComfyUI, setup A
DRAW_MODELS = {"diffusion_models": ["Z-Image\\z_image_turbo_int8_convrot.safetensors"],
               "text_encoders": ["qwen_3_4b.safetensors"], "vae": ["ae.safetensors"]}
EDIT_MODELS = {"diffusion_models": ["Qwen\\qwen_image_edit_2511_fp8mixed.safetensors"],
               "text_encoders": ["Qwen\\qwen_2.5_vl_7b_fp8_scaled.safetensors"],
               "vae": ["Qwen\\qwen_image_vae.safetensors"],
               "loras": ["Qwen\\Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors"]}


def _node(cls, **inputs):
    return {"class_type": cls, "inputs": inputs}


def graph(op, prompt, seed, size, refs=()):
    """The ComfyUI prompt graph. refs are names ComfyUI's LoadImage knows (edit only)."""
    m = DRAW_MODELS if op == "draw" else EDIT_MODELS
    w, h = size
    g = {"unet": _node("UNETLoader", unet_name=m["diffusion_models"][0], weight_dtype="default"),
         "clip": _node("CLIPLoader", clip_name=m["text_encoders"][0],
                       type="lumina2" if op == "draw" else "qwen_image", device="default"),
         "vae": _node("VAELoader", vae_name=m["vae"][0]),
         "lat": _node("EmptySD3LatentImage", width=w, height=h, batch_size=1)}
    sample = dict(latent_image=["lat", 0], seed=seed, cfg=1.0, scheduler="simple", denoise=1.0)
    if op == "draw":
        g["shift"] = _node("ModelSamplingAuraFlow", model=["unet", 0], shift=3.0)
        g["pos"] = _node("CLIPTextEncode", clip=["clip", 0], text=prompt)
        g["neg"] = _node("CLIPTextEncode", clip=["clip", 0], text="")
        g["out"] = _node("KSampler", model=["shift", 0], positive=["pos", 0], negative=["neg", 0], steps=8,
                         sampler_name="res_multistep", **sample)
    else:
        images = {}
        for i, ref in enumerate(refs, 1):
            g[f"img{i}"] = _node("LoadImage", image=ref)
            g[f"ref{i}"] = _node("ImageScaleToTotalPixels", image=[f"img{i}", 0], upscale_method="lanczos",
                                 megapixels=1.0, resolution_steps=16)
            images[f"image{i}"] = [f"ref{i}", 0]
        g["lora"] = _node("LoraLoaderModelOnly", model=["unet", 0], lora_name=m["loras"][0], strength_model=1.0)
        g["shift"] = _node("ModelSamplingAuraFlow", model=["lora", 0], shift=3.1)
        g["norm"] = _node("CFGNorm", model=["shift", 0], strength=1.0)
        for key, text in (("pos", prompt), ("neg", "")):
            g[key + "0"] = _node("TextEncodeQwenImageEditPlus", clip=["clip", 0], prompt=text, vae=["vae", 0],
                                 **images)
            g[key] = _node("FluxKontextMultiReferenceLatentMethod", conditioning=[key + "0", 0],
                           reference_latents_method="index_timestep_zero")
        g["out"] = _node("KSampler", model=["norm", 0], positive=["pos", 0], negative=["neg", 0], steps=4,
                         sampler_name="euler", **sample)
    g["dec"] = _node("VAEDecode", samples=["out", 0], vae=["vae", 0])
    g["save"] = _node("PreviewImage", images=["dec", 0])    # ComfyUI's temp folder, never VGAC's output
    return g


def _http(url, body=None, ctype="application/json", timeout=20):
    req = urllib.request.Request(url, data=body, headers={"Content-Type": ctype} if body is not None else {})
    with _web.open(req, timeout=timeout) as r:
        return r.read()


def _json(url, **kw):
    return json.loads(_http(url, **kw))


def _low_memory(eng):
    """A reason not to send a job now, or "". The only wait: other work on the card is not one, since ComfyUI has
    its own queue. VGAC not answering is no reason either."""
    try:
        h = eng._vgac_call("GET", "/api/health") or {}
    except (OSError, ValueError):
        return ""
    free = (h.get("host") or {}).get("ram_free_gb")
    if free is not None and free < MIN_FREE_RAM_GB:
        return f"only {free} GB of memory is free"
    return ""


def _missing(url, models):
    out = []
    for folder, names in models.items():
        have = set(_json(f"{url}/models/{folder}"))
        out += [f"{folder}/{n}" for n in names if n not in have]
    return out


def _send_ref(url, path):
    """Put a reference picture in ComfyUI's temp folder and return the name LoadImage takes."""
    with open(path, "rb") as f:
        data = f.read()
    ext, mime = _kind(data)
    mark, name = uuid.uuid4().hex, "aos_" + uuid.uuid4().hex[:12] + ext
    body = (f'--{mark}\r\nContent-Disposition: form-data; name="type"\r\n\r\ntemp\r\n'
            f'--{mark}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
            f'Content-Type: {mime}\r\n\r\n').encode() + data + f"\r\n--{mark}--\r\n".encode()
    got = json.loads(_http(url + "/upload/image", body, f"multipart/form-data; boundary={mark}"))
    return got["name"] + " [temp]"


def _fail(eng, rid, why):
    _set(eng, rid, status="failed", error=why[:2000], note="")
    eng.log("pictures", f"picture {rid} failed: {why[:300]}")


def _lost(eng, row):
    if row["redraws"] >= REDRAWS:
        _fail(eng, row["id"], "ComfyUI lost the job twice (restarted or cleared); press Try again")
    else:
        _set(eng, row["id"], status="pending", pid="", redraws=row["redraws"] + 1)


def _stopping(eng):
    return eng.stopped or eng._draining


class ComfyUI:
    def step(self, eng, row):
        """Move one request on: send a pending one, look once at a sent one. False: it has to wait."""
        url = row["url"] if row["status"] == "drawing" else _setting(eng)[1]
        if urllib.parse.urlparse(url).hostname not in ("127.0.0.1", "localhost", "::1"):
            _fail(eng, row["id"], f"the picture tool's address must be on this computer, not {url}")
            return True
        try:
            if row["status"] == "drawing":
                return self.collect(eng, row)
            why = _low_memory(eng)
            if why:
                _set(eng, row["id"], note=why)
                return False
            return self.send(eng, row, url)
        except urllib.error.HTTPError as e:
            _fail(eng, row["id"], f"ComfyUI refused the job: {e.code} {e.read().decode(errors='replace')[:1500]}")
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            _set(eng, row["id"], note=f"ComfyUI is not answering at {url}")
            return False
        except Exception as e:                  # one bad request must not hold up the next
            _fail(eng, row["id"], f"{type(e).__name__}: {e}")
        return True

    def send(self, eng, row, url):
        models = DRAW_MODELS if row["op"] == "draw" else EDIT_MODELS
        gone = _missing(url, models)
        if gone:
            _fail(eng, row["id"], f"ComfyUI at {url} is missing these model files: " + "; ".join(gone))
            return True
        refs = [_send_ref(url, _ref_path(eng, r)) for r in row["refs"]]
        body = json.dumps({"prompt": graph(row["op"], row["prompt"], row["seed"], row["size"], refs)}).encode()
        # Written down before it is sent: a restart from here on finds the job or sends it once more.
        row = _set(eng, row["id"], status="drawing", url=url, pid="", note="", started=time.time(),
                   made_by={"tool": "comfyui", "models": models})
        try:
            pid = json.loads(_http(url + "/prompt", body))["prompt_id"]
        except urllib.error.HTTPError:
            raise
        except OSError:                         # it may or may not have arrived
            _lost(eng, row)
            return False
        _set(eng, row["id"], pid=pid)
        return True

    def collect(self, eng, row):
        url, pid = row["url"], row["pid"]
        if not pid:
            _lost(eng, row)
            return True
        # The queue first, then the history: a job moves from one to the other.
        q = _json(url + "/queue")
        running, pending = q.get("queue_running", []), q.get("queue_pending", [])
        queued = any(j[1] == pid for j in running + pending)
        done = _json(f"{url}/history/{pid}").get(pid)
        if done:
            return self.finish(eng, row, done)
        if not queued:
            _lost(eng, row)
            return True
        mine = next((j for j in pending if j[1] == pid), None)
        note = ""
        if mine:
            ahead = len(running) + sum(j[0] < mine[0] for j in pending)
            note = f"Queued on the picture tool: {ahead} job{'' if ahead == 1 else 's'} ahead"
        # The time limit counts from when ComfyUI starts the job, not from when it was queued.
        if note != row["note"] or mine and time.time() - row["started"] > 30:
            row = _set(eng, row["id"], note=note, **({"started": time.time()} if mine else {}))
        if time.time() - row["started"] > TIMEOUT_SECONDS:
            _fail(eng, row["id"], "no result after 15 minutes; the job was left in ComfyUI")
            return True
        return False

    def finish(self, eng, row, done):
        status = done.get("status") or {}
        if status.get("status_str") != "success":
            _fail(eng, row["id"], "ComfyUI could not draw it: " + json.dumps(status.get("messages") or status)[-1500:])
            return True
        img = done["outputs"]["save"]["images"][0]
        data = _http(row["url"] + "/view?" + urllib.parse.urlencode(
            {k: img[k] for k in ("filename", "subfolder", "type")}), timeout=60)
        kind = _kind(data)
        if not kind:
            _fail(eng, row["id"], "ComfyUI's result is not a picture")
            return True
        _set(eng, row["id"], status="done", file=_save(eng, row["id"], data, kind[0]), note="", done=time.time())
        return True


class Upload:
    """No tool: the request waits for upload()."""
    def step(self, eng, row):
        return False


PROVIDERS = {"comfyui": ComfyUI(), "upload": Upload()}


# ------------------------------------------------------------------ the worker
def _open(eng):
    """The jobs a tool has still to finish, oldest first."""
    return [r for r in rows(eng) if r["tool"] == "comfyui" and r["status"] in ("pending", "drawing")]


def _pass(eng):
    """Send every pending job, in order, then look once at each sent one. True: go round again soon."""
    for row in _open(eng):
        if _stopping(eng):
            return False
        if row["status"] == "pending" and not PROVIDERS[row["tool"]].step(eng, row):
            break                               # it has to wait, and so do the ones behind it
    for row in _open(eng):
        if _stopping(eng):
            return False
        if row["status"] == "drawing":
            PROVIDERS[row["tool"]].step(eng, row)
    return any(r["status"] == "drawing" for r in _open(eng))


def _work(eng):
    try:
        while not _stopping(eng):
            if not _job.acquire(blocking=False):      # another project's pass: the next tick tries
                return
            try:
                again = _pass(eng)
            finally:
                _job.release()
            if not again:
                return
            time.sleep(POLL_SECONDS)
    except Exception as e:                      # the next tick tries again
        eng.log("error", f"picture jobs: {type(e).__name__}: {e}")


def tick(eng):
    """Start the worker when there is work and none runs. Called when a request is added and from the scheduler,
    which is how a job goes on after a restart or a wait."""
    if not eng.cfg.trusted or _stopping(eng) or not _open(eng):
        return
    with _threads:
        t = eng.__dict__.get("_pictures_thread")
        if t and t.is_alive():
            return
        t = eng._pictures_thread = threading.Thread(target=_work, args=(eng,), daemon=True, name="pictures")
        t.start()


# ------------------------------------------------------------------ for the routes
def view(eng, stage=None):
    keep = ("id", "stage", "subject", "asked", "prompt", "avoid", "refs", "seed", "size", "tool", "op", "status", "flags",
            "note", "error", "made_by", "created", "done")
    return {"pictures": [{k: r.get(k) for k in keep} for r in rows(eng, stage or None)]}


def data_url(eng, rid):
    got = image(eng, int(rid or 0))
    if not got:
        raise ValueError("that picture is not here")
    return {"data": f"data:{got[1]};base64," + base64.b64encode(got[0]).decode()}
