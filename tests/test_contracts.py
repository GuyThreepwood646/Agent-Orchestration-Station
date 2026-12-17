"""Checks for the contracts module (aos/contracts.py). No agents, no git. Run: python tests/test_contracts.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from aos import contracts, engine  # noqa: E402
from aos.survey import DEFAULT_CHANGE  # noqa: E402

TMP = os.path.join(ROOT, ".tmp")   # git-ignored; keeps test files out of the system temp folder
os.makedirs(TMP, exist_ok=True)


def contract(name, kind="api", owner="backend", used_by=(), files=(), doc="", change=None, evidence=""):
    c = {"name": name, "kind": kind, "owner": owner, "used_by": list(used_by), "files": list(files),
         "doc": doc, "change": change or DEFAULT_CHANGE.get(kind, "free"),
         "evidence": evidence}
    return c


SAVES = contract("save-api", used_by=["web/**", "mobile/**"], files=["api/saves.ts"],
                 doc="records/contracts/save-api.md")
SPEC = contract("rules-spec", kind="spec", owner="design", used_by=["engine/**"],
                files=["spec/rules.md"], doc="records/contracts/rules-spec.md")
FREE = contract("lint-notes", kind="golden", change="free", owner="", files=["notes/golden.txt"])


# ---- glob matching: same answers as engine.glob_match and engine.claims_overlap ----

GLOB_CASES = [
    # (path, pattern)
    ("src/api/saves.ts", "src/api/**"),
    ("src/api/v2/saves.ts", "src/api/**"),
    ("src/apix/saves.ts", "src/api/**"),
    ("web/app.tsx", "web/**"),
    ("web/deep/er/app.tsx", "web/**"),
    ("src/a.ts", "**/*.ts"),
    ("deep/nest/a.ts", "**/*.ts"),
    ("a.ts", "**/*.ts"),
    ("src/a.ts", "src/*.ts"),
    ("src/x/a.ts", "src/*.ts"),
    ("src/a.ts", "src/?.ts"),
    ("src/ab.ts", "src/?.ts"),
    ("src/a1.ts", "src/[a-z]1.ts"),
    ("src/saves.ts", "src/saves.ts"),
    ("src/saves.ts", "src/other.ts"),
    ("src/api/saves.ts", "src/api"),       # folder prefix
    ("src/apix/saves.ts", "src/api"),
    ("src/api", "src/api/saves.ts"),
    ("src/routes/saves.ts", "src/**"),
    ("docs/readme.md", "src/**"),
]


def test_glob_agrees_with_engine():
    for path, pattern in GLOB_CASES:
        if any(ch in pattern for ch in "*?["):
            assert contracts._glob_match(path, pattern) == engine.glob_match(path, pattern), (path, pattern)
        got = bool(contracts.touching([contract("x", files=[pattern])], [path]))
        assert got == engine.claims_overlap(path, pattern), ("overlap", path, pattern, got)


def test_glob_rules_by_hand():
    assert contracts.touching([contract("x", files=["src/api/**"])], ["src/api/v2/saves.ts"])
    assert not contracts.touching([contract("x", files=["src/api/**"])], ["src/apix/saves.ts"])
    assert contracts.touching([contract("x", files=["src/api"])], ["src/api/saves.ts"])
    assert not contracts.touching([contract("x", files=["src/api"])], ["src/apix/saves.ts"])
    assert contracts.touching([contract("x", files=["api/saves.ts"])], ["./api/saves.ts"])
    assert contracts.touching([contract("x", files=["api\\saves.ts"])], ["api/saves.ts"])


# ---- touching, users_of, plan_check ----

def test_touching():
    cs = [SAVES, SPEC, FREE]
    assert [c["name"] for c in contracts.touching(cs, ["api/saves.ts"])] == ["save-api"]
    assert [c["name"] for c in contracts.touching(cs, ["spec/**"])] == ["rules-spec"]
    assert [c["name"] for c in contracts.touching(cs, ["src/**"])] == []
    assert contracts.touching(cs, []) == []
    assert contracts.touching(cs, None) == []


def test_users_of():
    items = [{"id": 1, "files": ["api/saves.ts"]}, {"id": 2, "files": ["web/app.tsx", "web/x.tsx"]},
             {"id": 3, "files": ["mobile/**"]}]
    got = contracts.users_of(SAVES, items)
    assert got == {"web/**": [2], "mobile/**": [3]}, got
    assert contracts.users_of(SAVES, [{"id": 1, "files": ["api/saves.ts"]}]) == {"web/**": [], "mobile/**": []}
    assert contracts.users_of(SAVES, None) == {"web/**": [], "mobile/**": []}
    assert contracts.users_of({}, items) == {}


def test_plan_check_misses_a_user():
    items = [{"id": 7, "files": ["api/saves.ts"]}, {"id": 8, "files": ["web/app.tsx"]}]
    problems = contracts.plan_check([SAVES], items)
    assert problems == [
        "#7 changes contract save-api (api); plan a matching item for its users in mobile/**, "
        "or say why none is needed."], problems


def test_plan_check_covers_every_user():
    items = [{"id": 7, "files": ["api/saves.ts"]}, {"id": 8, "files": ["web/app.tsx"]},
             {"id": 9, "files": ["mobile/home.tsx"]}]
    assert contracts.plan_check([SAVES], items) == []


def test_plan_check_own_item_covers_its_users():
    # one item that changes the contract and its users together (same repository) passes
    items = [{"id": 1, "files": ["api/saves.ts", "web/**", "mobile/x.tsx"]}]
    assert contracts.plan_check([SAVES], items) == []
    # but its own files must hit each user pattern: here mobile/** is missed
    items = [{"id": 1, "files": ["api/saves.ts", "web/app.tsx"]}]
    problems = contracts.plan_check([SAVES], items)
    assert len(problems) == 1 and "mobile/**" in problems[0], problems


def test_plan_check_ignores_free_and_approve_and_untouched():
    items = [{"id": 1, "files": ["spec/rules.md"]}, {"id": 2, "files": ["notes/golden.txt"]},
             {"id": 3, "files": ["docs/x.md"]}]
    assert contracts.plan_check([SPEC, FREE, SAVES], items) == []
    assert contracts.plan_check([], items) == []
    assert contracts.plan_check([SAVES], None) == []


# ---- approval ----

def test_needs_approval():
    assert [c["name"] for c in contracts.needs_approval([SAVES, SPEC, FREE], ["spec/rules.md"])] == ["rules-spec"]
    assert contracts.needs_approval([SAVES, SPEC, FREE], ["api/saves.ts"]) == []
    assert contracts.needs_approval([FREE], ["notes/golden.txt"]) == []


# ---- briefs ----

def test_brief_part_empty_when_untouched():
    assert contracts.brief_part([SAVES], ["docs/x.md"], "implementer") == ""
    assert contracts.brief_part([], ["api/saves.ts"], "reviewer") == ""


def test_brief_part_implementer_and_reviewer():
    imp = contracts.brief_part([SAVES], ["api/saves.ts"], "implementer")
    assert "save-api" in imp and "api" in imp and "backend" in imp
    assert "web/**" in imp and "mobile/**" in imp
    assert "records/contracts/save-api.md" in imp
    assert "Check that the change and its users agree" not in imp
    rev = contracts.brief_part([SAVES], ["api/saves.ts"], "reviewer")
    assert rev.endswith("Check that the change and its users agree, and that the contract's doc was updated."), rev


def test_brief_part_trims_long_text():
    many = [contract(f"c{i}", used_by=["web/**"], files=[f"api/{i}.ts"], doc="d" * 200) for i in range(40)]
    files = [f"api/{i}.ts" for i in range(40)]
    text = contracts.brief_part(many, files, "reviewer")
    assert len(text) < 1500, len(text)
    assert contracts.BRIEF_NOTE in text
    assert text.endswith("Check that the change and its users agree, and that the contract's doc was updated.")


def test_user_part():
    assert contracts.user_part([SAVES], ["web/app.tsx"]).startswith("Contract save-api (api) is used by this item")
    assert "records/contracts/save-api.md" in contracts.user_part([SAVES], ["web/app.tsx"])
    assert contracts.user_part([SAVES], ["docs/x.md"]) == ""
    assert contracts.user_part([], ["web/app.tsx"]) == ""
    # an item that changes the contract gets the brief, not the user line
    assert contracts.user_part([SAVES], ["api/saves.ts", "web/app.tsx"]) == ""


# ---- drift ----

def test_drift():
    got = contracts.drift([SAVES, SPEC], ["api/saves.ts", "docs/x.md"], ["web/app.tsx"])
    assert got == [{"name": "save-api", "files": ["api/saves.ts"]}], got
    assert contracts.drift([SAVES], ["api/saves.ts"], ["api/saves.ts"]) == []
    assert contracts.drift([SAVES], ["docs/x.md"], []) == []
    assert contracts.drift([SAVES], ["api/saves.ts"], []) == [{"name": "save-api", "files": ["api/saves.ts"]}]


# ---- from_candidates ----

def test_from_candidates():
    candidates = [
        {"name": "Save API!", "kind": "api", "owner": "backend", "used_by": ["web/**"],
         "files": ["api/saves.ts"], "evidence": "route in api/saves.ts:3"},
        {"name": "rules-spec", "kind": "spec", "files": ["spec/rules.md"]},
        {"name": "bad", "kind": "nonsense", "files": []},
        {"name": "Save API!", "kind": "api"},
        {"kind": "api"},
        "junk",
    ]
    out = contracts.from_candidates(candidates, existing=["rules-spec"])
    assert [c["name"] for c in out] == ["Save API!"], out
    assert out[0]["doc"] == "records/contracts/save-api.md"
    assert out[0]["change"] == "with-users"
    assert out[0]["evidence"] == "route in api/saves.ts:3"
    out2 = contracts.from_candidates([{"name": "rules-spec", "kind": "spec"}],
                                     existing=[{"name": "rules-spec"}])
    assert out2 == []
    assert contracts.from_candidates(None) == []
    assert contracts.slug("  Save API!!  v2 ") == "save-api-v2"
    assert contracts.slug("!!!") == "contract"


# ---- load and save ----

def make_dir():
    return tempfile.mkdtemp(dir=TMP, prefix="contracts-")


def test_load_missing_file():
    d = make_dir()
    try:
        assert contracts.load(os.path.join(d, "nope.json")) == ([], [])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_load_broken_json_never_raises():
    d = make_dir()
    try:
        path = os.path.join(d, "contracts.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('[{"name": "x", "kind": ')   # cut off
        cs, warnings = contracts.load(path)
        assert cs == [] and len(warnings) == 1 and "not valid JSON" in warnings[0], warnings
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('{"name": "x"}')              # not a list
        assert contracts.load(path)[0] == []
        assert contracts.load(None)[0] == []
        assert contracts.load(d)[0] == []          # a folder, not a file
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_load_validates_entries():
    d = make_dir()
    try:
        path = os.path.join(d, "contracts.json")
        data = [
            {"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["web/**"],
             "files": ["api/saves.ts"], "doc": "records/contracts/save-api.md", "change": "with-users",
             "evidence": "x", "extra": 1},
            {"name": "tokens", "kind": "tokens", "used_by": "ui/**", "files": ["a.css", 3], "change": None},
            {"name": "weird", "kind": "nonsense"},
            {"name": "", "kind": "env"},
            "not an object",
            {"name": "free-one", "kind": "golden", "change": "maybe", "doc": 42},
        ]
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        cs, warnings = contracts.load(path)
        names = [c["name"] for c in cs]
        assert names == ["save-api", "tokens", "free-one"], names
        first = cs[0]
        assert first == {"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["web/**"],
                         "files": ["api/saves.ts"], "doc": "records/contracts/save-api.md",
                         "change": "with-users", "evidence": "x"}, first
        tokens = cs[1]
        assert tokens["change"] == "approve"            # default for tokens
        assert tokens["used_by"] == [] and tokens["files"] == ["a.css"]
        free_one = cs[2]
        assert free_one["change"] == "approve" and free_one["doc"] == "" and free_one["owner"] == ""
        assert any("unknown kind" in w for w in warnings), warnings
        assert any("used_by is not a list" in w for w in warnings), warnings
        assert any("not an object" in w for w in warnings), warnings
        assert any("no name" in w for w in warnings), warnings
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_save_round_trip_is_atomic():
    d = make_dir()
    try:
        path = os.path.join(d, "sub", "contracts.json")
        contracts.save(path, [SAVES, SPEC])
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        assert text.startswith('[\n  {\n    "name": "save-api"'), text[:60]
        cs, warnings = contracts.load(path)
        assert warnings == []
        assert cs == [SAVES, SPEC], cs
        leftovers = [f for f in os.listdir(os.path.dirname(path)) if f != "contracts.json"]
        assert leftovers == [], leftovers
        contracts.save(path, [])
        assert contracts.load(path) == ([], [])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_functions_accept_bad_input():
    bad = [None, 3, "x", {"a": 1}, [None, 3, "s"]]
    for value in bad:
        assert contracts.touching(value, value) == []
        assert contracts.needs_approval(value, value) == []
        assert contracts.plan_check(value, value) == []
        assert contracts.drift(value, value, value) == []
        assert contracts.brief_part(value, value, "reviewer") == ""
        assert contracts.user_part(value, value) == ""
        assert contracts.from_candidates(value, value) == []
        assert contracts.users_of(value, value) == {}
    assert contracts.brief_part([None, SAVES], ["api/saves.ts"], "implementer") != ""


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for test in tests:
        test()
        print("ok", test.__name__)
    print(f"{len(tests)} contract tests passed")


if __name__ == "__main__":
    main()
