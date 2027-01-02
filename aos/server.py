"""Local HTTP API and dashboard. Binds to 127.0.0.1, and to a Meshnet address for one paired phone when the
owner turns that on (aos/phonedash.py).

Repo-specific calls take the repository path in the `repo` query parameter.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import socketserver
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import canmeet, judgements, playtalk, rounds
from . import drift
from . import optdata
from . import modelreview, wizardapi
from .lookstage import ART_STYLES
from . import wsreports
from .app import browse_file, browse_folder
try:
    from .app import CONTROL_DIR
except ImportError:
    CONTROL_DIR = None

STATIC = os.path.join(os.path.dirname(__file__), "static")
# The only files served under /static/: a fixed set, never a path taken from the request.
_JS, _CSS = "text/javascript; charset=utf-8", "text/css; charset=utf-8"
STATIC_FILES = {"wizard.js": _JS, "wizard.css": _CSS, "modelreview.js": _JS, "modelreview.css": _CSS, "modelstage.js": _JS,
                "lookboard.js": _JS, "lookboard.css": _CSS}
STATIC_FILES.update({f"stylepics/{s['id']}.webp": "image/webp" for s in ART_STYLES})     # the art style examples
# three.js for the 3D review tab: GLTFLoader, OrbitControls and what they import (THIRD-PARTY-NOTICES.md).
STATIC_FILES.update({f"vendor/three/{n}": _JS for n in (
    "build/three.module.js", "build/three.core.js", "examples/jsm/controls/OrbitControls.js",
    "examples/jsm/loaders/GLTFLoader.js", "examples/jsm/utils/BufferGeometryUtils.js",
    "examples/jsm/utils/SkeletonUtils.js")})


def load_token(control_dir):
    """The secret every API call must carry. Dev mode (control_dir set) keeps one token in a file, so
    a restarted server does not invalidate the page still open in the browser. Otherwise it is fresh
    each launch."""
    if not control_dir:
        return secrets.token_urlsafe(32)
    os.makedirs(control_dir, exist_ok=True)
    path = os.path.join(control_dir, "token")
    try:
        with open(path, encoding="utf-8") as f:
            tok = f.read().strip()
        if tok:
            return tok
    except FileNotFoundError:
        pass
    # Write the new token under a temporary name, then link it into place: the link fails if another
    # process created the file first, and then that file's token is the one to use.
    tok = secrets.token_urlsafe(32)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(tok)
    try:
        os.link(tmp, path)
    except FileExistsError:
        with open(path, encoding="utf-8") as f:
            tok = f.read().strip()
    finally:
        os.remove(tmp)
    return tok


# A secret written into the page the server hands out. Every API call must carry it, so a web page
# from another site or local server cannot drive AOS (it cannot read the page).
TOKEN = load_token(CONTROL_DIR)
# Identifies this server process. A page that sees a new one after a dev restart reloads itself.
BOOT_ID = secrets.token_hex(8)

# Parts of /api/state that change from one poll to the next (live readings, flags and timers). They
# go out on every poll. Everything else changes only when work, settings or history change, so it
# goes out only when its hash differs from the one the page already holds. Per-session live usage
# is volatile too; it is lifted out of the session rows into "usage". "needs_you" is short and some
# of its entries are stamped with the current time on every call, so it always goes as well.
VOLATILE = ("hardware", "reserved", "other_repo_sessions", "tool_runs", "planning", "batch_running",
            "paused", "live_sessions", "orch_talking", "orch_partial", "optimizing", "batch_hold", "needs_you",
            "boot_id", "dev", "machines_room")


def dev_status(app):
    """The dev supervisor's status for the page (None when AOS runs unsupervised)."""
    fn = getattr(app, "dev_status", None)
    return fn() if fn else None


def jira_status(app, eng=None):
    """Jira's settings for the page. The token itself is never sent: only whether one is set, and where.
    With a repo's engine: the project's source, and for the MCP source whether the named server is defined
    (a yes or no; the server's definition is never sent)."""
    from .trackers.jira import normalize_app, normalize_project
    j = normalize_app(app.settings.get("jira"))
    out = {"use": j["use"], "base_url": j["base_url"], "email": j["email"], "token_set": bool(j["token"]),
           "token_from_env": not j["token"] and bool(os.environ.get("AOS_JIRA_TOKEN", "").strip()),
           "source": "api", "mcp_server": "", "mcp_defined": False}
    cfg = getattr(getattr(eng, "cfg", None), "data", None)
    if isinstance(cfg, dict):
        p = normalize_project(cfg.get("jira"))
        out["source"], out["mcp_server"] = p["source"], p["mcp_server"]
        if p["source"] == "mcp" and j["use"]:
            from .engine import mcp_definitions
            out["mcp_defined"] = p["mcp_server"] in mcp_definitions([p["mcp_server"]], getattr(eng, "repo", "") or "")
    return out


def jira_test(app, eng=None):
    """Settings' Test button. Nothing is tried with Use Jira off. The project's source picks the check:
    the MCP route runs its one short read-only session, anything else asks the API."""
    from .trackers.jira import JiraTracker, normalize_app, normalize_project
    if not normalize_app(app.settings.get("jira"))["use"]:
        return {"ok": False, "reason": "Use Jira is off"}
    cfg = getattr(getattr(eng, "cfg", None), "data", None)
    if isinstance(cfg, dict) and normalize_project(cfg.get("jira"))["source"] == "mcp":
        from .trackers.jira_mcp import JiraMcpTracker
        ctx = {"repo": eng.repo, "provider": eng.cfg["providers"].get("claude") or {}, "aos_dir": eng.cfg.dir}
        return JiraMcpTracker(app.settings, cfg, ctx).check()
    return JiraTracker(app.settings, None).check()


JIRA_PROJECT_FIELDS = ("source", "mcp_server", "mcp_model", "mcp_timeout_s")


def _save_jira_project(eng, fields, base_rev):
    """Write the connection fields of the repo config's jira section (JIRA_PROJECT_FIELDS); the rest of the
    config is kept. base_rev works as for /api/config: a page loaded before another save is refused.
    Returns the new config revision."""
    import copy
    cfg = getattr(eng, "cfg", None)
    if cfg is None:
        raise ValueError("open a repository to save its Jira source")
    if not isinstance(fields, dict):
        raise ValueError("project must be an object")
    data = copy.deepcopy(cfg.data)
    data["jira"] = dict(data.get("jira") or {}, **{k: fields[k] for k in JIRA_PROJECT_FIELDS if k in fields})
    cfg.update(data, base_rev=base_rev)
    return cfg.rev


