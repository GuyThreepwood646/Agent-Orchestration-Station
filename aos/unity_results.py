"""Passing Unity test runs, shared between the sessions of one project (used by unity_cmd.py).

A -runTests run that passed is kept in <repo>/.aos/unity-results/<key>/. A later session whose run has the same key
gets copies of its result file, its log and the files it wrote, and Unity is not started. A wrong reuse would pass
untested code, so every doubt (a file that cannot be read, a link, a package outside the project) means no key, and
Unity runs.

The key holds everything known to decide the result:
- the content of Assets, Packages and ProjectSettings as git blob ids, so uncommitted edits and a later checkout of
  their commit match, whatever the file times, line endings that git normalises, or the folder the project is in;
- the Unity build, the graphics setting, the arguments (without the -testResults path) and the content of the files
  that arguments and environment variables name;
- every environment variable except those in SKIP_ENV and SKIP_PREFIX.
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import time
import xml.etree.ElementTree as ET

VERSION = 1                                  # part of the key: raise it when the key or an entry changes meaning
FOLDERS = ("Assets", "Packages", "ProjectSettings")
STORE = "unity-results"
MANIFEST = "entry.json"                      # written last inside an entry
MAX_AGE_DAYS = 7
MAX_BYTES = 3 * 1024 ** 3                    # all entries together; a full run with its pictures is about 0.5 GB
BIG_FILE = 64 * 1024 ** 2                    # a named file above this counts by size and time, not content
SHOWN = 5                                    # changed files named when a passing run is not kept
LFS_HEAD = b"version https://git-lfs.github.com/spec/v1"

# Environment variables that do not count. Anything not listed counts: a new one costs a rerun, never a wrong reuse.
SKIP_ENV = frozenset((
    # per session or per lane, set by AOS; what matters of them is in the key by itself (the Unity build, graphics)
    "AOS_SESSION_ID", "AOS_SESSION_TAG", "AOS_SCRATCH", "AOS_EVIDENCE", "TEMP", "TMP", "TMPDIR",
    "AOS_UNITY_EXE", "AOS_UNITY_PROJECT", "AOS_UNITY_SEED_FROM", "AOS_UNITY_LOG_DIR", "AOS_UNITY_TIMEOUT_MIN",
    "AOS_UNITY_GRAPHICS", "AOS_UNITY_ACCELERATOR", "AOS_UNITY_GPU_INDEX",
    # settings of AOS's picture and browser helpers, which Unity does not use
    "AOS_LOOK_MODEL", "AOS_LOOK_JUDGE_MODEL", "AOS_LOOK_MAX_EDGE", "AOS_LOOK_LOG", "AOS_LOOK_CMD", "AOS_BLENDER",
    "AOS_BROWSE_LOG", "AOS_DASHBOARD_PORT",
    # what Git Bash or PowerShell sets for itself: the same run may come from either
    "PATH", "PWD", "OLDPWD", "SHLVL", "_", "SHELL", "HOME", "TERM", "MSYSTEM", "EXEPATH", "PLINK_PROTOCOL", "PROMPT",
    "PSMODULEPATH", "PSEXECUTIONPOLICYPREFERENCE", "NO_COLOR", "PYTHONIOENCODING",
    "GIT_ASKPASS", "GIT_TERMINAL_PROMPT", "GIT_EDITOR", "GCM_INTERACTIVE",
    # which agent program runs the session
    "AI_AGENT",
))
SKIP_PREFIX = ("CLAUDE", "CODEX_")           # the agent program's own variables: session ids, sockets, effort


class NoKey(Exception):
    """This run cannot be compared with others; the text says why."""


# ------------------------------------------------------------------ the content of the project

def git(project, *args, stdin=None):
    """git's output (bytes). It writes nothing. The LFS filter is off (it would copy files into the LFS store):
    content_ids works out the ids of LFS files itself."""
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_OBJECT_DIRECTORY")}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    cmd = ["git", "-C", project, "--literal-pathspecs", "-c", "core.fsmonitor=false", "-c", "core.safecrlf=false",
           "-c", "filter.lfs.process=", "-c", "filter.lfs.clean=", "-c", "filter.lfs.required=false", *args]
    kw = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, timeout=900, **kw)
    except (OSError, subprocess.SubprocessError) as e:
        raise NoKey(f"git did not run ({type(e).__name__})")
    if p.returncode:
        raise NoKey(f"git {args[0]} failed")
    return p.stdout


def split0(raw):
    return [os.fsdecode(x) for x in raw.split(b"\0") if x]


def files_on_disk(project):
    """{path under the project, with /: size} of every file in the three folders."""
    out = {}
    stack = [n for n in FOLDERS if os.path.lexists(os.path.join(project, n))]
    if any(is_link(os.lstat(os.path.join(project, n))) for n in stack):
        raise NoKey("one of the project's folders is a link")
    while stack:
        top = stack.pop()
        with os.scandir(os.path.join(project, top)) as it:
            for e in it:
                st, rel = e.stat(follow_symlinks=False), f"{top}/{e.name}"
                if is_link(st):
                    raise NoKey(f"{rel} is a link")
                if stat.S_ISDIR(st.st_mode):
                    stack.append(rel)
                else:
                    out[rel] = st.st_size
    return out


def is_link(st):
    """A symbolic link or a Windows junction: what is behind it is not in git's list."""
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_reparse_tag", 0) & 0x20000000)


