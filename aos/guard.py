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
quick, and safe on its own fault: an error refuses the call and says why.
"""
import fnmatch
import json
import os
import re
import shlex
import sys
import time

READ_ONLY_ROLES = {"orchestrator", "reviewer", "report", "optimizer"}
# A New project planning session (aos/planner.py). It reads web pages, so what it may do is a fixed list: these
# tools (Claude Code's names, then Antigravity's), documents under docs/ in its home, no commands.
PLAN_ROLES = {"planner", "adviser"}       # an adviser (aos/adviser.py) only reads, and has no web
PLAN_READ = {"read", "glob", "grep", "view_file", "list_dir", "grep_search", "find_by_name"}
PLAN_WRITE = {"edit", "write", "multiedit", "write_to_file", "replace_file_content", "multi_replace_file_content"}
PLAN_WEB = {"websearch", "webfetch", "search_web", "read_url_content"}
PLAN_OTHER = {"todowrite", "toolsearch"}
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
# The item's file list (claims) is held only against tools known to write one file, read only from the
# argument that names it: WRITE_TOOL and _paths_in also match other tools and arguments (agy's
# TargetContent is text, not a path), and a wrong refusal stops paid work.
FILE_WRITE_TOOLS = PLAN_WRITE | {"notebookedit", "create_file", "edit_file", "apply_patch"}
FILE_ARGS = {"filepath", "notebookpath", "targetfile", "absolutepath", "path"}        # lower case, no underscores
SCRATCH = ".aos-scratch/"               # git_ops.SCRATCH_DIR: every session may write here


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


_DQ = {False: '"', True: '"\u201c\u201d\u201e'}        # PowerShell also takes typographic quotes
_SQ = {False: "'", True: "'\u2018\u2019\u201a\u201b"}


def _separators(command, ps):
    """Spans of the separators outside quotes, read as bash (ps False) or PowerShell would read them:
    ; | newline && || and a lone &. Bash escapes with a backslash, PowerShell with a backtick. A '&'
    that starts a segment is PowerShell's call operator (& "path"), and one next to < or > is part of
    a redirect (2>&1, &>f); neither separates."""
    spans, quote, start, i, n = [], None, True, 0, len(command)
    esc = "`" if ps else "\\"
    while i < n:
        ch = command[i]
        if quote:
            if ch == esc and quote in _DQ[ps]:
                i += 1
            elif ch in quote:
                quote = None
        elif ch == esc:
            i += 1
            start = False
        elif ch in _DQ[ps] or ch in _SQ[ps]:
            quote = _DQ[ps] if ch in _DQ[ps] else _SQ[ps]
            start = False
        elif command.startswith(("&&", "||"), i):
            spans.append((i, i + 2))
            i += 1
            start = True
        elif ch in ";|\n":
            spans.append((i, i + 1))
            start = True
        elif ch == "&":
            if not start and not (i and command[i - 1] in "<>") and command[i + 1:i + 2] != ">":
                spans.append((i, i + 1))
                start = True
            else:
                start = False
        elif not ch.isspace():
            start = False
        i += 1
    return spans


def _split(command, spans):
    out, last = [], 0
    for a, b in sorted(spans):
        if a < last:
            last = max(last, b)
            continue
        out.append(command[last:a])
        last = b
    out.append(command[last:])
    return [s for s in out if s.strip()]


def _segments(command):
    """The command split at its separators outside quotes, so a quoted grep pattern such as "a\\|b"
    stays one argument. Split wherever bash or PowerShell would split, so neither shell runs a part the
    guard did not check."""
    return _split(command, set(_separators(command, False)) | set(_separators(command, True)))


# A document written from the command line: cat > notes.md <<'EOF', alone at the end of its line.
_HEREDOC = re.compile(r"(?:^|&&|;)[ \t]*(?:cat[ \t]*>>?[ \t]*(?P<f1>\"[^\"\n]+\"|'[^'\n]+'|[^\s|;&<>()\"']+)[ \t]*<<(?P<d1>-?)[ \t]*(?P<w1>'\w+'|\"\w+\"|\w+)"
                      r"|cat[ \t]*<<(?P<d2>-?)[ \t]*(?P<w2>'\w+'|\"\w+\"|\w+)[ \t]*>>?[ \t]*(?P<f2>\"[^\"\n]+\"|'[^'\n]+'|[^\s|;&<>()\"']+)"
                      r")[ \t]*\n", re.M)


def _without_documents(command):
    """The command without the text of documents it writes: the body of a heredoc that cat puts in a file runs
    nothing. Only where that is certain. Anything else (another program, a pipe, a body the shell still expands,
    a quote or comment before it that could be read two ways) stays, and is checked line by line as commands."""
    at = 0
    while True:
        m = _HEREDOC.search(command, at)
        if not m or "\r" in command:
            return command
        at = m.end()
        before = command[:m.start()]
        word, dash = m["w1"] or m["w2"], m["d1"] or m["d2"]
        end = re.compile((r"^\t*" if dash else "^") + re.escape(word.strip("'\"")) + r"$", re.M).search(command, at)
        if not end or re.search(r"[#`(]|<<|\balias\b", _HEREDOC.sub("", before)) or "/dev/" in (m["f1"] or m["f2"]):
            continue
        if any(_quoted(command[:at], ps)[command.index("cat", m.start())] for ps in (False, True)):
            continue
        body = command[at:end.start()]
        if word[0] not in "'\"" and re.search(r"`|\$[({]", body):
            continue
        command = command[:at] + command[end.start():]


def _ambiguous(command):
    """True when bash and PowerShell would split the command differently (a backslash or backtick
    before a quote changes which separators are quoted)."""
    return set(_separators(command, False)) != set(_separators(command, True))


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


# Where each helper script may run from. A helper call is allowed only when its script, resolved, is one
# of these files: a file of the same name anywhere else is just another program.
AOS_DIR = os.path.dirname(os.path.abspath(__file__))
HELPER_SKILLS = {"vgac.py": "vgac-unity-assets"}       # helper scripts that ship inside a skill
AOS_HELPERS = ("look.py", "unity_cmd.py", "browse.py", "unity_orphans.py")   # helper scripts that live in AOS's own aos/ folder


def _skill_homes(worktree=""):
    """Skill folders AOS trusts for helper scripts: AOS's bundled skills, the user's own
    (~/.claude/skills), and the copy AOS makes for Antigravity in a worktree (git-ignored, protected).
    Not the project's .claude/skills: a repository's own files are not trusted to run for read-only roles."""
    homes = [os.path.join(os.path.dirname(AOS_DIR), "aos-skills", "skills"),
             os.path.join(os.path.expanduser("~"), ".claude", "skills")]
    if worktree:
        homes.append(os.path.join(worktree, ".agents", "plugins", "aos-guard", "skills"))
    return homes


def helper_paths(script, worktree="", existing=True):
    """The files `script` may be run from (existing ones only, unless existing is False)."""
    if script in AOS_HELPERS:
        paths = [os.path.join(AOS_DIR, script)]
    elif script in HELPER_SKILLS:
        paths = [os.path.join(h, HELPER_SKILLS[script], "scripts", script) for h in _skill_homes(worktree)]
    else:
        paths = []
    return [p for p in paths if not existing or os.path.isfile(p)]


def _run_hint(sess):
    """What a refusal adds when the session may run helper scripts, so the model retries in the allowed form."""
    names = helper_scripts(sess.get("allow_run"))
    if not names:
        return ""
    return (". You may still run " + " and ".join(names) + ", started exactly as "
            + " or ".join(f"'python -X utf8 <full path>/{n} ...'" for n in names)
            + " (python first, not the script on its own)")


# A segment that only sets a shell variable to a literal: bash NAME=value, PowerShell $name = "value"
# (quoted: PowerShell runs an unquoted value as a command). No $, backtick, bracket or shell operator in
# the value, so it runs nothing.
_LITERAL = r"""("[^"$`;|&<>(){}]*"|'[^'$`;|&<>(){}]*'|[^\s"'$`;|&<>(){}]+)"""
_QUOTED = r"""("[^"$`;|&<>(){}]*"|'[^'$`;|&<>(){}]*')"""
_ASSIGN = re.compile(r"^\s*(?:\$(\w+)\s*=\s*" + _QUOTED + r"|([A-Za-z_]\w*)=" + _LITERAL + r")\s*$")
# Variables a read-only session may never set: they change what later programs run or load.
_RISKY_NAME = re.compile(r"^(PATH|PATHEXT|BASH_ENV|ENV|IFS|PS4|PROMPT_COMMAND|LD_PRELOAD|LD_LIBRARY_PATH|"
                         r"COMSPEC|CDPATH|SHELLOPTS|BASHOPTS|HOME|PYTHON\w*|PY_\w*|GIT_\w*)$", re.I)
