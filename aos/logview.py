"""Turns a session or batch log into readable steps for the log window.

A log is the command line AOS ran, then whatever the CLI printed: Claude Code's stream-json, Antigravity's
step_update events, Codex's JSON Lines, or plain text (Ollama, batch merges and tests). parse() returns
{"command", "cwd", "steps": [...], "partial"}, each step one of:
  {"kind": "start", "title", "details"}           the session began (model, working folder)
  {"kind": "say", "text"}                        what the agent said
  {"kind": "think", "text"}                      its reasoning, when the CLI shows it
  {"kind": "tool", "title", "name", "input", "output", "error", "secs"}
  {"kind": "context", "title", "text"}           text handed to the agent (a skill it loaded, for example)
  {"kind": "result", "title", "text", "error", "details"}
  {"kind": "error", "text"}
  {"kind": "output", "title", "text", "error"}   plain-text output, split at each "$ command" line
The prompt the session was started with is kept beside the log (prompt_path); the server sends it as
"prompt" and the log window shows it first, open.
Noise (rate-limit pings, token counters, heartbeat events) is left out; the raw log still has it.
"""
import json
import os
import re

MAX = 20_000          # longest text kept in one step; the raw log has the rest
PROMPT_MAX = 200_000  # longest starting prompt sent to the log window


def prompt_path(log_path):
    """Where the prompt a session was started with is kept: beside its log, as <name>.prompt.md."""
    root, ext = os.path.splitext(str(log_path))
    return (root if ext == ".log" else str(log_path)) + ".prompt.md"


def read_prompt(log_path):
    """The prompt saved for a log, or "" when there is none (sessions started before AOS kept them)."""
    try:
        with open(prompt_path(log_path), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _cut(s, n=MAX, where="in the raw log"):
    s = "" if s is None else str(s)
    return s if len(s) <= n else s[:n] + f"\n... ({len(s) - n:,} more characters {where})"


def _short(s, n=140):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n - 1] + "..."


def _base(p):
    p = str(p or "")
    return os.path.basename(p.rstrip("\\/")) or p


def _content_text(c):
    """Claude tool_result content: a string, or a list of blocks."""
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(b.get("text", "") if isinstance(b, dict) and b.get("type") == "text"
                         else ("[image]" if isinstance(b, dict) and b.get("type") == "image" else "")
                         for b in c).strip()
    return "" if c is None else json.dumps(c)


def _first_str(d):
    for v in (d or {}).values():
        if isinstance(v, str) and v.strip():
            return v
    return ""


def tool_title(name, inp):
    """One line saying what a tool call did, in plain words."""
    n = (name or "tool").lower()
    inp = inp if isinstance(inp, dict) else {}
    get = lambda *ks: next((inp[k] for k in ks if isinstance(inp.get(k), str) and inp.get(k)), "")
    cmd = get("command", "CommandLine", "cmd", "Command")
    path = get("file_path", "path", "Path", "AbsolutePath", "TargetFile", "notebook_path", "DirectoryPath")
    if n in ("bash", "powershell", "run_command", "shell", "command_execution", "exec_command") or (cmd and not path):
        return f"Ran: {_short(cmd, 160)}"
    if n in ("read", "read_file", "view_file", "view_file_outline", "view_code_item"):
        return f"Read {_base(path)}" if path else "Read a file"
    if n in ("edit", "edit_file", "multiedit", "replace_file_content", "multi_replace_file_content", "apply_patch",
             "str_replace"):
        return f"Edited {_base(path)}" if path else "Edited a file"
    if n in ("write", "write_to_file", "create_file"):
        return f"Wrote {_base(path)}" if path else "Wrote a file"
    if n in ("glob", "find_by_name", "list_dir", "ls"):
        return f"Listed files: {_short(get('pattern', 'Pattern', 'SearchDirectory') or path, 100)}"
    if n in ("grep", "grep_search", "search", "codebase_search"):
        return f"Searched for {_short(get('pattern', 'Query', 'query', 'SearchPath'), 100)}"
    if n == "skill":
        return f"Loaded skill {get('skill')}"
    if n in ("task", "agent"):
        return f"Started a helper: {_short(get('description', 'prompt'), 100)}"
    if n in ("todowrite", "update_plan"):
        return "Updated its to-do list"
    if n in ("webfetch", "read_url_content", "web_search", "websearch", "search_web"):
        return f"Looked up {_short(get('url', 'Url', 'query', 'Query'), 100)}"
    detail = path and _base(path) or _short(_first_str(inp), 100)
    return f"{name}" + (f": {detail}" if detail else "")


def _fmt_input(inp):
    if not inp:
        return ""
    if isinstance(inp, dict) and len(inp) == 1 and isinstance(next(iter(inp.values())), str):
        return next(iter(inp.values()))
    try:
        return json.dumps(inp, indent=2, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(inp)


def _usage_line(u):
    if not isinstance(u, dict):
        return ""
    # Codex counts cached tokens inside input_tokens; Claude and Antigravity count them apart.
    inp = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
                                             "cache_read_tokens"))
    out = int(u.get("output_tokens") or 0) + int(u.get("thinking_tokens") or 0) + int(u.get("reasoning_output_tokens") or 0)
    return f"{inp:,} tokens read, {out:,} written" if inp or out else ""


