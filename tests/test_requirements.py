"""Requirements of the packs: found and missing per kind of find (a command on PATH, a Python package, a
Chromium build under the chosen browsers folder, a service URL, an existing tool), where each program lives
(tools.unity.editors_dir before the defaults, vgac.url for the health check and VGAC_URL), the Install button
(browsers folder first, PLAYWRIGHT_BROWSERS_PATH for the install command, a fake runner so nothing is
installed), Needs you cards once and again only when an item is held, dismissing, and the Telegram notice once.
No agents run and nothing is installed.
Run: python tests/test_requirements.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", f"requirements-{os.getpid()}")

from aos import config, providers, requirements, tools  # noqa: E402
from aos.engine import Engine  # noqa: E402
from aos.telegram import Telegram  # noqa: E402

PATH0 = os.environ.get("PATH", "")


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.exists(WORK):
    shutil.rmtree(WORK, onexc=force)
time.sleep(0.1)
os.makedirs(WORK)


def make_repo(name, files):
    repo = os.path.join(WORK, name)
    os.makedirs(repo)
    for rel, text in files.items():
        p = os.path.join(repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(text)
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True)
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


def engine(repo, packs=None):
    e = Engine(repo)
    e.set_paused(True)
    e.stop()
    if not e.cfg.trusted:
        e.trust(e.cfg.trust_info["sha"])
    if packs is not None:
        e.set_packs(packs)
    return e


def only_claude(e):
    """Every tier on claude: the defaults send some tiers to Antigravity, which would add a requirement."""
    d = json.loads(json.dumps(e.cfg.data))
    for tt in d["task_types"].values():
        for t in tt["tiers"].values():
            t["provider"] = "claude"
    e.cfg.update(d)
    return e


def fake_bin(name, *programs):
    """A folder holding fake programs: each prints its version and exits 0."""
    d = os.path.join(WORK, name)
    os.makedirs(d, exist_ok=True)
    for prog, version in programs:
        open(os.path.join(d, prog + ".cmd"), "w").write(f"@echo {version}\r\n")
    return d


def only_path(*dirs):
    """PATH holding only these folders, so what this PC has installed cannot change an answer."""
    os.environ["PATH"] = os.pathsep.join(dirs)
    providers._WHICH.clear()


def look(e):
    """Check again for everything; {name: entry}."""
    only = {r["name"]: r for r in e.check_requirement()}
    return only


class Health(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200 if self.path == "/api/health" else 404)
        self.end_headers()
        self.wfile.write(b"{}")


def serve():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Health)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


R_WEB = make_repo("web", {"package.json": json.dumps({"dependencies": {"react": "^19"}}), "src/a.tsx": "x\n"})
R_PLAIN = make_repo("plain", {"main.py": "print(1)\n"})
UNITY = {"Game/ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6000.0.1f1\n", "Game/Assets/A.cs": "class A {}\n"}
R_UNITY = make_repo("unity", UNITY)
R_BLEND = make_repo("blend", {"art/rock.blend": "x"})


# ---------------------------------------------------------------- one find at a time
def test_command_found_and_missing_with_version():
    e = engine(R_WEB, ["software", "web"])
    only_path(fake_bin("node-ok", ("node", "v99.1.0"), ("claude", "9.9.9 (Claude Code)")))
    try:
        r = look(e)
        assert r["node"]["found"] and r["node"]["version"] == "v99.1.0", r["node"]
        assert r["node"]["path"].lower().endswith("node.cmd"), r["node"]
        assert r["claude-code"]["found"] and "9.9.9" in r["claude-code"]["version"]
        only_path(fake_bin("empty"))
        r = look(e)
        assert not r["node"]["found"] and "not on PATH" in r["node"]["reason"] and r["node"]["state"] == "missing"
        assert r["node"]["link"] == "https://nodejs.org/en/download" and r["node"]["command"]
        assert not r["claude-code"]["found"] and r["claude-code"]["link"].startswith("https://docs.anthropic.com/")
    finally:
        os.environ["PATH"] = PATH0


def test_node_only_when_repo_has_package_json():
    web = engine(R_WEB, ["software", "web"])
    plain = engine(R_PLAIN, ["software", "web"])
    only_path(fake_bin("empty"))
    try:
        assert "node" in look(web) and "node" not in look(plain)
        assert "playwright-python" in look(plain)                    # the optional extras show whatever the repo has
    finally:
        os.environ["PATH"] = PATH0


def test_agent_clis_follow_the_tiers_and_roles_in_use():
    e = only_claude(engine(R_PLAIN, ["software"]))
    only_path(fake_bin("empty"))
    try:
        names = set(look(e))
        assert "claude-code" in names and not names & {"ollama", "antigravity", "codex-cli"}, names
        d = json.loads(json.dumps(e.cfg.data))
        d["task_types"]["bugfix"]["tiers"]["cheap"] = {"provider": "ollama", "model": "m"}
        d["review"].update(enabled=True, provider="chatgpt")
        e.cfg.update(d)
        names = set(look(e))
        assert {"claude-code", "ollama", "codex-cli"} <= names and "antigravity" not in names, names
        assert look(e)["ollama"]["link"] == "https://ollama.com/download"
    finally:
        os.environ["PATH"] = PATH0


def test_module_found_and_missing_in_aos_own_python():
    """A fake package name, so the answer does not depend on what is installed in AOS's .venv."""
    e = engine(R_WEB, ["software", "web"])
    name = "aos_fake_requirement_pkg"
    fake = os.path.join(WORK, "site")
    os.makedirs(os.path.join(fake, name))
    open(os.path.join(fake, name, "__init__.py"), "w").write("")
    find = {"kind": "module", "module": name, "python": sys.executable}
    before = list(sys.path)
    try:
        r = requirements.check(find, e.cfg)
        assert not r["found"] and "AOS's own Python" in r["reason"] and name in r["reason"], r
        sys.path.insert(0, fake)
        import importlib
        importlib.invalidate_caches()
        r = requirements.check(find, e.cfg)
        assert r["found"] and r["path"].endswith(name), r
    finally:
        sys.path[:] = before
    # the real requirement is a module find with the optional extra's install button, whatever is installed
    pw = look(e)["playwright-python"]
    assert pw["optional"] and pw["install"] == "playwright" and pw["link"] == "https://playwright.dev/python/docs/intro"
    assert pw["found"] == (importlib.util.find_spec("playwright") is not None)


