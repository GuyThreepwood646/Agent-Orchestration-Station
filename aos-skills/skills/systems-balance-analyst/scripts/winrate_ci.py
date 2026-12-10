#!/usr/bin/env python3
"""Wilson confidence intervals and sample-size planning for win/clear/pick rates.

Usage:
  winrate_ci.py K N [--conf 0.95]            Wilson interval for K successes out of N
  winrate_ci.py --n-for HALF [--p 0.5]       runs needed so the interval is +/- HALF (e.g. 0.02)
  winrate_ci.py --detect DELTA [--p0 0.5] [--power 0.8] [--arms 1|2]
                                             runs needed to detect a true shift of DELTA
  winrate_ci.py --table                      the planning table used in references/statistics.md

Rates can be given as fractions (0.02) or percentage points (2 or 2pp) for HALF/DELTA.
Standard library only (Python 3.8+). Why Wilson: the plain normal (Wald) interval
undercovers when n is small or the rate is near 0 or 1, which is exactly where
dead options (pick rate ~2%) and near-certain clears (~98%) live.
"""
import argparse
import math
import sys
from statistics import NormalDist


def z_for(conf):
    """Two-sided critical value, e.g. 0.95 -> 1.95996."""
    return NormalDist().inv_cdf(1 - (1 - conf) / 2)


def wilson(k, n, conf=0.95):
    """Wilson score interval (lo, hi) for k successes in n trials."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= k <= n:
        raise ValueError("k must be between 0 and n")
    z = z_for(conf)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def n_for_half_width(half, p=0.5, conf=0.95):
    """Smallest n whose Wilson interval at rate p has half-width <= half.

    Starts from the normal-approximation answer n = z^2 p(1-p) / half^2 and
    walks until the Wilson interval (evaluated at k = round(p n)) is narrow enough.
    """
    z = z_for(conf)
    n = max(1, int(math.ceil(z * z * p * (1 - p) / (half * half))))
    normal_n = n
    # walk down (Wilson can be slightly narrower) then up until it fits
    while n > 1:
        lo, hi = wilson(round(p * (n - 1)), n - 1, conf)
        if (hi - lo) / 2 <= half:
            n -= 1
        else:
            break
    while True:
        lo, hi = wilson(round(p * n), n, conf)
        if (hi - lo) / 2 <= half:
            return n, normal_n
        n += 1


def n_to_detect(delta, p0=0.5, power=0.8, conf=0.95, arms=1):
    """Runs needed (per arm) to detect a true change of `delta` from p0.

    arms=1: compare one measured rate against a fixed known value p0 (e.g. "is it 50%?").
    arms=2: compare two independently measured rates (baseline sim vs candidate sim).
    Normal approximation, two-sided test. Paired seeds (same seeds both arms) need fewer.
    """
    za = z_for(conf)
    zb = NormalDist().inv_cdf(power)
    p1 = min(max(p0 + delta, 1e-9), 1 - 1e-9)
    if arms == 1:
        num = za * math.sqrt(p0 * (1 - p0)) + zb * math.sqrt(p1 * (1 - p1))
        return int(math.ceil((num / delta) ** 2))
    pbar = (p0 + p1) / 2
    num = za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))
    return int(math.ceil((num / delta) ** 2))


def as_fraction(text):
    t = str(text).strip().lower().replace("pp", "").replace("%", "")
    v = float(t)
    return v / 100 if v >= 1 else v


def fmt_pct(x):
    return f"{100 * x:.1f}%"


def print_table(conf):
    print(f"# Wilson {int(conf * 100)}% intervals at an observed 50% (widest case)")
    print("| n | interval | half-width |")
    print("|---:|---|---:|")
    for n in (30, 50, 100, 200, 400, 1000, 2400, 5000, 10000):
        lo, hi = wilson(n // 2, n, conf)
        print(f"| {n:,} | {fmt_pct(lo)} - {fmt_pct(hi)} | +/-{100 * (hi - lo) / 2:.1f} pp |")
    print()
    print("# Runs needed for a target half-width")
    print("| half-width | at p=50% (Wilson) | normal approx | at p=10% (Wilson) | at p=5% (Wilson) |")
    print("|---|---:|---:|---:|---:|")
    for h in (0.05, 0.02, 0.01):
        n50, a50 = n_for_half_width(h, 0.5, conf)
        n10, _ = n_for_half_width(h, 0.10, conf)
        n5, _ = n_for_half_width(h, 0.05, conf)
        print(f"| +/-{h * 100:.0f} pp | {n50:,} | {a50:,} | {n10:,} | {n5:,} |")
    print()
    print("# Runs needed to detect a true shift from 50% (two-sided, 80% power)")
    print("| shift | one arm vs fixed 50% | per arm, baseline vs candidate |")
    print("|---|---:|---:|")
    for d in (0.10, 0.05, 0.02, 0.01):
        print(f"| {d * 100:.0f} pp | {n_to_detect(d, 0.5, 0.8, conf, 1):,} | {n_to_detect(d, 0.5, 0.8, conf, 2):,} |")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("k", nargs="?", type=int, help="successes (wins, clears, picks)")
    ap.add_argument("n", nargs="?", type=int, help="trials (games, runs, offers)")
    ap.add_argument("--conf", type=float, default=0.95, help="confidence level (default 0.95)")
    ap.add_argument("--n-for", dest="n_for", help="target half-width, e.g. 0.02 or 2pp")
    ap.add_argument("--p", type=float, default=0.5, help="expected rate for --n-for (default 0.5, the worst case)")
    ap.add_argument("--detect", help="true shift to detect, e.g. 0.02 or 2pp")
    ap.add_argument("--p0", type=float, default=0.5, help="baseline rate for --detect")
    ap.add_argument("--power", type=float, default=0.8, help="power for --detect (default 0.8)")
    ap.add_argument("--arms", type=int, choices=(1, 2), default=2,
                    help="--detect: 1 = vs a fixed value, 2 = baseline sim vs candidate sim (default)")
    ap.add_argument("--table", action="store_true", help="print the planning tables")
    args = ap.parse_args(argv)

    if args.table:
        print_table(args.conf)
        return 0
    if args.n_for:
        h = as_fraction(args.n_for)
        n, approx = n_for_half_width(h, args.p, args.conf)
        print(f"n = {n:,} for +/-{h * 100:.2f} pp at p = {args.p:.3f} ({args.conf:.0%} Wilson); "
              f"normal approximation says {approx:,}")
        return 0
    if args.detect:
        d = as_fraction(args.detect)
        n = n_to_detect(d, args.p0, args.power, args.conf, args.arms)
        what = "runs" if args.arms == 1 else "runs per arm"
        print(f"{n:,} {what} to detect {args.p0:.1%} -> {args.p0 + d:.1%} "
              f"({args.conf:.0%} two-sided, {args.power:.0%} power, arms={args.arms})")
        return 0
    if args.k is None or args.n is None:
        ap.print_help()
        return 0
    lo, hi = wilson(args.k, args.n, args.conf)
    p = args.k / args.n
    print(f"{args.k}/{args.n} = {fmt_pct(p)}  {args.conf:.0%} Wilson [{fmt_pct(lo)}, {fmt_pct(hi)}]  "
          f"half-width +/-{100 * (hi - lo) / 2:.1f} pp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
