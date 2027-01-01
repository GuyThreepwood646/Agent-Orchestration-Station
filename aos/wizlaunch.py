"""New project, from the approved plan to the build (LaunchMixin, part of WizardMixin): the launch
steps, the Unity project, the foundation item, and one epic at a time as a goal for AOS's own planner.

The step under way is launch.step in the wizard record. The scheduler's tick runs it; each step can be run again
after AOS was stopped in the middle of it, and finds what it already did. launch keeps:
  {step, item, survey, error, note, commands, engine}
commands: what the user approved with Start building. An epic's entry: {state, goal, plans, started, ended}; state is
todo, planning, building, stuck, waits (set aside for the owner by Work without me), stopped or done."""
import copy
import glob
import json
import os
import re
import shutil
import subprocess
import threading
import time

from . import git_ops, planform, planstages, projectdocs, requirements, tools, unity_runs
from .deadlock import DEP_DONE
from .hardware import NO_WINDOW
from .status import IN_FLIGHT, PROGRESSING

STEPS = ("docs", "packs", "engine", "config", "foundation", "settle", "epic")
LAUNCH_DUE = ("design", "launch", "E1")          # E1 starts with the launch, so what is due at E1 is due now
UNITY_TESTS = "unity -runTests -testPlatform EditMode -testResults results.xml"
UNITY_CREATE_MINUTES = 20
UNITY_IGNORE = """# made by Unity, never committed
/[Ll]ibrary/
/[Tt]emp/
/[Oo]bj/
/[Bb]uild/
/[Bb]uilds/
/[Ll]ogs/
/[Uu]ser[Ss]ettings/
/[Mm]emoryCaptures/
/results*.xml
*.csproj
*.sln
*.slnx
.vs/
.idea/
"""
DESCRIPTION_LIMIT = 4000
_EPIC_ID = re.compile(r"\bE\d+\b")
_TOKENS = re.compile(r"(^|/)(design-)?tokens\.(css|scss|ts|js|mjs|json)$", re.I)
FOUNDATION = """The first item of a new project: the skeleton every later item builds on. No feature work: later items \
build the features. The plan is settled; follow it, and say in your report where you could not."""
FOUNDATION_PASS = {
    "app": ("1. The test command passes with at least one real test.\n2. The app starts and shows its name.\n"
            "3. One token file holds the colours, sizes and fonts the screens will use{guide}.\n"
            "4. A clean clone installs from the committed lockfile."),
    "game": ("1. One EditMode test passes.\n2. The packages the architecture names are in the manifest.\n"
             "3. The Scripts, Tests and Scenes folders exist, and Scripts and Tests have assembly definitions.\n"
             "4. No generated folder is committed, and every asset has its .meta file.")}


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _short(goal):
    return " ".join(goal.split())


