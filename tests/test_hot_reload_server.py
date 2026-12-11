"""Dev-mode server pieces: the token kept in the control dir, boot_id and dev in the state, and POST
/api/reload (409 when the app refuses, 200 when it accepts). Runs the real handler on a free port."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import http.client
import json
import os
import shutil
import socket
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import aos.server as server  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "hot-reload-server")
if os.path.exists(WORK):
    shutil.rmtree(WORK)
os.makedirs(WORK)


class FakeEngine:
    def state(self, show_cleared=False):
        return {"sessions": [], "paused": False}


class FakeApp:
    """Stands in for App: begin_reload raises `reload_error` when set, as the real one does unsupervised."""

    def __init__(self, reload_error=None):
        self.reload_error = reload_error
        self.forces = []

    def get(self, repo):
        return FakeEngine()

    def summary(self):
        return {"repos": [], "hardware": {}}

    def dev_status(self):
        return None

    def begin_reload(self, force=False):
        self.forces.append(force)
        if self.reload_error:
            raise ValueError(self.reload_error)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def request(port, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"X-AOS-Token": server.TOKEN}
    data = None
    if body is not None:
        data = json.dumps(body)
        headers["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=headers)
    r = conn.getresponse()
    out = json.loads(r.read() or b"{}")
    conn.close()
    return r.status, out


def start(app):
    port = free_port()
    httpd = server.bind(app, port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


# 1. Token: one file in the control dir, reused by the next load; no dir means a fresh token each time.
d = os.path.join(WORK, "control")
t1 = server.load_token(d)
t2 = server.load_token(d)
assert t1 == t2, "token changed between two loads with the same control dir"
with open(os.path.join(d, "token"), encoding="utf-8") as f:
    assert f.read().strip() == t1, "token file does not hold the token"
assert not os.path.exists(os.path.join(d, "token") + ".tmp"), "temporary token file left behind"
other = server.load_token(os.path.join(WORK, "other"))
assert other != t1, "two control dirs share a token"
assert server.load_token(None) != server.load_token(None), "unsupervised token is not fresh per launch"
print("token: ok")

# 2. The state and the app summary carry boot_id; dev is None when unsupervised.
assert isinstance(server.BOOT_ID, str) and len(server.BOOT_ID) == 16
httpd, port = start(FakeApp())
try:
    status, st = request(port, "GET", "/api/state?repo=x")
    assert status == 200, status
    assert st["boot_id"] == server.BOOT_ID, st.get("boot_id")
    assert "dev" in st and st["dev"] is None, st.get("dev")
    assert "boot_id" in server.VOLATILE and "dev" in server.VOLATILE
    status, app_st = request(port, "GET", "/api/app")
    assert status == 200 and app_st["boot_id"] == server.BOOT_ID
    print("state boot_id: ok")

    # 3. /api/reload: 409 with the app's message when it refuses, 200 when it accepts.
    refuse = FakeApp(reload_error="AOS is not running under the dev supervisor")
    # The handler is built per app, so each case gets its own server.
    httpd2, port2 = start(refuse)
    try:
        status, out = request(port2, "POST", "/api/reload", {"force": True})
        assert status == 409, status
        assert out == {"error": "AOS is not running under the dev supervisor"}, out
        assert refuse.forces == [True]
    finally:
        httpd2.shutdown()
        httpd2.server_close()
    print("reload refused: ok")

    accept = FakeApp()
    httpd3, port3 = start(accept)
    try:
        status, out = request(port3, "POST", "/api/reload", {"force": False})
        assert status == 200 and out == {"ok": True}, (status, out)
        assert accept.forces == [False]
    finally:
        httpd3.shutdown()
        httpd3.server_close()
    print("reload accepted: ok")
finally:
    httpd.shutdown()
    httpd.server_close()

print("ALL PASS test_hot_reload_server")