_HELPER_CALL = re.compile(r"""^(\s*(?:&\s*)?["']?(?:[^"'\s]*[\\/])?(?:py|python3?)(?:\.exe)?["']?\s+(?:-X\s+utf8\s+)?["']?)"""
                          r"""([^"'\s]+\.py)(?=["']?(\s|$))""", re.I)
# A helper call, strictly: python (bare, so PATH picks it), an optional -X utf8, the script as one token
# (unquoted, without backslashes, which bash would drop), then arguments that are plain words or simply quoted strings. Nothing a shell would expand or run.
_ARG = r"""(?:"(?:[^"$`\\]|\\[^"$`])*"|'[^']*'|[^\s"'$`&|;<>(){}@\\]+)"""
_STRICT_CALL = re.compile(r"""^\s*(?:&\s*)?(["']?)(?:py|python3?)(?:\.exe)?\1\s+(?:-X\s+utf8\s+)?"""
                          r"""(?:"(?P<dq>[^"$`;&|<>()]+)"|'(?P<sq>[^'$`;&|<>()]+)'|(?P<bare>[^\s"'$`;&|<>()\\]+))"""
                          r"""(?P<args>(?:\s+""" + _ARG + r""")*)\s*$""", re.I)


# Redirects that write no file (stderr to stdout or to nothing): no write, so not refused.
_HARMLESS_REDIRECT = re.compile(r"(?<!\S)2>(?:&1|/dev/null|\$null)(?=\s|$|[|;])")


def _absolute(p):
    return bool(re.match(r"^([A-Za-z]:[\\/]|[\\/]|~)", p))


def _native(p):
    """A path as Windows sees it: Git Bash's /f/x becomes F:/x, and ~ the home folder."""
    m = re.match(r"^/([A-Za-z])(/.*)?$", p)
    if m and os.name == "nt":
        p = m.group(1) + ":" + (m.group(2) or "/")
    return os.path.expanduser(p)


def _same_file(a, b):
    try:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
    except (OSError, ValueError):
        return False


def _helper_ok(run, script, worktree):
    """`run` (a segment, variables filled in) is a strict call of `script` from one of its real files."""
    m = _STRICT_CALL.match(run)
    if not m:
        return False
    path = m.group("dq") or m.group("sq") or m.group("bare")
    if not _absolute(path) or not path.lower().replace("\\", "/").endswith("/" + script):
        return False
    path = _native(path)
    return any(_same_file(path, p) for p in helper_paths(script, worktree))


def _allowed_run(sess, run):
    """The segment is one of the commands this task type allows (allow_run): an AOS helper (vgac.py,
    look.py, unity_cmd.py, browse.py) checked against its real files, or another pattern matched as written.
    A stored helper pattern only names its script: older configs hold looser patterns."""
    pats = sess.get("allow_run") or []
    run = _HARMLESS_REDIRECT.sub(" ", run)
    for name in helper_scripts(pats):
        if name in HELPER_SKILLS or name in AOS_HELPERS:
            if _helper_ok(run, name, sess.get("worktree") or ""):
                return True
    return any(re.match(p, run, re.I) for p in pats
               if not any(n in HELPER_SKILLS or n in AOS_HELPERS for n in helper_scripts([p])))


# What only some task types may do (aos/abilities.py decides which). A work session's file says under "elsewhere"
# what its own type may not: {a helper's file name, "packages", "web" or "browser": the types that may}.
HELD_WHAT = {"unity_cmd.py": "running Unity", "unity_orphans.py": "the unused-code scan", "vgac.py": "VGAC",
             "browse.py": "driving a browser", "look.py": "judging pictures",
             "packages": "adding, updating or removing packages", "web": "searching or reading the web",
             "browser": "driving a browser"}
# The programs that can start a script named on their line. A line of a document that only names one starts nothing.
_STARTERS = re.compile(r"(?:py|python[\d.]*w?|uv|uvx|pipenv|poetry|conda|bash|sh|zsh|cmd|pwsh|powershell|start-process|saps|start|"
                       r"timeout|time|env|nohup|nice|xargs|invoke-expression|iex)$", re.I)
_PKG_OPT = r"(?:(?:--prefix|--filter|-C|--dir|--cwd|--directory|--project)\s+\S+\s+|-\S+\s+)*"
_PACKAGES = re.compile(r"(?:npm|pnpm|yarn|bun)(?:\.cmd)?\s+" + _PKG_OPT + r"(?:(?:i|install|update|up|upgrade)\s+" + _PKG_OPT
                       + r"[@A-Za-z./~]|(?:add|remove|rm|uninstall|un)\s)"
                       r"|(?:uv|poetry)\s+(?:add|remove|lock|update)\b|pip-compile\b"
                       r"|dotnet\s+(?:add|remove)\s+(?:\S+\s+)?package\b|cargo\s+(?:add|remove|update)\b", re.I)


