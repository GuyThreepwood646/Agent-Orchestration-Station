"""Drive a headless browser against the session's own local app, without putting pictures in the context.

A session runs this instead of any other browser tool. Pictures are saved as files for evidence and are
not opened in the conversation (use aos/look.py to ask questions about one):

    python -X utf8 <AOS>/aos/browse.py shot /settings [--viewport 1280x800] [--full] [--wait "#app"] [--settle 1.5] [--name settings]
    python -X utf8 <AOS>/aos/browse.py console /settings
    python -X utf8 <AOS>/aos/browse.py a11y /settings
    python -X utf8 <AOS>/aos/browse.py run flow.json

shot:    saves a PNG under <cwd>/.aos-scratch/evidence/ and prints its path and size. Exit 0.
console: loads the page and prints console errors, page errors and failed requests (method, URL, status).
         Exit 1 when there are any.
a11y:    runs axe-core and prints the violations grouped by impact. Exit 1 when there are any. axe-core is
         taken from <cwd>/node_modules/axe-core/axe.min.js, else from the file named in AOS_AXE_PATH; if it
         is in neither, the command says how to get it and exits 2. It is never downloaded here.
run:     steps from a small JSON file, or the JSON itself in single quotes (a report session writes no files):
         a list, or {"steps": [...]}, each one of
           {"do": "goto", "url": "/settings"}   {"do": "click", "selector": "#save"}
           {"do": "fill", "selector": "#name", "value": "Ada"}   {"do": "press", "key": "Enter", "selector": "#name"}
           {"do": "wait_for", "selector": ".done"}   {"do": "shot", "name": "after-save"}
         A picture is saved at each shot step. No script and no other action is accepted.
Exit 2 on any error (no port, no browsers folder, Playwright missing, a refused address, bad steps).

A route such as /settings means http://127.0.0.1:<port>/settings, the port from --port, else AOS_PORT, else
PORT. Only http or https to localhost, 127.0.0.1 or [::1] on the session's own ports (AOS_PORT, PORT, AOS_PORT_<n>;
--port must be one of them; with none set, just --port) is allowed, for the page and for every request the page
makes; anything else is blocked and listed. The AOS dashboard's port (AOS_DASHBOARD_PORT, else 8877) is never allowed. Downloads are off. --timeout (default 60) is the limit for the
whole call.

Browsers come only from the folder chosen in AOS Settings, passed in PLAYWRIGHT_BROWSERS_PATH. If it is not set
this refuses; it never falls back to Playwright's default folder.
"""
import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit

LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
EVIDENCE = os.path.join(".aos-scratch", "evidence")
OLDER = "older"                     # folder in an evidence folder: the earlier pictures of a reused name
DEFAULT_TIMEOUT = 60
STEP_KEYS = {                       # action -> (required keys, optional keys)
    "goto": ({"url"}, set()),
    "click": ({"selector"}, set()),
    "fill": ({"selector", "value"}, set()),
    "press": ({"key"}, {"selector"}),
    "wait_for": ({"selector"}, set()),
    "shot": (set(), {"name", "full"}),
}
MAX_STEPS = 50
# Schemes that make no network request (a page may use them for inline images and scripts).
INLINE_SCHEMES = ("data", "blob", "about")


class BrowseError(Exception):
    pass


# ---- addresses

def port_from(arg_port, env=None):
    """The port from --port, else AOS_PORT, else PORT; None when none is set."""
    env = os.environ if env is None else env
    for raw in (arg_port, env.get("AOS_PORT"), env.get("PORT")):
        if raw is None or str(raw).strip() == "":
            continue
        try:
            n = int(str(raw).strip())
        except ValueError:
            raise BrowseError(f"The port '{raw}' is not a number.")
        if not 1 <= n <= 65535:
            raise BrowseError(f"The port {n} is out of range.")
        return n
    return None


DASHBOARD_PORT = 8877


def dashboard_port(env=None):
    env = os.environ if env is None else env
    try:
        return int((env.get("AOS_DASHBOARD_PORT") or "").strip() or DASHBOARD_PORT)
    except ValueError:
        return DASHBOARD_PORT