def save_jira(app, b, eng=None):
    """Save the Use Jira switch, and the site, email and token (an empty token keeps the saved one;
    clear_token removes it). Choice: the https check applies only to a site that is given, and a token cannot
    be saved without one; so the switch, Remove token and a body of just {use} never need a site.
    With "project", the repo's Jira source, server name, model and timeout are saved too, before the app
    settings, so a stale page (_base_rev) changes nothing."""
    from urllib.parse import urlsplit
    from .trackers.jira import normalize_app
    cur = normalize_app(app.settings.get("jira"))
    use = b["use"] if isinstance(b.get("use"), bool) else cur["use"]
    if "base_url" not in b and "email" not in b and not b.get("clear_token") and not b.get("token"):
        rev = _save_jira_project(eng, b["project"], b.get("_base_rev")) if "project" in b else None
        app.settings["jira"] = {"base_url": cur["base_url"], "email": cur["email"], "token": cur["token"], "use": use}
        app._save()
        st = jira_status(app, eng)
        if rev:
            st["config_rev"] = rev
        return st
    new = normalize_app({"base_url": b.get("base_url"), "email": b.get("email")})
    u = urlsplit(new["base_url"])
    given = isinstance(b.get("token"), str) and b["token"].strip()
    if (new["base_url"] or given) and (u.scheme != "https" or not u.hostname):
        raise ValueError("the site must start with https:// and name a host, such as https://example.atlassian.net")
    token, note = cur["token"], ""
    old_host = (urlsplit(cur["base_url"]).hostname or "").lower()
    if b.get("clear_token"):
        token = ""
    elif isinstance(b.get("token"), str) and b["token"].strip():
        token = b["token"].strip()
    elif old_host and old_host != u.hostname.lower() and token:
        # The saved token goes only to the site it was made for: a changed host (a typo, say) gets none.
        token = ""
        note = "Token removed because the site changed; paste it again."
    rev = _save_jira_project(eng, b["project"], b.get("_base_rev")) if "project" in b else None
    app.settings["jira"] = {"base_url": new["base_url"], "email": new["email"], "token": token, "use": use}
    app._save()
    st = jira_status(app, eng)
    if note:
        st["note"] = note
    if rev:
        st["config_rev"] = rev
    return st


def state_reply(st, since=""):
    """The full state with its hash, or, when nothing but the volatile part changed since the hash
    the page sent, only the volatile part with `same: true`."""
    usage = {s["id"]: s.get("usage") for s in st.get("sessions", []) if s.get("usage") is not None}
    stable = {k: v for k, v in st.items() if k not in VOLATILE}
    stable["sessions"] = [{k: v for k, v in s.items() if k != "usage"} for s in st.get("sessions", [])]
    h = hashlib.blake2b(json.dumps(stable, sort_keys=True, default=str).encode(), digest_size=16).hexdigest()
    if since and since == h:
        return dict({k: st[k] for k in VOLATILE if k in st}, usage=usage, hash=h, same=True)
    return dict(st, hash=h)


def log_stamp(p):
    """Size and modification time: when both match what the page last saw, the log has not changed."""
    s = os.stat(p)
    return f"{s.st_size}-{s.st_mtime_ns}"


PHONE_READ_S = 30             # a phone request that stalls longer than this is dropped
PHONE_REPLY_S = 600           # sending may take longer: a slow link, or a voice reply the phone has paused
PHONE_BODY_S = 600            # for a whole request body, however slowly it comes: 10 minutes, as PHONE_REPLY_S
PHONE_BODY_MAX = 1_000_000_000  # 1 GB, held in memory while it is read
PHONE_CONNS = 64              # open connections; more are closed with no reply
PAIR_BODY_MAX = 1000
# Refused from the phone: these open a window on the PC. So is every /api/phone change but unpair.
PC_ONLY = ("/api/browse", "/api/browse_file", "/api/providers/signin", "/api/requirements/open_vgac",
           "/api/review3d/publish",         # it reads a file by path
           # Voice playtests record on the PC (the phone page is plain http, so it has no microphone).
           "/api/playtests/start", "/api/playtests/piece", "/api/playtests/stop", "/api/playtests/report",
           "/api/playtests/install")


class Answered(Exception):
    """The reply has gone out already; nothing else may happen for this request."""


