"""The optimizer's came-back block: a type with enough judged items shows rates with named and likely links apart,
one with too few shows none. A made-up database. Run: python tests/test_optimizer_drift.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import optdata  # noqa: E402
from aos.store import Store  # noqa: E402

DAY = 86400
NOW = 1_700_000_000.0
WORK = os.path.join(os.path.dirname(HERE), ".tmp", "optimizer-drift")


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    st = Store(os.path.join(WORK, "state.db"))

    def item(i, task, age, desc="", corrects=()):
        t = NOW - age * DAY
        st.insert("work_items", id=i, title=f"i{i}", description=desc, task_type=task, status="merged", tier="mid",
                  created=t - 100, updated=t, ended=t, corrects=list(corrects))
        st.insert("sessions", role="implementer", work_item_id=i, provider="p", model="m", status="done",
                  cost_usd=1.0, started=t - 100, touched=[f"{task}.py"])

    for i in range(1, 21):                                  # 20 ui items
        item(i, "ui", 6)
    item(101, "tests-lint", 6)                              # one item of another type, and one that corrects it
    item(21, "docs", 5, corrects=[1, 101])                  # named
    item(22, "ui", 5, desc="Fix what #2 left.")             # likely (ui: the 21st judged item)

    data = {"settings": {"task_types": {"ui": {}, "tests-lint": {}}}, "item_attempts": []}
    cfg = {"task_types": {"ui": {"plan_notes": "UI note"}, "tests-lint": {"plan_notes": "other"}}}
    optdata.enrich(st, cfg, data, now=NOW)
    st.db.close()
    block = data["drift"]
    types = {r["task_type"]: r for r in block["types"]}
    ui = types["ui"]
    assert (ui["landed"], ui["named"], ui["likely"]) == (21, 1, 1), ui
    assert (ui["named_rate"], ui["likely_rate"]) == (0.05, 0.05), ui
    assert types["tests-lint"] == {"task_type": "tests-lint", "landed": 1, "evidence": "too few"}
    got = {r["item"]: (r["named"], r["likely"]) for r in block["most_corrected"]}
    assert got == {1: ([21], []), 2: ([], [22])}, got       # nothing from the type with too few
    assert data["settings"]["task_types"] == {"ui": {"plan_notes": "UI note"}, "tests-lint": {}}
    print("optimizer drift ok")


if __name__ == "__main__":
    main()
