"""The Jira settings routes and the dashboard's ticket links: GET never returns the token, POST keeps a saved
token when the field is left empty, clear_token removes it, a non-https site is refused, the Test route
reaches tests/fake_jira.py (through AOS_JIRA_API) and reports a 401 as signed out, and index.html escapes
ticket keys and URLs. Runs the real handler on a free port, against a temporary settings file."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import http.client
import json
import os
import shutil
import socket
import sys
import threading
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import aos.server as server  # noqa: E402
import fake_jira  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "jira-ui")
if os.path.exists(WORK):
    shutil.rmtree(WORK)
os.makedirs(WORK)
SAVED_TOKEN = "saved-token-AAAA-1111"
os.environ.pop("AOS_JIRA_TOKEN", None)


class FakeApp:
    """Stands in for App: settings in memory, _save writes the temporary settings file (never the real one)."""

    def __init__(self):
        self.settings = {"open": [], "recent": [], "away": False}
        self.file = os.path.join(WORK, "app.json")
        self.engine = None

    def get(self, repo):
        return self.engine


    def summary(self):
        return {"repos": [], "hardware": {}}

    def dev_status(self):
        return None

    def _save(self):
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, indent=2)


class StubEngine:
    """An engine that has dismiss_jira_auth (J2 adds it to the real engine)."""

    def __init__(self):
        self.dismissed = 0

    def dismiss_jira_auth(self):
        self.dismissed += 1


class NoDismissEngine:
    """An engine from before J2: no dismiss_jira_auth method."""


def start(app):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), server.make_handler(app, port))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def request(port, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    headers = {"X-AOS-Token": server.TOKEN}
    data = None
    if body is not None:
        data = json.dumps(body)
        headers["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=headers)
    r = conn.getresponse()
    raw = r.read()
    conn.close()
    text = raw.decode("utf-8")
    return r.status, text, (json.loads(text) if text[:1] == "{" else {})


app = FakeApp()
app.settings["jira"] = {"use": True, "base_url": "https://example.atlassian.net", "email": "me@example.com", "token": SAVED_TOKEN}
httpd, port = start(app)
try:
    # 1. GET returns the flags, never the token.
    status, raw, st = request(port, "GET", "/api/jira")
    assert status == 200, status
    assert SAVED_TOKEN not in raw, "GET /api/jira returned the token"
    assert st == {"use": True, "base_url": "https://example.atlassian.net", "email": "me@example.com", "token_set": True,
                  "token_from_env": False, "source": "api", "mcp_server": "", "mcp_defined": False}, st
    print("GET never returns the token: ok")

    # 2. POST with an empty token keeps the saved one.
    status, raw, st = request(port, "POST", "/api/jira", {"base_url": "https://example.atlassian.net/",
                                                          "email": "new@example.com", "token": ""})
    assert status == 200, (status, raw)
    assert SAVED_TOKEN not in raw
    assert app.settings["jira"]["token"] == SAVED_TOKEN, "an empty token replaced the saved one"
    assert app.settings["jira"]["base_url"] == "https://example.atlassian.net", "trailing slash not normalized"
    assert st["token_set"] is True and st["email"] == "new@example.com"
    with open(app.file, encoding="utf-8") as f:
        assert SAVED_TOKEN in f.read()           # saved to the settings file, in the app's own key
    print("empty token keeps the saved one: ok")

    # 3. A new token replaces it; it is never echoed.
    status, raw, st = request(port, "POST", "/api/jira", {"base_url": "https://example.atlassian.net",
                                                          "email": "new@example.com", "token": "  fresh-token-BBBB  "})
    assert status == 200 and "fresh-token-BBBB" not in raw
    assert app.settings["jira"]["token"] == "fresh-token-BBBB"

    # 4. clear_token removes it.
    status, raw, st = request(port, "POST", "/api/jira", {"base_url": "https://example.atlassian.net",
                                                          "email": "new@example.com", "clear_token": True})
    assert status == 200 and st["token_set"] is False, st
    assert app.settings["jira"]["token"] == ""
    print("clear_token removes the token: ok")

    # 5. A site that is not https, or has no host, is refused in plain words; nothing is saved.
    app.settings["jira"]["token"] = SAVED_TOKEN
    for bad in ("http://example.atlassian.net", "example.atlassian.net", "https://", "ftp://x.example"):
        status, raw, st = request(port, "POST", "/api/jira", {"base_url": bad, "email": "a@b.c", "token": "x"})
        assert status == 400, (bad, status, raw)
        assert "https://" in st["error"], st
    assert app.settings["jira"]["base_url"] == "https://example.atlassian.net", "a refused site was saved"
    assert app.settings["jira"]["token"] == SAVED_TOKEN, "a refused save changed the token"
    print("non-https site refused: ok")

    # 6. Test: the saved settings reach the fake Jira site (AOS_JIRA_API) and the account's name comes back.
    fj_srv, fj_base = fake_jira.start()
    os.environ["AOS_JIRA_API"] = fj_base
    try:
        app.settings["jira"] = {"use": True, "base_url": "https://example.atlassian.net", "email": fake_jira.EMAIL,
                                "token": fake_jira.TOKEN}
        status, raw, res = request(port, "POST", "/api/jira/test")
        assert status == 200, (status, raw)
        assert res == {"ok": True, "name": "Test Tester"}, res
        assert fake_jira.TOKEN not in raw
        print("test connects: ok")

        # 7. A wrong token is refused by the site: signed out (401).
        app.settings["jira"]["token"] = "not-the-token"
        status, raw, res = request(port, "POST", "/api/jira/test")
        assert status == 200 and res == {"ok": False, "reason": "signed out (401)"}, res
        assert "not-the-token" not in raw
        print("test 401 reported as signed out: ok")

        # 8. Nothing set: not set up, and no request is made.
        app.settings["jira"] = {"use": True, "base_url": "", "email": "", "token": ""}
        os.environ.pop("AOS_JIRA_TOKEN", None)
        n = len(fake_jira.REQUESTS)
        status, raw, res = request(port, "POST", "/api/jira/test")
        assert res == {"ok": False, "reason": "not set up"}, res
        assert len(fake_jira.REQUESTS) == n, "a request was sent with nothing set up"
        # 8b. Use Jira off: Test does nothing, even with everything set and a good token.
        app.settings["jira"] = {"use": False, "base_url": "https://example.atlassian.net", "email": fake_jira.EMAIL,
                                "token": fake_jira.TOKEN}
        n = len(fake_jira.REQUESTS)
        status, raw, res = request(port, "POST", "/api/jira/test")
        assert status == 200 and res["ok"] is False and "off" in res["reason"], res
        assert len(fake_jira.REQUESTS) == n, "Test sent a request with Use Jira off"
        print("use off: test does nothing: ok")
    finally:
        fj_srv.shutdown()
        os.environ.pop("AOS_JIRA_API", None)
    # 10. A changed host drops the saved token unless a new one is given, and the page is told why.
    app.settings["jira"] = {"use": True, "base_url": "https://example.atlassian.net", "email": "me@example.com", "token": SAVED_TOKEN}
    status, raw, st = request(port, "POST", "/api/jira", {"base_url": "https://exmple.atlassian.net",
                                                          "email": "me@example.com", "token": ""})
    assert status == 200 and st["token_set"] is False, st
    assert app.settings["jira"]["token"] == "", "the saved token went to a changed host"
    assert st.get("note") == "Token removed because the site changed; paste it again.", st
    assert SAVED_TOKEN not in raw
    app.settings["jira"].update(base_url="https://example.atlassian.net", token=SAVED_TOKEN)  # same host, other case: kept, no note
    status, raw, st = request(port, "POST", "/api/jira", {"base_url": "https://EXAMPLE.atlassian.net",
                                                          "email": "me@example.com", "token": ""})
    assert st["token_set"] is True and "note" not in st, st
    status, raw, st = request(port, "POST", "/api/jira", {"base_url": "https://other.atlassian.net",
                                                          "email": "me@example.com", "token": "new-tok-CCCC"})
    assert app.settings["jira"]["token"] == "new-tok-CCCC" and "note" not in st, st
    print("changed site drops the saved token: ok")

    # 11. Dismiss: the engine's method is called; with no such method the route answers ok false.
    app.engine = StubEngine()
    status, raw, res = request(port, "POST", "/api/jira/dismiss", {})
    assert status == 200 and res == {"ok": True} and app.engine.dismissed == 1, res
    app.engine = NoDismissEngine()
    status, raw, res = request(port, "POST", "/api/jira/dismiss", {})
    assert status == 200 and res == {"ok": False}, res
    print("dismiss route: ok with and without the engine method")

    # 12. The switch: saved, returned, kept by later saves; no site is needed to turn it on or off.
    app.settings["jira"] = {"base_url": "", "email": "", "token": ""}
    status, raw, st = request(port, "GET", "/api/jira")
    assert st["use"] is False, st
    status, raw, st = request(port, "POST", "/api/jira", {"use": True})
    assert status == 200 and st["use"] is True and app.settings["jira"]["use"] is True, (status, raw)
    with open(app.file, encoding="utf-8") as f:
        assert json.load(f)["jira"]["use"] is True
    status, raw, st = request(port, "POST", "/api/jira", {"base_url": "https://example.atlassian.net", "email": "a@b.c", "token": "tok-DDDD"})
    assert status == 200 and st["use"] is True and app.settings["jira"]["token"] == "tok-DDDD", "a connection save lost the switch"
    status, raw, st = request(port, "POST", "/api/jira", {"use": False})
    assert st["use"] is False and app.settings["jira"]["base_url"] == "https://example.atlassian.net" \
        and app.settings["jira"]["token"] == "tok-DDDD", "turning the switch off lost the connection"
    status, raw, st = request(port, "POST", "/api/jira", {"use": "yes"})
    assert st["use"] is False, "a non-bool use changed the switch"
    status, raw, st = request(port, "POST", "/api/jira", {"base_url": "", "email": "", "clear_token": True})
    assert status == 200 and st["token_set"] is False, (status, raw)
    status, raw, st = request(port, "POST", "/api/jira", {"base_url": "", "email": "", "token": "x"})
    assert status == 400, "a token was saved with no site"
    print("use switch saved and returned, no site needed: ok")

    # 13. source and mcp_defined come from the repo's config and a fake ~/.claude.json; never the definition.
    HOME = os.path.join(WORK, "home")
    os.makedirs(HOME)
    os.environ["HOME"] = os.environ["USERPROFILE"] = HOME
    SECRET_URL = "https://mcp.example.invalid/secret-path-ZZZ"

    class _Cfg:
        def __init__(self, jira):
            self.data = {"jira": jira}
            self.dir = os.path.join(WORK, "aos")

        def __getitem__(self, k):
            return {}

    class RepoEngine:
        repo = os.path.join(WORK, "repo")

        def __init__(self, jira):
            self.cfg = _Cfg(jira)
    os.makedirs(RepoEngine.repo)
    app.engine = RepoEngine({"source": "mcp", "mcp_server": "atlassian"})
    app.settings["jira"] = {"use": True, "base_url": "", "email": "", "token": ""}
    with open(os.path.join(HOME, ".claude.json"), "w", encoding="utf-8") as f:
        json.dump({"mcpServers": {"atlassian": {"type": "http", "url": SECRET_URL}}}, f)
    status, raw, st = request(port, "GET", "/api/jira?repo=r")
    assert st["source"] == "mcp" and st["mcp_server"] == "atlassian" and st["mcp_defined"] is True, st
    assert SECRET_URL not in raw and "secret-path" not in raw, "the server definition was returned"
    with open(os.path.join(HOME, ".claude.json"), "w", encoding="utf-8") as f:
        json.dump({"mcpServers": {"other": {"type": "http", "url": SECRET_URL}}}, f)
    status, raw, st = request(port, "GET", "/api/jira?repo=r")
    assert st["mcp_defined"] is False and SECRET_URL not in raw, st
    os.remove(os.path.join(HOME, ".claude.json"))
    status, raw, st = request(port, "GET", "/api/jira?repo=r")
    assert st["mcp_defined"] is False, st
    app.engine = RepoEngine({"source": "api"})
    status, raw, st = request(port, "GET", "/api/jira?repo=r")
    assert st["source"] == "api" and st["mcp_defined"] is False, st
    app.settings["jira"]["use"] = False
    app.engine = RepoEngine({"source": "mcp"})
    with open(os.path.join(HOME, ".claude.json"), "w", encoding="utf-8") as f:
        json.dump({"mcpServers": {"atlassian": {"type": "http", "url": SECRET_URL}}}, f)
    status, raw, st = request(port, "GET", "/api/jira?repo=r")
    assert st["use"] is False and st["mcp_defined"] is False, "~/.claude.json was read with Use Jira off"
    print("source and mcp_defined, never the definition: ok")

    # 14. Test with source mcp uses the MCP tracker; with use off no session starts.
    RAN = []
    import aos.trackers.jira_mcp as jm
    real_check = jm.JiraMcpTracker.check
    jm.JiraMcpTracker.check = lambda self: RAN.append(self.project["mcp_server"]) or {"ok": True, "name": "Fake Site"}
    try:
        status, raw, res = request(port, "POST", "/api/jira/test?repo=r")
        assert res["ok"] is False and RAN == [], (res, RAN)
        app.settings["jira"]["use"] = True
        status, raw, res = request(port, "POST", "/api/jira/test?repo=r")
        assert res == {"ok": True, "name": "Fake Site"} and RAN == ["atlassian"], (res, RAN)
        app.engine = RepoEngine({"source": "api"})
        RAN.clear()
        status, raw, res = request(port, "POST", "/api/jira/test?repo=r")
        assert RAN == [] and res == {"ok": False, "reason": "not set up"}, (res, RAN)
    finally:
        jm.JiraMcpTracker.check = real_check
    print("test route picks the MCP check for source mcp: ok")

    # 15. The Jira Save also saves the repo's source, server, model and timeout; only those, and not from a stale page.
    from aos.config import StaleConfig

    class _SaveCfg(_Cfg):
        def __init__(self, data):
            self.data, self.dir, self.saves = data, os.path.join(WORK, "aos"), 0

        @property
        def rev(self):
            return f"rev-{self.saves}"

        def update(self, new, base_rev=None):
            if base_rev is not None and base_rev != self.rev:
                raise StaleConfig("stale")
            self.data, self.saves = new, self.saves + 1

    app.engine = RepoEngine({})
    app.engine.cfg = _SaveCfg({"test_command": "pytest", "jira": {"enabled": True, "project_keys": ["ABC"], "source": "api"}})
    proj = {"source": "mcp", "mcp_server": "my-srv", "mcp_model": "", "mcp_timeout_s": 90, "enabled": False,
            "project_keys": ["ZZZ"]}
    status, raw, st = request(port, "POST", "/api/jira?repo=r",
                              {"base_url": "", "email": "", "token": "", "project": proj, "_base_rev": "rev-0"})
    saved = app.engine.cfg.data
    assert status == 200 and st["config_rev"] == "rev-1" and st["source"] == "mcp" and st["mcp_server"] == "my-srv", st
    assert saved["jira"] == {"enabled": True, "project_keys": ["ABC"], "source": "mcp", "mcp_server": "my-srv",
                             "mcp_model": "", "mcp_timeout_s": 90}, saved
    assert saved["test_command"] == "pytest", "the rest of the config was not kept"
    status, raw, st = request(port, "POST", "/api/jira?repo=r",
                              {"base_url": "", "email": "stale@example.invalid", "token": "",
                               "project": dict(proj, source="api"), "_base_rev": "rev-0"})
    assert status == 400 and app.engine.cfg.data["jira"]["source"] == "mcp", (status, raw)
    assert app.settings["jira"]["email"] != "stale@example.invalid", "a stale save changed the app settings"
    status, raw, st = request(port, "POST", "/api/jira", {"base_url": "", "email": "", "token": "", "project": proj})
    assert status == 400 and "open a repository" in raw, (status, raw)
    print("jira save writes the repo's source and server, refuses a stale page: ok")
finally:
    httpd.shutdown()

# 9. The dashboard escapes ticket keys and URLs, and only http and https addresses become links.
page = open(os.path.join(os.path.dirname(HERE), "aos", "static", "index.html"), encoding="utf-8").read()
start_i = page.index("function ticketLinks(i)")
body = page[start_i:page.index("function renderWork(", start_i)]
assert "esc(t.key)" in body and "esc(url)" in body, "ticket keys or urls are not escaped"
assert "innerHTML" not in body, "ticketLinks writes raw HTML"
assert 'rel="noopener noreferrer"' in body and 'target="_blank"' in body
assert "/^https?:\\/\\//i.test(url)" in body, "only http and https urls may become links"
assert "${ticketLinks(i)}" in page, "item titles do not show ticket links"
print("index.html escapes ticket keys and urls: ok")
jira_js = page[page.index("let jiraSt = {}"):page.index("document.querySelector('nav button[data-tab=\"settings\"]').addEventListener(\"click\", () => { tgRender()")]
assert 'id="jiraUse"' in page and "Off: AOS never looks for Jira tickets and never asks about Jira." in page
assert "mcp_tools" not in page[page.index('id="jiraBody"'):page.index('id="jiraBody"') + 9000].replace("jiraMcpTools", ""), "mcp_tools is an input"
assert "mcp_tools" not in jira_js.split("function jiraProjectSave")[1], "the page saves mcp_tools"
assert "On: AOS looks for tickets named in goals." in jira_js and "Off: AOS never looks" in page, "the caption does not follow the box"
assert "$(\"#jiraBody\").hidden = !on" in jira_js, "the other Jira controls are not hidden when off"
print("settings page: switch, hidden body, read-only tools: ok")

# The server-name status says "Not found" only after a real check: the saved source is mcp and the name is saved.
found_js = jira_js[jira_js.index("const checked ="):jira_js.index('$("#jiraMcpTools")')]
assert 'const checked = jiraSt.source === "mcp" && srv === jiraSt.mcp_server;' in found_js, found_js
assert found_js.index("!checked ?") < found_js.index("Not found:"), "Not found is shown without a check"
assert "Press Save to check this name." in found_js
print("settings page: server status only after a check: ok")

save_js = jira_js[jira_js.index('$("#jiraSave").onclick'):jira_js.index('$("#jiraTest").onclick')]
assert "project: jiraConnectionFields(), _base_rev: cfgRev" in save_js and "if (cfgLoaded)" in save_js, save_js
assert "cfgRev = st.config_rev" in save_js, "the project form's Save would be refused after a Jira Save"
assert "...jiraConnectionFields()" in jira_js.split("function jiraProjectSave")[1], "the two Saves write different fields"
print("settings page: jira save sends the source with the config revision: ok")

shutil.rmtree(WORK, ignore_errors=True)
print("test_jira_ui: all ok")