def make_handler(app, port, phone=None, address=""):
    """With phone (aos/phonedash.py), the handler for the phone listener on address: every request needs the
    paired phone's cookie before anything else is served."""
    allowed_hosts = {f"{address}:{port}"} if phone else {f"127.0.0.1:{port}", f"localhost:{port}"}
    allowed_origins = {f"http://{h}" for h in allowed_hosts}

    class Handler(BaseHTTPRequestHandler):
        timeout = PHONE_READ_S if phone else None

        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json", headers=None):
            data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
            try:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                # No other page may frame the dashboard (one-click buttons such as Approve all or Allow).
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
                self.end_headers()
                self.wfile.write(data)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError, TimeoutError):
                # The page gave up on this request (it cancels read-aloud when speech is stopped or
                # replaced, and a closed tab drops its polls). Nobody is left to answer.
                self.close_connection = True

        def _body(self):
            if phone:
                n = self._length()
                if n > PHONE_BODY_MAX:
                    raise ValueError("the request is too large")
                data = self._read(n)
                # The body may have come long after the headers were let in: the phone may be unpaired by now.
                if not self._paired():
                    self._send(401, {"error": "not paired", "pair": True})
                    raise Answered
                self.connection.settimeout(PHONE_REPLY_S)
                return json.loads(data or b"{}")
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        # ---- the phone listener only
        def _length(self):
            got = set(self.headers.get_all("Content-Length") or ["0"])
            n = got.pop().strip()
            if got or not re.fullmatch(r"[0-9]{1,15}", n):
                raise ValueError("bad Content-Length")
            return int(n)

        def _read(self, n):
            """Exactly n bytes of the body, all within PHONE_BODY_S."""
            end, parts = time.monotonic() + PHONE_BODY_S, []
            while n:
                left = end - time.monotonic()
                try:
                    if left <= 0:
                        raise TimeoutError
                    self.connection.settimeout(min(left, self.timeout))
                    part = self.rfile.read1(min(n, 65536))
                except OSError:             # too slow, or gone
                    part = b""
                if not part:
                    self.close_connection = True
                    self._send(400, {"error": "the request is not complete"})
                    raise Answered
                parts.append(part)
                n -= len(part)
            return b"".join(parts)

        def _paired(self):
            return phone.allowed(self.client_address[0], self._phone_cookie())

        def _refuse(self, code, body):
            """Answer without reading the request's body. What the phone still sends is thrown away for a
            moment first: closing on unread data would reset the connection and lose the answer."""
            self._send(code, body)
            self.close_connection = True
            if self.command == "GET":
                return
            try:
                self.connection.shutdown(socket.SHUT_WR)
                self.connection.settimeout(1)
                end = time.monotonic() + 2
                while time.monotonic() < end and self.rfile.read1(65536):
                    pass
            except OSError:
                pass

        def _phone_cookie(self):
            for part in "; ".join(self.headers.get_all("Cookie") or []).split(";"):
                name, _, value = part.strip().partition("=")
                if name == "aos_phone":
                    return value
            return ""

        def _phone_answered(self, path):
            """True when the request ends here: wrong Host or Origin, not paired, or only for the PC."""
            why = self._refused(api=False)
            if why:
                self._refuse(403, {"error": why})
            elif not self._paired():
                if self.command == "GET" and path in ("/", "/index.html"):
                    with open(os.path.join(STATIC, "pair.html"), "rb") as f:
                        self._send(200, f.read(), "text/html; charset=utf-8")
                elif self.command == "POST" and path == "/pair":
                    self._pair()
                else:
                    self._refuse(401, {"error": "not paired", "pair": True})
            elif self.command == "POST" and (path in PC_ONLY or path == "/api/phone" or (
                    path.startswith("/api/phone/") and path != "/api/phone/unpair")):
                self._refuse(403, {"error": "Do this on the PC."})
            else:
                try:
                    self._length()
                except ValueError as e:
                    self._refuse(400, {"error": str(e)})
                    return True
                if self.command == "GET":
                    self.connection.settimeout(PHONE_REPLY_S)
                return False
            return True

        def _pair(self):
            try:
                n = self._length()
            except ValueError as e:
                return self._refuse(400, {"error": str(e)})
            if self.headers.get("Origin") not in allowed_origins:
                return self._refuse(403, {"error": "bad origin"})
            if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
                return self._refuse(403, {"error": "send the code as JSON"})
            if n > PAIR_BODY_MAX:
                return self._refuse(403, {"error": "the request is too large"})
            try:
                b = json.loads(self._read(n))
                secret = phone.try_pair(self.client_address[0], b.get("code") if isinstance(b, dict) else None)
            except (json.JSONDecodeError, UnicodeDecodeError):
                return self._send(403, {"error": "send the code as JSON"})
            except ValueError as e:
                return self._send(403, {"error": str(e)})
            except Answered:
                return
            self._send(200, {"ok": True}, headers={
                "Set-Cookie": f"aos_phone={secret}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000"})

        def _other_method(self):
            if not self._phone_answered(self._parse()[0]):
                self._refuse(404, {"error": "not found"})

        def _phone_status(self, dash):
            st = dash.status()
            if phone:
                st.pop("code")
                st["phone"] = True
            return st

        def _parse(self):
            u = urlsplit(self.path)
            return u.path, {k: v[0] for k, v in parse_qs(u.query).items()}

        def _refused(self, api):
            """Host stops DNS-rebinding pages; Origin and the token stop other sites and local pages."""
            if self.headers.get("Host", "") not in allowed_hosts:
                return "bad host"
            origin = self.headers.get("Origin")
            if origin and origin not in allowed_origins:
                return "bad origin"
            if api and not hmac.compare_digest(self.headers.get("X-AOS-Token", ""), TOKEN):
                return "missing or wrong token"
            return ""

        def do_GET(self):
            path, q = self._parse()
            if phone and self._phone_answered(path):
                return
            # /api/voice/stream authenticates with a single-use cryptographic stream id created by
            # POST /api/voice/stream (which requires X-AOS-Token), because <audio src=...> cannot
            # send custom headers.
            is_stream = path == "/api/voice/stream"
            why = self._refused(api=path.startswith("/api/") and not is_stream)
            if why:
                return self._send(403, {"error": why})
            if is_stream:
                try:
                    it = app.voice.iter_stream(q.get("id", ""))
                    first = next(it, b"")   # may take a while: the phone may be unpaired by now
                    if phone and not self._paired():
                        return self._send(401, {"error": "not paired", "pair": True})
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/wav")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    if first:
                        self.wfile.write(first)
                        self.wfile.flush()
                    for chunk in it:
                        if phone and not self._paired():
                            break
                        self.wfile.write(chunk)
                        self.wfile.flush()
                    self.close_connection = True
                except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError, TimeoutError):
                    self.close_connection = True
                except ValueError as e:
                    self._send(404, {"error": str(e)})
                except Exception as e:
                    self._send(500, {"error": str(e)})
                return
            try:
                if path in ("/", "/index.html"):
                    with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as f:
                        page = f.read().replace("__AOS_TOKEN__", TOKEN)
                    return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
                name = path[len("/static/"):] if path.startswith("/static/") else ""
                if name in STATIC_FILES and os.path.isfile(os.path.join(STATIC, name)):
                    with open(os.path.join(STATIC, name), "rb") as f:
                        return self._send(200, f.read(), STATIC_FILES[name])
                if path in ("/api/plan", "/api/feedback") or path.startswith(("/api/plan/", "/api/newproject/")):
                    eng = None if path.startswith("/api/newproject/") else app.get(q.get("repo"))
                    r = wizardapi.handle(eng, "GET", path, q, None)
                    if r:
                        return self._send(*r)
                if path == "/api/review3d" or path.startswith("/api/review3d/"):
                    eng = app.get(q.get("repo"))
                    r = modelreview.handle(eng.cfg.repo, "GET", path, q, None)
                    if r and path == "/api/review3d" and r[0] == 200:
                        eng.order_models(r[1]["assets"])          # Next up (aos/modelwork.py)
                    if r and path == "/api/review3d/asset" and r[0] == 200:
                        # Where the Fix or Rethink on each version went, so the tab can say what happens next.
                        for v in r[1]["versions"]:
                            if (v["verdict"] or {}).get("word") in ("fix", "rethink"):
                                v["work"] = eng.model_work(r[1]["asset"], v["hash"], v.get("item"))
                    if r:
                        return self._send(*r)
                if path == "/api/judgements":
                    return self._send(200, {"judgements": judgements.listed(app.get(q.get("repo")).cfg.repo)})
                if path == "/api/playtests/engine":
                    return self._send(200, playtalk.stt_status())
                if path == "/api/playtests":
                    return self._send(200, {"playtests": playtalk.listed(app.get(q.get("repo"))),
                                            "stt": playtalk.stt_status()})
                if path == "/api/playtests/report":
                    eng = app.get(q.get("repo"))
                    return self._send(200, {"text": playtalk.report_text(eng, q.get("id", "")),
                                            "findings": playtalk.report_findings(eng, q.get("id", ""))})
                if path == "/api/playtests/clip":
                    return self._send(200, playtalk.clip_bytes(app.get(q.get("repo")), q.get("id", ""), q.get("name", "")),
                                      "video/mp4")
                if path == "/api/jira":
                    return self._send(200, jira_status(app, app.get(q["repo"]) if q.get("repo") else None))
                if path == "/api/telegram":
                    tg = getattr(app, "telegram", None)
                    return self._send(200, tg.status() if tg else {"off": True})
                if path == "/api/phone":
                    dash = getattr(app, "phone_dash", None)
                    return self._send(200, self._phone_status(dash) if dash else {"off": True})
                if path == "/api/app":
                    # The page polls this even with no repo open, so it carries the restart signals too.
                    return self._send(200, dict(app.summary(), boot_id=BOOT_ID, dev=dev_status(app)))
                if path == "/api/voice":
                    return self._send(200, app.voice.status())
                if path == "/api/voice/recording":
                    data = app.voice.recording(q.get("id", ""))
                    return self._send(200, data, "audio/wav") if data else self._send(404, {"error": "no recording"})
                if path == "/api/models":
                    # An untrusted repo's providers are never asked: their models_cmd is the repo's to choose.
                    cfg = app.get(q["repo"]).cfg if q.get("repo") else None
                    provs = cfg["providers"] if cfg is not None and cfg.trusted else None
                    from .config import DEFAULTS
                    return self._send(200, app.models.get(provs or DEFAULTS["providers"], q.get("refresh") == "1"))
                if path == "/api/workspace":
                    return self._send(200, app.workspace(q.get("folder", "")).state(app))
                if path == "/api/workspace/reports":
                    try:
                        hours = int(q.get("hours") or 24)
                    except ValueError:
                        hours = 24
                    return self._send(200, wsreports.totals(app.workspace(q.get("folder", "")), hours))
                if path == "/api/state":
                    st = app.get(q.get("repo")).state(show_cleared=q.get("cleared") == "1")
                    st["boot_id"] = BOOT_ID
                    st["dev"] = dev_status(app)
                    return self._send(200, state_reply(st, q.get("since", "")))
                if path == "/api/row":
                    # One item's or session's whole row: the state lists carry previews of long text.
                    return self._send(200, app.get(q.get("repo")).full_row(q.get("kind", ""), int(q.get("id") or 0)))
                if path == "/api/reports":
                    return self._send(200, app.get(q.get("repo")).reports())
                if path == "/api/asked":
                    eng = app.get(q.get("repo"))
                    return self._send(200, drift.report(os.path.join(eng.cfg.dir, "state.db"), eng.cfg))
                if path == "/api/records":
                    return self._send(200, app.get(q.get("repo")).records_overview())
                if path == "/api/records/file":
                    return self._send(200, {"text": app.get(q.get("repo")).records.read(q.get("path", ""))})
                if path == "/api/records/show":
                    return self._send(200, {"text": app.get(q.get("repo")).records.show(q.get("commit", ""))})
                if path == "/api/metrics":
                    try:
                        hours = int(q.get("hours") or 24)
                    except ValueError:
                        hours = 24
                    return self._send(200, app.get(q.get("repo")).metrics(hours))
                if path == "/api/measures":              # long queries: only when Reports is open
                    try:
                        hours = int(q.get("hours") or 168)
                    except ValueError:
                        hours = 168
                    eng = app.get(q.get("repo"))
                    return self._send(200, optdata.measures(eng.store, eng.cfg, hours))
                if path == "/api/limits":                # one short lookup for the Machine panel
                    return self._send(200, optdata.limits(app.get(q.get("repo")).store))
                if path == "/api/diff":
                    return self._send(200, app.get(q.get("repo")).diff(int(q.get("id", 0))).encode("utf-8"),
                                      "text/plain; charset=utf-8")
                if path == "/api/shots":                    # the pictures kept for an item, all attempts
                    return self._send(200, app.get(q.get("repo")).item_shots(int(q.get("item") or 0)))
                if path == "/api/rounds":                   # the versions kept when you sent an art item back
                    return self._send(200, app.get(q.get("repo")).item_rounds(int(q.get("item") or 0)))
                if path == "/api/screens":                  # Current look: the newest picture of each screen
                    return self._send(200, app.get(q.get("repo")).screens_view())
                if path == "/api/shot":                     # one of them: a small copy, or the file itself
                    eng, thumb = app.get(q.get("repo")), q.get("thumb") == "1"
                    kind = q.get("item")
                    got = (eng.screen_data(q.get("id", ""), thumb) if kind == "screen"
                           else eng.pasted_data(q.get("id", ""), thumb) if kind == "pasted"      # pasted into a chat
                           else eng.ref_pic_data(q.get("id", ""), thumb) if kind == "ref"        # named by a card
                           else rounds.data(eng.repo, q.get("id", ""), thumb) if kind == "round"     # a kept version
                           else eng.shot_data(int(kind or 0), q.get("id", ""), thumb))
                    if not got:
                        return self._send(404, {"error": "This picture is no longer kept."})
                    return self._send(200, got[0], got[1], headers={"X-Content-Type-Options": "nosniff"})
                if path == "/api/log":
                    eng, row = app.get(q.get("repo")), None
                    if q.get("kind") == "install":          # the Install button's log, plain text
                        p = eng.install_log(int(q.get("id", 0)))
                        q["view"] = "raw"
                    elif q.get("kind") == "dev":            # a session's dev server log (0: the batch's)
                        p = eng.dev_log(int(q.get("id", 0)))
                        q["view"] = "raw"
                    elif q.get("kind") == "prep":           # a worktree's install log (0: the integration one)
                        p = eng.prep_log(int(q.get("id", 0)))
                        q["view"] = "raw"
                    else:
                        row = eng.store.get("batches" if q.get("kind") == "batch" else "sessions", int(q.get("id", 0)))
                        p = row and row.get("log_path")
                    if not p or not os.path.exists(p):
                        return self._send(404, {"error": "no log"})
                    # The page sends back the stamp of the log it shows; an unchanged log is not read again.
                    stamp = log_stamp(p)
                    pics = []
                    if q.get("view") == "steps" and row and q.get("kind") != "batch":
                        pics = eng.session_shots(row)
                        stamp += f"-{len(pics)}"          # a new picture shows even when the log is quiet
                    if q.get("since") == stamp:
                        return self._send(200, {"same": True})
                    hdr = {"X-AOS-Log-Stamp": stamp}
                    if q.get("view") == "steps":
                        # Readable steps: parse up to the last 2 MB (the raw view keeps its 200 KB tail).
                        from . import logview
                        with open(p, "rb") as f:
                            f.seek(0, 2)
                            size = f.tell()
                            f.seek(max(0, size - 2_000_000))
                            text = f.read().decode("utf-8", "replace")
                        out = logview.parse(text, partial=size > 2_000_000)
                        if pics:
                            from . import shots
                            out["item"] = row["work_item_id"]
                            out["shots"] = shots.attach(out["steps"], pics)
                        # The page shows it first and open: what the session was asked to do.
                        if q.get("kind") != "batch":
                            out["prompt"] = logview._cut(logview.read_prompt(p), logview.PROMPT_MAX,
                                                         "in the .prompt.md file beside the log")
                        return self._send(200, out, headers=hdr)
                    with open(p, "rb") as f:
                        f.seek(0, 2)
                        f.seek(max(0, f.tell() - 200_000))
                        return self._send(200, f.read(), "text/plain; charset=utf-8", headers=hdr)
                self._send(404, {"error": "not found"})
            except ValueError as e:
                self._send(400, {"error": str(e)})
            except Exception as e:
                # An AOS fault, not a lost connection: keep the traceback in the log and answer 500, which
                # the page reads as "No answer from AOS" and not as a crash of its own.
                traceback.print_exc()
                self._send(500, {"error": f"{type(e).__name__}: {e}"})

        def do_DELETE(self):
            path, q = self._parse()
            if phone and self._phone_answered(path):
                return
            why = self._refused(api=True)
            if why:
                return self._send(403, {"error": why})
            try:
                if path == "/api/playtests":           # the owner's Delete, confirmed on the page
                    playtalk.delete(app.get(q.get("repo")), q.get("id", ""))
                    return self._send(200, {"ok": True})
                if path != "/api/judgements":
                    return self._refuse(404, {"error": "not found"})
                judgements.delete(app.get(q.get("repo")).cfg.repo, q.get("id", ""))
                self._send(200, {"ok": True})
            except (ValueError, KeyError) as e:
                self._send(400, {"error": str(e)})
            except Exception as e:
                self._send(500, {"error": f"{type(e).__name__}: {e}"})

        def do_POST(self):
            if phone and self._phone_answered(self._parse()[0]):
                return
            why = self._refused(api=True)
            if why:
                return self._send(403, {"error": why})
            p, q = self._parse()
            try:
                if p == "/api/playtests/piece":
                    # A piece of a voice playtest's recording: the raw body goes straight to the file, never as JSON.
                    self.close_connection = True       # a refused piece leaves its body unread
                    n = int(self.headers.get("Content-Length") or 0)
                    return self._send(200, playtalk.append(app.get(q.get("repo")), q.get("id", ""),
                                                           int(q.get("seq") or -1), self.rfile, n))
                b = self._body()
                r = wizardapi.app_post(app, p, b)
                if r:
                    return self._send(*r)
                if p == "/api/workspaces/open":
                    return self._send(200, {"folder": app.open_workspace(b["folder"]).folder})
                if p == "/api/workspaces/close":
                    app.close_workspace(b["folder"])
                    return self._send(200, {"ok": True})
                if p == "/api/workspaces/create":
                    from .workspace import Workspace
                    Workspace.create(b["folder"], b.get("name", ""), b.get("members") or [])
                    return self._send(200, {"folder": app.open_workspace(b["folder"]).folder})
                if p == "/api/workspaces/trust":
                    # Members open only for a trusted workspace, so reopen it once trusted.
                    ws = app.workspace(b["folder"])
                    ws.trust()
                    folder = ws.folder
                    app.close_workspace(folder)
                    return self._send(200, {"folder": app.open_workspace(folder).folder})
                if p == "/api/workspaces/landing":
                    # A held change set's card: retry, hold, or revert_all (Local Mode).
                    from . import setlanding
                    return self._send(200, setlanding.act(app.workspace(b["folder"]), str(b.get("set", "")),
                                                          str(b.get("act", ""))))
                if p == "/api/workspaces/map":
                    return self._send(200, app.workspace(b["folder"]).map_run(app))
                if p == "/api/workspaces/map_dismiss":
                    return self._send(200, app.workspace(b["folder"]).map_dismiss())
                if p.startswith("/api/workspaces/contracts/"):
                    ws = app.workspace(b["folder"])
                    what = p[len("/api/workspaces/contracts/"):]
                    if what == "accept":
                        return self._send(200, ws.contracts_accept(b.get("names")))
                    if what == "drop":
                        return self._send(200, ws.contracts_drop(b.get("names")))
                    if what == "save":
                        return self._send(200, ws.contract_set(b.get("contract") or {}, b.get("old") or None))
                    if what == "remove":
                        return self._send(200, ws.contract_remove(str(b.get("name", ""))))
                    return self._send(404, {"error": "not found"})
                if p == "/api/workspaces/local_mode":
                    app.workspace(b["folder"]).set_local_mode(bool(b.get("on")), app)
                    return self._send(200, {"ok": True})
                if p == "/api/repos/open":
                    return self._send(200, {"path": app.open(b["path"]).repo})
                if p == "/api/repos/close":
                    app.close(b["path"])
                    return self._send(200, {"ok": True})
                m = re.match(r"^/api/services/(\w+)/(start|stop)$", p)
                if m:
                    svc = app.services
                    if m.group(2) == "start":
                        # The open project's ollama_gpu setting pins Ollama to its card.
                        eng = app.get(q["repo"]) if q.get("repo") else None
                        result = svc.start(m.group(1), gpu=eng.cfg["ollama_gpu"] if eng else "")
                    else:
                        result = svc.stop(m.group(1))
                    app.models.cache.pop(m.group(1), None)      # list its models afresh
                    return self._send(200, {"result": result})
                if p == "/api/jira":
                    return self._send(200, save_jira(app, b, app.get(q["repo"]) if q.get("repo") else None))
                if p == "/api/jira/test":
                    return self._send(200, jira_test(app, app.get(q["repo"]) if q.get("repo") else None))
                if p.startswith("/api/telegram/"):
                    tg = getattr(app, "telegram", None)
                    if not tg:
                        raise ValueError("the phone bridge is not running")
                    act = p.rsplit("/", 1)[1]
                    if act == "token":
                        tg.set_token(b.get("token", ""))
                    elif act == "pair":
                        tg.start_pairing()
                    elif act == "unpair":
                        tg.unpair()
                    elif act == "test":
                        tg.test()
                    else:
                        raise ValueError("unknown phone action")
                    return self._send(200, tg.status())
                if p in ("/api/phone/save", "/api/phone/pair", "/api/phone/unpair"):
                    dash = getattr(app, "phone_dash", None)
                    if not dash:
                        raise ValueError("the phone dashboard is not running")
                    if p == "/api/phone/save":
                        dash.save(b.get("on"), b.get("address"), b.get("phone_ip"))
                    elif p == "/api/phone/pair":
                        dash.start_pairing()
                    else:
                        dash.unpair()
                    return self._send(200, self._phone_status(dash))
                if p == "/api/reload":
                    # Dev mode: drain the engines and let the supervisor start a new process. 409 when
                    # AOS is not supervised (or a reload is already under way and refuses).
                    try:
                        app.begin_reload(bool(b.get("force")))
                    except ValueError as e:
                        return self._send(409, {"error": str(e)})
                    return self._send(200, {"ok": True})
                if p == "/api/voice/start":
                    return self._send(200, {"result": app.voice.start()})
                if p == "/api/voice/stop":
                    app.voice.stop()
                    return self._send(200, {"result": "stopped"})
                if p == "/api/voice/speak":
                    return self._send(200, app.voice.speak(str(b.get("text", ""))[:50000], b.get("voice")), "audio/wav")
                if p == "/api/voice/stream":
                    return self._send(200, app.voice.create_stream(str(b.get("text", ""))[:50000], b.get("voice")))
                if p == "/api/voice/cached":
                    texts = [str(t)[:50000] for t in (b.get("texts") or [])][:300]
                    return self._send(200, {"all": bool(texts) and all(app.voice.cached(t, b.get("voice")) for t in texts)})
                if p == "/api/voice/install":
                    return self._send(200, {"result": app.voice.install()})
                if p == "/api/playtests/install":
                    return self._send(200, {"result": playtalk.stt_install()})
                if p == "/api/voice/add":
                    import base64
                    vid = app.voice.add_voice(b.get("name", ""), base64.b64decode(b.get("wav", ""), validate=True))
                    return self._send(200, dict(app.voice.status(), added=vid))
                if p == "/api/voice/remove":
                    app.voice.remove_voice(str(b.get("id", "")))
                    return self._send(200, app.voice.status())
                if p == "/api/browse":
                    return self._send(200, {"path": browse_folder(b.get("initial"), str(b.get("title") or "Choose a git repository for AOS"))})
                if p == "/api/away":
                    return self._send(200, {"away": app.set_away(b.get("on"))})
                eng = app.get(q.get("repo"))
                if p.startswith("/api/review3d/"):
                    r = modelreview.handle(eng.cfg.repo, "POST", p, q, b)
                    if r and p == "/api/review3d/verdict" and r[0] == 200:
                        # A Fix or Rethink becomes work (aos/modelwork.py).
                        r = (200, dict(r[1], work=eng.model_verdict(b.get("asset"), b.get("version"))))
                    if r:
                        return self._send(*r)
                if p.startswith("/api/plan/"):
                    r = wizardapi.handle(eng, "POST", p, q, b)
                    if r:
                        return self._send(*r)
                if p == "/api/jira/dismiss":
                    # The Needs you card's Dismiss: the engine records it (J2 adds dismiss_jira_auth).
                    fn = getattr(eng, "dismiss_jira_auth", None)
                    if not fn:
                        return self._send(200, {"ok": False})
                    fn()
                    return self._send(200, {"ok": True})
                if p in ("/api/machines/check", "/api/remote/check"):
                    # Settings > Machines > Add machine (and Check again): the form's row, cleaned like a save
                    # would clean it, so a check can come before saving. Every step with its fix, and the
                    # hardware record the page stores with the machine.
                    # The open projects' test commands decide the suggested roles (machines.suggest).
                    from . import remote
                    projects = [{"name": os.path.basename(str(e.repo).rstrip("\\/")),
                                 "test_command": e.cfg["test_command"] or ""} for e in list(app.engines.values())]
                    return self._send(200, remote.check(b if isinstance(b, dict) else {}, projects=projects))
                if p == "/api/machines/find":
                    # Settings > Machines > Find: addresses on this PC's networks that answer on port 22 (a TCP
                    # connect only, nothing signs in), with the MAC from the ARP table and a name when DNS has one.
                    from . import machines
                    return self._send(200, machines.find(machines.load_app()))
                if p == "/api/machines/room":
                    # Settings > Machines > Check now: one fresh live reading (threads, memory, CPU, cards and the
                    # reservations there). Page polls never start one; they show the cached reading and its age.
                    from . import machines
                    name = str((b or {}).get("name") or "")
                    m = next((x for x in machines.load_app() if x["name"] == name), None)
                    if not m:
                        raise ValueError("no machine by that name")
                    room = machines.live(m, fresh=True)
                    return self._send(200, {"at": time.time(), "room": room})
                if p == "/api/machines/save":
                    # Settings > Machines: the one machine list for all projects, in the app settings. This PC's
                    # own file, so no repo trust is needed; each project's kinds and commands save with its config.
                    from . import machines
                    rows = b.get("machines") if isinstance(b, dict) else None
                    if not isinstance(rows, list):
                        raise ValueError("machines must be a list")
                    return self._send(200, {"ok": True, "machines": machines.save_app(rows)})
                if p == "/api/machines/wake":
                    from . import machines
                    rows = machines.tidy([b if isinstance(b, dict) else {}])
                    if not rows or not machines.wakeable(rows[0]):
                        return self._send(200, {"ok": False, "message": "cannot be woken: no MAC address set"})
                    sent = machines.wake(rows[0])
                    return self._send(200, {"ok": sent, "message": "wake packet sent" if sent else "could not send"})
                if p == "/api/screens":
                    eng.screens_act(b.get("act"), b.get("name", ""))
                    return self._send(200, {"ok": True})
                if p == "/api/trust":
                    return self._send(200, eng.trust(str(b.get("sha", "")), bool(b.get("use_defaults"))))
                if p == "/api/config":
                    base_rev = b.pop("_base_rev", None)     # pages send the revision their form was loaded at
                    eng.cfg.update(b, base_rev=base_rev)
                    return self._send(200, {"ok": True})
                m = re.match(r"^/api/loadouts/(save|apply|rename|delete|import)$", p)
                if m:
                    cfg, rev, act = eng.cfg, b.get("_base_rev"), m.group(1)
                    catalog = app.models.get if hasattr(app, "models") else None     # what each provider offers
                    if act == "save":
                        r = cfg.loadout_save(b.get("name"), b.get("about", ""), bool(b.get("overwrite")), rev)
                    elif act == "apply":
                        r = cfg.loadout_apply(b.get("name"), bool(b.get("dry_run")), rev, catalog)
                    elif act == "rename":
                        r = cfg.loadout_rename(b.get("name"), b.get("new_name"), rev)
                    elif act == "delete":
                        r = cfg.loadout_delete(b.get("name"), rev)
                    else:
                        r = cfg.loadout_import(b.get("loadout"), b.get("name"), bool(b.get("overwrite")), rev, catalog)
                    return self._send(200, dict(r or {}, ok=True))
                if p == "/api/playtests/start":
                    return self._send(200, {"id": playtalk.start(eng, bool(b.get("screen")))})
                if p == "/api/playtests/stop":
                    return self._send(200, playtalk.stop(eng, str(b.get("id", ""))))
                if p == "/api/playtests/report":
                    return self._send(200, {"result": playtalk.make_report(eng, str(b.get("id", "")))})
                if p == "/api/plan":
                    eng.owner_plan(b["goal"])
                    return self._send(200, {"ok": True})
                if p == "/api/items":
                    iid = eng.create_item(b["title"], b.get("description", ""), b.get("task_type", "feature"),
                                          b.get("files", []), b.get("depends_on", []), b.get("priority", 5),
                                          "proposed" if b.get("status") == "proposed" else "queued",
                                          tier=b.get("tier") or None,
                                          tier_reason="user override" if b.get("tier") else "",
                                          pass_mark=b.get("pass_mark", ""), tests=b.get("tests", ""),
                                          limits=canmeet.texts(b.get("limits")), if_blocked=str(b.get("if_blocked") or ""),
                                          settled_by=canmeet.typed(b.get("settled_by")))
                    return self._send(200, {"id": iid})
                m = re.match(r"^/api/items/(\d+)/cannot_meet$", p)
                if m:
                    return self._send(200, eng.canmeet_act(int(m.group(1)), b.get("what")))
                m = re.match(r"^/api/items/(\d+)/(approve|cancel|requeue|start_clean|cleanup|accept|send_back|set_tier|rereview|edit|answer|allow_commands|deny_commands|commit_vgac)$", p)
                if m:
                    r = eng.item_action(int(m.group(1)), m.group(2), b.get("text"),
                                        **({"spot": b["spot"]} if m.group(2) == "send_back" and b.get("spot") else {}))
                    return self._send(200, {"result": r} if m.group(2) == "commit_vgac" else {"id": r})
                m = re.match(r"^/api/sessions/(\d+)/kill$", p)
                if m:
                    eng.kill_session(int(m.group(1)))
                    return self._send(200, {"ok": True})
                if p == "/api/clear/delete":
                    return self._send(200, eng.delete_cleared())
                if p == "/api/clear":
                    return self._send(200, eng.clear_finished())
                if p == "/api/providers/signin":
                    return self._send(200, {"result": eng.open_signin(b.get("provider", ""))})
                if p == "/api/providers/signin_check":
                    return self._send(200, {"signed_in": eng.check_signin(b.get("provider", ""), force=True)})
                if p == "/api/providers/resume":
                    (eng.keep_waiting if b.get("keep") else eng.resume_provider)(b.get("provider", ""))
                    return self._send(200, {"ok": True})
                if p == "/api/effort_unset/hide":
                    eng.hide_effort_unset()
                    return self._send(200, {"ok": True})
                if p == "/api/checkout/clear_untracked":
                    return self._send(200, {"result": eng.set_clear_untracked(b.get("on"))})
                if p == "/api/checkout/settle":
                    return self._send(200, {"result": eng.settle_checkout(b.get("action", ""))})
                if p == "/api/items/retry_all":
                    return self._send(200, {"items": eng.retry_all()})
                if p == "/api/items/approve_all":
                    return self._send(200, {"ids": eng.approve_all()})
                if p == "/api/pause":
                    eng.set_paused(b.get("on"))
                    return self._send(200, {"ok": True})
                if p == "/api/orchestrator/answer":
                    eng.answer_orchestrator(b.get("text", ""))
                    return self._send(200, {"ok": True})
                if p == "/api/paste_picture":           # a picture pasted into a chat box: kept, its path goes in the text
                    import base64
                    data = str(b.get("data") or "")
                    return self._send(200, eng.save_pasted_picture(base64.b64decode(data.split(",", 1)[-1], validate=True)))
                if p == "/api/orchestrator/talk":
                    return self._send(200, {"result": eng.talk(b.get("text", ""))})
                if p == "/api/orchestrator/action":
                    return self._send(200, eng.talk_action(b.get("ts"), b.get("id"), bool(b.get("do", True))))
                if p == "/api/vgac/stash_unclaimed":
                    return self._send(200, {"result": eng.stash_vgac_unclaimed()})
                if p == "/api/vgac/project":
                    return self._send(200, {"project": eng.set_vgac_project(b.get("id", ""))})
                if p == "/api/orchestrator/dismiss":
                    eng.dismiss_orchestrator_questions()
                    return self._send(200, {"ok": True})
                if p == "/api/orchestrator/dismiss_plan":
                    eng.dismiss_plan_failed()
                    return self._send(200, {"ok": True})
                if p == "/api/orchestrator/reset":
                    eng.reset_orchestrator()
                    return self._send(200, {"ok": True})
                if p == "/api/requirements/check":
                    return self._send(200, {"requirements": eng.check_requirement(b.get("name") or None)})
                if p == "/api/checkout/to_base":
                    return self._send(200, {"result": eng.checkout_to_base()})
                if p == "/api/unity_check":
                    if b.get("add"):
                        return self._send(200, {"result": eng.add_unity_check()})
                    eng.store.kv_set("unity_check_dismissed", "1")
                    return self._send(200, {"ok": True})
                if p == "/api/guard/update":
                    return self._send(200, eng.guard_update())       # Needs you: Update Claude Code
                if p == "/api/guard/decline":
                    return self._send(200, eng.guard_decline())      # Needs you: Run without it
                if p == "/api/codex/move":
                    return self._send(200, eng.codex_move())         # Needs you: Move these tiers
                if p == "/api/codex/keep":
                    return self._send(200, eng.codex_keep())         # Needs you: Keep
                if p == "/api/no_tests":
                    return self._send(200, eng.accept_no_tests())
                if p == "/api/setup":                                 # Settings > Testing > Project setup, Needs you
                    return self._send(200, {"result": eng.setup_act(str(b.get("row", "all")), str(b.get("act", "")))})
                if p == "/api/optimizer/offer":                       # Needs you: Turn it on / Not now
                    eng.optimizer_offer_answer(str(b.get("choice", "")))
                    return self._send(200, {"ok": True})
                if p == "/api/optimizer/suggestion":                  # Needs you: Apply / Decline one suggestion
                    return self._send(200, {"result": eng.optimizer_suggestion_answer(
                        b.get("index"), b.get("ts"), str(b.get("choice", "")))})
                if p == "/api/upkeep/answer":                         # Needs you: Plan this / Not now (A52)
                    eng.upkeep_answer(str(b.get("check", "")), str(b.get("choice", "")))
                    return self._send(200, {"ok": True})
                if p == "/api/model_trial/answer":                    # Needs you: Try it / Not now (A53)
                    return self._send(200, {"result": eng.model_trial_answer(
                        str(b.get("provider", "")), str(b.get("model", "")), str(b.get("choice", "")))})
                if p == "/api/checkout/dismiss":
                    eng.dismiss_checkout_notice()
                    return self._send(200, {"ok": True})
                if p == "/api/requirements/dismiss":
                    eng.dismiss_requirement(str(b.get("name", "")))
                    return self._send(200, {"ok": True})
                if p == "/api/requirements/install":
                    return self._send(200, {"install": eng.install_requirement(str(b.get("name", "")),
                                                                               str(b.get("browsers_path", "")))})
                if p == "/api/requirements/open_vgac":
                    return self._send(200, {"result": eng.open_vgac()})
                if p == "/api/browse_file":
                    return self._send(200, {"path": browse_file(b.get("initial"), str(b.get("title") or "Choose the program"))})
                if p == "/api/packs":
                    names = b.get("packs")
                    if not isinstance(names, list):
                        raise ValueError("send the packs as a list of names")
                    return self._send(200, {"packs": eng.set_packs(names)})
                if p == "/api/chapter/mode":
                    eng.set_chapter_mode(str(b.get("mode", "")), str(b.get("epic", "")))
                    return self._send(200, {"ok": True})
                if p == "/api/chapter/epic":
                    eng.next_epic(str(b.get("epic", "")))
                    return self._send(200, {"ok": True})
                if p == "/api/idle/reset":
                    eng.idle_reset()
                    return self._send(200, {"ok": True})
                if p == "/api/chapter/readback":
                    eng.decide_readback(str(b.get("correction", "")))
                    return self._send(200, {"ok": True})
                if p == "/api/goal_run":
                    return self._send(200, {"goal_run": eng.goal_run_action(str(b.get("action", "")), b.get("check"))})
                if p == "/api/owner_rate":
                    return self._send(200, eng.owner_rate_answer(str(b.get("action", "")), b.get("overall"),
                                                                 b.get("parts"), b.get("notes", ""),
                                                                 str(b.get("keep") or ""), b.get("bored", ""),
                                                                 b.get("wanted", "")))
                if p == "/api/chapter/ask":
                    eng.decide_chapter_ask(bool(b.get("yes")))
                    return self._send(200, {"ok": True})
                if p == "/api/records/proposal":
                    pid, act = int(b.get("id", 0)), str(b.get("action") or "")
                    if act == "trim":
                        eng.trim_proposal(pid)
                    elif act == "discard":
                        eng.discard_trim(pid)
                    elif act == "write":            # the trimmed version the user saw, named by its time
                        eng.decide_proposal(pid, True, trim_ts=float(b.get("trim") or 0), keep=bool(b.get("keep")))
                    elif act:
                        raise ValueError(f"unknown action {act!r}")
                    else:
                        eng.decide_proposal(pid, bool(b.get("approve")), keep=bool(b.get("keep")))
                    return self._send(200, {"ok": True})
                if p == "/api/records/review":
                    eng.decide_rules_review(bool(b.get("yes")))
                    return self._send(200, {"ok": True})
                if p == "/api/records/kept":        # Adopt or Not now for the rules other projects kept
                    eng.decide_kept(bool(b.get("adopt")), b.get("keys") or [])
                    return self._send(200, {"ok": True})
                if p == "/api/optimize":
                    return self._send(200, {"result": eng.optimize(b.get("hours"))})
                if p in ("/api/optimize/apply", "/api/optimize/decline"):
                    # ts names the analysis the page showed, so a newer list is never acted on by mistake.
                    index, ts = int(b.get("index", -1)), float(b.get("ts") or 0)
                    if p == "/api/optimize/apply":
                        return self._send(200, {"applied": eng.apply_suggestion(index, ts)})
                    return self._send(200, {"declined": eng.decline_suggestion(index, ts)})
                if p in ("/api/local/revert", "/api/local/retry", "/api/local/drop"):
                    # Local Mode: a batch's applied changes (revert), or a held batch (retry or drop).
                    try:
                        bid = int(b.get("batch"))
                    except (TypeError, ValueError):
                        raise ValueError("which batch? (batch must be its number)")
                    if p == "/api/local/revert":
                        eng.local_revert(bid)
                    elif p == "/api/local/retry":
                        eng.local_retry(bid)
                    else:
                        eng.local_drop(bid)
                    return self._send(200, {"ok": True})
                if p == "/api/remote/push":
                    return self._send(200, {"result": eng.push_now()})
                if p == "/api/remote/dismiss":
                    return self._send(200, eng.remote_dismiss())
                if p == "/api/remote/sync_off":
                    return self._send(200, eng.remote_sync_off())
                if p == "/api/remote/check":
                    return self._send(200, {"result": eng.remote_check()})
                if p == "/api/survey/run":
                    return self._send(200, {"id": eng.survey_run("you asked")})
                if p == "/api/survey/dismiss":
                    return self._send(200, eng.survey_dismiss())
                if p == "/api/survey/settings_apply":
                    return self._send(200, eng.survey_settings_apply())
                if p == "/api/survey/settings_dismiss":
                    return self._send(200, eng.survey_settings_dismiss())
                if p == "/api/project_docs/save":
                    return self._send(200, eng.project_doc_set(b.get("doc") or {}, b.get("old") or None))
                if p == "/api/project_docs/remove":
                    return self._send(200, eng.project_doc_remove(str(b.get("path", ""))))
                if p == "/api/project_docs/guide":
                    return self._send(200, eng.ui_guide_run())
                if p == "/api/project_docs/guide_dismiss":
                    return self._send(200, eng.ui_guide_dismiss())
                if p.startswith("/api/contracts/"):
                    what = p[len("/api/contracts/"):]
                    if what == "accept":
                        return self._send(200, eng.contracts_accept(b.get("names")))
                    if what in ("plan_missing", "plan_dismiss"):
                        return self._send(200, eng.contracts_plan_warning(what[len("plan_"):].replace("missing", "plan")))
                    if what == "drop":
                        return self._send(200, eng.contracts_drop(b.get("names")))
                    if what == "save":
                        return self._send(200, eng.contract_set(b.get("contract") or {}, b.get("old") or None))
                    if what == "remove":
                        return self._send(200, eng.contract_remove(str(b.get("name", ""))))
                    if what == "approve":
                        return self._send(200, eng.contract_approve(int(b.get("item", 0))))
                    if what == "refuse":
                        return self._send(200, eng.contract_refuse(int(b.get("item", 0))))
                if p == "/api/local/done":
                    eng.local_done()
                    return self._send(200, {"ok": True})
                if p == "/api/needs/act":                             # one option of a Needs you card (aos/advice.py)
                    eng.needs_act(str(b.get("key", "")), str(b.get("option", "")), str(b.get("seen", "")), keep=b.get("keep") is True)
                    return self._send(200, {"ok": True})
                if p == "/api/batch/dismiss":
                    eng.dismiss_batch_hold()
                    return self._send(200, {})
                if p == "/api/batch":
                    return self._send(200, {"id": eng.run_batch_now()})
                self._send(404, {"error": "not found"})
            except Answered:
                pass
            except (ValueError, KeyError) as e:
                self._send(400, {"error": str(e)})
            except Exception as e:
                self._send(500, {"error": f"{type(e).__name__}: {e}"})

    if phone:                 # any other method needs the cookie too
        for m in ("HEAD", "PUT", "PATCH", "OPTIONS"):
            setattr(Handler, "do_" + m, Handler._other_method)
    return Handler


