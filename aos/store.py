"""SQLite state: work items, sessions, batches, events. One connection, guarded by a lock."""
import json
import sqlite3
import threading
import time

from .status import EXPECTED_CHANGES, FINAL_ITEM

SCHEMA = """
CREATE TABLE IF NOT EXISTS work_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  task_type TEXT NOT NULL,
  files TEXT NOT NULL DEFAULT '[]',
  depends_on TEXT NOT NULL DEFAULT '[]',
  priority INTEGER NOT NULL DEFAULT 5,
  status TEXT NOT NULL,
  session_id INTEGER,
  provider TEXT, model TEXT,
  parent_id INTEGER,
  notes TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,
  updated REAL NOT NULL,
  ready_at REAL
);
CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  role TEXT NOT NULL,
  work_item_id INTEGER,
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  status TEXT NOT NULL,
  pid INTEGER,
  worktree TEXT, branch TEXT, base_commit TEXT,
  res_cpu REAL NOT NULL DEFAULT 0,
  res_ram REAL NOT NULL DEFAULT 0,
  res_vram REAL NOT NULL DEFAULT 0,
  gpu_index INTEGER,
  log_path TEXT,
  touched TEXT NOT NULL DEFAULT '[]',
  violations TEXT NOT NULL DEFAULT '[]',
  conversation_id TEXT,
  exit_code INTEGER,
  summary TEXT NOT NULL DEFAULT '',
  started REAL, ended REAL
);
CREATE TABLE IF NOT EXISTS batches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  status TEXT NOT NULL,
  items TEXT NOT NULL DEFAULT '[]',
  merged TEXT NOT NULL DEFAULT '[]',
  failed TEXT NOT NULL DEFAULT '[]',
  test_runs INTEGER NOT NULL DEFAULT 0,
  log_path TEXT,
  started REAL, ended REAL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL NOT NULL,
  kind TEXT NOT NULL,
  message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS escalations (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, root_id INTEGER, item_id INTEGER, new_item_id INTEGER,
  title TEXT, task_type TEXT, from_tier TEXT, from_provider TEXT, from_model TEXT,
  to_tier TEXT, to_provider TEXT, to_model TEXT, reason TEXT,
  attempts INTEGER, tokens INTEGER, cost REAL
);
-- One row per call of the look command (aos/look.py): a separate vision-model request a session made
-- about an image. Its cost belongs to that session's item; its tokens are of the vision model.
CREATE TABLE IF NOT EXISTS look_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, session_id INTEGER, work_item_id INTEGER,
  kind TEXT, model TEXT, tok_in INTEGER, tok_cache_read INTEGER, tok_cache_write INTEGER, tok_out INTEGER,
  cost_usd REAL, seconds REAL, ok INTEGER NOT NULL DEFAULT 1
);
-- One row per chapter: the span one orchestrator conversation covers. Plans, consults and the chat all
-- resume the open chapter's conversation (conv); "New orchestrator" ends it and opens the next. state is
-- JSON: which kinds of request the conversation has had (kinds), what each last saw (plan_seen,
-- talk_seen), the chat's tag, and the input of its last call (last_input).
CREATE TABLE IF NOT EXISTS chapters (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL DEFAULT '', started REAL NOT NULL, ended REAL,
  provider TEXT, model TEXT, conv TEXT, state TEXT NOT NULL DEFAULT '{}', end_reason TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS consults (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, root_id INTEGER, item_id INTEGER, session_id INTEGER,
  title TEXT, task_type TEXT, situation TEXT, action TEXT, reason TEXT, detail TEXT
);
-- One row per status a work item is given (the first on insert, then each change): the history the model
-- optimizer reads. prev is the status it had before, NULL on the first row.
CREATE TABLE IF NOT EXISTS item_status (
  id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL, ts REAL NOT NULL, status TEXT NOT NULL, prev TEXT
);
-- One row per batch that did not merge cleanly: why. outcome is single_culprit (an item failed the tests
-- on its own), interaction (every item passed alone, or the failure needed other items merged with it),
-- conflict (only merge conflicts) or unknown (the whole batch failed but no item could be blamed, or the
-- check could not run). items are the item ids involved, task_types their task types, shared_file 1 if
-- two of them claim overlapping files.
CREATE TABLE IF NOT EXISTS batch_failures (
  id INTEGER PRIMARY KEY AUTOINCREMENT, batch_id INTEGER NOT NULL, ts REAL NOT NULL, outcome TEXT NOT NULL,
  items TEXT NOT NULL DEFAULT '[]', task_types TEXT NOT NULL DEFAULT '[]', shared_file INTEGER NOT NULL DEFAULT 0
);
-- One row per change to what an item's request asks (title, description, pass mark or files) after it
-- started: who (owner, orchestrator, coordinator or reviewer) and why. files are JSON text.
CREATE TABLE IF NOT EXISTS request_changes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, item_id INTEGER NOT NULL, root_id INTEGER NOT NULL,
  field TEXT NOT NULL, before TEXT NOT NULL, after TEXT NOT NULL, who TEXT NOT NULL, why TEXT NOT NULL
);
-- The New project wizard (aos/wizard.py). The stage conversations as shown (who: you, coach or critic; tail:
-- the reply's JSON block), and the register of assumptions, risks, tasks and decisions.
CREATE TABLE IF NOT EXISTS plan_turns (
  id INTEGER PRIMARY KEY AUTOINCREMENT, stage TEXT NOT NULL, who TEXT NOT NULL, text TEXT NOT NULL,
  tail TEXT NOT NULL DEFAULT '', session_id INTEGER, ts REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS plan_matters (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, text TEXT NOT NULL, topic TEXT NOT NULL DEFAULT '',
  by TEXT NOT NULL DEFAULT '', owner TEXT NOT NULL DEFAULT '', due TEXT NOT NULL DEFAULT '',
  blocking INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'open', stage TEXT NOT NULL DEFAULT '',
  "check" TEXT NOT NULL DEFAULT '', ts REAL NOT NULL
);
-- One row per goal run (aos/goalrun.py writes it at each wave and when the run ends), keyed by when it started.
-- Spend counts the run's own sessions (see goalrun.run_totals); unpriced sessions are counted in unpriced, not in
-- cost_usd. cost_est is the sum of the sessions' list-price estimates (empty when none has one). est is 1 for a row rebuilt from the events:
-- its numbers are an estimate by time, not by plan.
CREATE TABLE IF NOT EXISTS goal_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, started REAL NOT NULL UNIQUE, ended REAL, goal TEXT NOT NULL DEFAULT '',
  epic TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT '', why TEXT NOT NULL DEFAULT '', waves INTEGER,
  plan_ids TEXT NOT NULL DEFAULT '[]', items_planned INTEGER, items_merged INTEGER, items_cancelled INTEGER, came_back INTEGER,
  sessions INTEGER, tokens INTEGER, cost_usd REAL, cost_est REAL, unpriced INTEGER, hours_elapsed REAL,
  hours_owner REAL, goal_check TEXT NOT NULL DEFAULT '', last_loop TEXT NOT NULL DEFAULT '', last_fun REAL,
  open_findings INTEGER, est INTEGER NOT NULL DEFAULT 0, updated REAL
);
-- One row each time the reason a queued item waits changes (engine.schedule): reason_code is one of dependency,
-- lane, max_running, files, provider_cap, sessions_cap, cpu, ram, vram, service, auth, contract, other, or started
-- when the item starts. detail is the text its notes show. No row while the code stays the same.
CREATE TABLE IF NOT EXISTS item_waits (
  id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL, ts REAL NOT NULL,
  reason_code TEXT NOT NULL, detail TEXT NOT NULL DEFAULT ''
);
-- One row per Needs you card and set of facts that was researched (aos/adviser.py). state: preparing, ready,
-- none_fits, unsure or failed. facts: a hash of what it was made from: a card with another hash does not show it.
-- evidence and costs are JSON text. tries: the runs spent on it, without those a provider or a restart ended.
-- chosen: what was done in the end, by chosen_by (you or away); empty while the card waits.
CREATE TABLE IF NOT EXISTS recommendations (
  id INTEGER PRIMARY KEY AUTOINCREMENT, card_key TEXT NOT NULL, kind TEXT NOT NULL, facts TEXT NOT NULL,
  state TEXT NOT NULL, option TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '',
  evidence TEXT NOT NULL DEFAULT '[]', costs TEXT NOT NULL DEFAULT '{}', sure TEXT NOT NULL DEFAULT '',
  would_change TEXT NOT NULL DEFAULT '', instead TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'adviser',
  sid INTEGER, model TEXT NOT NULL DEFAULT '', made REAL NOT NULL, tries INTEGER NOT NULL DEFAULT 0,
  chosen TEXT NOT NULL DEFAULT '', chosen_by TEXT NOT NULL DEFAULT '', chosen_at REAL, UNIQUE(card_key, facts)
);
-- One row per owner chat message the orchestrator answered (aos/feedback.py). kind: fix, adjust, add, later,
-- direction, answer or none. items: the ids it is about (JSON). dropped: buttons not offered because the kind did
-- not fit. landed: where it ended up (empty until the landing actions exist). chat_ts: the reply in the chat.
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, chat_ts REAL, source TEXT NOT NULL DEFAULT '',
  message TEXT NOT NULL, kind TEXT NOT NULL, items TEXT NOT NULL DEFAULT '[]', epic TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '', dropped TEXT NOT NULL DEFAULT '', landed TEXT NOT NULL DEFAULT ''
);
-- One row per job sent to another machine (aos/remote.py, aos/machines.py). kind: test or blender-render. state:
-- running, then done, failed, timeout or failed_start; gave_up when AOS stopped waiting and ran it here (a result
-- that comes after that is dropped, and note says so). deadline: when AOS gives up waiting.
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, item_id INTEGER, batch_id INTEGER,
  commit_sha TEXT NOT NULL DEFAULT '', machine TEXT NOT NULL DEFAULT '', state TEXT NOT NULL, created REAL NOT NULL,
  started REAL, ended REAL, deadline REAL, exit_code INTEGER, note TEXT NOT NULL DEFAULT ''
);
"""