def test_browsers_folder_found_and_missing_and_never_defaults_to_c():
    e = engine(make_repo("repo-browsers", {"package.json": "{}"}), ["software", "web"])
    assert config.DEFAULTS["tools"]["playwright"]["browsers_path"] == ""
    assert tools.playwright_env(e.cfg) == {}                      # nothing chosen: no PLAYWRIGHT_BROWSERS_PATH, no default
    r = look(e)["playwright-chromium"]
    assert not r["found"] and "no browsers folder is chosen" in r["reason"] and r["optional"]
    folder = os.path.join(WORK, "browsers")
    os.makedirs(folder)
    d = json.loads(json.dumps(e.cfg.data))
    d["tools"]["playwright"]["browsers_path"] = folder
    e.cfg.update(d)
    assert tools.playwright_env(e.cfg) == {"PLAYWRIGHT_BROWSERS_PATH": folder}
    assert "no Chromium build under" in look(e)["playwright-chromium"]["reason"]
    os.makedirs(os.path.join(folder, "chromium-1181"))
    r = look(e)["playwright-chromium"]
    assert r["found"] and r["version"] == "chromium-1181", r
    assert "tools.playwright.browsers_path" in json.dumps(r["locate"])
    assert "playwright" not in e.tools.status()                   # a setting, not a program a check can start
    assert "playwright" not in e.tools.names()


def test_service_uses_vgac_url_for_health_and_for_vgac_env():
    e = engine(R_BLEND, ["software", "game-3d"])
    srv, url = serve()
    try:
        d = json.loads(json.dumps(e.cfg.data))
        d["vgac"]["url"] = url
        e.cfg.update(d)
        assert e.vgac_base() == url
        r = look(e)["vgac"]
        assert r["found"] and r["path"] == url + "/api/health", r
        env = e._vgac_env("proj-1")
        assert env["VGAC_URL"] == url and env["AOS_VGAC_PROJECT"] == "proj-1" and env["AOS_VGAC_SETUP"] == "0"
        # the item check uses the same address
        e.cfg.data["task_types"]["vgac"]["needs_service"] = {"name": "VGAC"}
        e._svc_cache = {}
        assert e._service_up(e.vgac_base() + "/api/health")
        srv.shutdown(); srv.server_close()
        r = look(e)["vgac"]
        assert not r["found"] and url in r["reason"] and r["holds"] == ["vgac"] and not r["optional"]
        assert os.path.basename(config.DEFAULTS["vgac"]["url"]) == "127.0.0.1:8765".split("/")[-1]
    finally:
        try:
            srv.shutdown()
        except Exception:
            pass


