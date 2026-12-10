"""AOS's guard: the hook every agent session runs, whatever its provider.

It keeps each session to its role and its worktree, and puts the role back in front of the model
after the CLI summarizes the conversation. AOS writes one session file per session and
registers this script with the CLI:

  Claude Code   --settings <file> with PreToolUse, PreCompact and SessionStart (compact) hooks.
                A refusal exits 2 with the reason on stderr; Claude shows it to the model.
  Antigravity   a plugin in <cwd>/.agents/plugins/aos-guard with PreToolUse and PreInvocation
                hooks. A refusal prints {"decision": "deny", "reason": ...}.
  text mode     (Ollama) runs no tools: AOS applies its file blocks itself, through the same
                check_write() rules.

Usage: python guard.py <claude|agy> <session-file>. Standalone on purpose (no AOS imports),
quick, and it never blocks on its own fault: an error allows the call and is logged.
"""
import json
import os
import re
import shlex
import sys
import time

READ_ONLY_ROLES = {"orchestrator", "reviewer", "report", "optimizer"}
# git subcommands that only read, or only stage inside the worktree. Everything else (commit, push,
# reset, checkout, switch, restore, clean, stash, rebase, merge, branch -D, worktree ...) is the
# coordinator's job: it commits, merges and cleans up, and an agent doing it can lose other work.
GIT_READ = {"status", "diff", "log", "show", "blame", "ls-files", "grep", "rev-parse", "describe",
            "shortlog", "cat-file", "ls-tree", "merge-base", "rev-list", "help", "--version", "version",
            "check-ignore", "check-attr", "for-each-ref", "show-ref", "name-rev", "diff-tree", "whatchanged"}
GIT_BRANCH_READ = {"-a", "-r", "-v", "--list", "-vv", "-l", "--show-current", "--contains", "--merged",
                   "--no-merged", "--all", "--remotes", "--format", "--sort", "--points-at"}
GIT_STAGE = {"add", "mv", "rm"}
# Commands a read-only role may run (anything else could change files).
READ_COMMANDS = {"git", "ls", "dir", "cat", "type", "head", "tail", "rg", "grep", "findstr", "find", "wc",
                 "get-content", "get-childitem", "select-string", "pwd", "echo", "tree", "where", "which",
                 "cd", "set-location", "pushd", "popd", "sort", "more", "gc", "gci", "sls",
                 # PowerShell steps that only shape output (no script blocks run here: see below)
                 "select-object", "select", "sort-object", "measure-object", "measure", "format-table", "ft",
                 "format-list", "fl", "out-string", "get-item", "gi", "get-itemproperty", "test-path",
                 "resolve-path", "get-location", "write-output", "convertto-json", "convertfrom-json",
                 # more text tools that only read (sed is checked separately: no -i, no w or e commands)
                 "sed", "uniq", "cut", "tr", "nl", "diff", "stat", "file", "du", "basename", "dirname",
                 "realpath", "readlink", "jq", "column", "md5sum", "sha256sum", "get-filehash", "fc", "comp"}
WRITE_TOOL = re.compile(r"write|edit|replace|create|delete|remove|move|rename|notebook|patch|apply", re.I)
SHELL_TOOL = re.compile(r"^(bash|powershell|run_command|shell|terminal|execute|exec_command)", re.I)


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def _inside(path, root):
    path, root = _norm(path), _norm(root)
    return path == root or path.startswith(root.rstrip("\\/") + os.sep)


def check_write(sess, path):
    """Reason to refuse writing `path` (absolute, or relative to the worktree), or ''."""
    role = sess.get("role", "implementer")
    if role in READ_ONLY_ROLES:
        return f"you are the {role}: you read and report, you do not change files"
    wt = sess.get("worktree") or ""
    full = path if os.path.isabs(path) else os.path.join(wt, path)
    if wt and not _inside(full, wt):
        return f"{path} is outside your worktree ({wt}); change files only inside it"
    rel = os.path.relpath(_norm(full), _norm(wt)).replace("\\", "/").casefold() if wt else path.casefold()
    for p in sess.get("protect", []):
        p = p.casefold().rstrip("/")
        if rel == p or rel.startswith(p + "/"):
            return f"{path} is protected ({p}); it belongs to the coordinator, not to a work item"
    return ""


def _segments(command):
    """The command split at ; | && || and newlines that are outside quotes, so a quoted grep pattern
    such as "a\\|b" stays one argument."""
    out, cur, quote, i = [], [], None, 0
    while i < len(command):
        ch = command[i]
        if quote:
            if ch == quote:
                quote = None
            cur.append(ch)
        elif ch in "\"'":
            quote = ch
            cur.append(ch)
        elif command.startswith(("&&", "||"), i):
            out.append("".join(cur)); cur = []; i += 1
        elif ch in ";|\n":
            out.append("".join(cur)); cur = []
        else:
            cur.append(ch)
        i += 1
    out.append("".join(cur))
    return [s for s in out if s.strip()]


