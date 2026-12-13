"""All-in cost per chain for the optimizer: Engine.chain_costs and the per-item cost fields behind
optimize_data's item_attempts. A hand-made fixture with numbers worked out by hand."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402
from aos.store import Store  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "optimize_chains")
if os.path.exists(WORK):
    shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)
st = Store(os.path.join(WORK, "state.db"))
e = Engine.__new__(Engine)          # chain_costs reads only the store
e.store = st
T = 1_700_000_000.0


def item(id_, parent, tier, status, created, ended, model=None, reason=""):
    st.insert("work_items", id=id_, title=f"i{id_}", task_type="t", status=status, tier=tier, parent_id=parent,
              provider="p", model=model or tier, created=created, updated=created, ended=ended, tier_reason=reason)


def sess(role, wid, cost, t0=None, t1=None, effort=None, about=None, model=None):
    return st.insert("sessions", role=role, work_item_id=wid, provider="p", model=model or ("rev" if role == "reviewer"
                     else "x"), status="done", cost_usd=cost, started=t0, ended=t1, effort=effort, about_item=about,
                     tok_in=10, tok_out=5)


# (a) cheap chain: root 1 sent_back, retry 2 merged; each has an implementer and a reviewer.
item(1, None, "cheap", "sent_back", T, T + 100)
item(2, 1, "cheap", "merged", T + 100, T + 300)
sess("implementer", 1, 0.10, T + 10, T + 60)           # 50 s
sess("reviewer", 1, 0.02, T + 60, T + 80)              # 20 s
sess("implementer", 2, 0.20, T + 110, T + 210)         # 100 s
sess("reviewer", 2, 0.03, T + 210, T + 240)            # 30 s
# (b) cheap root 3 (tier chosen by the orchestrator) failed, escalated to mid item 4 which merged.
item(3, None, "cheap", "failed", T + 1000, T + 1100, reason="weak at this")
item(4, 3, "mid", "merged", T + 1100, T + 1500)
sess("implementer", 3, 0.15, T + 1010, T + 1070)       # 60 s
sess("orchestrator", None, 0.04, about=3)              # consult by about_item
c5 = sess("orchestrator", None, 0.01)                  # consult reached only through the consults table
c6 = sess("orchestrator", None, 0.02, about=3)         # both ways: counted once
for sid in (c5, c6):
    st.insert("consults", ts=T + 1050, item_id=3, session_id=sid)
st.insert("look_calls", ts=T + 1020, work_item_id=3, cost_usd=0.005)
sess("implementer", 4, 0.50, T + 1110, T + 1310)       # 200 s
sess("reviewer", 4, 0.05, T + 1310, T + 1350)          # 40 s
# (c) mid root merged first try.
item(5, None, "mid", "merged", T + 2000, T + 2300, model="mid")
sess("implementer", 5, 1.00, T + 2010, T + 2260)       # 250 s
sess("reviewer", 5, 0.10, T + 2260, T + 2290)          # 30 s
# (d) dropped chain, with an unpriced session (f).
item(6, None, "cheap", "failed", T + 3000, T + 3100)
sess("implementer", 6, 0.08, T + 3010, T + 3050)       # 40 s
sess("implementer", 6, None, T + 3050, T + 3060)       # 10 s, no price
# (e) a lone cancelled root: skipped.
item(7, None, "cheap", "cancelled", T + 3500, T + 3510)
sess("implementer", 7, 9.99)
# (g) an open mid chain.
item(8, None, "mid", "running", T + 4000, None, model="mid")
sess("implementer", 8, 0.30)


def close(a, b):
    assert (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 1e-9), (a, b)


rows = e.chain_costs(T - 1)
assert [(r["start_tier"], r["chains"]) for r in rows] == [("cheap", 3), ("mid", 2)], rows
ch, mid = rows

# cheap row = chains A (1,2), B (3,4), D (6); the cancelled root 7 is not a chain.
#   A: impl 0.10+0.20=0.30, review 0.02+0.03=0.05, all-in 0.35, wall 300, slot 50+20+100+30=200
#   B: impl 0.15+0.50=0.65, look 0.005, review 0.05, consult 0.04+0.01+0.02=0.07 (once each),
#      all-in 0.775, wall 1500-1000=500, slot 60+200+40=300 (consults take no slot)
#   D: impl 0.08 (the unpriced one adds 0), all-in 0.08, slot 40+10=50, dropped
assert (ch["task_type"], ch["start_model"]) == ("t", "p/cheap")
assert (ch["merged"], ch["dropped"], ch["open"], ch["escalated"], ch["attempts"]) == (2, 1, 0, 1, 5), ch
close(ch["attempts_per_chain"], 5 / 3)
close(ch["impl_cost"], 1.03)
close(ch["look_cost"], 0.005)
close(ch["review_cost"], 0.10)
close(ch["consult_cost"], 0.07)
close(ch["all_in_cost"], 1.205)
close(ch["all_in_per_merge"], 1.205 / 2)                # 0.6025: the dropped chain is charged to the merges
close(ch["review_share"], 0.10 / 1.205)
assert ch["chain_all_in"] == [0.35, 0.775], ch["chain_all_in"]
close(ch["median_all_in"], 0.5625)
close(ch["wall_s_median"], 400)
close(ch["slot_s_per_merge"], 275)                      # (200+300+50)/2
assert ch["reviewer_models"] == {"rev": 3}
assert ch["picked"] == 1 and ch["unpriced"] == 1
assert ch["first_day"] == time.strftime("%Y-%m-%d", time.localtime(T))
assert ch["last_day"] == time.strftime("%Y-%m-%d", time.localtime(T + 3000))

# mid row = chains C (5) and G (8, still running).
#   C: impl 1.00, review 0.10, all-in 1.10, wall 300, slot 280.  G: impl 0.30, open.
assert (mid["merged"], mid["dropped"], mid["open"], mid["escalated"], mid["attempts"]) == (1, 0, 1, 0, 2), mid
close(mid["impl_cost"], 1.30)
close(mid["review_cost"], 0.10)
close(mid["all_in_cost"], 1.40)
close(mid["all_in_per_merge"], 1.10)                    # open chains are not charged to the merges
close(mid["review_share"], 0.10 / 1.40)
assert mid["chain_all_in"] == [1.1]
close(mid["median_all_in"], 1.1)
close(mid["wall_s_median"], 300)
close(mid["slot_s_per_merge"], 280)
assert mid["picked"] == 0 and mid["unpriced"] == 0
assert mid["reviewer_models"] == {"rev": 1}

# The window: roots created before it are left out, after it too.
late = e.chain_costs(T + 1500)
assert [(r["start_tier"], r["chains"]) for r in late] == [("mid", 2), ("cheap", 1)]      # roots 6, 5 and 8
assert e.chain_costs(T - 1, T + 2500)[1]["chains"] == 1
assert e.chain_costs(T + 9000) == []

# Per item (the fields item_attempts carries): item 3 alone.
per, root_of, _ = e._item_costs()
assert root_of[4] == 3 and root_of[2] == 1 and root_of[3] == 3
close(per[3]["consult"], 0.07)
close(per[3]["look"], 0.005)
close(per[1]["review"], 0.02)
assert per[1]["reviews"] == 1 and per[1]["reviewer"] == "p/rev"
close(per[3]["slot_s"], 60)
close(per[2]["wall_s"], 200)
assert per[8]["wall_s"] is None
print("OK", flush=True)
os._exit(0)