def port_policy(arg_port, env=None):
    """(port for routes, the set of ports the page may reach). The set is the session's own ports: AOS_PORT,
    PORT and every AOS_PORT_<n> when any is set, and --port must be one of them; with none set it is just
    --port. The AOS dashboard's port is never allowed. Raises BrowseError."""
    env = os.environ if env is None else env
    port = port_from(arg_port, env)
    own = set()
    for k, v in env.items():
        if k in ("AOS_PORT", "PORT") or re.fullmatch(r"AOS_PORT_\d+", k):
            if str(v).strip():
                try:
                    own.add(int(str(v).strip()))
                except ValueError:
                    raise BrowseError(f"{k} is not a port number.")
    dash = dashboard_port(env)
    if port is not None and port == dash:
        raise BrowseError(f"Port {port} is the AOS dashboard; browse never opens it.")
    if own and arg_port is not None and port not in own:
        raise BrowseError(f"Port {port} is not one of this session's ports ({', '.join(map(str, sorted(own)))}).")
    allowed = (own or ({port} if port is not None else set())) - {dash}
    return port, allowed


def is_local_url(url, ports=None):
    """True for an http or https address whose host is localhost, 127.0.0.1 or [::1], and, when ports is
    given, whose port is in it."""
    try:
        u = urlsplit(url)
        host = (u.hostname or "").lower()
        port = u.port or (443 if u.scheme == "https" else 80)     # a bad port raises ValueError
    except ValueError:
        return False
    if ports is not None and port not in ports:
        return False
    return u.scheme in ("http", "https") and host in LOCAL_HOSTS and "@" not in u.netloc


def resolve_url(target, port=None, ports=None):
    """A route (/settings) or a full address, as a full address the tool may open. Raises BrowseError."""
    target = (target or "").strip()
    if not target:
        raise BrowseError("Give a route such as /settings, or a local address.")
    if target.startswith("/") and not target.startswith("//"):
        if port is None:
            raise BrowseError("No port: give --port, or set AOS_PORT or PORT, to use a route like "
                              f"{target}.")
        return f"http://127.0.0.1:{port}{target}"
    if is_local_url(target):
        if ports is not None and not is_local_url(target, ports):
            raise BrowseError(f"Refused {target}: only this session's own ports are allowed "
                              f"({', '.join(map(str, sorted(ports))) or 'none set; give --port'}).")
        return target
    scheme = urlsplit(target).scheme.lower() if "://" in target or target.lower().startswith("file:") else ""
    if scheme and scheme not in ("http", "https"):
        raise BrowseError(f"Only http or https to a local address is allowed, not {scheme}: addresses.")
    raise BrowseError(f"Refused {target}: only a route like /settings, or http(s) to localhost, 127.0.0.1 or "
                      f"[::1], is allowed.")


def request_allowed(url, ports=None):
    """Whether the page may make this request: a local address on an allowed port, or an inline scheme that
    touches no network."""
    if is_local_url(url, ports):
        return True
    return urlsplit(url).scheme.lower() in INLINE_SCHEMES


# ---- environment

def browsers_path(env=None):
    env = os.environ if env is None else env
    p = (env.get("PLAYWRIGHT_BROWSERS_PATH") or "").strip()
    if not p:
        raise BrowseError("No browsers folder is chosen. Choose the Playwright browsers folder in AOS Settings "
                          "(Requirements); browse never uses Playwright's default folder.")
    return p


def own_python(env=None):
    """AOS's own Python when this one has no Playwright, else "". A session's "python" is the first on PATH;
    Playwright is installed in the Python that AOS runs on."""
    py = (os.environ if env is None else env).get("AOS_PYTHON") or ""
    if not os.path.isfile(py) or os.path.normcase(py) == os.path.normcase(sys.executable) \
            or importlib.util.find_spec("playwright"):
        return ""
    return py


def load_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise BrowseError("Playwright is not installed for this Python. Install it from the Requirements section "
                          "in AOS Settings.")
    return sync_playwright


def find_axe(cwd=None, env=None):
    env = os.environ if env is None else env
    cands = [os.path.join(cwd or os.getcwd(), "node_modules", "axe-core", "axe.min.js")]
    if env.get("AOS_AXE_PATH"):
        cands.append(env["AOS_AXE_PATH"])
    return next((c for c in cands if os.path.isfile(c)), None)


AXE_HELP = ("axe-core was not found. Add it to the project (npm install --save-dev axe-core) so that "
            "node_modules/axe-core/axe.min.js exists, or set AOS_AXE_PATH to an axe.min.js file. "
            "browse does not download it.")


# ---- steps file