class _Builder:
    def __init__(self):
        self.steps = []
        self.tools = {}        # claude tool_use id / agy step index / codex item id -> step
        self.say = {}          # agy step index -> say step (text arrives in pieces)

    def add(self, **s):
        self.steps.append(s)
        return s

    def tool(self, key, name, inp):
        s = self.add(kind="tool", name=name or "tool", title=tool_title(name, inp), input=_cut(_fmt_input(inp)),
                     output="", error=False, secs=None)
        if key is not None:
            self.tools[key] = s
        return s

    def tool_done(self, key, output="", error=False, secs=None, name=None, inp=None):
        s = self.tools.get(key)
        if s is None:
            s = self.tool(key, name, inp)
        if output:
            s["output"] = _cut(output)
        s["error"] = s["error"] or bool(error)
        if secs is not None:
            s["secs"] = round(float(secs), 1)


def _claude(b, o):
    t = o.get("type")
    if t == "system" and o.get("subtype") == "init":
        b.add(kind="start", title=f"Started on {o.get('model', '?')}",
              details=f"Folder: {o.get('cwd', '')}\nSession: {o.get('session_id', '')}\n"
                      f"Permission mode: {o.get('permissionMode', '')}\nTools: {', '.join(o.get('tools') or [])}")
        return True
    if t == "system" and o.get("subtype") == "compact_boundary":
        b.add(kind="context", title="Conversation summarized to free up room", text="")
        return True
    if t == "system":
        return True                        # token counters, background task pings
    if t == "assistant":
        for blk in (o.get("message") or {}).get("content") or []:
            bt = blk.get("type")
            if bt == "text" and blk.get("text", "").strip():
                b.add(kind="say", text=_cut(blk["text"].strip()))
            elif bt == "thinking" and (blk.get("thinking") or "").strip():
                b.add(kind="think", text=_cut(blk["thinking"].strip()))
            elif bt == "tool_use":
                b.tool(blk.get("id"), blk.get("name"), blk.get("input"))
        return True
    if t == "user":
        content = (o.get("message") or {}).get("content")
        for blk in content if isinstance(content, list) else []:
            if blk.get("type") == "tool_result":
                b.tool_done(blk.get("tool_use_id"), _content_text(blk.get("content")), blk.get("is_error"))
            elif blk.get("type") == "text" and blk.get("text", "").strip():
                txt = blk["text"].strip()
                first = txt.splitlines()[0]
                title = ("Skill instructions handed to it" if first.startswith("Base directory for this skill")
                         else "Message handed to it")
                b.add(kind="context", title=title, text=_cut(txt))
        if isinstance(content, str) and content.strip():
            b.add(kind="context", title="Message handed to it", text=_cut(content))
        return True
    if t == "result":
        err = bool(o.get("is_error")) or (o.get("subtype") not in (None, "success"))
        bits = []
        if o.get("duration_ms"):
            bits.append(f"{o['duration_ms'] / 60000:.1f} min")
        if o.get("num_turns"):
            bits.append(f"{o['num_turns']} turns")
        u = _usage_line(o.get("usage"))
        if u:
            bits.append(u)
        if o.get("total_cost_usd") is not None:
            bits.append(f"${o['total_cost_usd']:.3f} at list price")
        b.add(kind="result", title=("Ended with an error" if err else "Finished") + (": " + ", ".join(bits) if bits else ""),
              text=_cut(str(o.get("result") or "")), error=err, details="")
        return True
    if t in ("rate_limit_event", "stream_event"):     # stream_event: partial text, the whole message follows
        return True
    return False


def _agy(b, o):
    ev = o.get("event")
    if ev == "init":
        i = o.get("init") or {}
        b.add(kind="start", title=f"Started on {i.get('model', '?')}",
              details=f"Folder: {i.get('cwd', '')}\nConversation: {o.get('conversation_id', '')}\n"
                      f"Tools: {', '.join(i.get('tools') or [])}")
        return True
    if ev == "step_update":
        su = o.get("step_update") or {}
        st, idx = su.get("step_type"), su.get("step_index")
        if st == "agent_response":
            if su.get("text_delta"):
                s = b.say.get(idx)
                if s is None:
                    s = b.say[idx] = b.add(kind="say", text="")
                s["text"] = _cut(s["text"] + su["text_delta"])
            if su.get("thinking_delta"):
                b.add(kind="think", text=_cut(su["thinking_delta"]))
            return True
        if st == "tool":
            info = su.get("tool_info") or {}
            name = su.get("tool_name") or info.get("name")
            if su.get("state") == "ACTIVE":
                if idx not in b.tools:
                    b.tool(idx, name, info.get("parameters"))
            else:
                out = info.get("output")
                b.tool_done(idx, out if isinstance(out, str) else (json.dumps(out) if out else ""),
                            su.get("state") == "ERROR" or bool(info.get("error")), su.get("duration_seconds"),
                            name, info.get("parameters"))
                if info.get("error"):
                    b.tools[idx]["output"] = _cut(str(info["error"]) + ("\n" + b.tools[idx]["output"] if b.tools[idx]["output"] else ""))
            return True
        return True                      # user_input, system_message: AOS's own brief
    if ev == "result":
        r = o.get("result") or {}
        err = (r.get("status") or "SUCCESS") != "SUCCESS"
        u = _usage_line(r.get("usage"))
        b.add(kind="result", title=("Ended: " + str(r.get("status")) if err else "Finished") + (f": {u}" if u else ""),
              text=_cut(str(r.get("response") or r.get("error") or "")), error=err, details="")
        return True
    if ev in ("error",):
        b.add(kind="error", text=_cut(json.dumps(o.get("error") or o)))
        return True
    return False


