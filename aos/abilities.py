"""What each task type may do: one sheet, made from the settings that enforce it.

elsewhere() turns the task types' own settings into what a work session's guard file refuses, naming the types
that may. Sheet then asks the guard (guard.decide) what a session of each type gets, and prints that. So the sheet
is not written beside the rules: it is their answer. A command of a type that has no name here shows as itself, and
tests/test_abilities.py fails until it has one.
"""
import os
import re

from . import guard
from .config import DEFAULTS, DEPENDENCY_COMMANDS, TIERS

HELPERS = {"unity": "unity_cmd.py", "orphans": "unity_orphans.py", "vgac": "vgac.py", "browser": "browse.py",
           "look": "look.py"}
# In the order they are printed.
LABELS = {"unity": "Unity through AOS's wrapper", "vgac": "VGAC", "packages": "add or remove packages",
          "look": "judge pictures", "browser": "local page in a browser", "orphans": "unused-code scan"}
# Helpers that only read or look: every session that changes files may run them.
COMMON = {"look", "orphans"}
NO_UNITY = "runs no Unity at all: no Unity test, compile, import or play mode."
PLACEHOLDERS = {"unity": "{unity_cmd}", "orphans": "{orphans}"}


def commands(tt):
    return list(tt.get("allow_commands") or []) + list(tt.get("report_commands") or [])


def runs_unity(tt):
    """Whether sessions of this type start Unity, through AOS's wrapper: its settings or its brief say so."""
    return HELPERS["unity"] in guard.helper_scripts(commands(tt)) or PLACEHOLDERS["unity"] in (tt.get("brief") or "")


def _has(tt, key):
    """A type that changes files may also have a helper because its brief tells it to run it. A report type's guard
    lets it run only its report_commands, whatever its brief says."""
    if HELPERS[key] in guard.helper_scripts(commands(tt)):
        return True
    brief = tt.get("brief") or ""
    return tt.get("produces") != "report" and (HELPERS[key] in brief or PLACEHOLDERS.get(key, HELPERS[key]) in brief)


def given(name, tt):
    """The abilities a type's settings give it (a set of LABELS keys, and "web")."""
    out = {k for k in HELPERS if _has(tt, k)}
    if tt.get("produces") != "report":
        out |= COMMON
    base = DEFAULTS["task_types"].get(name, {})
    if any(c in DEPENDENCY_COMMANDS for c in commands(tt)):
        out.add("packages")
    if tt.get("web", base.get("web")) is True:
        out.add("web")
    return out


def web(name, tt):
    """Whether sessions of this type may search and read the web."""
    return "web" in given(name, tt)


def unnamed(tt):
    """The commands a type is given that have no name on the sheet."""
    return [c for c in commands(tt) if c not in DEPENDENCY_COMMANDS
            and not set(guard.helper_scripts([c])) & set(HELPERS.values())]


def elsewhere(types, name, offered=None):
    """What the guard refuses a session of type `name`, for its session file: {guard key: the types that may}.
    offered: the types plans offer here, so a refusal names no type this project does not use."""
    mine = given(name, types.get(name) or {})
    every = {n: given(n, tt) for n, tt in types.items() if offered is None or n in offered}
    out = {}
    for k in (*LABELS, "web"):
        if k in mine:
            continue
        who = ", ".join(n for n, has in every.items() if k in has)
        out[HELPERS.get(k, k)] = who
        if k == "browser":
            out["browser"] = who            # the CLI's own browser tools
    return out


