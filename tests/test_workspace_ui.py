"""Workspace endpoints through the server handler, real repositories, and the page's wiring.
Run: python tests/test_workspace_ui.py"""
import isolate  # noqa: F401  (first)
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "workspace-ui-test")
def force(fn, path, _):
    os.chmod(path, 0o700)     # git's read-only object files
    fn(path)


if os.path.isdir(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")
import aos.app as appmod  # noqa: E402
from aos import server  # noqa: E402


def make_repo(name):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
    run("git", "init", "-q", "-b", "trunk")
    open(os.path.join(repo, "a.py"), "w").write("# x\n")
    run("git", "add", "-A")
    run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


app = appmod.App()
httpd = server.ExclusiveServer(("127.0.0.1", 0), server.make_handler(app, 0))
port = httpd.server_address[1]
httpd.RequestHandlerClass = server.make_handler(app, port)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
HDR = {"X-AOS-Token": server.TOKEN, "Content-Type": "application/json"}


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=HDR, method=method, data=data)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def get_ws(folder):
    return call("GET", "/api/workspace?folder=" + urllib.parse.quote(folder))


def page_scripts():
    html = open(os.path.join(ROOT, "aos", "static", "index.html"), encoding="utf-8").read()
    return re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S), html


try:
    r1 = make_repo("api")
    r2 = make_repo("docs")
    ws = os.path.join(WORK, "ws")
    members = [{"path": r1, "role": "api"}, {"path": r2, "role": "docs", "reference": True}]

    # Create opens the workspace, and its working member opens with it
    code, body = call("POST", "/api/workspaces/create", {"folder": ws, "name": "Shop", "members": members})
    assert code == 200 and body["folder"] == os.path.abspath(ws), (code, body)
    code, st = get_ws(ws)
    assert code == 200 and st["name"] == "Shop" and st["trusted"] is True and st["local_mode"] is False, st
    by_path = {m["path"]: m for m in st["members"]}
    assert by_path[r1]["open"] is True and by_path[r1]["reference"] is False, by_path
    assert by_path[r2]["open"] is False and by_path[r2]["reference"] is True, by_path
    # A new repository asks its first-run questions; each one names the member it belongs to
    assert st["items"] == [] and st["needs_you"], st
    assert all(n["member"] == r1 for n in st["needs_you"]), st["needs_you"]

    # The summary carries the open workspace for the picker
    code, summary = call("GET", "/api/app")
    assert code == 200 and [w["folder"] for w in summary["workspaces"]] == [os.path.abspath(ws)], summary["workspaces"]
    assert summary["workspaces"][0]["name"] == "Shop" and summary["workspaces"][0]["trusted"] is True

    # Creating over an existing workspace, and a bad member, are refused with the reason
    code, body = call("POST", "/api/workspaces/create", {"folder": ws, "name": "Again", "members": []})
    assert code == 400 and "already holds a workspace" in body["error"], (code, body)
    code, body = call("POST", "/api/workspaces/create", {"folder": os.path.join(WORK, "bad"), "name": "Bad",
                                                         "members": [{"path": os.path.join(WORK, "nope")}]})
    assert code == 400 and ("not a git repository" in body["error"] or "must be absolute" in body["error"]), (code, body)

    # Local Mode for all working members, through the engine's config update
    code, body = call("POST", "/api/workspaces/local_mode", {"folder": ws, "on": True})
    assert code == 200, (code, body)
    assert app.get(r1).cfg["local_mode"] is True
    code, st = get_ws(ws)
    assert st["local_mode"] is True
    code, body = call("POST", "/api/workspaces/local_mode", {"folder": ws, "on": False})
    assert code == 200 and app.get(r1).cfg["local_mode"] is False

    # Close, then reopen the folder
    code, body = call("POST", "/api/workspaces/close", {"folder": ws})
    assert code == 200 and body == {"ok": True}, (code, body)
    code, summary = call("GET", "/api/app")
    assert summary["workspaces"] == [], summary["workspaces"]
    code, body = get_ws(ws)
    assert code == 400 and "not open" in body["error"], (code, body)
    code, body = call("POST", "/api/workspaces/open", {"folder": ws})
    assert code == 200 and body["folder"] == os.path.abspath(ws), (code, body)

    # A changed workspace file is untrusted: it loads, opens no member, and Trust opens them
    code, _ = call("POST", "/api/workspaces/close", {"folder": ws})
    assert code == 200
    path = os.path.join(ws, "workspace.json")
    data = json.load(open(path, encoding="utf-8"))
    data["name"] = "Shop 2"
    open(path, "w", encoding="utf-8").write(json.dumps(data))
    code, body = call("POST", "/api/workspaces/open", {"folder": ws})
    assert code == 200, (code, body)
    code, st = get_ws(ws)
    assert st["trusted"] is False and st["name"] == "Shop 2", st
    assert not any(m["open"] for m in st["members"] if not m["reference"]), st["members"]
    code, body = call("POST", "/api/workspaces/trust", {"folder": ws})
    assert code == 200, (code, body)
    code, st = get_ws(ws)
    assert st["trusted"] is True
    assert any(m["open"] for m in st["members"] if m["path"] == r1), st["members"]

    # Unknown folders are refused, not created
    code, body = get_ws(os.path.join(WORK, "missing"))
    assert code == 400, (code, body)

    # The page: each new control and endpoint is wired, and every inline script parses
    scripts, html = page_scripts()
    for needle in ['id="wsView"', 'id="wsOpenBtn"', 'id="wsNewBtn"', 'id="wsNewForm"', 'id="wsCreateBtn"',
                   'id="wsAddMember"', 'id="wsPath"', 'id="wsList"', "/api/workspace?folder=",
                   "/api/workspaces/local_mode", "/api/workspaces/trust", "/api/workspaces/create"]:
        assert needle in html, needle
    node = shutil.which("node")
    if node:
        for i, src in enumerate(scripts):
            f = os.path.join(WORK, f"page-{i}.js")
            open(f, "w", encoding="utf-8").write(src)
            res = subprocess.run([node, "--check", f], capture_output=True, text=True)
            assert res.returncode == 0, (i, res.stderr)
        print(f"node --check: {len(scripts)} inline script(s) parse")
    else:
        print("node not found: script syntax not checked")
    print("test_workspace_ui: ok")
finally:
    httpd.shutdown()
    httpd.server_close()
    app.shutdown()
