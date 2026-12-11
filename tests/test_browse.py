"""The browse command (aos/browse.py): addresses, refusals, steps, guard and log. Needs no Playwright and no
browser. Run: python tests/test_browse.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import io
import json
import os
import sys
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "browse")
os.makedirs(WORK, exist_ok=True)

from aos import browse, guard  # noqa: E402
from aos.config import BROWSE_HELPER, LOOK_HELPER  # noqa: E402

BROWSE = os.path.join(ROOT, "aos", "browse.py").replace("\\", "/")
assert os.path.isfile(BROWSE)
ENV_KEYS = ("AOS_PORT", "PORT", "AOS_PORT_1", "AOS_PORT_2", "AOS_DASHBOARD_PORT", "PLAYWRIGHT_BROWSERS_PATH", "AOS_BROWSE_LOG", "AOS_AXE_PATH", "AOS_SESSION_ID")


def run(*argv, env=None):
    """browse.main with a clean environment plus env; returns (exit code, printed text)."""
    saved = {k: os.environ.pop(k, None) for k in ENV_KEYS}
    os.environ["AOS_BROWSE_LOG"] = os.path.join(WORK, "browse.log")
    os.environ.update(env or {})
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            code = browse.main(list(argv))
    finally:
        for k in ENV_KEYS:
            os.environ.pop(k, None)
            if saved[k] is not None:
                os.environ[k] = saved[k]
    return code, buf.getvalue()


def write_json(name, data):
    p = os.path.join(WORK, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return p


def refused(fn, *a):
    try:
        fn(*a)
    except browse.BrowseError as e:
        return str(e)
    return None


def urls():
    assert browse.resolve_url("/settings", 4100) == "http://127.0.0.1:4100/settings"
    assert browse.resolve_url("/", 4100) == "http://127.0.0.1:4100/"
    assert browse.resolve_url("http://localhost:3000/a?b=1") == "http://localhost:3000/a?b=1"
    assert browse.resolve_url("https://127.0.0.1:8443/") == "https://127.0.0.1:8443/"
    assert browse.resolve_url("http://[::1]:5000/x") == "http://[::1]:5000/x"
    assert browse.port_from("4100", {"AOS_PORT": "1", "PORT": "2"}) == 4100       # --port wins
    assert browse.port_from(None, {"AOS_PORT": "5", "PORT": "6"}) == 5             # then AOS_PORT
    assert browse.port_from(None, {"PORT": "6"}) == 6                              # then PORT
    assert browse.port_from(None, {}) is None
    assert refused(browse.port_from, "abc") and refused(browse.port_from, "70000")


def own_ports_only():
    env = {"AOS_PORT": "4100", "PORT": "4100", "AOS_PORT_1": "4101", "AOS_PORT_2": "4102"}
    port, ports = browse.port_policy(None, env)
    assert port == 4100 and ports == {4100, 4101, 4102}, (port, ports)
    assert browse.port_policy("4101", env)[1] == {4100, 4101, 4102}
    assert "not one of this session's ports" in refused(browse.port_policy, "4200", env)     # outside the set
    assert refused(browse.port_policy, "9000", {"AOS_PORT": "4100"})
    assert browse.port_policy("4100", {}) == (4100, {4100})                                 # none set: --port alone
    assert browse.port_policy(None, {}) == (None, set())
    # a request to another local port is blocked, an own port is allowed
    assert browse.request_allowed("http://127.0.0.1:4101/api", ports)
    assert not browse.request_allowed("http://127.0.0.1:4200/api", ports)
    assert not browse.request_allowed("http://localhost:8765/", ports)                      # VGAC
    assert not browse.request_allowed("http://localhost/", ports)                           # default port 80
    assert refused(browse.resolve_url, "http://localhost:4200/x", 4100, ports)
    assert browse.resolve_url("http://localhost:4102/x", 4100, ports) == "http://localhost:4102/x"
    # through the command, without any browser
    code, out = run("shot", "/x", "--port", "4200", env={"AOS_PORT": "4100", "PLAYWRIGHT_BROWSERS_PATH": WORK})
    assert code == 2 and "not one of this session's ports" in out, out
    code, out = run("shot", "http://127.0.0.1:4200/x", env={"AOS_PORT": "4100", "PLAYWRIGHT_BROWSERS_PATH": WORK})
    assert code == 2 and "own ports" in out, out
    p = write_json("other.json", [{"do": "goto", "url": "/a"}, {"do": "goto", "url": "http://127.0.0.1:8765/"}])
    code, out = run("run", p, env={"AOS_PORT": "4100", "PLAYWRIGHT_BROWSERS_PATH": WORK})
    assert code == 2 and "own ports" in out, out


def dashboard_refused():
    assert "dashboard" in refused(browse.port_policy, "8877", {})
    assert "dashboard" in refused(browse.port_policy, "8877", {"AOS_PORT": "4100", "AOS_PORT_1": "8877"})
    assert "dashboard" in refused(browse.port_policy, "9001", {"AOS_DASHBOARD_PORT": "9001"})
    assert refused(browse.port_policy, None, {"AOS_PORT": "8877"})
    # a dashboard port listed among the session's own ports is dropped from the set, so requests to it are blocked
    assert 8877 not in browse.port_policy("4100", {"AOS_PORT": "4100", "AOS_PORT_1": "8877"})[1]
    assert not browse.request_allowed("http://127.0.0.1:8877/", browse.port_policy("4100", {"AOS_PORT": "4100"})[1])
    code, out = run("console", "/", "--port", "8877", env={"PLAYWRIGHT_BROWSERS_PATH": WORK})
    assert code == 2 and "dashboard" in out, out
    code, out = run("shot", "http://localhost:8877/", "--port", "4100", env={"PLAYWRIGHT_BROWSERS_PATH": WORK})
    assert code == 2 and "own ports" in out, out


def external_refused():
    for bad in ("http://example.com/", "https://evil.test/x", "http://127.0.0.1@evil.com/", "http://localhost.evil.com/",
                "http://127.0.0.2/", "http://10.0.0.1/", "//evil.com/x", "ftp://localhost/", "javascript:alert(1)",
                "settings", "http://localhost:99999/"):
        assert refused(browse.resolve_url, bad, 4100), bad
    assert not browse.request_allowed("http://example.com/a.png")
    assert not browse.request_allowed("https://cdn.example.com/x.js")
    assert not browse.request_allowed("ws://example.com/")
    assert browse.request_allowed("http://localhost:3000/a.png") and browse.request_allowed("data:image/png;base64,AA")


def file_urls_refused():
    for bad in ("file:///C:/Windows/win.ini", "file://localhost/etc/passwd", "FILE:///x", "/../../x:y" and "file:/x"):
        assert refused(browse.resolve_url, bad, 4100), bad
    assert not browse.request_allowed("file:///C:/x") and not browse.is_local_url("file://localhost/x")
    code, out = run("shot", "file:///C:/Windows/win.ini", env={"PLAYWRIGHT_BROWSERS_PATH": WORK})
    assert code == 2 and "file:" in out, out


def missing_port():
    code, out = run("shot", "/settings", env={"PLAYWRIGHT_BROWSERS_PATH": WORK})
    assert code == 2 and "No port" in out and "AOS_PORT" in out, out
    code, out = run("shot", "/settings", "--port", "4100")
    assert code == 2 and "No port" not in out, out          # a port was given; the next refusal is the folder


def missing_browsers_path():
    before = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    code, out = run("shot", "/settings", "--port", "4100")
    assert code == 2 and "browsers folder" in out and "AOS Settings" in out, out
    code, out = run("shot", "/settings", "--port", "4100", env={"PLAYWRIGHT_BROWSERS_PATH": "  "})
    assert code == 2 and "browsers folder" in out, out
    assert os.environ.get("PLAYWRIGHT_BROWSERS_PATH") == before         # never set to a default by the tool
    assert refused(browse.browsers_path, {})


def missing_playwright():
    saved = sys.modules.get("playwright"), sys.modules.get("playwright.sync_api")
    sys.modules["playwright"] = None                         # makes "import playwright.sync_api" fail
    sys.modules["playwright.sync_api"] = None
    try:
        code, out = run("console", "/x", "--port", "4100", env={"PLAYWRIGHT_BROWSERS_PATH": WORK})
    finally:
        for name, mod in zip(("playwright", "playwright.sync_api"), saved):
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
    assert code == 2 and "Playwright is not installed" in out and "Requirements" in out, out


def steps_validator():
    ok = [{"do": "goto", "url": "/a"}, {"do": "click", "selector": "#b"}, {"do": "fill", "selector": "#c", "value": ""},
          {"do": "press", "key": "Enter"}, {"do": "wait_for", "selector": ".d"}, {"do": "shot", "name": "x"}]
    assert len(browse.validate_steps(ok)) == 6 and len(browse.validate_steps({"steps": ok})) == 6
    for bad in ([{"do": "eval", "script": "alert(1)"}], [{"do": "evaluate", "selector": "x"}], [{"do": "goto"}],
                [{"do": "click", "selector": "#a", "extra": "1"}], [{"click": "#a"}], [], {"steps": "x"},
                [{"do": "fill", "selector": "#a", "value": 5}], ["goto"], [{"do": "shot", "name": ""}]):
        assert refused(browse.validate_steps, bad), bad
    assert "unknown action" in refused(browse.validate_steps, [{"do": "script", "code": "1"}])
    # through the command: the file is refused before any browser is needed
    p = write_json("bad.json", [{"do": "goto", "url": "/a"}, {"do": "eval", "code": "1"}])
    code, out = run("run", p, "--port", "4100", env={"PLAYWRIGHT_BROWSERS_PATH": WORK})
    assert code == 2 and "unknown action 'eval'" in out, out
    p = write_json("ext.json", [{"do": "goto", "url": "http://example.com/"}])
    code, out = run("run", p, "--port", "4100", env={"PLAYWRIGHT_BROWSERS_PATH": WORK})
    assert code == 2 and "Refused" in out, out
    p = write_json("first.json", [{"do": "click", "selector": "#a"}])
    code, out = run("run", p, "--port", "4100", env={"PLAYWRIGHT_BROWSERS_PATH": WORK})
    assert code == 2 and "first step must be a goto" in out, out


def axe_lookup():
    d = os.path.join(WORK, "proj")
    os.makedirs(os.path.join(d, "node_modules", "axe-core"), exist_ok=True)
    axe = os.path.join(d, "node_modules", "axe-core", "axe.min.js")
    if os.path.exists(axe):
        os.remove(axe)
    assert browse.find_axe(d, {}) is None
    open(axe, "w").write("//")
    assert browse.find_axe(d, {}) == axe
    other = os.path.join(WORK, "axe-other.js")
    open(other, "w").write("//")
    assert browse.find_axe(os.path.join(WORK, "none"), {"AOS_AXE_PATH": other}) == other
    assert browse.find_axe(os.path.join(WORK, "none"), {"AOS_AXE_PATH": os.path.join(WORK, "nope.js")}) is None
    old = os.getcwd()
    os.chdir(os.path.join(WORK, "none") if os.path.isdir(os.path.join(WORK, "none")) else WORK)
    try:
        code, out = run("a11y", "/x", "--port", "4100", env={"PLAYWRIGHT_BROWSERS_PATH": WORK})
    finally:
        os.chdir(old)
    # without Playwright this stops earlier; either way it must be exit 2 and never download anything
    assert code == 2, out


def evidence_names():
    old = os.getcwd()
    os.chdir(WORK)
    try:
        p = browse.evidence_path("../../evil name")
        assert os.path.dirname(p) == os.path.join(WORK, ".aos-scratch", "evidence"), p
        assert p.endswith(".png") and ".." not in os.path.basename(p)
    finally:
        os.chdir(old)
    assert browse.parse_viewport("1280x800") == (1280, 800)
    assert refused(browse.parse_viewport, "big") and refused(browse.parse_viewport, "10x10")


def guard_allows_helper_only_where_granted():
    sess = {"role": "report", "worktree": "F:/w", "allow_run": [BROWSE_HELPER]}
    none = {"role": "report", "worktree": "F:/w"}
    look_only = {"role": "report", "worktree": "F:/w", "allow_run": [LOOK_HELPER]}
    for cmd in (f'python -X utf8 {BROWSE} shot /settings', f'python -X utf8 "{BROWSE}" console /x --port 4100',
                f'python {BROWSE} run flow.json', f'python -X utf8 {BROWSE} shot /a --viewport 1280x800 --full'):
        assert guard.check_command(sess, cmd) == "", cmd
        assert guard.check_command(none, cmd), f"refused without the grant: {cmd}"
        assert guard.check_command(look_only, cmd), f"refused with only look granted: {cmd}"
    for cmd in ('python -X utf8 F:/elsewhere/aos/browse.py shot /x', f'python -X utf8 {BROWSE} shot /x; calc',
                f'python -X utf8 {BROWSE} shot $(calc)', f'python -X utf8 {BROWSE} shot /x > F:/out.txt',
                f'cat {BROWSE} | python', 'python -X utf8 browse.py shot /x'):
        assert guard.check_command(sess, cmd), f"expected refusal: {cmd}"
    assert guard.helper_scripts([BROWSE_HELPER]) == ["browse.py"]
    assert guard.helper_paths("browse.py") == [BROWSE.replace("/", os.sep)]


def log_line():
    log = os.path.join(WORK, "browse.log")
    if os.path.exists(log):
        os.remove(log)
    run("shot", "/settings")                                  # fails (no port), and is still logged
    run("console", "http://example.com/")
    lines = [json.loads(l) for l in open(log, encoding="utf-8")]
    assert len(lines) == 2, lines
    a, b = lines
    assert a["cmd"] == "shot" and a["route"] == "/settings" and a["exit"] == 2 and "No port" in a["result"], a
    assert b["cmd"] == "console" and b["route"] == "http://example.com/" and b["exit"] == 2, b
    assert isinstance(a["seconds"], (int, float)) and a["ts"] > 0
    # with no override the log goes under the main repo's .aos/logs
    p = browse.log_path(ROOT, {})
    assert p and p.replace("\\", "/").endswith("/.aos/logs/browse.log"), p


TESTS = [urls, own_ports_only, dashboard_refused, external_refused, file_urls_refused, missing_port, missing_browsers_path, missing_playwright,
         steps_validator, axe_lookup, evidence_names, guard_allows_helper_only_where_granted, log_line]

if __name__ == "__main__":
    failed = 0
    for t in TESTS:
        try:
            t()
            print(f"ok   {t.__name__}")
        except Exception as e:
            failed += 1
            import traceback
            traceback.print_exc()
            print(f"FAIL {t.__name__}: {e!r}")
    print(f"{len(TESTS) - failed} of {len(TESTS)} passed.")
    sys.exit(1 if failed else 0)