def lfs_id(path):
    """The blob id git stores for an LFS file: that of its pointer."""
    size, digest = os.path.getsize(path), file_hash(path)
    text = b"" if not size else LFS_HEAD + f"\noid sha256:{digest}\nsize {size}\n".encode()
    return hashlib.sha1(b"blob %d\0" % len(text) + text).hexdigest()


def file_hash(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else _digest(f)


def _digest(f):
    h = hashlib.sha256()
    for part in iter(lambda: f.read(1 << 20), b""):
        h.update(part)
    return h.hexdigest()


def content_ids(project):
    """{path: git blob id} of every file on disk in the three folders, tracked or not. Unmodified files take git's
    own id; the others are hashed as git add would."""
    disk = files_on_disk(project)
    ids = {}
    for line in split0(git(project, "ls-files", "-v", "-s", "-z", "--", *FOLDERS)):
        head, path = line.split("\t", 1)
        tag, mode, blob, stage = head.split(" ")
        if tag != "H" or mode not in ("100644", "100755") or stage != "0":
            raise NoKey(f"git does not follow {path} as an ordinary file")     # hidden from git, unmerged, submodule
        ids[path] = blob
    changed = set(split0(git(project, "ls-files", "-m", "-z", "--", *FOLDERS)))
    changed |= set(split0(git(project, "ls-files", "-o", "-z", "--", *FOLDERS)))      # untracked, ignored ones too
    unknown = [p for p in disk if p not in ids and p not in changed]
    if unknown:
        raise NoKey(f"git does not list {unknown[0]}")                         # a repository inside the project, say
    names = sorted(disk)
    if any("\n" in p or p.startswith('"') for p in names):
        raise NoKey("a file name git cannot take")
    attrs = split0(git(project, "check-attr", "-z", "--stdin", "filter", stdin=b"".join(os.fsencode(p) + b"\0" for p in names)))
    lfs = {p for p, value in zip(attrs[::3], attrs[2::3]) if value == "lfs"}
    plain = [p for p in names if p in changed and p not in lfs]
    if plain:
        # hash-object takes these paths from the top of the checkout, wherever it is started
        top, prefix = (git(project, "rev-parse", what).rstrip(b"\r\n") for what in ("--show-toplevel", "--show-prefix"))
        got = git(os.fsdecode(top), "hash-object", "--stdin-paths",
                  stdin=b"".join(prefix + os.fsencode(p) + b"\n" for p in plain)).split()
        if len(got) != len(plain):
            raise NoKey("git hash-object did not answer for every file")
        ids.update((p, g.decode()) for p, g in zip(plain, got))
    for p in names:
        if p not in lfs:
            continue
        full = os.path.join(project, p)
        if disk[p] <= 1024:
            with open(full, "rb") as f:
                head = f.read(1024)
            if head.startswith(LFS_HEAD):                    # never filled: not the file the pointer stands for
                ids[p] = "pointer " + hashlib.sha256(head).hexdigest()
                continue
        if p in changed:
            ids[p] = lfs_id(full)
    return {p: ids[p] for p in names}


def outside_packages(project):
    """A package the project takes from a folder outside Packages, or ''. Its content would not be in the key."""
    base = os.path.join(project, "Packages")
    for name in ("manifest.json", "packages-lock.json"):
        path = os.path.join(base, name)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8-sig") as f:
            for ref in re.findall(r'"file:([^"]*)"', f.read()):
                if not inside(os.path.join(base, ref), base):
                    return ref
    return ""


# ------------------------------------------------------------------ the rest of the key

def inside(path, folder):
    path, folder = (os.path.normcase(os.path.abspath(p)) for p in (path, folder))
    return path == folder or path.startswith(folder.rstrip("\\/") + os.sep)


def named_files(value, project):
    """The content of the file a value names: as it stands, from the session's folder or from the project (Unity's
    own current folder). [] when it names none."""
    out = []
    for full in dict.fromkeys((os.path.abspath(value), os.path.abspath(os.path.join(project, value)))):
        if os.path.isfile(full):
            st = os.stat(full)
            out.append([st.st_size, st.st_mtime_ns if st.st_size > BIG_FILE else file_hash(full)])
    return out


def arguments(args, project):
    """The arguments without the -testResults path, with the content of the files they name."""
    out, skip = [], False
    for a in args:
        if skip:
            out.append("(results)")
            skip = False
            continue
        skip = a == "-testResults"
        value = a.split("=", 1)[1] if a.startswith("-") and "=" in a else "" if a.startswith("-") else a
        if value and any(os.path.isdir(os.path.join(d, value)) for d in (os.getcwd(), project)):
            raise NoKey(f"the argument {a} names a folder")
        out.append([a, named_files(value, project) if value else []])
    return out


def environment(project, worktree):
    """Every variable that counts, with the content of the file it names."""
    out = []
    for k, v in sorted((k.upper(), v) for k, v in os.environ.items()):
        if k in SKIP_ENV or k.startswith(SKIP_PREFIX):
            continue
        if v and any(os.path.isdir(p) and inside(p, worktree) for p in (v, os.path.join(project, v))):
            raise NoKey(f"the variable {k} names a folder of this worktree")
        out.append([k, v, named_files(v, project) if v else []])
    return out


def run_key(project, exe, graphics, args, worktree):
    """(the key of a run, the project's content_ids). Raises NoKey when this run cannot be compared."""
    try:
        ref = outside_packages(project)
        if ref:
            raise NoKey(f"the package {ref} is outside the project's Packages folder")
        st = os.stat(exe)
        ids = content_ids(project)
        parts = [VERSION, os.path.normcase(os.path.abspath(exe)), st.st_size, st.st_mtime_ns, bool(graphics),
                 arguments(args, project), environment(project, worktree), sorted(ids.items())]
    except (OSError, ValueError) as e:
        raise NoKey(f"something could not be read ({type(e).__name__}: {e})")
    return hashlib.sha256(json.dumps(parts).encode("utf-8", "surrogatepass")).hexdigest(), ids


def changes(old, new):
    """What differs between two content_ids, for the output: the first few files and how many more."""
    names = [f"{p} ({'new' if p not in old else 'removed' if p not in new else 'changed'})"
             for p in sorted(old.keys() | new.keys()) if old.get(p) != new.get(p)]
    if not names:
        return "a file that an argument or a variable names, or the Unity build, changed during the run"
    more = f" and {len(names) - SHOWN} more" if len(names) > SHOWN else ""
    return "the project's files changed during the run: " + ", ".join(names[:SHOWN]) + more


# ------------------------------------------------------------------ results and evidence

def test_counts(path):
    """{"total", "passed", "failed", "skipped"} of a results file whose tests all passed (or were skipped), else None."""
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError, ValueError):
        return None
    got = [c.get("result", "") for c in root.iter("test-case")]
    n = {"total": len(got), "passed": got.count("Passed"), "failed": got.count("Failed"), "skipped": got.count("Skipped")}
    bad = (root.tag != "test-run" or not n["passed"] or n["failed"] or root.get("failed", "0") != "0"
           or root.get("result", "Passed").startswith("Failed"))
    return None if bad else n


