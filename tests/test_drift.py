"""aos/drift.py: "Asked and delivered". A made-up database with a named link, a likely link, a non-link, a chain
with a retry, and a database without a corrects field. Run: python tests/test_drift.py"""
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import drift  # noqa: E402

DAY = 86400
NOW = 1_000_000_000.0


def item(db, i, title, desc, task, status, created, ended, parent=None, corrects=None, has_col=False):
    cols = "id, parent_id, title, description, task_type, status, created, ended, updated"
    vals = [i, parent, title, desc, task, status, created, ended, ended or created]
    if has_col:
        cols += ", corrects"
        vals.append(corrects)
    db.execute(f"INSERT INTO work_items ({cols}) VALUES ({','.join('?' * len(vals))})", vals)


def touch(db, i, files):
    db.execute("INSERT INTO sessions (role, work_item_id, touched) VALUES ('implementer', ?, ?)",
               (i, '["' + '","'.join(files) + '"]'))


def build(path, with_corrects):
    """1 and 3 landed (ui); chain 5 landed as 6 (debugging); 2, 4, 8 later first items; 9 too new; 10 a playtest.
    With the corrects column, item 8 names chain 5 (named), and items 2 and 4 have corrects [] so their text
    rules still apply. Without the column, 8 is a likely link to 5 through its text and files."""
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    extra = ", corrects TEXT" if with_corrects else ""
    db.execute("CREATE TABLE work_items (id INTEGER PRIMARY KEY, parent_id INTEGER, title TEXT, description TEXT,"
               f" task_type TEXT, status TEXT, created REAL, ended REAL, updated REAL{extra})")
    db.execute("CREATE TABLE sessions (id INTEGER PRIMARY KEY, role TEXT, work_item_id INTEGER, touched TEXT)")
    landed = NOW - 5 * DAY
    kw = {"has_col": with_corrects}
    item(db, 1, "Pile beacon", "Show the nearest pile.", "ui", "merged", NOW - 6 * DAY, landed, **kw)
    touch(db, 1, ["a.cs"])
    item(db, 2, "Beacon fix", "Acts on #1 check 2.", "ui", "merged", NOW - 4 * DAY, NOW - 4 * DAY,
         corrects="[]", **kw)
    touch(db, 2, ["a.cs"])
    item(db, 3, "Map dots", "Dots clear the arrow.", "ui", "merged", NOW - 6 * DAY, landed, **kw)
    touch(db, 3, ["b.cs"])
    item(db, 4, "Another wish", "Also add a legend. See #3.", "ui", "merged", NOW - 4 * DAY, NOW - 4 * DAY,
         corrects="[]", **kw)
    touch(db, 4, ["c.cs"])
    item(db, 5, "Chain start", "Fix the route.", "debugging", "retried", NOW - 6 * DAY, NOW - 5.5 * DAY, **kw)
    touch(db, 5, ["d.cs"])
    item(db, 6, "Chain start (retry)", "Fix the route.", "debugging", "merged", NOW - 5.5 * DAY, landed,
         parent=5, **kw)
    touch(db, 6, ["d.cs"])
    item(db, 8, "Route again", "Acts on #5, the route still fails.", "debugging", "merged", NOW - 3 * DAY,
         NOW - 3 * DAY, corrects="[5]", **kw)
    touch(db, 8, ["d.cs"])
    item(db, 9, "Too new", "New.", "ui", "merged", NOW - DAY / 2, NOW - DAY / 2, corrects="[]", **kw)
    item(db, 10, "Playtest", "Judge the run.", "playtest", "merged", NOW - 6 * DAY, landed, **kw)
    db.commit()
    return db


def test_text_rule_without_column():
    path = os.path.join(HERE, "..", ".tmp", "drift-test-plain.db")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    db = build(path, with_corrects=False)
    out = drift.analyse(db, NOW)
    db.close()
    assert out["field"] is False
    # Landed and old enough: 1, 2, 3, 4, chain 5 (final 6), 8. Item 9 is too new; 10 is a playtest.
    assert out["total"] == {"landed": 6, "named": 0, "likely": 2}, out["total"]
    assert out["pending"] == 1, out["pending"]          # item 9 landed half a day ago
    by = {r["task_type"]: r for r in out["by_type"]}
    assert (by["ui"]["landed"], by["ui"]["likely"]) == (4, 1), by["ui"]
    assert (by["debugging"]["landed"], by["debugging"]["likely"]) == (2, 1), by["debugging"]
    assert "playtest" not in by
    assert out["repeats"] == []


def test_named_and_likely_with_column():
    path = os.path.join(HERE, "..", ".tmp", "drift-test-corrects.db")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    db = build(path, with_corrects=True)
    out = drift.analyse(db, NOW)
    db.close()
    assert out["field"] is True
    # Chain 5 is named by item 8. Chain 1 is still likely from item 2, whose corrects [] does not switch the text rule off.
    assert out["total"] == {"landed": 6, "named": 1, "likely": 1}, out["total"]
    assert out["pending"] == 1
    by = {r["task_type"]: r for r in out["by_type"]}
    assert (by["ui"]["named"], by["ui"]["likely"]) == (0, 1), by["ui"]
    assert (by["debugging"]["named"], by["debugging"]["likely"]) == (1, 0), by["debugging"]


def test_report_reads_file_read_only():
    # The cost step needs the full sessions table (optdata.enrich); here it is replaced, to test the wiring:
    # the file is opened read-only by path, and the figures come back.
    path = os.path.join(HERE, "..", ".tmp", "drift-test-corrects.db")
    real = drift._corrections_cost
    drift._corrections_cost = lambda db, cfg: {"ui": 1.5}
    try:
        out = drift.report(path, {}, NOW)
    finally:
        drift._corrections_cost = real
    assert out["total"]["landed"] == 6
    assert [r["cost"] for r in out["by_type"] if r["task_type"] == "ui"] == [1.5]
    assert os.path.exists(path)


if __name__ == "__main__":
    test_text_rule_without_column()
    test_named_and_likely_with_column()
    test_report_reads_file_read_only()
    print("drift ok")
