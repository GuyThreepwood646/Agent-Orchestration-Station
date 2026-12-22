"""Checks for the project survey brief and parser (aos/survey.py). No agents, no git. Run: python tests/test_survey.py"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from aos import survey  # noqa: E402

GOOD = """# Project survey
Surveyed: 2026-12-17 at commit 1a2b3c4d5e

## Layout
- `aos/`: the Python engine and server (`aos/engine.py`).
- `aos-skills/skills/`: role skills, one folder each.
- Python 3.12 (`requirements.txt:1`), FastAPI (`requirements.txt:4`).

## Build, run and test
- Run: `run.ps1` (defined in `run.ps1:1`).
- Test: `python tests/test_units.py` (defined in `README.md:40`).

## Conventions
- Naming: snake_case functions (`aos/records.py:20`).
- Errors: functions return None on bad input (`aos/records.py:40`).
- Tests: plain asserts run as a script (`tests/test_units.py:1`).
- Format: none configured.

## Guidance files
| Path | Summary | Read by |
|---|---|---|
| `README.md` | Install and quick start | docs, all |
| `CLAUDE.md` | Rules for agents working here | all |
| `docs/workspaces.md` | Plan for workspaces | feature, docs |

## Suggested settings
```json
{"test_command": "python tests/test_units.py", "packs": [], "copy_files": [".env.example"]}
```