def result_places(args, project):
    """Where the run's -testResults file may be. Unity takes a relative path from the project folder."""
    if args.count("-testResults") != 1 or args.index("-testResults") + 1 >= len(args):
        return {}
    name = args[args.index("-testResults") + 1]
    return {"project": os.path.abspath(os.path.join(project, name)), "cwd": os.path.abspath(name)}


def drop_results(paths):
    """Delete a run's old results file before Unity starts, so it cannot be read as this run's. Returns why it
    could not, or ''."""
    for p in paths:
        try:
            os.remove(p)
        except FileNotFoundError:
            pass
        except OSError as e:
            return f"the old results file could not be removed ({e})"
    return ""


def stale_results(paths, started):
    """Why a run that exited 0 has no results to believe, or ''. One of paths must be a readable results file
    written since started; a run with no tests counts (the player gate asks for tests itself)."""
    why = "no results file was written"
    for p in paths:
        try:
            if os.stat(p).st_mtime < started - 2:                # file times are coarser than the clock
                why = "the results file is older than the run"
                continue
            ET.parse(p)
            return ""
        except FileNotFoundError:
            continue
        except (OSError, ET.ParseError, ValueError) as e:
            why = f"the results file cannot be read ({e})"
    return why


def mark(path):
    try:
        st = os.stat(path)
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None