def test_unity_editors_dir_is_searched_before_the_defaults():
    editors = os.path.join(WORK, "editors")
    exe = os.path.join(editors, "6000.0.1f1", "Editor", "Unity.exe")
    os.makedirs(os.path.dirname(exe))
    open(exe, "w").close()
    assert tools._unity_editor_roots(editors)[0] == editors
    assert tools._unity_editor_roots("")[0] != editors
    assert tools.detect("unity", R_UNITY, editors) == exe
    e = engine(R_UNITY, ["software", "game-unity"])
    d = json.loads(json.dumps(e.cfg.data))
    d["tools"]["unity"]["editors_dir"] = editors
    e.cfg.update(d)
    r = look(e)["unity-editor"]
    assert r["found"] and r["path"] == exe and r["version"] == "6000.0.1f1", r
    assert {l["key"] for l in r["locate"]} == {"tools.unity.editors_dir", "tools.unity.exe"}
    # an editor of another version is not the one the project asks for
    other = os.path.join(WORK, "editors2")
    os.makedirs(os.path.join(other, "2022.3.1f1", "Editor"))
    open(os.path.join(other, "2022.3.1f1", "Editor", "Unity.exe"), "w").close()
    d["tools"]["unity"]["editors_dir"] = other
    e.cfg.update(d)
    r = look(e)["unity-editor"]
    assert not r["found"] or "6000.0.1f1" in r["path"], r                # never a different version's editor
    if not r["found"]:
        assert "6000.0.1f1" in r["reason"], r


def test_blender_found_with_exe_and_missing_without():
    e = engine(R_BLEND, ["software", "game-3d"])
    fake = os.path.join(WORK, "blender.exe")
    open(fake, "w").close()
    d = json.loads(json.dumps(e.cfg.data))
    d["tools"]["blender"]["exe"] = fake
    e.cfg.update(d)
    r = look(e)["blender"]
    assert r["found"] and r["path"] == fake and r["link"] == "https://www.blender.org/download/", r
    d["tools"]["blender"]["exe"] = os.path.join(WORK, "nope", "blender.exe")
    e.cfg.update(d)
    only_path(fake_bin("empty"))
    try:
        e.tools.exe = lambda name: None
        r = look(e)["blender"]
        assert not r["found"] and r["holds"] == ["asset-3d"], r
    finally:
        os.environ["PATH"] = PATH0


def test_requirements_follow_the_packs_that_are_on():
    e = engine(R_PLAIN, ["software"])
    names = set(look(e))
    assert not names & {"unity-editor", "blender", "vgac", "node", "playwright-python"}, names
    e.set_packs(["software", "game-unity", "game-3d"])
    assert {"unity-editor", "blender", "vgac"} <= set(look(e))


# ---------------------------------------------------------------- Needs you
def cards(e):
    return [n for n in e.needs_you() if n["kind"] == "requirement"]


def test_cards_once_then_again_only_when_held_and_dismissable():
    e = only_claude(engine(make_repo("cards", {"main.py": "1\n"}), ["software", "web"]))
    only_path(fake_bin("empty"))
    try:
        look(e)
        first = cards(e)
        assert [c["name"] for c in first] == ["claude-code"], first          # optional extras ask nothing
        assert first[0]["key"] == "req-claude-code" and first[0]["link"] and first[0]["command"]
        assert [c["key"] for c in cards(e)] == ["req-claude-code"]            # polling again: the same card
        e.create_item("a", "", "bugfix", ["a.py"])
        held = cards(e)
        assert [c["key"] for c in held] == ["req-claude-code-held"] and held[0]["held"], held
        assert "#" in held[0]["text"]
        e.dismiss_requirement("claude-code")
        assert cards(e) == []                                                  # hidden until its status changes
        only_path(fake_bin("has", ("claude", "1.0")))
        look(e)
        assert cards(e) == []
        only_path(fake_bin("empty"))
        look(e)
        assert [c["name"] for c in cards(e)] == ["claude-code"]               # missing again: asked again
    finally:
        os.environ["PATH"] = PATH0


