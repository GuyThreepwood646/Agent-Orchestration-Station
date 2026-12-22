"""aos/optdata.py: the fields the model optimizer reads on top of optimize_data. A hand-made fixture whose
values are worked out by hand in the comments below."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import config, optdata  # noqa: E402
from aos.engine import Engine  # noqa: E402
from aos.store import Store  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "optdata")
if os.path.exists(WORK):
    shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)
st = Store(os.path.join(WORK, "state.db"))
T = 1_700_000_000.0
NOW = T + 10_000


def close(a, b, eps=1e-3):
    assert a is not None and abs(a - b) < eps, (a, b)


def item(id_, task, status, created, ended, parent=None, tier="cheap", model="m-cheap", title=None,
         diff=None, review_kind=None):
    d = diff or (None, None, None)
    st.insert("work_items", id=id_, title=title or f"i{id_}", description="", task_type=task, status=status,
              tier=tier, provider="p", model=model, parent_id=parent, created=created, updated=created,
              ended=ended, diff_added=d[0], diff_removed=d[1], diff_files=d[2], review_kind=review_kind)


def sess(role, wid, cost, started, ended=None, tok=(0, 0, 0, 0), turns=None, rl=None, touched=None,
         about=None, provider="p", model=None):
    return st.insert("sessions", role=role, work_item_id=wid, about_item=about, provider=provider,
                     model=model or ("m-cheap" if role != "orchestrator" else "x"), status="done", cost_usd=cost,
                     started=started, ended=ended, tok_in=tok[0], tok_cache_read=tok[1], tok_cache_write=tok[2],
                     tok_out=tok[3], turns=turns, rate_limits=rl, touched=touched or [])


def status_rows(iid, rows):
    for ts, s in rows:
        st.db.execute("INSERT INTO item_status (item_id, ts, status, prev) VALUES (?,?,?,?)", (iid, ts, s, None))


# Items. Chain of M1 (root 1) also holds a failed retry 9 that touched the same file as M1.
item(1, "build", "merged", T, T + 1000, diff=(30, 10, 2), review_kind="logic")         # M1, lines 40
item(9, "debugging", "failed", T + 1200, T + 1300, parent=1)                          # retry of M1
item(4, "build", "merged", T + 200, T + 1500, diff=(10, 0, 1))                        # M2, lines 10
item(2, "bugfix", "merged", T + 2000, T + 3000)                                       # R2: fixes M1 and M2
item(3, "build", "merged", T + 4000, T + 4500, title="follow-up for #1")              # R3: names #1
item(5, "bugfix", "failed", T + 2200, T + 2300)                                       # R4: no file overlap
item(10, "build", "queued", T + 9000, None)                                           # still queued at NOW
for i, (created, ended) in zip((6, 7, 8), ((T + 5000, T + 5100), (T + 5200, T + 5300), (T + 5400, T + 5500))):
    item(i, "build", "merged", created, ended, tier="mid", model="m-mid")               # no status rows

# Sessions. Costs of the implementers are the chain costs; the reviewer of item 1 has no cost (priced below).
sess("implementer", 1, 2.0, T + 100, T + 900, turns=10, rl=1, touched=["src/a.py"])
sess("reviewer", 1, None, T + 400, T + 450, tok=(1_000_000, 2_000_000, 0, 100_000))
sess("implementer", 9, 0.5, T + 1210, T + 1290, touched=["src/a.py"])
sess("implementer", 4, 1.0, T + 300, T + 1400, turns=5, rl=0, touched=["src/a.py", "lib/b.py"])
sess("implementer", 2, 4.0, T + 2100, T + 2900, touched=["SRC\\A.py"])
sess("implementer", 3, 3.0, T + 4100, T + 4400, turns=7, rl=2, touched=["src/a.py"])
sess("implementer", 5, 100.0, T + 2150, T + 2250, touched=["docs/readme.md"])
for i, c in zip((6, 7, 8), (6.0, 5.0, 7.0)):
    sess("implementer", i, c, T + 5010, T + 5090)
sess("orchestrator", None, None, T + 9500, T + 9510, about=10, provider="q", model="x", tok=(1000, 0, 0, 500))

# Status rows, inserted directly so the timestamps are fixed (insert() logged each item's status at real time).
st.db.execute("DELETE FROM item_status")
# Item 1: queued 100 s, review 200 s, needs_input 100 s, merged at T+1000.
status_rows(1, [(T, "queued"), (T + 100, "running"), (T + 300, "review"), (T + 500, "running"),
                (T + 600, "needs_input"), (T + 700, "running"), (T + 1000, "merged")])
status_rows(4, [(T + 200, "queued"), (T + 1500, "merged")])
status_rows(10, [(T + 9000, "queued")])
st.db.commit()

CFG = {"optimizer": {"rework_days": 7, "rework_types": ["bugfix", "debugging"],
                     "reference_prices": {"p/m-cheap": {"input": 1, "cache_read": 0.1, "cache_write": 1.25,
                                                        "output": 5}}},
       "providers": {"p": {}, "q": {}}}

# optimize_data's shape for the parts enrich needs: one row per item, chains from chain_costs (unbound).
o = types.SimpleNamespace(store=st)
o._look_per = types.MethodType(Engine._look_per, o)
o._item_costs = types.MethodType(Engine._item_costs, o)
per, root_of, _ = o._item_costs()
ids = [r["id"] for r in st.query("SELECT id FROM work_items ORDER BY id")]
attempts = []
for iid in ids:
    w = st.get("work_items", iid)
    p = per.get(iid, {})
    attempts.append({"id": iid, "parent_id": w["parent_id"], "task_type": w["task_type"], "status": w["status"],
                     "tier": w["tier"], "provider": w["provider"], "model": w["model"], "created": w["created"],
                     "impl_cost": p.get("impl", 0.0),
                     "all_in_cost": p.get("impl", 0.0) + p.get("look", 0.0) + p.get("review", 0.0)
                     + p.get("consult", 0.0)})
data = {"item_attempts": attempts, "chains_by_start": Engine.chain_costs(o, 0)}
optdata.enrich(st, CFG, data, now=NOW)

rows = {r["id"]: r for r in data["item_attempts"]}
chains = {(c["task_type"], c["start_tier"], c["start_model"]): c for c in data["chains_by_start"]}

# Waits (item 1): queued 100 s, review 200 s, needs_input 100 s. Item 10 still queued: 1000 s to NOW.
close(rows[1]["queue_wait_s"], 100)
close(rows[1]["review_wait_s"], 200)
close(rows[1]["user_wait_s"], 100)
close(rows[10]["queue_wait_s"], 1000)
assert rows[6]["queue_wait_s"] is None and rows[6]["user_wait_s"] is None, "no item_status rows, so None"

# Diff and turns fields.
assert rows[1]["diff_added"] == 30 and rows[1]["diff_removed"] == 10 and rows[1]["diff_files"] == 2
assert rows[1]["review_kind"] == "logic"
assert rows[1]["turns"] == 10 and rows[2]["turns"] is None
assert rows[1]["rate_limits"] == 1 and rows[5]["rate_limits"] == 0

# Estimate: reviewer of item 1 has no cost. 1e6 * 1 + 2e6 * 0.1 + 0 + 1e5 * 5, all / 1e6 = 1.7.
close(rows[1]["estimated_cost"], 1.7)
assert rows[10]["estimated_cost"] == 0, "the orchestrator session on item 10 has no price"
assert data["unpriced_by_model"][0]["provider"] == "p" and data["unpriced_by_model"][0]["sessions"] == 1
close(data["unpriced_by_model"][0]["estimated_cost"], 1.7)
assert data["unpriced_by_model"][0]["price_source"] == "reference"
assert data["unpriced_by_model"][1]["provider"] == "q" and data["unpriced_by_model"][1]["estimated_cost"] is None
assert data["unpriced_by_model"][1]["price_source"] is None and data["unpriced_by_model"][1]["tokens"] == 1500

# Rework. R2 (bugfix, touches src/a.py) reworks M1 and M2: cost 4.0 split 2.0 each.
# R3 (names #1, touches src/a.py) reworks M1 only: 3.0. R4 touches other files: no. Item 9 is in M1's chain: no.
close(rows[1]["rework_cost"], 5.0)
close(rows[4]["rework_cost"], 2.0)
assert rows[2]["rework_cost"] == 0 and rows[3]["rework_cost"] == 0

# Chain row build/cheap: chains M1 (all-in 2.0 + 0.5 from retry 9 = 2.5), M2 (1.0), R3 (3.0).
bc = chains[("build", "cheap", "p/m-cheap")]
assert "roots" not in bc
assert bc["merged"] == 3 and bc["open"] == 1
assert bc["rework_items"] == 2, "R2 and R3"
close(bc["rework_cost"], 7.0)                      # 2.0 + 2.0 + 3.0
close(bc["rework_per_merge"], 7.0 / 3)
close(bc["changed_lines_per_merge"], 25.0)         # (40 + 10) / 2, R3 has no diff
close(bc["all_in_per_100_lines"], (2.5 / 40 * 100 + 1.0 / 10 * 100) / 2)   # 6.25 and 10
assert bc["send_back_kinds"] == {"logic": 1}
close(bc["turns_per_attempt"], 22 / 3)             # 10, 5, 7
assert bc["rate_limits"] == 3                       # 1 + 0 + 2
close(bc["chain_all_in"][0] + bc["chain_all_in"][1] + bc["chain_all_in"][2], 6.5)

bg = chains[("bugfix", "cheap", "p/m-cheap")]
assert bg["rework_items"] == 0 and bg["rework_cost"] == 0 and bg["rework_per_merge"] == 0.0

# Tier comparison: cheap (2.5, 1.0, 3.0) against mid (6, 5, 7). diff = 6.5/3 / 6 - 1 = -0.639.
comp = [c for c in data["tier_comparisons"] if c["task_type"] == "build"]
assert len(comp) == 1, data["tier_comparisons"]
c = comp[0]
assert c["a"] == "cheap p/m-cheap" and c["b"] == "mid p/m-mid"
assert c["n_a"] == 3 and c["n_b"] == 3
assert c["diff"] == -0.639, c
assert c["low"] <= c["diff"] <= c["high"], c

# Config: bad reference prices are dropped, good ones kept; out-of-range rework_days and a non-list
# rework_types fall back to the defaults.
cfgd = {"optimizer": {"rework_days": 500, "rework_types": "bugfix", "reference_prices": {
    "a/b": {"input": 1, "cache_read": 0, "cache_write": 0, "output": 2},
    "c/d": {"input": -1, "cache_read": 0, "cache_write": 0, "output": 2}, "e/f": "x"}}}
config.tidy(cfgd)
assert cfgd["optimizer"]["rework_days"] == 7
assert cfgd["optimizer"]["rework_types"] == config.DEFAULTS["optimizer"]["rework_types"]
assert list(cfgd["optimizer"]["reference_prices"]) == ["a/b"]

# ---- Reports measures (optdata.measures): a second database with known rows, worked out in the comments.
import json as _json
import subprocess
from tool_skip import have

st2 = Store(os.path.join(WORK, "measures.db"))
N2 = 1_800_000_000.0
cfg2 = {"providers": {"g": {"prices_date": "2026-12-21", "prices": {
    "gm": {"input": 3.0, "output": 15.0, "cache_read": 0.15, "est": True}}}}}


def w2(id_, task, status, created, parent=None, reason=""):
    st2.insert("work_items", id=id_, title=f"w{id_}", description="", task_type=task, status=status, tier="cheap",
               provider="p", model="m", parent_id=parent, created=created, updated=created + 100, tier_reason=reason)


def s2(wid, role="implementer", model="m", effort=None, cost=1.0, est=None, u5=(None, None), u7=(None, None),
       prep=None, provider="p", started=N2 - 100):
    st2.insert("sessions", role=role, work_item_id=wid, provider=provider, model=model, status="done", cost_usd=cost,
               cost_est=est, effort=effort, util_5h_first=u5[0], util_5h_last=u5[1], util_7d_first=u7[0],
               util_7d_last=u7[1], prep=_json.dumps({"wt_start": prep}) if prep else "", started=started, ended=started + 50)


# Items: 1 is a planner raise that merged first try; 2 a default start that was sent back (3) then merged;
# 4 a planner raise that was cancelled.
w2(1, "build", "merged", N2 - 1000, reason="needs the stronger tier here")
w2(2, "build", "sent_back", N2 - 900)
w2(3, "build", "merged", N2 - 800, parent=2)
w2(4, "build", "cancelled", N2 - 700, reason="the planner asked for mid tier")
w2(5, "build", "queued", N2 - 600)                                  # a default start still open: not in any rate
w2(8, "build", "sent_back", N2 - 500)                               # a default start sent back: finished, not first try
w2(6, "build", "sent_back", N2 - 100000, reason="the planner asked for mid tier")   # a start from before the range
w2(9, "build", "merged", N2 - 300, reason="user override")           # a tier the owner chose: in neither group
w2(7, "build", "merged", N2 - 400, parent=6, reason="escalated to top: the mid tier failed")   # its retry, in range
# Sessions. 5h use: item 1 used 0.10 to 0.30 = 20 points; item 3 used 0.5 then 0.2 (window reset): 20 points.
s2(1, effort="medium (default)", cost=2.0, u5=(0.10, 0.30), u7=(0.5, 0.6),
   prep={"how": "reused", "pool": 1, "move_s": 2.0, "switch_s": 4.0})
s2(2, effort="", cost=1.0, prep={"how": "copied", "pool": 1, "copy_s": 30.0, "move_s": 4.0})
s2(3, effort="default", cost=3.0, u5=(0.5, 0.2), prep={"how": "reused", "why": "index.lock", "move_s": 6.0})
s2(4, cost=0.5)
s2(5, effort="", cost=0.1, u5=(None, 0.9))                           # a last reading and no first: left out
s2(8, effort="default", cost=0.2)
s2(None, role="reviewer", cost=None, est=0.7, provider="g", model="gm-high", u5=(None, None))
for iid, ts, code in ((1, N2 - 1000, "lane"), (1, N2 - 1000 + 1800, "started"), (4, N2 - 700, "cpu")):
    st2.db.execute("INSERT INTO item_waits (item_id, ts, reason_code) VALUES (?,?,?)", (iid, ts, code))
st2.db.execute("UPDATE work_items SET updated=? WHERE id=1", (N2 + 3600,))   # merged long after its wait ended
st2.db.execute("INSERT INTO goal_runs (started, ended, goal, state, waves, items_planned, items_merged, cost_usd, cost_est, "
               "unpriced, est) VALUES (?,?,?,?,?,?,?,?,?,?,0)", (N2 - 500, N2 - 100, "g1", "done", 2, 4, 2, 6.5, 0.7, 1))
st2.db.commit()
m2 = optdata.measures(st2, cfg2, 24, now=N2)
f5 = {r["task_type"]: r for r in m2["five_hour"]}
assert f5["build"]["with_data"] == 2 and f5["build"]["mean_pct"] == 20.0 and f5["build"]["sessions"] == 6, f5["build"]
assert m2["limits"]["five_hour"] == 0.9 and m2["limits"]["seven_day"] == 0.6, m2["limits"]
ef = {r["effort"]: r for r in m2["effort"]}
assert set(ef) == {"medium (default)", "default"}, ef
d = ef["default"]                           # sessions of items 2, 3, 4, 5 and 8 (empty, "default" and none)
# Starts 2 (sent back, then merged by 3), 4 (cancelled) and 8 (sent back) are finished and not first try; 5 is open.
assert d["items"] == 5 and d["merged"] == 1 and abs(d["cost"] - 4.8) < 1e-9, d
assert d["finished_starts"] == 3 and d["first_try"] == 0 and d["first_try_rate"] == 0.0, d
assert ef["medium (default)"]["first_try_rate"] == 1.0 and ef["medium (default)"]["cost_per_landed"] == 2.0
es = m2["estimates"]
assert len(es) == 1 and es[0]["cost_est"] == 0.7 and es[0]["prices_date"] == "2026-12-21", es   # gm-high -> gm
assert m2["prep"]["how"] == {"reused": 2, "copied": 1} and m2["prep"]["reuse_failed"] == 1, m2["prep"]
assert m2["prep"]["median_s"]["move_s"] == 4.0 and m2["prep"]["steps_run"]["copy_s"] == 1, m2["prep"]
wt = {(r["reason"], r["task_type"]): r["hours"] for r in m2["waits"]}
assert abs(wt[("lane", "build")] - 0.5) < 1e-6 and ("started", "build") not in wt, wt   # lane 0.5 h until its "started" row
assert abs(wt[("cpu", "build")] - (100 / 3600)) < 1e-3, wt         # cancelled while waiting: ends at its updated time
assert [g["goal"] for g in m2["goals"]] == ["g1"] and m2["goals"][0]["cost_est"] == 0.7
rz = m2["raises"]
assert rz["raised"]["starts"] == 2 and rz["raised"]["merged"] == 1 and rz["raised"]["first_try"] == 1, rz
assert rz["raised"]["dropped"] == 1 and rz["raised"]["first_try_rate"] == 0.5, rz
# Item 6 is a start from before the range and 7 its retry: neither is a start here, and 7's reason is no raise.
assert rz["default"]["starts"] == 3 and rz["default"]["merged"] == 1 and rz["default"]["dropped"] == 1, rz
assert rz["default"]["first_try"] == 0 and rz["default"]["first_try_rate"] == 0.0, rz
assert abs(rz["default"]["cost"] - 4.3) < 1e-9, rz                 # items 2, 3, 5 and 8
empty = optdata.measures(Store(os.path.join(WORK, "empty.db")), cfg2, 24, now=N2)
assert empty["limits"] is None and empty["five_hour"] == [] and empty["prep"] is None and empty["waits"] == [], empty
# The price label: a shipped row is an estimate with its date, matched by the longest listed prefix.
price, src = optdata._price(cfg2, "g", "gm-high")
assert price["input"] == 3.0 and src == "estimate (list price of 2026-12-21)", src
assert data["goal_runs"] == [], data["goal_runs"]            # enrich adds the goal rows (none in this database)
print("OK measures")

# The page draws each view (one check per view) from those figures.
page = open(os.path.join(os.path.dirname(HERE), "aos", "static", "index.html"), encoding="utf-8").read()
node = shutil.which("node")
if have("node", node):
    lines = {p_: next(l for l in page.splitlines() if l.startswith(p_)) for p_ in
             ("const esc = ", "const ktok = ", "const usd = ", "const when = ", "const rate = ")}
    block = page[page.index("const pct1 = "):page.index("async function loadMeasures()")]
    js = "\n".join(list(lines.values()) + [block, f"process.stdout.write(measuresHtml({_json.dumps(m2)}));"])
    path = os.path.join(WORK, "measures.js")
    open(path, "w", encoding="utf-8").write(js)
    res = subprocess.run([node, path], capture_output=True, text=True, encoding="utf-8")
    assert res.returncode == 0, res.stderr
    html = res.stdout
    for sec_id, needles in (("measFive", ["20%", "Latest reading: five-hour 90%, seven-day 60%"]),
                            ("measEffort", ["medium (default)", "100%"]),
                            ("measEst", ["~$0.700 (estimate)", "2026-12-21"]),
                            ("measPrep", ["reused: <b>2</b>", "1 failed to reuse", "4 s (3)"]),
                            ("measWaits", ["lane", "0.5 h"]),
                            ("measGoals", ["g1", "~$0.700 (estimate)", "$6.50 <span"]),
                            ("measRaises", ["Raised by the planner", "50%"])):
        part = html[html.index(f'id="{sec_id}"'):]
        part = part[:part.index("</section>")]
        for n in needles:
            assert n in part, (sec_id, n, part)
    print("OK the page draws each view")

print("OK", flush=True)
os._exit(0)
