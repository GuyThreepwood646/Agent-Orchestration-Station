"""Engine._choose_attempt decides the tier, round and reason of the next attempt from the escalation state, with
no writes. One table: retry, kept on tier, escalate after the rounds, escalate at the hard cap, infrastructure
retry, top tier with and without a user retry, and an orchestrator's tier override."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.engine import Engine  # noqa: E402

e = Engine.__new__(Engine)          # the method reads only its arguments
item = {"id": 1, "tier_reason": "first"}
MAX_R, HARD = 3, 6
# (name, tier, round, tier_override, infra, why, force, total, counted) -> (tier, round, reason prefix, exhausted)
CASES = [
    ("retry on the same tier", "cheap", 1, None, False, "review sent it back", False, 1, 1, ("cheap", 2, "retry:", False)),
    ("kept on tier when rounds were not counted", "cheap", 1, None, False, "review sent it back", False, 2, 1,
     ("cheap", 3, "retry:", False)),
    ("escalate after the counting rounds", "cheap", 1, None, False, "review sent it back", False, 3, 3,
     ("mid", 1, "escalate after 3 rounds", False)),
    ("escalate at the hard cap", "cheap", 1, None, False, "review sent it back", False, 6, 1,
     ("mid", 1, "escalate after the hard cap of 6 rounds", False)),
    ("infrastructure retry keeps tier and round", "mid", 2, None, True, "app restarted", False, 0, 0,
     ("mid", 2, "app restarted", False)),
    ("top tier used up is exhausted", "top", 1, None, False, "review sent it back", False, 3, 3, ("top", 3, "", True)),
    ("top tier user retry adds a round", "top", 1, None, False, "user retry", True, 3, 3,
     ("top", 2, "user retry on top tier", False)),
    ("orchestrator override starts at round 1", "cheap", 4, "top", False, "consult", False, 0, 0,
     ("top", 1, "orchestrator: consult", False)),
]

for name, tier, rnd, override, infra, why, force, total, counted, want in CASES:
    got = e._choose_attempt(item, tier, rnd, override, infra, why, None, force, total, counted, [], MAX_R, HARD)
    ok = got.tier == want[0] and got.round == want[1] and got.reason.startswith(want[2]) \
        and got.exhausted == want[3]
    assert ok, f"{name}: got {got}, want {want}"
kept = e._choose_attempt(item, "cheap", 1, None, False, "review", None, False, 2, 1, [], MAX_R, HARD)
assert kept.moved.startswith("kept on tier"), kept
print(f"ok: {len(CASES)} attempt choices")