# Lookups the dashboard and scheduler run on every poll; without these each one scans the whole table.
INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status)",
    "CREATE INDEX IF NOT EXISTS idx_sessions_work_item ON sessions(work_item_id)",
    "CREATE INDEX IF NOT EXISTS idx_work_items_archived_status ON work_items(archived, status)",
    "CREATE INDEX IF NOT EXISTS idx_look_calls_work_item ON look_calls(work_item_id)",
    "CREATE INDEX IF NOT EXISTS idx_look_calls_session ON look_calls(session_id)",
    "CREATE INDEX IF NOT EXISTS idx_sessions_chapter ON sessions(chapter_id)",
    "CREATE INDEX IF NOT EXISTS idx_item_status_item ON item_status(item_id)",
    "CREATE INDEX IF NOT EXISTS idx_request_changes_root ON request_changes(root_id)",
    "CREATE INDEX IF NOT EXISTS idx_item_waits_item ON item_waits(item_id)",
    "CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state)",
]

JSON_FIELDS = {"files", "depends_on", "touched", "violations", "items", "merged", "failed", "vgac_files", "task_types", "depends_on_external", "corrects", "open_point", "limits", "settled_by"}


class Store:
    def __init__(self, path):
        self.lock = threading.RLock()
        self._unexpected_seen = set()     # the (from, to) status pairs already logged as unexpected
        self._wait_codes = {}             # item id -> the wait code last recorded (see note_wait)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        # WAL lets dashboard reads run while a write commits. With WAL, NORMAL syncs only at checkpoints,
        # which is safe enough for this state and avoids an fsync on every write.
        self.db.execute("PRAGMA journal_mode=WAL").fetchone()
        self.db.execute("PRAGMA synchronous=NORMAL")
        # The default cache is 2 MB: with a database of tens of MB every dashboard poll read most of it again
        # (over 100 MB a request). Negative is KiB, a ceiling: memory is used only for pages that are read.
        self.db.execute("PRAGMA cache_size=-131072")
        self.db.executescript(SCHEMA)
        self._migrate()
        self._backfill_goal_runs()
        # Indexes come after the migrations: some columns they name are added there on old databases.
        for stmt in INDEXES:
            self.db.execute(stmt)
        self.db.commit()

    # Columns added after the first release; older state files get them on open.
    ADDED = {
        "work_items": [("tier", "TEXT"), ("tier_reason", "TEXT NOT NULL DEFAULT ''"),
                       ("round", "INTEGER NOT NULL DEFAULT 1"), ("pass_mark", "TEXT NOT NULL DEFAULT ''"),
                       # What the item may not do, what finishes it when it cannot be done, and how each pass-mark
                       # condition is settled (see aos/canmeet.py). Empty for an item that does not say.
                       ("limits", "TEXT NOT NULL DEFAULT '[]'"), ("if_blocked", "TEXT NOT NULL DEFAULT ''"),
                       ("settled_by", "TEXT NOT NULL DEFAULT '[]'"),
                       # Why conditions are still open on an item that followed its if_blocked. Empty: none are.
                       ("undelivered", "TEXT NOT NULL DEFAULT ''"),
                       ("tests", "TEXT NOT NULL DEFAULT ''"), ("start_from", "TEXT"),
                       ("chat", "TEXT NOT NULL DEFAULT '[]'"), ("resume", "TEXT"), ("blocked", "TEXT NOT NULL DEFAULT '[]'"),
                       ("review", "TEXT NOT NULL DEFAULT ''"), ("ended", "REAL"),
                       ("archived", "INTEGER NOT NULL DEFAULT 0"),
                       # A vgac item: the paths VGAC wrote into the main checkout, to be committed.
                       ("vgac_files", "TEXT NOT NULL DEFAULT '[]'"),
                       # On the first attempt (the root): a GPU and local services granted to every
                       # attempt at the item, {"gpu_gb", "services"}. On any attempt: what it asks for.
                       ("grants", "TEXT NOT NULL DEFAULT '{}'"), ("wants", "TEXT NOT NULL DEFAULT '{}'"),
                       # Metrics for the model optimizer: the size of the merged change, the commit it landed as,
                       # and the kind of send-back the reviewer gave (see the review brief).
                       ("diff_added", "INTEGER"), ("diff_removed", "INTEGER"), ("diff_files", "INTEGER"),
                       ("merge_sha", "TEXT"), ("review_kind", "TEXT"),
                       # Workspaces: items of other members this one waits for, [{"member", "item"}],
                       # and the id of the change set it must land with.
                       ("depends_on_external", "TEXT NOT NULL DEFAULT '[]'"), ("change_set", "TEXT"),
                       # The plan that made the item and its goal in short, kept by later attempts and
                       # split parts. Empty for items made by hand.
                       ("plan_id", "TEXT NOT NULL DEFAULT ''"), ("plan_goal", "TEXT NOT NULL DEFAULT ''"),
                       # On the first attempt: the request as first made, JSON {title, description, pass_mark,
                       # files, task_type}. And the earlier items whose own request this one makes true.
                       ("asked", "TEXT NOT NULL DEFAULT ''"), ("corrects", "TEXT NOT NULL DEFAULT '[]'"),
                       # What the attempt could not run, and how a later run settled it (aos/openchecks.py).
                       ("open_point", "TEXT NOT NULL DEFAULT '{}'"),
                       # The reviewer's quality answers on the trial (aos/quality_trial.py): {"v", "answers"} JSON.
                       ("quality", "TEXT NOT NULL DEFAULT ''")],
        "batches": [("archived", "INTEGER NOT NULL DEFAULT 0")],
        "sessions": [("tier", "TEXT"), ("reason", "TEXT NOT NULL DEFAULT ''"),
                     ("tests_output", "TEXT NOT NULL DEFAULT ''"), ("archived", "INTEGER NOT NULL DEFAULT 0"),
                     ("tok_in", "INTEGER"), ("tok_cache_read", "INTEGER"), ("tok_cache_write", "INTEGER"),
                     ("tok_out", "INTEGER"), ("cost_usd", "REAL"), ("effort", "TEXT"),
                     # The item an orchestrator session was about (a consult), without making it one of the
                     # item's own sessions: clearing follows the item, cost and attempt counts do not.
                     ("about_item", "INTEGER"),
                     # The chapter an orchestrator session (plan, consult or chat) ran in.
                     ("chapter_id", "INTEGER"),
                     # How preparing the worktree went (aos/wtsetup.py), as JSON text: ok, time, ports, install log.
                     ("prep", "TEXT NOT NULL DEFAULT ''"),
                     # Metrics for the model optimizer: the model turns a run took (Claude), and the rate-limit
                     # events it hit that were not "allowed".
                     ("turns", "INTEGER"), ("rate_limits", "INTEGER"),
                     # When the process (pid) was really created, from the OS: a reload recognises its own
                     # process by it. `started` is when the row was made, before the worktree was prepared.
                     ("proc_created", "REAL"),
                     # Seconds from taking the item to starting its process: the checkout and its wait for a turn,
                     # the install and the dev server.
                     ("prep_s", "REAL"),
                     # Model check (aos/modelcheck.py): the wrong model a reply came from, and how often the
                     # session was put back on the asked-for one.
                     ("served_model", "TEXT"), ("model_mismatches", "INTEGER NOT NULL DEFAULT 0"),
                     ("model_fixes", "INTEGER NOT NULL DEFAULT 0"),
                     # Assistant replies in the log and the output tokens they hold, for the effort watch
                     # in Reports (a Claude stream-json log; 0 when it has no assistant records).
                     ("replies", "INTEGER NOT NULL DEFAULT 0"), ("reply_out", "INTEGER NOT NULL DEFAULT 0"),
                     # Plan limit use a Claude subscription log gave (fractions 0 to 1): the five-hour and
                     # seven-day windows at the first and the last rate_limit_event, and the worst status seen.
                     ("util_5h_first", "REAL"), ("util_5h_last", "REAL"), ("util_7d_first", "REAL"),
                     ("util_7d_last", "REAL"), ("limit_worst", "TEXT"),
                     # What the session would cost at the provider's dated list prices (providers.<name>.prices
                     # with "est": true), for a CLI that reports no cost. An estimate: never in cost_usd.
                     ("cost_est", "REAL")],
        # The owner's score of a run's build (goalrun.owner_rate_answer): NULL or empty when never rated, never 0.
        "goal_runs": [("owner_score", "REAL"), ("owner_parts", "TEXT NOT NULL DEFAULT ''"),
                      ("owner_notes", "TEXT NOT NULL DEFAULT ''"), ("owner_at", "REAL"),
                      ("owner_keep", "TEXT NOT NULL DEFAULT ''"), ("owner_bored", "TEXT NOT NULL DEFAULT ''"),
                      ("owner_wanted", "TEXT NOT NULL DEFAULT ''")],
    }

    def _migrate(self):
        for table, cols in self.ADDED.items():
            have = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
            for name, decl in cols:
                if name not in have:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
                    if (table, name) == ("work_items", "ended"):     # best guess for items already finished
                        self.db.execute(f"UPDATE work_items SET ended=updated WHERE status IN "
                                        f"({','.join('?' * len(FINAL_ITEM))})", FINAL_ITEM)
                    if (table, name) == ("sessions", "about_item"):  # older consults name their item in the reason
                        self.db.execute("UPDATE sessions SET about_item=CAST(substr(reason, 13) AS INTEGER) "
                                        "WHERE role='orchestrator' AND reason LIKE 'consult on #%'")

    def goal_run_save(self, row):
        """Insert or update the ledger row of the goal run that started at row["started"]."""
        with self.lock:
            cols = list(row)
            self.db.execute(
                f"INSERT INTO goal_runs ({','.join(cols)}) VALUES ({','.join('?' * len(cols))}) "
                f"ON CONFLICT(started) DO UPDATE SET {','.join(f'{c}=excluded.{c}' for c in cols if c != 'started')}",
                [row[c] for c in cols])
            self.db.commit()

    def goal_run_owner(self, started, score, parts, notes, at, keep="", bored="", wanted=""):
        """Write the owner's answer on the ledger row of the run that started at `started`. False when it has no row."""
        with self.lock:
            n = self.db.execute("UPDATE goal_runs SET owner_score=?, owner_parts=?, owner_notes=?, owner_at=?, "
                                "owner_keep=?, owner_bored=?, owner_wanted=? WHERE started=?",
                                (score, parts, notes, at, keep, bored, wanted, started)).rowcount
            self.db.commit()
            return bool(n)

    def _backfill_goal_runs(self):
        """Once: rows for the goal runs the events record, marked est (spend by time window, not by plan).
        One pass over the goal-run event lines. Never raises: the ledger must not stop the store opening."""
        try:
            if self.kv_get("goal_runs_backfilled"):
                return
            import re
            ev = self.db.execute("SELECT ts, message FROM events WHERE kind='orchestrator' "
                                 "AND message LIKE 'goal run%' ORDER BY id").fetchall()
            runs, cur = [], None
            for ts, msg in ev:
                if msg.startswith("goal run started:"):
                    m = re.search(r"with (\d+) item", msg)
                    cur = {"started": ts, "items": int(m.group(1)) if m else 0, "waves": 1}
                    runs.append(cur)
                elif cur and (m := re.match(r"goal run: wave (\d+) planned with (\d+) item", msg)):
                    cur["items"] += int(m.group(2))
                    cur["waves"] = max(cur["waves"], int(m.group(1)))
                elif cur and msg.startswith("goal run for ") and msg.endswith("planned in waves"):
                    cur.update(ended=ts, state="replaced")
                    cur = None
                elif cur and (m := re.match(r"goal run (done|stopped): (.*?)(?:, (\d+) wave\(s\)|, after (\d+) wave"
                                            r"\(s\): (.*))$", msg, re.S)):
                    cur.update(ended=ts, state=m.group(1), epic=m.group(2)[:120], why=(m.group(5) or ""))
                    cur["waves"] = int(m.group(3) or m.group(4) or cur["waves"])
                    cur = None
            now = time.time()
            for r in runs:
                if "ended" not in r:
                    continue            # still going, or lost: the live run writes its own row
                s = self.db.execute("SELECT COUNT(*), COALESCE(SUM(cost_usd),0), SUM(cost_usd IS NULL), "
                                    "COALESCE(SUM(COALESCE(tok_in,0)+COALESCE(tok_cache_read,0)+COALESCE(tok_cache_write,0)"
                                    "+COALESCE(tok_out,0)),0) FROM sessions WHERE started>=? AND started<=?",
                                    (r["started"], r["ended"])).fetchone()
                self.db.execute(
                    "INSERT OR IGNORE INTO goal_runs (started, ended, epic, state, why, waves, items_planned, sessions, "
                    "cost_usd, unpriced, tokens, hours_elapsed, est, updated) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?)",
                    (r["started"], r["ended"], r.get("epic", ""), r["state"], r.get("why", ""), r["waves"], r["items"],
                     s[0], s[1], s[2] or 0, s[3], (r["ended"] - r["started"]) / 3600, now))
            self.db.execute("INSERT OR REPLACE INTO kv (k, v) VALUES ('goal_runs_backfilled', '1')")
            self.db.commit()
        except Exception as ex:
            try:
                self.db.rollback()
                self.event("store", f"goal run ledger: the backfill from the events failed ({ex!r}); it tries again at the next start")
            except Exception:
                pass

    @staticmethod
    def _row(r):
        if r is None:
            return None
        d = dict(r)
        for k in JSON_FIELDS & d.keys():
            d[k] = json.loads(d[k] or "[]")
        return d

    def _enc(self, fields):
        return {k: (json.dumps(v) if k in JSON_FIELDS else v) for k, v in fields.items()}

    def insert(self, table, **fields):
        status = fields.get("status") if table == "work_items" else None
        fields = self._enc(fields)
        with self.lock:
            cur = self.db.execute(
                f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join('?' * len(fields))})",
                list(fields.values()))
            if status is not None:
                self._log_status(cur.lastrowid, status, None)
            self.db.commit()
            return cur.lastrowid

    def update(self, table, id_, **fields):
        if table == "work_items":
            fields.setdefault("updated", time.time())
            if fields.get("status") in FINAL_ITEM:
                fields.setdefault("ended", fields["updated"])
            elif "status" in fields:
                fields.setdefault("ended", None)
        status = fields.get("status") if table == "work_items" else None
        fields = self._enc(fields)
        with self.lock:
            prev = None
            if status is not None:
                r = self.db.execute("SELECT status FROM work_items WHERE id=?", (id_,)).fetchone()
                prev = r[0] if r else None
            self.db.execute(f"UPDATE {table} SET {','.join(k + '=?' for k in fields)} WHERE id=?",
                            [*fields.values(), id_])
            if status is not None and prev is not None and prev != status:
                self._log_status(id_, status, prev)
                if prev not in EXPECTED_CHANGES.get(status, ()):
                    self._log_unexpected(prev, status)
            self.db.commit()

    def _log_unexpected(self, prev, status):
        # A status change the table does not expect is still saved. It is logged once for each pair, so a new
        # path shows up in the events without flooding them. Logging must never fail or block the update.
        if (prev, status) in self._unexpected_seen:
            return
        self._unexpected_seen.add((prev, status))
        try:
            self.db.execute("INSERT INTO events (ts, kind, message) VALUES (?,?,?)",
                            (time.time(), "status", f"item status went from {prev} to {status}, which the status "
                                                    "table does not expect"))
        except Exception:
            pass

    def _log_status(self, item_id, status, prev):
        # Called under the lock, inside the caller's transaction (committed by the caller).
        self.db.execute("INSERT INTO item_status (item_id, ts, status, prev) VALUES (?,?,?,?)",
                        (item_id, time.time(), status, prev))

    def get(self, table, id_):
        with self.lock:
            return self._row(self.db.execute(f"SELECT * FROM {table} WHERE id=?", (id_,)).fetchone())

    def query(self, sql, args=()):
        with self.lock:
            return [self._row(r) for r in self.db.execute(sql, args).fetchall()]

    def note_wait(self, item_id, code, detail, ts=None):
        """Record why a queued item waits, as a code (see item_waits). A row is written only when the code differs
        from the last one recorded; that one is read from the table the first time an item is seen, then kept here.
        ts: when the wait began, if not now (a restart's lost time is recorded from the old attempt's start)."""
        with self.lock:
            last = self._wait_codes.get(item_id)
            if last is None:
                r = self.db.execute("SELECT reason_code FROM item_waits WHERE item_id=? ORDER BY id DESC LIMIT 1",
                                    (item_id,)).fetchone()
                last = r[0] if r else ""
            if last != code:
                self.db.execute("INSERT INTO item_waits (item_id, ts, reason_code, detail) VALUES (?,?,?,?)",
                                (item_id, time.time() if ts is None else ts, code, detail))
                self.db.commit()
            self._wait_codes[item_id] = code

    def event(self, kind, message):
        with self.lock:
            self.db.execute("INSERT INTO events (ts, kind, message) VALUES (?,?,?)", (time.time(), kind, message))
            self.db.commit()

    def kv_get(self, k, default=None):
        with self.lock:
            r = self.db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
            return r[0] if r else default

    def kv_set(self, k, v):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO kv (k, v) VALUES (?,?)", (k, v))
            self.db.commit()

    def kv_del(self, k):
        with self.lock:
            self.db.execute("DELETE FROM kv WHERE k=?", (k,))
            self.db.commit()

    # ------------------------------------------------------------------ jobs on other machines (aos/remote.py)
    def job_start(self, kind, machine, commit="", deadline=None, item_id=None, batch_id=None):
        now = time.time()
        with self.lock:
            cur = self.db.execute("INSERT INTO jobs (kind, item_id, batch_id, commit_sha, machine, state, created, "
                                  "started, deadline) VALUES (?,?,?,?,?,'running',?,?,?)",
                                  (kind, item_id, batch_id, commit or "", machine, now, now, deadline))
            self.db.commit()
            return cur.lastrowid

    def job_finish(self, jid, state, exit_code=None, note=""):
        """Record a job's result. False when AOS had already given up on it: the result is dropped (and noted)."""
        with self.lock:
            n = self.db.execute("UPDATE jobs SET state=?, exit_code=?, note=?, ended=? WHERE id=? AND state='running'",
                                (state, exit_code if isinstance(exit_code, int) else None, (note or "")[:500],
                                 time.time(), jid)).rowcount
            if not n:
                self.db.execute("UPDATE jobs SET note=substr(note || ' | late result dropped: ' || ?, 1, 1000) "
                                "WHERE id=?", (f"{state} {exit_code}", jid))
            self.db.commit()
            return n == 1

    def job_give_up(self, jid, why):
        with self.lock:
            n = self.db.execute("UPDATE jobs SET state='gave_up', note=?, ended=? WHERE id=? AND state='running'",
                                (why[:500], time.time(), jid)).rowcount
            self.db.commit()
            return n == 1

    def jobs_running(self, now=None):
        """machine name -> jobs running there now (rows past their deadline do not count: AOS stopped waiting)."""
        now = now or time.time()
        with self.lock:
            rows = self.db.execute("SELECT machine, COUNT(*) FROM jobs WHERE state='running' AND "
                                   "(deadline IS NULL OR deadline > ?) GROUP BY machine", (now,)).fetchall()
        return {r[0]: r[1] for r in rows}