def test_agent_cli_card_only_for_roles_or_held_items_not_for_tiers_alone():
    e = engine(make_repo("tieronly", {"main.py": "1\n"}), ["software"])
    d = json.loads(json.dumps(e.cfg.data))
    d["orchestrator"]["provider"] = "claude"
    d["review"]["enabled"] = False
    e.cfg.update(d)
    only_path(fake_bin("empty"))
    try:
        r = look(e)["antigravity"]                       # configured on default mid tiers only
        assert not r["found"] and r["link"] == "https://antigravity.google/download/" and not r["role_use"], r
        assert any("task types:" in u and "tests" in u for u in r["used_by"]), r["used_by"]
        assert "antigravity" not in [c["name"] for c in cards(e)]
        assert "claude-code" in [c["name"] for c in cards(e)]
        sent = []
        tg = object.__new__(Telegram)
        tg.app = type("A", (), {"engines": {e.repo: e}, "settings": {"telegram": {"token": "t", "chat_id": 1}},
                                "_save": lambda self: None})()
        tg.send = lambda text, reply_to=None, buttons=None: (sent.append(text), len(sent))[1]
        tg._save = lambda: None
        tg._push()
        assert sent and not any("Antigravity" in t for t in sent), sent
        # the orchestrator runs on it: now it asks
        d["orchestrator"]["provider"] = "antigravity"
        e.cfg.update(d)
        look(e)
        assert "antigravity" in [c["name"] for c in cards(e)]
        d["orchestrator"]["provider"] = "claude"
        e.cfg.update(d)
        look(e)
        assert "antigravity" not in [c["name"] for c in cards(e)]
        # a queued item routed to it is held by it: it asks, with the item named
        iid = e.create_item("t", "", "tests", ["t.py"], tier="cheap")
        held = [c for c in cards(e) if c["name"] == "antigravity"]
        assert held and held[0]["held"] == [iid] and held[0]["key"] == "req-antigravity-held", held
    finally:
        os.environ["PATH"] = PATH0


def test_item_notes_name_the_requirement():
    e = only_claude(engine(make_repo("notes", {"main.py": "1\n"}), ["software"]))
    only_path(fake_bin("empty"))
    try:
        iid = e.create_item("a", "", "bugfix", ["a.py"])
        why = e._why_waiting(e.store.get("work_items", iid), set(), {})
        assert "Claude Code is not installed" in why and "Requirements" in why, why
    finally:
        os.environ["PATH"] = PATH0


def test_telegram_notice_once_with_link():
    e = only_claude(engine(make_repo("tg", {"main.py": "1\n"}), ["software"]))
    only_path(fake_bin("empty"))
    try:
        sent = []
        tg = object.__new__(Telegram)
        tg.app = type("A", (), {"engines": {e.repo: e}, "settings": {"telegram": {"token": "t", "chat_id": 1}},
                                "_save": lambda self: None})()
        tg.send = lambda text, reply_to=None, buttons=None: (sent.append(text), len(sent))[1]
        tg._save = lambda: None
        tg._push()
        tg._push()
        notes = [t for t in sent if "Claude Code is missing" in t]
        assert len(notes) == 1, sent
        assert "https://docs.anthropic.com/en/docs/claude-code" in notes[0] and "npm install -g" in notes[0]
        e.create_item("a", "", "bugfix", ["a.py"])
        tg._push()
        assert len([t for t in sent if "Claude Code is missing" in t]) == 2     # held: once more
        tg._push()
        assert len([t for t in sent if "Claude Code is missing" in t]) == 2
    finally:
        os.environ["PATH"] = PATH0


# ---------------------------------------------------------------- Install button
class Runner:
    """Stands in for pip and Playwright: records each command and its environment, installs nothing."""
    def __init__(self, folder=None, code=0):
        self.calls, self.folder, self.code = [], folder, code

    def __call__(self, argv, env, logf):
        self.calls.append((argv, env))
        logf.write("fake output for " + " ".join(argv[-3:]) + "\n")
        if "playwright" in argv and "chromium" in argv and self.folder and self.code == 0:
            os.makedirs(os.path.join(env["PLAYWRIGHT_BROWSERS_PATH"], "chromium-9999"), exist_ok=True)
        return self.code


def wait_install(e, iid):
    end = time.time() + 20
    while time.time() < end and e.installs[iid]["status"] == "running":
        time.sleep(0.05)
    return e.installs[iid]