class LaunchMixin:
    _unity_job = None              # {"done", "error"} while the Unity project is being made
    _epic_asked = ""               # the epic this process asked a plan for: its plan ending without items is a failure

    def wizard_machine(self, path):
        """The tools the project will be built with, and their versions: a plan for a newer one cannot be built."""
        if path == "game":
            own = (self.tools.spec("unity") or {}).get("editors_dir") or ""
            return ", ".join(sorted({"Unity " + os.path.basename(d) for root in tools._unity_editor_roots(own)
                                     for d in glob.glob(os.path.join(root, "*")) if os.path.isdir(os.path.join(d, "Editor"))}))
        out = []
        for name in ("node", "python"):         # npm comes with node, and takes seconds to say its version
            exe = shutil.which(name)
            try:
                p = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20,
                                   creationflags=NO_WINDOW) if exe else None
            except (OSError, subprocess.TimeoutExpired):
                continue
            version = re.search(r"\d+(\.\d+)+", p.stdout) if p and not p.returncode else None
            if version:
                out.append(f"{name} {version.group(0)}")
        return ", ".join(out)

    # ---------------------------------------------------------------- what Start building approves
    def _plan_text(self, rel):
        """An approved planning document, from the repository."""
        return _read(os.path.join(self.repo, *rel.split("/")))

    def _unity_editor(self, want=""):
        """(program, version) of the editor to use: the one asked for if installed, else the newest."""
        own = (self.tools.spec("unity") or {}).get("editors_dir") or ""
        found = {os.path.basename(os.path.dirname(os.path.dirname(e))): e for root in tools._unity_editor_roots(own)
                 for e in glob.glob(os.path.join(root, "*", "Editor", "Unity.exe"))}
        if want in found:
            return found[want], want
        exe = self.tools.exe("unity") or ""
        return exe, next((v for v, e in found.items() if os.path.normcase(e) == os.path.normcase(exe)), "")

    def wizard_commands(self, w):
        """What AOS will run, from the approved architecture document. {} when it is not approved yet."""
        c = planform.commands(self._plan_text(planstages.ARCHITECTURE))
        if w["path"] != "game":
            return {k: c[k] for k in ("test", "install", "dev", "url") if c[k]} if c["test"] else {}
        folder = projectdocs.clean_path(c["unity_folder"] or "game")
        exe, version = self._unity_editor(c["unity"] or w.get("unity") or "")
        if not exe or not re.fullmatch(r"[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*", folder):
            return {}
        return {"unity": version or exe, "unity_folder": folder, "tests": UNITY_TESTS}

    def wizard_preview(self, w):
        """The launch page's part of GET /api/plan: the commands, the models and whether items wait for approval."""
        types = self.cfg["task_types"]

        def model(kind, tier=None):
            t = types.get(kind) or {}
            return ((t.get("tiers") or {}).get(tier or t.get("default_tier")) or {}).get("model") or ""

        game = w["path"] == "game"
        rows = {"Planning the work": self.cfg["orchestrator"]["model"],
                "Foundation": model("unity-editor") if game else model("build-config", "mid"),
                **({"Unity scenes and scripts": model("unity-scene"), "Work inside Unity": model("unity-editor"),
                    "Playtest": model("playtest")} if game else
                   {"Features": model("feature"), "Screens": model("ui"), "Browser tests": model("e2e")}),
                "Review": self.cfg["review"]["model"] if self.cfg["review"]["enabled"] else "",
                "Goal check": model("feature-review")}
        # Also the optional ones: without a browser every visual check of the new app reports that it saw nothing.
        missing = [f"{r['label']} is missing: {r['reason']}. {r['why']}" for r in
                   requirements.status(self.cfg, ["software", "game-unity" if game else "web"])
                   if not r["found"] and not r.get("provider") and (not r["optional"] or r["name"].startswith("playwright"))]
        return {"missing": missing, "commands": self.wizard_commands(w), "models": {k: v for k, v in rows.items() if v},
                "auto_approve": bool(self.cfg["auto_approve_plans"])}

    # ---------------------------------------------------------------- the user's buttons
    def wizard_launch(self, action):
        """start, retry (the failed step) or by_hand (the user did the failed step, or does without it)."""
        self._need_trust()
        if action == "start":
            return self._launch_start()
        w = self.wizard_record()
        step = w["launch"].get("step")
        if action not in ("retry", "by_hand"):
            raise ValueError("action must be start, retry or by_hand")
        if not w["launch"].get("error") or w["state"] not in ("launching", "building"):
            raise ValueError("no launch step has failed")
        if action == "retry":
            if step == "foundation":
                last = self._latest_attempt(w["launch"]["item"])
                if last and last["status"] not in PROGRESSING + ("merged", "needs_input"):
                    self.item_action(last["id"], "requeue")
            self._epic_asked = ""
            self._launch_note(step, error="")
            return {"step": step}
        if step == "engine":
            folder = w["launch"]["commands"]["unity_folder"]
            if not os.path.isfile(os.path.join(self.repo, folder, "ProjectSettings", "ProjectVersion.txt")):
                raise ValueError(f"there is no Unity project in {folder} yet: make it in Unity Hub with that folder "
                                 "name inside the project folder, then press this again")
            self._launch_note(step, error="", engine="made")
            return {"step": step}
        self._launch_next(step)
        return {"step": self.wizard_record()["launch"]["step"]}

    def _launch_start(self):
        w = self.wizard_record()
        if w["state"] != "planning":
            raise ValueError(f"the project is already {w['state']}")
        left = [r["label"] for r in self.wizard_stage_rows(w)
                if (w["stages"].get(r["id"]) or {}).get("status") not in ("approved", "skipped")
                and not (r.get("extra") and (w["stages"].get(r["id"]) or {}).get("status", "todo") == "todo")]
        if left or not self.wizard_stage_rows(w):
            raise ValueError("approve these first: " + ", ".join(left or ["the plan"]))
        if self.planner_busy():
            raise ValueError("the coach is still working; wait for it, or stop it")
        due = [m for m in self.matters() if m["state"] == "open" and m["due"] in LAUNCH_DUE and m["kind"] != "decision"]
        stop = [m["text"][:80] for m in due if m["blocking"]]
        if stop:
            raise ValueError("settle these first: " + "; ".join(stop[:3]))
        docs = {d: self._plan_text(d) for d in planstages.TEMPLATES}
        found = planform.check({d: t for d, t in docs.items() if t}, w["path"], w["depth"])
        bad = [f"{c['doc']} {c['where']}: {c['text']}" for c in found if c["level"] == "error"]
        if bad:
            raise ValueError("the approved documents have errors: " + "; ".join(bad[:3]))
        commands = self.wizard_commands(w)
        if not commands:
            raise ValueError("no Unity editor was found: install one with Unity Hub, or set its path in Settings"
                             if w["path"] == "game" else "the architecture document names no test command")

        def start(w):
            if w["state"] != "planning":
                raise ValueError(f"the project is already {w['state']}")
            w["state"] = "launching"
            w["launch"] = {"step": STEPS[0], "item": None, "survey": "", "error": "", "note": "", "commands": commands}
            for e in planform.epics(docs[planstages.EPICS]):
                w["epics"].setdefault(e["id"], {"state": "todo"})
        self.wizard_update(start)
        for m in due:                                # what does not block and was left: the page says so
            if m["kind"] != "task":
                self.matter_set(m["id"], "assumed")
        self.log("wizard", "building started: " + "; ".join(f"{k}: {v}" for k, v in commands.items()))
        return {"step": STEPS[0]}

    # ---------------------------------------------------------------- the steps
    def _launch_note(self, step, **fields):
        """Change launch, unless it has moved on from step meanwhile."""
        def change(w):
            if w["launch"].get("step") == step:
                w["launch"].update(fields)
        self.wizard_update(change)

    def _launch_next(self, step):
        def change(w):
            L = w["launch"]
            if L.get("step") != step or w["state"] not in ("launching", "building"):
                return
            L.update(error="", note="")
            at = STEPS.index(step) + 1
            if at < len(STEPS) and w["state"] == "launching":
                L["step"] = STEPS[at]
            else:
                L["step"], w["state"] = "", "building"
                for e in w["epics"].values():        # an epic whose plan the user gave up on can be started again
                    if e.get("state") == "planning":
                        e["state"] = "todo"
        self.wizard_update(change)

    def _wizard_tick_launching(self, w):
        while not self._draining and w["state"] == "launching":
            step, error = w["launch"]["step"], w["launch"].get("error")
            if error and step != "foundation":       # the foundation can also be mended from its own card
                return
            try:
                done = getattr(self, "_launch_" + step)(w)
            except (ValueError, OSError, KeyError, git_ops.GitError) as e:
                if str(e) != error:
                    self._launch_note(step, error=str(e) or type(e).__name__, note="")
                    self.log("wizard", f"launch step {step} failed: {e}")
                return
            if not done:
                if error:
                    self._launch_note(step, error="")
                return
            self.log("wizard", f"launch step {step} done")
            self._launch_next(step)
            w = self.wizard_record()

    def _wait_note(self, step, why):
        if (self.wizard_record()["launch"].get("note") or "") != why:
            self._launch_note(step, note=why)
        return False

    def _launch_docs(self, w):
        """The register's files as they are now, listed documents, and nothing left uncommitted."""
        from . import planner
        files = self.matter_files()
        if any(planner._load(self.repo, d) != t for d, t in files.items()):
            try:
                self._planner_land({"label": "the register"}, files)
            except planner._Wait as e:
                return self._wait_note("docs", str(e))
            for d, t in files.items():
                planner._store(os.path.join(self.plan_home, "approved"), d, t)
        self._planner_list([d for d in planner.DOC_KINDS if self._plan_text(d)])
        if not self.local_mode:
            out = git_ops.git(self.repo, "status", "--porcelain", "--untracked-files=all", check=False).stdout
            dirty = [x[3:] for x in out.splitlines() if x[:2] != "??" or x[3:].startswith("docs/")]
            if dirty:
                raise ValueError(f"the main checkout has uncommitted changes ({', '.join(dirty[:3])}), and they would "
                                 "hold every merge: commit or undo them")
        return True

    def _launch_packs(self, w):
        names = ["software", "game-unity" if w["path"] == "game" else "web"]
        if self.cfg.data.get("packs") != names:
            self.set_packs(names)
        return True

    # ---- the Unity project
    def _launch_engine(self, w):
        if w["path"] != "game":
            return True
        folder = w["launch"]["commands"]["unity_folder"]
        version = f"{folder}/ProjectSettings/ProjectVersion.txt"
        if git_ops.git(self.repo, "ls-files", "--", version, check=False).stdout.strip():
            return True
        job = self._unity_job
        if job and not job["done"]:
            return False
        self._unity_job = None
        if job and job["error"]:
            raise ValueError(job["error"])
        if job or w["launch"].get("engine") == "made":       # job: w may be older than its end
            return self._commit_unity(folder)
        if not self._fits_tool({k: float((self.tools.spec("unity") or {}).get(f, 0)) for k, f in
                                (("cpu", "cpu"), ("ram", "ram_gb"), ("vram", "vram_gb"))})[0]:
            return self._wait_note("engine", "waits for room on this machine to run Unity")
        self._unity_job = {"done": False, "error": ""}
        threading.Thread(target=self._make_unity, args=(folder, w["launch"]["commands"]["unity"], self._unity_job),
                         daemon=True).start()
        return self._wait_note("engine", "Unity is making the project; the first time takes a few minutes")

    def _make_unity(self, folder, version, job):
        """On its own thread. A project left half made (AOS or Unity was stopped) is opened, which completes it."""
        project = os.path.join(self.repo, *folder.split("/"))
        log = os.path.join(self.cfg.dir, "logs", "unity-create.log")
        try:
            os.makedirs(os.path.dirname(log), exist_ok=True)
            spec = self.tools.spec("unity") or {}
            lock = os.path.join(project, "Temp", "UnityLockfile")
            for _ in range(UNITY_CREATE_MINUTES * 12):   # an editor that an earlier AOS started still has it open
                try:
                    if os.path.exists(lock):
                        os.remove(lock)
                    break
                except OSError:
                    time.sleep(5)
            half = os.path.isfile(os.path.join(project, "ProjectSettings", "ProjectVersion.txt"))
            exe = self._unity_editor(version)[0]
            cmd = [exe, "-batchmode", "-nographics", "-quit", "-projectPath" if half else "-createProject", project,
                   "-logFile", log]
            cmd = unity_runs.add_accel(cmd, spec.get("accelerator") or "")
            self.log("tools", "unity: " + " ".join(cmd[1:]))
            with tools.reservation("unity", spec.get("cpu", 4), spec.get("ram_gb", 8), self.repo):
                p = subprocess.run(cmd, cwd=self.repo, capture_output=True, creationflags=NO_WINDOW,
                                   timeout=UNITY_CREATE_MINUTES * 60)
            if p.returncode or not os.path.isfile(os.path.join(project, "ProjectSettings", "ProjectVersion.txt")):
                errors = [x.strip() for x in _read(log).splitlines() if re.search(r"licen[cs]|error|abort", x, re.I)]
                raise ValueError(f"Unity could not make the project (exit {p.returncode}). "
                                 + (" ".join(errors[-3:])[:400] + " " if errors else "")
                                 + f"Often this is the licence: sign in once in Unity Hub. Log: {log}")
            self._launch_note("engine", engine="made")
        except subprocess.TimeoutExpired:
            job["error"] = f"Unity did not finish making the project in {UNITY_CREATE_MINUTES} minutes. Log: {log}"
        except Exception as e:                       # noqa: BLE001  (shown on the card; the thread must not die silently)
            job["error"] = str(e) or type(e).__name__
        finally:
            job["done"] = True

    def _commit_unity(self, folder):
        ignore = os.path.join(self.repo, *folder.split("/"), ".gitignore")
        if not os.path.exists(ignore):
            with open(ignore, "w", encoding="utf-8", newline="\n") as f:
                f.write(UNITY_IGNORE)
        if self.local_mode:
            return True
        if not self.batch_lock.acquire(blocking=False):
            return self._wait_note("engine", "a batch is using the main checkout")
        try:
            base, cur = self.cfg["base_branch"], git_ops.current_branch(self.repo)
            if cur != base:
                raise ValueError(f"the main checkout is on {cur}, not {base}: switch it back")
            git_ops.git(self.repo, "add", "--", folder)
            p = git_ops.git(self.repo, "commit", "-m", "Create the Unity project", "--", folder, check=False,
                            ident=not git_ops.has_identity(self.repo))
            if p.returncode:
                git_ops.git(self.repo, "reset", "-q", "--", folder, check=False)
                raise ValueError("git commit failed: " + (p.stderr or p.stdout).strip()[:400])
        finally:
            self.batch_lock.release()
        return True

    # ---- the commands
    def _launch_config(self, w):
        c, d = w["launch"]["commands"], copy.deepcopy(self.cfg.data)
        if w["path"] == "game":
            if UNITY_TESTS not in (d.get("batch_checks") or []):
                d["batch_checks"] = [UNITY_TESTS, *(d.get("batch_checks") or [])]
            d["tools"]["unity"].update(project_path=c["unity_folder"], seed_library=True)
        else:
            d["test_command"] = c["test"]
            if c.get("install"):                     # only where the merged foundation is: work trees have no lockfile yet
                d["worktree_setup"].update(install_command=c["install"], install_in=["integration"])
        self.cfg.update(d)
        self.log("config", "commands from the approved plan: " + "; ".join(f"{k}: {v}" for k, v in c.items()))
        return True

    # ---- the foundation
    def _foundation_text(self, w):
        text, rel = self._plan_text(planstages.ARCHITECTURE), planstages.ARCHITECTURE
        out = [FOUNDATION]
        if w["path"] == "app":
            out.append("AOS runs the commands below itself, in fresh copies of the repository; {port} is filled in by AOS. "
                       "Make them work exactly as written, and commit the lockfile.")
        else:
            out.append(f"AOS has made the empty Unity project in {w['launch']['commands']['unity_folder']}/ and "
                       f"committed it. It checks every batch with: {UNITY_TESTS}")
        room = DESCRIPTION_LIMIT - sum(map(len, out)) - 200
        for name in ("Foundation", "Structure") + (("Commands",) if w["path"] == "app" else ()):
            title, body = projectdocs.section(text, name)
            if title and room > 200:
                part = body if len(body) <= room else body[:room] + f"\n... (the rest is in {rel}, section {title})"
                room -= len(part)
                out.append(part)
        return "\n\n".join(out)

    def _launch_foundation(self, w):
        game, iid = w["path"] == "game", w["launch"].get("item")
        title = f"Build the foundation of {w['name'] or 'the project'}"[:200]
        if not iid:                                  # made by an AOS that stopped before it could note the id?
            old = self.store.query("SELECT id FROM work_items WHERE title=? AND parent_id IS NULL ORDER BY id LIMIT 1", (title,))
            iid = old[0]["id"] if old else None
        if not iid:
            folder = w["launch"]["commands"].get("unity_folder")
            guide = f", with the values of {planstages.UI_GUIDE}" if self._plan_text(planstages.UI_GUIDE) else ""
            iid = self.create_item(title, self._foundation_text(w), "unity-editor" if game else "build-config",
                                   [f"{folder}/**", ".gitignore"] if game else ["**"], status="proposed",
                                   tier=None if game else "mid", tier_reason="" if game else "the skeleton all later work builds on",
                                   pass_mark=FOUNDATION_PASS[w["path"]].format(guide=guide),
                                   tests="" if game else w["launch"]["commands"]["test"], notes="Made by New project.")
        if iid != w["launch"].get("item"):
            self._launch_note("foundation", item=iid)
        item = self.store.get("work_items", iid)
        if item["status"] == "proposed" and not item["parent_id"]:
            self.take_item_docs(iid, [f"{planstages.ARCHITECTURE}#Conventions"])
            self.write_brief_file(iid)
            self.item_action(iid, "approve")
        last = self._latest_attempt(iid)
        if last["status"] in ("merged", "applied"):
            return True
        if last["status"] in PROGRESSING + ("held", "needs_input", "sent_back", "retried"):
            return False
        raise ValueError(f"the foundation (#{last['id']}) is {last['status'].replace('_', ' ')}: "
                         + " ".join((last["notes"] or last["review"] or "no reason was given").split())[:250])

    # ---- contracts, installs and the survey
    def _launch_settle(self, w):
        self._settle_contracts(w)
        c = w["launch"]["commands"]
        if w["path"] == "app":
            d = copy.deepcopy(self.cfg.data)
            if c.get("install"):
                d["worktree_setup"]["install_in"] = ["work", "lane", "integration"]
            if c.get("dev"):
                d["dev_server"].update(command=c["dev"], **({"url": c["url"]} if c.get("url") else {}))
            if d != self.cfg.data:
                self.cfg.update(d)
        sid = w["launch"].get("survey")
        if not sid:
            if self.survey_parsed() is not None:
                return True
            sid = self.survey_run("new project")
            self._launch_note("settle", survey=sid)
        last = self._latest_attempt(sid)
        if last and last["status"] in PROGRESSING + ("sent_back", "retried"):
            return False
        if not last or last["status"] not in DEP_DONE:
            self.log("wizard", f"the survey (#{sid}) did not report; the launch goes on without it")
        return True

    def _settle_contracts(self, w):
        want = [{"name": "Project plan", "kind": "spec", "owner": "AOS", "used_by": [], "files": ["docs/planning/*.md"],
                 "change": "approve"}] + planform.contract_lines(self._plan_text(planstages.ARCHITECTURE))
        if w["path"] == "app" and not any(c["kind"] == "tokens" for c in want):
            files = git_ops.git(self.repo, "ls-files", check=False).stdout.splitlines()
            token = [f for f in files if _TOKENS.search(f)][:3]
            if token:
                want.append({"name": "Design tokens", "kind": "tokens", "owner": "", "used_by": [], "files": token,
                             "change": "approve"})
        have = {c["name"].lower() for c in self.contracts_list()}
        for c in want:
            if c["name"].lower() not in have:
                try:
                    self.contract_set(c)
                except ValueError as e:              # one bad line must not stop the launch
                    self.log("wizard", f"the contract {c['name']} was not saved: {e}")

    def _launch_epic(self, w):
        return self._epic_planned("E1")

    # ---------------------------------------------------------------- epics
    def wizard_epics(self):
        """The approved epics, in file order."""
        return planform.epics(self._plan_text(planstages.EPICS))

    def wizard_epic(self, eid, action, lessons=""):
        """The Plan tab's buttons on an epic. Writing a later epic in full, and the other cards' buttons, are planlife's."""
        self._need_trust()
        w = self.wizard_record()
        if w["state"] != "building":
            raise ValueError(f"the project is {w['state']}; epics start once it is being built")
        if action == "start":
            self.wizard_epic_start(eid)
            self.fun_wait_over()                  # your button
        elif action == "stop":
            e = w["epics"].get(eid) or {}
            if e.get("state") not in ("planning", "building", "stuck"):
                return self.life_stop_here()          # not a running epic: the card's "Stop here"
            run = self.goal_run()
            if run and run.get("goal") == e.get("goal") and run["state"] in ("running", "planning"):
                self.goal_run_action("stop")
            self._epic_set(eid, state="stopped")
            self.log("wizard", f"{eid} stopped: no more work is planned for it; items already made stay")
        else:
            return self.life_epic_action(eid, action, lessons)
        return {"ok": True}

    def _epic_set(self, eid, **fields):
        self.wizard_update(lambda w: w["epics"].setdefault(eid, {}).update(fields))

    def wizard_epic_start(self, eid):
        """Give an epic to AOS's planner as a goal. Refuses one not written in full, held by a matter, or while
        another is going."""
        w = self.wizard_record()
        epic = next((e for e in self.wizard_epics() if e["id"] == eid), None)
        if not epic:
            raise ValueError(f"there is no epic {eid} in {planstages.EPICS}")
        if epic["thin"]:
            raise ValueError(f"{eid} is only an outline so far; it has to be written in full first")
        going = [i for i, e in w["epics"].items() if e.get("state") in ("planning", "building", "stuck") and i != eid]
        if going or (w["epics"].get(eid) or {}).get("state") in ("building", "stuck"):
            raise ValueError(f"{(going or [eid])[0]} is still being built")
        held = [m["text"][:80] for m in self.matters(due=eid) if m["blocking"] and m["state"] == "open"]
        if held:
            raise ValueError(f"settle these before {eid}: " + "; ".join(held[:3]))
        goal = planform.epic_goal(epic)
        before = dict(w["epics"].get(eid) or {})
        self._epic_set(eid, state="planning", goal=goal, plans=[], started=time.time(), ended=None)
        self._epic_asked = eid
        try:
            self.plan(goal)
        except ValueError:
            self._epic_asked = ""
            self._epic_set(eid, **{"goal": "", "plans": [], **before, "state": "todo" if before.get("state") in (
                None, "planning") else before["state"]})
            raise
        self.wizard_update(lambda w: w.get("life", {}).update(halt=None, held=""))      # started: unattended work may go on
        self.log("wizard", f"{eid} {epic['name']} given to the planner")

    def epic_added_part(self, goal, followup=None):
        """For the plan prompt of an epic that already has added items, "" for any other plan."""
        texts = {goal, (followup or {}).get("goal")}
        epics = (self.wizard_record() or {}).get("epics") or {}
        plans = {p for e in epics.values() if e.get("goal") in texts for p in e.get("added") or []}
        rows = [r for r in self.store.query("SELECT id, title, plan_id FROM work_items WHERE archived=0 AND "
                                            "status<>'cancelled' ORDER BY id") if r["plan_id"] in plans]
        if not rows:
            return ""
        return ("\n\nThese items were already added to this epic. They count towards it: do not plan their work again.\n"
                + "\n".join(f"- #{r['id']} {r['title']}" for r in rows))

    def _planning_waits(self):
        """Whether a plan is being made, or waits for something other than the wizard."""
        return bool(self.planning or self.readback_pending() or self.store.kv_get("plan_after_readback")
                    or self._waiting_plan() or self.orchestrator_questions())

    def _epic_planned(self, eid):
        """Whether the epic has its plan; asks for it when nobody has. ValueError when the plan failed."""
        e = self.wizard_record()["epics"].get(eid) or {}
        if e.get("plans"):
            return True
        if self._planning_waits():
            return False
        if e.get("state") == "planning":
            made = self.store.query("SELECT plan_id FROM work_items WHERE plan_id<>'' AND created>=? AND "
                                    "substr(plan_goal,1,500)=? ORDER BY id LIMIT 1", (e["started"], _short(e["goal"])[:500]))
            if made:                                 # AOS stopped between making the items and noting the plan
                self._epic_set(eid, state="building", plans=[made[0]["plan_id"], *e.get("added", [])], added=[])
                return True
            if self._epic_asked == eid:
                last = self.store.query("SELECT status, summary FROM sessions WHERE role='orchestrator' AND started>=? "
                                        "ORDER BY id DESC LIMIT 1", (e["started"],))
                why = last[0]["summary"] if last and last[0]["status"] == "failed" else "it made no work items"
                raise ValueError(f"the plan for {eid} failed: {str(why)[:300]}")
        try:
            self.wizard_epic_start(eid)
        except ValueError:
            if self._planning_waits():               # someone else's plan began in this moment
                return False
            raise
        return False

    def _wizard_tick_building(self, w):
        self.planner_tick()
        if self._draining:
            return
        self.life_tick(w)
        self.matters_tick()
        eid = next((i for i, e in w["epics"].items() if e.get("state") in ("planning", "building", "stuck")), "")
        if not eid:
            return
        if w["epics"][eid]["state"] == "planning":
            if w["launch"].get("error"):
                return
            try:
                if self._epic_planned(eid) and w["launch"].get("step"):
                    self._launch_next("epic")
            except ValueError as e:
                self.wizard_update(lambda w: w["launch"].update(step="epic", error=str(e)))
                self.log("wizard", str(e))
            return
        state = self.wizard_epic_state(eid)
        if state != w["epics"][eid]["state"]:
            self._epic_set(eid, state=state, **({"ended": time.time()} if state == "done" else {}))
            self.log("wizard", f"{eid} is " + {"done": "finished", "stuck": "stuck: its card in Needs you says why",
                                               "waits": "waiting for you (its card in Needs you); Work without me "
                                                        "moves on to the next epic"}.get(state, "being built again"))

    def wizard_epic_state(self, eid):
        """planning, building, done or stuck, from the epic's goal run, goal check and items."""
        e = (self.wizard_record() or {"epics": {}})["epics"].get(eid) or {}
        if e.get("state") not in ("building", "stuck"):
            return e.get("state") or "todo"
        plans, run = set(e.get("plans") or []), self.goal_run()
        if any(r.get("owner") and not r.get("wanted") and self._run_is_epic(r, eid, e) for r in self._aside()):
            return "waits"                           # Work without me set its run aside for you: the next epic may go on
        recs = [r for r in self._checks().values() if plans & set(r["plans"])]
        if any(r["state"] == "card" for r in recs):
            return "stuck"
        if run and self._run_is_epic(run, eid, e):
            if run["state"] == "stopped":
                return "stuck"
            if run["state"] in ("running", "planning"):
                return "building"
            return "done"                            # done, or unmet and its card was accepted
        if recs or any(self._run_is_epic(r, eid, e) for r in self._aside()):
            return "building"                        # an epic's run set aside for another goal is not done
        items = [it for _, _, it in self._plan_items(sorted(plans))]
        if any(it["status"] in IN_FLIGHT and not it["archived"] for it in items):
            return "building"
        return "done" if any(it["status"] in DEP_DONE and not it["undelivered"] for it in items) else "stuck"

    # ---------------------------------------------------------------- hooks in goalrun.py
    def _epic_of(self, goal, followup=None, epic=""):
        """The epic a plan was made for, or "". A goal run's later wave has AOS's own wrapping of the goal. A plan
        for an epic in other words (your change to it, or its run planned again) is known by the epic's id: the
        one its "next" names, else the one its goal starts with."""
        w = self.wizard_record()
        if not w or w["state"] not in ("launching", "building"):
            return ""
        texts, run = {goal, (followup or {}).get("goal")}, self.goal_run()
        mine = run and texts & {run.get("pending") or None, run.get("wave_goal") or None} - {None}
        if mine:
            texts.add(run["goal"])
        found = next((i for i, e in w["epics"].items() if e.get("goal") and e["goal"] in texts), "")
        return found or self._epic_id(epic, w) or (self._epic_id(run.get("epic"), w) if mine else "") \
            or self._epic_id(str(goal or "")[:60], w)

    @staticmethod
    def _epic_id(text, w):
        """The one epic id of w that text names (E2 in "Epic E2 'Feed Snapjaws'"), or ""."""
        ids = {i for i in _EPIC_ID.findall(str(text or "")) if i in w["epics"]}
        return ids.pop() if len(ids) == 1 else ""

    def _run_is_epic(self, run, eid, e):
        """Whether a goal run (current or set aside) works on epic eid: by its goal, its plans or its epic's id."""
        return bool(run.get("goal") == e.get("goal") or set(e.get("plans") or []) & set(run.get("plans") or [])
                    or _EPIC_ID.findall(str(run.get("epic") or ""))[:1] == [eid])

    def epic_place(self, name):
        """" (epic 4 of 8)" for a card that names an epic of a new project, else ""."""
        try:
            w = self.wizard_record()
            ids = [e["id"] for e in self.wizard_epics()] if w else []
        except Exception:                                    # noqa: BLE001
            return ""
        eid = self._epic_id(name, {"epics": dict.fromkeys(ids)}) if ids else ""
        return f" (epic {ids.index(eid) + 1} of {len(ids)})" if eid else ""

    def project_line(self):
        """For every plan while a new project is being built: where the whole project stands, so a plan for one
        epic or one change keeps the rest in view. "" outside a new project."""
        try:
            w = self.wizard_record()
        except Exception:                                    # noqa: BLE001
            return ""
        if not w or w["state"] != "building":
            return ""
        say = {"done": "done", "planning": "being planned", "building": "being built", "stuck": "stuck",
               "waits": "waits for the user", "stopped": "stopped"}
        epics = [f"{e['id']} {e['name']} ({say.get((w['epics'].get(e['id']) or {}).get('state'), 'not started')})"
                 for e in self.wizard_epics()]
        if not epics:
            return ""
        left = [f"- {r.get('epic') or ' '.join(r['goal'].split())[:80]}: {self._left(r)}" for r in self._aside()
                if self._left(r)]
        return ("\n\n## The whole project\nThe user's goal is the whole project, built epic by epic in this order: "
                + "; ".join(epics) + ". This plan is one step of it: plan what it asks, keep the rest in view, and "
                "never treat one epic or one change as the whole goal."
                + ("\nWork of other goals that was set aside and is still open:\n" + "\n".join(left[:6]) if left else ""))

    def wizard_planned(self, goal, plan_id, made, followup=None, epic="", add=False):
        """goal_run_after_plan: note which plans belong to which epic. add: an addition, whose epic is the one
        given; the epic's state stays, so a finished one is not opened again. Additions to an epic whose own plan
        is still to come are kept beside its plans ("added") and join them with that plan."""
        eid = (epic if add else self._epic_of(goal, followup, epic)) if plan_id and made else ""
        if not eid:
            return

        def note(w):
            e = w["epics"].setdefault(eid, {"state": "todo"})
            key = "added" if add and e.get("state") in (None, "todo", "planning") else "plans"
            if plan_id not in e.setdefault(key, []):
                e[key].append(plan_id)
            if not add:
                e["plans"] += [p for p in e.pop("added", []) if p not in e["plans"]]
            if not add and e.get("state") in ("planning", "stuck", "waits", "done"):
                e["state"] = "building"            # done: your change to a finished epic opens it again
        self.wizard_update(note)
        if plan_id not in (self.wizard_record()["epics"][eid].get("plans") or []):
            return
        with self._check_lock:           # an epic planned again (a change held its items) has one goal check, over both plans
            recs, plans = self._checks(), set(self.wizard_record()["epics"][eid]["plans"]) - {plan_id}
            for key in [k for k, r in recs.items() if r.get("state") == "wait" and plans & set(r.get("plans") or [])][:1]:
                rec = recs.pop(key)
                recs[plan_id] = dict(rec, plans=[*rec["plans"], plan_id])
                self._save_checks(recs)

    def wizard_run_resumed(self, run):
        """A run set aside for you carries on: its epic is being built again."""
        w = self.wizard_record()
        if not w or w["state"] != "building":
            return
        plans = set(run.get("plans") or [])
        eid = next((i for i, e in w["epics"].items() if e.get("state") == "waits"
                    and (e.get("goal") == run.get("goal") or plans & set(e.get("plans") or []))), "")
        if eid:
            self._epic_set(eid, state="building")
            self.log("wizard", f"{eid} is being built again")

    def wizard_next(self, goal, nxt, followup=None):
        """goal_run_after_plan: the plan's "next" without what belongs to other epics. A planner that lists later
        epics as left would otherwise take the run on into them."""
        eid = self._epic_of(goal, followup) if isinstance(nxt, dict) else ""
        if not eid:
            return nxt
        known = set(self.wizard_record()["epics"]) - {eid}

        def other(text):
            ids = set(_EPIC_ID.findall(str(text or "")))
            return bool(ids & known) and eid not in ids

        rem = nxt.get("remaining") if isinstance(nxt.get("remaining"), list) else []
        keep = [r for r in rem if not other(r)]
        step = nxt.get("next_goal")
        if len(keep) == len(rem) and not other(step):
            return nxt
        self.log("wizard", f"left out of what is left of {eid}, as it belongs to other epics: "
                           + "; ".join(str(r)[:60] for r in rem if other(r))[:300])
        out = dict(nxt, remaining=keep, next_goal="" if other(step) else step)
        if not keep and (other(step) or not str(step or "").strip() or rem):
            out.update(done=True, next_goal="")
        return out

    # ---------------------------------------------------------------- matters that wait
    def matter_later(self, mid):
        """Remind me at the next epic: asked again before the epic after the one it is due at, or at release."""
        m = self.store.get("plan_matters", mid)
        if not m:
            raise ValueError(f"there is no matter {mid}")
        w = self.wizard_record()
        ids = [e["id"] for e in self.wizard_epics()] or list(w["epics"])
        at = max(ids.index(m["due"]) if m["due"] in ids else 0,
                 ids.index(self._wizard_next_epic(w)) if self._wizard_next_epic(w) in ids else 0)
        due = ids[at + 1] if at + 1 < len(ids) else "release"
        self.store.update("plan_matters", mid, state="later", due=due)
        return due

    def matters_assume(self):
        """Go on with every assumption and risk due by the launch that does not block. Returns how many."""
        rows = [m for m in self.matters() if m["state"] == "open" and m["due"] in LAUNCH_DUE and not m["blocking"]
                and m["kind"] in ("assumption", "risk")]
        for m in rows:
            self.matter_set(m["id"], "assumed")
        return len(rows)