def _sed_writes(toks):
    """A sed call that edits in place or whose script writes (w) or runs (e) something."""
    for t in toks[1:]:
        t = t.strip("\"'")
        if t.startswith(("-i", "--in-place")) or re.search(r"(^|[;{}/\s\d])[wWe](\s|$)", t):
            return True
    return False


def _tokens(seg):
    try:
        return shlex.split(seg, posix=False)
    except ValueError:
        return seg.split()


def _prog(tok):
    t = tok.strip("\"'").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return t[:-4] if t.endswith(".exe") else t


def helper_scripts(patterns):
    """The script names in helper patterns (config.helper_pattern), e.g. ['vgac.py']."""
    out = []
    for p in patterns or []:
        m = re.search(r"\]\(?([\w\\.-]+?\\\.py)\[", p) or re.search(r"([\w-]+\\\.py)", p)
        if m:
            name = m.group(1).replace("\\", "")
            if name not in out:
                out.append(name)
    return out


def _run_hint(sess):
    """What a refusal adds when the session may run helper scripts, so the model retries in the allowed form."""
    names = helper_scripts(sess.get("allow_run"))
    if not names:
        return ""
    return (". You may still run " + " and ".join(names) + ", started exactly as "
            + " or ".join(f"'python -X utf8 <full path>/{n} ...'" for n in names)
            + " (python first, not the script on its own)")


# A segment that only sets a shell variable to a literal: bash NAME=value, PowerShell $name = "value".
# No $, backtick or shell operator in the value, so it runs nothing.
_LITERAL = r"""("[^"$`;|&<>]*"|'[^'$`;|&<>]*'|[^\s"'$`;|&<>]+)"""
_ASSIGN = re.compile(r"^\s*(?:\$(\w+)\s*=\s*|([A-Za-z_]\w*)=)" + _LITERAL + r"\s*$")
_HELPER_CALL = re.compile(r"""^(\s*(?:&\s*)?["']?(?:[^"'\s]*[\\/])?(?:py|python3?)(?:\.exe)?["']?\s+(?:-X\s+utf8\s+)?["']?)"""
                          r"""([^"'\s]+\.py)(?=["']?(\s|$))""", re.I)


def _absolute(p):
    return bool(re.match(r"^([A-Za-z]:[\\/]|[\\/]|~)", p))


def _resolve(seg, names, cwd):
    """The segment as the shell would run it, for matching allowed helpers: literal variables set earlier
    in the same command filled in, and a helper script given relative to an earlier cd made absolute."""
    for name, (value, ps) in names.items():
        seg = re.sub(r"\$\{" + name + r"\}|\$" + name + r"\b", lambda _: value, seg, flags=re.I if ps else 0)
    m = _HELPER_CALL.match(seg)
    if m and cwd and not _absolute(m.group(2)):
        seg = m.group(1) + cwd.rstrip("\\/") + "/" + m.group(2) + seg[m.end(2):]
    return seg


def _first_cmd(toks):
    """Index of the program in a segment: skips 'cd x', environment assignments and '&'."""
    i = 0
    while i < len(toks):
        t = toks[i]
        if t in ("&", "call") or re.match(r"^\$?env:\w+=|^\w+=", t, re.I):
            i += 1
        elif t.lower() in ("cd", "set-location", "pushd") and i + 1 < len(toks):
            i += 2
        else:
            break
    return min(i, len(toks) - 1)


FETCHERS = {"curl", "wget", "invoke-webrequest", "iwr", "invoke-restmethod", "irm"}
_URL = re.compile(r"https?://[^\s\"'`<>|;]+", re.I)


def _local_base(url):
    """scheme://host:port of an http(s) address on this PC (localhost counts as 127.0.0.1), else ''."""
    m = re.match(r"^(https?)://(127\.0\.0\.1|localhost|\[::1\])(:\d{1,5})?(/|$|\?)", url, re.I)
    if not m:
        return ""
    host = "127.0.0.1" if m.group(2).lower() == "localhost" else m.group(2)
    return f"{m.group(1).lower()}://{host}{m.group(3) or ''}"


def _local_urls(seg):
    urls = _URL.findall(seg)
    return bool(urls) and all(_local_base(u) for u in urls)


def _granted_urls(sess, seg):
    """Every address in the segment is on a local service granted to this item (and there is one)."""
    allowed = {_local_base(u) for u in sess.get("allow_urls") or []} - {""}
    urls = _URL.findall(seg)
    return bool(allowed) and bool(urls) and all(_local_base(u) in allowed for u in urls)


