"""Workspace totals for Reports: each open member's own Reports figures added up, with a per-member
breakdown, plus change set and integration check figures. Reads only engines that are already open (a member
that is not open is listed and left out of the totals)."""
from . import setlanding
from .deadlock import DEP_DONE

# Summed over the per task type rows of Engine.reports() (all time).
WORK = ("items", "merged", "first_try", "retried", "escalated", "dropped", "open", "attempts", "tokens",
        "wasted_tokens", "cost")
# Engine.metrics() totals for the chosen time range.
SPEND = ("sessions", "tokens", "cost", "unpriced")


def totals(ws, hours=24, now=None):
    checks = setlanding.checks(ws)
    sent = {}                       # role -> items an integration check sent back: not ordinary test failures
    for c in checks:
        if c["result"] == "integration_failed":
            for role, ids in c["items"].items():
                sent.setdefault(role, set()).update(ids)

    members, window = [], max(1, min(int(hours or 24), 24 * 120))
    for m in ws.working:
        role = ws._role(m)
        eng = ws.engine_of(role)
        row = {"role": role, "path": m["path"], "open": eng is not None}
        if eng:
            summary = eng.reports()["summary"]
            row["work"] = {k: sum(s[k] for s in summary) for k in WORK}
            metrics = eng.metrics(window, now)
            row["spend"] = {k: metrics["totals"][k] for k in SPEND}
            row["spend"]["run_s"] = sum(k["run_s"] for k in metrics["kinds"])
            failed = {r["item_id"] for r in eng.store.query(
                "SELECT item_id FROM item_status WHERE status='test_failed'")}
            row["test_failures"] = len(failed - sent.get(role, set()))
        members.append(row)

    opened = [r for r in members if r["open"]]
    total = {"work": {k: sum(r["work"][k] for r in opened) for k in WORK},
             "spend": {k: sum(r["spend"][k] for r in opened) for k in SPEND + ("run_s",)},
             "test_failures": sum(r["test_failures"] for r in opened)}

    sets = ws.change_sets()
    states = [{r["status"] for r in rows} for rows in sets.values()]
    runs = [c for c in checks if c["result"] in ("passed", "integration_failed")]
    failed = sum(c["result"] == "integration_failed" for c in runs)
    return {"name": ws.name, "hours": window, "members": members, "total": total,
            "sets": {"total": len(sets), "landed": sum(s <= set(DEP_DONE) for s in states),
                     "held": sum("held" in s for s in states),
                     "sent_back": len({c["set"] for c in checks if c["result"] != "passed"})},
            "integration": {"runs": len(runs), "passed": len(runs) - failed, "failed": failed,
                            "pass_rate": (len(runs) - failed) / len(runs) if runs else None,
                            "seconds": sum(c["seconds"] for c in runs),
                            "member_tests_failed": sum(c["result"] == "tests_failed" for c in checks)}}