def _codex(b, o):
    t = o.get("type") or ""
    if t == "thread.started":
        b.add(kind="start", title="Started", details=f"Thread: {o.get('thread_id', '')}")
        return True
    if t in ("turn.started",):
        return True
    if t == "turn.completed":
        u = _usage_line(o.get("usage"))
        if u:
            b.add(kind="result", title=f"Finished: {u}", text="", error=False, details="")
        return True
    if t in ("turn.failed", "error"):
        e = o.get("error") or o.get("message") or o
        b.add(kind="error", text=_cut(e.get("message") if isinstance(e, dict) else str(e)))
        return True
    if t.startswith("item."):
        it = o.get("item") or {}
        k, iid = it.get("type"), it.get("id")
        if k == "agent_message":
            if t == "item.completed" and (it.get("text") or "").strip():
                b.add(kind="say", text=_cut(it["text"].strip()))
        elif k == "reasoning":
            if t == "item.completed" and (it.get("text") or "").strip():
                b.add(kind="think", text=_cut(it["text"].strip()))
        elif k == "command_execution":
            if t == "item.started":
                b.tool(iid, "shell", {"command": it.get("command", "")})
            else:
                code = it.get("exit_code")
                b.tool_done(iid, it.get("aggregated_output") or "", (code not in (None, 0)) or it.get("status") == "failed",
                            None, "shell", {"command": it.get("command", "")})
        elif k == "file_change":
            files = ", ".join(_base(c.get("path")) for c in it.get("changes") or [])
            s = b.add(kind="tool", name="apply_patch", title=f"Changed {files or 'files'}",
                      input=_cut(_fmt_input(it.get("changes"))), output="", error=it.get("status") == "failed", secs=None)
            b.tools[iid] = s
        elif k in ("mcp_tool_call", "web_search", "todo_list"):
            if t == "item.completed":
                b.add(kind="tool", name=k, title=tool_title(it.get("tool") or k, it.get("arguments") or {"query": it.get("query", "")}),
                      input=_cut(_fmt_input(it)), output="", error=it.get("status") == "failed", secs=None)
        elif k == "error":
            b.add(kind="error", text=_cut(it.get("message", "")))
        return True
    return False


def parse(text, partial=False):
    """Readable steps for a log's text. partial: the text starts somewhere inside the log."""
    lines = text.splitlines()
    if partial and lines:
        lines = lines[1:]                 # the first line is probably cut
    command, cwd = "", ""
    b = _Builder()
    plain, plain_title = [], ""

    def flush():
        nonlocal plain, plain_title
        body = "\n".join(plain).strip("\n")
        if body or plain_title:
            low = body.lower()
            err = bool(re.search(r"\b(error|failed|traceback|exception)\b", low)) and "0 failed" not in low
            b.add(kind="output", title=plain_title or "Output", text=_cut(body), error=err)
        plain, plain_title = [], ""

    for raw in lines:
        line = raw.rstrip("\r")
        s = line.strip()
        if s.startswith("{"):
            try:
                o = json.loads(s)
            except ValueError:
                o = None
            handled = False
            if isinstance(o, dict):
                if "event" in o:                              # Antigravity
                    handled = _agy(b, o)
                elif "." in str(o.get("type", "")):           # Codex: thread.started, item.completed, ...
                    handled = _codex(b, o)
                elif "type" in o:                             # Claude Code
                    handled = _claude(b, o)
            if handled:
                if plain:
                    flush()
                continue
        if line.startswith("$ "):
            if not command and not b.steps and not plain:
                command = line[2:]               # the command AOS started the session with: a detail
                continue
            flush()
            plain_title = "Ran: " + _short(line[2:], 160)
            continue
        if line.startswith("(cwd ") and line.endswith(")"):
            cwd = cwd or line[5:-1]
            continue
        if not s and not plain:
            continue
        plain.append(line)
    flush()
    return {"command": command, "cwd": cwd, "steps": b.steps, "partial": partial}