class ExclusiveServer(ThreadingHTTPServer):
    """On Windows, the default address reuse lets a second server share the port silently.
    Refuse instead, so two AOS processes never run side by side by accident."""
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class PhoneServer(ExclusiveServer):
    """The listener on this PC's Meshnet address. A peer that is not the owner's phone gets no bytes at all."""

    def __init__(self, app, phone, address, port):
        self.phone, self._conns, self._conns_lock = phone, {}, threading.Lock()
        super().__init__((address, port), make_handler(app, port, phone, address))

    def server_bind(self):
        # Not HTTPServer's: that one looks the address up in DNS, which can take seconds here.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def verify_request(self, request, client_address):
        return self.phone.peer_ok(client_address[0], self.server_address[0]) and len(self._conns) < PHONE_CONNS

    def process_request(self, request, client_address):
        with self._conns_lock:
            self._conns[request] = None     # then the id of the thread that answers it
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        with self._conns_lock:
            self._conns[request] = threading.get_ident()
        super().process_request_thread(request, client_address)

    def shutdown_request(self, request):
        with self._conns_lock:
            self._conns.pop(request, None)
        super().shutdown_request(request)

    def server_close(self):
        """Ends open connections too: off means off, and an open one would keep the port from the next worker."""
        super().server_close()
        self.drop()

    def drop(self):
        """Close every open connection but the one this thread is answering (the phone that unpairs itself, or
        that has just paired, still gets its reply)."""
        me = threading.get_ident()
        with self._conns_lock:
            conns = [c for c, thread in self._conns.items() if thread != me]
        for c in conns:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def handle_error(self, request, client_address):
        pass                  # a phone that lost its connection is not worth a traceback


def bind_phone(app, phone, address, port):
    return PhoneServer(app, phone, address, port)


def bind(app, port):
    """Claim the port first, so a second copy of AOS stops before it touches any repo."""
    os.environ["AOS_PORT"] = str(port)        # a local service an item is granted can never be this one
    os.environ["AOS_DASHBOARD_PORT"] = str(port)    # browse.py and the dev server never use it
    return ExclusiveServer(("127.0.0.1", port), make_handler(app, port))


def serve(httpd, port):
    print(f"AOS: dashboard at http://127.0.0.1:{port}")
    httpd.serve_forever()