# pip changes the Python every session shares: its spellings, for the deny list's "pip install". uv pip keeps to an
# environment of its own (unless --system), which the user may have asked an item to set up.
_PIP = re.compile(r"(?:uv\s+run\s+)?(?:pip[\d.]*|(?:py|python[\d.]*w?)\s+(?:-(?!m\b)\S+\s+(?:[\w=.]+\s+)?)*-m\s+pip)\s+(?:-\S+\s+)*(?:install|uninstall)\b"
                  r"|uv\s+pip\s+(?:install|uninstall|sync)\b.*\s--system\b|pipx\s+(?:install|uninstall|inject|upgrade)", re.I)
_AS_TEXT = (". If that line is text for a document, write the document with your file tool (Write) instead of the "
            "command line")


def _held_text(sess, key, shown=""):
    who = sess["elsewhere"][key]
    return ((f"'{shown[:60]}': " if shown else "") + f"{HELD_WHAT.get(key, key)} is not for "
            f"{sess.get('type') or 'this type of'} items. "
            + (f"Items of type {who} may do it. " if who else "No task type here may do it. ")
            + "Do not look for a way round: do the rest of the item, and say in your report what has to be run and why")


def _runs_helper(sess, toks, name, cwd):
    """Whether a segment that starts a script names AOS's script `name`, as a file outside the worktree. A file of that name inside the worktree is the project's own."""
    wt = sess.get("worktree") or ""
    for t in toks:
        for m in re.finditer(r"(?:[A-Za-z]:[\\/]|[\\/~])?[^\"'`;|&<>()=]*?(?<![\w-])" + re.escape(name) + r"(?![\w.-])", t, re.I):
            words = m.group(0).split()              # one quoted word may hold a whole command: bash -c 'python F:/x.py'
            for k in range(len(words)):
                path = _native(" ".join(words[k:]))
                if not _absolute(path):
                    path = os.path.join(_native(cwd) if cwd else wt or ".", path)
                if any(_same_file(path, p) for p in helper_paths(name, wt)) or not (wt and _inside(path, wt)):
                    return True
    return False


def _held(sess, toks, start, cwd):
    """Why a segment is refused as something this session's task type may not do, or ''."""
    held = sess.get("elsewhere") or {}
    if not held or not toks:
        return ""
    prog = _prog(toks[_first_cmd(toks)])
    if _STARTERS.match(prog) or prog in held:
        for name in held:
            if name.endswith(".py") and _runs_helper(sess, toks, name, cwd):
                return _held_text(sess, name, start)
    if "packages" in held and _PACKAGES.match(start):
        return _held_text(sess, "packages", start)
    return ""


def _resolve(seg, names, cwd):
    """The segment as the shell would run it, for matching allowed helpers: literal variables set earlier
    in the same command filled in, and a helper script given relative to an earlier cd made absolute."""
    for name, (value, ps) in names.items():
        # Forward slashes: an expanded value keeps its backslashes, but bash drops them from a bare word.
        seg = re.sub(r"\$\{" + name + r"\}|\$" + name + r"\b", lambda _: value.replace("\\", "/"), seg,
                     flags=re.I if ps else 0)
    m = _HELPER_CALL.match(seg)
    if m and cwd and not _absolute(m.group(2)):
        seg = m.group(1) + cwd.rstrip("\\/") + "/" + m.group(2) + seg[m.end(2):]
    return seg


def _uses(seg, name, ps):
    return bool(re.search(r"\$\{" + name + r"\}|\$" + name + r"\b", seg, re.I if ps else 0))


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
    """scheme://host:port of an http(s) address on this PC (localhost counts as 127.0.0.1), else ''.
    Exact forms only: user info, other spellings of the address (127.1, 0x7f.1) and odd ports give ''."""
    m = re.match(r"^(https?)://(127\.0\.0\.1|localhost|\[::1\])(?::(\d{1,5}))?(/|$|\?)", url, re.I)
    if not m:
        return ""
    port = int(m.group(3)) if m.group(3) else None
    if port is not None and not 0 < port < 65536:
        return ""
    host = "127.0.0.1" if m.group(2).lower() == "localhost" else m.group(2)
    return f"{m.group(1).lower()}://{host}" + (f":{port}" if port is not None else "")


def aos_port(sess=None):
    """The port AOS's own dashboard and API listen on: never a service an item may be granted, since the
    page it serves carries the API token."""
    try:
        return int((sess or {}).get("aos_port") or os.environ.get("AOS_PORT") or 8877)
    except ValueError:
        return 8877


def is_aos_url(base, sess=None):
    return bool(base) and base.split("//", 1)[1].split(":")[0] in ("127.0.0.1", "[::1]") \
        and base.rsplit(":", 1)[-1] == str(aos_port(sess))


def _local_urls(seg):
    urls = _URL.findall(seg)
    return bool(urls) and all(_local_base(u) for u in urls)


# Options of the fetchers. A call that may use a granted service gives every address as a plain argument or
# the address option, so each one is checked; options that send the request elsewhere or read more options
# or addresses from somewhere else are refused. Options not listed take no value, so a following word is
# read as an address (and must be a granted one).
_CURL_VALUE_SHORT = set("dHoXFTuAebcwmUErzCYyPQDtM")
_CURL_VALUE_LONG = {"data", "data-raw", "data-binary", "data-ascii", "data-urlencode", "json", "header", "output",
                    "output-dir", "request", "form", "form-string", "upload-file", "user", "user-agent", "referer",
                    "cookie", "cookie-jar", "write-out", "max-time", "connect-timeout", "retry", "retry-delay",
                    "retry-max-time", "range", "cacert", "capath", "cert", "key", "cert-type", "key-type", "pass",
                    "oauth2-bearer", "url-query", "max-filesize", "limit-rate", "speed-limit", "speed-time",
                    "time-cond", "continue-at", "expect100-timeout", "keepalive-time", "max-redirs", "trace",
                    "trace-ascii", "stderr", "dump-header", "etag-save", "etag-compare", "variable", "expand-url"}
_CURL_BAD_SHORT = set("xK:")
_CURL_BAD_LONG = {"proxy", "preproxy", "proxy-user", "socks4", "socks4a", "socks5", "socks5-hostname", "connect-to",
                  "resolve", "config", "next", "doh-url", "unix-socket", "abstract-unix-socket", "dns-servers",
                  "interface", "proxytunnel", "url-file"}
_WGET_VALUE_SHORT = set("OoaPtTwQUDARIXl")
_WGET_VALUE_LONG = {"output-document", "output-file", "append-output", "directory-prefix", "tries", "timeout",
                    "wait", "quota", "user-agent", "domains", "accept", "reject", "include-directories",
                    "exclude-directories", "level", "header", "post-data", "post-file", "body-data", "body-file",
                    "method", "user", "password", "http-user", "http-password", "load-cookies", "save-cookies",
                    "referer", "ca-certificate", "certificate", "private-key"}