def validate_steps(data):
    """The steps from a parsed JSON file, checked. Raises BrowseError on anything unknown."""
    steps = data.get("steps") if isinstance(data, dict) else data
    if not isinstance(steps, list) or not steps:
        raise BrowseError("The file must hold a list of steps, or {\"steps\": [...]}.")
    if len(steps) > MAX_STEPS:
        raise BrowseError(f"At most {MAX_STEPS} steps.")
    out = []
    for i, st in enumerate(steps, 1):
        if not isinstance(st, dict) or not isinstance(st.get("do"), str):
            raise BrowseError(f"Step {i}: each step is an object with a \"do\" action.")
        act = st["do"]
        if act not in STEP_KEYS:
            raise BrowseError(f"Step {i}: unknown action '{act}'. Allowed: {', '.join(STEP_KEYS)}.")
        need, opt = STEP_KEYS[act]
        extra = set(st) - need - opt - {"do"}
        if extra:
            raise BrowseError(f"Step {i} ({act}): unknown key {', '.join(sorted(extra))}.")
        missing = need - set(st)
        if missing:
            raise BrowseError(f"Step {i} ({act}): missing {', '.join(sorted(missing))}.")
        for k, v in st.items():
            if k == "full":
                if not isinstance(v, bool):
                    raise BrowseError(f"Step {i} ({act}): full must be true or false.")
            elif not isinstance(v, str) or (k != "value" and not v.strip()):
                raise BrowseError(f"Step {i} ({act}): {k} must be a text value.")
        out.append(dict(st))
    return out


# ---- log

def log_path(cwd=None, env=None):
    """.aos/logs/browse.log of the main repository: AOS_BROWSE_LOG when the coordinator sets it, else the
    repository that holds this folder (the main one, also from inside a worktree)."""
    env = os.environ if env is None else env
    if env.get("AOS_BROWSE_LOG"):
        return env["AOS_BROWSE_LOG"]
    try:
        p = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=cwd or os.getcwd(),
                           capture_output=True, text=True, timeout=15)
        common = p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0 or not common:
        return None
    return os.path.join(os.path.dirname(os.path.normpath(common)), ".aos", "logs", "browse.log")


def write_log(rec, cwd=None, env=None):
    path = log_path(cwd, env)
    if not path:
        return
    rec = dict(rec, ts=time.time(), sid=(os.environ if env is None else env).get("AOS_SESSION_ID"))
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


# ---- the browser

class Session:
    """One headless browser page with the safety rules applied, and the things it saw."""

    def __init__(self, pw, viewport, deadline, ports=None):
        self.deadline = deadline
        self.ports = ports
        self.blocked, self.failed, self.errors = [], [], []
        self.browser = pw.chromium.launch(headless=True)
        self.ctx = self.browser.new_context(viewport={"width": viewport[0], "height": viewport[1]},
                                            accept_downloads=False, service_workers="block")
        self.ctx.set_default_timeout(self.remaining_ms())
        self.ctx.set_default_navigation_timeout(self.remaining_ms())
        self.ctx.route("**/*", self._route)
        if hasattr(self.ctx, "route_web_socket"):
            self.ctx.route_web_socket("**/*", self._ws)
        self.page = self.ctx.new_page()
        self.page.on("console", self._console)
        self.page.on("pageerror", lambda e: self.errors.append(f"page error: {str(e)[:300]}"))
        self.page.on("response", self._response)
        self.page.on("requestfailed", self._requestfailed)
        self.page.on("download", lambda d: self._no_download(d))

    def remaining_ms(self):
        left = self.deadline - time.time()
        if left <= 0:
            raise BrowseError("The time limit ran out.")
        return int(left * 1000)

    def _route(self, route):
        url = route.request.url
        if request_allowed(url, self.ports):
            route.continue_()
        else:
            self.blocked.append(f"{route.request.method} {url}")
            route.abort("blockedbyclient")

    def _ws(self, ws):
        if is_local_url(ws.url.replace("ws://", "http://", 1).replace("wss://", "https://", 1), self.ports):
            ws.connect_to_server()
        else:
            self.blocked.append(f"WEBSOCKET {ws.url}")
            ws.close()

    def _console(self, msg):
        if msg.type == "error":
            self.errors.append(f"console error: {msg.text[:300]}")

    def _response(self, resp):
        if resp.status >= 400:
            self.failed.append(f"{resp.request.method} {resp.url} {resp.status}")

    def _requestfailed(self, req):
        if f"{req.method} {req.url}" in self.blocked:
            return
        self.failed.append(f"{req.method} {req.url} failed ({(req.failure or '')[:80]})")

    @staticmethod
    def _no_download(d):
        try:
            d.cancel()
        except Exception:
            pass

    def goto(self, url, wait=None):
        self.ctx.set_default_timeout(self.remaining_ms())
        self.page.goto(url, wait_until="load", timeout=self.remaining_ms())
        if wait:
            self.page.wait_for_selector(wait, timeout=self.remaining_ms())

    def close(self):
        try:
            self.browser.close()
        except Exception:
            pass


