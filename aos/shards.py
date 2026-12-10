"""Split one Unity test run across several copies of the project, run at the same time.

Unity runs tests on one thread and locks its project folder, so a big suite leaves most of a
machine idle. AOS keeps extra copies of the batch worktree (_integration-2, -3 ...), each with
its own Library kept between batches, gives each a share of the test classes, and runs them
together. Shares are balanced by each class's measured run time from earlier runs, or by its number
of tests until there are times. Every shard names its classes: Unity checks a filter against
namespace and assembly names too, so an "everything else" filter matches the whole suite. Classes
that inherit their tests from a base class are found as well, so none fall through.
"""
import os
import re
import xml.etree.ElementTree as ET

CLASS = re.compile(r"\bclass\s+(\w+)")
DERIVED = re.compile(r"\bclass\s+(\w+)\s*(?:<[^>]*>)?\s*:\s*([\w.]+)")
TEST_ATTR = re.compile(r"\[(?:Test|UnityTest|TestCase(?:Source)?)\b")


def test_classes(project):
    """{class name: number of test attributes} for C# files under Assets that hold tests, plus
    classes that get their tests from a base class."""
    out, bases = {}, {}
    root = os.path.join(project, "Assets")
    for dirpath, dirs, files in os.walk(root):
        for f in files:
            if not f.endswith(".cs"):
                continue
            try:
                text = open(os.path.join(dirpath, f), encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for child, base in DERIVED.findall(text):
                bases[child] = base.rsplit(".", 1)[-1]
            n = len(TEST_ATTR.findall(text))
            if not n:
                continue
            names = CLASS.findall(text)
            if not names:
                continue
            # Attribute counts per class: split the file at each class declaration.
            parts = CLASS.split(text)
            for i in range(1, len(parts), 2):
                k = len(TEST_ATTR.findall(parts[i + 1])) if i + 1 < len(parts) else 0
                if k:
                    out[parts[i]] = out.get(parts[i], 0) + k
    changed = True
    while changed:                    # a derived class runs its base class's tests under its own name
        changed = False
        for child, base in bases.items():
            if base in out and child not in out:
                out[child] = out[base]
                changed = True
    return out


def plan(classes, n, durations=None):
    """Split class names into n shares of about equal cost (longest first, each to the lightest share).
    Cost is the measured seconds when known, else the number of tests times the median per-test time."""
    durations = durations or {}
    per_test = sorted(durations[c] / max(1, classes.get(c, 1)) for c in classes if c in durations)
    unit = per_test[len(per_test) // 2] if per_test else 1.0
    cost = {c: durations.get(c, classes[c] * unit) for c in classes}
    shares = [[] for _ in range(n)]
    load = [0.0] * n
    for c in sorted(cost, key=lambda c: -cost[c]):
        i = load.index(min(load))
        shares[i].append(c)
        load[i] += cost[c]
    return shares, load


def filters(shares):
    """A -testFilter regex per share, matching Namespace.Class.Method(args) for its classes only."""
    return ["(^|\\.)(" + "|".join(re.escape(c) for c in sorted(s)) + ")\\." for s in shares if s]


def read_results(path):
    """(totals dict, failed [(name, message)], class durations {name: seconds}) from an NUnit 3 file."""
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None, [], {}
    a = root.attrib
    totals = {k: int(a.get(k, 0) or 0) for k in ("total", "passed", "failed", "skipped")}
    failed = []
    for case in root.iter("test-case"):
        if case.get("result") == "Failed":
            msg = (case.findtext("failure/message") or "").strip().splitlines()
            failed.append((case.get("fullname") or case.get("name"), msg[0] if msg else ""))
    durations = {}
    for suite in root.iter("test-suite"):
        if suite.get("type") == "TestFixture":
            try:
                durations[suite.get("name")] = durations.get(suite.get("name"), 0.0) + float(suite.get("duration", 0))
            except ValueError:
                pass
    return totals, failed, durations
