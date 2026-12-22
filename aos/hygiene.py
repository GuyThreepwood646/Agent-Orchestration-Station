"""Mechanical checks of an item's change, from the diff text and the list of files alone: no git, no agent.

Most of it only flags things for the reviewer to judge (see review_notes). One check acts on its own:
conflict markers left in a change are sent back before any review is paid for (conflict_files). Secrets are
reported by file and line, never by value."""
import re

from . import testing

CONFLICT_OPEN = re.compile(r"^<{7}( |$)")
CONFLICT_CLOSE = re.compile(r"^>{7}( |$)")
SKIP_MARK = re.compile(r"@pytest\.mark\.skip|pytest\.skip\(|@unittest\.skip|skipTest\(|\.skip\(|\bxit\(|\bxdescribe\(|"
                       r"\bxtest\(|\bt\.Skip\(|\[Ignore\b|#\[ignore\]|@Disabled\b|@Ignore\b")
ONLY_MARK = re.compile(r"\.only\(|\bfit\(|\bfdescribe\(")
ASSERT_LINE = re.compile(r"\bassert|\bexpect\(|\bAssert\.|\.should\b")
SECRET_KINDS = (("AWS access key", r"AKIA[0-9A-Z]{16}"),
                ("private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
                ("GitHub token", r"\bgh[pousr]_[A-Za-z0-9]{36,}"),
                ("Slack token", r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
                ("API key (sk-)", r"\bsk-[A-Za-z0-9]{32,}"),
                ("Google API key", r"AIza[0-9A-Za-z_-]{35}"))
SECRET = re.compile("|".join(p for _, p in SECRET_KINDS))
# Files that hold secrets by what they are called. An .example, .sample or .template copy is meant to be shared.
SECRET_FILE = re.compile(r"^(\.env(\..+)?|.+\.pem|.+\.keystore|google-services\.json)$")
SECRET_FILE_SAFE = re.compile(r"\.(example|sample|template)$")
TREE_SCAN_BYTES = 1_000_000   # a larger file is skipped by the whole-tree scan
TREE_SCAN_LIMIT = 50
CI_FILE = re.compile(r"^(\.github/workflows/|\.circleci/|\.gitlab-ci\.yml$|Jenkinsfile$|azure-pipelines|\.travis\.yml$|"
                     r"bitbucket-pipelines\.yml$|appveyor\.yml$)")
TEST_CONFIG = re.compile(r"(^|/)(pytest\.ini|tox\.ini|conftest\.py|\.coveragerc|setup\.cfg|karma\.conf\.js|"
                         r"jest\.config\.[cm]?[jt]s|vitest\.config\.[cm]?[jt]s|\.mocharc\.[a-z]+)$")
LOCKFILE = frozenset({"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Pipfile.lock", "uv.lock",
                      "Cargo.lock", "go.sum", "Gemfile.lock", "composer.lock", "packages.lock.json"})
STRAY = re.compile(r"(^|/)(\.tmp|tmp|logs?)/|\.(log|tmp|orig|rej|bak)$|~$")
LARGE_LINES = 800     # added lines in one file nobody claimed


def parse(diff):
    """A unified diff as [{"path", "added": [(line no in the new file, text)], "removed": [text], "binary", "new", "deleted"}]."""
    files, cur, new_no, in_hunk = [], None, 0, False
    for line in (diff or "").splitlines():
        if line.startswith("diff --git "):
            cur = {"path": line.split(" b/", 1)[-1].strip(), "added": [], "removed": [], "binary": False, "new": False, "deleted": False}
            files.append(cur)
            in_hunk = False
            continue
        if cur is None:
            continue
        if line.startswith("new file mode") and not in_hunk:
            cur["new"] = True
            continue
        if line.startswith("deleted file mode") and not in_hunk:
            cur["deleted"] = True
            continue
        if line.startswith("Binary files ") or line.startswith("GIT binary patch"):
            cur["binary"] = True
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            new_no, in_hunk = (int(m.group(1)) if m else 0), True
        elif not in_hunk:
            continue                              # headers such as ---/+++ and mode lines
        elif line.startswith("+"):
            cur["added"].append((new_no, line[1:]))
            new_no += 1
        elif line.startswith("-"):
            cur["removed"].append(line[1:])
        elif line.startswith(" "):
            new_no += 1
    return files


def conflict_files(files):
    """(path, line) of each file whose change adds both a conflict start and end marker. A file about
    conflict markers (its name says so) is not one: it quotes them on purpose."""
    out = []
    for f in files:
        if "conflict" in f["path"].lower():
            continue
        opened = [n for n, t in f["added"] if CONFLICT_OPEN.match(t)]
        if opened and any(CONFLICT_CLOSE.match(t) for _, t in f["added"]):
            out.append((f["path"], opened[0]))
    return out


def secret_file_name(path):
    """True when a file is called like one that holds secrets (.env, a key, a keystore, google-services.json)."""
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    return bool(SECRET_FILE.match(name)) and not SECRET_FILE_SAFE.search(name)


def secret_files(files):
    """Paths of the files a change adds or writes that are named like secret-bearing files. A file the
    change only deletes is not one."""
    return [f["path"] for f in files if secret_file_name(f["path"]) and not f["deleted"] and (f["new"] or f["added"] or f["binary"])]


def scan_tree(root, paths, limit=TREE_SCAN_LIMIT):
    """The secret match over a whole tree, for the end of a goal: ["file:line kind"] for the files in `paths`
    (relative to `root`; usually git ls-files), and "file (named like a secret file)" for those named so.
    Never the value. Binary and large files are skipped; the list is cut at `limit`."""
    import os
    out = []
    for p in paths:
        if len(out) >= limit:
            break
        if secret_file_name(p):
            out.append(f"{p} (named like a secret file)")
        full = os.path.join(root, p)
        try:
            if os.path.getsize(full) > TREE_SCAN_BYTES:
                continue
            with open(full, "rb") as fh:
                raw = fh.read()
        except OSError:
            continue
        if b"\0" in raw[:8192]:
            continue
        for n, text in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
            kinds = [k for k, rx in SECRET_KINDS if re.search(rx, text)]
            if kinds:
                out.append(f"{p}:{n} {kinds[0]}")
                if len(out) >= limit:
                    break
    return out


def review_notes(files, outside):
    """Lines for the reviewer's 'Mechanical findings' (none when there is nothing to say). `outside` lists
    the changed files outside the item's claim. Each line names a file, and a line where that helps."""
    lines = []

    def add(text, items, limit=6):
        if items:
            more = f" (and {len(items) - limit} more)" if len(items) > limit else ""
            lines.append(f"- {text}: " + ", ".join(items[:limit]) + more)

    add("Changed outside the files it was cleared for", list(outside))
    skips, onlys, secrets, cis, configs, locks, stray, big = [], [], [], [], [], [], [], []
    for f in files:
        p = f["path"]
        if testing.is_test_file(p):
            for n, t in f["added"]:
                if SKIP_MARK.search(t):
                    skips.append(f"{p}:{n}")
                if ONLY_MARK.search(t):
                    onlys.append(f"{p}:{n}")
            net = sum(1 for t in f["removed"] if ASSERT_LINE.search(t)) \
                - sum(1 for _, t in f["added"] if ASSERT_LINE.search(t))
            if net > 0:
                lines.append(f"- {net} assertion line(s) removed from {p} with none added in their place")
        for n, t in f["added"]:
            if SECRET.search(t):
                secrets.append(f"{p}:{n}")              # the file and line only: never the value
        if CI_FILE.search(p):
            cis.append(p)
        if TEST_CONFIG.search(p):
            configs.append(p)
        if p.rsplit("/", 1)[-1] in LOCKFILE or p.endswith(".lock"):
            locks.append(p)
        if p in outside and STRAY.search(p):
            stray.append(p)
        if p in outside and (f["binary"] or len(f["added"]) > LARGE_LINES):
            big.append(p + (" (binary)" if f["binary"] else f" ({len(f['added'])} added lines)"))
    add("Added skip or only markers in tests", skips + onlys)
    add("Possible secret added (file and line; the value is not shown)", secrets)
    add("Added or changed files named like secret files (.env, keys, keystores, google-services.json)", secret_files(files))
    add("CI files changed", cis)
    add("Test configuration changed", configs)
    add("Lockfiles changed", locks)
    add("Stray files (logs, temporary or backup copies)", stray)
    add("Large or binary files nobody claimed", big)
    return lines