def parse_viewport(text):
    m = re.fullmatch(r"(\d{2,5})x(\d{2,5})", text or "")
    if not m:
        raise BrowseError(f"--viewport must look like 1280x800, not '{text}'.")
    w, h = int(m.group(1)), int(m.group(2))
    if not (100 <= w <= 4000 and 100 <= h <= 4000):
        raise BrowseError("--viewport sides must be between 100 and 4000.")
    return w, h


def evidence_path(name, cwd=None):
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", name or "").strip("-.")[:80] or time.strftime("shot-%Y%m%d-%H%M%S")
    d = os.path.join(cwd or os.getcwd(), EVIDENCE)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, stem + ".png")


def keep_older(path, folder=None, name=None):
    """Move a picture whose name is about to be reused to <folder>/older/<name>.v<n>.<ext>, so the new one does
    not overwrite it. The plain name always holds the newest picture."""
    if not os.path.isfile(path):
        return
    stem, ext = os.path.splitext(name or os.path.basename(path))
    old = os.path.join(folder or os.path.dirname(path), OLDER)
    os.makedirs(old, exist_ok=True)
    n = 1
    while os.path.exists(os.path.join(old, f"{stem}.v{n}{ext}")):
        n += 1
    shutil.move(path, os.path.join(old, f"{stem}.v{n}{ext}"))


def save_shot(s, name, full=False):
    path = evidence_path(name)
    keep_older(path)
    s.page.screenshot(path=path, full_page=full)
    return path, os.path.getsize(path)


def print_lists(s):
    for b in s.blocked:
        print(f"BLOCKED (not local): {b}")


def cmd_shot(s, a, url):
    s.goto(url, a.wait)
    if a.settle:
        s.page.wait_for_timeout(min(max(a.settle, 0), 10) * 1000)
    name = a.name or re.sub(r"[^A-Za-z0-9]+", "-", urlsplit(url).path).strip("-") or "page"
    path, size = save_shot(s, name, a.full)
    print(f"Saved {path} ({size} bytes)")
    print_lists(s)
    return 0


def cmd_console(s, a, url):
    s.goto(url)
    time.sleep(0.3)                                  # late errors from scripts that run after load
    for e in s.errors:
        print(e)
    for f in s.failed:
        print(f"failed request: {f}")
    print_lists(s)
    n = len(s.errors) + len(s.failed)
    print(f"{n} problem(s)." if n else "No console errors or failed requests.")
    return 1 if n else 0


def cmd_a11y(s, a, url):
    axe = find_axe()
    if not axe:
        raise AxeMissing(AXE_HELP)
    s.goto(url)
    s.page.add_script_tag(content=open(axe, encoding="utf-8").read())
    res = s.page.evaluate("() => axe.run()")
    vio = res.get("violations") or []
    order = ["critical", "serious", "moderate", "minor"]
    for imp in order + sorted({v.get("impact") or "unknown" for v in vio} - set(order)):
        group = [v for v in vio if (v.get("impact") or "unknown") == imp]
        if not group:
            continue
        print(f"{imp.upper()} ({len(group)}):")
        for v in group:
            nodes = v.get("nodes") or []
            first = (nodes[0].get("target") or [""])[0] if nodes else ""
            print(f"  {v.get('id')}: {v.get('help')} - {len(nodes)} element(s), first {first}")
    print_lists(s)
    print(f"{len(vio)} violation(s)." if vio else "No accessibility violations found by axe-core.")
    return 1 if vio else 0


class AxeMissing(BrowseError):
    pass


def cmd_run(s, steps, port, ports=None):
    for i, st in enumerate(steps, 1):
        act = st["do"]
        s.ctx.set_default_timeout(s.remaining_ms())
        if act == "goto":
            s.goto(resolve_url(st["url"], port, ports))
        elif act == "click":
            s.page.click(st["selector"], timeout=s.remaining_ms())
        elif act == "fill":
            s.page.fill(st["selector"], st["value"], timeout=s.remaining_ms())
        elif act == "press":
            if st.get("selector"):
                s.page.press(st["selector"], st["key"], timeout=s.remaining_ms())
            else:
                s.page.keyboard.press(st["key"])
        elif act == "wait_for":
            s.page.wait_for_selector(st["selector"], timeout=s.remaining_ms())
        elif act == "shot":
            path, size = save_shot(s, st.get("name") or f"step-{i}", bool(st.get("full")))
            print(f"Step {i} shot: {path} ({size} bytes)")
            continue
        print(f"Step {i} {act}: ok")
    print_lists(s)
    return 0


def _watchdog(seconds):
    def kill():
        print(f"browse: the time limit of {seconds} seconds ran out; stopped.")
        sys.stdout.flush()
        os._exit(2)
    t = threading.Timer(seconds + 5, kill)
    t.daemon = True
    t.start()
    return t


