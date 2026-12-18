"""Workspace totals in Reports: two members with known figures, the sums and the per-member breakdown checked
against numbers written here, the endpoint, the check history a landing records, and the page's rendering
(run in node). Run: python tests/test_workspace_reports.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

from tool_skip import have

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "workspace-reports")


def force(fn, path, _):
    os.chmod(path, 0o700)     # git's read-only object files
    fn(path)


if os.path.isdir(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")

import aos.app as appmod  # noqa: E402
from aos import server, setlanding, wsreports  # noqa: E402
from aos.workspace import Workspace  # noqa: E402

NOW = time.time()


def make_repo(name):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    run = lambda *c: subprocess.run(c, cwd=repo, check=True, capture_output=True)
    run("git", "init", "-q", "-b", "main")
    open(os.path.join(repo, "a.py"), "w").write("# x\n")
    run("git", "add", "-A")
    run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


def configure(e):
    cfg = e.cfg.data
    fake = {"provider": "claude", "model": "m"}
    cfg["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                               "tiers": {"cheap": fake, "mid": fake, "top": fake}}}
    e.cfg.update(cfg)
    e.set_paused(True)                    # the rows below are data: nothing may start


def item(e, name, *statuses, parent=None, cs=None):
    iid = e.create_item(name, task_type="t", files=["a.py"], status="proposed", parent_id=parent)
    for st in statuses:
        e.store.update("work_items", iid, status=st)
    if cs:
        e.store.update("work_items", iid, change_set=cs)
    return iid


def session(e, iid, tokens, cost, seconds, ago=1000):
    e.store.insert("sessions", role="implementer", work_item_id=iid, provider="claude", model="m", status="done",
                   tok_in=tokens, tok_out=0, cost_usd=cost, started=NOW - ago, ended=NOW - ago + seconds)


app = appmod.App()
httpd = None
try:
    api, web = make_repo("api"), make_repo("web")
    for r in (api, web):
        configure(app.open(r))
    folder = os.path.join(WORK, "ws")
    Workspace.create(folder, "Shop", [{"path": api, "role": "backend"}, {"path": web, "role": "ui"}])
    ws = app.open_workspace(folder)
    back, ui = app.get(api), app.get(web)

    a = item(back, "A", "merged")
    session(back, a, 1000, 1.0, 600)
    session(back, a, 4000, 10.0, 50, ago=10 * 86400)          # outside the range, inside "all time"
    b = item(back, "B", "test_failed", "retried")             # an ordinary test failure, then merged
    session(back, b, 2000, 2.0, 300)
    session(back, item(back, "B2", "merged", parent=b), 3000, 3.0, 900)
    item(back, "C", "merged", cs="cs-1")
    item(back, "D", "held", cs="cs-2")
    e1 = item(back, "E", "test_failed", "retried", cs="cs-3")  # sent back by the integration check
    item(back, "E2", "queued", parent=e1, cs="cs-3")
    f = item(ui, "F", "merged", cs="cs-1")
    session(ui, f, 500, 0.5, 120)
    item(ui, "G", "held", cs="cs-2")
    item(ui, "H", "cancelled")
    session(ui, item(ui, "I"), 700, None, 60)                  # a CLI that reports no price

    setlanding._log_check(ws, "cs-1", "passed", 40.0)
    setlanding._log_check(ws, "cs-3", "integration_failed", 20.0, {"backend": [e1]})
    setlanding._log_check(ws, "cs-2", "tests_failed", 0.0, {"ui": []})

    httpd = server.ExclusiveServer(("127.0.0.1", 0), server.make_handler(app, 0))
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = server.make_handler(app, port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/api/workspace/reports?hours=24&folder=" + urllib.parse.quote(folder)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"X-AOS-Token": server.TOKEN}), timeout=60) as r:
        rep = json.load(r)

    work = {"backend": dict(items=5, merged=3, first_try=2, retried=2, escalated=0, dropped=0, open=2, attempts=7,
                            tokens=10000, wasted_tokens=2000, cost=16.0),
            "ui": dict(items=4, merged=1, first_try=1, retried=0, escalated=0, dropped=1, open=2, attempts=4,
                       tokens=1200, wasted_tokens=700, cost=0.5),
            "total": dict(items=9, merged=4, first_try=3, retried=2, escalated=0, dropped=1, open=4, attempts=11,
                          tokens=11200, wasted_tokens=2700, cost=16.5)}
    spend = {"backend": dict(sessions=3, tokens=6000, cost=6.0, unpriced=0, run_s=1800),
             "ui": dict(sessions=2, tokens=1200, cost=0.5, unpriced=1, run_s=180),
             "total": dict(sessions=5, tokens=7200, cost=6.5, unpriced=1, run_s=1980)}
    fails = {"backend": 1, "ui": 0, "total": 1}
    rows = {m["role"]: m for m in rep["members"]}
    rows["total"] = rep["total"]
    for who in ("backend", "ui", "total"):
        assert rows[who]["work"] == work[who], (who, rows[who]["work"])
        got = dict(rows[who]["spend"], run_s=round(rows[who]["spend"]["run_s"]))
        assert got == spend[who], (who, got)
        assert rows[who]["test_failures"] == fails[who], (who, rows[who]["test_failures"])
    assert rep["sets"] == {"total": 3, "landed": 1, "held": 1, "sent_back": 2}, rep["sets"]
    assert rep["integration"] == {"runs": 2, "passed": 1, "failed": 1, "pass_rate": 0.5, "seconds": 60.0,
                                  "member_tests_failed": 1}, rep["integration"]
    print("OK totals and per-member breakdown match the known figures")

    # a member that is not open is named, not counted
    ws.detach(ui)
    part = wsreports.totals(ws)
    assert [m["open"] for m in part["members"]] == [True, False] and part["total"]["work"]["items"] == 5, part
    ws.attach(ui)
    print("OK a closed member is left out")

    # a landing records what its check did: pass, then the integration failure, then a member's own tests
    ws.integration = {"test": {"member": "ui", "command": "x"}}
    ws.save()
    real = setlanding._build, setlanding._integration, setlanding._send_back, setlanding._move
    fail = {}

    def build(eng, cs, items, note):
        if "tests" in fail:
            raise setlanding.Failed("tests")
        return {"base_tree": "t"}

    def integration(*a):
        if "integration" in fail:
            raise setlanding.Failed("check")

    setlanding._build, setlanding._integration = build, integration
    setlanding._send_back = setlanding._move = lambda *a: None
    try:
        members = {"backend": back, "ui": ui}
        before = len(setlanding.checks(ws))
        for mode in ("", "integration", "tests"):
            fail.clear()
            if mode:
                fail[mode] = True
            setlanding._land(ws, "cs-2", members)
    finally:
        setlanding._build, setlanding._integration, setlanding._send_back, setlanding._move = real
    new = setlanding.checks(ws)[before:]
    assert [c["result"] for c in new] == ["passed", "integration_failed", "tests_failed"], new
    held = [r["id"] for r in ui.store.query("SELECT id FROM work_items WHERE title='G'")]
    assert new[1]["items"]["ui"] == held, new[1]
    print("OK a landing records each check")

    # the page: the view renders these figures, and repository Reports keeps its own pane
    page = open(os.path.join(ROOT, "aos", "static", "index.html"), encoding="utf-8").read()
    for needle in ('id="wsReports"', 'id="wsRepBody"', "/api/workspace/reports?folder=",
                   'wsOn || p.dataset.pane !== curTab', '!wsOn || curTab !== "reports"'):
        assert needle in page, needle
    node = shutil.which("node")
    if not have("node", node):
        pass                                                 # the SKIP line above says the rendering is not checked
    else:
        line = lambda start: next(l for l in page.splitlines() if l.startswith(start))
        block = page[page.index("const runTime = "):page.index("async function loadWsReports()")]
        js = "\n".join([line(s) for s in ("const esc = ", "const ktok = ", "const usd = ", "const rate = ")]
                       + [block, f"process.stdout.write(wsReportsHtml({json.dumps(rep)}));"])
        path = os.path.join(WORK, "render.js")
        open(path, "w", encoding="utf-8").write(js)
        res = subprocess.run([node, path], capture_output=True, text=True, encoding="utf-8")
        assert res.returncode == 0, res.stderr
        html = res.stdout

        def cells(table, who):
            part = re.search(f'id="{table}".*?</table>', html, re.S).group(0)
            row = re.search(f'<tr data-member="{who}">(.*?)</tr>', part, re.S).group(1)
            return [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row)][1:]

        assert cells("wsRepWork", "backend") == ["5", "3", "2", "2", "0", "0", "2", "7", "10k", "2k", "$16.00"]
        assert cells("wsRepWork", "total") == ["9", "4", "3", "2", "0", "1", "4", "11", "11k", "3k", "$16.50"]
        assert cells("wsRepSpend", "ui") == ["2", "1k", "$0.500 +1 unpriced", "3 min"], cells("wsRepSpend", "ui")
        assert cells("wsRepSpend", "total") == ["5", "7k", "$6.50 +1 unpriced", "33 min"]
        assert cells("wsRepFail", "backend") == ["1"] and cells("wsRepFail", "total") == ["1"]
        for text in ("Change sets landed</div><div class=\"v\">1<", "of 3; 1 held, 2 sent back",
                     "Integration check failures</div><div class=\"v\">1<", "2 run(s), 50% passed",
                     "Test failures</div><div class=\"v\">1<"):
            assert text in html, (text, html)
        print("OK the view renders the totals")
    print("test_workspace_reports: ok")
finally:
    if httpd:
        httpd.shutdown()
        httpd.server_close()
    app.shutdown()
