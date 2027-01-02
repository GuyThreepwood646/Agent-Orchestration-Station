"""The project setup checklist: the same requirements for every project, in Settings > Testing > Project setup and
as one Needs you card, so a project is fully set up without finding each gap by hand.

Rows, in order:
  tests     something tests every merge: a test command or a batch check.
  portable  a test command another machine can run (no Unity, Blender or other local tool). Only while machines are
            set up (Settings > Machines) and Local Mode is off: batch checks and tool commands always run here.
  found     every test project AOS finds in the repository (find_test_commands, plus the survey's test command) is
            run by the test command or a batch check. A test project added after the survey shows up here.
  unity     Unity projects: a batch check runs Unity (Engine.unity_check_missing).
  machines  each machine that takes this project's tests has the tool its test command needs (machines.kind_notes).

A failing row has a fix, applied through the normal config update, and a decline. A decline holds until what the
row is about changes (its signature): a new test project, another test command, another machine. The tests row
keeps the no-tests card's Accept the risk (no_tests_accepted) and the unity row the Unity card's Not now
(unity_check_dismissed), so earlier answers still hold.
"""
import copy
import json
import os
import re
import time

from . import git_ops

DECLINED_KEY = "setup:declined"
# Runners whose test command another check may already cover: (pattern a candidate matches, pattern a check matches).
_COVERS = [(re.compile(r"^(npm|yarn|pnpm|bun) test\b"), re.compile(r"^(npm|yarn|pnpm|bun|npx|node)\b")),
           (re.compile(r"pytest"), re.compile(r"pytest")),
           (re.compile(r"^cargo test\b"), re.compile(r"^cargo test\b")),
           (re.compile(r"^go test\b"), re.compile(r"^go test\b"))]
_TEST_SDK = re.compile(r"<IsTestProject>\s*true\s*</IsTestProject>|Microsoft\.NET\.Test\.Sdk", re.I)
_PY_TEST_FILE = re.compile(r"(^|/)(tests?/.*\.py|test_[^/]*\.py|[^/]*_test\.py)$")


