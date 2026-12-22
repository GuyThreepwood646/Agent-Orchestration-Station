"""Checks run by code after a landing (console and accessibility of each page, landing_checks.commands) and at a
goal's end (the secret match over the tree): what becomes a finding, that only new results are raised, that the
commands setting is trusted like batch_checks, and that web_gates keeps the landing findings out of the plan.
No browser and no model: the browse.py run is stood in for. Run: python tests/test_landing_checks.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "landing_checks")
os.environ["AOS_TRUST"] = os.path.join(WORK, "trust.json")
KEY = "AKIA" + "ABCDEFGHIJKLMNOP"      # built in pieces: this file holds no key-shaped text itself

from aos import config  # noqa: E402
from aos.engine import Engine  # noqa: E402


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def git(cwd, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


_n = [0]


def make_repo(files=None, cfg=None):
    _n[0] += 1
    repo = os.path.join(WORK, f"repo{_n[0]}")
    os.makedirs(repo)
    git(repo, "init", "-q", "-b", "main")
    open(os.path.join(repo, ".git", "info", "exclude"), "a").write("\n.aos/\n")
    for rel, text in (files or {"a.py": "# a\n"}).items():
        os.makedirs(os.path.dirname(os.path.join(repo, rel)), exist_ok=True)
        with open(os.path.join(repo, rel), "w", encoding="utf-8") as f:
            f.write(text)
    if cfg is not None:
        os.makedirs(os.path.join(repo, ".aos"))
        json.dump(cfg, open(os.path.join(repo, ".aos", "config.json"), "w"))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    return repo


def engine(**kw):
    e = Engine(make_repo(**kw))
    e.paused = True
    return e


def landing(e):
    return [f for f in e.open_findings(everything=True) if f["id"].startswith("0.")]


def stub_browse(e, console, a11y="No accessibility violations found by axe-core.\n"):
    e._browse = lambda cmd, url, cwd, env: (1, console) if cmd == "console" else (0, a11y)


def test_console_error_is_one_finding_and_not_raised_again():
    e = engine()
    out = "console error: boom is not defined\nfailed request: GET http://127.0.0.1:5001/x.js 404\n2 problem(s).\n"
    stub_browse(e, out)
    e._landing_checks("http://127.0.0.1:5001", [], {}, WORK, WORK)       # no page named: /
    got = landing(e)
    assert len(got) == 2 and all(f["source"] == "landing check" for f in got), got
    assert any("boom is not defined" in f["text"] for f in got), got
    stub_browse(e, out.replace("5001", "5002"))                           # next landing, another port, same problems
    e._landing_checks("http://127.0.0.1:5002", [], {}, WORK, WORK)
    assert len(landing(e)) == 2, landing(e)
    stub_browse(e, "0 problem(s).\n")                                     # fixed, then back: new again
    e._landing_checks("http://127.0.0.1:5002", [], {}, WORK, WORK)
    stub_browse(e, out)
    e._landing_checks("http://127.0.0.1:5002", [], {}, WORK, WORK)
    assert len(landing(e)) == 4, landing(e)


def test_only_serious_accessibility_findings_and_a_cap_with_a_count():
    e = engine()
    a11y = ("SERIOUS (1):\n  color-contrast: Elements must have contrast - 3 element(s), first .a\n"
            "MODERATE (1):\n  region: Content in landmarks - 1 element(s), first body\n2 violation(s).\n")
    stub_browse(e, "0 problem(s).\n", a11y)
    e._landing_checks("http://127.0.0.1:5001", ["/a", "/b"], {}, WORK, WORK)
    got = landing(e)
    assert len(got) == 2 and all("color-contrast" in f["text"] and "region" not in f["text"] for f in got), got
    e2 = engine()
    stub_browse(e2, "".join(f"console error: e{i}\n" for i in range(9)) + "9 problem(s).\n")
    e2._landing_checks("http://127.0.0.1:5001", [], {}, WORK, WORK)
    got = landing(e2)
    assert len(got) == 6 and "4 more not listed" in got[0]["text"], [f["text"] for f in got]   # newest first


def test_a_check_that_cannot_run_is_a_log_line_not_a_finding():
    e = engine()
    e._browse = lambda cmd, url, cwd, env: (2, "browse: axe-core is missing")
    e._landing_checks("http://127.0.0.1:5001", [], {}, WORK, WORK)
    assert landing(e) == []


def test_no_dev_server_and_no_commands_means_no_check():
    e = engine()
    assert not e._landing_wanted() and not e._screens_wanted()
    e.cfg.data["dev_server"]["command"] = "npm run dev"
    assert e._landing_wanted() and not e._screens_wanted()                # checks without named pages
    e.cfg.data["dev_server"]["command"] = ""
    e.cfg.data["landing_checks"]["commands"] = ["scan"]
    assert e._landing_wanted()


def test_a_failing_command_is_a_finding_once():
    e = engine()
    bad = subprocess.list2cmdline([sys.executable, "-c", "print('rule X broken'); raise SystemExit(3)"])
    ok = subprocess.list2cmdline([sys.executable, "-c", "pass"])
    e.cfg.data["landing_checks"]["commands"] = [ok, bad]
    for _ in range(2):
        e._landing_checks(None, [], dict(os.environ), WORK, WORK)
    got = landing(e)
    assert len(got) == 1 and "exited 3" in got[0]["text"] and "rule X broken" in got[0]["text"], got


def test_a_waiting_batch_cuts_the_checks_short():
    e = engine()
    marker = os.path.join(WORK, "ran-while-waiting")
    cmd = subprocess.list2cmdline([sys.executable, "-c", f"open(r'{marker}', 'w').write('x'); raise SystemExit(1)"])
    stub_browse(e, "console error: first\n1 problem(s).\n")
    e._landing_checks("http://127.0.0.1:5001", [], {}, WORK, WORK)
    assert len(landing(e)) == 1
    e.cfg.data["landing_checks"]["commands"] = [cmd]
    e.create_item("waits", task_type="feature", status="ready")
    assert e._batch_waits()
    stub_browse(e, "0 problem(s).\n")                                    # would clear the seen list if it ran
    e._landing_checks("http://127.0.0.1:5001", [], dict(os.environ), WORK, WORK)
    assert not os.path.exists(marker), "a command ran while a batch waited"
    stub_browse(e, "console error: first\n1 problem(s).\n")
    e._landing_checks("http://127.0.0.1:5001", [], {}, WORK, WORK)       # skipped too: nothing new, and not re-raised
    assert len(landing(e)) == 1, landing(e)


def test_the_commands_setting_is_trusted_like_batch_checks():
    assert "landing_checks" in config.GATED and "batch_checks" in config.GATED
    assert config.DEFAULTS["landing_checks"] == {"commands": []}
    marker = os.path.join(WORK, "ran-landing")
    cmd = subprocess.list2cmdline([sys.executable, "-c", f"open(r'{marker}', 'w').write('x')"])
    e = engine(cfg={"task_types_version": config.DEFAULTS["task_types_version"], "skills_seeded": True,
                    "landing_checks": {"commands": [cmd]}, "batch_checks": [cmd]})
    assert e.cfg.trusted is False
    assert e.cfg["landing_checks"]["commands"] == [] and e.cfg["batch_checks"] == []
    assert "landing_checks.commands" in [c["key"] for c in e.cfg.trust_info["changes"]], e.cfg.trust_info["changes"]
    assert not e._landing_wanted() and not os.path.exists(marker)


def test_web_gates_off_changes_no_plan_text():
    e = engine()
    assert config.DEFAULTS["goal_runs"]["web_gates"] is False and e.goal_runs_cfg()["web_gates"] is False
    before = e.findings_section()
    stub_browse(e, "console error: boom\n1 problem(s).\n")
    e._landing_checks("http://127.0.0.1:5001", [], {}, WORK, WORK)
    assert len(landing(e)) == 1
    assert e.findings_section() == before == ""
    assert "boom" in open(os.path.join(e.cfg.dir, "landing-findings.md"), encoding="utf-8").read()   # the file still has it
    e.cfg.data["goal_runs"]["web_gates"] = True
    on = e.findings_section()
    assert "boom" in on and "#0.1" in on, on
    e.dismiss_findings([{"id": "#0.1", "why": "test"}])
    assert e.findings_section() == "" and landing(e) == []


def test_goal_end_with_a_key_in_the_tree_is_one_finding_without_the_value():
    e = engine(files={"a.py": "# a\n", "src/old.py": "k = '" + KEY + "'\n", "src/ok.py": "x = 1\n"})
    run = {"goal": "g", "wave": 1, "state": "running", "plans": []}
    e._end_run(run, "done", "")                                           # starts the scan on a thread
    e._scan_tree()                                                        # the same scan, to wait for it
    e._scan_tree()                                                        # a second scan raises nothing new
    got = landing(e)
    assert len(got) == 1 and "src/old.py:1 AWS access key" in got[0]["text"], got
    assert KEY not in json.dumps(got) and got[0]["source"] == "tree scan"
    assert "src/old.py" in e.findings_section()                           # a leaked key is planned even with web_gates off


if __name__ == "__main__":
    if os.path.exists(WORK):
        shutil.rmtree(WORK, onexc=force)
    os.makedirs(WORK)
    for name, fn in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
        fn()
        print("OK", name)
    sys.stdout.flush()
    os._exit(0)
