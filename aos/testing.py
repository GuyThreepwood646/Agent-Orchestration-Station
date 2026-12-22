"""How agents write tests: the rules they are briefed with, the existing tests they must build on,
and a count of the tests a change adds, for the reviewer.

The goal is a suite that catches real breakage and runs fast: few tests, each guarding a behaviour
someone relies on, none repeating another. A project can replace the rules with its own
.aos/TESTING.md (Settings: testing.policy_doc).
"""
import os
import re
import subprocess

RULES = """\
Tests cost time on every batch, forever. Write the fewest tests that would catch a real break.

What earns a test
1. Behaviour a user or another module relies on: a public method's result, a business rule, a
   state change, a saved file's format.
2. A bug that happened: one regression test, named for the bug, that fails on the old code.
3. Logic that branches or computes: boundaries (empty, one, many, max, invalid), rounding, ordering.
4. Invariants whose break is expensive: money and resources never go negative, saves round-trip,
   a state machine cannot reach an illegal state.

What does not
- Getters, setters, constructors that only assign, constants and config values restated in a test.
- The framework's, engine's or a library's own behaviour (the standard library included).
- Private helpers on their own: test them through the public behaviour that uses them.
- Exact log, UI or error text, unless that text is the contract.
- The same path again through a different entry point, or a mock checked for what it was told.
- Output compared with a snapshot made by the same code (it only shows the code agrees with itself).

Group, do not repeat
- Cases that differ only in inputs and expected values are ONE parameterized test with a table
  (pytest.mark.parametrize, NUnit [TestCase], it.each, table-driven loops).
- One test per behaviour. Several asserts are fine when they describe one outcome.
- Shared setup goes in one fixture or builder, not copied into each test.

No duplicates
- Read the existing tests listed in your brief first. Extend an existing test or its case table when it
  already covers the unit; add a new test only for a failure no existing test would catch.
- When your change makes an existing test pointless or wrong, delete or rewrite it in the same item,
  and say so.

Fast by default
- Test at the lowest level that reaches the behaviour: plain unit tests over integration tests over
  end-to-end tests.
{levels}- No sleeps, real clocks, network or real disk unless that is the subject: inject the clock, use fakes
  and in-memory data. Keep fixtures small.
- A test that needs more than about a second gets the project's slow category or marker.

Prove it
- Each new test must fail when the behaviour it guards is broken (break it on purpose, run it, put it
  back), and its expected values come from the spec or by hand, not from running the code.
- Budget: at most {budget} new test cases in this item (a parameterized table counts once). Going over
  needs a sentence in your report saying why each extra one is needed.
- In your report, list each new or changed test on one line: the behaviour it guards and the bug it
  would catch."""

# Test levels by pack, added to the rules as bullets under "Fast by default".
LEVELS = {
    "software": "  Services and libraries: unit tests for logic, and integration tests only where modules meet\n"
                "  (a database, a queue, an HTTP call).\n",
    "web": "  Web: component tests for screens and widgets, and only a few end-to-end tests for the main\n"
           "  user flows.\n",
    "game-unity": "  Unity: EditMode over PlayMode unless frames, physics or scene loading are the point.\n",
}

PLAN_RULES = """\
- Ask for tests only where they guard behaviour someone relies on or a bug that happened. Do not plan
  items that only raise the test count, and do not ask for tests of getters, constants, engine or
  library behaviour.
- A pass mark names behaviours to cover ("rejects negative amounts; total survives save and load"),
  never a number of tests.
- Plan new tests inside the item that changes the behaviour, not as a separate item, unless the item
  is about test infrastructure.
- A bug fix, or a change to behaviour someone relies on, has its test in the same item, or its
  description says why not."""

REVIEW_RULES = """\
Budget per item: {budget} new test cases. The count of tests in this change is given with the diff.
Send back tests that: restate the implementation or a constant; test engine, framework or library
behaviour; repeat a path an existing test already covers; differ from a neighbour only in inputs
(they belong in one parameterized test); sleep, use real time or the network without need; compare
with a snapshot made by the code itself. Send back going over the budget unless the report gives a
reason for each extra test. Deleting a pointless test is a plus, not a loss of coverage."""

