"""Local Mode endpoints: routing, the batch number, the error shape, and the page's wiring. No agents, no git.
Run: python tests/test_local_ui.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import re
import sys
import threading
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from aos import server  # noqa: E402


class StubEngine:
    """Records the Local Mode calls. A batch of 99 is refused the way the engine refuses a bad one."""
    def __init__(self):
        self.calls = []

    def _call(self, name, *args):
        self.calls.append((name,) + args)
        if args and args[0] == 99:
            raise ValueError(f"batch 99 is not applied here ({name})")

    def local_revert(self, batch_id):
        self._call("local_revert", batch_id)

    def local_retry(self, batch_id):
        self._call("local_retry", batch_id)

    def local_drop(self, batch_id):
        self._call("local_drop", batch_id)

    def local_done(self):
        self._call("local_done")


class StubApp:
    def __init__(self):
        self.engine = StubEngine()

    def get(self, repo=None):
        return self.engine

    def summary(self):
        return {"ok": True}


app = StubApp()
httpd = server.ExclusiveServer(("127.0.0.1", 0), server.make_handler(app, 0))
port = httpd.server_address[1]
httpd.RequestHandlerClass = server.make_handler(app, port)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
HDR = {"X-AOS-Token": server.TOKEN, "Content-Type": "application/json"}


def post(path, body):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=HDR, method="POST",
                                 data=json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


try:
    # Each endpoint calls its engine method with the batch number and answers ok
    for path, name in [("/api/local/revert", "local_revert"), ("/api/local/retry", "local_retry"),
                       ("/api/local/drop", "local_drop")]:
        app.engine.calls.clear()
        code, body = post(path, {"batch": 7})
        assert code == 200 and body == {"ok": True}, (path, code, body)
        assert app.engine.calls == [(name, 7)], (path, app.engine.calls)

    app.engine.calls.clear()
    code, body = post("/api/local/done", {})
    assert code == 200 and body == {"ok": True} and app.engine.calls == [("local_done",)], (code, body)

    # A number sent as text is still a batch number; a missing or non-number one is refused
    app.engine.calls.clear()
    assert post("/api/local/retry", {"batch": "7"})[0] == 200 and app.engine.calls == [("local_retry", 7)]
    code, body = post("/api/local/drop", {})
    assert code == 400 and "batch" in body["error"] and app.engine.calls == [("local_retry", 7)], (code, body)

    # A refusal from the engine (ValueError) comes back as 400 with its readable message
    code, body = post("/api/local/revert", {"batch": 99})
    assert code == 400 and body == {"error": "batch 99 is not applied here (local_revert)"}, (code, body)

    # The page carries the Local Mode wiring: the four buttons' endpoints and the switch
    page = open(os.path.join(os.path.dirname(HERE), "aos", "static", "index.html"), encoding="utf-8").read()
    assert "`/api/local/${act}`" in page and "\"/api/local/done\"" in page     # localAct() and localDone()
    for act in ["revert", "retry", "drop"]:
        assert f"localAct(${{b.batch}}, '{act}')" in page or f"localAct(${{e.batch}}, '{act}')" in page, act
    assert 'id="localMode"' in page and "c.local_mode = $(\"#localMode\").checked" in page
    assert "Local Mode: nothing is committed." in page and "function renderLocal()" in page
    # The summary stays while batches exist with the setting off (the banner follows the setting only)
    assert '$("#localPanel").style.display = on || batches.length' in page
    # No emoji in the new page text: nothing above U+2000 except the punctuation the page already used
    assert not re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", page)
finally:
    httpd.shutdown()
    httpd.server_close()
print("OK")