def check_command(sess, command):
    """Reason to refuse a shell command, or ''."""
    role = sess.get("role", "implementer")
    names, cwd = {}, ""             # literal shell variables and the folder a cd moved to, for allow_run
    for seg in _segments(command):
        a = _ASSIGN.match(seg)
        if a:
            names[a.group(1) or a.group(2)] = (a.group(3).strip("\"'"), bool(a.group(1)))
            continue                # sets a literal; runs nothing
        toks = [t for t in _tokens(seg) if t]
        if len(toks) >= 2 and toks[0].lower() in ("cd", "set-location", "pushd"):
            d = _resolve(toks[1], names, "").strip("\"'")
            cwd = d if _absolute(d) else (cwd.rstrip("\\/") + "/" + d if cwd and "$" not in d else "")
        # Skip "cd x" and environment prefixes; look at every git call in the segment.
        for i, t in enumerate(toks):
            if _prog(t) != "git":
                continue
            j = i + 1
            while j < len(toks) and toks[j].startswith("-"):
                j += 2 if toks[j] in ("-C", "-c", "--git-dir", "--work-tree") else 1
            sub = toks[j].lower() if j < len(toks) else ""
            if sub in GIT_READ or (sub in GIT_STAGE and role not in READ_ONLY_ROLES):
                continue
            if sub == "branch" and all(a.split("=")[0] in GIT_BRANCH_READ for a in toks[j + 1:] if a.startswith("-")) \
                    and (any(a.startswith("-") for a in toks[j + 1:]) or len(toks) == j + 1):
                continue                     # listing branches; "git branch x" would create one
            if sub == "config" and any(a in ("--get", "--get-all", "--list", "-l", "--get-regexp")
                                       for a in toks[j + 1:]) and not any(
                    a in ("--add", "--unset", "--unset-all", "--replace-all", "--edit", "-e") for a in toks[j + 1:]):
                continue
            return (f"'git {sub}' is the coordinator's job (it commits, merges and cleans up after review). "
                    "Leave git state as it is and say in your report what you needed; to put a file back as it is on "
                    "the base branch, add a line RESTORE: <path> to your report and the coordinator does it")
        run = _resolve(seg, names, cwd) if sess.get("allow_run") else seg
        if any(re.match(p, run, re.I) for p in sess.get("allow_run") or []):
            continue                    # a command this task type needs (the VGAC helper, AOS's Unity wrapper)
        if role in READ_ONLY_ROLES and toks:
            first = _prog(toks[0])
            if first not in READ_COMMANDS:
                return f"you are the {role}: run only read-only commands, not '{first}'" + _run_hint(sess)
            if first == "sed" and _sed_writes(toks):
                return f"you are the {role}: sed may only print (no -i, no w or e commands)"
            if "{" in seg or re.search(r"(^|\s)(>|>>|-outfile|out-file|set-content|add-content)(\s|$)", seg, re.I):
                return f"you are the {role}: no script blocks or writing output to files"
        if role not in READ_ONLY_ROLES and toks:
            k = _first_cmd(toks)
            start = " ".join([_prog(toks[k])] + [t.strip("\"'") for t in toks[k + 1:]])
            # A program path with spaces may arrive unquoted: also try the segment from its last
            # path separator before the first .exe, so "C:/Program Files/Unity/Unity.exe" is Unity.
            raw = seg.strip().strip("&").strip().strip("\"'")
            m = re.match(r"^(.*?\.exe)\b(.*)$", raw, re.I)
            alt = (re.sub(r"^.*[\\/]", "", m.group(1))[:-4] + m.group(2)).strip() if m else start
            fetch = _prog(toks[k]) in FETCHERS
            if fetch and _granted_urls(sess, seg):
                continue                # calls only local services granted to this item (ComfyUI and the like)
            for pat in sess.get("deny", []):
                if re.match(pat, start, re.I) or re.match(pat, alt, re.I):
                    shown = start if re.match(pat, start, re.I) else alt
                    if fetch and _local_urls(seg):
                        return (f"'{shown[:60]}' calls a local service this item has not been granted. Stop that line "
                                "of work and end your report with a line NEEDS_SERVICE: <its address> (and NEEDS_GPU: "
                                "<GB of VRAM> if it runs on the GPU); the coordinator gets it granted and runs the "
                                "item again with it")
                    return (f"'{shown[:60]}' is not for sessions (installs, downloads, Unity and system changes "
                            "belong to the coordinator or the user). Do the work another way, or explain in your "
                            "report what you needed")
        if role not in READ_ONLY_ROLES and re.search(r"(^|\s)(rm|del|rmdir|rd|remove-item)\s", seg, re.I):
            wt = sess.get("worktree") or ""
            for t in toks[1:]:
                t = t.strip("\"'")
                if t.startswith("-") or t.startswith("/") and len(t) <= 3:
                    continue
                if os.path.isabs(t) and wt and not _inside(t, wt):
                    return f"deleting {t} is outside your worktree"
    return ""