_WGET_BAD_SHORT = set("eiBF")
_WGET_BAD_LONG = {"execute", "input-file", "base", "force-html", "use-proxy", "proxy-user", "proxy-password",
                  "config", "bind-address"}
_PS_VALUE = {"uri", "method", "body", "headers", "contenttype", "outfile", "infile", "timeoutsec", "useragent",
             "form", "credential", "maximumredirection", "maximumretrycount", "retryintervalsec", "sessionvariable",
             "transferencoding", "custommethod", "authentication", "token", "httpversion",
             "connectiontimeoutseconds", "operationtimeoutseconds", "certificatethumbprint", "certificate"}
_PS_BAD = {"proxy", "proxycredential", "proxyusedefaultcredentials", "websession"}


def _fetch_args(prog, toks):
    """(addresses, bad option) for a fetcher's arguments toks: every word it will treat as an address."""
    urls, i, n = [], 0, len(toks)
    ps = prog not in ("curl", "wget")
    while i < n:
        t = _flat(toks[i])
        i += 1
        if ps:
            if t.startswith("-") and len(t) > 1:
                name = t[1:].split(":", 1)[0].lower()
                hit = [p for p in _PS_VALUE | _PS_BAD if p.startswith(name)] if name else []
                if any(p in _PS_BAD for p in hit) and not any(p == name for p in _PS_VALUE):
                    return urls, t
                if any(p in _PS_VALUE for p in hit):
                    if ":" in t[1:]:                # -Uri:http://... carries its value
                        if "uri".startswith(name):
                            urls.append(t[1:].split(":", 1)[1])
                    else:
                        if "uri".startswith(name) and i < n:
                            urls.append(_flat(toks[i]))
                        i += 1
            else:
                urls.append(t)
            continue
        value_short, value_long, bad_short, bad_long = (
            (_CURL_VALUE_SHORT, _CURL_VALUE_LONG, _CURL_BAD_SHORT, _CURL_BAD_LONG) if prog == "curl" else
            (_WGET_VALUE_SHORT, _WGET_VALUE_LONG, _WGET_BAD_SHORT, _WGET_BAD_LONG))
        if t == "--":
            urls += [_flat(x) for x in toks[i:]]
            break
        if t.startswith("--"):
            name, eq, value = t[2:].partition("=")
            if name in bad_long or (len(name) >= 3 and any(b.startswith(name) for b in bad_long)):
                return urls, t                  # (wget takes any unambiguous abbreviation)
            if name == "url":
                if eq:
                    urls.append(value)
                elif i < n:
                    urls.append(_flat(toks[i]))
                    i += 1
            elif name in value_long and not eq:
                i += 1
        elif t.startswith("-") and len(t) > 1:
            for j, ch in enumerate(t[1:]):
                if ch in bad_short:
                    return urls, t
                if ch in value_short:
                    if j == len(t) - 2:
                        i += 1                  # the value is the next word
                    break                       # else the rest of this word is the value
        else:
            urls.append(t)
    return urls, ""


def _granted_fetch(sess, prog, toks):
    """('', True) when this fetcher call reaches only local services granted to the item; (reason, False)
    when an option would send it elsewhere; ('', False) otherwise (the deny list decides)."""
    allowed = {_local_base(u) for u in sess.get("allow_urls") or []} - {""}
    allowed = {b for b in allowed if not is_aos_url(b, sess)}
    if not allowed:
        return "", False
    urls, bad = _fetch_args(prog, toks)
    if bad:
        return (f"'{prog} {bad}' may send the request somewhere else or read more of it from elsewhere; call the "
                f"granted service ({', '.join(sorted(allowed))}) directly"), False
    return "", bool(urls) and all(_local_base(u) in allowed for u in urls)


# ---- read-only roles: what a command line may contain at all, and what each program may be given


def _quoted(command, ps):
    """For each character, whether bash (ps False) or PowerShell reads it inside quotes. The same
    quote tracking as _separators; escape characters and the quotes themselves count as unquoted."""
    out, quote, i, n = [False] * len(command), None, 0, len(command)
    esc = "`" if ps else "\\"
    while i < n:
        ch = command[i]
        if quote:
            if ch == esc and quote in _DQ[ps]:
                i += 1
            elif ch in quote:
                quote = None
            else:
                out[i] = True
        elif ch == esc:
            i += 1
        elif ch in _DQ[ps] or ch in _SQ[ps]:
            quote = _DQ[ps] if ch in _DQ[ps] else _SQ[ps]
        i += 1
    return out


def _raw_refusal(command):
    """Why a read-only command line is refused before it is split, or ''. Checked on the raw text,
    quotes included: bash still runs $(...) and backticks inside double quotes, PowerShell $(...)."""
    if "\r" in command or "\x00" in command:
        return "no carriage returns or NUL characters in a command"
    if "\\\n" in command or "`\n" in command:
        return "no line continuations; put the command on one line"
    c = _HARMLESS_REDIRECT.sub(" ", command)
    if re.search(r"`|\$[({]", c):
        return ("no command substitution, sub-expressions or backticks in a read-only command, "
                "not even inside quotes")
    bash, ps = _quoted(c, False), _quoted(c, True)
    if any(ch in "<>()" and not (bash[i] and ps[i]) for i, ch in enumerate(c)):
        return ("no brackets or redirects (< >) outside quotes in a read-only command; quote a search "
                "pattern that needs them, and read files with your file tools")
    if "&" in c.replace("&&", ""):
        return "no '&' (background or call operator) in a read-only command"
    if _ambiguous(command):
        return "a backslash or backtick before a quote makes this command ambiguous; quote it simply"
    return ""


def _flat(t):
    """A token as the program sees it, near enough for option checks: quotes and escapes removed."""
    return re.sub(r"[\"'\\]", "", t)


def _long_is(tok, *names):
    """`tok` is one of the long options `names`, possibly abbreviated (getopt and git accept any
    unambiguous prefix) or with =value."""
    if not tok.startswith("--") or len(tok) < 3:
        return False
    given = tok[2:].split("=", 1)[0]
    return any(n.startswith(given) for n in names)


GIT_GLOBAL_OK = {"--no-pager", "-P"}
GIT_BAD_LONG = ("output", "ext-diff", "textconv", "open-files-in-pager", "exec")


def _git_refusal(toks, i):
    """For read-only roles: why the git call at toks[i] is refused for its options, or ''."""
    j = i + 1
    while j < len(toks) and _flat(toks[j]).startswith("-"):
        t = _flat(toks[j])
        if t == "--version":
            return ""
        if t not in GIT_GLOBAL_OK:
            return f"no git options before the subcommand ('{t}'), except --no-pager"
        j += 1
    for a in toks[j + 1:]:
        a = _flat(a)
        if a == "--":
            break
        if _long_is(a, *GIT_BAD_LONG) or (a.startswith("-") and not a.startswith("--") and "O" in a):
            return f"git option '{a}' runs a program or writes a file"
    return ""


