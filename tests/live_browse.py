"""browse.py against a real headless browser and a small local page. Needs Playwright and a browsers folder:
set PLAYWRIGHT_BROWSERS_PATH to the folder chosen in AOS Settings. Skips with a message otherwise.
Run: python tests/live_browse.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import http.server
import io
import json
import os
import socket
import sys
import threading
from contextlib import redirect_stdout

from tool_skip import have

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "live_browse")

PAGE = """<!doctype html><html lang="en"><head><title>t</title></head><body>
<h1>Hello</h1><input id="name"><button id="go" onclick="document.getElementById('out').textContent='Hi '+document.getElementById('name').value">Go</button>
<p id="out"></p><img src="http://example.com/x.png" alt="x"><img src="http://127.0.0.1:@OTHER@/other.png" alt="o">
<script>console.error("planted error")</script></body></html>"""


OTHER_PORT = 0
SEEN_OTHER = []


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/missing"):
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE.replace("@OTHER@", str(OTHER_PORT)).encode())

    def log_message(self, *a):
        pass


def main():
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        print("SKIP: Playwright is not installed for this Python.")
        return 0
    if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        print("SKIP: PLAYWRIGHT_BROWSERS_PATH is not set (choose the folder in AOS Settings).")
        return 0
    bdir = os.environ["PLAYWRIGHT_BROWSERS_PATH"]
    if not have("Playwright chromium", os.path.isdir(bdir) and any(n.startswith("chromium") for n in os.listdir(bdir))):
        return 0
    from aos import browse
    os.makedirs(WORK, exist_ok=True)
    os.chdir(WORK)
    os.environ["AOS_BROWSE_LOG"] = os.path.join(WORK, "browse.log")
    for k in ("AOS_PORT", "PORT"):
        os.environ.pop(k, None)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    global OTHER_PORT
    s2 = socket.socket()
    s2.bind(("127.0.0.1", 0))
    OTHER_PORT = s2.getsockname()[1]
    s2.close()

    class Other(http.server.BaseHTTPRequestHandler):             # a second local server: not the session's
        def do_GET(self):
            SEEN_OTHER.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass
    other = http.server.ThreadingHTTPServer(("127.0.0.1", OTHER_PORT), Other)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def run(*argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = browse.main(list(argv) + ["--port", str(port)])
        return code, buf.getvalue()

    try:
        code, out = run("shot", "/", "--name", "home")
        assert code == 0 and "home.png" in out, out
        path = os.path.join(WORK, ".aos-scratch", "evidence", "home.png")
        assert os.path.getsize(path) > 500
        assert "BLOCKED (not local): GET http://example.com/x.png" in out, out   # the external image
        assert f"BLOCKED (not local): GET http://127.0.0.1:{OTHER_PORT}/other.png" in out, out
        assert not SEEN_OTHER, SEEN_OTHER                                        # it never reached that server
        code, out = run("console", "/")
        assert code == 1 and "planted error" in out and "BLOCKED" in out, out
        code, out = run("console", "/missing")
        assert code == 1 and "404" in out, out
        flow = os.path.join(WORK, "flow.json")
        json.dump([{"do": "goto", "url": "/"}, {"do": "fill", "selector": "#name", "value": "Ada"},
                   {"do": "click", "selector": "#go"}, {"do": "wait_for", "selector": "#out:not(:empty)"},
                   {"do": "shot", "name": "flow-end"}], open(flow, "w"))
        code, out = run("run", flow)
        assert code == 0 and "flow-end.png" in out, out
        assert os.path.isfile(os.path.join(WORK, ".aos-scratch", "evidence", "flow-end.png"))
        code, out = run("shot", "http://example.com/")
        assert code == 2 and "Refused" in out, out
        print("live_browse: all passed")
        return 0
    finally:
        srv.shutdown()
        other.shutdown()


if __name__ == "__main__":
    sys.exit(main())