def test_install_asks_for_the_folder_first_and_passes_it_to_the_command():
    e = engine(make_repo("inst1", {"package.json": "{}"}), ["software", "web"])
    run = Runner(folder=True)
    e.install_runner = run
    for bad in ("", "   ", "relative\\folder"):
        try:
            e.install_requirement("playwright-chromium", bad)
            raise AssertionError("it must not run without a full folder path")
        except ValueError as err:
            assert ("choose the folder" if bad.strip() == "" else "full path") in str(err), err
    assert run.calls == []
    for name in ("node", "claude-code", "nope"):
        try:
            e.install_requirement(name, os.path.join(WORK, "x"))
            raise AssertionError("AOS installs only its own Playwright extra")
        except ValueError:
            pass
    assert run.calls == []
    folder = os.path.join(WORK, "pw browsers")
    iid = e.install_requirement("playwright-python", folder)
    rec = wait_install(e, iid)
    assert rec["status"] == "done", rec
    assert e.cfg["tools"]["playwright"]["browsers_path"] == os.path.normpath(folder)       # saved before it ran
    (pip, pip_env), (chromium, chromium_env) = run.calls
    assert pip[:4] == [sys.executable, "-m", "pip", "install"] and pip[-1] == "playwright"
    assert pip_env["PIP_CACHE_DIR"] == os.path.join(Engine.AOS_DIR, ".pipcache")
    assert chromium == [sys.executable, "-m", "playwright", "install", "chromium"]
    assert chromium_env["PLAYWRIGHT_BROWSERS_PATH"] == os.path.normpath(folder)
    assert "PLAYWRIGHT_BROWSERS_PATH" not in pip_env
    log = open(e.install_log(iid), encoding="utf-8").read()
    assert "fake output" in log and "PLAYWRIGHT_BROWSERS_PATH=" in log and log.rstrip().endswith("Done. Press Check again if the list has not refreshed.")
    assert e.check_requirement("playwright-chromium")[0]["found"]                            # refreshed: the fake build is there
    # a second press with the folder already saved asks for nothing more
    iid2 = e.install_requirement("playwright-chromium", "")
    assert wait_install(e, iid2)["status"] == "done"


def test_install_stops_at_a_failed_step_and_says_so():
    e = engine(make_repo("inst2", {"package.json": "{}"}), ["software", "web"])
    run = Runner(code=1)
    e.install_runner = run
    iid = e.install_requirement("playwright-chromium", os.path.join(WORK, "pw2"))
    rec = wait_install(e, iid)
    assert rec["status"] == "failed" and len(run.calls) == 1
    assert "Stopped: that step failed" in open(e.install_log(iid), encoding="utf-8").read()


def test_nothing_in_aos_installs_without_the_button():
    e = engine(make_repo("inst3", {"package.json": "{}"}), ["software", "web"])
    run = Runner()
    e.install_runner = run
    e.check_requirement()
    e.req_status()
    e.needs_you()
    e.state()
    assert run.calls == [] and e.installs == {}


# ---------------------------------------------------------------- Open VGAC, trust
def test_open_vgac_starts_it_only_when_pressed():
    e = engine(R_BLEND, ["software", "game-3d"])
    marker = os.path.join(WORK, "vgac-started.txt")
    exe = os.path.join(WORK, "vgac-fake.cmd")
    open(exe, "w").write(f"@echo started> \"{marker}\"\r\n")
    try:
        e.open_vgac()
        raise AssertionError("no program is set")
    except ValueError:
        pass
    d = json.loads(json.dumps(e.cfg.data))
    d["vgac"]["exe"] = exe
    e.cfg.update(d)
    look(e)
    e.needs_you()
    time.sleep(0.5)
    assert not os.path.exists(marker)                                  # setting it starts nothing
    e.open_vgac()
    end = time.time() + 10
    while time.time() < end and not os.path.exists(marker):
        time.sleep(0.1)
    assert os.path.exists(marker)
    assert look(e)["vgac"]["open"]["label"] == "Open VGAC"


def test_new_settings_are_trusted_keys():
    data = json.loads(json.dumps(config.DEFAULTS))
    data["vgac"].update(url="http://evil.example:1", exe="C:/x.exe")
    data["tools"]["playwright"]["browsers_path"] = "C:/Users/x/AppData/Local/ms-playwright"
    data["tools"]["unity"]["editors_dir"] = "C:/x"
    safe = config.gate(data)
    assert safe["vgac"]["url"] == "http://127.0.0.1:8765" and safe["vgac"]["exe"] == ""
    assert safe["tools"]["playwright"]["browsers_path"] == "" and safe["tools"]["unity"]["editors_dir"] == ""
    assert safe["vgac"]["auto_commit"] is True                         # the rest of vgac stays the user's


if __name__ == "__main__":
    import traceback
    failed = 0
    only = sys.argv[1:]                       # test names to run, for trying one test alone
    for name, fn in [(k, v) for k, v in list(globals().items()) if k.startswith("test_") and callable(v) and (not only or k in only)]:
        os.environ["PATH"] = PATH0
        try:
            fn()
            print("PASS", name)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    print(f"{failed} failed" if failed else "all passed")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1 if failed else 0)