# Programs that never run their arguments as a command (when _plain() also finds no option that does).
# The word "git" given to one of them is a pattern or a path, not a git call. Anything else (env, xargs,
# exec, start, a shell, ForEach-Object, python ...) may run git, so its whole line is scanned word by word.
PLAIN_PROGRAMS = READ_COMMANDS - {"git", "sed", "find", "fc"}
_SCRIPTY = re.compile(r"[{}()`]|\$\(")


def _program_index(toks):
    """Index of the program in a segment, skipping what _first_cmd skips, or None when there is none
    ('cd git' runs no program)."""
    i = 0
    while i < len(toks):
        t = toks[i]
        if t in ("&", "call") or re.match(r"^\$?env:\w+=|^\w+=", t, re.I):
            i += 1
        elif t.lower() in ("cd", "set-location", "pushd") and i + 1 < len(toks):
            i += 2
        else:
            return i
    return None


def _plain(seg, toks):
    """True when the segment runs nothing but its own program, and that program is git or one of
    PLAIN_PROGRAMS named bare, with no option that makes it run something."""
    if _SCRIPTY.search(seg):
        return False
    k = _program_index(toks)
    if k is None:
        return True
    tok = toks[k]
    if re.search(r"[\"'`\\/:$]", tok):
        return False
    prog = _prog(tok)
    if prog == "git":
        return not _git_refusal(toks, k)
    return prog in PLAIN_PROGRAMS and not _program_refusal(prog, toks[k:])


def _words(text):
    """The text as a shell might run it, for finding git anywhere in it: quotes and backticks dropped
    (gi""t and g`it are git), split at every separator, bracket and '='. Twice: backslashes kept as path
    separators, and dropped as bash escapes (g\\it is git)."""
    t = re.sub(r"[\"'`]", "", text)
    split = r"[^\s;|&(){}<>$,=]+"
    return [re.findall(split, t), re.findall(split, t.replace("\\", ""))]


def _git_calls(segs, toks_of):
    """(tokens, index) of each git call in the command. When every segment is plain, a git call is only
    a segment's program. Otherwise every word 'git' counts, inside quoted strings and assignments too,
    since a wrapper, a shell or a pipe into one may run it."""
    if all(_ASSIGN.match(s) or _plain(s, toks_of(s)) for s in segs):
        calls = []
        for s in segs:
            toks = toks_of(s)
            k = None if _ASSIGN.match(s) else _program_index(toks)
            if k is not None and _prog(toks[k]) == "git":
                calls.append((toks, k))
        return calls
    calls = []
    for s in segs:
        for words in _words(s):
            calls += [(words, i) for i, w in enumerate(words) if _prog(w) == "git"]
    return calls


def _program_refusal(prog, toks):
    """For read-only roles: why an allowed program is refused for its arguments, or ''."""
    args = [_flat(t) for t in toks[1:]]
    if prog == "find":
        bad = {"-exec", "-execdir", "-ok", "-okdir", "-delete", "-fprint", "-fprint0", "-fprintf", "-fls"}
        hit = next((a for a in args if a in bad), "")
        return f"find {hit} runs a program or changes files" if hit else ""
    if prog == "sort":
        hit = next((a for a in args if _long_is(a, "output", "compress-program")
                    or (a.startswith("-") and not a.startswith("--") and "o" in a)), "")
        return f"sort {hit} writes a file or runs a program" if hit else ""
    if prog == "tree":
        hit = next((a for a in args if a.startswith("-o") or a == "-R" or _long_is(a, "output")), "")
        return f"tree {hit} writes a file" if hit else ""
    if prog == "uniq":
        operands, skip, opts = [], False, True
        for a in args:
            if skip:
                skip = False
            elif opts and a == "--":
                opts = False
            elif opts and a in ("-f", "-s", "-w"):
                skip = True
            elif not (opts and a.startswith("-") and a != "-"):
                operands.append(a)
        return "uniq with an output file writes it; give it one input at most" if len(operands) > 1 else ""
    if prog == "rg":
        hit = next((a for a in args if _long_is(a, "pre", "pre-glob")), "")
        return f"rg {hit} runs a program on each file" if hit else ""
    if prog == "sed":
        hit = next((a for a in args if a.startswith("-f") or _long_is(a, "file")), "")
        return f"sed {hit} reads a script that may write or run things" if hit else ""
    if prog == "file":
        hit = next((a for a in args if a.startswith("-C") or _long_is(a, "compile")), "")
        return f"file {hit} writes a file" if hit else ""
    if prog == "fc":
        hit = next((a for a in args if a.startswith(("-e", "-s"))), "")
        return f"fc {hit} runs commands" if hit else ""
    return ""


# Stopping programs by name (or by a search for one) hits every program of that name on the machine: other
# sessions' runs, AOS's own batch checks, an editor the user has open. Read on one statement, quotes dropped.
_KILL = r"(?:stop-process|spps|taskkill(?:\.exe)?|kill|terminate)\b"
_LISTS = (r"(?:(?:get-process|gps)\b(?!\s+-id\b)|\b(?:pgrep|pidof|tasklist(?:\.exe)?)\b"
          r"|\bps\s[^;]*\bgrep\b(?![^;|]*[\\/])|win32_process\b(?![^;]*(?:processid|commandline)))")
_KILL_BY_NAME = [re.compile(p, re.I) for p in (
    r"\btaskkill(?:\.exe)?\b[^;|\n]*\s(?:/{1,2}|-)(?:im|fi)\b",
    r"(?:^|[\s;|&({/])(?:pkill|killall)(?:\.exe)?\s",
    r"\b(?:stop-process|spps)\b[^;|\n]*\s-(?:n|na|nam|name|pr\w*)\b",
    r"\bkill\b[^;|\n]*\s-(?:name|processname)\b",
    r"\bwmic(?:\.exe)?\s+process\b(?![^;\n]*processid)[^;\n]*\b(?:delete|terminate)\b",
    _LISTS + r"[^;\n]*\b" + _KILL,
    r"\b" + _KILL + r"[^;\n]*" + _LISTS,
    r"=\s*\$?\(?" + _LISTS + r"[\s\S]*\b" + _KILL,
    r"\bfor\b[^;\n]*" + _LISTS + r"[\s\S]*\b" + _KILL)]


def _kill_refusal(segs, toks_of, command):
    """Why a command that stops programs by name is refused, or ''. A line that only runs plain reading
    programs may mention one (grep taskkill notes.md)."""
    if all(_ASSIGN.match(s) or _plain(s, toks_of(s)) for s in segs):
        return ""
    text = re.sub(r"[\"'`^]", "", command)
    if not any(p.search(text) for p in _KILL_BY_NAME):
        return ""
    return ("stopping programs by name would also stop other sessions' work, AOS's own checks and programs the user "
            "has open. Stop only a process your own command started, by its process id (taskkill /PID <id> or "
            "Stop-Process -Id <id>). For a Unity run you started, use AOS's Unity wrapper: unity_cmd.py --stop")