def _paths_in(args):
    out = []
    for k, v in (args or {}).items():
        if isinstance(v, str) and re.search(r"file|path|target|dest", k, re.I) and v.strip():
            out.append(v)
        elif isinstance(v, list) and re.search(r"file|path", k, re.I):
            out += [x for x in v if isinstance(x, str)]
    return out


def _command_in(args):
    for k in ("command", "CommandLine", "commandLine", "cmd", "script"):
        if isinstance((args or {}).get(k), str):
            return args[k]
    return ""


def decide(sess, tool, args):
    """(reason or '') for one tool call, given its name and arguments."""
    cmd = _command_in(args)
    if cmd or SHELL_TOOL.match(tool or ""):
        return check_command(sess, cmd)
    if WRITE_TOOL.search(tool or ""):
        for p in _paths_in(args) or [""]:
            why = check_write(sess, p) if p else (
                f"you are the {sess.get('role')}: you do not change files" if sess.get("role") in READ_ONLY_ROLES else "")
            if why:
                return why
    return ""


def _log(sess, **rec):
    path = sess.get("log")
    if not path:
        return
    rec.update(ts=time.time(), sid=sess.get("sid"), role=sess.get("role"))
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def run(fmt, sess, data):
    """Returns (stdout text, stderr text, exit code)."""
    if fmt == "claude":
        ev = data.get("hook_event_name", "")
        if ev == "PreToolUse":
            why = decide(sess, data.get("tool_name", ""), data.get("tool_input") or {})
            if why:
                _log(sess, event=ev, tool=data.get("tool_name"), decision="deny", reason=why,
                     detail=json.dumps(data.get("tool_input"))[:300])
                return "", f"AOS guard: {why}.", 2
            return "", "", 0
        if ev == "PreCompact":
            return sess.get("keep", ""), "", 0
        if ev == "SessionStart":          # registered for source "compact" only
            _log(sess, event="compacted", decision="reminded")
            return sess.get("purpose", ""), "", 0
        return "", "", 0
    # Antigravity: camelCase payload, JSON results.
    ev = data.get("hookEventName", "")
    if ev == "PreToolUse":
        call = data.get("toolCall") or {}
        why = decide(sess, call.get("name", ""), call.get("args") or {})
        if why:
            _log(sess, event=ev, tool=call.get("name"), decision="deny", reason=why,
                 detail=json.dumps(call.get("args"))[:300])
            return json.dumps({"decision": "deny", "reason": f"AOS guard: {why}."}), "", 0
        # agy needs an explicit decision: an empty reply counts as a refusal. AOS already runs
        # agy with --mode accept-edits, so "allow" adds no permissions the session did not have.
        return ALLOW, "", 0
    if ev == "PreInvocation":
        # Once per turn: restate the role, so a summarized conversation still has it.
        if data.get("invocationNum", 0) == 0 and sess.get("purpose"):
            return json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": sess["purpose"]}}]}), "", 0
        return "{}", "", 0
    return "{}", "", 0


ALLOW = json.dumps({"decision": "allow"})


def read_payload():
    """One JSON object from stdin. Stops once it parses, so a CLI that keeps stdin open cannot stall it."""
    buf, dec = b"", json.JSONDecoder()
    while True:
        chunk = os.read(0, 65536)
        if not chunk:
            break
        buf += chunk
        try:
            return dec.raw_decode(buf.decode("utf-8", "replace").strip())[0]
        except ValueError:
            continue
    text = buf.decode("utf-8", "replace").strip()
    return json.loads(text) if text else {}


def main():
    fmt = sys.argv[1] if len(sys.argv) > 1 else "claude"
    try:
        with open(sys.argv[2], encoding="utf-8") as f:
            sess = json.load(f)
        out, err, code = run(fmt, sess, read_payload())
    except Exception as e:
        # The guard decides shell commands for sessions, so a fault here refuses the call rather
        # than letting it through unchecked.
        why = f"AOS guard error ({e}); the call was refused to stay safe"
        out, err, code = (json.dumps({"decision": "deny", "reason": why}), "", 0) if fmt == "agy" else ("", why, 2)
    if out:
        sys.stdout.write(out)
    if err:
        sys.stderr.write(err)
    sys.exit(code)


if __name__ == "__main__":
    main()
