"""First try and first pass do not count a hiccup retry (an attempt made after a failure that was not the agent's
fault: restart, git lock, could not start) as a failed first attempt. Checks Engine.chain_costs (first_try,
infra_retries), Engine._tuning (first_pass, infra_failed, infra_retries) and optdata.first_try_rows on one
hand-made store. Four chains:
  A  root retried after a hiccup, then the hiccup retry merges          -> first try, 1 hiccup retry
  B  root sent back, then the retry merges                              -> not first try
  C  root merges at once                                                -> first try
  D  root retried after a hiccup, the hiccup retry sent back, then merges -> not first try, 1 hiccup retry
"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import optdata  # noqa: E402
from aos.engine import Engine  # noqa: E402
from aos.store import Store  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "first_pass")
if os.path.exists(WORK):
    shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)
st = Store(os.path.join(WORK, "state.db"))
e = Engine.__new__(Engine)          # these methods read only the store
e.store = st
T = 1_700_000_000.0
HICCUP = "infra retry: the app restarted while its session was running"
SENT = "retry: The previous attempt failed: the review sent it back"


def item(id_, parent, status, created, reason=""):
    st.insert("work_items", id=id_, title=f"i{id_}", task_type="t", status=status, tier="cheap", parent_id=parent,
              provider="p", model="m1", created=created, updated=created, ended=created + 10, tier_reason=reason)


def cost(wid, usd):
    st.insert("sessions", role="implementer", work_item_id=wid, provider="p", model="m1", status="done",
              cost_usd=usd, started=T, ended=T + 1, tok_in=10, tok_out=5)


# A
item(1, None, "retried", T)
item(2, 1, "merged", T + 100, HICCUP)
cost(1, 0.05)
cost(2, 0.20)
# B
item(3, None, "sent_back", T + 200)
item(4, 3, "merged", T + 300, SENT)
cost(3, 0.10)
cost(4, 0.40)
# C
item(5, None, "merged", T + 400)
cost(5, 0.10)
# D
item(6, None, "retried", T + 500)
item(7, 6, "sent_back", T + 600, HICCUP)
item(8, 7, "merged", T + 700, SENT)
cost(6, 0.02)
cost(7, 0.03)
cost(8, 0.30)


def chain_rows():
    return e.chain_costs(T - 1)


def test_chain_first_try():
    rows = chain_rows()
    assert len(rows) == 1, rows
    ch = rows[0]
    assert (ch["chains"], ch["merged"]) == (4, 4), ch
    assert ch["first_try"] == 2, ch          # A and C, not B and D
    assert ch["infra_retries"] == 2, ch      # item 2 (in A) and item 7 (in D)


def test_tier_rows_first_try_rate_and_cost():
    rows = optdata.first_try_rows(chain_rows())
    assert len(rows) == 1, rows
    r = rows[0]
    assert (r["task_type"], r["start_tier"]) == ("t", "cheap"), r
    assert (r["chains"], r["merged"], r["first_try"], r["dropped"]) == (4, 4, 2, 0), r
    assert r["first_try_rate"] == 0.5, r
    assert r["infra_retries"] == 2, r
    # All-in cost of the four merged chains: A 0.25, B 0.50, C 0.10, D 0.35 = 1.20, over 4 merges.
    assert abs(r["cost_per_merge"] - 0.3) < 1e-9, r


def test_tuning_first_pass_ignores_hiccups():
    rows = e._tuning([], T - 1, T + 10000)["tuning"]
    assert len(rows) == 1, rows
    r = rows[0]
    # Merged: 2 (A, hiccup retry, first pass), 4 (B), 5 (C, first pass), 8 (D).
    assert r["merged"] == 4, r
    # Sent back: 3 (B's root) and 7 (D's hiccup retry, which then went back to review). Failed: none.
    assert (r["sent_back"], r["failed"]) == (2, 0), r
    # Roots 1 and 6 failed by a hiccup and were retried: left out of the rates, counted apart.
    assert r["infra_failed"] == 2, r
    assert r["infra_retries"] == 2, r
    assert r["first_pass"] == 2, r           # items 2 and 5 only
    assert abs(r["first_pass_rate"] - 2 / 6) < 1e-9, r   # done = merged 4 + sent back 2


if __name__ == "__main__":
    test_chain_first_try()
    test_tier_rows_first_try_rate_and_cost()
    test_tuning_first_pass_ignores_hiccups()
    print("OK", flush=True)