def _closing(code, log):
    """End with the result after 5 seconds when the browser is still closing."""
    def leave():
        log()
        sys.stdout.flush()
        os._exit(code)
    t = threading.Timer(5, leave)
    t.daemon = True
    t.start()
    return t


def main(argv=None):
    ap = argparse.ArgumentParser(prog="browse", description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", help="the app's port (else AOS_PORT, else PORT)")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="seconds for the whole call (default 60)")
    # The same two options are accepted after the command too.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--port", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    common.add_argument("--timeout", type=float, default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sh = sub.add_parser("shot", parents=[common], help="save a screenshot as evidence")
    sh.add_argument("target")
    sh.add_argument("--viewport", default="1280x800")
    sh.add_argument("--full", action="store_true", help="the whole page, not just the viewport")
    sh.add_argument("--wait", help="a CSS selector to wait for first")
    sh.add_argument("--settle", type=float, default=0, help="seconds to let the page finish drawing (at most 10)")
    sh.add_argument("--name", help="file name without extension")
    co = sub.add_parser("console", parents=[common], help="console errors and failed requests")
    co.add_argument("target")
    ax = sub.add_parser("a11y", parents=[common], help="axe-core accessibility violations")
    ax.add_argument("target")
    rn = sub.add_parser("run", parents=[common], help="a short scripted flow from a JSON file")
    rn.add_argument("script")
    rn.add_argument("--viewport", default="1280x800")
    a = ap.parse_args(argv)
    started = time.time()
    route = getattr(a, "target", None) or getattr(a, "script", "")
    code, result = 2, "error"
    watchdog = None
    try:
        if a.timeout <= 0:
            raise BrowseError("--timeout must be above 0.")
        port, ports = port_policy(a.port)
        steps = None
        if a.cmd == "run":
            try:
                if a.script.lstrip()[:1] in ("[", "{"):
                    steps = validate_steps(json.loads(a.script))
                else:
                    with open(a.script, encoding="utf-8") as f:
                        steps = validate_steps(json.load(f))
            except OSError as e:
                raise BrowseError(f"Cannot read {a.script}: {e}. The steps can also be given as they are, in single "
                                  """quotes: run '[{"do": "goto", "url": "/"}, {"do": "shot", "name": "x"}]'.""")
            except ValueError as e:
                raise BrowseError(f"{a.script} is not valid JSON: {e}")
            if steps[0]["do"] != "goto":
                raise BrowseError("The first step must be a goto.")
            for st in steps:
                if st["do"] == "goto":
                    resolve_url(st["url"], port, ports)       # refuse a bad address before any browser starts
            url = None
        else:
            url = resolve_url(a.target, port, ports)
        viewport = parse_viewport(getattr(a, "viewport", "1280x800"))
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = browsers_path()
        sync_playwright = load_playwright()
        if a.cmd == "a11y" and not find_axe():
            raise AxeMissing(AXE_HELP)
        watchdog = _watchdog(a.timeout)
        with sync_playwright() as pw:
            s = Session(pw, viewport, started + a.timeout, ports)
            try:
                if a.cmd == "shot":
                    code = cmd_shot(s, a, url)
                elif a.cmd == "console":
                    code = cmd_console(s, a, url)
                elif a.cmd == "a11y":
                    code = cmd_a11y(s, a, url)
                else:
                    code = cmd_run(s, steps, port, ports)
            finally:
                if watchdog and code != 2:       # the work is done: a browser slow to close does not undo it
                    watchdog.cancel()
                    watchdog = _closing(code, lambda: write_log({
                        "cmd": a.cmd, "route": route[:200], "result": "ok" if code == 0 else "problems", "exit": code,
                        "seconds": round(time.time() - started, 1)}))
                s.close()
        result = "ok" if code == 0 else "problems"
    except BrowseError as e:
        print(f"browse: {e}")
        code, result = 2, str(e)[:200]
    except Exception as e:                                    # a browser or page failure, reported plainly
        msg = str(e).strip().splitlines()[0][:300] if str(e).strip() else type(e).__name__
        print(f"browse: {msg}")
        code, result = 2, msg
    finally:
        if watchdog:
            watchdog.cancel()
    write_log({"cmd": a.cmd, "route": str(route or "")[:200], "result": result, "exit": code,
               "seconds": round(time.time() - started, 1)})
    return code


if __name__ == "__main__":
    if own_python():
        sys.exit(subprocess.call([own_python(), "-X", "utf8", os.path.abspath(__file__), *sys.argv[1:]]))
    sys.exit(main())
