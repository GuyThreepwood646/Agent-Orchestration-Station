"""Plan prompt sections: Tried and dropped is capped and reads the knowledge files first; the training
document pastes only its rules and plan sections; the rules budget is 8,000 characters. Fake store only.
Run: python tests\\test_plan_sections.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.config import DEFAULTS  # noqa: E402
from aos.policy import Policy  # noqa: E402
from aos.records import BUDGETS  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "plan-sections")
shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)


class Cfg(dict):
    """Only what Policy reads: the .aos folder, the repository and the training document setting."""

    def __init__(self, aos_dir, repo, training_doc=""):
        super().__init__(training_doc=training_doc)
        self.dir = aos_dir
        self.repo = repo


class Store:
    """A work_items table in memory, holding what Policy.tried_and_dropped reads."""

    def __init__(self, rows):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE work_items (id, parent_id, title, status, notes, review, "
                        "task_type, review_kind, ended, updated, created)")
        self.db.executemany("INSERT INTO work_items (id, parent_id, title, status, notes, review) "
                            "VALUES (:id, :parent_id, :title, :status, :notes, :review)", rows)
        self.db.execute("CREATE TABLE kv (k TEXT PRIMARY KEY, v TEXT)")

    def query(self, sql, params=()):
        return self.db.execute(sql, params).fetchall()


def row(i, title, status="failed", parent=None, review="Long review text. " * 20, notes=""):
    return {"id": i, "parent_id": parent, "title": title, "status": status, "notes": notes, "review": review}


def new_repo(name):
    """A fake repository with an empty .aos folder; returns (repo, aos_dir)."""
    repo = os.path.join(WORK, name)
    aos = os.path.join(repo, ".aos")
    os.makedirs(os.path.join(aos, "records", "knowledge"), exist_ok=True)
    return repo, aos


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


# 1. The Tried and dropped text is capped at 2,000 characters and says where the rest is.
repo, aos = new_repo("cap")
write(os.path.join(aos, "records", "knowledge", "chapter-1.md"),
      "## Tried and dropped\n" + "".join(f"- filler {i} " + "x" * 120 + "\n" for i in range(60)))
rows = [row(i, "A long title that goes on for a while " * 8) for i in range(40, 0, -1)]
out = Policy(Cfg(aos, repo)).tried_and_dropped(Store(rows), limit=40)
assert len(out) <= 2000, len(out)
assert "- #40 " in out and "(brief: .aos/briefs/40.md)" in out
assert "- #1 " not in out                       # the oldest rows are cut
last = out.splitlines()[-1]
assert "older items in .aos/briefs" in last, last
assert os.path.join(aos, "records", "knowledge") in last, last

# 2. Bullets from the knowledge files come before the database rows, and only the Tried and dropped
# section is taken.
repo, aos = new_repo("order")
write(os.path.join(aos, "records", "knowledge", "chapter-7.md"),
      "# Knowledge: chapter 7\n\n## Done when\n- not this either\n\n## Tried and dropped\n"
      "- Tried the shader swap, slower [#7]\n- Second note from the same chapter\n\n"
      "## Open items in order\n- not this one\n")
out = Policy(Cfg(aos, repo)).tried_and_dropped(Store([row(9, "Database row title")]))
lines = out.splitlines()
assert "- Tried the shader swap, slower [#7]" in lines, out
assert "- Second note from the same chapter" in lines, out
assert "not this one" not in out and "not this either" not in out, out
database = [l for l in lines if l.startswith("- #9 Database row title [failed]: Long review text.")]
assert len(database) == 1 and database[0].endswith("... (brief: .aos/briefs/9.md)"), out
knowledge_at = lines.index("- Tried the shader swap, slower [#7]")
db_at = lines.index(database[0])
assert db_at < knowledge_at, out

# 2b. A recent sent-back item is listed, first, even when the knowledge files fill the cap.
repo, aos = new_repo("sentback")
write(os.path.join(aos, "records", "knowledge", "chapter-2.md"),
      "## Tried and dropped\n" + "".join(f"- old idea {i} " + "y" * 150 + "\n" for i in range(40)))
rows = [row(50, "Recent sent back item", "sent_back")] + [row(i, f"Older failed {i}") for i in range(49, 30, -1)]
out = Policy(Cfg(aos, repo)).tried_and_dropped(Store(rows))
lines = out.splitlines()
assert len(out) <= 2000, len(out)
assert lines[0].startswith("- #50 Recent sent back item [sent_back]: "), out
assert sum(1 for l in lines if l.startswith("- #")) == 12, out      # database rows, capped at 12

# 2c. Only chains that were given up are listed, each once by its last attempt, with why.
repo, aos = new_repo("chains")
rows = []
for base, outcome in ((10, "merged"), (20, "applied"), (30, "reported"), (40, "running"), (50, "queued"), (60, "held")):
    rows += [row(base, f"Retried then {outcome}", "sent_back"),
             row(base + 1, "Second go", "sent_back", parent=base),
             row(base + 2, "Third go", outcome, parent=base + 1)]
rows += [row(70, "Dead chain first go", "sent_back"), row(71, "Dead chain retried", "retried", parent=70),
         row(72, "Dead chain last go", "failed", parent=71, review="", notes="No report\n(exit 1)."),
         row(80, "Branch still going", "sent_back"), row(81, "Live branch", "running", parent=80),
         row(82, "Dropped branch", "cancelled", parent=80),
         row(90, "Split in two", "sent_back"), row(91, "First part", "merged", parent=90),
         row(92, "Second part", "cancelled", parent=90),
         row(93, "Replaced by the plan", "cancelled", notes="Replaced by #95, #96 (plan) Cancelled."),
         row(94, "Replaced, notes rewritten since", "cancelled", notes="Session stopped."),
         row(97, "Given up", "failed", review="Broke the build.")]
store = Store(rows)
store.db.execute("INSERT INTO kv VALUES ('replaced:94', 'Replaced by #95 (plan)')")
out = Policy(Cfg(aos, repo)).tried_and_dropped(store)
assert out.splitlines() == ["- #97 Given up [failed]: Broke the build. (brief: .aos/briefs/97.md)",
                            "- #72 Dead chain last go [failed]: No report (exit 1). (brief: .aos/briefs/72.md)"], out
# Many succeeded retries do not use up the rows: an old dead item is still listed behind them.
rows = [row(1, "Old dead end", "cancelled", review="")]
for i in range(100, 3100, 2):
    rows += [row(i, "Sent back", "sent_back"), row(i + 1, "Landed", "merged", parent=i)]
out = Policy(Cfg(aos, repo)).tried_and_dropped(Store(rows))
assert out == "- #1 Old dead end [cancelled] (brief: .aos/briefs/1.md)", out

# 3. The training document keeps its Rules and plan sections and names the others by heading only.
repo, aos = new_repo("train")
doc = os.path.join(WORK, "train", "TRAINING.md")
write(doc, "# Training\n\nPreamble line first.\n\n## Briefs\nBrief body.\n\n## Rules\nRule one body.\n\n"
           "## Art notes\nArt body text, never pasted.\n\n## Planning\nPlan body.\n")
out = Policy(Cfg(aos, repo, training_doc=doc)).training()
assert "Preamble line first." in out and out.index("Preamble line first.") < out.index("## Rules"), out
assert "## Rules" in out and "Rule one body." in out, out
assert "Plan body." in out, out
assert "Art body text" not in out, out
tail = [l for l in out.splitlines() if l.startswith("Other sections (read ")]
assert len(tail) == 1, out
assert doc in tail[0] and "Art notes" in tail[0] and "Briefs" in tail[0], tail[0]

# 3b. No heading matches: the preamble is still returned, then the list of other sections.
repo, aos = new_repo("nomatch")
doc3 = os.path.join(WORK, "nomatch", "TRAINING.md")
write(doc3, "# Training\n\nIntro line for the plan.\n\n## Briefs\nBrief body.\n\n## Art notes\nArt body.\n")
out = Policy(Cfg(aos, repo, training_doc=doc3)).training()
assert "Intro line for the plan." in out, out
assert "Brief body" not in out and "Art body" not in out, out
assert out.endswith("when the goal concerns them): Briefs, Art notes") and doc3 in out, out

# 4. A document with no headings is cut at 6,000 characters and points to its path.
repo, aos = new_repo("plain")
doc2 = os.path.join(WORK, "plain", "TRAINING.md")
write(doc2, "x" * 9000)
out = Policy(Cfg(aos, repo, training_doc=doc2)).training()
assert len(out) <= 6000 + 300, len(out)
assert doc2 in out, out

# 4b. A real-style RULES.md: a long preamble, a Rules section that matches, and so many other headings
# that naming them alone is longer than the limit. The whole text must still stay within the limit.
repo, aos = new_repo("real")
doc4 = os.path.join(WORK, "real", "RULES.md")
pre = "Preamble line about the project and its rules, kept for every plan.\n" * 60
rules = "## Rules\n" + "- A plan rule that applies to every item in the goal.\n" * 40
others = "".join(f"## Area {i}: a long heading naming one more part of the game and its records\n"
                 f"Body of area {i}.\n" for i in range(300))
write(doc4, pre + "\n" + rules + "\n" + others)
out = Policy(Cfg(aos, repo, training_doc=doc4)).training(limit=6000)
assert len(out) <= 6000, len(out)
assert "A plan rule that applies" in out, out[:300]

# 5. The rules budget is 8,000 characters, in both the records and the config default.
assert BUDGETS["rules"] == 8000, BUDGETS
assert DEFAULTS["records"]["budgets"]["rules"] == 8000, DEFAULTS["records"]

print("plan sections ok")
