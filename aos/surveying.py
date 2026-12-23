"""The project survey in the engine: the `survey` report task type, PROJECT.md in the records, the Needs you
cards, and the text the planner and the briefs get from it (the parser and the brief are aos/survey.py).

What is stored, and where:
- <repo>/.aos/records/PROJECT.md: the survey text, committed in the records repository.
- kv survey:meta: {"commit", "at", "item"}: the commit the survey was made at (the base commit of its session),
  when it was written, and the item that wrote it. The stale test reads this, not the file.
- kv survey:candidates: the parsed candidate contracts (JSON list). Only stored here; a later session wires them.
- kv survey:settings: the parsed suggested settings (JSON object), compared with the config for the settings card.
- kv survey:hidden, survey:stale_dismissed, survey:settings_dismissed: what "Not now" and "Dismiss" hid.
"""
import copy
import hashlib
import json
import os
import re
import time

from . import git_ops, packs, projectdocs, survey
from .policy import cut_section
from .status import OPEN_STATUSES

SURVEY_TYPE = "survey"
PLAN_SECTIONS = ("Layout", "Build, run and test", "Conventions")
CONVENTIONS_LIMIT = 1200
# A guidance file this short goes into the brief as text, up to GUIDANCE_INLINE_TOTAL characters in all;
# longer ones are named, at most GUIDANCE_POINTERS of them.
GUIDANCE_INLINE = 800
GUIDANCE_INLINE_TOTAL = 2000
GUIDANCE_POINTERS = 3
# A file that only casts the reader in a role contradicts the role AOS gives, so it is left out. Kept narrow:
# after its headings, one paragraph that opens like this and holds no list, code, table, path or rule word.
_PERSONA_OPEN = re.compile(r"(you are|you're|act as) (a|an|the) ", re.I)
_RULE_SIGNS = re.compile(r"`|\||[\w.-]+[/\\][\w.-]*[/\\.]\w|^\s*([-*+]|\d+[.)])\s|\b(must|never|always|do not|don't)\b", re.I | re.M)
_FRONT_MATTER = re.compile(r"\A---[ \t]*\n.*?\n---[ \t]*(\n|\Z)", re.S)


def _persona_only(body):
    prose = "\n".join(l for l in body.splitlines() if not l.startswith("#")).strip()
    return bool(_PERSONA_OPEN.match(prose)) and "\n\n" not in prose and not _RULE_SIGNS.search(prose)
MAX_MISSING = 2                  # a survey missing more sections than this is sent back
STATUS_TTL = 60.0
BUILD_LINE_RE = re.compile(r"^\s*[-*]\s*Build\s*:\s*`([^`\n]+)`", re.M)   # "- Build: `cmd` (defined in ...)"
BUILD_WORD_RE = re.compile(r"\bbuild\b", re.I)


def _clean_report(text, title="Project survey"):
    """The document inside a report: from its '# <title>' line on, without a closing code fence."""
    text = (text or "").strip()
    m = re.search(rf"^# {title}[ \t]*$", text, re.M)
    if m:
        wrapped = "```" in text[:m.start()]               # the whole file inside a code fence: drop the closing one
        text = text[m.start():]
        if wrapped and text.count("```") % 2 == 1:
            text = re.sub(r"\n[ \t]*```[ \t]*\Z", "", text).rstrip()
    return text + "\n"


def check_report(text):
    """(parsed, findings): findings is empty when the report is a usable survey."""
    parsed = survey.parse(text)
    warnings = parsed["warnings"]
    missing = [w for w in warnings if w.startswith("missing section:")]
    if any("'# Project survey' title" in w for w in warnings) or len(missing) > MAX_MISSING:
        findings = [f"{n}. {w}" for n, w in enumerate(warnings, 1)] or ["1. The report is not a project survey."]
        findings.append(f"{len(findings) + 1}. Your final report must be the full PROJECT.md text, starting with the "
                        "'# Project survey' title, in the exact format the project-survey skill gives.")
        return parsed, findings
    return parsed, []


