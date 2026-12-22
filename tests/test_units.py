"""Fast checks of the pure helpers and the HTTP guard. No agents, no git. Run: python tests/test_units.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
TMP = os.path.join(os.path.dirname(HERE), ".tmp")
os.makedirs(TMP, exist_ok=True)

from aos import providers, server  # noqa: E402
from aos.config import DEFAULTS, normalize_task_types  # noqa: E402
from aos.engine import _clean, argv_starts_with, claims_overlap, repo_overview, split_command  # noqa: E402
from tool_skip import have  # noqa: E402

# Claims and globs
assert _clean("./.gitignore") == ".gitignore" and _clean(".github/ci.yml") == ".github/ci.yml"
assert claims_overlap("src/Foo.cs", "src/foo.cs") == (os.name == "nt")
assert not claims_overlap("src/*.py", "src/sub/other.py")
assert claims_overlap("src/**/*.py", "src/sub/other.py")
assert claims_overlap("src", "src/a.py") and not claims_overlap("docs/*.md", "src/*.py")
assert not claims_overlap(".gitignore", "gitignore")

# Check allowlist
s = split_command
assert argv_starts_with(s("python -m pytest -q"), s("python -m pytest"))
assert not argv_starts_with(s("python -c print(1)"), s("python -m pytest"))
assert not argv_starts_with(s("python-evil x"), s("python"))
assert argv_starts_with(s(r'"C:\Py 3\python.exe" -m pytest'), s("python -m pytest"))

# File blocks: no writes outside the worktree, into .git or onto the brief, in any case
wt = tempfile.mkdtemp(dir=TMP)
reply = "".join(f"=== FILE: {p} ===\nx\n=== END FILE ===\n" for p in
                [".GIT/config", "./.AOS-Task.md", "../evil.txt", "a/../../evil2.txt", "ok/a.py", "  .gitignore"])
assert providers.apply_file_blocks(wt, reply) == ["ok/a.py", ".gitignore"], providers.apply_file_blocks(wt, reply)

# Text mode sends the files a claimed glob names
os.makedirs(os.path.join(wt, "src"), exist_ok=True)
open(os.path.join(wt, "src", "m.py"), "w").write("print(1)")
assert "src/m.py" in providers.text_mode_contents(wt, ["src/*.py"])

# JSON and output parsing
assert providers.extract_json('blah ```json\n{"a": [1]}\n``` tail') == {"a": [1]}
assert providers.extract_json("no json here") is None
# A long reply with a quote left unescaped inside a string, and a raw line break, is repaired, not lost.
_bad = '{"work_items": [{"title": "t"}], "records": [{"text": "uses "OK"/"!" text\nhere"}], "n": 2}'
assert providers.extract_json(_bad) == {"work_items": [{"title": "t"}],
                                        "records": [{"text": 'uses "OK"/"!" text\nhere'}], "n": 2}
assert "not valid JSON" in providers.json_error(_bad) and providers.json_error('{"a": 1}') == ""
assert providers.extract_json('note {"a": 1} and {"b": 2}') == {"a": 1}
res, conv = providers.parse_output(json.dumps({"type": "result", "result": "done", "session_id": "c1"}))
assert res == "done" and conv == "c1", (res, conv)

# Report types keep produces after a save that dropped it
tt = normalize_task_types({"code-review": {k: v for k, v in DEFAULTS["task_types"]["code-review"].items()
                                           if k != "produces"}})
assert tt["code-review"].get("produces") == "report"
tt = normalize_task_types({"code-review": dict(DEFAULTS["task_types"]["code-review"], produces="code")})
assert tt["code-review"]["produces"] == "code"

# Orchestrator file list skips .meta files and assets but counts them
ov = repo_overview(["Assets/Scripts/A.cs", "Assets/Scripts/A.cs.meta", "Assets/Art/b.png", "README.md"])
assert "A.cs.meta" not in ov and "b.png" not in ov and "Assets/Scripts/A.cs" in ov and "Assets/Art: 1" in ov


# HTTP guard: token, Host and Origin
class FakeApp:
    def summary(self):
        return {"ok": True}


httpd = server.ExclusiveServer(("127.0.0.1", 0), server.make_handler(FakeApp(), 0))
port = httpd.server_address[1]
httpd.RequestHandlerClass = server.make_handler(FakeApp(), port)
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def call(path, headers=None, method="GET"):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers or {}, method=method,
                                 data=b"{}" if method == "POST" else None)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


code, page = call("/")
assert code == 200 and server.TOKEN in page and "__AOS_TOKEN__" not in page
tok = {"X-AOS-Token": server.TOKEN}
assert call("/api/app")[0] == 403                                       # no token
assert call("/api/app", tok)[0] == 200
assert call("/api/app", {**tok, "Origin": "http://localhost:3000"})[0] == 403
assert call("/api/app", {**tok, "Origin": f"http://127.0.0.1:{port}"})[0] == 200
assert call("/api/app", {**tok, "Host": f"evil.example:{port}"})[0] == 403
assert call("/api/batch", {"Origin": f"http://127.0.0.1:{port}"}, "POST")[0] == 403
httpd.shutdown()
print("OK")

# Guard decisions (both payload shapes)
from aos import guard, testing  # noqa: E402
wt2 = os.path.join(TMP, "wt-guard")
imp = {"sid": 1, "role": "implementer", "worktree": wt2, "protect": [".git", ".claude/settings.json", ".aos"]}
rev = dict(imp, role="reviewer")
D = guard.decide
assert D(imp, "Bash", {"command": "git status && git diff"}) == ""
assert "coordinator" in D(imp, "Bash", {"command": "cd x && git reset --hard HEAD~1"})
assert "coordinator" in D(imp, "run_command", {"CommandLine": "git push origin main"})
assert "coordinator" in D(imp, "Bash", {"command": "git -C . checkout -- a.py"})
assert D(imp, "Bash", {"command": "git add a.py"}) == ""
assert D(imp, "Bash", {"command": "python -m pytest tests/x.py"}) == ""
assert "outside your worktree" in D(imp, "Write", {"file_path": os.path.join(TMP, "elsewhere.py")})
assert "protected" in D(imp, "Edit", {"file_path": os.path.join(wt2, ".claude", "settings.json")})
assert "protected" in D(imp, "write_to_file", {"TargetFile": os.path.join(wt2, ".CLAUDE", "Settings.json")})
assert D(imp, "Write", {"file_path": os.path.join(wt2, "src", "a.py")}) == ""
assert "read and report" in D(rev, "Write", {"file_path": os.path.join(wt2, "a.py")})
assert "read-only" in D(rev, "Bash", {"command": "python fix.py"})
assert D(rev, "Bash", {"command": "git diff HEAD~1"}) == ""
assert "coordinator" in D(rev, "Bash", {"command": "git add ."})
out, err, code = guard.run("claude", imp, {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                           "tool_input": {"command": "git stash"}})
assert code == 2 and "guard" in err
out, err, code = guard.run("claude", dict(imp, purpose="ROLE"), {"hook_event_name": "SessionStart", "source": "compact"})
assert out == "ROLE" and code == 0
out, _, _ = guard.run("agy", imp, {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command",
                                    "args": {"CommandLine": "git rebase main"}}})
assert json.loads(out)["decision"] == "deny"
out, _, _ = guard.run("agy", dict(imp, purpose="ROLE"), {"hookEventName": "PreInvocation", "invocationNum": 0})
assert json.loads(out)["injectSteps"][0]["systemMessage"]["systemMessage"] == "ROLE"
assert guard.run("agy", dict(imp, purpose="ROLE"), {"hookEventName": "PreInvocation", "invocationNum": 2})[0] == "{}"
# Protected paths reach text-mode agents too
assert providers.apply_file_blocks(wt, "=== FILE: .claude/settings.json ===\nx\n=== END FILE ===",
                                   [".claude/settings.json"]) == []

# Test counting and names
diff = """diff --git a/tests/test_shop.py b/tests/test_shop.py
--- a/tests/test_shop.py
+++ b/tests/test_shop.py
+def test_price_never_negative():
+    pass
+@pytest.mark.parametrize("n", [1, 2, 3])
+def test_bulk(n):
-def test_getter():
diff --git a/Assets/Tests/ShopTests.cs b/Assets/Tests/ShopTests.cs
+++ b/Assets/Tests/ShopTests.cs
+    [Test]
+    public void Buy_RejectsWhenBroke()
+    [TestCase(1)]
+    [TestCase(2)]
+    public void Sell_Works(int n)
diff --git a/src/shop.py b/src/shop.py
+def test_helper_not_a_test_file():
"""
assert testing.count_changes(diff) == (4, 1), testing.count_changes(diff)
assert testing.is_test_file("Assets/Tests/EditMode/ShopTests.cs") and not testing.is_test_file("src/shop.py")
print("OK guard and testing")

# Skills: found in the project and the user's folder, given to each CLI its own way
from aos import skills  # noqa: E402
sk_repo = os.path.join(TMP, "skrepo")
os.makedirs(os.path.join(sk_repo, ".claude", "skills", "demo-skill", "references"), exist_ok=True)
open(os.path.join(sk_repo, ".claude", "skills", "demo-skill", "SKILL.md"), "w").write(
    "---\nname: demo-skill\ndescription: \"Does the demo thing well\"\n---\n# Demo\nStep one.\n")
skills._CACHE.clear()
found = skills.discover(sk_repo)
assert found["demo-skill"]["description"] == "Does the demo thing well" and found["demo-skill"]["scope"] == "project"
wt3 = tempfile.mkdtemp(dir=TMP)
assert "Skill tool" in skills.brief_section(["demo-skill"], sk_repo, wt3, "claude", False)
agy_text = skills.brief_section(["demo-skill", "missing-one"], sk_repo, wt3, "agy", False)
assert os.path.isfile(os.path.join(wt3, ".agents", "plugins", "aos-guard", "skills", "demo-skill", "SKILL.md"))
assert "read .agents/plugins/aos-guard/skills/demo-skill/SKILL.md" in agy_text and "missing-one" in agy_text
assert "Step one." in skills.brief_section(["demo-skill"], sk_repo, wt3, "", True)
assert skills.brief_section(["missing-one"], sk_repo, wt3, "claude", False) == ""
# Lean Claude Code sessions start with skills off, so the brief carries the whole skill and its folder.
_inl = skills.brief_section(["demo-skill"], sk_repo, wt3, "claude", False, inline=True)
assert "Step one." in _inl and "Skill tool" not in _inl and "name: demo-skill" not in _inl, _inl
assert found["demo-skill"]["dir"].replace("\\", "/") in _inl
print("OK skills")

# Lean sessions: only the role's tools, only named MCP servers, no connectors or skill list.
from aos.engine import READ_TOOLS, WORK_TOOLS, mcp_definitions  # noqa: E402
_mr = tempfile.mkdtemp(dir=TMP)
json.dump({"mcpServers": {"unity-mcp": {"command": "u"}, "other": {"command": "o"}}},
          open(os.path.join(_mr, ".mcp.json"), "w"))
# A repo's .mcp.json counts only for servers the user approved in ~/.claude.json (tests/test_trust.py).
assert mcp_definitions(["unity-mcp", "nowhere"], _mr).get("unity-mcp") != {"command": "u"}
assert mcp_definitions([], _mr) == {}
assert "Edit" in WORK_TOOLS and "Edit" not in READ_TOOLS and "Write" not in READ_TOOLS
print("OK lean sessions")

# Token use from each CLI's output
cl = '{"type":"assistant"}\n{"type":"result","result":"done","usage":{"input_tokens":5,"cache_read_input_tokens":1000,"cache_creation_input_tokens":200,"output_tokens":50},"total_cost_usd":0.01}'
assert providers.parse_usage(cl) == {"input": 5, "cache_read": 1000, "cache_write": 200, "output": 50, "cost_usd": 0.01}
ag = '{"event":"result","result":{"status":"SUCCESS","usage":{"input_tokens":900,"output_tokens":40,"thinking_tokens":60,"cache_read_tokens":300}}}'
assert providers.parse_usage(ag) == {"input": 900, "cache_read": 300, "cache_write": 0, "output": 100, "cost_usd": None}
agj = '{"conversation_id":"x","status":"SUCCESS","response":"","usage":{"input_tokens":10,"output_tokens":2},"denied_actions":[]}'
assert providers.parse_usage(agj)["input"] == 10
assert providers.parse_usage("plain ollama text") is None
from aos.engine import _question  # noqa: E402
assert _question("work done\n**QUESTION:** Up or down?") == "Up or down?"
assert _question("no questions") == ""
print("OK usage and questions")

# The dashboard's script must parse (a stray line break inside a string once froze the whole page).
import re as _re, shutil as _sh, subprocess as _sp  # noqa: E402
_node = _sh.which("node")
if have("node", _node):
    _html = open(os.path.join(os.path.dirname(__file__), "..", "aos", "static", "index.html"), encoding="utf-8").read()
    _js = os.path.join(tempfile.mkdtemp(), "dash.js")
    open(_js, "w", encoding="utf-8").write("\n".join(_re.findall(r"<script>(.*?)</script>", _html, _re.S)))
    _r = _sp.run([_node, "--check", _js], capture_output=True, text=True)
    assert _r.returncode == 0, _r.stderr
    print("OK dashboard script parses")

# Reasoning effort: Claude gets --effort before the prompt; CLIs without it get nothing; bad values are ignored.
_cl = DEFAULTS["providers"]["claude"]
_c = providers.build_command(_cl, "claude-opus-5-6", "b.md", effort="high")
assert _c[_c.index("--effort") + 1] == "high", _c
assert "--effort" not in providers.build_command(_cl, "m", "b.md", effort="")
assert "--effort" not in providers.build_command(_cl, "m", "b.md", effort="huge")
_old = {k: v for k, v in _cl.items() if k != "effort_args"}          # a saved config from before the setting
assert "--effort" in providers.build_command(_old, "m", "b.md", plan=True, effort="low")
_ag = providers.build_command(DEFAULTS["providers"]["antigravity"], "g", "b.md", effort="max")
assert "--effort" not in _ag
_r = providers.build_command(_cl, "m", "b.md", plan=True, conv="abc", effort="xhigh")
assert "--resume" in _r and "--effort" in _r
print("OK effort")

# ChatGPT (Codex CLI): command shape, effort as a config override, its JSONL output and usage.
_cx = DEFAULTS["providers"]["chatgpt"]
_c = providers.build_command(_cx, "gpt-x", "b.md", effort="high")
assert _c[:2] == ["codex", "exec"] and _c[-1] == "-" and "model_reasoning_effort=high" in _c and "workspace-write" in _c, _c
assert "model_reasoning_effort=ultra" not in providers.build_command(_cx, "gpt-x", "b.md", effort="ultra")
assert "read-only" in providers.build_command(_cx, "gpt-x", "b.md", plan=True)
_out = "\n".join(json.dumps(o) for o in [
    {"type": "thread.started", "thread_id": "th-1"},
    {"type": "item.completed", "item": {"type": "reasoning", "text": "thinking"}},
    {"type": "item.completed", "item": {"type": "agent_message", "text": "All done."}},
    {"type": "turn.completed", "usage": {"input_tokens": 1000, "cached_input_tokens": 600, "output_tokens": 50,
                                         "reasoning_output_tokens": 20}}])
assert providers.parse_output(_out) == ("All done.", "th-1"), providers.parse_output(_out)
assert providers.parse_usage(_out) == {"input": 400, "cache_read": 600, "cache_write": 0, "output": 70, "cost_usd": None}
assert providers.cli_missing({"cmd": ["no-such-cli-aos-test"]}) == "no-such-cli-aos-test"
from aos.models import parse_listing as _pl  # noqa: E402
assert [m["id"] for m in _pl('{"models": [{"slug": "gpt-a", "display_name": "GPT A"}, {"slug": "gpt-b"}]}')] == ["gpt-a", "gpt-b"]
_ls = _pl('{"models": [{"slug": "a", "visibility": "list", "supported_reasoning_levels": [{"effort": "low"}, {"effort": "max"}]}, {"slug": "secret", "visibility": "hide"}]}')
assert _ls == [{"id": "a", "label": "", "efforts": ["low", "max"]}], _ls
print("OK chatgpt provider")

# Readable logs: each CLI's output becomes steps (start, what it said, tools with input and output, result).
from aos import logview  # noqa: E402
_claude_log = "\n".join(["$ claude -p --model m", "(cwd C:/w)", "", json.dumps({"type": "system", "subtype": "init", "model": "m", "cwd": "C:/w", "tools": ["Bash"]}),
    json.dumps({"type": "rate_limit_event"}),
    json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Reading the code."},
                {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "python -m pytest -q"}}]}}),
    json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "1 failed", "is_error": True}]}}),
    json.dumps({"type": "result", "subtype": "success", "result": "Done.", "duration_ms": 60000, "total_cost_usd": 0.5,
                "usage": {"input_tokens": 10, "output_tokens": 5}})])
_r = logview.parse(_claude_log)
assert _r["command"] == "claude -p --model m" and _r["cwd"] == "C:/w", _r
assert [s["kind"] for s in _r["steps"]] == ["start", "say", "tool", "result"], _r["steps"]
_t = _r["steps"][2]
assert _t["title"] == "Ran: python -m pytest -q" and _t["output"] == "1 failed" and _t["error"], _t
assert "$0.500" in _r["steps"][3]["title"]
_agy_log = "\n".join([json.dumps({"event": "init", "init": {"model": "g"}}),
    json.dumps({"event": "step_update", "step_update": {"step_index": 3, "state": "ACTIVE", "step_type": "tool", "tool_name": "read_file",
                "tool_info": {"parameters": {"Path": "C:/w/a.py"}}}}),
    json.dumps({"event": "step_update", "step_update": {"step_index": 3, "state": "DONE", "step_type": "tool", "tool_name": "read_file",
                "duration_seconds": 0.5, "tool_info": {"parameters": {"Path": "C:/w/a.py"}, "output": "9 lines"}}}),
    json.dumps({"event": "step_update", "step_update": {"step_index": 4, "state": "ACTIVE", "step_type": "agent_response", "text_delta": "All "}}),
    json.dumps({"event": "step_update", "step_update": {"step_index": 4, "state": "ACTIVE", "step_type": "agent_response", "text_delta": "done."}}),
    json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "All done."}})])
_r = logview.parse(_agy_log)
assert [s["kind"] for s in _r["steps"]] == ["start", "tool", "say", "result"], _r["steps"]
assert _r["steps"][1]["title"] == "Read a.py" and _r["steps"][1]["secs"] == 0.5 and _r["steps"][2]["text"] == "All done."
_r = logview.parse("\n".join(json.dumps(o) for o in [
    {"type": "thread.started", "thread_id": "x"},
    {"type": "item.started", "item": {"id": "i1", "type": "command_execution", "command": "ls"}},
    {"type": "item.completed", "item": {"id": "i1", "type": "command_execution", "command": "ls", "aggregated_output": "a.py", "exit_code": 0}},
    {"type": "item.completed", "item": {"id": "i2", "type": "agent_message", "text": "Fine."}}]))
assert [s["kind"] for s in _r["steps"]] == ["start", "tool", "say"] and _r["steps"][1]["output"] == "a.py", _r["steps"]
_r = logview.parse("ERROR: main moved while the batch ran\n")
assert _r["steps"][0]["kind"] == "output" and _r["steps"][0]["error"]
print("OK readable logs")

# VGAC task type: config upgrade, the guard's one allowed command, and when its items may start.
import re as _re  # noqa: E402
import shutil as _sh  # noqa: E402
import subprocess as _sp  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402
from aos import guard as _guard  # noqa: E402
from aos.config import LOOK_HELPER, VGAC_HELPER  # noqa: E402
from aos.engine import Engine  # noqa: E402
_vr = tempfile.mkdtemp(dir=TMP)
_sp.run(["git", "init", "-q", "-b", "main", _vr], check=True)
open(os.path.join(_vr, "a.txt"), "w").write("a\n")
_sp.run(["git", "-C", _vr, "add", "-A"], check=True)
_sp.run(["git", "-C", _vr, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "i"], check=True)
os.makedirs(os.path.join(_vr, ".aos"))
_old = {"task_types_version": 2, "skills_seeded": True, "task_types": {
    k: v for k, v in DEFAULTS["task_types"].items() if k != "vgac"}}
_old["task_types"]["asset-3d"] = dict(_old["task_types"]["asset-3d"], skills=["vgac-unity-assets"])
json.dump(_old, open(os.path.join(_vr, ".aos", "config.json"), "w"))
_e = Engine(_vr)
_tt = _e.cfg["task_types"]
assert _tt["vgac"]["skills"] == ["vgac-unity-assets"] and _tt["asset-3d"]["skills"] == [], (_tt["vgac"].get("skills"), _tt["asset-3d"].get("skills"))
assert _tt["vgac"]["produces"] == "report" and _tt["vgac"]["max_running"] == 2
assert "all of them up front" in _tt["vgac"]["brief"] and "one at a time" not in _tt["vgac"]["brief"]
# The real Claude provider gets the lean flags (a fake provider never reaches this code).
_cp = _e.cfg["providers"]["claude"]
assert _e._lean_on(_cp)
_lc = _e._lean(["claude", "-p"], _cp, 999, "Read,Grep", ["nowhere"], skills_off=True)
assert _lc[:6] == ["claude", "--strict-mcp-config", "--mcp-config", os.path.join(_e.guard_dir, "s999-mcp.json"),
                   "--tools", "Read,Grep"] and "--disable-slash-commands" in _lc, _lc
assert json.load(open(os.path.join(_e.guard_dir, "s999-mcp.json"))) == {"mcpServers": {}}
_e.cfg.data["lean_sessions"] = False
assert not _e._lean_on(_cp) and _e._lean(["claude", "-p"], _cp, 999, "Read") == ["claude", "-p"]
_e.cfg.data["lean_sessions"] = True
# A version 5 config saved the one-at-a-time vgac type: it moves to queueing on both cards, and a user's own
# changes (tier, an edited brief elsewhere, a different max_running) stay.
from aos.config import VGAC_ABOUT, VGAC_ABOUT_OLD, VGAC_QUEUE, VGAC_QUEUE_OLD
_v5 = tempfile.mkdtemp(dir=TMP)
os.makedirs(os.path.join(_v5, ".aos"))
_vg = dict(DEFAULTS["task_types"]["vgac"], max_running=1, about=VGAC_ABOUT_OLD,
           brief="My note.\n" + DEFAULTS["task_types"]["vgac"]["brief"].replace(VGAC_QUEUE, VGAC_QUEUE_OLD))
_vg["tiers"] = dict(_vg["tiers"], cheap={"provider": "claude", "model": "claude-haiku-5-5"})
json.dump({"task_types_version": 5, "skills_seeded": True, "task_types": dict(DEFAULTS["task_types"], vgac=_vg)},
          open(os.path.join(_v5, ".aos", "config.json"), "w"))
from aos.config import Config as _Cfg
_m = _Cfg(_v5)["task_types"]["vgac"]
assert _m["max_running"] == 2 and _m["about"] == VGAC_ABOUT, (_m["max_running"], _m["about"])
assert _m["brief"].startswith("My note.\n") and VGAC_QUEUE in _m["brief"] and VGAC_QUEUE_OLD not in _m["brief"]
assert _m["tiers"]["cheap"]["model"] == "claude-haiku-5-5"
assert json.load(open(os.path.join(_v5, ".aos", "config.json")))["task_types_version"] == DEFAULTS["task_types_version"]
_vg3 = dict(_vg, max_running=3)
json.dump({"task_types_version": 5, "skills_seeded": True, "task_types": dict(DEFAULTS["task_types"], vgac=_vg3)},
          open(os.path.join(_v5, ".aos", "config.json"), "w"))
assert _Cfg(_v5)["task_types"]["vgac"]["max_running"] == 3
# Version 6 waited on the builds inside the session; version 7 hands the waiting to AOS.
from aos.config import VGAC_QUEUE_V6
_vg6 = dict(_vg, max_running=2, brief=DEFAULTS["task_types"]["vgac"]["brief"].replace(VGAC_QUEUE, VGAC_QUEUE_V6))
_vg6.pop("max_pending_builds", None)
json.dump({"task_types_version": 6, "skills_seeded": True, "task_types": dict(DEFAULTS["task_types"], vgac=_vg6)},
          open(os.path.join(_v5, ".aos", "config.json"), "w"))
_m6 = _Cfg(_v5)["task_types"]["vgac"]
assert "VGAC_WAIT:" in _m6["brief"] and VGAC_QUEUE_V6 not in _m6["brief"] and _m6["max_pending_builds"] == 6
# Version 7 ran the Unity lane with -nographics: version 8 turns graphics on and adds the picture note to an
# unedited brief, but keeps a user's own brief and an explicit graphics: false.
from aos.config import UNITY_EDITOR_BRIEF, UNITY_EDITOR_BRIEF_OLD
_ue7 = dict(DEFAULTS["task_types"]["unity-editor"], brief=UNITY_EDITOR_BRIEF_OLD)
_ue7.pop("graphics")
json.dump({"task_types_version": 7, "skills_seeded": True, "task_types": dict(DEFAULTS["task_types"], **{"unity-editor": _ue7})},
          open(os.path.join(_v5, ".aos", "config.json"), "w"))
_m7 = _Cfg(_v5)["task_types"]["unity-editor"]
assert _m7["graphics"] is True and _m7["brief"] == UNITY_EDITOR_BRIEF and "RenderTexture" in _m7["brief"]
json.dump({"task_types_version": 7, "skills_seeded": True, "task_types": dict(DEFAULTS["task_types"], **{
    "unity-editor": dict(_ue7, graphics=False, brief="Mine.")})}, open(os.path.join(_v5, ".aos", "config.json"), "w"))
_c7 = _Cfg(_v5)
_m7 = _c7["task_types"]["unity-editor"]
# A hand-edited file is not trusted yet, so the gated graphics key stays at AOS's default until it is.
assert _c7.trusted is False and _m7["graphics"] is True and _m7["brief"] == "Mine.", (_c7.trusted, _m7["graphics"])
_c7.accept_trust(_c7.trust_info["sha"])
assert _c7.trusted and _c7["task_types"]["unity-editor"]["graphics"] is False
# Helpers are pinned to their real files (the bundled skill here); a vgac.py anywhere else is not the helper.
_VP = _guard.helper_paths("vgac.py")[0].replace("\\", "/")
for _c, _ok in [(f'python -X utf8 "{_VP}" health', True), (f"py {_VP} status 3", True),
                ("py F:/s/vgac.py status 3", False), ("python evil.py", False), ('python -c "x"', False),
                (f"python {_VP}.bak", False), (f"python -X utf8 {_VP} health > F:/x", False)]:
    assert bool(_re.match(VGAC_HELPER, _c, _re.I)) == _ok, _c
_sess = {"role": "report", "worktree": _vr, "allow_run": [VGAC_HELPER]}
assert _guard.check_command(_sess, f"python -X utf8 {_VP} build 3") == ""
assert _guard.check_command(_sess, "python -X utf8 F:/s/vgac.py build 3") != ""
assert _guard.check_command(_sess, f"python -X utf8 {_VP} build 3 && python evil.py") != ""
assert _guard.check_command(dict(_sess, allow_run=[]), "python F:/s/vgac.py health") != ""
assert _guard.check_write(_sess, "Assets/x.prefab") != ""          # still writes nothing itself
# The script on its own is refused, and the refusal says how to run it (a #152 reporter read it as "no VGAC").
_r = _guard.check_command(_sess, "vgac.py health")
assert "python -X utf8 <full path>/vgac.py" in _r, _r
assert "You may still run" not in _guard.check_command(dict(_sess, allow_run=[]), "vgac.py health")
assert _guard.helper_scripts([VGAC_HELPER, LOOK_HELPER, VGAC_HELPER]) == ["vgac.py", "look.py"]
# look colors only reads, so a report session may run it; a redirect out of it is still refused.
_LP = _guard.helper_paths("look.py")[0].replace("\\", "/")
_lsess = {"role": "report", "worktree": _vr, "allow_run": [LOOK_HELPER]}
assert _guard.check_command(_lsess, f"python -X utf8 {_LP} colors src --tokens t.json") == ""
assert _guard.check_command(_lsess, f"python -X utf8 {_LP} colors src > out.txt") != ""
# The forms sessions s207, s212 and s292 wrote and were refused: the path in a literal variable, or a cd first.
_V = os.path.dirname(_VP)
for _c in [f'S="{_V}/vgac.py"; python -X utf8 "$S" projects 2>&1 | head -c 3000',
           f'$s="{_V}\\vgac.py"; python -X utf8 $s health; python -X utf8 $S projects',
           f'$s = \'{_V}/vgac.py\'; python -X utf8 $s health',
           f'cd "{_V}" && python -X utf8 vgac.py make -h | head -80',
           f'cd {_V} && python -X utf8 ./vgac.py looks']:
    assert _guard.check_command(_sess, _c) == "", (_c, _guard.check_command(_sess, _c))
for _c in ['S="F:/s/vgac.py"; python -X utf8 "$S" health && python evil.py',     # other commands still checked
           'S=$(echo F:/s/vgac.py); python -X utf8 "$S" health',                  # not a literal
           'S="F:/s/vgac.py"; python -X utf8 "$T" health',                        # unknown variable
           'cd somewhere && python -X utf8 vgac.py health',                        # relative cd, no known folder
           'python -X utf8 vgac.py health',                                        # no cd at all
           f'S="{_V}/vgac.py"; python -X utf8 "$S" projects > "$AOS_SCRATCH/p.txt"',  # read-only: no redirects
           f'$s = \'{_V}/vgac.py\'; python -X utf8 ${{s}} health']:                 # no ${...}
    assert _guard.check_command(_sess, _c) != "", _c
assert _guard.check_command(dict(_sess, allow_run=[]), 'S="F:/s/vgac.py"; python -X utf8 "$S" health') != ""
# The reporter card names the scripts, so it no longer contradicts the VGAC brief.
from aos import providers as _prov
assert "vgac.py" in _prov.REPORT_COMMANDS_NOTE.format(scripts="vgac.py")

class _Ok(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
_srv = ThreadingHTTPServer(("127.0.0.1", 0), _Ok)
threading.Thread(target=_srv.serve_forever, daemon=True).start()
_dead = "http://127.0.0.1:9/api/health"
_c = _e.cfg.data
_c["task_types"]["vgac"]["needs_service"] = {"name": "VGAC", "url": _dead}
_e.cfg.update(_c)
_i = _e.store.get("work_items", _e.create_item("make a goblin", task_type="vgac"))
_w = _e._why_waiting(_i, set(), {})
assert "VGAC is not running" in _w, _w
_c["task_types"]["vgac"]["needs_service"]["url"] = f"http://127.0.0.1:{_srv.server_port}/api/health"
_e.cfg.update(_c)
assert _e._why_waiting(_i, set(), {}) == "", _e._why_waiting(_i, set(), {})
_j = _e.create_item("make a chest", task_type="vgac")
_e.store.update("work_items", _j, status="running")
assert _e._why_waiting(_i, set(), {}) == "", _e._why_waiting(_i, set(), {})     # 2 at a time now
_e.store.update("work_items", _e.create_item("make a lamp", task_type="vgac"), status="running")
assert "2 at a time" in _e._why_waiting(_i, set(), {}), _e._why_waiting(_i, set(), {})
assert "GPU time" in _e.cfg["task_types"]["vgac"]["plan_notes"] and "Blender" in _e.cfg["task_types"]["asset-3d"]["plan_notes"]
assert "{type_notes}" in providers.PLAN_BRIEF and "vgac" not in providers.PLAN_BRIEF   # notes go on the types

# Prompt wording: the point of each part is there, in the static part that sessions share.
from aos import testing as _testing
from aos.policy import Policy as _Policy
_plan = providers.PLAN_BRIEF
_cover = _plan[:_plan.index("Guidance:")]
for _part in ("caller", "error", "migration", "docs", "removal", "sentence by sentence"):
    assert _part in _cover, _part                                            # cover the whole change
assert "10. Questions" in _plan and "11. next:" in _plan                      # numbers others refer to
_mark = _plan[_plan.index("3. pass_mark"):_plan.index("4. tests")]
assert "2 to 6" in _mark and "failure" in _mark and "4,000" in _mark, _mark
assert "comes with a test" in _testing.PLAN_RULES or "has its test" in _testing.PLAN_RULES
for _text in (providers.PLAN_REQUEST, providers.PLAN_NEXT):
    assert "cannot see" not in _text and "report's" in _text                   # name the file, copy the findings
_impl = providers.IMPLEMENTER_RULES
_how = _impl[:_impl.index("## Rules")]
for _part in ("neighbour", "user of what you change", "NEEDS_FILE", "docs", "comes with a test", "own diff"):
    assert _part in _how, _part
for _text in (providers.IMPLEMENTER_ITEM, providers.REPORT_ITEM, providers.REVIEW_ITEM, providers.REVIEW_ITEM_DONE,
              providers.RESUME_ITEM):
    assert "{model}" not in _text and "{tier}" not in _text, _text[:80]
_rules = _Policy(_e.cfg).review_rules()
assert len(_rules.splitlines()) <= 15 and "commits" not in _rules and "rounds" not in _rules, _rules
_review = providers.REVIEW_BRIEF
assert "model-router" not in _review and "Judge only what is in front of you" not in _review
_order = [_review.index(_p) for _p in ("pass-mark condition", "other users", "boundary", "Tests:", "left undone")]
assert _order == sorted(_order), _order
for _part in ("file and line", "still works is not a finding", 'kind "tests"', "style preferences"):
    assert _part in _review, _part
for _name in ("unclear_pass_mark", "rescope"):
    assert "not drop anything the goal or ticket asks for" in " ".join(providers.CONSULT_OPTIONS[_name].split()), _name
_srv.shutdown()
_e.store.close() if hasattr(_e.store, "close") else None
print("OK vgac task type")

# Read-only roles: quoted patterns stay one argument; sed prints only; git listing commands pass.
C = _guard.check_command
s={'role':'reviewer','worktree':'F:/w'}
cases = [(r'cd F:/w && wc -l a.cs && grep -c "\[Test\]\|\[TestCase" a.cs', True), (r'grep -n "public\|class" a.cs', True),
 ('sed -n 10,40p a.cs', True), ('git branch --show-current', True), ('git branch -a', True), ('git branch newb', False),
 ('git branch -D x', False), ('git check-ignore -v x', True), ('Select-String -Path a.md -Pattern "^-|x"', True),
 ('sed -i s/a/b/ a.cs', False), ("sed -n '1w out.txt' a.cs", False), ("sed 's/a/b/w out' a.cs", False), ("sed -n '5e rm x' a", False),
 ('git diff HEAD~1 -- a.cs | head -50', True), ('git config --get user.name', True), ('git config user.name x', False),
 ('grep "a;b" x && rm -rf /', False), ('echo "x" > f.txt', False), ('python x.py', False), ("grep 'it''s' a", True)]
bad = [(c, C(s, c)) for c, ok in cases if (C(s, c) == "") != ok]
assert not bad, bad
print("OK guard read-only commands")

# unity-editor: the lane keeps ignored files between items; only AOS's wrapper may start Unity.
from aos import git_ops as _go  # noqa: E402
from aos.config import UNITY_HELPER  # noqa: E402
_tt = _e.cfg["task_types"]
assert _tt["unity-editor"]["lane"] and _tt["unity-editor"]["allow_commands"] == [UNITY_HELPER]
_lane = os.path.join(_vr + ".wt", "_lane-unity-editor")
_go.add_worktree(_vr, _lane, "agent/1-a", "main")
os.makedirs(os.path.join(_lane, "Library")); open(os.path.join(_lane, "Library", "x"), "w").write("lib")
open(os.path.join(_vr, ".gitignore"), "w").write("Library/\n")
_sp.run(["git", "-C", _vr, "add", "-A"], check=True)
_sp.run(["git", "-C", _vr, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "ig"], check=True)
open(os.path.join(_lane, "junk.txt"), "w").write("left over")
_go.remove_worktree(_vr, _lane, "agent/1-a")
assert os.path.isfile(os.path.join(_lane, "Library", "x")) and not os.path.exists(os.path.join(_lane, "junk.txt"))
_go.add_worktree(_vr, _lane, "agent/2-b", "main")
assert _go.current_branch(_lane) == "agent/2-b" and os.path.isfile(os.path.join(_lane, ".gitignore"))
assert os.path.isfile(os.path.join(_lane, "Library", "x"))
_go.remove_worktree(_vr, _lane, "agent/2-b")
# Removing an earlier session's lane leaves the lane alone once another item has it: only its old branch goes.
_go.add_worktree(_vr, _lane, "agent/3-c", "main")
_sp.run(["git", "-C", _vr, "branch", "agent/9-old", "main"], check=True)
open(os.path.join(_lane, "work.txt"), "w").write("in progress")
open(os.path.join(_lane, ".gitignore"), "a").write("edited\n")
_go.remove_worktree(_vr, _lane, "agent/9-old")                   # cleared-work deletion of an old session
_go.remove_worktree(_vr, _lane, None, "agent/9-old")             # kept-branch cleanup of an old session
_go.remove_worktree(_vr, _lane)                                  # owner unknown: never reset
assert _go.current_branch(_lane) == "agent/3-c"
assert os.path.isfile(os.path.join(_lane, "work.txt")) and "edited" in open(os.path.join(_lane, ".gitignore")).read()
assert _go.git(_vr, "branch", "--list", "agent/9-old") == ""
_go.remove_worktree(_vr, _lane, "agent/3-c")                     # its own session still resets it
assert not os.path.exists(os.path.join(_lane, "work.txt")) and _go.git(_vr, "branch", "--list", "agent/3-c") == ""
_imp ={"role": "implementer", "worktree": _lane, "deny": DEFAULTS["guard"]["deny_commands"], "allow_run": [UNITY_HELPER]}
assert C(_imp, 'python -X utf8 "F:/AOS x/aos/unity_cmd.py" -executeMethod A.B.Run') == ""
assert C(_imp, '"C:/Program Files/Unity/Editor/Unity.exe" -batchmode -executeMethod A.B') != ""
assert C(dict(_imp, allow_run=[]), "python F:/a/aos/unity_cmd.py -executeMethod A.B") == ""   # python itself is fine
_ue = _e.store.get("work_items", _e.create_item("run generator", task_type="unity-editor"))
_e.tools.exe = lambda n: "C:/fake/Unity.exe"
_other = _e.create_item("another unity run", task_type="unity-editor")
_e.store.update("work_items", _other, status="review")
assert "lane is in use by #%d" % _other in _e._why_waiting(_ue, set(), {}), _e._why_waiting(_ue, set(), {})
_e.store.update("work_items", _other, status="merged")
assert _e._why_waiting(_ue, set(), {}) == ""
# The wrapper fixes the project and drops the session's own -projectPath.
_proj = tempfile.mkdtemp(dir=TMP); os.makedirs(os.path.join(_proj, "ProjectSettings"))
# The fake Unity writes its arguments to the -logFile it is given, and leaves a child process holding the
# console handles behind (as Unity's shader compiler does): the wrapper must not wait for that child.
_bat = os.path.join(_proj, "fake_unity.bat")
open(_bat, "w").write('@echo off\nset ALL=%*\n:loop\nif "%~1"=="" goto done\n'
                      'if "%~1"=="-logFile" echo ARGS %ALL%>"%~2"\nshift\ngoto loop\n:done\n'
                      'start "" /b ping -n 30 127.0.0.1 >nul\nexit /b 3\n')
_t0 = _time0 = __import__("time").time()
_r = _sp.run([sys.executable, os.path.join(os.path.dirname(HERE), "aos", "unity_cmd.py"), "-projectPath", "F:/main",
              "-executeMethod", "A.B"], capture_output=True, text=True,
             env=dict(os.environ, AOS_UNITY_EXE=_bat, AOS_UNITY_PROJECT=_proj, AOS_UNITY_LOG_DIR=_proj))
assert _r.returncode == 3 and "F:/main" not in _r.stdout and _proj in _r.stdout and "-quit" in _r.stdout, _r.stdout
assert __import__("time").time() - _t0 < 20, "the wrapper waited on Unity's leftover child process"
# Graphics: only the coordinator's AOS_UNITY_GRAPHICS=1 drops -nographics; the session's own flags never do.
_args = lambda r: next(l for l in r.stdout.splitlines() if l.startswith("ARGS"))
assert "-nographics" in _args(_r) and "no graphics device" in _r.stdout, _r.stdout
_r = _sp.run([sys.executable, os.path.join(os.path.dirname(HERE), "aos", "unity_cmd.py"), "-nographics",
              "-executeMethod", "A.B"], capture_output=True, text=True,
             env=dict(os.environ, AOS_UNITY_EXE=_bat, AOS_UNITY_PROJECT=_proj, AOS_UNITY_LOG_DIR=_proj,
                      AOS_UNITY_GRAPHICS="1"))
assert "-nographics" not in _args(_r) and "-batchmode" in _args(_r) and "no graphics device" not in _r.stdout, _r.stdout
_r = _sp.run([sys.executable, os.path.join(os.path.dirname(HERE), "aos", "unity_cmd.py"), "AOS_UNITY_GRAPHICS=1",
              "-executeMethod", "A.B"], capture_output=True, text=True,
             env=dict(os.environ, AOS_UNITY_EXE=_bat, AOS_UNITY_PROJECT=_proj, AOS_UNITY_LOG_DIR=_proj,
                      AOS_UNITY_GRAPHICS="yes"))
assert "-nographics" in _args(_r), _r.stdout
# --no-quit: no -quit for a self-exiting -executeMethod, refused without one, and a hard time limit.
_uc = os.path.join(os.path.dirname(HERE), "aos", "unity_cmd.py")
_uenv = dict(os.environ, AOS_UNITY_EXE=_bat, AOS_UNITY_PROJECT=_proj, AOS_UNITY_LOG_DIR=_proj)
_r = _sp.run([sys.executable, _uc, "--no-quit", "-executeMethod", "A.B"], capture_output=True, text=True, env=_uenv)
assert _r.returncode == 3 and "-quit" not in _args(_r) and "--no-quit" not in _args(_r) and "at most 30 minutes" in _r.stdout, _r.stdout
_r = _sp.run([sys.executable, _uc, "--no-quit", "-runTests"], capture_output=True, text=True, env=_uenv)
assert _r.returncode == 2 and "only for -executeMethod" in _r.stdout, _r.stdout
_r = _sp.run([sys.executable, _uc, "--no-quit", "--timeout-min", "x", "-executeMethod", "A.B"], capture_output=True, text=True, env=_uenv)
assert _r.returncode == 2, _r.stdout
_r = _sp.run([sys.executable, _uc, "--no-quit", "--timeout-min", "500", "-executeMethod", "A.B"], capture_output=True,
             text=True, env=dict(_uenv, AOS_UNITY_TIMEOUT_MIN="45"))
assert "at most 45 minutes" in _r.stdout, _r.stdout            # never past the coordinator's limit
_hang = os.path.join(_proj, "hang_unity.bat")
open(_hang, "w").write('@echo off\nping -n 60 127.0.0.1 >nul\nexit /b 0\n')
_t0 = __import__("time").time()
_r = _sp.run([sys.executable, _uc, "--no-quit", "--timeout-min", "0.05", "-executeMethod", "A.B"], capture_output=True,
             text=True, env=dict(_uenv, AOS_UNITY_EXE=_hang))
assert _r.returncode == 124 and "timed out" in _r.stdout and "EditorApplication.Exit" in _r.stdout, _r.stdout
assert __import__("time").time() - _t0 < 30, "the wrapper did not stop a hung Unity"
# Older configs get the --no-quit bullet in their Unity briefs; customised briefs without the anchor are left alone.
import aos.config as _ac  # noqa: E402
assert "--no-quit" in _ac.UNITY_EDITOR_BRIEF and "--no-quit" in _ac.PLAY_BRIEF
assert _e._unity_lane_env("F:/lane", _e.cfg["task_types"]["unity-editor"])["AOS_UNITY_GRAPHICS"] == "1"
assert _e._unity_lane_env("F:/lane", dict(_e.cfg["task_types"]["unity-editor"], graphics="true"))["AOS_UNITY_GRAPHICS"] == "0"
assert _e._unity_lane_env("F:/lane")["AOS_UNITY_GRAPHICS"] == "0"
assert "unity-editor" in _e.cfg["task_types"]["unity-scene"]["plan_notes"] and _e.cfg["task_types"]["unity-editor"]["plan_notes"]
print("OK unity-editor lane")

# Clearing finished work removes the item worktrees nothing shown needs, leaked ones included.
# The scheduler thread starts sessions for queued items every 2 s: under load it would start one in the middle of
# this setup and add a worktree or change a status the count below depends on.
_e.paused = True
_root = _e.cfg.worktree_root
_kept = _e.create_item("still shown")
_gone = _e.create_item("cleared")
import time as _time  # noqa: E402
_live_s = _e.store.insert("sessions", role="implementer", provider="x", model="x", status="running", started=_time.time())
_wts = {}
for _n, _b in ((f"s900-item{_kept}", "agent/k"), (f"s901-item{_gone}", "agent/g"), ("s902-item99999", "agent/o"),
               (f"s{_live_s}-item99998", "agent/l")):
    _wts[_n] = os.path.join(_root, _n)
    _go.add_worktree(_vr, _wts[_n], _b, "main")
_e.store.insert("sessions", role="implementer", provider="x", model="x", status="done", work_item_id=_gone, worktree=_wts[f"s901-item{_gone}"])
_e.store.update("work_items", _gone, status="cancelled", archived=1)
os.makedirs(os.path.join(_root, "s903-item99997", "half"))           # half-removed, not a worktree any more
# A cleared attempt whose worktree its follow-up resumes in (queued, no session yet) keeps that worktree.
_old_try = _e.create_item("replaced attempt")
_wts["resumed"] = os.path.join(_root, f"s904-item{_old_try}")
_go.add_worktree(_vr, _wts["resumed"], "agent/r", "main")
_e.store.update("work_items", _old_try, status="sent_back", archived=1)
_e.create_item("its follow-up", status="proposed", parent_id=_old_try, resume=json.dumps({"worktree": _wts["resumed"], "branch": "agent/r"}))
assert _e.sweep_worktrees() == 3
assert os.path.isdir(_wts[f"s900-item{_kept}"]) and os.path.isdir(_wts[f"s{_live_s}-item99998"])
assert os.path.isdir(_wts["resumed"]), "the worktree a resumed attempt carries on in was swept"
assert not any(os.path.exists(os.path.join(_root, n)) for n in (f"s901-item{_gone}", "s902-item99999", "s903-item99997"))
assert os.path.isdir(_lane) and _e.store.query("SELECT worktree FROM sessions WHERE work_item_id=?", (_gone,))[0]["worktree"] is None
assert _go.git(_vr, "branch", "--list", "agent/g")                    # branches stay until cleared work is deleted
print("OK sweep worktrees")

# Chat answers stream: the command prints events as they happen, and the reply is read from them as written.
from aos.config import DEFAULTS as _D  # noqa: E402
_cc = providers.chat_command(_D["providers"]["claude"], "m", "b", conv="x", max_turns=4)
assert _cc[_cc.index("--output-format") + 1] == "stream-json" and "--verbose" in _cc and "--include-partial-messages" in _cc, _cc
assert "--resume" in _cc and _cc[_cc.index("--max-turns") + 1] == "4", _cc
_ac = providers.chat_command(_D["providers"]["antigravity"], "g", "b")
assert _ac[_ac.index("--output-format") + 1] == "stream-json" and "--verbose" not in _ac and _ac[-1].startswith("-p="), _ac
_off = dict(_D["providers"]["claude"], chat_stream=False)
assert providers.chat_command(_off, "m", "b") == providers.build_command(_off, "m", "b", plan=True)
_cx = providers.chat_command(_D["providers"]["chatgpt"], "m", "b")
assert _cx == providers.build_command(_D["providers"]["chatgpt"], "m", "b", plan=True), _cx   # no --output-format json: as it is
_se = lambda e: json.dumps({"type": "stream_event", "event": e})
_d = lambda t: _se({"type": "content_block_delta", "delta": {"type": "text_delta", "text": t}})
assert providers.stream_reply("") == "" and providers.stream_reply(_se({"type": "message_start"}) + "\n" + _d('{"rep')) == ""
_log = "\n".join([_se({"type": "message_start"}), _d("Let me look."), _se({"type": "message_start"}),
                  _d('```json\n{"reply": "Two items \\"wait\\",\\nthen'), _d(' merge \\u00e9'), _d("\\")])
assert providers.stream_reply(_log) == 'Two items "wait",\nthen merge é', providers.stream_reply(_log)
_log += "\n" + json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": '{"reply": "Done.", "actions": []}'}]}})
assert providers.stream_reply(_log) == "Done."
_su = lambda i, t: json.dumps({"event": "step_update", "step_update": {"step_index": i, "step_type": "agent_response", "text_delta": t}})
assert providers.stream_reply("\n".join([_su(2, "thinking aloud"), _su(5, '{"reply": "Queue'), _su(5, ' is empty.')])) == "Queue is empty."
assert providers.stream_reply(_d("Plain words, no JSON")) == "Plain words, no JSON"
print("OK chat streaming")

# The orchestrator's chat shows every action it suggests (up to 20), not just the first five.
_many = [{"type": "retry", "item": n} for n in range(1, 13)] + [{"type": "bogus"}, "x", {"type": "pause"}]
_acts, _more = Engine._talk_actions(_many)
assert len(_acts) == 13 and _more == 0, (len(_acts), _more)
assert [a["id"] for a in _acts] == list(range(13)) and all(a["status"] == "pending" for a in _acts)
assert _acts[0]["label"] == "Retry #1" and _acts[-1]["label"] == "Pause new sessions"
_acts, _more = Engine._talk_actions([{"type": "retry", "item": n} for n in range(30)])
assert len(_acts) == Engine.TALK_ACTIONS_MAX == 20 and _more == 10, (len(_acts), _more)
assert Engine._talk_actions(None) == ([], 0) and Engine._talk_actions("no") == ([], 0)
print("OK chat actions are not cut to five")
# Orchestrator calls on a CLI that takes its prompt as an argument carry the request itself when it fits,
# and a conversation's size is what its last model call read (Antigravity's per-step usage), not the run total.
_agy = _D["providers"]["antigravity"]
_ic = providers.inline_prompt(_agy, providers.chat_command(_agy, "g", "brief.md"), 'line one\n"quoted" two')
assert _ic[-1] == '-p=line one\n"quoted" two' and "brief.md" not in " ".join(_ic), _ic
_long = "x" * (providers.INLINE_PROMPT_LIMIT + 1)
assert providers.inline_prompt(_agy, ["agy", "-p=Read brief.md"], _long) == ["agy", "-p=Read brief.md"]
assert providers.inline_prompt(_D["providers"]["claude"], ["claude", "-p"], "hi") == ["claude", "-p"]   # stdin
assert providers.inline_prompt(dict(_agy, inline_prompt=False), ["agy", "-p=Read b"], "hi") == ["agy", "-p=Read b"]
_steps = "\n".join(json.dumps({"event": "step_update", "step_update": {"step_type": "agent_response", "state": "DONE",
                    "usage": {"input_tokens": i, "cache_read_tokens": c}}}) for i, c in ((4000, 20000), (5000, 60000)))
_steps += "\n" + json.dumps({"event": "result", "result": {"usage": {"input_tokens": 70000, "cache_read_tokens": 200000}}})
assert providers.last_context(_steps) == 65000, providers.last_context(_steps)
print("OK inline prompt and per-call size")
# Mechanical findings: one diff with the important findings (a skip marker, a secret shown by file and line
# only, a conflict marker) and one clean diff that gives nothing.
from aos import hygiene  # noqa: E402


def _diff(path, body):
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1,2 +1,2 @@\n" + body


_bad = (_diff("tests/test_app.py", " def t():\n+@pytest.mark.skip(reason='later')\n")
        + _diff("src/cfg.py", "+KEY = 'AKIA" + "ABCDEFGHIJKLMNOP'\n")
        + _diff("src/merge.py", "+<<<<<<< HEAD\n+a\n+=======\n+b\n+>>>>>>> branch\n"))
_notes = "\n".join(hygiene.review_notes(hygiene.parse(_bad), []))
assert "tests/test_app.py:2" in _notes and "src/cfg.py:1" in _notes and "AKIA" not in _notes, _notes
assert hygiene.conflict_files(hygiene.parse(_bad)) == [("src/merge.py", 1)]
assert hygiene.review_notes(hygiene.parse(_diff("src/app.py", " x = 1\n+y = 2\n-z = 3\n+z = 4\n")), []) == []
print("OK mechanical findings")
