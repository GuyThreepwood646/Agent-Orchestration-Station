#!/usr/bin/env python3
"""Seeded Monte Carlo batch runner: N runs -> CSV -> summary (means, percentiles, Wilson CIs).

Usage:
  montecarlo_skeleton.py --runs 2000 --seed 1 --out base.csv [--config base.json] [--set key=value ...]
  montecarlo_skeleton.py --runs 2000 --seed 1 --out cand.csv --set interest_cap=4 --baseline base.csv
  montecarlo_skeleton.py --summarize engine_runs.csv [--baseline base.csv]

This is a TEMPLATE. `play_one(rng, cfg)` below is a toy so the file runs out of the box.
Replace it with a call into the game's real rules, in this order of preference:
  1. import the real rules module (the game is Python, or has Python bindings);
  2. shell out to the engine's own headless runner and parse one result per run;
  3. let the engine-native harness write its own CSV (one row per run, a `seed` column,
     metric columns) and use `--summarize` here for the statistics only.
A hand port of the rules is the last resort: it drifts from the shipped game, so it needs
a parity check (see references/simulation-workflow.md) before any number from it is trusted.

Conventions that make runs comparable:
  * run i uses seed (base_seed + i), so run i of a baseline and run i of a candidate see the
    same deal/draws until the tuning change makes them diverge (common random numbers);
  * every row records its seed and the config hash, so any run can be replayed exactly;
  * boolean metrics (won, cleared_act_2) get Wilson intervals; numeric metrics get mean,
    standard deviation and P10/P50/P90.
Standard library only (Python 3.8+).
"""
import argparse
import csv
import hashlib
import json
import math
import random
import statistics
import sys
from statistics import NormalDist

# ---------------------------------------------------------------------------
# Balance constants. In a real project these come from wherever the game keeps
# them (the playtest profile says where); load them with --config so the sim and
# the game read the same numbers instead of two copies that drift.
# ---------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "floors": 8,
    "start_hp": 30,
    "heal_per_floor": 4,
    "start_power": 10.0,
    "enemy_base": 10.0,
    "enemy_growth": 1.30,     # per-floor multiplier on enemy toughness (the difficulty curve)
    "gold_per_floor": 8,
    "upgrade_cost": 8,
    "upgrade_power": 5.0,
    "interest_per": 5,        # +1 gold per `interest_per` held ...
    "interest_cap": 3,        # ... capped at this much per floor
    "save_threshold": 10,     # toy bot policy: keep this much banked for interest
}