# Test files, by path.
TEST_PATH = re.compile(r"(^|/)(tests?|specs?|__tests__|Tests?|Editor/Tests?)/|(^|/)test_[^/]+\.py$|_test\.(py|go)$|"
                       r"\.(test|spec)\.[jt]sx?$|Tests?\.cs$", re.I)
# Test cases, by language. One match is one test method (a parameterized table counts once).
TEST_DEF = re.compile(
    r"^\s*(?:async\s+)?def\s+(test_\w+)"                                  # pytest / unittest
    r"|^\s*(?:it|test)(?:\.each\([^)]*\))?\(\s*['\"`]([^'\"`]+)"          # jest / mocha / vitest
    r"|\[(?:Test|UnityTest|TestCase(?:Source)?|Fact|Theory)\b[^\]]*\]\s*(?:\r?\n\s*\[[^\]]*\]\s*)*\r?\n?\s*"
    r"(?:public\s+)?(?:static\s+)?(?:async\s+)?[\w<>\[\]]+\s+(\w+)\s*\("  # NUnit / xUnit / Unity
    r"|^\s*func\s+(Test\w+)\(",                                           # go
    re.M)


def levels(packs):
    """The test-level bullets for the packs that are on (software always)."""
    on = set(packs or []) | {"software"}
    return "".join(LEVELS[p] for p in LEVELS if p in on)


def rules(cfg, repo, packs=None):
    """The test-writing rules for briefs: the project's TESTING.md if it has one, else the built-in rules
    with test levels for the packs that are on (packs None: the config's own)."""
    if packs is None:
        packs = cfg.packs_active() if hasattr(cfg, "packs_active") else ["software"]
    t = cfg["testing"]
    path = t.get("policy_doc") or os.path.join(repo, ".aos", "TESTING.md")
    path = path if os.path.isabs(path) else os.path.join(repo, path)
    if os.path.isfile(path):
        return open(path, encoding="utf-8", errors="replace").read().strip()
    return RULES.format(budget=t.get("max_new_tests_per_item", 6), levels=levels(packs))


def is_test_file(path):
    return bool(TEST_PATH.search(path.replace("\\", "/")))


def test_names(text):
    return [next(g for g in m.groups() if g) for m in TEST_DEF.finditer(text)]


def inventory(repo, files, limit=60):
    """Existing tests that already touch the item's files: test files named after them or that mention
    their module or class name, with their test names. So the agent extends instead of duplicating."""
    try:
        tracked = subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace").stdout.splitlines()
    except OSError:
        return ""
    tests = [f for f in tracked if is_test_file(f)]
    stems = set()
    for f in files:
        base = os.path.basename(f.replace("\\", "/")).split(".")[0]
        if base and not any(c in base for c in "*?[") and len(base) > 2:
            stems.add(base.lower().removeprefix("test_").removesuffix("tests").removesuffix("test"))
    if not stems:
        return ""
    out, total = [], 0
    for t in tests:
        p = os.path.join(repo, t)
        try:
            if os.path.getsize(p) > 400_000:
                continue
            text = open(p, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        low_name, low = t.lower(), text.lower()
        if not any(s in low_name or re.search(r"\b" + re.escape(s) + r"\b", low) for s in stems):
            continue
        names = test_names(text)
        if not names:
            continue
        shown = ", ".join(names[:25]) + (f", ... ({len(names)} in all)" if len(names) > 25 else "")
        out.append(f"- {t}: {shown}")
        total += 1
        if total >= limit:
            out.append("- ... more test files mention these names; search before adding a test")
            break
    return "\n".join(out)


def count_changes(diff):
    """(added, removed) test cases in a unified diff, from the lines added to and removed from test files."""
    plus, minus, in_test = [], [], False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            in_test = is_test_file(line.split(" b/", 1)[-1])
            continue
        if line.startswith("+++ ") or line.startswith("--- ") or not in_test:
            continue
        if line.startswith("+"):
            plus.append(line[1:])
        elif line.startswith("-"):
            minus.append(line[1:])
    return len(test_names(chr(10).join(plus))), len(test_names(chr(10).join(minus)))