## Candidate contracts
```json
[{"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["ui"], "files": ["src/routes/saves.ts:12"], "evidence": "ui/saves.js:30 calls POST /api/saves", "change": "with-users"},
 {"name": "design-tokens", "kind": "tokens", "owner": "ui", "used_by": ["ui"], "files": ["tokens.json:1"], "evidence": "ui/theme.js:3 imports tokens.json", "change": "approve"}]
```
"""

SECTION_NAMES = ["Layout", "Build, run and test", "Conventions", "Guidance files",
                 "Suggested settings", "Candidate contracts"]


def _without_section(text, name):
    """The sample with one '## name' section removed (up to the next heading)."""
    lines = text.split("\n")
    out, skipping = [], False
    for line in lines:
        if line.startswith("## "):
            skipping = line[3:].strip() == name
        if not skipping:
            out.append(line)
    return "\n".join(out)


def _replace_once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


# Good sample: fields, guidance, settings, contracts, no warnings
p = survey.parse(GOOD)
assert p["surveyed_at"] == "2026-12-17" and p["commit"] == "1a2b3c4d5e", p
assert p["warnings"] == [], p["warnings"]
assert list(p["sections"]) == SECTION_NAMES, list(p["sections"])
assert [g["path"] for g in p["guidance"]] == ["README.md", "CLAUDE.md", "docs/workspaces.md"]
assert p["guidance"][0]["read_by"] == ["docs", "all"], p["guidance"][0]
assert p["settings"] == {"test_command": "python tests/test_units.py", "packs": [],
                         "copy_files": [".env.example"], "pre_review_checks": [], "project_docs": []}, p["settings"]
assert [c["name"] for c in p["contracts"]] == ["save-api", "design-tokens"], p["contracts"]
assert p["contracts"][0]["change"] == "with-users" and p["contracts"][1]["change"] == "approve"
print("OK good sample parses with no warnings")

# Broken json: settings and contracts fall back, warnings say so, nothing raises
broken = _replace_once(GOOD, '{"test_command": "python tests/test_units.py", "packs": [], "copy_files": [".env.example"]}',
                       '{"test_command": "python tests/test_units.py",')
broken = _replace_once(broken, '[{"name": "save-api"', '[{"name": "save-api",,')
p = survey.parse(broken)
assert p["settings"] == {"test_command": None, "packs": [], "copy_files": [], "pre_review_checks": [], "project_docs": []}, p["settings"]
assert p["contracts"] == [], p["contracts"]
assert any("Suggested settings json does not parse" in w for w in p["warnings"]), p["warnings"]
assert any("Candidate contracts json does not parse" in w for w in p["warnings"]), p["warnings"]
assert len(p["guidance"]) == 3, p["guidance"]
print("OK broken json gives defaults and warnings")

# Missing sections: each one named in a warning, the rest still read
p = survey.parse(_without_section(_without_section(GOOD, "Conventions"), "Guidance files"))
assert "missing section: Conventions" in p["warnings"], p["warnings"]
assert "missing section: Guidance files" in p["warnings"], p["warnings"]
assert p["guidance"] == [], p["guidance"]
assert len(p["contracts"]) == 2, p["contracts"]
print("OK missing sections are named and the rest is read")

# Unknown kind: dropped with a warning, the others kept
unknown = _replace_once(GOOD, '"kind": "tokens"', '"kind": "queue"')
p = survey.parse(unknown)
assert [c["name"] for c in p["contracts"]] == ["save-api"], p["contracts"]
assert any("unknown kind 'queue'" in w and "design-tokens" in w for w in p["warnings"]), p["warnings"]
print("OK unknown contract kind is dropped with a warning")

# Default change filling: missing change takes the kind default; invalid change takes the default too
no_change = '[{"name": "a", "kind": "spec"}, {"name": "b", "kind": "env"}, {"name": "c", "kind": "golden", "change": ""}]'
bad_change = '[{"name": "d", "kind": "schema", "change": "maybe"}]'
contracts_json = GOOD.split("```json\n")[2].split("\n```")[0]
p = survey.parse(_replace_once(GOOD, contracts_json, no_change))
assert [(c["name"], c["change"]) for c in p["contracts"]] == [("a", "approve"), ("b", "with-users"), ("c", "approve")], p["contracts"]
p = survey.parse(_replace_once(GOOD, contracts_json, bad_change))
assert p["contracts"][0]["change"] == "with-users", p["contracts"]
assert any("unknown change 'maybe'" in w for w in p["warnings"]), p["warnings"]
print("OK missing change fills the kind default")

# Guidance filter
p = survey.parse(GOOD)
assert [g["path"] for g in survey.guidance_for(p, "feature")] == ["README.md", "CLAUDE.md", "docs/workspaces.md"]
assert [g["path"] for g in survey.guidance_for(p, "ui")] == ["README.md", "CLAUDE.md"]
assert [g["path"] for g in survey.guidance_for(p, "ui")] != [g["path"] for g in p["guidance"]]
assert survey.guidance_for(p, "no-such-type") == [g for g in p["guidance"] if "all" in g["read_by"]]
print("OK guidance_for picks the type and 'all'")

# Stale thresholds
assert survey.stale("1a2b3c4d", 0, 0) == ""
assert survey.stale("1a2b3c4d", 50, 30) == ""
assert "stale" in survey.stale("1a2b3c4d", 51, 0) and "51 commits" in survey.stale("1a2b3c4d", 51, 0)
assert "stale" in survey.stale("1a2b3c4d", 0, 31)
assert "\n" not in survey.stale("1a2b3c4d", 51, 31)
print("OK stale thresholds")

# Brief
b = survey.brief("demo", "overview text")
assert "{out}" in b and "demo" in b and "overview text" in b and "<previous_survey>" not in b, b
b = survey.brief("demo", "overview", previous="# Project survey\nold")
assert "<previous_survey>" in b and "old" in b and "re-survey" in b, b
print("OK brief carries the repo, the overview and the previous survey")

# parse never raises on any input
for junk in (None, 42, "", "garbage", "```json\n[1\n```", "# Project survey\nSurveyed: nope",
             "## Suggested settings\n```json\n\"text\"\n```", "## Candidate contracts\n```json\n[1, null, {}]\n```",
             "## Guidance files\n| a |\n|||\n", b"bytes", ["list"]):
    p = survey.parse(junk)
    assert set(p) >= {"surveyed_at", "commit", "sections", "guidance", "settings", "contracts", "warnings"}, junk
    assert isinstance(p["warnings"], list), junk
print("OK parse never raises on junk input")

# Build proposal: a build line in Build, run and test becomes a batch_checks entry (surveying.survey_settings_diff)
from aos import surveying  # noqa: E402


class _Store:
    def kv_get(self, key):
        return json.dumps({"test_command": None, "packs": [], "copy_files": [], "pre_review_checks": [],
                           "project_docs": []}) if key == "survey:settings" else None


class _Cfg(dict):
    def __init__(self, batch):
        super().__init__(test_command="", batch_checks=list(batch), pre_review_checks=[], worktree_setup={})
        self.data = self


class _Eng(surveying.SurveyMixin):
    def __init__(self, text, batch=()):
        self.cfg = _Cfg(batch)
        self.store, self._text = _Store(), text

    def survey_parsed(self):
        return survey.parse(self._text)

    def project_docs_new(self, suggested):
        return []


def _batch_entries(eng):
    return [d for d in eng.survey_settings_diff() if d["key"] == "batch_checks"]


BUILD = _replace_once(GOOD, "- Test: `python tests/test_units.py` (defined in `README.md:40`).",
                      "- Test: `python tests/test_units.py` (defined in `README.md:40`).\n"
                      "- Build: `npm run build` (defined in `package.json:8`).")
got = _batch_entries(_Eng(BUILD))
assert len(got) == 1 and got[0]["set"] == ["npm run build"] and got[0]["suggested"] == "add npm run build", got
assert _batch_entries(_Eng(GOOD)) == [], "no build script, no proposal"
assert _batch_entries(_Eng(_replace_once(GOOD, "- Test: `python tests/test_units.py` (defined in `README.md:40`).",
                                         "- Test: `x` (defined in `y`).\n- Build: `command` (defined in `path:line`)."))) == [], \
    "the template placeholder is not a command"
assert _batch_entries(_Eng(BUILD, batch=["npm run build"])) == [], "already in batch_checks"
assert _batch_entries(_Eng(BUILD, batch=["unity -quit --build"])) == [], "a build already in batch_checks"
got = _batch_entries(_Eng(BUILD, batch=["unity -quit"]))
assert got and got[0]["set"] == ["unity -quit", "npm run build"], got
print("OK build proposal: shown for a build script, not without one or when batch_checks has a build")

print("ALL SURVEY TESTS PASSED")