def play_one(rng, cfg):
    """REPLACE ME. One complete run of the toy game; returns one flat dict of metrics.

    Keep the return flat: bools for pass/fail outcomes, ints/floats for quantities.
    Record where the run ended, not just whether it won, because the death-point
    distribution is what locates a difficulty spike.
    """
    hp, power, gold = cfg["start_hp"], cfg["start_power"], 0
    gold_earned = gold_spent = upgrades = 0
    floor_reached = 0
    for floor in range(1, cfg["floors"] + 1):
        floor_reached = floor
        toughness = cfg["enemy_base"] * cfg["enemy_growth"] ** (floor - 1)
        # fight: take damage for every point the enemy out-scales you, with noise
        hp -= max(0, round((toughness - power) * rng.uniform(0.5, 1.5)))
        if hp <= 0:
            break
        hp = min(cfg["start_hp"], hp + cfg["heal_per_floor"])
        # income + interest on gold held (a spend-vs-save lever)
        interest = min(cfg["interest_cap"], gold // cfg["interest_per"])
        income = cfg["gold_per_floor"] + interest
        gold += income
        gold_earned += income
        # shop: toy policy - bank up to save_threshold, spend the rest; panic-buy when low
        while gold - cfg["upgrade_cost"] >= cfg["save_threshold"] or (
            gold >= cfg["upgrade_cost"] and hp < cfg["start_hp"] * 0.4
        ):
            gold -= cfg["upgrade_cost"]
            gold_spent += cfg["upgrade_cost"]
            power += cfg["upgrade_power"]
            upgrades += 1
    return {
        "won": hp > 0,
        "floor_reached": floor_reached,
        "hp_left": max(hp, 0),
        "upgrades": upgrades,
        "gold_earned": gold_earned,
        "gold_spent": gold_spent,
        "gold_banked_end": gold,
    }


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------
Z95 = NormalDist().inv_cdf(0.975)


def wilson(k, n, z=Z95):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def newcombe_diff(k1, n1, k2, n2, z=Z95):
    """95% interval for p2 - p1 (independent samples, Newcombe hybrid score).
    With paired seeds this is conservative (the true interval is narrower)."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1, z)
    l2, u2 = wilson(k2, n2, z)
    d = p2 - p1
    lo = d - math.sqrt((p2 - l2) ** 2 + (u1 - p1) ** 2)
    hi = d + math.sqrt((u2 - p2) ** 2 + (p1 - l1) ** 2)
    return lo, hi


def percentile(sorted_vals, q):
    if not sorted_vals:
        return float("nan")
    idx = (len(sorted_vals) - 1) * q
    lo, hi = math.floor(idx), math.ceil(idx)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo)


def parse_value(text):
    t = str(text).strip()
    if t.lower() in ("true", "false"):
        return t.lower() == "true"
    try:
        return int(t)
    except ValueError:
        try:
            return float(t)
        except ValueError:
            return t


def load_rows(path):
    with open(path, newline="") as fh:
        return [{k: parse_value(v) for k, v in row.items()} for row in csv.DictReader(fh)]


SKIP = {"seed", "run", "config_hash", "label"}


def summarize(rows):
    """{metric: ("bool", k, n) | ("num", values)} for every metric column."""
    out = {}
    if not rows:
        return out
    for key in rows[0]:
        if key in SKIP:
            continue
        vals = [r[key] for r in rows if r.get(key) not in (None, "")]
        if vals and all(isinstance(v, bool) for v in vals):
            out[key] = ("bool", sum(vals), len(vals))
        elif vals and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
            out[key] = ("num", sorted(float(v) for v in vals))
    return out


def print_summary(title, summ):
    print(f"## {title}")
    print("| metric | n | value | 95% CI or spread |")
    print("|---|---:|---:|---|")
    for key, s in summ.items():
        if s[0] == "bool":
            _, k, n = s
            lo, hi = wilson(k, n)
            print(f"| {key} | {n} | {100 * k / n:.1f}% | Wilson [{100 * lo:.1f}%, {100 * hi:.1f}%] |")
        else:
            v = s[1]
            sd = statistics.stdev(v) if len(v) > 1 else 0.0
            print(f"| {key} | {len(v)} | mean {statistics.fmean(v):.2f} | sd {sd:.2f}; "
                  f"P10/P50/P90 {percentile(v, .1):.1f}/{percentile(v, .5):.1f}/{percentile(v, .9):.1f} |")
    print()


def print_delta(base, cand):
    print("## Delta vs baseline (candidate - baseline)")
    print("| metric | baseline | candidate | delta | 95% CI of delta | CI excludes 0? |")
    print("|---|---:|---:|---:|---|---|")
    for key, c in cand.items():
        b = base.get(key)
        if b is None or b[0] != c[0]:
            continue
        if c[0] == "bool":
            _, kb, nb = b
            _, kc, nc = c
            lo, hi = newcombe_diff(kb, nb, kc, nc)
            d = kc / nc - kb / nb
            print(f"| {key} | {100 * kb / nb:.1f}% | {100 * kc / nc:.1f}% | {100 * d:+.1f} pp | "
                  f"[{100 * lo:+.1f}, {100 * hi:+.1f}] pp | {'yes' if lo > 0 or hi < 0 else 'no'} |")
        else:
            vb, vc = b[1], c[1]
            mb, mc = statistics.fmean(vb), statistics.fmean(vc)
            se = math.sqrt((statistics.variance(vb) if len(vb) > 1 else 0) / len(vb)
                           + (statistics.variance(vc) if len(vc) > 1 else 0) / len(vc))
            lo, hi = mc - mb - Z95 * se, mc - mb + Z95 * se
            print(f"| {key} | {mb:.2f} | {mc:.2f} | {mc - mb:+.2f} | [{lo:+.2f}, {hi:+.2f}] | "
                  f"{'yes' if lo > 0 or hi < 0 else 'no'} |")
    print()


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
def build_config(args):
    cfg = dict(DEFAULT_CONFIG)
    if args.config:
        with open(args.config) as fh:
            cfg.update(json.load(fh))
    for item in args.set or []:
        key, _, value = item.partition("=")
        if key not in cfg:
            sys.exit(f"--set {key}: unknown constant (known: {', '.join(sorted(cfg))})")
        cfg[key] = parse_value(value)
    return cfg


def run_batch(cfg, runs, base_seed, label):
    cfg_hash = hashlib.sha1(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:10]
    rows = []
    for i in range(runs):
        seed = base_seed + i
        rng = random.Random(seed)       # one RNG per run: replayable in isolation
        result = play_one(rng, cfg)
        rows.append({"run": i, "seed": seed, "config_hash": cfg_hash, "label": label, **result})
    return rows


def write_csv(rows, path):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=1000, help="runs in the batch (default 1000)")
    ap.add_argument("--seed", type=int, default=1, help="base seed; run i uses seed+i (default 1)")
    ap.add_argument("--out", help="CSV path for per-run rows")
    ap.add_argument("--config", help="JSON file of balance constants (overrides the defaults)")
    ap.add_argument("--set", action="append", metavar="KEY=VALUE", help="override one constant (repeatable)")
    ap.add_argument("--label", default="run", help="label written into every row")
    ap.add_argument("--baseline", help="CSV of a baseline batch; prints a delta table")
    ap.add_argument("--summarize", metavar="CSV", help="skip simulation; summarize an existing CSV")
    ap.add_argument("--print-config", action="store_true", help="print the resolved constants and exit")
    args = ap.parse_args(argv)

    if args.summarize:
        rows = load_rows(args.summarize)
        title = f"{args.summarize} ({len(rows)} rows)"
    else:
        cfg = build_config(args)
        if args.print_config:
            print(json.dumps(cfg, indent=2))
            return 0
        rows = run_batch(cfg, args.runs, args.seed, args.label)
        if args.out:
            write_csv(rows, args.out)
        title = (f"{args.label}: {args.runs} runs, seeds {args.seed}..{args.seed + args.runs - 1}, "
                 f"config {rows[0]['config_hash']}")
        if args.out:
            title += f" -> {args.out}"
        # re-read through the CSV path so --summarize and live runs parse identically
        rows = [{k: parse_value(v) for k, v in r.items()} for r in rows]
    summ = summarize(rows)
    print_summary(title, summ)
    if args.baseline:
        print_delta(summarize(load_rows(args.baseline)), summ)
    return 0


if __name__ == "__main__":
    sys.exit(main())