def _read(repo, rel, limit=200_000):
    try:
        with open(os.path.join(repo, rel), encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


def find_test_commands(repo, skip_dirs=()):
    """Test commands for the test projects git tracks, most specific first: a .NET test project anywhere (outside
    skip_dirs, such as the Unity project, whose .csproj files Unity makes), and at the root a package.json test
    script, pytest, cargo or go. Tracked files only: other machines get the commit, not untracked files."""
    p = git_ops.git(repo, "ls-files", "-z", check=False)
    if p.returncode != 0:
        return []
    files = [f for f in p.stdout.split("\0") if f]
    skip = tuple(d.strip("/").lower() + "/" for d in skip_dirs if d and d.strip("/"))
    names = set(files)
    out = []
    for f in files:
        if f.lower().endswith(".csproj") and not f.lower().startswith(skip) and _TEST_SDK.search(_read(repo, f)):
            out.append(f"dotnet test {f}")
    if "package.json" in names:
        try:
            script = ((json.loads(_read(repo, "package.json") or "{}").get("scripts") or {}).get("test") or "")
        except ValueError:
            script = ""
        if script.strip() and "no test specified" not in script:
            run = "pnpm" if "pnpm-lock.yaml" in names else "yarn" if "yarn.lock" in names else \
                "bun" if "bun.lockb" in names or "bun.lock" in names else "npm"
            out.append(f"{run} test")
    if ("pytest.ini" in names or "conftest.py" in names
            or ("pyproject.toml" in names and "[tool.pytest" in _read(repo, "pyproject.toml"))
            or ("setup.cfg" in names and "[tool:pytest]" in _read(repo, "setup.cfg"))
            or any(_PY_TEST_FILE.search(f) for f in files if not f.lower().startswith(skip))):
        out.append("python -m pytest")
    if "Cargo.toml" in names:
        out.append("cargo test")
    if "go.mod" in names:
        out.append("go test ./...")
    return out


def covered(cand, checks):
    """Whether one of checks already runs candidate cand: it names the same command or project, or uses the same
    runner (any npm script, any pytest run)."""
    low = [c.strip().lower().replace("\\", "/") for c in checks if (c or "").strip()]
    c = cand.strip().lower()
    if any(c in x for x in low):
        return True
    if c.startswith("dotnet test "):
        path = c[len("dotnet test "):]
        folder = path.rsplit("/", 1)[0] if "/" in path else ""
        return any(x.startswith("dotnet") and ((folder and folder in x) or path in x) for x in low)
    for want, have in _COVERS:
        if want.search(c):
            return any(have.search(x) for x in low)
    return False


class SetupMixin:
    """Engine methods for the checklist. Needs self.cfg, self.store, self.tools, self.repo, self.log."""

    def _setup_declined(self):
        try:
            d = json.loads(self.store.kv_get(DECLINED_KEY) or "{}")
        except ValueError:
            return {}
        return d if isinstance(d, dict) else {}

    def _setup_test_machines(self):
        """The enabled machines with an address, as this project uses them (kinds and commands joined in)."""
        from . import machines
        if self.cfg.data.get("local_mode"):
            return []
        try:
            rows = machines.for_project(self.cfg)
        except (OSError, ValueError):
            return []
        return [m for m in rows if m.get("enabled") and (m.get("address") or "").strip()]

    def _is_tool_command(self, cmd):
        from .engine import split_command
        try:
            return bool(cmd.strip()) and bool(self.tools.tool_of(split_command(cmd)))
        except ValueError:
            return False

    def setup_candidates(self):
        """Test commands this project could run: the survey's suggestion first, then what find_test_commands sees.
        Cached for 60 s, since it lists the repository's files."""
        hit = self.__dict__.get("_setup_cand_cache")
        if hit and time.time() - hit[0] < 60:
            return hit[1]
        skip = []
        try:
            if "unity" in self.tools.names():
                rel = self.tools.unity_project()
                if rel:
                    skip.append(rel)
        except (OSError, ValueError):
            pass
        found = []
        try:
            found = find_test_commands(self.repo, skip)
        except (OSError, ValueError):
            pass
        sug = next((d["set"] for d in self.survey_settings_diff() if d["key"] == "test_command"), "")
        if not sug and hasattr(self, "_survey_json"):
            s = self._survey_json("survey:settings", None)
            sug = (s or {}).get("test_command") if isinstance(s, dict) else ""
        out = list(dict.fromkeys(([sug.strip()] if isinstance(sug, str) and sug.strip() else []) + found))
        self._setup_cand_cache = (time.time(), out)
        return out

    def setup_checklist(self):
        """[{"id", "title", "state": ok|fix|declined|na, "detail", "fix": {"label", "open"?} or None, "decline"}]."""
        cmd = (self.cfg["test_command"] or "").strip()
        checks = [c for c in [cmd, *(self.cfg["batch_checks"] or [])] if (c or "").strip()]
        cands = self.setup_candidates()
        portable = [c for c in cands if not self._is_tool_command(c)]
        declined = self._setup_declined()
        mach = self._setup_test_machines()
        rows = []

        def row(rid, title, state, detail, fix=None, decline="Not now", sig=""):
            if state == "fix" and sig and declined.get(rid) == sig:
                state = "declined"
            rows.append({"id": rid, "title": title, "state": state, "detail": detail, "fix": fix,
                         "decline": decline, "sig": sig})

        # 1. Something tests every merge.
        if checks and self.store.kv_get("no_tests_accepted"):
            self.store.kv_set("no_tests_accepted", "")     # forgotten once a check is set: it applies again if cleared
        if checks:
            row("tests", "Tests run before every merge", "ok", "Runs: " + "; ".join(checks))
        else:
            fix = {"label": f"Use {portable[0]}"} if portable else {"label": "Set a test command", "open": "testing"}
            st = "declined" if self.store.kv_get("no_tests_accepted") == "1" else "fix"
            row("tests", "Tests run before every merge", st,
                "Nothing runs tests before a merge: work merges on the reviewer's read alone.", fix, "Accept the risk")

        # 2. A test command another machine can run (only matters while machines are set up).
        sig = cmd + "|" + ",".join(sorted(m["name"] for m in mach))
        if not mach:
            row("portable", "A test command other machines can run", "na",
                "No other machines are set up (Settings > Machines), so every check runs on this PC.")
        elif cmd and not self._is_tool_command(cmd):
            row("portable", "A test command other machines can run", "ok",
                f"{cmd} can run on: " + ", ".join(m["name"] for m in mach) + ".")
        else:
            why = (f"The test command ({cmd}) needs a local tool, and tool checks always run on this PC."
                   if cmd else "There is no test command, and only the test command goes to other machines; "
                               "batch checks always run on this PC.")
            alt = next((c for c in portable if c != cmd), "")
            fix = {"label": f"Use {alt}"} if alt else {"label": "Set a test command", "open": "testing"}
            row("portable", "A test command other machines can run", "fix", why, fix, "Keep tests on this PC", sig)

        # 3. Every test project found is run.
        left = [c for c in cands if not covered(c, checks)]
        if not cands:
            row("found", "Every test project is run", "ok", "AOS found no test project besides the checks above.")
        elif not left:
            row("found", "Every test project is run", "ok", "Found and run: " + "; ".join(cands))
        else:
            row("found", "Every test project is run", "fix", "Found but not run by any check: " + "; ".join(left),
                {"label": "Add " + ("it" if len(left) == 1 else "them")}, "Leave it out", "|".join(sorted(left)))

        # 4. Unity projects: a check runs Unity.
        try:
            unity = "unity" in self.tools.names() and self.tools.unity_project() is not None
        except (OSError, ValueError):
            unity = False
        if not unity:
            row("unity", "A Unity check in every batch", "na", "Not a Unity project.")
        elif not self.unity_check_missing():
            row("unity", "A Unity check in every batch", "ok", "A batch check runs Unity.")
        else:
            st = "declined" if self.store.kv_get("unity_check_dismissed") == "1" else "fix"
            row("unity", "A Unity check in every batch", st,
                "No check compiles the project in Unity, so code that does not compile there can merge.",
                {"label": f"Add {self.UNITY_COMPILE_CHECK}"})

        # 5. Machines that take the tests have the tool the command needs.
        from . import machines
        takers = [m for m in mach if "test" in (m.get("kinds") or [])]
        bad = {m["name"]: machines.kind_notes(m, cmd)["test"] for m in takers}
        bad = {n: r for n, r in bad.items() if r}
        if not takers:
            row("machines", "Test machines have what the tests need", "na", "No machine takes this project's tests.")
        elif not cmd or self._is_tool_command(cmd):
            row("machines", "Test machines have what the tests need", "na",
                "Waits on a test command other machines can run (above).")
        elif not bad:
            row("machines", "Test machines have what the tests need", "ok",
                "Tests can go to: " + ", ".join(m["name"] for m in takers) + ".")
        else:
            row("machines", "Test machines have what the tests need", "fix",
                "; ".join(f"{n}: {r}" for n, r in bad.items()) + ". Those runs fall back to this PC.",
                {"label": "Stop sending tests there"}, "Keep it", "|".join(f"{n}:{r}" for n, r in sorted(bad.items())))
        for r in rows:
            r["auto"] = bool(r["fix"]) and not r["fix"].get("open")
        return rows

    def setup_needs(self):
        """The one Needs you card, while a row needs a fix. The tests row counts once work has merged or a test
        command was found, as the no-tests card did."""
        if not self.cfg.trusted:
            return []
        rows = [r for r in self.setup_checklist() if r["state"] == "fix"]
        if any(r["id"] == "tests" for r in rows) and not (self.setup_candidates() or self.store.query(
                "SELECT id FROM work_items WHERE status IN ('merging','merged','applied') LIMIT 1")):
            rows = [r for r in rows if r["id"] != "tests"]
        if not rows:
            return []
        acts = ([{"id": "fix", "label": "Fix all"}] if any(r["auto"] for r in rows) else
                [{"id": "open", "label": "Open Settings"}]) + [{"id": "decline", "label": "Not now"}]
        return [{"who": "project setup", "key": "setup-" + "-".join(f"{r['id']}{len(r['sig'])}" for r in rows),
                 "kind": "setup", "ts": time.time(), "rows": rows, "acts": acts,
                 "text": f"{len(rows)} setup requirement(s) are not met for this project (Settings > Testing > "
                         "Project setup). Every project needs them to test each merge and use other machines."}]

    # ---------------------------------------------------------------- answers
    def _setup_use(self, data, cands):
        """Put cands into data: the first one that needs no local tool becomes the test command when there is none
        or it needs a tool (that command moves to the front of the batch checks); the rest are added as batch checks."""
        cmd = (data.get("test_command") or "").strip()
        batch = [c for c in (data.get("batch_checks") or []) if (c or "").strip()]
        for c in cands:
            if (not cmd or self._is_tool_command(cmd)) and not self._is_tool_command(c):
                if cmd and cmd not in batch:
                    batch.insert(0, cmd)
                cmd = c
            elif c != cmd and c not in batch:
                batch.append(c)
        data["test_command"], data["batch_checks"] = cmd, batch

    def setup_act(self, rid, act):
        """A row's fix or decline, or the card's (rid "all"). Returns a short sentence of what was done."""
        self._need_trust()
        rows = {r["id"]: r for r in self.setup_checklist()}
        todo = [r for r in rows.values() if r["state"] == "fix"] if rid == "all" else [rows[rid]] if rid in rows else []
        if not todo:
            return "nothing to do"
        done = []
        if act == "decline":
            d = self._setup_declined()
            for r in todo:
                if r["id"] == "tests":
                    self.accept_no_tests()
                elif r["id"] == "unity":
                    self.store.kv_set("unity_check_dismissed", "1")
                else:
                    d[r["id"]] = r["sig"]
                done.append(r["title"])
            self.store.kv_set(DECLINED_KEY, json.dumps(d))
            self.__dict__.pop("_setup_cand_cache", None)
            return "left as it is: " + "; ".join(done)
        if act != "fix":
            raise ValueError("act must be fix or decline")
        data = copy.deepcopy(self.cfg.data)
        cands = self.setup_candidates()
        portable = [c for c in cands if not self._is_tool_command(c)]
        unity = False
        for r in todo:
            if not r["auto"]:
                continue
            if r["id"] in ("tests", "portable"):
                self._setup_use(data, [c for c in portable if c != (data.get("test_command") or "").strip()][:1])
            elif r["id"] == "found":
                checks = [data.get("test_command") or "", *(data.get("batch_checks") or [])]
                self._setup_use(data, [c for c in cands if not covered(c, checks)])
            elif r["id"] == "unity":
                unity = True
            elif r["id"] == "machines":
                from . import machines
                use = machines.tidy_use(data.get("machine_use"))
                cmd = (self.cfg["test_command"] or "").strip()
                for m in self._setup_test_machines():
                    if "test" in (m.get("kinds") or []) and machines.kind_notes(m, cmd)["test"]:
                        u = dict(machines.project_use(self.cfg, m))
                        u["kinds"] = [k for k in u.get("kinds") or [] if k != "test"]
                        use[m["name"]] = u
                data["machine_use"] = use
            done.append(r["title"])
        if data != self.cfg.data:
            self.cfg.update(data)
        if unity:
            self.add_unity_check()
        self.__dict__.pop("_setup_cand_cache", None)
        if done:
            self.log("settings", "project setup: fixed " + "; ".join(done))
        return ("fixed: " + "; ".join(done)) if done else "these need a form: open Settings > Testing"
