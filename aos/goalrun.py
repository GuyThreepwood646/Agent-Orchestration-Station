"""Goal runs: a goal too big for one plan (an epic with many stories, a list to work through) is planned in
waves. Every plan says in "next" what is left of its goal; when it says the goal is not done, AOS keeps the
goal as a run and, once the wave's work has settled (merged, reported or cancelled, nothing in flight or
waiting on you), asks the orchestrator for the next wave by itself. The run ends when a plan says nothing is
left (and none of its work is stuck behind a dependency that can never finish; that stops it), or stops at a
limit (waves, spend, waves that merged nothing, plans that kept failing) or when you stop
it; each end is a Needs you entry (and so a Telegram message). Its state is one kv row, "goal_run".

The goal check (goal_runs.goal_check): before a run ends as done, and once a single plan of CHECK_ITEMS or
more has settled, one read-only feature-review item compares the user's goal with what was merged. Not met:
one more wave of a goal run, at most CHECK_WAVES per goal, then a Needs you card. Its state is the kv row
"goal_checks": {the goal's first plan id: record}. A record's state: "wait" (a single plan settling), "check"
(its item is out), "wave" (a single plan's extra wave waits for the run slot), "run" (a run is working on it)
or "card" (waits for you).

A new goal planned in waves takes the running run's place. When it works through the same epic, the stories
the old run had left and the new plan does not name are carried over to it. Any other run with work left is
set aside in the kv row "goal_runs_aside": you carry it on after the new one, or drop it, from Needs you;
with Work without me on it carries on by itself."""
import json
import os
import re
import threading
import time

from .deadlock import DEP_DONE
from .findings import OWNER_SOURCE
from .status import FINAL_ITEM, MERGED, PROGRESSING, WAITS_ON_YOU

KV = "goal_run"
ASIDE_KV = "goal_runs_aside"
RETRY_AFTER = 300          # seconds before a continuation plan that could not start or failed is tried again
MAX_PLAN_FAILURES = 3
STUCK_GRACE = 300          # seconds past deadlock_minutes a done run waits for the watchdog to settle stuck work
GOAL_FILE = "goal-run.md"  # in the .aos folder: the request that started a run, whole
GOAL_PASTE = 1500          # a request without an epic is pasted into later waves up to this many characters

CONTINUE_GOAL = """Continue a goal that is planned in waves. This is wave {wave}.

The whole goal. Stay inside it: plan only work it asks for, nothing beyond it{epic}.
{goal}

{earlier}

What was left before this wave, as you said last time:
{remaining}

This wave, as you said last time:
{next_goal}

Plan this wave. In "next", say what is left of the whole goal after it: done true once nothing is."""


DONE_WAVES = """Earlier waves are done: their items are merged or reported (see what changed). Check in the repository
what they actually delivered before you plan on top of it."""
EARLY_WAVE = """The last wave is still in flight (its items are in the work in flight), but what is left of it cannot
use the free session slots. Plan this wave to run beside it: stories whose files it does not hold, and an
item that needs its work depends on that item's #id. Check in the repository what is already delivered."""
STARVED_SECONDS = 60       # how long free slots must sit idle before the next wave is planned beside the last


CARRIED = """

This run took the place of an earlier run of the same epic. The plan that replaced it did not name these
stories, which the earlier run still had left:
{stories}
Plan them, or keep them in remaining, unless the repository already has them or the user's request leaves them out."""

# What names a story: 6.4 or 6-4 (one id), or a key as PROJ-12.
_STORY_ID = re.compile(r"\b(?:[a-z][a-z0-9]*-\d+(?!\.?\d)|\d+(?:[.-]\d+)+)")
_EPIC_NO = re.compile(r"\b(epic|milestone|phase|sprint)\s*#?(\d+)\b")
_EPIC_KEY = re.compile(r"\b[a-z][a-z0-9]+-\d+\b")


def _words(text):
    return " ".join(re.findall(r"\w+", str(text or "").casefold()))


def _story_ids(text):
    return [i.replace("-", ".") for i in _STORY_ID.findall(str(text or "").casefold())]


def _not_named(stories, texts):
    """The stories none of the texts names: by the story's first id when it has one, else by its words. When in
    doubt a story counts as not named: naming one twice is harmless, losing one is not."""
    ids = {i for t in texts for i in _story_ids(t)}
    said = [f" {_words(t)} " for t in texts]
    out = []
    for s in stories:
        own = _story_ids(s)
        if not (own[0] in ids if own else any(f" {_words(s)} " in t for t in said)):
            out.append(s)
    return out


def _same_epic(a, b):
    """Whether two runs work through the same epic ("Epic 6" and "Epic 6: Combat" are one), or the same goal."""
    def key(run):
        name = str(run.get("epic") or "").casefold()
        m = _EPIC_NO.search(name)
        k = _EPIC_KEY.search(name)
        return f"{m[1]} {m[2]}" if m else k[0] if k else _words(name)
    return bool(key(a) and key(a) == key(b)) or a["goal"] == b["goal"]


def _stuck_wait(why):
    """A queued item's waiting reason that free session slots cannot fix: its own chain, a lane, its type's
    cap or files another item holds. Other reasons (provider or session limits, resources) mean busy slots."""
    return why.startswith("waits for") or " lane is in use" in why or " items run " in why or " is held by #" in why


# Work without me, with nothing left to do: AOS asks the orchestrator for the project's next work.
IDLE_KV = "idle_plan"
IDLE_GOAL = """Nothing is queued, running or waiting to merge, and the user is away ("Work without me" is on).
Find this project's next work and plan it, so work goes on without them.

Open findings come first: plan the defects among them (the plan request lists them) before new stories.
Then read the project's own plan: its sprint or story status files, epics, roadmap or backlog, and your records.
Take the next epic, stories or steps that are not done yet, in the order those documents give, and check in
the repository what is already built before you plan on top of it. Name the epic in "next" and plan it wave
by wave as rule 11 says: this plan is its first wave.

Plan only work the project's documents or the user asked for; never invent features. Items that failed or
wait on the user are listed in the work in flight: plan around them, or plan the fix the record shows is
needed. If nothing is left to do, return no work items and done true, with remaining empty."""


# The next wave AOS writes itself when a plan lists what is left but gives no next step.
NEXT_FROM_REMAINING = ("The next wave of {what}: the first whole stories or steps of what is left, in the order "
                       "given: {left}. Read where each is described before you plan it.")


# Game projects: the checks AOS adds after a wave that merged work, when the wave did not plan them. Each is
# (task type, title, description, pass mark); {listing} is the wave's merged work, {checks} the items triage
# merges.
GATE_TYPES = ("integration-check", "playtest", "triage")
GATE_ITEMS = (
    ("integration-check", "Wave {wave}: is what was built reachable in the game",
     """Check that what this wave merged is in the running game, as the integration-check brief says: for each
item below that adds something a player uses, find and prove its route from the boot scene in PlayMode,
then run the orphan scan and judge what it lists.

This wave merged:
{listing}""",
     "Every listed feature is shown reached in PlayMode or its broken route is named, the orphan scan ran, and "
     "the report ends with the ROUTES and ORPHANS lines."),
    ("playtest", "Wave {wave}: playtest the core loop",
     """Play the game as it is after this wave, as the playtest brief says: the first ten minutes, one whole
core loop and a return session, as two or three personas, judged against the design brief. Give the new
work below the most attention, but judge the game as a whole.

This wave merged:
{listing}""",
     "The report names each journey played and how far it got, ranks the fixes, and ends with the BASIS, LOOP "
     "and FUN lines."),
    ("triage", "Wave {wave}: one fix list from the checks",
     """Merge the reports of {checks} (and any other check reported in this wave) into one ranked fix list for
the next wave, as the triage brief says.""",
     "One de-duplicated list, most-felt first, each fix with its task type and files."),
)
_VERDICT = re.compile(r"^\W*(BASIS|LOOP|FUN|ROUTES|ORPHANS|SCENE|DRIFT)\W*:\s*(.+?)\s*$", re.M | re.I)


def _verdicts(report):
    """The verdict lines a check report ends with: BASIS, LOOP works|broken, FUN 0 to 10, ROUTES a/b, ORPHANS n.
    A playtest that only read code is no playtest: its LOOP and FUN are dropped."""
    out = {}
    for key, val in _VERDICT.findall(report or ""):
        key, val = key.lower(), val.strip().strip("*`").strip()
        if key == "loop":
            b, w = "broken" in val.lower(), "work" in val.lower()
            out[key] = "broken" if b and not w else "works" if w and not b else val[:20]   # both: the template
        elif key == "fun":
            m = re.match(r"(\d+(?:\.\d+)?)\s*(?:(?:/|out of|of)\s*(\d+(?:\.\d+)?))?", re.sub(r"[*`]", "", val), re.I)
            if m and float(m.group(2) or 10) == 10 and float(m.group(1)) <= 10:      # another scale is no score
                out[key] = float(m.group(1))
        elif key == "basis":
            code, played = "code only" in val.lower(), "played" in val.lower()
            out[key] = "code only" if code and not played else val[:20].lower()
        elif key == "scene":             # SCENE: PASS | FAIL <n>; an older free form is a FAIL of unknown count
            m = re.match(r"(pass|fail)\b\s*(\d+)?", val, re.I)
            if m and m.group(1).lower() == "pass":
                out[key] = "pass"
            elif m and m.group(2):
                out[key] = f"fail {int(m.group(2))}"
            else:
                out[key] = "fail, count unknown"
        else:
            out[key] = val[:20]
    if out.get("basis") == "code only":
        out.pop("loop", None)
        out.pop("fun", None)
    return out


# Web projects with goal_runs.web_gates on: one report item per settled wave that walks the goal's user flows
# with browse.py run (a feature-review item, so it gets the dev server and the browse helper). {landing} is what
# the checks run by code after the last landing found (A46); {listing} the wave's merged work.
WALK_TITLE = "Wave {wave}: walk the user flows"
WALK_TEXT = """Walk the web app as a user would, after wave {wave}. Change no file.

The goal:
{goal}

This wave merged:
{listing}

The checks AOS ran by code after the last landing found this (read it first; do not repeat those checks):
{landing}

Name each user flow the goal states: one thing a user does from start to end, such as signing up or placing an
order. If it names none, take the main flow of each item above. Start every flow from /. For each, give the steps as JSON in single quotes (write no file) to
browse.py run against this session's dev server. A flow is reachable when every step ran and
the page showed what the flow needs; it is broken when a step failed (name the step and the error), or when it
needs sign-in or seed data you cannot make here (say so). Report one line per flow, then end with these lines:
FLOWS: <reachable>/<named>
BROKEN: <flow>        (one line for each broken flow; none when every flow is reachable)
FINDING: <flow>, <step>, what is wrong        (one line for each defect)"""
WALK_PASS = ("Every flow the goal names was run with browse.py run, and the report ends with the FLOWS line, one "
             "BROKEN line per broken flow and the FINDING lines.")
WALK_CHECK_TEXT = """

A dev server is set, so run each user flow the goal names once, from /, with browse.py run against this
session's dev server, before you judge it. Then say which basis you judged on, on a line of its own before the
GOAL line: BASIS: run (you ran the flows) or BASIS: code only (you could not run them)."""
WALK_LANDING_CAP = 20      # landing findings the walk item lists
_FLOWS = re.compile(r"^\W*FLOWS\s*:\s*(\d+)\s*/\s*(\d+)", re.M | re.I)
_BROKEN = re.compile(r"^\W*BROKEN\s*:\s*(.+?)\s*$", re.M | re.I)


def _walk_verdict(report):
    """What a walk report ends with: {"flows": [reachable, named], "broken": [names]}, {} when it has no FLOWS line."""
    got = _FLOWS.findall(report or "")
    if not got:
        return {}
    ok, named = int(got[-1][0]), int(got[-1][1])
    broken = [b.strip("*` ") for b in _BROKEN.findall(report) if b.strip("*` ").lower() not in ("none", "-", "n/a")]
    return {"flows": [min(ok, named), named], "broken": broken[:20]}