def written(scratch, evidence):
    """{(root, path under it): (size, time)} of the files in the session's evidence and scratch folders, but not its tmp."""
    out = {}
    for name, root, skip in (("evidence", evidence, []), ("scratch", scratch, [evidence, os.path.join(scratch, "tmp")])):
        for top, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not any(inside(os.path.join(top, d), s) for s in skip)]
            for f in files:
                full = os.path.join(top, f)
                out[name, os.path.relpath(full, root).replace("\\", "/")] = mark(full)
    return out


def copy(src, dst):
    """Copy a file and return [size, sha256] of what was copied."""
    h, n = hashlib.sha256(), 0
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(src, "rb") as a, open(dst, "wb") as b:
        for part in iter(lambda: a.read(1 << 20), b""):
            h.update(part)
            b.write(part)
            n += len(part)
    return [n, h.hexdigest()]


class Share:
    """One -runTests call: reuse() before Unity, finish() after it."""

    def __init__(self, project, exe, graphics, args, logs):
        env = os.environ.get
        self.sid, self.scratch, self.evidence = env("AOS_SESSION_ID", ""), env("AOS_SCRATCH", ""), env("AOS_EVIDENCE", "")
        if not (self.sid and self.scratch and self.evidence and env("AOS_UNITY_LOG_DIR")):
            raise NoKey("this session has no id, scratch folder, evidence folder or log folder")
        self.project, self.exe, self.graphics, self.args, self.logs = project, exe, graphics, args, logs
        self.scratch, self.evidence = os.path.abspath(self.scratch), os.path.abspath(self.evidence)
        self.places = result_places(args, project)
        if not self.places:
            raise NoKey("the run names no -testResults file")
        if any(inside(project, d) for d in (self.scratch, self.evidence)):
            raise NoKey("the project is inside the scratch folder")
        self.store = os.path.join(os.path.dirname(os.path.abspath(logs)), STORE)
        self.key, self.ids = self.make_key()
        self.dir = os.path.join(self.store, self.key)

    def make_key(self):
        return run_key(self.project, self.exe, self.graphics, self.args, os.path.dirname(self.scratch))

    def reuse(self):
        """Copy an earlier session's passing run into this session's folders and say so, or '' when Unity must run.
        Everything is copied and checked first, then moved into place."""
        stage = os.path.join(self.scratch, "tmp", f"unity-reuse-{os.getpid()}")
        try:
            with open(os.path.join(self.dir, MANIFEST), encoding="utf-8") as f:
                m = json.load(f)
            if m["key"] != self.key or m["sid"] == self.sid or not 0 <= time.time() - m["when"] < MAX_AGE_DAYS * 86400:
                return ""                                    # a session's own repeats follow unity_cmd.saved_answer
            roots = {"evidence": self.evidence, "scratch": self.scratch}
            log = os.path.join(self.logs, f"unity-lane-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}-reused.log")
            results = self.places[m["base"]]
            moves = []
            for n, e in enumerate(m["files"]):
                dst = {"log": log, "results": results}.get(e["root"]) or os.path.join(roots[e["root"]], e["path"])
                if e["root"] in roots and not inside(dst, roots[e["root"]]):
                    return ""
                tmp = os.path.join(stage, str(n))
                if copy(os.path.join(self.dir, e["name"]), tmp) != [e["size"], e["sha256"]]:
                    return ""
                moves.append((tmp, dst))
            if test_counts(os.path.join(self.dir, "results.xml")) != m["counts"]:
                return ""
            for tmp, dst in moves:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                try:
                    os.replace(tmp, dst)
                except OSError:
                    shutil.copyfile(tmp, dst)                # another drive
        except (OSError, ValueError, KeyError, TypeError):
            return ""
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        c, extra = m["counts"], len(moves) - 2
        return (f"Unity was NOT started: session {m['sid']} ran these tests on the same content at "
                f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(m['when']))} and they passed. Same files in Assets, "
                f"Packages and ProjectSettings, same arguments, environment variables, graphics setting and Unity build.\n"
                f"Tests: {c['total']} ({c['passed']} passed, {c['failed']} failed, {c['skipped']} skipped).\n"
                f"Copies of that run's files, now yours:\nIts result file: {results}\nIts log: {log}\n"
                f"Its {extra} other file(s) (pictures, telemetry): "
                + (f"{self.evidence}" + (f" and {self.scratch}" if any(e['root'] == 'scratch' for e in m['files']) else "")
                   if extra else "none were written")
                + "\nPass --force to run Unity anyway; do so if the tests read anything else that changed (a file outside "
                "these folders, a server, saved player data).\nUnity exited with code 0 in that run.")

    def before(self):
        """Note what is there just before Unity starts, to know afterwards what the run wrote."""
        self.had = written(self.scratch, self.evidence)
        self.had_results = {b: mark(p) for b, p in self.places.items()}

    def finish(self, code, log, clean):
        """After Unity: keep a run that passed. Any other run removes the entry of its key, so a pass that no longer
        holds is not handed out. Returns a line for the output, or ''."""
        base = next((b for b, p in self.places.items() if mark(p) and mark(p) != self.had_results[b]), None)
        counts = test_counts(self.places[base]) if base and clean and code == 0 else None
        if not counts:
            self.drop()
            return ""
        try:
            key, ids = self.make_key()
            if key != self.key:
                self.drop()
                return f"Not kept for other sessions: {changes(self.ids, ids)}."
            return self.save(base, counts, log)
        except (NoKey, OSError, ValueError) as e:
            self.drop()
            return f"Not kept for other sessions: {e}."

    def save(self, base, counts, log):
        results = self.places[base]
        new = [(at, r, p) for (r, p), at in written(self.scratch, self.evidence).items() if at and self.had.get((r, p)) != at]
        roots = {"evidence": self.evidence, "scratch": self.scratch}
        files = [("log", "", log, "log.txt"), ("results", "", results, "results.xml")]
        for _, r, p in sorted(new, key=lambda x: (x[0][1], x[2])):           # oldest first, so copies keep that order
            full = os.path.join(roots[r], p)
            if os.path.normcase(os.path.abspath(full)) != os.path.normcase(results):
                files.append((r, p, full, f"f{len(files)}"))
        if sum(os.path.getsize(f[2]) for f in files) > MAX_BYTES:
            self.drop()
            return "Not kept for other sessions: the run wrote too much."
        tmp = os.path.join(self.store, f".new-{os.getpid()}-{time.time_ns()}")
        try:
            entries = []
            for root, path, full, name in files:
                size, sha = copy(full, os.path.join(tmp, name))
                entries.append(dict(root=root, path=path, name=name, size=size, sha256=sha))
            with open(os.path.join(tmp, MANIFEST), "w", encoding="utf-8") as f:
                json.dump(dict(key=self.key, sid=self.sid, when=time.time(), counts=counts, base=base, files=entries), f)
                f.flush()
                os.fsync(f.fileno())
            self.drop()
            os.rename(tmp, self.dir)                         # the entry appears whole or not at all
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        prune(self.store, self.key)
        return "This passing run is kept: another session with the same content gets it without starting Unity."

    def drop(self):
        """Remove this key's entry: its manifest first, without which it is never used."""
        remove(self.dir)


def remove(path):
    try:
        os.remove(os.path.join(path, MANIFEST))
    except OSError:
        pass
    shutil.rmtree(path, ignore_errors=True)


def prune(store, keep=""):
    """Remove entries that are too old or past the size limit (oldest first), and what a killed wrapper left."""
    entries = []
    for e in os.scandir(store):
        try:
            if e.name.startswith("."):
                if time.time() - e.stat().st_mtime > 86400:
                    remove(e.path)
                continue
            with open(os.path.join(e.path, MANIFEST), encoding="utf-8") as f:
                m = json.load(f)
            entries.append((e.name == keep, m["when"], sum(x["size"] for x in m["files"]), e.path))
        except (OSError, ValueError, KeyError, TypeError):
            remove(e.path)
    total = 0
    for kept, when, size, path in sorted(entries, reverse=True):
        total += size
        if not kept and (total > MAX_BYTES or time.time() - when > MAX_AGE_DAYS * 86400):
            total -= size
            remove(path)