class SurveyMixin:
    """Engine methods for the survey. Persistent bits live in the kv table (see the module text)."""

    # ---------------------------------------------------------------- reading
    def survey_path(self):
        return os.path.join(self.cfg.dir, "records", "PROJECT.md")

    def survey_text(self):
        try:
            with open(self.survey_path(), encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return ""

    def survey_parsed(self):
        """The parsed survey, or None when there is none. Parsed again only when the file changed."""
        try:
            stamp = os.stat(self.survey_path())
        except OSError:
            return None
        key = (stamp.st_mtime_ns, stamp.st_size)
        hit = self.__dict__.get("_survey_parse")
        if not hit or hit[0] != key:
            hit = (key, survey.parse(self.survey_text()))
            self.__dict__["_survey_parse"] = hit
        return hit[1]

    def _survey_json(self, key, default):
        raw = self.store.kv_get(key)
        try:
            return json.loads(raw) if raw else default
        except ValueError:
            return default

    def survey_meta(self):
        return self._survey_json("survey:meta", {})

    def survey_item_open(self):
        """The id of a survey item still waiting, running or failed (not cancelled), or None."""
        marks = ",".join("?" * len(OPEN_STATUSES))
        rows = self.store.query(f"SELECT * FROM work_items WHERE archived=0 AND task_type=? AND status IN ({marks}) "
                                "ORDER BY id DESC", (SURVEY_TYPE, *OPEN_STATUSES))
        return next((r["id"] for r in rows if not self.map_folder(r)), None)

    # ---------------------------------------------------------------- the workspace map
    def map_folder(self, item):
        """The workspace folder when this survey item (or the first attempt of it) is a workspace map, else ''."""
        return self.store.kv_get(f"wsmap:{self._root(item)['id']}") or ""

    def map_item_open(self, folder):
        marks = ",".join("?" * len(OPEN_STATUSES))
        rows = self.store.query(f"SELECT * FROM work_items WHERE archived=0 AND task_type=? AND status IN ({marks}) "
                                "ORDER BY id DESC", (SURVEY_TYPE, *OPEN_STATUSES))
        return next((r["id"] for r in rows if self.map_folder(r) == folder), None)

    def map_survey_run(self, folder, name, brief):
        """Create the map item here, approved. It is marked before it is queued."""
        self._need_trust()
        iid = self.create_item(
            f"Map the workspace {name}", brief, task_type=SURVEY_TYPE, files=[], priority=3, status="proposed",
            pass_mark="The final report is the full MAP.md text, in the Workspace map format of the "
                      "project-survey skill.",
            notes="Workspace map")
        self.store.kv_set(f"wsmap:{iid}", folder)
        self.store.update("work_items", iid, status="queued")
        self.log("survey", f"#{iid} workspace map started for {name}")
        return iid

    def survey_retry_text(self, item):
        """What a sent-back survey item is told to report again."""
        if self.map_folder(item):
            return "Your last report was not a usable workspace map. Fix these and report the full MAP.md text:"
        return "Your last report was not a usable project survey. Fix these and report the full PROJECT.md text:"

    def _map_take(self, folder, item, report):
        from .workspace import Workspace
        text = _clean_report(report, "Workspace map")
        parsed = survey.parse_map(text)
        if parsed["errors"]:
            return [f"{n}. {w}" for n, w in enumerate(parsed["errors"], 1)]
        Workspace(folder).map_write(text, parsed["contracts"])
        self.log("survey", f"MAP.md written from #{item['id']}; {len(parsed['contracts'])} candidate contract(s)"
                           + (f" (warnings: {'; '.join(parsed['warnings'])[:300]})" if parsed["warnings"] else ""))
        return []

    # ---------------------------------------------------------------- staleness
    def _survey_git_count(self, since):
        """Commits on the base branch since `since`, or None when git cannot say."""
        try:
            out = git_ops.git(self.repo, "rev-list", "--count", f"{since}..refs/heads/{self.cfg['base_branch']}",
                              check=False)
            out = getattr(out, "stdout", out)
            return int(str(out).strip())
        except Exception:                                           # noqa: BLE001
            return None

    def _survey_head(self):
        try:
            return git_ops.rev(self.repo, f"refs/heads/{self.cfg['base_branch']}")
        except Exception:                                           # noqa: BLE001
            return ""

    def survey_stale_note(self):
        """'' when the survey is fresh or there is none, else the one-line note survey.stale gives. Cached 60 s,
        with no git call while it is: every dashboard poll asks twice."""
        meta = self.survey_meta()
        if not meta.get("commit") or self.survey_parsed() is None:
            return ""
        hit = self.__dict__.get("_survey_stale")
        if hit and hit[0] == meta["commit"] and time.time() - hit[1] < STATUS_TTL:
            return hit[2]
        age = int((time.time() - float(meta.get("at") or 0)) // 86400) if meta.get("at") else None
        note = survey.stale(meta["commit"], self._survey_git_count(meta["commit"]), age)
        self.__dict__["_survey_stale"] = (meta["commit"], time.time(), note)
        return note

    # ---------------------------------------------------------------- running a survey
    def survey_run(self, why="you asked"):
        """Create the survey item, approved (queued). One at a time: a survey already waiting is returned as it is."""
        self._need_trust()
        open_id = self.survey_item_open()
        if open_id:
            return open_id
        previous = self.survey_text() or None
        overview = self._survey_overview()
        name = os.path.basename(self.repo.rstrip("\\/")) or "this repository"
        iid = self.create_item(
            "Survey again" if previous else "Survey this project", survey.brief(name, overview, previous, report=True),
            task_type=SURVEY_TYPE, files=[], priority=3, status="queued",
            pass_mark="The final report is the full PROJECT.md text, in the exact format of the project-survey skill.",
            notes=f"Survey: {why}")
        self.store.kv_set("survey:hidden", "")
        self.log("survey", f"#{iid} survey started ({why})")
        return iid

    def _survey_overview(self):
        from .engine import repo_overview
        try:
            return repo_overview(git_ops.git(self.repo, "ls-files").splitlines()) or "(empty)"
        except Exception:                                           # noqa: BLE001
            return "(unavailable)"

    def survey_take(self, item, s, report):
        """Called when a survey item's report arrives. [] when the survey was taken in (PROJECT.md written,
        candidates and settings stored); else the findings that send the item back. A workspace map item goes to
        the workspace's records instead."""
        folder = self.map_folder(item)
        if folder:
            return self._map_take(folder, item, report)
        text = _clean_report(report)
        parsed, findings = check_report(text)
        if findings:
            return findings
        records = self.records
        with records.lock:
            records._write("PROJECT.md", text)
            records.commit("Project survey" + (f" at {parsed['commit']}" if parsed["commit"] else ""))
        commit = ""
        for ref in ((s or {}).get("base_commit") if s else None, parsed["commit"]):
            if ref:
                commit = str(ref)
                break
        commit = commit or self._survey_head()
        self.store.kv_set("survey:meta", json.dumps({"commit": commit, "at": time.time(), "item": item["id"]}))
        self.store.kv_set("survey:candidates", json.dumps(parsed["contracts"]))
        self.store.kv_set("survey:settings", json.dumps(parsed["settings"]))
        for key in ("survey:hidden", "survey:stale_dismissed"):
            self.store.kv_set(key, "")
        self.__dict__.pop("_survey_stale", None)
        extra = f" ({len(parsed['warnings'])} warning(s): {'; '.join(parsed['warnings'])[:300]})" if parsed["warnings"] else ""
        self.log("survey", f"PROJECT.md written from #{item['id']} at {commit[:10] or 'an unknown commit'}; "
                           f"{len(parsed['contracts'])} candidate contract(s){extra}")
        return []

    # ---------------------------------------------------------------- the settings the survey suggests
    def survey_settings_diff(self):
        """[{"key", "label", "now", "suggested", "set"}]: what the survey suggests that the config lacks. test_command
        replaces; packs and copy_files only add; pre_review_checks replaces. Nothing for a value the survey left empty."""
        sug = self._survey_json("survey:settings", None)
        if not isinstance(sug, dict):
            return []
        out = []
        cmd = sug.get("test_command")
        now = (self.cfg["test_command"] or "").strip()
        if isinstance(cmd, str) and cmd.strip() and cmd.strip() != now:
            out.append({"key": "test_command", "label": "Test command", "now": now or "(none)",
                        "suggested": cmd.strip(), "set": cmd.strip(), "added": [cmd.strip()]})
        chosen = self.cfg.data.get("packs")
        if isinstance(chosen, list) and sug.get("packs"):
            want = packs.normalize(sug["packs"])
            add = [p for p in want if p not in packs.normalize(chosen)]
            if add:
                out.append({"key": "packs", "label": "Packs", "now": ", ".join(packs.normalize(chosen)),
                            "suggested": "add " + ", ".join(add), "set": packs.normalize(list(chosen) + add),
                            "added": add})
        have = list((self.cfg["worktree_setup"] or {}).get("copy_files") or [])
        add = [f for f in dict.fromkeys(sug.get("copy_files") or []) if f not in have]
        if add:
            out.append({"key": "copy_files", "label": "Worktree setup: files to copy", "now": ", ".join(have) or "(none)",
                        "suggested": "add " + ", ".join(add), "set": have + add, "added": add})
        checks = [c.strip() for c in sug.get("pre_review_checks") or [] if isinstance(c, str) and c.strip()]
        now_checks = [c.strip() for c in self.cfg["pre_review_checks"] or [] if (c or "").strip()]
        if checks and checks != now_checks:
            out.append({"key": "pre_review_checks", "label": "Checks before review", "now": ", ".join(now_checks) or "(none)",
                        "suggested": ", ".join(checks), "set": checks})
        build = self.survey_build_command(self.survey_parsed())
        have_batch = [c.strip() for c in self.cfg["batch_checks"] or [] if (c or "").strip()]
        if build and not any(c == build or BUILD_WORD_RE.search(c) for c in have_batch):
            out.append({"key": "batch_checks", "label": "Batch check: production build",
                        "now": ", ".join(have_batch) or "(none)", "suggested": "add " + build,
                        "set": have_batch + [build], "added": [build]})
        docs = self.project_docs_new(sug.get("project_docs"))
        if docs:
            now_docs = [d["path"] for d in self.project_docs_loaded()[0]]
            out.append({"key": "project_docs", "label": "Project documents", "now": ", ".join(now_docs) or "(none)",
                        "suggested": "add " + ", ".join(f"{d['path']} ({d['kind']})" for d in docs), "set": docs})
        return out

    def survey_build_command(self, parsed):
        """The production build the survey found (its '- Build: `cmd`' line in Build, run and test), or ''."""
        text = ((parsed or {}).get("sections") or {}).get("Build, run and test") or ""
        m = BUILD_LINE_RE.search(text)
        cmd = m.group(1).strip() if m else ""
        return "" if cmd == "command" else cmd           # the template's placeholder, not a command

    def _settings_parts(self, diff):
        """What the survey suggests, one part at a time: a document by path and kind, a command or pack or file each
        on its own (order does not matter), the pre-review checks as one list (their order matters). No wording."""
        out = []
        for d in diff:
            if d["key"] == "project_docs":
                out += [f"project_docs={x['path'].lower()}|{x['kind']}" for x in d["set"]]
            elif d["key"] == "pre_review_checks":
                out.append("pre_review_checks=" + json.dumps(d["set"]))
            else:
                out += [f"{d['key']}={x}" for x in d["added"]]
        return out

    def _settings_digest(self, diff):
        return hashlib.sha1(json.dumps(sorted(self._settings_parts(diff)), sort_keys=True).encode()).hexdigest()[:10]

    def _settings_dismissed(self):
        """The parts the user dismissed. An old value (one digest, not a list) reads as none: the card may show once more."""
        try:
            raw = json.loads(self.store.kv_get("survey:settings_dismissed") or "[]")
        except ValueError:
            return set()
        return {x for x in raw if isinstance(x, str)} if isinstance(raw, list) else set()

    def survey_settings_apply(self):
        """Apply: write the differences through the normal config update."""
        self._need_trust()
        diff = self.survey_settings_diff()
        if not diff:
            return {"applied": []}
        data = copy.deepcopy(self.cfg.data)
        for d in diff:
            if d["key"] == "test_command":
                data["test_command"] = d["set"]
            elif d["key"] == "packs":
                data["packs"] = d["set"]
            elif d["key"] == "copy_files":
                ws = data.get("worktree_setup")
                data["worktree_setup"] = dict(ws if isinstance(ws, dict) else {}, copy_files=d["set"])
            elif d["key"] == "pre_review_checks":
                data["pre_review_checks"] = d["set"]
            elif d["key"] == "batch_checks":
                data["batch_checks"] = d["set"]
            elif d["key"] == "project_docs":            # its own file, beside the config
                self._project_docs_save(self.project_docs_loaded()[0] + d["set"])
        self.cfg.update(data)
        self.log("survey", "applied the survey's suggested settings: " + ", ".join(d["key"] for d in diff))
        return {"applied": [d["key"] for d in diff]}

    def survey_settings_dismiss(self):
        parts = self._settings_parts(self.survey_settings_diff())
        self.store.kv_set("survey:settings_dismissed", json.dumps(sorted(self._settings_dismissed() | set(parts))))
        return {"ok": True}

    # ---------------------------------------------------------------- Needs you
    def survey_dismiss(self):
        """Not now, on either survey card: the first-open card hides for good; the stale card until 50 more commits."""
        if self.survey_parsed() is None:
            self.store.kv_set("survey:hidden", "1")
        else:
            self.store.kv_set("survey:stale_dismissed", self._survey_head())
        self.__dict__.pop("_survey_stale", None)
        return {"ok": True}

    def survey_needs(self):
        out = []
        if not self.cfg.trusted or self.survey_item_open():
            return out
        parsed = self.survey_parsed()
        if parsed is None:
            if not self.store.kv_get("survey:hidden") and self._survey_head():
                out.append({"who": "project survey", "key": "sv0", "kind": "survey_first", "ts": time.time(),
                            "acts": [{"id": "survey", "label": "Survey"}, {"id": "dismiss", "label": "Not now"}],
                            "act": "survey_run", "decline": "survey_dismiss",
                            "text": "Survey this project: an agent maps its layout, commands, conventions and guidance "
                                    "files into PROJECT.md, so planners and agents work inside the project's own "
                                    "framework. It reads the repository and changes nothing in it."})
            return out
        note = self.survey_stale_note()
        if note:
            gone = self.store.kv_get("survey:stale_dismissed")
            quiet = bool(gone) and (self._survey_git_count(gone) or 0) <= survey.STALE_COMMITS
            if not quiet:
                meta = self.survey_meta()
                out.append({"who": "project survey", "key": f"sv{str(meta.get('commit') or '')[:10]}",
                            "kind": "survey_stale", "ts": float(meta.get("at") or time.time()),
                            "acts": [{"id": "survey", "label": "Survey"}, {"id": "dismiss", "label": "Not now"}],
                            "act": "survey_run", "decline": "survey_dismiss", "text": note})
        diff = self.survey_settings_diff()
        if diff and any(p not in self._settings_dismissed() for p in self._settings_parts(diff)):
            out.append({"who": "project survey", "key": "ss" + self._settings_digest(diff), "kind": "survey_settings",
                        "ts": float(self.survey_meta().get("at") or time.time()), "diff": diff,
                        "acts": [{"id": "apply", "label": "Apply"}, {"id": "dismiss", "label": "Dismiss"}],
                        "act": "survey_settings_apply", "decline": "survey_settings_dismiss",
                        "text": "The survey suggests settings that differ from the config (listed below)."})
        return out

    def survey_status(self):
        """For the dashboard: whether there is a survey, when and at which commit, whether it is stale or running."""
        meta, parsed = self.survey_meta(), self.survey_parsed()
        return {"exists": parsed is not None, "surveyed_at": (parsed or {}).get("surveyed_at"),
                "commit": ((meta.get("commit") or (parsed or {}).get("commit") or "")[:10]) if parsed else "",
                "written": meta.get("at"), "stale": self.survey_stale_note() if parsed else "",
                "running": self.survey_item_open(), "contracts": len(self._survey_json("survey:candidates", []))}

    # ---------------------------------------------------------------- prompt text
    def survey_plan_text(self):
        """For the planner: the survey's Layout, Build, run and test and Conventions, and the stale note, cut to
        plan_budgets.survey; one line when there is no survey. Never the guidance table."""
        parsed = self.survey_parsed()
        if parsed is None:
            return "No project survey yet."
        secs = parsed["sections"]
        body = "\n\n".join(f"### {n}\n{secs[n]}" for n in PLAN_SECTIONS if secs.get(n))
        note = self.survey_stale_note()
        text = "## Project survey (.aos/records/PROJECT.md)\n" + (body or "(its sections are empty)") + \
            (f"\n\n{note}" if note else "")
        budget = int((self.cfg.data.get("plan_budgets") or {}).get("survey") or 3000)
        return cut_section(text, budget, self.survey_path())

    def survey_brief_text(self, task_type):
        """For an implementer or reviewer brief: the Conventions (cut to 1200 characters at a line end) and the
        guidance files for this task type, the short ones as text and a few longer ones by path. '' when there
        is no survey."""
        parsed = self.survey_parsed()
        if parsed is None or task_type == SURVEY_TYPE:
            return ""
        lines = []
        conv = (parsed["sections"].get("Conventions") or "").strip()
        if conv:
            if len(conv) > CONVENTIONS_LIMIT:
                note = f"\n... cut at {CONVENTIONS_LIMIT} characters; the rest is in {self.survey_path()}"
                head = conv[:max(0, CONVENTIONS_LIMIT - len(note)) + 1]
                conv = head[:max(0, head.rfind("\n"))] + note
            lines.append("## Project conventions (from the project survey)\n" + conv)
        given = self.docs_given(task_type)               # its project documents are in the brief already
        rows = [r for r in survey.guidance_for(parsed, task_type)
                if projectdocs.clean_path(r["path"]).lower() not in given]
        lines += self._guidance_text(rows)
        return "\n\n".join(lines)

    def _guidance_text(self, rows):
        """The brief's parts for these guidance rows. A path that is missing or outside the repository is
        skipped, and so is a file that only assigns a persona."""
        root = os.path.realpath(self.repo)
        inline, pointers, used = [], [], 0
        for r in rows:
            path = os.path.realpath(os.path.join(root, r["path"]))
            if not os.path.normcase(path).startswith(os.path.normcase(root) + os.sep) or not os.path.exists(path):
                continue
            body = None
            if os.path.isfile(path):
                with open(path, encoding="utf-8-sig", errors="replace") as f:
                    text = f.read(20_000)
                body = _FRONT_MATTER.sub("", text).strip()
                if not body or _persona_only(body):
                    continue
            if body and len(body) <= GUIDANCE_INLINE and used + len(body) <= GUIDANCE_INLINE_TOTAL:
                inline.append(f"### {r['path']}\n{body}")
                used += len(body)
            elif len(pointers) < GUIDANCE_POINTERS:
                pointers.append(f"- {r['path']}: {r['summary']}")
        out = []
        if inline:
            out.append("## Project guidance (from the project survey)\n" + "\n\n".join(inline))
        if pointers:
            out.append("Where to look when the item leaves something open:\n" + "\n".join(pointers))
        return out