def check_command(sess, command):
    """Reason to refuse a shell command, or ''."""
    role = sess.get("role", "implementer")
    ro = role in READ_ONLY_ROLES
    if ro:
        why = _raw_refusal(command)
        if why:
            return f"you are the {role}: {why}" + _run_hint(sess)
    else:
        command = _without_documents(command)
    names, cwd = {}, ""             # literal shell variables and the folder a cd moved to, for allow_run
    unused = {}                     # read-only roles: variables set but not yet used by a helper call
    segs = _segments(command)
    why = _kill_refusal(segs, lambda s: [t for t in _tokens(s) if t], command)
    if why:
        return why
    # The git rules, for every word that is really run as git (see _git_calls).
    for toks, i in _git_calls(segs, lambda s: [t for t in _tokens(s) if t]):
        if ro:
            why = _git_refusal(toks, i)
            if why:
                return f"you are the {role}: {why}"
        j = i + 1
        while j < len(toks) and toks[j].startswith("-"):
            j += 2 if toks[j] in ("-C", "-c", "--git-dir", "--work-tree") else 1
        sub = toks[j].lower() if j < len(toks) else ""
        if sub in GIT_READ or (sub in GIT_STAGE and not ro) or (ro and sub == "" and "--version" in toks):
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
    for seg in segs:
        a = _ASSIGN.match(seg)
        if a:
            ps = bool(a.group(1))
            name = a.group(1) or a.group(3)
            value = (a.group(2) or a.group(4)).strip("\"'")
            if ro and _RISKY_NAME.match(name):
                return f"you are the {role}: setting {name} is not allowed (it changes what programs run)"
            names[name] = (value, ps)
            if ro:
                unused[name] = ps
            continue                # sets a literal; runs nothing. Read-only: a helper call must use it.
        toks = [t for t in _tokens(seg) if t]
        if len(toks) >= 2 and toks[0].lower() in ("cd", "set-location", "pushd"):
            d = _resolve(toks[1], names, "").strip("\"'")
            cwd = d if _absolute(d) else (cwd.rstrip("\\/") + "/" + d if cwd and "$" not in d else "")
        # A command this task type needs (the VGAC helper, AOS's look command and Unity wrapper). It skips
        # only the read-only program list below: the checks above and the deny list still apply.
        helper = bool(sess.get("allow_run")) and _allowed_run(sess, _resolve(seg, names, cwd))
        if helper:
            for name, ps in list(unused.items()):
                if _uses(seg, name, ps):
                    del unused[name]
        if ro and toks and not helper:
            why = _held(sess, _tokens(_resolve(seg, names, cwd)), seg.strip(), cwd)
            if why:
                return why + _run_hint(sess)
            first = _prog(toks[0])
            if first not in READ_COMMANDS:
                return f"you are the {role}: run only read-only commands, not '{first}'" + _run_hint(sess)
            if re.search(r"[\\/:]", toks[0].strip("\"'")):
                return (f"you are the {role}: run '{first}' by its name, not by a path "
                        "(a program of that name elsewhere could do anything)")
            if first == "sed" and _sed_writes(toks):
                return f"you are the {role}: sed may only print (no -i, no w or e commands)"
            why = _program_refusal(first, toks)
            if why:
                return f"you are the {role}: {why}"
            if "{" in seg or re.search(r"(^|\s)(-outfile|out-file|set-content|add-content)(\s|$)", seg, re.I):
                return f"you are the {role}: no script blocks or writing output to files"
        if (not ro or helper) and toks:
            k = _first_cmd(toks)
            start = " ".join([_prog(toks[k])] + [t.strip("\"'") for t in toks[k + 1:]])
            # A program path with spaces may arrive unquoted: also try the segment from its last
            # path separator before the first .exe, so "C:/Program Files/Unity/Unity.exe" is Unity.
            raw = seg.strip().strip("&").strip().strip("\"'")
            m = re.match(r"^(.*?\.exe)\b(.*)$", raw, re.I)
            alt = (re.sub(r"^.*[\\/]", "", m.group(1))[:-4] + m.group(2)).strip() if m else start
            if not helper:
                run = [t for t in _tokens(_resolve(seg, names, cwd)) if t]
                k2 = _first_cmd(run)
                why = _held(sess, run, " ".join([_prog(run[k2])] + [t.strip("\"'") for t in run[k2 + 1:]]), cwd)
                if why:
                    return why
            fetch = _prog(toks[k]) in FETCHERS
            if fetch:
                bad, ok = _granted_fetch(sess, _prog(toks[k]), toks[k + 1:])
                if bad:
                    return bad
                if ok:
                    continue            # calls only local services granted to this item (ComfyUI and the like)
            if _PIP.match(start):
                alt = "pip install " + start        # every spelling of a pip install is held to the same rule
            for pat in sess.get("deny", []):
                if re.match(pat, start, re.I) or re.match(pat, alt, re.I):
                    shown = start if re.match(pat, start, re.I) else alt
                    if fetch and any(is_aos_url(_local_base(u), sess) for u in _URL.findall(seg)):
                        return (f"'{shown[:60]}' calls AOS's own dashboard, which no session may use; it cannot "
                                "be granted")
                    if fetch and _local_urls(seg):
                        return (f"'{shown[:60]}' calls a local service this item has not been granted. Stop that line "
                                "of work and end your report with a line NEEDS_SERVICE: <its address> (and NEEDS_GPU: "
                                "<GB of VRAM> if it runs on the GPU); the coordinator gets it granted and runs the "
                                "item again with it")
                    return (f"'{shown[:60]}' is not for sessions (installs, downloads, Unity and system changes "
                            "belong to the coordinator or the user). Do the work another way, or explain in your "
                            "report what you needed")
        if not ro and re.search(r"(^|\s)(rm|del|rmdir|rd|remove-item)\s", seg, re.I):
            wt = sess.get("worktree") or ""
            for t in toks[1:]:
                t = t.strip("\"'")
                if t.startswith("-") or t.startswith("/") and len(t) <= 3:
                    continue
                if os.path.isabs(t) and wt and not _inside(t, wt):
                    return f"deleting {t} is outside your worktree"
    if unused:
        return (f"you are the {role}: a variable may be set only for a helper call that uses it "
                f"({', '.join(sorted(unused))} is not used by one)" + _run_hint(sess))
    return ""