OWNER_KV = "owner_rate"    # {"closed": "<run started>:<end | the day>"}: the occasion whose card was answered or declined
OWNER_GAP = 2              # the owner's score and the playtest's differ by this much or more: the next playtest is told
OWNER_NOTES = 2000         # characters of the owner's notes kept on the run's row
OWNER_PIECES = 10          # findings one saved score's notes make; a last line says how many were left out
FINDING_CAP = 300          # characters raise_landing keeps of a finding, with its "owner score: " prefix
OWNER_LINE_KV = "owner_playtest_line"      # for the next playtest item, once
BUILD_GATE_SOURCE = "player build"     # source of the findings the end-of-run player test run raises
BUILD_GATE_PIECES = 5                  # findings one failed player run makes
BUILD_GATE_COMPILE = re.compile(r"error CS\d+|Scripts have compiler errors|Build failed|BuildFailedException", re.I)
# A Windows player module that is not installed: the output says the build failed, but it says nothing of the game.
BUILD_GATE_MODULE = re.compile(r"build target[^\n]*(unsupported|not supported|not installed)|module[^\n]*not installed"
                               r"|not installed[^\n]*module|(unsupported|not supported)[^\n]*build target", re.I)
BUILD_GATE_WT = "_player"              # the gate's own worktree under worktree_root, kept so its Library stays warm
CHECKS_KV = "goal_checks"
CHECK_TYPE = "feature-review"
CHECK_ITEMS = 3            # a single plan with fewer planned items is not checked
CHECK_WAVES = 2            # extra waves the check plans for one goal by itself
FUN_BAR = 7                # when the design brief names no number
NO_ANSWER = "the goal check gave no answer"
CHECK_TEXT = """Check what was built against the goal the user asked for. Read only.

The goal:
{goal}

The items made for it:
{items}

For each part of the goal say: delivered, at file:line, or missing and what. Judge the repository as it is now,
not the items' reports. Add nothing the goal does not ask for.

End with exactly one line: GOAL: met | not met"""
NEXT_FROM_CHECK = ("Close what the goal check found missing, nothing else. Its report ({path}) says:\n{missing}")
# A visual check that reports it could not look at the page: its "does not meet" is about the missing look, not a fault.
_UNSEEN_PAGE = re.compile(r"not checked in a browser|page was not checked|no browsers? folder|saw no page|"
                          r"(?:did not|could not|cannot|unable to) (?:see|open|load|reach|start)(?: \w+){0,3} (?:the )?page|"
                          r"nothing was seen", re.I)
UNSEEN_NOTE = ("The latest visual check of this work could not see the page, so no one has seen it working; the goal "
               "check's \"met\" rests on the code alone. Fix what blocked the check (a browser, the dev server), run "
               "the visual check again, then accept or ask for another wave.")
_GOAL_LINE = re.compile(r"^\W*GOAL\s*:\s*\**\s*(not met|met)\W*$", re.M | re.I)
_FUN_BAR = re.compile(r"\bfun[ -]?bar\b[^\d\n]{0,30}(\d+(?:\.\d+)?)(?![\d.]|\s*(?:min|sec|s\b|h))", re.I)


def fun_bar(brief):
    """The FUN a playtest must reach, as the design brief states it ("fun bar: 8/10"), else FUN_BAR."""
    m = _FUN_BAR.search(brief or "")
    return float(m.group(1)) if m and float(m.group(1)) <= 10 else float(FUN_BAR)


