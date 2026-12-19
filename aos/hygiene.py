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
SECRET = re.compile(r"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{36,}|"
                    r"\bxox[abprs]-[A-Za-z0-9-]{10,}|\bsk-[A-Za-z0-9]{32,}|AIza[0-9A-Za-z_-]{35}")
CI_FILE = re.compile(r"^(\.github/workflows/|\.circleci/|\.gitlab-ci\.yml$|Jenkinsfile$|azure-pipelines|\.travis\.yml$|"
                     r"bitbucket-pipelines\.yml$|appveyor\.yml$)")
TEST_CONFIG = re.compile(r"(^|/)(pytest\.ini|tox\.ini|conftest\.py|\.coveragerc|setup\.cfg|karma\.conf\.js|"
                         r"jest\.config\.[cm]?[jt]s|vitest\.config\.[cm]?[jt]s|\.mocharc\.[a-z]+)$")
LOCKFILE = frozenset({"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Pipfile.lock", "uv.lock",
                      "Cargo.lock", "go.sum", "Gemfile.lock", "composer.lock", "packages.lock.json"})
STRAY = re.compile(r"(^|/)(\.tmp|tmp|logs?)/|\.(log|tmp|orig|rej|bak)$|~$")
LARGE_LINES = 800     # added lines in one file nobody claimed


def parse(diff):
    """A unified diff as [{"path", "added": [(line no in the new file, text)], "removed": [text], "binary"}]."""
    files, cur, new_no, in_hunk = [], None, 0, False
    for line in (diff or "").splitlines():
        if line.startswith("diff --git "):
            cur = {"path": line.split(" b/", 1)[-1].strip(), "added": [], "removed": [], "binary": False}
            files.append(cur)
            in_hunk = False
            continue
        if cur is None:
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
    add("CI files changed", cis)
    add("Test configuration changed", configs)
    add("Lockfiles changed", locks)
    add("Stray files (logs, temporary or backup copies)", stray)
    add("Large or binary files nobody claimed", big)
    return lines