def check_plan_write(sess, path):
    """Reason to refuse a planner writing `path`, or ''. Only documents: a settings or hooks file in its home
    would be run by the next turn's CLI."""
    home = sess.get("worktree") or ""
    full = path if os.path.isabs(path) else os.path.join(home, path)
    why = check_write(sess, path)
    if why:
        return why
    parts = os.path.relpath(_norm(full), _norm(home)).replace("\\", "/").split("/") if home else []
    if sess.get("read_only") or not home:
        return "you are the critic: you read, you do not change files"
    if parts[0] != "docs" or not parts[-1].endswith(".md") or any(p.startswith(".") or ":" in p for p in parts):
        return f"you are the planner: you write only the plan's documents (docs/**/*.md in {home})"
    return ""


def check_plan_read(sess, path):
    """Reason to refuse a planner reading `path` (a file, folder or glob), or ''. It has web access, so it is
    kept to its home, AOS's planning guides, the reports, and the repository without .aos, .git and .env files."""
    home, repo = sess.get("worktree") or "", sess.get("repo") or ""
    full = path if os.path.isabs(path) else os.path.join(home, path)
    name = os.path.basename(_norm(full)).lower().split(":")[0].rstrip(". ")
    if name == ".env" or name.startswith(".env.") and name != ".env.example":
        return f"{path} is an environment file: it may hold secrets, and the planner has web access"
    if any(_inside(full, r) for r in [home] + list(sess.get("read") or []) if r):
        return ""
    if repo and _inside(full, repo) and not any(_inside(full, os.path.join(repo, d)) for d in (".aos", ".git")):
        return ""
    # Named, or a session that searched one folder too high takes the open ones for closed as well.
    return (f"{path} is outside what you may read. Open to you, one at a time: " + ", ".join(
        r for r in [home] + list(sess.get("read") or []) if r) + (f", and the project {repo} without .aos, .git and .env files" if repo else ""))


def _private_url(url):
    import ipaddress                 # here: every session's every tool call starts this file
    host = re.split(r"[/\\?#]", re.sub(r"^[a-z]+:[/\\]*", "", url.strip(), flags=re.I))[0].rsplit("@", 1)[-1]
    host = (host[1:].split("]")[0] if host.startswith("[") else host.split(":")[0]).lower().rstrip(".")
    if not host or host.endswith(("localhost", ".local", ".internal")) or not re.search(r"[.:]", host):
        return True                 # a name without a dot is a machine on the user's own network
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return bool(re.search(r"(^|\.)(\d+|0x[0-9a-f]*)$", host))       # 127.1, 0x7f.1, 2130706433


def _web_refusal(who, args):
    """Why a web tool's address is refused, or ''. The same rule for the planner and for a task type with web access."""
    url = next((v for k, v in (args or {}).items() if k.lower() == "url" and isinstance(v, str)), "")
    return f"the {who} reads public web pages only" if url and _private_url(url) else ""


def _strings(args):
    """(name in lower case, text) of a call's arguments, those in lists too."""
    for k, v in (args or {}).items():
        for x in v if isinstance(v, list) else [v]:
            if isinstance(x, str):
                yield k.lower(), x


def _env_file(path, wild=False):
    """Whether a path (or a git <commit>:<path>) names an environment file. wild: a pattern that takes one in too."""
    name = re.split(r"[\\/]", path.strip().strip("'\""))[-1].lower()
    name = (name.split(":")[-1] if name.split(":")[-1].startswith(".") else name.split(":")[0]).rstrip(". ")
    if name == ".env" or name.startswith(".env.") and name != ".env.example":
        return True
    return wild and bool(re.search(r"[*?\[{]", name)) and (name[:1] in ".{" or "env" in name) and any(
        fnmatch.fnmatch(n, name) for n in (".env", ".env.local"))


_SEARCHES = {"rg", "grep", "findstr", "select-string", "sls"}
_FILE_OPTIONS = {"-g", "--glob", "--iglob", "-f", "--file", "--include", "-path", "-literalpath"}


def _env_command(command):
    """Whether a command names an environment file to read. What a search looks for is not a file it reads."""
    for seg in _segments(command):
        toks = [re.sub("[\"']", "", t) for t in _tokens(seg) if t]
        if not toks:
            continue
        k = _first_cmd(toks)
        prog = _prog(toks[k])
        search = prog in _SEARCHES or prog == "git" and "grep" in toks[k:k + 4]
        after = ""
        for t in toks[k + 1:]:
            opt = t.startswith("-")
            if search and not opt and after not in _FILE_OPTIONS and t != "grep":
                search = False                              # its pattern: the first plain word
            elif prog != "echo" and any(
                    _env_file(x, True) or _env_file(x.replace("\\", ""), True)          # a\.env: PowerShell's path, bash's a.env
                    for x in re.split(r"[=,]", t) if not x.startswith("!")):
                return True
            after = t.lower() if opt else ""
    return False


_SHARE = re.compile(r"(?:^|[\s'\"=,(])(?:\\\\|//)[\w.$?-]+[\\/]")          # a \\host\share path: opening it calls that machine


def check_planner(sess, tool, args):
    """Reason to refuse a planner's tool call, or ''. Anything not on the lists is refused."""
    name = (tool or "").lower()
    if _command_in(args) or SHELL_TOOL.match(tool or ""):
        return "you are the planner: you run no commands; use Read, Glob and Grep, and Edit and Write for the documents"
    if name in PLAN_WRITE:
        paths = _paths_in(args)
        return next(filter(None, (check_plan_write(sess, p) for p in paths)), "") if paths else "the call names no file"
    if name in PLAN_READ:
        paths = _paths_in(args)
        glob = str((args or {}).get("pattern") or "") if name == "glob" else ""
        only = str((args or {}).get("glob") or "") if name == "grep" else ""       # the files a search is narrowed to
        if ".env" in only.lower().replace(".env.example", ""):
            return "environment files may hold secrets, and the planner has web access"
        if glob and (os.path.isabs(glob) or glob.startswith(("/", "\\", "~")) or ".." in glob):
            paths.append(re.split(r"[*?\[{]", glob)[0] if ".." not in glob else glob)
        return next(filter(None, (check_plan_read(sess, p) for p in paths)), "")
    if name in PLAN_WEB:
        if not sess.get("web"):
            return "web access is off for planning (Settings, Planning)"
        return _web_refusal("planner", args)
    return "" if name in PLAN_OTHER else f"the planner has no use for the tool {tool}"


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


# ---- the item's own files. The matching is engine.owns, repeated here because this file imports nothing
# of AOS; tests/test_guard.py runs both on the same cases.


def _claim_norm(p):
    p = re.sub(r"^(\./)+", "", p.strip().replace("\\", "/")).rstrip("/")
    return p.lower() if os.name == "nt" else p


def _static_prefix(p):
    m = re.search(r"[*?\[]", p)
    return p if not m else p[:m.start()]