def owner_pieces(notes, room):
    """The owner's notes as pieces of at most `room` characters: one per line or bullet; a longer one is cut at
    sentence ends (at a space when one sentence is longer), so nothing is dropped inside a piece."""
    out = []
    for line in str(notes or "").splitlines():
        line = " ".join(re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s+", "", line).split())
        if not line:
            continue
        cur = ""
        for sent in re.split(r"(?<=[.!?])\s+", line):
            while len(sent) > room:                       # one sentence too long: cut at a space
                cut = sent.rfind(" ", 0, room + 1)
                cut = cut if cut > 0 else room
                if cur:
                    out.append(cur)
                    cur = ""
                out.append(sent[:cut].strip())
                sent = sent[cut:].strip()
            if cur and len(cur) + 1 + len(sent) > room:
                out.append(cur)
                cur = ""
            cur = f"{cur} {sent}".strip()
        if cur:
            out.append(cur)
    return out


def fun_bar_lines(brief):
    """The lines of the design brief that state the fun bar, at most three, for the owner's sliders: a line that
    names it ("fun bar: 8/10"), or the lines under a heading or a line that ends in a colon. [] without one."""
    lines = (brief or "").splitlines()
    clean = lambda t: re.sub(r"^[#>\-*\s\d.)]+", "", t.strip()).strip(" *`")[:120]
    for i, ln in enumerate(lines):
        if not re.search(r"\bfun[ -]?bar\b", ln, re.I):
            continue
        if ln.strip().startswith("#") or ln.rstrip().endswith(":"):
            out = []
            for nx in lines[i + 1:]:
                if not nx.strip() or nx.strip().startswith("#"):
                    break
                if clean(nx):
                    out.append(clean(nx))
                if len(out) == 3:
                    break
            if out:
                return out
        return [clean(ln)] if clean(ln) else []
    return []


# Said wherever a wave's verdicts are, when its playtest ran nothing.
CODE_ONLY = "the playtest only read code, so its LOOP and FUN do not count"


def _plan_marks(run):
    plans = [p for p in (run.get("plans") or []) if p]
    return plans, ",".join("?" * len(plans))


def run_totals(stores, run, check_items=(), now=None):
    """What a goal run's own work cost, summed over the stores of its workspace members: the one sum behind
    both the spend limit and the ledger. A session is the run's when
      - its work item belongs to one of the run's plan ids (work_items.plan_id). Retries, split parts and
        later attempts keep their item's plan id, so they count; so does the goal check's item (check_items,
        which has no plan id, and its retries);
      - or it is a consult about such an item (sessions.about_item), whatever plan id the consult carries;
      - or it is an orchestrator session of a chapter open during the run, started between the run's start and
        end, that is about no item (the run's own plans and chat) - the only part counted by time.
    A run that is a goal check's extra wave reuses its plans' ids: only sessions that started after it count,
    so the earlier run's work is not counted twice. Unpriced sessions (cost_usd NULL) are left out of
    cost_usd and counted in unpriced. cost_est is the sessions' list-price estimates (None when none has one)."""
    start = float(run.get("started") or 0)
    end = float(run.get("ended") or now or time.time())
    plans, marks = _plan_marks(run)
    out = {"sessions": 0, "tokens": 0, "cost_usd": 0.0, "unpriced": 0, "cost_est": None}
    low = start if run.get("single") else 0
    for st in stores:
        ids = {int(i) for i in check_items}
        for _ in range(4):              # the check item's retries, each a child of the attempt before
            more = {r["id"] for r in st.query(f"SELECT id FROM work_items WHERE parent_id IN "
                                              f"({','.join('?' * len(ids))})", tuple(ids))} - ids if ids else set()
            if not more:
                break
            ids |= more
        conds, args = [], []
        if plans:
            conds.append(f"plan_id IN ({marks})")
            args += plans
        if ids:
            conds.append(f"id IN ({','.join('?' * len(ids))})")
            args += sorted(ids)
        mine = f"(SELECT id FROM work_items WHERE {' OR '.join(conds)})" if conds else "(SELECT -1)"
        r = st.query(
            "SELECT COUNT(*) n, COALESCE(SUM(cost_usd), 0) c, COALESCE(SUM(cost_usd IS NULL), 0) u, SUM(cost_est) e, "
            "COALESCE(SUM(COALESCE(tok_in,0)+COALESCE(tok_cache_read,0)+COALESCE(tok_cache_write,0)"
            "+COALESCE(tok_out,0)), 0) t FROM sessions WHERE "
            f"((work_item_id IN {mine} OR about_item IN {mine}) AND started >= ?) "
            "OR (role='orchestrator' AND work_item_id IS NULL AND about_item IS NULL AND chapter_id IN "
            "(SELECT id FROM chapters WHERE started <= ? AND (ended IS NULL OR ended >= ?)) "
            "AND started >= ? AND started <= ?)",
            (*args, *args, low, end, start, start, end))[0]
        out["sessions"] += r["n"]
        out["tokens"] += r["t"] or 0
        out["cost_usd"] += float(r["c"] or 0)
        out["unpriced"] += r["u"] or 0
        if r["e"] is not None:
            out["cost_est"] = (out["cost_est"] or 0.0) + float(r["e"])
    return out


class GoalRunMixin:
    _check_lock = threading.RLock()     # the records are written by the scheduler, a plan and your answer

    def goal_run(self):
        return json.loads(self.store.kv_get(KV) or "null")

    def _save_run(self, run):
        run["ts"] = time.time()
        self.store.kv_set(KV, json.dumps(run))
        self._ledger(run)

    def _check_item_ids(self, run):
        """The goal check's item (and its report) for this run, which carry no plan id."""
        try:
            recs = json.loads(self.store.kv_get(CHECKS_KV) or "{}")
        except ValueError:
            return []
        return [i for r in recs.values() if r.get("run") == run.get("started") for i in (r.get("item"), r.get("report"))
                if i]

    def _ledger(self, run):
        """Write the run's goal_runs row. Only when something the row shows changed, or a minute has passed;
        never raises: a ledger failure must not stop a run."""
        try:
            key = (run.get("state"), run.get("wave"), tuple(run.get("plans") or ()), run.get("ended"),
                   run.get("checked"), len(run.get("gates") or ()))
            seen = self.__dict__.setdefault("_ledger_seen", {})
            last = seen.get(run.get("started"))
            if last and last[0] == key and time.time() - last[1] < 60:
                return
            seen[run.get("started")] = (key, time.time())
            self.store.goal_run_save(self._ledger_row(run))
        except Exception as ex:
            try:
                if run.get("started") not in self.__dict__.setdefault("_ledger_failed", set()):
                    self._ledger_failed.add(run.get("started"))
                    self.log("orchestrator", f"goal run ledger: the row could not be written ({ex!r})")
            except Exception:
                pass

    def _ledger_row(self, run):
        now = time.time()
        end = float(run.get("ended") or now)
        stores = [e.store for _, e in self.workspace_members()]
        tot = run_totals(stores, run, self._check_item_ids(run), now)
        plans, marks = _plan_marks(run)
        items = {"planned": 0, "merged": 0, "cancelled": 0, "back": 0}
        waits = []
        for st in stores:
            if not plans:
                break
            for r in st.query(f"SELECT status, parent_id FROM work_items WHERE plan_id IN ({marks})", tuple(plans)):
                if not r["parent_id"]:
                    items["planned"] += 1
                items["merged"] += r["status"] in MERGED
                items["cancelled"] += r["status"] == "cancelled"
                items["back"] += r["status"] == "sent_back"
            rows = st.query(f"SELECT item_id, ts, status FROM item_status WHERE item_id IN (SELECT id FROM work_items "
                            f"WHERE plan_id IN ({marks})) ORDER BY item_id, ts", tuple(plans))
            for i, r in enumerate(rows):
                nxt = rows[i + 1] if i + 1 < len(rows) and rows[i + 1]["item_id"] == r["item_id"] else None
                if r["status"] in WAITS_ON_YOU:
                    waits.append((max(r["ts"], run["started"]), min(nxt["ts"] if nxt else end, end)))
        owner, edge = 0.0, 0.0                  # the union of the waiting spans, so two items waiting count once
        for a, b in sorted(w for w in waits if w[1] > w[0]):
            a = max(a, edge)
            if b > a:
                owner, edge = owner + b - a, b
        gate = (run.get("gates") or [{}])[-1]
        why = run.get("why") or ""
        verdict = "not met" if run.get("state") == "unmet" else "met" if "goal is met" in why else \
            "no answer" if run.get("checked") else ""
        findings = None
        if run.get("ended"):
            try:
                findings = len(self.open_findings())
            except Exception:
                pass
        return {"started": run["started"], "ended": run.get("ended"), "goal": run.get("goal") or "",
                "epic": run.get("epic") or "", "state": run.get("state") or "", "why": why,
                "waves": run.get("wave") or 0, "plan_ids": json.dumps(plans), "items_planned": items["planned"],
                "items_merged": items["merged"], "items_cancelled": items["cancelled"], "came_back": items["back"],
                "sessions": tot["sessions"], "tokens": tot["tokens"], "cost_usd": round(tot["cost_usd"], 5),
                "cost_est": None if tot["cost_est"] is None else round(tot["cost_est"], 5),
                "unpriced": tot["unpriced"], "hours_elapsed": (end - float(run["started"])) / 3600,
                "hours_owner": owner / 3600, "goal_check": verdict, "last_loop": str(gate.get("loop") or ""),
                "last_fun": gate.get("fun") if isinstance(gate.get("fun"), float) else None,
                "open_findings": findings, "est": 0, "updated": now}

    def goal_runs_cfg(self):
        g = dict(self.cfg.data.get("goal_runs") or {})
        g.setdefault("enabled", True)
        g.setdefault("max_waves", 30)
        g.setdefault("max_stalled_waves", 2)
        g.setdefault("max_spend_usd", 0)
        g.setdefault("idle_plan_minutes", 5)     # 0: never plan by itself when the queue is empty
        g.setdefault("idle_plan_limit", 2)       # idle plans in a row that queue nothing before AOS stops asking
        g.setdefault("game_gates", True)         # game projects: check the game after each wave (_wave_gate)
        g.setdefault("fun_drop_stop", 2)         # stop the run when the playtest's fun score falls this much; 0: never
        g.setdefault("goal_check", True)         # compare the goal with what was merged before it counts as done
        g.setdefault("web_gates", False)         # the landing checks' findings go to the next wave's plan (aos/screens.py)
        g["build_gate"] = "end" if g.get("build_gate") == "end" else "off"     # anything else reads as off
        return g

    # ------------------------------------------------------------------ nothing to do
    def _not_stuck(self):
        """SQL to add to a count of work items: leaves out queued items that can never start (see deadlock.py).
        They do not move on by themselves, so they are not progress and do not hold up planning."""
        ids = sorted(self.stuck_items())
        return f" AND id NOT IN ({','.join(str(i) for i in ids)})" if ids else ""

    def _idle(self):
        return json.loads(self.store.kv_get(IDLE_KV) or "null") or {"since": 0, "tries": 0, "pending": "",
                                                                    "stopped": 0}

    def idle_tick(self):
        """From the scheduler loop. With Work without me on and no goal run going, once nothing has moved for
        idle_plan_minutes, ask the orchestrator for the project's next work. After idle_plan_limit such plans
        in a row queue nothing, stop asking and tell the user, until a plan queues work again."""
        g = self.goal_runs_cfg()
        mins = float(g.get("idle_plan_minutes") or 0)
        if self.orch_home() is not self:
            return                      # a workspace's next work is found by its host
        if self.wizard_owns_next():
            return                      # a New project: the wizard picks what comes next
        if not self.away or mins <= 0 or not g["enabled"] or not self.cfg.trusted:
            return
        st = self._idle()
        run = self.goal_run()
        busy = (self.paused or self._draining or self.planning or self.batch_lock.locked() or self.readback_pending()
                or self.store.kv_get("plan_after_readback") or self.orchestrator_questions()
                or (run and run.get("state") in ("running", "planning"))
                or any(e.store.query(f"SELECT COUNT(*) n FROM work_items WHERE archived=0 AND status IN "
                                     f"{PROGRESSING}" + e._not_stuck())[0]["n"] for _, e in self.workspace_members()))
        if busy or st.get("stopped"):
            if busy and st.get("since"):
                st["since"] = 0
                self.store.kv_set(IDLE_KV, json.dumps(st))
            return
        now = time.time()
        if not st.get("since"):
            st["since"] = now
            self.store.kv_set(IDLE_KV, json.dumps(st))
            return
        if now - st["since"] < mins * 60:
            return
        if int(st.get("tries", 0)) >= int(g.get("idle_plan_limit") or 2):
            st["stopped"] = now
            self.store.kv_set(IDLE_KV, json.dumps(st))
            self.log("orchestrator", f"the queue is empty and {st['tries']} plan(s) in a row found nothing to do; "
                                     "AOS stops asking until new work is planned")
            return
        st["tries"], st["since"], st["pending"] = int(st.get("tries", 0)) + 1, 0, IDLE_GOAL
        self.store.kv_set(IDLE_KV, json.dumps(st))
        try:
            self.plan(IDLE_GOAL)
        except ValueError as e:
            self.log("orchestrator", f"the queue is empty, but the plan for the next work could not start: {e}")
            return
        self.log("orchestrator", f"the queue has been empty for {mins:g} minute(s): asking the orchestrator for the "
                                 "project's next work")

    def _idle_after_plan(self, goal, made):
        """A plan that queued work resets the idle count; an idle plan that queued nothing counts against it."""
        st = self._idle()
        if made:
            if st.get("tries") or st.get("stopped"):
                self.store.kv_set(IDLE_KV, json.dumps({"since": 0, "tries": 0, "pending": "", "stopped": 0}))
        elif goal == st.get("pending"):
            self.log("orchestrator", "the plan for the next work queued nothing"
                     + ("; AOS asks again later" if st.get("tries", 0) < int(self.goal_runs_cfg()["idle_plan_limit"])
                        else ""))

    # ------------------------------------------------------------------ after each plan
    def goal_run_after_plan(self, goal, data, made, floor, followup=None, floors=None, plan_id=""):
        """Called by _plan with the parsed reply, the items made and the newest item id before the plan.
        Starts a run when a plan says its goal is not done, moves a running one on, or ends it."""
        self._idle_after_plan(goal, made)
        self.wizard_planned(goal, plan_id, made, followup)
        nxt = self._settled_next(self.wizard_next(goal, data.get("next") if isinstance(data.get("next"), dict) else None,
                                                  followup))
        if nxt and nxt.get("overruled"):
            self.log("orchestrator", "the plan said its goal is done but listed what is left of it "
                                     f"({', '.join(nxt['remaining'][:4])}); AOS goes on with what is left")
        run = self.goal_run()
        live = run and run.get("state") in ("running", "planning")
        cont = live and run.get("state") == "planning" and run.get("pending") == goal
        if followup and live and not cont and (followup.get("goal") or goal) in (run.get("goal"), run.get("wave_goal")):
            cont = True             # the answers to a wave's questions: the same wave, planned in two goes
        if cont:
            if plan_id and plan_id not in run.setdefault("plans", []):
                run["plans"].append(plan_id)
            if run.get("state") == "planning":
                run["wave"] = int(run.get("wave", 1)) + 1
                run["floor"] = floor
                run["floors"] = floors or {}
                run["wave_goal"] = goal
                run.pop("carried", None)            # this plan was told of them (_carry_note)
                run["gate_noted"] = (run.get("gates") or [{}])[-1].get("wave") or 0   # _gate_note told it
                run["walk_noted"] = (run.get("walks") or [{}])[-1].get("wave") or 0   # _walk_note told it
            run["state"], run["pending"], run["failures"] = "running", "", 0
            if nxt is None:
                run["done"] = True
                run["why"] = "the plan did not say what is left, so this wave is the last"
                self.log("orchestrator", f"goal run: wave {run['wave']} planned, but the plan did not say what "
                                         "is left; the run ends once this wave is merged")
            else:
                self._take_next(run, nxt)
                self.log("orchestrator", f"goal run: wave {run['wave']} planned with {len(made)} item(s); "
                         + ("this is the last wave" if run["done"] else f"left after it: {self._left(run)}"))
            self._save_run(run)
            return
        if not nxt or nxt.get("done") is not False or not str(nxt.get("next_goal") or "").strip():
            self._watch_plan(goal, followup, plan_id, made)
            return                  # the goal fits in this plan; a run in progress (if any) goes on after it
        old = run if live else None
        run = {"goal": goal, "epic": str(nxt.get("epic") or "").strip()[:120], "wave": 1, "floor": floor,
               "floors": floors or {},
               "state": "running", "pending": "", "started": time.time(), "stalls": 0, "failures": 0,
               "retry_at": 0, "why": "", "done": False, "goal_file": os.path.join(self.cfg.dir, GOAL_FILE),
               "plans": [plan_id] if plan_id else []}
        self._take_next(run, nxt)
        named = self._plan_jira or {}
        if named.get("tickets"):              # a goal that named tickets: later waves fetch them again
            run["tickets"] = named["tickets"]
            if not run["epic"] and named.get("epic"):
                run["epic"] = named["epic"]
        self._take_over(run, old, data)
        self._save_run(run)
        self._write_goal_file(run)
        self.log("orchestrator", f"goal run started: wave 1 planned with {len(made)} item(s); left after it: "
                                 f"{self._left(run)}. AOS plans the next wave once this one is merged")
        self._follow_epic(run["epic"])

    # ------------------------------------------------------------------ a run another goal took the place of
    def _aside(self):
        return json.loads(self.store.kv_get(ASIDE_KV) or "[]")

    def _save_aside(self, runs):
        self.store.kv_set(ASIDE_KV, json.dumps(runs))

    def _take_over(self, run, old, data):
        """A new run starts while old (or None) was going. What earlier runs of the same epic had left and this
        plan does not name goes on the new run; an old run of another goal is set aside for you to decide."""
        with self._check_lock:
            aside = self._aside()
            same = [r for r in aside if _same_epic(r, run)]
            aside = [r for r in aside if r not in same]
            if old:
                old["pending"], old["ended"] = "", time.time()
                old["why"] = "a new goal took its place: " + (run["epic"] or " ".join(run["goal"].split())[:80])
                old["state"] = "stopped"
                self._ledger(old)
                name = old.get("epic") or " ".join(old["goal"].split())[:80]
                if _same_epic(old, run):
                    same.append(old)
                    self.log("orchestrator", f"goal run for {name} replaced by a new plan for the same goal")
                elif old.get("done"):
                    self.log("orchestrator", f"goal run for {name} replaced by a new goal; its last wave was planned")
                else:
                    aside.append(old)
                    self.log("orchestrator", f"goal run for {name} set aside for a new goal; left: {self._left(old)}")
            self._save_aside(aside)
        left = list(dict.fromkeys(s for r in same if not r.get("done")
                                  for s in (r.get("remaining") or [str(r.get("next_goal") or "")[:200]]) if s))
        titles = [w.get("title") for w in data.get("work_items") or [] if isinstance(w, dict)]
        lost = _not_named(left, titles + run["remaining"] + [run["next_goal"]])
        if lost:
            run["carried"] = lost[:60]
            run["remaining"] = run["remaining"] + run["carried"]
            self.log("orchestrator", f"goal run: {len(lost)} story(s) of the replaced run that the new plan does not "
                                     f"name stay in what is left: {', '.join(lost[:8])}")

    @staticmethod
    def _carry_note(run):
        return CARRIED.format(stories="\n".join(f"- {s}" for s in run["carried"])) if run.get("carried") else ""

    def _aside_tick(self):
        """Carry on a run that was set aside, once no other run holds the place: one you said to carry on, or
        with Work without me on the oldest."""
        if not self._aside() or not self.cfg.trusted or self.orch_home() is not self or self.paused \
                or self._draining or self.planning:
            return
        with self._check_lock:
            now, aside = self.goal_run(), self._aside()
            if now and now.get("state") not in ("done", "unmet"):
                return
            run = next((r for r in aside if r.get("wanted")), aside[0] if aside and self.away else None)
            if not run:
                return
            self._save_aside([r for r in aside if r is not run])
            run.pop("wanted", None)
            run["goal_file"] = os.path.join(self.cfg.dir, GOAL_FILE)    # the run in between wrote its own there
            self._carry_on(run)
        self._write_goal_file(run)
        self._follow_epic(run.get("epic"))

    def _aside_answer(self, action, key):
        with self._check_lock:
            aside = self._aside()
            run = next((r for r in aside if str(r["ended"]) == str(key)), None)
            if not run:
                raise ValueError("that goal no longer waits for you")
            name = run.get("epic") or " ".join(run["goal"].split())[:80]
            if action == "drop_aside":
                aside.remove(run)
                self.log("orchestrator", f"you dropped the goal run set aside: {name}")
            else:
                run["wanted"] = True
                self.log("orchestrator", f"the goal run set aside carries on once no other run is going: {name}")
            self._save_aside(aside)

    def goal_run_continues(self, goal):
        """True when goal is the run's own continuation plan, under way now."""
        run = self.goal_run()
        return bool(run and run.get("state") == "planning" and run.get("pending") == goal)

    @staticmethod
    def _settled_next(nxt):
        """The plan's "next", made consistent. Work it lists as left outweighs a "done": a plan given one
        part of an epic tends to say done for that part while listing the rest of the epic. A goal not done
        without a next step gets one written from what is left."""
        if nxt is None:
            return None
        rem = [str(r).strip()[:200] for r in (nxt.get("remaining") or []) if str(r).strip()][:60]
        out = dict(nxt, remaining=rem, overruled=False)
        if rem and nxt.get("done") is not False:
            out["done"], out["overruled"] = False, True
        if out.get("done") is False and rem and not str(out.get("next_goal") or "").strip():
            what = str(out.get("epic") or "").strip() or "the goal"
            out["next_goal"] = NEXT_FROM_REMAINING.format(what=what, left="; ".join(rem[:12]))
        return out

    def _write_goal_file(self, run):
        """The run's starting request, whole, with its epic and the date. Later waves read it by path."""
        head = f"# Goal run started {time.strftime('%Y-%m-%d')}\n\nEpic: {run['epic'] or '(none named)'}\n\n"
        if run.get("tickets"):
            head += "Tickets: " + ", ".join(f"{t['key']} ({t['url']})" for t in run["tickets"]) + "\n\n"
        try:
            with open(run["goal_file"], "w", encoding="utf-8") as f:
                f.write(head + run["goal"] + "\n")
        except OSError as e:
            # Without the file, later waves paste the request instead of naming it.
            run.pop("goal_file", None)
            self._save_run(run)
            self.log("orchestrator", f"goal run: could not write {GOAL_FILE} ({e}); later waves paste the request")

    @staticmethod
    def _whole_goal(run):
        """What the run works through. With an epic: the epic, and the file that holds the starting request,
        read only when a wave needs it. Without one: the request, cut when it is long, with the file's path.
        A run started before the file existed pastes the request, as before."""
        path = run.get("goal_file")
        if not path:
            if run.get("epic"):
                return (f"All of {run['epic']}, until nothing in it is left. The request that started this run "
                        f"was:\n{run['goal']}")
            return run["goal"]
        if run.get("epic"):
            return (f"All of {run['epic']}, until nothing in it is left. The request that started this run is in "
                    f"{path}; read it only if this wave needs it.")
        if len(run["goal"]) <= GOAL_PASTE:
            return run["goal"]
        return f"{run['goal'][:GOAL_PASTE]}...\n\nThe request is longer; the whole of it is in {path}."

    @staticmethod
    def _take_next(run, nxt):
        run["done"] = nxt.get("done") is not False
        run["remaining"] = [str(r).strip()[:200] for r in (nxt.get("remaining") or []) if str(r).strip()][:60]
        run["next_goal"] = str(nxt.get("next_goal") or "").strip()[:4000]
        if not run["done"] and not run["next_goal"]:
            run["done"] = True
            run["why"] = "the plan said the goal is not done but gave no next step"
        if nxt.get("epic") and not run.get("epic") and not run.get("single"):
            run["epic"] = str(nxt["epic"]).strip()[:120]

    @staticmethod
    def _left(run):
        rem = run.get("remaining") or []
        return (", ".join(rem[:8]) + (f" and {len(rem) - 8} more" if len(rem) > 8 else "")) if rem else \
            (run.get("next_goal") or "")[:160]

    def _follow_epic(self, epic):
        """In "epics" mode, a run for another epic than the one named moves the chapter on to it."""
        if not epic or self.chapter_mode() != "epics":
            return
        if self.chapter_cfg()["epic"].strip().casefold() != epic.casefold():
            self.log("orchestrator", f"goal run: the plan is for {epic}, not {self.chapter_cfg()['epic'] or 'the epic named'}; "
                                     "a fresh orchestrator takes over for it")
            self.next_epic(epic)

    # ------------------------------------------------------------------ the members a run covers
    def _wave_members(self, run, held):
        """[(role, engine, floor, low)]: each member's newest item id before the wave, and before the wave
        still running beside it. This repository alone outside a workspace."""
        out = []
        for role, eng in self.workspace_members():
            if eng is self:
                floor = int(run.get("floor") or 0)
                prev = run.get("prev_floor")
            else:
                floors = run.setdefault("floors", {})
                if role not in floors:          # it joined after the wave was planned
                    floors[role] = eng.store.query("SELECT MAX(id) n FROM work_items")[0]["n"] or 0
                floor = int(floors[role])
                prev = (run.get("prev_floors") or {}).get(role)
            out.append((role, eng, floor, min(int(prev or floor), floor)))
        return out

    def _hand_run_to_host(self, host):
        """A run started before this repository joined a workspace moves to the host, which plans for it. It
        waits while the host runs a goal of its own."""
        run = self.goal_run()
        if not run or run.get("state") != "running" or (host.goal_run() or {}).get("state") in ("running", "planning"):
            return
        floors = dict(run.get("floors") or {}, **{self.workspace_role(): int(run.get("floor") or 0)})
        run["floor"] = floors.pop(host.workspace_role(), None)
        if run["floor"] is None:
            run["floor"] = host.store.query("SELECT MAX(id) n FROM work_items")[0]["n"] or 0
        run["floors"], run["prev_floor"], run["prev_floors"] = floors, None, {}
        host._save_run(run)
        self.store.kv_set(KV, "")
        host.log("orchestrator", f"goal run taken over from the {self.workspace_role()} member")

    # ------------------------------------------------------------------ the scheduler's check
    def goal_run_tick(self):
        """From the scheduler loop: once the current wave has settled, plan the next one (or end the run)."""
        self._aside_tick()
        run = self.goal_run()
        if not run or run.get("state") not in ("running", "planning") or not self.cfg.trusted:
            return
        if self.orch_home() is not self and run.get("state") == "running":
            return self._hand_run_to_host(self.orch_home())
        if self.paused or self._draining or self.planning or self.readback_pending() \
                or self.store.kv_get("plan_after_readback") or self._waiting_plan() or self.orchestrator_questions():
            return                                  # a plan put off for a held provider has not failed
        if run["state"] == "planning":
            # The continuation plan ended without reaching goal_run_after_plan: it failed or was stopped.
            run["failures"] = int(run.get("failures", 0)) + 1
            run["state"], run["pending"], run["retry_at"] = "running", "", time.time() + RETRY_AFTER
            if run["failures"] >= MAX_PLAN_FAILURES:
                return self._end_run(run, "stopped", f"the plan for wave {run['wave'] + 1} failed {run['failures']} times")
            self.log("orchestrator", f"goal run: the plan for wave {run['wave'] + 1} did not finish; "
                                     f"trying again in {RETRY_AFTER // 60} minutes")
            self._save_run(run)
            return
        if time.time() < float(run.get("retry_at") or 0):
            return
        if self.batch_lock.locked():
            return
        floor = int(run.get("floor") or 0)
        from .engine import IN_FLIGHT
        # While you are away, an item the orchestrator could not settle (failed, or a question left for you)
        # waits for you without holding up the rest of the goal.
        held = PROGRESSING if self.away else IN_FLIGHT
        # A wave planned early runs beside the one before it: both count until they are settled.
        members = self._wave_members(run, held)
        low = next((lo for _, e, _, lo in members if e is self), floor)
        busy = sum(e.store.query(f"SELECT COUNT(*) n FROM work_items WHERE id > ? AND archived=0 AND status IN {held}"
                                 + e._not_stuck(), (lo,))[0]["n"] for _, e, _, lo in members)
        game = next(((e, lo) for _, e, _, lo in members if "game-unity" in e.packs_active()), None)
        gate_out = self._settle_gate(run, game[0]) if game else 0
        web = None if game else next(((e, lo) for _, e, _, lo in members if "web" in e.packs_active()), None)
        if web and self.goal_runs_cfg().get("web_gates"):
            gate_out = max(gate_out, self._settle_walk(run, web[0]))
        if run.get("stopped_by_gate"):
            return self._end_run(run, "stopped", run.pop("stopped_by_gate"))
        early = False
        if busy:
            # The wave is still going. If what is left of it cannot use the free session slots (it waits
            # on its own chain, a lane or held files), plan the next wave now instead of letting them idle.
            # Not while the game checks of this wave are out: the next plan is made from their verdicts.
            if run.get("done") or gate_out or not self._wave_starved(run, members, held):
                return
            early = True
        else:
            run.pop("starved_since", None)
            got = sum(e.store.query("SELECT COUNT(*) n FROM work_items WHERE id > ? AND status IN "
                                    "('merged','reported')", (f,))[0]["n"] for _, e, f, _ in members)
            if run.get("counted_wave") != run["wave"]:
                run["counted_wave"] = run["wave"]
                run["stalls"] = 0 if got else int(run.get("stalls", 0)) + 1
        if not early and game and self._wave_gate(run, game[1], game[0]):
            return
        if not early and web and self._wave_walk(run, web[1], web[0]):
            return
        if run.get("stopped_by_gate"):
            return self._end_run(run, "stopped", run.pop("stopped_by_gate"))
        if run.get("done"):
            # The last wave is settled, but work of the run that can never start is not done: give the
            # deadlock watchdog its turn (it asks the orchestrator to retry or drop the dependency), and stop
            # the run, naming that work, if it is still stuck once the watchdog has had its say.
            found = [e._run_stuck(lo) for _, e, _, lo in members]
            if None in found:
                return
            stuck = [line for lines in found for line in lines]
            if stuck:
                return self._end_run(run, "stopped", "the orchestrator said the goal was done, but "
                                     + "; ".join(stuck[:3]) + ("; and more" if len(stuck) > 3 else ""))
            if self._hold_for_check(run):
                return
            return self._end_run(run, "done", run.get("why") or "")
        g = self.goal_runs_cfg()
        if not g["enabled"] and not run.pop("manual", None):      # manual: you asked for this wave
            return
        if run["stalls"] >= int(g["max_stalled_waves"]):
            return self._end_run(run, "stopped", f"{run['stalls']} wave(s) in a row merged nothing")
        if run["wave"] >= int(g["max_waves"]):
            return self._end_run(run, "stopped", f"it reached the limit of {g['max_waves']} waves")
        spent, limit = self.goal_run_spend(run), self.goal_run_limit(run)
        if limit > 0 and spent >= limit:
            return self._end_run(run, "stopped", f"it spent ${spent:.2f}, at or over the limit of ${limit:.2f}")
        text = CONTINUE_GOAL.format(wave=run["wave"] + 1, goal=self._whole_goal(run),
                                    epic=f" (the epic {run['epic']})" if run.get("epic") else "",
                                    earlier=(EARLY_WAVE if early else DONE_WAVES) + self._gate_note(run) + self._walk_note(run)
                                    + self._carry_note(run),
                                    remaining="\n".join(f"- {r}" for r in run.get("remaining") or []) or "(not listed)",
                                    next_goal=run.get("next_goal") or "(not given)")
        run["state"], run["pending"], run["prev_floor"] = "planning", text, floor
        run["prev_floors"] = {r: f for r, e, f, _ in members if e is not self}
        run.pop("starved_since", None)
        if early:
            self.log("orchestrator", f"goal run: wave {run['wave']} cannot fill the free session slots; planning "
                                     f"wave {run['wave'] + 1} now, beside it")
        self._save_run(run)
        try:
            self.plan(text)
        except ValueError as e:
            run = self.goal_run() or run
            run["state"], run["pending"], run["retry_at"] = "running", "", time.time() + RETRY_AFTER
            run["failures"] = int(run.get("failures", 0)) + 1
            if run["failures"] >= MAX_PLAN_FAILURES:
                return self._end_run(run, "stopped", f"the plan for wave {run['wave'] + 1} could not start: {e}")
            self.log("orchestrator", f"goal run: the plan for wave {run['wave'] + 1} could not start ({e}); "
                                     f"trying again in {RETRY_AFTER // 60} minutes")
            self._save_run(run)
            return
        self.log("orchestrator", f"goal run: wave {run['wave']} is "
                                 + ("still in flight" if early else "merged")
                                 + f"; planning wave {run['wave'] + 1}: {(run.get('next_goal') or '')[:120]}")

    # ------------------------------------------------------------------ game wave gates
    def _wave_gate(self, run, low, at=None):
        """In a game project, a settled wave that merged work is not done until the game has been checked:
        AOS adds an integration-check, a playtest and a triage item (those the wave did not plan itself) and
        the wave waits for them. True when it added some. The gate is kept on the run (gate_for_wave) and
        judged once its items have settled, whatever wave the run is on by then (_settle_gate): their verdicts
        are kept on the run, and a core loop broken two waves running, or fun dropping by fun_drop_stop or
        more, stops the run for you (stopped_by_gate)."""
        at = at or self
        g = self.goal_runs_cfg()
        if not g.get("game_gates", True) or "game-unity" not in at.packs_active():
            return False
        if run.get("gated_wave") == run["wave"]:
            self._settle_gate(run, at)
            return False
        types = at.plan_types()
        if not all(types.get(t, {}).get("in") for t in GATE_TYPES):
            return False
        low = max(low, int(run.get("gate_top") or 0))     # the last gate's wave and checks are judged already
        reports = {k for k, v in at.cfg["task_types"].items() if v.get("produces") == "report"}
        built = [r for r in at.store.query("SELECT id, title, task_type FROM work_items WHERE id > ? AND "
                                             "status='merged' ORDER BY id", (low,)) if r["task_type"] not in reports]
        run["gated_wave"] = run["wave"]
        if not built:
            self._save_run(run)
            return False
        have = {r["task_type"]: r["id"] for r in at.store.query(
            "SELECT id, task_type FROM work_items WHERE id > ? AND status NOT IN ('cancelled','failed') "
            "AND task_type IN ('integration-check','playtest','triage')", (low,))}
        run["gate_for_wave"], run["gate_low"] = run["wave"], low
        listing = "\n".join(f"- #{r['id']} {r['title']} ({r['task_type']})" for r in built[:60])
        status = "queued" if at.cfg["auto_approve_plans"] else "proposed"
        made = []
        for t, title, desc, mark in GATE_ITEMS:
            if t in have:
                continue
            deps = [have[x] for x in ("integration-check", "playtest") if x in have] if t == "triage" else []
            line = self.store.kv_get(OWNER_LINE_KV) if t == "playtest" else ""
            if line:
                self.store.kv_set(OWNER_LINE_KV, "")          # said once
            iid = at.create_item(title.format(wave=run["wave"]), desc.format(listing=listing,
                                   checks=", ".join(f"#{i}" for i in deps) or "(none)") + (f"\n\n{line}" if line else ""),
                                   t, depends_on=deps, status=status, pass_mark=mark)
            have[t] = iid
            made.append(iid)
        run["gate_top"] = at.store.query("SELECT MAX(id) n FROM work_items")[0]["n"] or 0
        self._save_run(run)
        if made:
            self.log("orchestrator", f"goal run: wave {run['wave']} merged {len(built)} item(s); checking the game "
                                     f"before the next wave (" + ", ".join(f"#{i}" for i in made) + ")")
        else:
            self._settle_gate(run, at)      # the wave planned its own checks: judge them before the next plan
        return bool(made)

    def _settle_gate(self, run, at):
        """The gate kept on the run (gate_for_wave): how many of its items are still out, judging it once none
        is. An item that ended (reported, failed, cancelled, sent back) or can never start is not out."""
        wave = run.get("gate_for_wave")
        if wave is None:
            return 0
        low = int(run.get("gate_low") or 0)
        out = at.store.query("SELECT COUNT(*) n FROM work_items WHERE id > ? AND archived=0 AND task_type IN "
                             f"('integration-check','playtest','triage') AND status NOT IN {FINAL_ITEM}"
                             + at._not_stuck(), (low,))[0]["n"]
        if not out:
            run.pop("gate_for_wave")
            run["judged_wave"] = wave
            self._judge_gate(run, low, self.goal_runs_cfg(), at, wave)
            self._save_run(run)
        return out

    def _judge_gate(self, run, low, g, at=None, wave=None):
        wave = run["wave"] if wave is None else wave
        rows = (at or self).store.query("SELECT id, task_type, review FROM work_items WHERE id > ? AND status='reported' "
                                "AND task_type IN ('integration-check','playtest','triage') ORDER BY id", (low,))
        got = {"wave": wave, "reports": [r["id"] for r in rows]}
        for r in rows:
            for key, val in _verdicts(r["review"] or "").items():
                got[key] = val
        gates = (run.get("gates") or [])[-9:] + [got]
        run["gates"] = gates
        prev = gates[-2] if len(gates) > 1 else {}
        if got.get("loop") == "broken" and prev.get("loop") == "broken":
            run["stopped_by_gate"] = (f"the playtest found the core loop broken after wave {prev['wave']} and again "
                                      f"after wave {got['wave']}; see the reports " + ", ".join(f"#{i}" for i in got["reports"]))
        drop = float(g.get("fun_drop_stop") or 0)
        if drop > 0 and isinstance(got.get("fun"), float) and isinstance(prev.get("fun"), float) \
                and prev["fun"] - got["fun"] >= drop:
            run["stopped_by_gate"] = (f"the playtest's fun score fell from {prev['fun']:g} to {got['fun']:g} in wave "
                                      f"{got['wave']}; see the reports " + ", ".join(f"#{i}" for i in got["reports"]))
        said = ", ".join(f"{k} {v:g}" if isinstance(v, float) else f"{k} {v}"
                         for k, v in got.items() if k in ("loop", "fun", "routes", "orphans", "scene", "drift"))
        if got.get("basis") == "code only":
            said = f"{said}; {CODE_ONLY}" if said else CODE_ONLY
        self.log("orchestrator", f"goal run: wave {wave} checked" + (f": {said}" if said else
                                                                            " (the reports gave no verdict lines)"))

    def _gate_note(self, run):
        """For the next wave's plan: the latest judged checks' verdicts and reports, which it plans from first,
        unless an earlier plan of the run was given them (gate_noted; a run from before it: older waves were)."""
        gates = run.get("gates") or []
        if not gates or int(gates[-1].get("wave") or 0) <= int(run.get("gate_noted", run["wave"] - 1) or 0):
            return ""
        got = gates[-1]
        said = ", ".join(f"{k.upper()}: {v:g}" if isinstance(v, float) else f"{k.upper()}: {v}"
                         for k, v in got.items() if k in ("loop", "fun", "routes", "orphans"))
        if got.get("basis") == "code only":
            said = f"{said}; {CODE_ONLY}" if said else CODE_ONLY
        return (f"\n\nAOS checked the game after wave {got['wave']} (" + (said or "no verdict lines") + "). Read the "
                "reports "
                + ", ".join(f"#{i}" for i in got.get("reports") or []) + " (in the reports list) and plan the triage "
                "list's must-fix items before new work" + (": the core loop is broken, so fix it first and plan "
                                                           "nothing else that needs it." if got.get("loop") == "broken" else "."))

    # ------------------------------------------------------------------ web wave walk (goal_runs.web_gates)
    def _walk_refused(self, at):
        """Why a wave's walk cannot run, else "": it drives the dev server with a browser through an agent that
        runs commands, so it needs a dev server and a provider that is not text-only."""
        if not (at.cfg["dev_server"]["command"] or "").strip():
            return "no dev server is set"
        if CHECK_TYPE not in at.cfg["task_types"]:
            return f"there is no {CHECK_TYPE} task type"
        provider = at.cfg.route(CHECK_TYPE)[0]
        if (at.cfg["providers"].get(provider) or {}).get("kind") == "text":
            return f"the {CHECK_TYPE} tier is set to {provider}, a text-only provider that cannot run a browser"
        return ""

    def _wave_walk(self, run, low, at):
        """In a web project with goal_runs.web_gates on, a settled wave that merged work is walked as a user:
        one report item (feature-review) that runs each flow the goal names with browse.py run, given the
        landing checks' findings first. True when it was added; the next plan waits for it and reads its
        FLOWS and BROKEN lines (_walk_note). Once per wave."""
        if not self.goal_runs_cfg().get("web_gates") or run.get("walked_wave") == run["wave"]:
            return False
        low = max(low, int(run.get("walk_top") or 0))
        reports = {k for k, v in at.cfg["task_types"].items() if v.get("produces") == "report"}
        built = [r for r in at.store.query("SELECT id, title, task_type FROM work_items WHERE id > ? AND "
                                             "status='merged' ORDER BY id", (low,)) if r["task_type"] not in reports]
        run["walked_wave"] = run["wave"]
        if not built:
            self._save_run(run)
            return False
        why = self._walk_refused(at)
        if why:
            self._save_run(run)
            self.log("orchestrator", f"goal run: wave {run['wave']} was not walked as a user: {why}")
            return False
        listing = "\n".join(f"- #{r['id']} {r['title']} ({r['task_type']})" for r in built[:60])
        found = at.landing_open()
        landing = "\n".join(f"- {f['source']}: {f['text']}" for f in found[:WALK_LANDING_CAP]) or "(nothing is open)"
        status = "queued" if at.cfg["auto_approve_plans"] else "proposed"
        iid = at.create_item(WALK_TITLE.format(wave=run["wave"]),
                             WALK_TEXT.format(wave=run["wave"], goal=self._whole_goal(run)[:6000], listing=listing,
                                              landing=landing), CHECK_TYPE, status=status, pass_mark=WALK_PASS)
        run["walk_item"], run["walk_for_wave"] = iid, run["wave"]
        run["walk_top"] = at.store.query("SELECT MAX(id) n FROM work_items")[0]["n"] or 0
        self._save_run(run)
        self.log("orchestrator", f"goal run: wave {run['wave']} merged {len(built)} item(s); walking its user flows "
                                 f"before the next wave (#{iid})")
        return True

    def _settle_walk(self, run, at):
        """1 while the wave's walk item is out, else 0, keeping its FLOWS and BROKEN lines on the run (walks)."""
        iid = run.get("walk_item")
        if not iid:
            return 0
        item = at._latest_attempt(iid)
        if item and item["status"] not in FINAL_ITEM and item["status"] not in WAITS_ON_YOU:
            return 1
        wave = run.pop("walk_for_wave", run["wave"])
        run.pop("walk_item")
        got = {"wave": wave, "item": item["id"] if item else iid}
        if item and item["status"] == "reported":
            got.update(_walk_verdict(item["review"] or ""))
        run["walks"] = (run.get("walks") or [])[-9:] + [got]
        self._save_run(run)
        if got.get("flows"):
            said = f"FLOWS: {got['flows'][0]}/{got['flows'][1]}" + "".join(f", BROKEN: {b}" for b in got["broken"])
        else:
            said = "the walk gave no FLOWS line"
        self.log("orchestrator", f"goal run: wave {wave} walked: {said}")
        return 0

    def _walk_note(self, run):
        """For the next wave's plan: the latest walk's broken flows and its report, once (walk_noted)."""
        walks = run.get("walks") or []
        if not walks or int(walks[-1].get("wave") or 0) <= int(run.get("walk_noted", run["wave"] - 1) or 0):
            return ""
        got = walks[-1]
        said = f"FLOWS: {got['flows'][0]}/{got['flows'][1]}" if got.get("flows") else "no FLOWS line"
        return (f"\n\nAOS walked the app as a user after wave {got['wave']} ({said}). Read the report #{got['item']} "
                "(in the reports list)" + (" and plan the broken flows first: " + "; ".join(got["broken"]) + "."
                                             if got.get("broken") else "."))

    def _wave_starved(self, run, members, held):
        """Whether the wave in flight leaves session slots idle that the next wave could use: fewer sessions run
        than AOS can run, every queued item waits on something more slots cannot fix, it has been so for
        STARVED_SECONDS, and no older wave is still in flight (at most two waves run side by side)."""
        for _, e, floor, prev in members:
            if prev < floor and e.store.query(
                    f"SELECT COUNT(*) n FROM work_items WHERE id > ? AND id <= ? AND archived=0 AND status IN {held}"
                    + e._not_stuck(), (prev, floor))[0]["n"]:
                return False
        # Proposed items are about to queue; an item in review or merging is about to free its dependents.
        soon = sum(e.store.query("SELECT COUNT(*) n FROM work_items WHERE archived=0 AND status IN "
                                 "('proposed','review','ready','merging')")[0]["n"] for _, e, _, _ in members)
        # Free slots are counted per provider, for the providers the queued work routes to: slots on a provider
        # nothing queued goes to cannot be used by it. With nothing queued, the run's own capacity decides.
        queued = [e for _, e, _, _ in members
                  if e.store.query("SELECT 1 FROM work_items WHERE status='queued' LIMIT 1")]
        starved = (any(e.free_session_slots(True) > 0 for e in queued) if queued
                   else self.free_session_slots() > 0) and not soon
        if starved:
            for _, e, _, _ in members:
                queued = e.store.query("SELECT * FROM work_items WHERE status='queued'")
                merged = {r["id"] for r in e.store.query(f"SELECT id FROM work_items WHERE status IN {DEP_DONE}")}
                per = e._per_provider()
                stuck = e.stuck_items()
                starved = starved and all(it["id"] in stuck or _stuck_wait(e._why_waiting(it, merged, per) or "")
                                          for it in queued)
        if not starved:
            if run.pop("starved_since", None) is not None:
                self._save_run(run)
            return False
        if not run.get("starved_since"):
            run["starved_since"] = time.time()
            self._save_run(run)
            return False
        return time.time() - run["starved_since"] >= STARVED_SECONDS

    def goal_run_spend(self, run):
        """The run's own spend: the same sum the ledger shows (run_totals), not every session since it started."""
        t = run_totals([e.store for _, e in self.workspace_members()], run, self._check_item_ids(run))
        return t["cost_usd"] + (t["cost_est"] or 0.0)       # a session with no price counts at its list-price estimate

    def goal_run_limit(self, run):
        """The spend limit of this run: the one you answered the card with (0: none), else the setting's."""
        if run.get("max_spend_usd") is not None:
            return float(run["max_spend_usd"] or 0)
        return float(self.goal_runs_cfg()["max_spend_usd"] or 0)

    def _run_stuck(self, low):
        """The run's queued items (ids above low) that can never start, as "#id title can never start: why";
        an empty list when there are none, and None while the deadlock watchdog may still settle them: it is
        asking the orchestrator about one's dead dependency now, or it is on, has not asked yet, and the item
        has been stuck for less than its deadlock_minutes and STUCK_GRACE more (a bound, so a watchdog that
        never asks, paused or asked before, does not hold the run open for ever)."""
        reasons, roots = self._stuck_scan()
        mine = sorted(i for i in reasons if i > low)
        if not mine:
            return []
        mins = float((self.cfg["autonomy"] or {}).get("deadlock_minutes", 10) or 0)
        st = self._deadlock_state()
        now = time.time()
        for i in mine:
            r = roots[i]
            if r is None:
                continue
            owner, dead = self._dead_owner(r)
            if owner and dead in owner.consulting:
                return None
            asked = (st if owner is self or not owner else owner._deadlock_state())["asked"]
            if mins > 0 and dead not in asked and now - float(st["seen"].get(str(i), now)) < mins * 60 + STUCK_GRACE:
                return None
        out = []
        for i in mine:
            it = self.store.get("work_items", i)
            out.append(f"#{i} {(it['title'] if it else '')[:80]} can never start: {reasons[i]}")
        return out

    def _end_run(self, run, state, why):
        run["state"], run["why"], run["ended"], run["pending"] = state, why, time.time(), ""
        self._save_run(run)
        name = run.get("epic") or run["goal"].splitlines()[0][:80]
        if state == "done":
            self.log("orchestrator", f"goal run done: {name}, {run['wave']} wave(s)" + (f" ({why})" if why else ""))
            threading.Thread(target=self._scan_tree, daemon=True, name="tree-scan").start()
            self._start_build_gate(run)
        else:
            self.log("orchestrator", f"goal run stopped: {name}, after {run['wave']} wave(s): {why}")

    def _scan_tree(self):
        """At a goal's end: the secret match over every tracked file (hygiene.scan_tree), once, on a thread of its
        own, so no lock is held while it reads the tree. Each hit becomes a finding by file, line and kind, never
        the value; one the last scan also had is not raised again."""
        try:
            from . import git_ops, hygiene
            paths = git_ops.git(self.repo, "ls-files").splitlines()
            hits = hygiene.scan_tree(self.repo, paths)
            self.raise_landing("tree scan", [(h, h) for h in hits], source="tree scan")
        except Exception as e:                              # noqa: BLE001
            self.log("orchestrator", f"tree scan: {e}"[:300])

    # ------------------------------------------------------------------ the player build gate
    def _start_build_gate(self, run):
        """goal_runs.build_gate "end": once, when a run is done, the project's tests run in a built player
        (-testPlatform StandaloneWindows64), on a thread of its own so the end of the run waits for nothing. Off
        (the default) changes nothing. The run's start time is marked before the run is made, so neither a
        second call nor a restart of AOS starts it again."""
        if self.goal_runs_cfg()["build_gate"] != "end" or not self.cfg.trusted:
            return False
        game = self._owner_game()
        key = f"build_gate:{int(run.get('started') or 0)}"
        if game is None or self.store.kv_get(key):
            return False
        self.store.kv_set(key, json.dumps({"state": "running", "line": ""}))
        threading.Thread(target=self._build_gate, args=(run, game, key), daemon=True, name="build-gate").start()
        return True

    def _build_gate(self, run, game, key):
        """Run the player tests and keep one of three outcomes: findings (the player did not compile, or tests
        failed), an infrastructure note (Unity could not run: nothing is said about the game) or one line."""
        from . import git_ops
        try:
            argv = ["unity", "-runTests", "-testPlatform", "StandaloneWindows64", "-testResults",
                    ".aos-scratch/evidence/player-tests.xml"]
            head = git_ops.rev(game.repo, game.cfg["base_branch"])
            wt = self._player_wt(game, head)
            results = os.path.join(wt, game.tools.unity_project() or "", *argv[-1].split("/"))
            try:                                   # the worktree is kept: an old results file must not be read as this run's
                os.makedirs(os.path.dirname(results), exist_ok=True)
                if os.path.exists(results):
                    os.remove(results)
            except OSError as e:
                code, out = -1, f"the old results file could not be removed: {e}"
            else:
                code = None
            if code is not None:
                pass
            elif self._unity_open_on(game, wt):
                code, out = -1, "a Unity Editor has the player worktree open"
            else:
                minutes = (game.tools.spec("unity") or {}).get("timeout_minutes", 45)
                code, out = game.tools.run("unity", argv, wt, minutes * 60, game._fits_tool)
            state, line, found = self._build_gate_verdict(code, out or "")
            line = f"{line} (commit {head[:10]})"
        except Exception as e:                              # noqa: BLE001
            state, line, found = "infrastructure", f"the run failed to start: {e}"[:300], []
        if found:
            self.raise_landing(BUILD_GATE_SOURCE, [(t, t) for t in found], source=BUILD_GATE_SOURCE,
                               cap=BUILD_GATE_PIECES)
        say = {"findings": "the player test run found problems (see the findings): ",
               "infrastructure": "the player test run could not run, nothing is said about the game: ",
               "passed": "the player test run passed: "}[state]
        self.log("orchestrator", (say + line)[:400])
        self.store.kv_set(key, json.dumps({"state": state, "line": line[:300]}))

    @staticmethod
    def _player_wt(game, head):
        """The gate's worktree: detached at head, made once and then reset in place, with its Library kept. It is
        not the integration worktree (a batch resets that one) and not the owner's checkout."""
        from . import git_ops
        wt = os.path.join(game.cfg.worktree_root, BUILD_GATE_WT)
        if os.path.exists(os.path.join(wt, ".git")):
            git_ops.git(wt, "checkout", "-q", "-f", "--detach", head)
            git_ops.git(wt, "clean", "-q", "-fd", *git_ops.LANE_KEEP)
        else:
            git_ops.prune(game.repo)
            git_ops.git(game.repo, "worktree", "add", "-f", "--detach", wt, head)
        return wt

    @staticmethod
    def _unity_open_on(game, wt):
        """Whether a Unity Editor (not a batch run) has the project in this worktree open."""
        import psutil
        want = os.path.normcase(os.path.normpath(os.path.join(wt, game.tools.unity_project() or "")))
        for proc in psutil.process_iter(["name", "cmdline"]):
            try:
                if (proc.info["name"] or "").lower() != "unity.exe" or "-batchmode" in (proc.info["cmdline"] or []):
                    continue
                cmd = proc.info["cmdline"] or []
                for i, a in enumerate(cmd):
                    if a.lower() == "-projectpath" and i + 1 < len(cmd) and \
                            os.path.normcase(os.path.normpath(cmd[i + 1])) == want:
                        return True
            except (psutil.Error, OSError):
                continue
        return False

    @staticmethod
    def _build_gate_verdict(code, out):
        """(state, one line, findings) of a player test run's exit code and digest (aos.tools)."""
        if code == 0:
            m = re.search(r"Test results: (\d+) passed, \d+ failed, \d+ skipped of (\d+)", out)
            if not m or m.group(2) == "0":                   # nothing was read, or nothing ran: that is not a pass
                return "infrastructure", "no test results", []
            return "passed", f"{m.group(1)} of {m.group(2)} tests passed in a player", []
        failed = re.search(r"Test results: \d+ passed, ([1-9]\d*) failed", out)
        compile_bad = BUILD_GATE_COMPILE.search(out)
        if code == -1 or BUILD_GATE_MODULE.search(out) or not (failed or compile_bad):    # (a licence message is one of these)
            return "infrastructure", " ".join(out.split())[:300] or f"exit {code}", []
        lines = []
        for head in ("Test results:", "Error lines:"):        # the digest's two blocks (aos.tools._digest)
            if head in out:
                lines += [l.strip(" -") for l in out.split(head, 1)[1].split("\n\n", 1)[0].splitlines()[1:] if l.strip()]
        if compile_bad:                                      # compile errors first: they say why no test ran
            lines.sort(key=lambda l: not BUILD_GATE_COMPILE.search(l))
        found = list(dict.fromkeys(l[:FINDING_CAP] for l in lines))[:BUILD_GATE_PIECES + 1]
        what = "the player did not compile" if compile_bad else f"{failed.group(1)} test(s) failed in a player"
        return "findings", what, found or [what]

    # ------------------------------------------------------------------ the goal check
    def _checks(self):
        return json.loads(self.store.kv_get(CHECKS_KV) or "{}")

    def _save_checks(self, recs):
        self.store.kv_set(CHECKS_KV, json.dumps(recs))

    def _watch_plan(self, goal, followup, plan_id, made):
        """Remember a single plan and your whole goal, to check once it has settled."""
        text = (followup or {}).get("goal") or goal
        if not plan_id or text == IDLE_GOAL or not self.goal_runs_cfg()["goal_check"]:
            return
        with self._check_lock:
            recs = self._checks()
            if made and plan_id not in recs:
                recs[plan_id] = {"goal": text, "plans": [plan_id], "state": "wait", "waves": 0}
                self._save_checks(recs)

    def visual_unseen(self, plans):
        """True when the latest visual check among these plans' items reported that it could not see the page. A later
        check that did see it clears it; a project with no visual check is never held by this."""
        rows = [it for _, _, it in self._plan_items(list(plans)) if it["task_type"] == "visual-check"
                and it["status"] in ("reported", "merged") and not it["archived"]]
        return bool(rows) and bool(_UNSEEN_PAGE.search(max(rows, key=lambda r: r["id"])["review"] or ""))

    def _plan_items(self, plans):
        """[(role, engine, row)] of every item of these plans, in every workspace member."""
        marks = ",".join("?" * len(plans))
        return [(role, eng, dict(r)) for role, eng in self.workspace_members()
                for r in eng.store.query(f"SELECT * FROM work_items WHERE plan_id IN ({marks}) ORDER BY id",
                                         tuple(plans))]

    def _start_check(self, key, rec):
        """Make the check's one item. False when it cannot be made."""
        lines = []
        for role, eng, it in self._plan_items(rec["plans"]):
            if it["status"] in ("retried", "cancelled"):
                continue
            s = eng.store.get("sessions", it["session_id"]) if it["session_id"] else None
            files = (s or {}).get("touched") or []
            where = f"{role} ({eng.repo}) " if eng is not self else ""
            lines.append(f"- {where}#{it['id']} {it['title'][:100]} ({it['task_type']}, {it['status']})"
                         + (": " + ", ".join(files[:8]) if files else ""))
        text = CHECK_TEXT.format(goal=rec["goal"][:12000], items="\n".join(lines[:80]) or "- (none)")
        text = text.replace("\n\nEnd with exactly one line:", self.docs_check_text() + "\n\nEnd with exactly one line:")
        if self.goal_runs_cfg().get("web_gates") and "web" in self.packs_active() \
                and (self.cfg["dev_server"]["command"] or "").strip() and not self._walk_refused(self):
            text = text.replace("\n\nEnd with exactly one line:", WALK_CHECK_TEXT + "\n\nEnd with exactly one line:")
            rec["flows_run"] = True              # the check was asked to run the flows and say its BASIS
        try:
            iid = self.create_item("Check the goal: " + " ".join(rec["goal"].split())[:80], text, CHECK_TYPE,
                                   status="queued", notes="Added by the goal check.",
                                   pass_mark="Every part of the goal has a verdict, and the last line is GOAL:.")
        except ValueError as e:
            self.log("orchestrator", f"{NO_ANSWER}: its item could not be made ({e})")
            return False
        self.store.kv_set(f"goal_check:{iid}", "1")     # a failed attempt at it is not retried (_failed)
        rec["state"], rec["item"] = "check", iid
        self.log("orchestrator", f"checking the goal against what was built (#{iid})")
        return True

    def is_goal_check(self, item):
        return bool(self.store.kv_get(f"goal_check:{self._root(item)['id']}"))

    def _hold_for_check(self, run):
        """True while a run whose last wave has settled waits for its goal check. A run that Work without me
        started has the idle request as its goal: it is checked against its epic, and not at all without one."""
        idle = run["goal"] == IDLE_GOAL
        if (not self.goal_runs_cfg()["goal_check"] or run.get("checked") or not run.get("plans")
                or (idle and not run.get("epic"))):
            return False
        with self._check_lock:
            recs = self._checks()
            key = run["plans"][0]
            rec = recs.get(key) or {"waves": run.get("check_waves", 0)}
            if rec.get("state") == "check" and rec.get("run") == run["started"]:
                return True
            goal = run["goal"]
            if idle:
                goal = f"All of {run['epic']}."
            elif run.get("epic"):
                goal = f"All of {run['epic']}. The request that started it:\n{goal}"
            rec.setdefault("goal", goal)    # an extra wave does not change what you asked for
            rec.update(plans=run["plans"], run=run["started"])
            if not self._start_check(key, rec):
                run["checked"], run["why"] = True, NO_ANSWER
                self._save_run(run)
                return False
            recs[key] = rec
            self._save_checks(recs)
        return True

    def goal_check_tick(self):
        """From the scheduler loop: move each goal check on by one step."""
        if not self.goal_runs_cfg()["goal_check"] or not self.cfg.trusted or self.orch_home() is not self:
            return
        if self.paused or self._draining or self.planning or self.readback_pending() \
                or self.store.kv_get("plan_after_readback") or self._waiting_plan() or self.orchestrator_questions():
            return
        with self._check_lock:
            before = self._checks()
            if not before:
                return
            recs = json.loads(json.dumps(before))
            for key in list(recs):
                if not self._check_step(key, recs[key]):
                    del recs[key]
            if recs != before:
                self._save_checks(recs)

    def _check_step(self, key, rec):
        """One record's next step. False once it is finished with."""
        run = self.goal_run()
        mine = bool(run and rec.get("run") and run.get("started") == rec["run"])
        if rec.get("run") and rec["state"] != "card" and not (mine and run["state"] in ("running", "planning")):
            if rec.get("item"):
                self._drop_check_item(rec["item"])
            return False                    # the run was stopped, replaced or dismissed: not checked
        if rec["state"] == "wait":
            items = self._plan_items(rec["plans"])
            held = PROGRESSING if self.away else None
            from .engine import IN_FLIGHT
            marks = ",".join("?" * len(rec["plans"]))
            for _, eng in self.workspace_members():
                if eng.store.query(f"SELECT COUNT(*) n FROM work_items WHERE plan_id IN ({marks}) AND archived=0 "
                                   f"AND status IN {held or IN_FLIGHT}" + eng._not_stuck(), tuple(rec["plans"]))[0]["n"]:
                    return True
                low = min((it["id"] for _, e, it in items if e is eng), default=None)
                if low is not None and eng._run_stuck(low - 1) is None:
                    return True             # the deadlock watchdog has not had its say
            planned = sum(1 for _, _, it in items if not it["parent_id"])
            if planned < CHECK_ITEMS or all(it["status"] in ("cancelled", "retried") for _, _, it in items):
                return False
            return self._start_check(key, rec)
        if rec["state"] == "check":
            item = self._latest_attempt(rec["item"])
            if item and item["status"] in PROGRESSING:
                return True
            if not item or item["status"] != "reported":
                self._drop_check_item(rec["item"])
                return self._check_result(rec, run if mine else None, None, "", item)
            report = item["review"] or ""
            said = _GOAL_LINE.findall(report)
            if not said:
                return self._check_result(rec, run if mine else None, None, "", item)
            met = said[-1].lower() == "met"
            if rec.get("flows_run"):
                self.log("orchestrator", "goal check basis: " + (_verdicts(report).get("basis") or "not said"))
            short, note = self._game_short(rec, run if mine else None)
            if met and not short and self.visual_unseen(rec["plans"]):
                short, note = UNSEEN_NOTE, "the visual check saw no page"
                rec["waves"] = CHECK_WAVES              # another wave cannot make the page visible: ask the user
                self.log("orchestrator", "the goal check said met, but the latest visual check saw no page: not counted as met")
            missing = "" if met else _GOAL_LINE.sub("", report).strip()[-2500:]
            if short:
                missing = (missing + "\n\n" if missing else "") + short
            return self._check_result(rec, run if mine else None, met and not short, missing, item, note)
        if rec["state"] == "wave" and (not run or run.get("state") in ("done", "unmet")):   # unmet: has its card
            self._run_for_check(rec)
        elif rec["state"] == "wave" and run["state"] == "stopped" and not rec.get("told"):
            rec["told"] = True
            self.log("orchestrator", "the goal check's extra wave waits for the stopped goal run: carry it on or "
                                     "dismiss it")
        return True

    def _drop_check_item(self, iid):
        item = self._latest_attempt(iid)
        if item and item["status"] not in ("reported", "cancelled"):
            try:
                self.item_action(item["id"], "cancel")
            except ValueError as e:
                self.log("orchestrator", f"goal check: #{item['id']} could not be cancelled ({e})")

    def _game_short(self, rec, run):
        """(what the playtest says is short, a note for the result), in a game project: the loop must work and
        FUN reach the design brief's bar. No score is no failure."""
        game = next((e for _, e in self.workspace_members() if "game-unity" in e.packs_active()), None)
        if not game:
            return "", ""
        gates = (run or {}).get("gates") or []
        got = gates[-1] if gates else {}
        if not gates:
            for _, _, it in self._plan_items(rec["plans"]):
                if it["task_type"] == "playtest" and it["status"] == "reported":
                    got = _verdicts(it["review"] or "")
        bar, short = fun_bar(game.design_brief_text()), []
        if got.get("loop") == "broken":
            short.append("The playtest says LOOP: broken; the core loop must work.")
        if isinstance(got.get("fun"), float) and got["fun"] < bar:
            short.append(f"The playtest says FUN {got['fun']:g}; the design brief's bar is {bar:g}.")
        routes = re.match(r"(\d+)\s*/\s*(\d+)", str(got.get("routes") or "")) \
            if self.goal_runs_cfg().get("routes_gate") else None     # off by default (A17)
        if routes and int(routes.group(1)) < int(routes.group(2)):
            short.append(f"The integration check reaches {routes.group(1)} of {routes.group(2)} listed features.")
        limit = int(self.goal_runs_cfg().get("scene_fail_limit") or 0)   # 0: the scene check does not gate
        scene = re.match(r"fail (\d+)$", str(got.get("scene") or "")) if limit > 0 else None
        if scene and int(scene.group(1)) > limit:
            short.append(f"The scene check says {scene.group(1)} problems a player would notice; the limit is {limit}.")
        note = ""
        if got.get("basis") == "code only":
            note = CODE_ONLY
        elif not isinstance(got.get("fun"), float):
            note = "no playtest score to judge the game by"
        return " ".join(short), note

    def _check_result(self, rec, run, met, missing, item, note=""):
        """Act on the check's answer: met True, False, or None for no answer. False once the record is done
        with."""
        if met is None or met:
            said = (NO_ANSWER if met is None else "the goal check says the goal is met") + (f"; {note}" if note else "")
            self.log("orchestrator", said)
            if run:
                run["checked"], run["why"] = True, "; ".join(x for x in (run.get("why"), said) if x)
                self._save_run(run)
            return False
        iid = item["id"]
        rec.update(item=None, report=iid, missing=missing)
        if rec["waves"] < CHECK_WAVES and self.goal_runs_cfg()["enabled"]:
            rec["waves"] += 1
            self.log("orchestrator", f"the goal check says not met (#{iid}); one more wave "
                                     f"({rec['waves']} of {CHECK_WAVES})")
            if run:
                self._check_wave(run, rec)
                self._save_run(run)
                rec["state"] = "run"
            else:
                rec["state"] = "wave"
            return True
        self.log("orchestrator", f"the goal is not met (#{iid}); it waits for you in Needs you")
        rec.update(state="card", ts=time.time(), was=(run or {}).get("started"), run=None)
        if run:
            self._end_run(run, "unmet", note or f"the goal check found parts missing (#{iid})")
        return True

    def _check_wave(self, run, rec):
        """Set a run up to plan one wave from the check's findings."""
        path = self._report_path(self.store.get("work_items", rec["report"]))
        run.update(done=False, why="", stalls=0, check_waves=rec["waves"],
                   remaining=[f"what the goal check found missing (report #{rec['report']})"],
                   next_goal=NEXT_FROM_CHECK.format(path=path, missing=rec["missing"]))
        if rec.get("manual"):
            run["manual"] = True

    def _run_for_check(self, rec):
        """A single plan's extra wave, as a goal run: its planning, limits and game checks apply."""
        floors = {role: eng.store.query("SELECT MAX(id) n FROM work_items")[0]["n"] or 0
                  for role, eng in self.workspace_members()}
        run = {"goal": rec["goal"], "epic": "", "wave": 1, "floor": floors.pop(self.workspace_role() or "", 0),
               "floors": floors, "state": "running", "pending": "", "started": time.time(), "failures": 0,
               "retry_at": 0, "goal_file": os.path.join(self.cfg.dir, GOAL_FILE), "plans": rec["plans"],
               "single": True,                                      # never widened to an epic
               "counted_wave": 1, "gated_wave": 1, "judged_wave": 1}     # its first wave is long settled
        self._check_wave(run, rec)
        self._save_run(run)
        self._write_goal_file(run)
        rec.update(state="run", run=run["started"])

    def _check_answer(self, action, key):
        """Your answer to the card: another wave, or accept the goal as it is."""
        with self._check_lock:
            recs = self._checks()
            rec = recs.get(key or "")
            if not rec or rec["state"] != "card":
                raise ValueError("that goal no longer waits for you")
            if action == "accept":
                del recs[key]
                for plan in rec.get("plans") or []:
                    self.store.kv_set(f"goal_accepted:{plan}", "1")         # your answer: unattended work may go on
                run = self.goal_run()
                if run and run.get("state") == "unmet" and run.get("started") == rec.get("was"):
                    self.store.kv_set(KV, "")
                self.log("orchestrator", "you accepted the goal as it is")
            else:
                rec.update(state="wave", manual=True)
                self.log("orchestrator", "you asked for another wave; it is planned once no other goal run waits")
            self._save_checks(recs)

    # ------------------------------------------------------------------ you
    def goal_run_action(self, action, check=None):
        """stop: end the run where it is. resume: carry a stopped run on (limits count again from now).
        dismiss: clear a finished or stopped run's Needs you entry. another and accept answer the goal check's
        card (check: its key). carry_aside and drop_aside answer the card of a run that was set aside."""
        if action in ("carry_aside", "drop_aside"):
            self._aside_answer(action, check)
            return self.goal_run_view()
        if action in ("another", "accept"):
            self._check_answer(action, check)
            return self.goal_run_view()
        if action in ("set_limit", "no_limit"):
            raise ValueError("there is no spend limit to set for this run now")    # the old limit card is gone
        run = self.goal_run()
        if not run:
            raise ValueError("no goal run")
        if action == "stop":
            if run["state"] not in ("running", "planning"):
                raise ValueError("the goal run is not running")
            self._end_run(run, "stopped", "you stopped it")
        elif action == "resume":
            if run["state"] != "stopped":
                raise ValueError("only a stopped goal run can carry on")
            self._carry_on(run)
        elif action == "dismiss":
            if run["state"] in ("running", "planning"):
                raise ValueError("stop the goal run first")
            self.store.kv_set(KV, "")
        else:
            raise ValueError(f"unknown goal run action '{action}'")
        return self.goal_run_view()

    def _carry_on(self, run):
        run.pop("ended", None)
        run.update(state="running", stalls=0, failures=0, retry_at=0, why="", started=time.time(),
                   counted_wave=run["wave"])
        run["done"] = run.get("done") and not run.get("next_goal")
        self._save_run(run)
        self.log("orchestrator", f"goal run resumed after wave {run['wave']}")

    def goal_run_needs(self):
        out = []
        st = self._idle()
        if st.get("stopped") and self.away:
            out.append({"who": "orchestrator: next work", "key": f"idle{int(st['stopped'])}", "kind": "idle_stopped",
                        "ts": st["stopped"], "text": f"Nothing is left to do: the queue is empty and {st['tries']} plan(s) "
                        "in a row for the project's next work queued nothing. Plan a goal to carry on."})
        for key, rec in self._checks().items():
            if rec["state"] != "card":
                continue
            goal = " ".join(rec["goal"].split())[:120]
            out.append({"who": "orchestrator: goal check", "key": f"gc{key}:{int(rec['ts'])}", "kind": "goal_unmet",
                        "check": key, "ts": rec["ts"], "text": f"Not all of this goal is delivered: {goal}. Extra "
                        f"waves planned for it: {rec['waves']}. Report #{rec['report']}:\n{rec['missing'][-600:]}"})
        for r in self._aside():
            if not r.get("wanted"):
                name = r.get("epic") or " ".join(r["goal"].split())[:120]
                out.append({"who": "orchestrator: goal run", "key": f"ga{r['ended']}", "kind": "goal_aside",
                            "check": str(r["ended"]), "ts": r["ended"],
                            "text": f"Set aside: {name}, after {r['wave']} wave(s); {r['why']}. Left: "
                                    f"{self._left(r) or 'not listed'}. With Work without me on, it carries on by "
                                    "itself once the new goal is done."})
        try:
            card = self.owner_rate_card()
        except Exception as ex:                             # noqa: BLE001  (a card must never break the list)
            card = None
            self.log("orchestrator", f"the owner's score card failed: {ex!r}"[:300])
        if card:
            out.append(card)
        run = self.goal_run()
        if not run or run.get("state") not in ("done", "stopped"):
            return out
        name = run.get("epic") or run["goal"].splitlines()[0][:120]
        if run["state"] == "done":
            text = (f"Goal run done: {name}. {run['wave']} wave(s) planned and merged; the orchestrator says "
                    "nothing is left." + (f" ({run['why']})" if run.get("why") else ""))
        else:
            text = (f"Goal run stopped: {name}, after {run['wave']} wave(s): {run['why']}. Left: "
                    f"{self._left(run) or 'not listed'}. Carry on, or plan what to do next.")
        return out + [{"who": "orchestrator: goal run", "key": f"gr{int(run.get('ended') or 0)}", "kind": "goal_run",
                       "state": run["state"], "ts": run.get("ended") or 0, "text": text}]

    # ------------------------------------------------------------------ the owner's score
    def _owner_game(self):
        """The workspace member that is a game project, or None: the card is for games only."""
        return next((e for _, e in self.workspace_members() if "game-unity" in e.packs_active()), None)

    def _owner_occasion(self, run):
        """Which time the card is for: "end" once the run has ended, else today. None while there is none."""
        if run.get("ended") and run.get("state") in ("done", "stopped", "unmet"):
            return "end"
        if run.get("state") in ("running", "planning"):
            return time.strftime("%Y-%m-%d")
        return None

    def _owner_built(self, run):
        """What the run's records say: the items that merged, the scenes they touched, and what is still open
        (the run's own list of what is left, and its items that are not merged). No model call."""
        plans, marks = _plan_marks(run)
        built, left, scenes = [], [], []
        for _, e in self.workspace_members():
            if not plans:
                break
            for r in e.store.query(f"SELECT id, title, status, parent_id, files FROM work_items WHERE plan_id IN ({marks}) "
                              "AND archived=0 ORDER BY id", tuple(plans)):
                if r["status"] in ("merged", "applied"):
                    built.append(f"#{r['id']} {r['title']}"[:140])
                    scenes += [f for f in (r["files"] or []) if isinstance(f, str) and f.endswith(".unity")]
                elif not r["parent_id"] and r["status"] not in ("cancelled", "reported", "no_changes", "retried"):
                    left.append(f"#{r['id']} {r['title']} ({r['status']})"[:140])
        left = [str(x)[:140] for x in (run.get("remaining") or [])] + left
        return built, left, sorted(set(scenes))

    def owner_rate_card(self):
        """Needs you: "Play it and rate it", for a game project only. At the end of a run, and at most once a day
        while one goes on (and only once something merged). Your answer or "Not now" closes that occasion. A run
        never waits for it, and Work without me never answers it (the autopilot has no branch for its kind)."""
        run = self.goal_run()
        if not run or not self.cfg.trusted or not run.get("started"):
            return None
        game = self._owner_game()
        occasion = self._owner_occasion(run) if game else None
        if not occasion:
            return None
        mark = f"{run['started']}:{occasion}"
        try:
            closed = (json.loads(self.store.kv_get(OWNER_KV) or "{}") or {}).get("closed")
        except ValueError:
            closed = None
        if closed == mark:
            return None
        built, left, scenes = self._owner_built(run)
        if not built:
            return None
        bar = fun_bar_lines(game.design_brief_text())
        how = ("Open " + ", ".join(scenes[:3]) + " in Unity and press Play." if scenes
               else "Open the project in Unity and press Play.")
        name = run.get("epic") or run["goal"].splitlines()[0][:100]
        return {"who": "orchestrator: your score", "key": f"or{mark}", "kind": "owner_rate",
                "ts": run.get("ended") or max(float(run["started"]), time.mktime(time.strptime(occasion, "%Y-%m-%d"))),
                "text": f"Play it and rate it: {name}. {len(built)} item(s) merged so far.",
                "built": built[:12], "more_built": max(0, len(built) - 12), "open": left[:8],
                "how": how, "bar": bar, "notes_max": OWNER_NOTES}

    def owner_rate_answer(self, action, overall=None, parts=None, notes=""):
        """Your answer to the card. "decline" (Not now): closes it until the next occasion. "save": the overall score
        (0 to 10, required: an empty score is never 0), the bar's parts (the ones you set) and notes, written on the
        run's ledger row. The notes always become findings, once per saved score. With no playtest score in this run,
        or a gap of OWNER_GAP or more from its last one, the next playtest gets a line, once."""
        card = self.owner_rate_card()
        if not card:
            raise ValueError("there is nothing to rate now")
        run = self.goal_run()
        mark = card["key"][2:]
        if action == "decline":
            self.store.kv_set(OWNER_KV, json.dumps({"closed": mark}))
            self.log("orchestrator", "you chose not to rate the build now")
            return {"saved": False}
        if action != "save":
            raise ValueError("save or decline")
        try:
            score = float(overall)
        except (TypeError, ValueError):
            raise ValueError("give the overall score, 0 to 10") from None
        if not 0 <= score <= 10 or score != score:
            raise ValueError("the overall score is 0 to 10")
        got = {}
        for i, label in enumerate(card["bar"]):
            try:
                v = float((parts or {}).get(str(i)))
            except (TypeError, ValueError):
                continue
            if 0 <= v <= 10:
                got[label] = v
        notes = str(notes or "").strip()[:OWNER_NOTES]
        now = time.time()
        with self._check_lock:
            self.store.goal_run_save(self._ledger_row(run))     # the row exists, with this run's numbers
            self.store.goal_run_owner(run["started"], score, json.dumps(got) if got else "", notes, now)
            self.store.kv_set(OWNER_KV, json.dumps({"closed": mark}))
        gates = [g for g in (run.get("gates") or []) if isinstance(g.get("fun"), float)]
        agent = gates[-1]["fun"] if gates else None
        said = f"you rated the build {score:g}" + (f" (the playtest said {agent:g})" if agent is not None else "")
        if agent is None:
            self.store.kv_set(OWNER_LINE_KV, f"The owner scored this build {score:g}: say what explains that score.")
        elif abs(score - agent) >= OWNER_GAP:
            self.store.kv_set(OWNER_LINE_KV, f"The owner scored this build {score:g}: say what you missed.")
            said += "; the gap is " + ("%g" % abs(score - agent))
        if notes:
            self.owner_findings(agent)
            said += "; your notes are findings for the next plan"
        self.log("orchestrator", said)
        return {"saved": True, "score": score, "agent": agent}

    def _owner_last(self):
        """The ledger row the owner rated last, or None."""
        rows = self.store.query("SELECT started, epic, owner_score, owner_parts, owner_notes, owner_at FROM goal_runs "
                                "WHERE owner_score IS NOT NULL ORDER BY owner_at DESC LIMIT 1")
        return rows[0] if rows else None

    def owner_findings(self, agent=None):
        """The notes of the last saved score as findings. Also called at start, for notes saved before every note
        became a finding: the signatures name the saved score, so the same notes are never raised twice."""
        r = self._owner_last()
        if not r or not r["owner_notes"]:
            return
        mark = f"{r['started']}:{r['owner_at']}"
        head = (f"the owner's words (scored {r['owner_score']:g}"
                + (f", playtest {agent:g}" if agent is not None else "") + "): ")
        pieces = owner_pieces(r["owner_notes"], FINDING_CAP - len(OWNER_SOURCE) - 2 - len(head))
        items = [(f"{mark}:{i}", head + t) for i, t in enumerate(pieces[:OWNER_PIECES])]
        if len(pieces) > OWNER_PIECES:
            items.append((f"{mark}:more", f"the owner's words: {len(pieces) - OWNER_PIECES} more "
                          "line(s) are left out here; all the notes are on the run's row"))
        self.raise_landing(OWNER_SOURCE, items, source=OWNER_SOURCE, cap=OWNER_PIECES + 1)

    def owner_chat_text(self, seen_at=None):
        """(text, when) for the orchestrator's chat: the owner's last score with its parts and whole notes. The text is
        "" when there is none or the conversation already holds the one saved at seen_at."""
        r = self._owner_last()
        if not r:
            return "", None
        if r["owner_at"] == seen_at:
            return "", seen_at
        try:
            parts = json.loads(r["owner_parts"] or "{}")
        except ValueError:
            parts = {}
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(r["owner_at"]))
        lines = [f"Overall {r['owner_score']:g} of 10, saved {when}" + (f", for {r['epic']}" if r["epic"] else "")]
        lines += [f"- {k}: {v:g}" for k, v in parts.items()]
        lines.append("Notes, in their words (also open findings for the next plan):\n" + r["owner_notes"]
                     if r["owner_notes"] else "They left no notes.")
        return "\n\n### The user's own score of the build\n" + "\n".join(lines), r["owner_at"]

    def idle_reset(self):
        """Look for the next work again: the idle plans' count starts over, and the next one is asked for now."""
        self.store.kv_set(IDLE_KV, json.dumps({"since": 1, "tries": 0, "pending": "", "stopped": 0}))
        self.log("orchestrator", "asking the orchestrator for the project's next work again")

    def goal_run_view(self):
        """For the dashboard: the run's progress in one line, or None."""
        run = self.goal_run()
        if not run:
            return None
        return {"state": run["state"], "wave": run["wave"], "epic": run.get("epic") or "",
                "goal": run["goal"][:300], "remaining": run.get("remaining") or [], "next_goal": run.get("next_goal") or "",
                "done": bool(run.get("done")), "why": run.get("why") or "", "spent": round(self.goal_run_spend(run), 2),
                "build_gate": json.loads(self.store.kv_get(f"build_gate:{int(run.get('started') or 0)}") or "null")}

    def goal_run_line(self):
        """One line for STATE.md and the top bar's tooltip."""
        v = self.goal_run_view()
        if not v:
            return ""
        name = v["epic"] or v["goal"].splitlines()[0][:80]
        left = len(v["remaining"])
        if v["state"] == "planning":
            now = f"planning wave {v['wave'] + 1}"
        elif v["state"] == "running":
            now = "last wave in flight" if v["done"] else f"wave {v['wave']} in flight, then the next is planned"
        else:
            now = v["state"] + (f": {v['why']}" if v["why"] else "")
        owner = ""
        try:
            run = self.goal_run()
            row = self.store.query("SELECT owner_score FROM goal_runs WHERE started=?", (run["started"],))
            gates = [g for g in (run.get("gates") or []) if isinstance(g.get("fun"), float)]
            if row and row[0]["owner_score"] is not None:
                owner = f"; you scored it {row[0]['owner_score']:g}" + (
                    f", the playtest {gates[-1]['fun']:g}" if gates else "")
        except Exception:                                   # noqa: BLE001
            pass
        return f"{name}: wave {v['wave']}, {left} step(s) left, {now}; ${v['spent']:.2f} spent{owner}"