class Sheet:
    """The sheet for one project's settings. types: {name: task type}. guard_cfg: the guard settings. web_tools(name,
    provider name): whether that provider's CLI offers a session of that type web tools at all; hooked(provider name):
    whether the guard's hook runs there; text(provider name): it runs no tools. unity_project(): whether the project has one."""

    def __init__(self, types, guard_cfg, web_tools, hooked, text, offered=None, unity_project=lambda: True):
        self.unity_project = unity_project
        self.types, self.cfg, self.offered = types, guard_cfg, offered
        self.web_tools, self.hooked, self.text = web_tools, hooked, text
        self.names = [n for n in types if offered is None or n in offered]
        self._can = {}

    def warm(self):
        """Every answer looked up now, so nothing is probed later."""
        for n in self.types:
            self.can(n)
        return self

    def session(self, name):
        """The guard fields a work session of this type gets, as Engine writes them."""
        tt = self.types[name]
        report = tt.get("produces") == "report"
        return {"role": "report" if report else "implementer", "type": name,
                "deny": list(self.cfg.get("deny_commands") or []), "protect": list(self.cfg.get("protect") or []),
                "allow_run": list(tt.get("report_commands" if report else "allow_commands") or []),
                "allow_urls": list((tt.get("grants") or {}).get("services") or []),
                "elsewhere": elsewhere(self.types, name, self.offered)}

    def _probes(self):
        """{ability: a command that needs it}."""
        out = {}
        for k, script in HELPERS.items():
            path = (guard.helper_paths(script) or guard.helper_paths(script, existing=False))[0].replace("\\", "/")
            out[k] = f'python -X utf8 "{path}" x'
        return dict(out, packages="npm install left-pad")

    def can(self, name):
        """What the guard lets a session of this type do: {"writes", "runs", "has": [LABELS keys], "web": [tiers],
        "services": [...], "gpu": GB, "commands": [...]}."""
        if name in self._can:
            return self._can[name]
        tt = self.types[name]
        wt = os.path.join(guard.AOS_DIR, "no-such-worktree")
        sess = dict(self.session(name), worktree=wt)
        ok = lambda tool, args: not guard.decide(sess, tool, args)
        tiers = tt.get("tiers") or {}
        web = [t for t in TIERS if t in tiers and self.web_tools(name, tiers[t].get("provider"))
               and ok("WebSearch", {"query": "x"})]
        urls = [u for u in sess["allow_urls"] if ok("Bash", {"command": f"curl {u}/x"})]
        self._can[name] = {"writes": ok("Write", {"file_path": os.path.join(wt, "a.txt")}),
                "runs": ok("Bash", {"command": "python tools/x.py"}),
                "has": [k for k, c in self._ordered() if ok("Bash", {"command": c})],
                "web": web, "services": urls, "gpu": float((tt.get("grants") or {}).get("gpu_gb") or 0),
                "commands": unnamed(tt)}
        return self._can[name]

    def _ordered(self):
        probes = self._probes()
        return [(k, probes[k]) for k in LABELS]

    def _what(self, name):
        """What follows the letter on a type's line."""
        c = self.can(name)
        extra = [LABELS[k] for k in c["has"] if not (k in COMMON and c["writes"])]
        gpu = [f"GPU {c['gpu']:g} GB"] if c["gpu"] else []
        if c["services"]:
            gpu.append("services " + ", ".join(re.sub(r"^https?://", "", u) for u in c["services"]))
        extra += gpu
        if c["web"]:
            tiers = [t for t in TIERS if t in (self.types[name].get("tiers") or {})]
            extra.append("web" if c["web"] == tiers else "web on " + " and ".join(c["web"]) + " tier only")
        extra += [f"the command {p[:60]}" for p in c["commands"]]
        return ("A" if c["writes"] else "R") + "".join(" + " + e for e in extra)

    def _loose(self, names):
        """Notes on tiers the guard does not reach."""
        no_guard, no_tools = [], []
        for n in names:
            for t, r in (self.types[n].get("tiers") or {}).items():
                p = r.get("provider")
                if self.text(p):
                    no_tools.append(f"{n}/{t}")
                elif not self.hooked(p):
                    no_guard.append(f"{n}/{t}")
        out = []
        if no_tools:
            out.append("These tiers only write text and run no command at all: " + ", ".join(no_tools) + ".")
        if no_guard:
            out.append("On these tiers the limits are in the brief only, no guard holds them: " + ", ".join(no_guard) + ".")
        return out

    def _unity_here(self):
        """Whether this project gives Unity work to any type: a plain project's sheet names no game engine."""
        return any("unity" in given(n, self.types[n]) for n in self.names)

    def _letters(self):
        run = "the project's own scripts and builds, single tests and programs installed here"
        if self._unity_here():
            run = ("the project's own scripts and builds, single tests outside Unity and programs installed here (such as "
                   "Blender)")
        if not self.cfg.get("shell", True):
            run = "only commands that start with: " + ", ".join(self.cfg.get("allow_commands") or ["(none)"])
        return ("A = changes the item's files (listed pictures too), may look at pictures, runs " + run + ".",
                "R = changes no file, runs read-only commands and writes a report.")

    def who(self):
        """Which types to give Unity runs, which most may not do. "" when no type here runs Unity."""
        can = {n: self.can(n) for n in self.names}
        unity = [n for n in self.names if "unity" in can[n]["has"]]
        out = []
        if unity:
            writes = [n for n in unity if can[n]["writes"]]
            reads = [n for n in unity if not can[n]["writes"]]
            out.append("Any Unity run (a Unity test, a compile, an import, play mode, a picture of the running game) goes to: "
                       + ", ".join(reads or writes)
                       + (f"; when Unity must also save files: {', '.join(writes)}" if reads and writes else "") + ".")
        return " ".join(out)

    def with_names(self):
        """What a planned item's settled_by may say a run needs (aos/canmeet.py): what some type here may do."""
        can = [self.can(n) for n in self.names]
        return ([k for k in LABELS if any(k in c["has"] for c in can)] + ["web"] * any(c["web"] for c in can)
                + ["gpu", "service"])

    def later(self):
        """Whether a check a session may not run in Unity reaches a later session that may (aos/openchecks.py)."""
        return self._unity_here() and bool(self.unity_project())

    def full(self):
        """The sheet for the planner and for consults that write or change items."""
        groups = {}
        for n in self.names:
            groups.setdefault(self._what(n), []).append(n)
        order = sorted(groups, key=lambda w: (w[0], w != w[0]))
        lines = ["## What each task type may do",
                 "Made from the settings that enforce it. What a type's line does not name it may NOT do: give that work "
                 "to a type that may.",
                 "Every type reads the repository and git history. None commits, pushes, downloads, installs programs or "
                 "runs the full test suite (the coordinator does).", *self._letters()]
        if self._unity_here():
            lines.append("A type whose line does not name Unity " + NO_UNITY)
        lines += [f"- {w}: {', '.join(groups[w])}" for w in order]
        lines += [x for x in [self.who(), *self._loose(self.names)] if x]
        lines.append('"with" in settled_by: ' + ", ".join(self.with_names()) + ".")
        if self.later():
            lines.append('For a type that may not run Unity, settled_by also takes {"by": "later", "with": "unity"}: the next '
                         "Unity run checks it, with no item or link named. Only for what reading cannot show.")
        if not self.cfg.get("enabled", True):
            lines.append("The guard is off here, so these limits stand in the briefs only.")
        return "\n".join(lines)

    def own(self, name):
        """The line a session of this type gets about itself."""
        what = self._what(name)
        a, r = self._letters()
        letter = (a if what[0] == "A" else r).split(" = ", 1)[1].rstrip(".")
        no_unity = self._unity_here() and "unity" not in self.can(name)["has"]
        return (f"What a {name} item may do: {letter}" + what[1:].replace(" + ", "; its type also has ", 1).replace(" + ", ", ")
                + "." + (" It " + NO_UNITY if no_unity else "") + " Nothing else, except what this brief grants: name what is missing in your report.")

    def for_review(self, name):
        """What the reviewer of an item of this type gets."""
        return ("## What this item's type may do\n"
                + self.own(name).replace(" Nothing else, except what this brief grants: name what is missing in your report.",
                                         " Do not ask this item for what its type may not do: if a pass-mark condition needs it, "
                                         "say so and name the type that may.")
                + (" " + self.who() if self.who() else ""))