def _glob_match(path, pattern):
    """'*' and '?' stay inside one folder, '**' crosses folders."""
    out, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif c == "*":
            out, i = out + "[^/]*", i + 1
        elif c == "?":
            out, i = out + "[^/]", i + 1
        elif c == "[":
            j = pattern.find("]", i + 1)
            if j == -1:
                out, i = out + re.escape(c), i + 1
            else:
                out, i = out + "[" + pattern[i + 1:j].replace("!", "^", 1) + "]", j + 1
        else:
            out, i = out + re.escape(c), i + 1
    return bool(re.match(out + r"\Z", path))


def _overlaps(a, b):
    a, b = _claim_norm(a), _claim_norm(b)
    if not a or not b or a == b:
        return True
    if _glob_match(a, b) or _glob_match(b, a):
        return True
    if a.startswith(b + "/") or b.startswith(a + "/"):
        return True
    pa, pb = _static_prefix(a), _static_prefix(b)
    if pa != a and pb != b:
        return pa.startswith(pb) or pb.startswith(pa)
    return False


def owns(path, claims):
    """Whether an item that holds claims may change the repo-relative path: what it claims, the .meta of
    each, and the .meta of a folder that holds a claim."""
    if any(_overlaps(path, c) for c in claims):
        return True
    if not path.endswith(".meta"):
        return False
    stem = _claim_norm(path[:-5])
    if any(stem == _claim_norm(c) or _glob_match(stem, _claim_norm(c)) for c in claims if c):
        return True
    return bool(stem) and any(_static_prefix(_claim_norm(c)).startswith(stem + "/") for c in claims)


def _check_claim(sess, path):
    """Reason to refuse writing `path`, which passed check_write, as not one of the item's files, or ''."""
    wt = sess.get("worktree") or ""
    if not wt:
        return ""
    full = path if os.path.isabs(path) else os.path.join(wt, path)
    rel = os.path.relpath(os.path.abspath(full), os.path.abspath(wt)).replace("\\", "/")
    if rel.casefold().startswith(SCRATCH) or owns(rel, sess["claims"]):
        return ""
    return (f"{rel} is not one of this item's files. Leave it as it is, finish what can be done without it, and "
            f"end your report with the line 'NEEDS_FILE: {rel} - <why>'")


BULK_READ = 8000            # characters of a log, an evidence file or guidance.md in one read
_BULK = re.compile(r"/\.aos/(?:logs/|evidence/|guidance\.md$)|/\.aos-scratch/evidence/", re.I)
_NOT_TEXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".pdf", ".ipynb")
READ_LINES = 2000           # what Claude Code's Read returns when no limit is given


def check_read_size(sess, args):
    """Why one Read brings too much into a conversation that every later call reads again ('' when it does not).
    Any part of the file may still be read: only the size of one read is held to the limit."""
    cap, path = int(sess.get("read_chars") or 0), str((args or {}).get("file_path") or "")
    if not cap or not path or path.lower().endswith(_NOT_TEXT):
        return ""
    full = os.path.join(sess.get("worktree") or "", _native(path))
    bulk = bool(_BULK.search(full.replace("\\", "/")))
    cap = min(cap, BULK_READ) if bulk else cap
    try:
        if os.path.getsize(full) <= cap:
            return ""
        first = max(int(args.get("offset") or 1), 1)
        last = first + int(args.get("limit") or READ_LINES)
        got = 0
        with open(full, encoding="utf-8", errors="replace") as f:
            for n, line in enumerate(f, 1):
                if n >= last or got > cap:
                    break
                if n >= first:
                    got += len(line)
    except (OSError, ValueError, TypeError):
        return ""                                  # the Read itself says what is wrong
    if got <= cap:
        return ""
    how = ("search it with Grep (for a test result: the totals and the failures)" if bulk
           else "find the part you need with Grep")
    return (f"this read is over {cap:,} characters, and every later call in this conversation would read them again; "
            f"{how}, then Read that part with offset and limit")


def decide(sess, tool, args):
    """(reason or '') for one tool call, given its name and arguments.

    A session with "claims" (the item's files) may write only those with its file tools. Shell commands
    are not held to the list (redirects, scripts, formatters): the check after the session catches those."""
    if sess.get("role") in PLAN_ROLES:
        return check_planner(sess, tool, args)
    held = sess.get("elsewhere") or {}
    name = (tool or "").lower()
    if name in PLAN_WEB and "web" in held:
        return _held_text(sess, "web")
    if name.startswith("browser_") and "browser" in held:              # Antigravity's own browser
        return _held_text(sess, "browser")
    cmd = _command_in(args)
    if "elsewhere" in sess and "web" not in held:       # a type with web access: only its web tools reach the network
        if name in PLAN_WEB:
            return _web_refusal("session", args)
        regex = "pattern" if name == "grep" else "query" if name == "grep_search" else ""
        if any(k != regex and _SHARE.search(v) for k, v in _strings(args)):
            return "a path on another machine is not for a session with web access: read local files and public web pages only"
        if any(_env_file(v, True) for k, v in _strings(args) if k != regex and k not in ("command", "commandline")) \
                or cmd and _env_command(cmd):
            return "environment files may hold secrets, and this session has web access: leave them unread (.env.example is open)"
    if tool == "Read":                                  # after the checks above: they hold for a Read too
        return check_read_size(sess, args)
    if cmd or SHELL_TOOL.match(tool or ""):
        why = check_command(sess, cmd)
        return why + _AS_TEXT if why and "<<" in cmd and sess.get("role") not in READ_ONLY_ROLES else why
    if WRITE_TOOL.search(tool or ""):
        for p in _paths_in(args) or [""]:
            why = check_write(sess, p) if p else (
                f"you are the {sess.get('role')}: you do not change files" if sess.get("role") in READ_ONLY_ROLES else "")
            if why:
                return why
        if sess.get("claims") and (tool or "").lower() in FILE_WRITE_TOOLS:
            for k, v in (args or {}).items():
                if k.lower().replace("_", "") in FILE_ARGS and isinstance(v, str) and v.strip():
                    why = _check_claim(sess, v)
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
            # One line per call before it is decided: a start with no decision line after it is a call whose
            # hook died, and can be counted.
            _log(sess, event=ev, tool=data.get("tool_name"), decision="start")
            why = decide(sess, data.get("tool_name", ""), data.get("tool_input") or {})
            if why:
                _log(sess, event=ev, tool=data.get("tool_name"), decision="deny", reason=why,
                     detail=json.dumps(data.get("tool_input"))[:300])
                return "", f"AOS guard: {why}.", 2
            _log(sess, event=ev, tool=data.get("tool_name"), decision="allow")
            return "", "", 0
        if ev == "PreCompact":
            return sess.get("keep", ""), "", 0
        if ev == "SessionStart":
            # The proof that this CLI runs the guard at all: AOS stops a session whose file is still there
            # (bare mode, or disableAllHooks, runs no hooks).
            if sess.get("unstarted"):
                try:
                    os.remove(sess["unstarted"])
                except FileNotFoundError:
                    pass
            if data.get("source", "compact") != "compact":
                return "", "", 0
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
