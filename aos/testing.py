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


# inventory(): the whole text stays within INVENTORY_CHARS; INVENTORY_TAIL is kept free for the closing line.
INVENTORY_CHARS = 4000
INVENTORY_TAIL = 200
INVENTORY_NAMES = 25       # test names shown per close file
INVENTORY_MENTIONS = 15    # mention-only files listed, as path and count


def inventory(repo, files, limit=60):
    """Existing tests that already touch the item's files, so the agent extends instead of duplicating.
    Close: a test file that is one of the item's files or whose name holds one of their names; listed with
    its test names. Mention: a test file that only mentions one of their names in its text; listed as path
    and count, at most 15. Lines are never cut; what does not fit is counted in a closing line."""
    try:
        tracked = subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace").stdout.splitlines()
    except OSError:
        return ""
    tests = [f for f in tracked if is_test_file(f)]
    item = {f.replace("\\", "/") for f in files}
    stems, labels = set(), []
    for f in files:
        base = os.path.basename(f.replace("\\", "/")).split(".")[0]
        if base and not any(c in base for c in "*?[") and len(base) > 2:
            stems.add(base.lower().removeprefix("test_").removesuffix("tests").removesuffix("test"))
            labels.append(base)
    if not stems:
        return ""
    close, mention = [], []
    for t in tests:
        p = os.path.join(repo, t)
        try:
            if os.path.getsize(p) > 400_000:
                continue
            text = open(p, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        low_name, low = t.lower(), text.lower()
        in_name = t in item or any(s in low_name for s in stems)
        if not in_name and not any(re.search(r"\b" + re.escape(s) + r"\b", low) for s in stems):
            continue
        names = test_names(text)
        if not names:
            continue
        (close if in_name else mention).append((t, names))
    out, used, shown, listed_mentions, hidden = [], 0, 0, 0, 0
    budget = INVENTORY_CHARS - INVENTORY_TAIL

    def take(line, keep=0):
        # keep: characters that must stay free for the lines still to come
        nonlocal used
        if used + len(line) + 1 + keep > budget:
            return False
        out.append(line)
        used += len(line) + 1
        return True

    # Every close file gets at least its path and count; names are added while the room lasts.
    short_lines = [f"- {t} ({len(names)} tests)" for t, names in close]
    later = sum(len(s) + 1 for s in short_lines)
    for (t, names), short in zip(close, short_lines):
        later -= len(short) + 1
        shown_names = ", ".join(names[:INVENTORY_NAMES]) + (
            f", ... ({len(names)} in all)" if len(names) > INVENTORY_NAMES else "")
        if shown < limit and (take(f"- {t}: {shown_names}", later) or take(short, later)):
            shown += 1
        else:
            hidden += 1
    for t, names in mention:
        if shown < limit and listed_mentions < INVENTORY_MENTIONS and take(f"- {t} ({len(names)} tests)"):
            shown += 1
            listed_mentions += 1
        else:
            hidden += 1
    if hidden:
        # Up to three of the item's names, whole; a name that would push the line past the tail is left out.
        end = " before adding a test"
        where = []
        for name in dict.fromkeys(labels):
            if len(where) == 3:
                break
            trial = where + [name]
            line = f"- ... {hidden} more test files mention these names; search the test folders for " \
                   f"{', '.join(trial)}{end}"
            if len(line) <= INVENTORY_TAIL:
                where = trial
        suffix = f" for {', '.join(where)}" if where else ""
        out.append(f"- ... {hidden} more test files mention these names; search the test folders{suffix}{end}")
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
