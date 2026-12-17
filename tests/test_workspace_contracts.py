"""Contracts across workspace members: the with-users plan check over a whole plan, and contract docs written
where contracts.json says. A single repository's plan check is unchanged. Pure functions and a workspace on disk
with no engines open. Run: python tests/test_workspace_contracts.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WORK = os.path.join(ROOT, ".tmp", "workspace-contracts")

from aos import contracts as C          # noqa: E402
from aos import workspace as W          # noqa: E402
from aos.records import Records         # noqa: E402

FAILS = []


def check(label, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + label + ("" if cond else f"  {detail}"))
    if not cond:
        FAILS.append(label)


def force(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


if os.path.isdir(WORK):
    shutil.rmtree(WORK, onerror=force)
os.makedirs(WORK)

ROLES = ["backend", "ui"]
SAVE_API = {"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["ui:src/api/**"],
            "files": ["backend:src/routes/saves.ts"], "doc": "backend:records/contracts/save-api.md",
            "change": "with-users"}


def plan(items):
    """items: (key, member, files, linked keys) -> the dicts cross_plan_check takes."""
    return [{"key": k, "id": f"#{k}", "member": m, "files": f, "linked": l} for k, m, f, l in items]


# ---- (a) the cross-member plan check, pure
provider_only = plan([(0, "backend", ["src/routes/saves.ts"], []),
                      (1, "ui", ["src/other.ts"], [])])
check("a: provider change with no user item fails",
      len(C.cross_plan_check([SAVE_API], ROLES, provider_only)) == 1,
      C.cross_plan_check([SAVE_API], ROLES, provider_only))
with_user = plan([(0, "backend", ["src/routes/saves.ts"], []),
                  (1, "ui", ["src/api/saves.ts"], [])])
check("a: user-side item in ui passes", C.cross_plan_check([SAVE_API], ROLES, with_user) == [])
linked = plan([(0, "backend", ["src/routes/saves.ts"], [1]),
               (1, "ui", ["src/other.ts"], [0])])
check("a: a depends_on_external link to the user item passes", C.cross_plan_check([SAVE_API], ROLES, linked) == [])
check("a: a link recorded on one side only still passes",
      C.cross_plan_check([SAVE_API], ROLES, plan([(0, "backend", ["src/routes/saves.ts"], [1]),
                                                   (1, "ui", ["src/other.ts"], [])])) == [])
check("a: an unrelated backend change does not trip the rule",
      C.cross_plan_check([SAVE_API], ROLES, plan([(0, "backend", ["src/other.ts"], [])])) == [])
check("a: approve contracts are not checked here",
      C.cross_plan_check([dict(SAVE_API, change="approve")], ROLES, provider_only) == [])

# ---- (b) a single repository: plan_check unchanged, and the cross check agrees on a one-member plan
REPO_CONTRACT = {"name": "save-api", "kind": "api", "owner": "", "used_by": ["src/ui/**"],
                 "files": ["src/routes/saves.ts"], "doc": "", "change": "with-users"}
repo_items = [{"id": 1, "files": ["src/routes/saves.ts"]}, {"id": 2, "files": ["src/misc.ts"]}]
single = C.plan_check([REPO_CONTRACT], repo_items)
check("b: single-repository plan_check gives its one re-ask line",
      len(single) == 1 and single[0].startswith("#1 changes contract save-api"), single)
check("b: a single-repository plan with its user item passes",
      C.plan_check([REPO_CONTRACT], repo_items + [{"id": 3, "files": ["src/ui/a.ts"]}]) == [])

# ---- (c) contract docs: where each section is written
REPORT = ("Done.\n\n## Contract save-api\nThe save route now takes a list.\n\n"
          "## Contract other\nNot this one.\n")
writes = W.contract_doc_writes([SAVE_API], ROLES, REPORT)
check("c: a provider doc is placed in the provider member's records",
      len(writes) == 1 and writes[0]["where"] == "backend" and writes[0]["rel"] == "contracts/save-api.md",
      writes)
check("c: the section text is the doc text", "The save route now takes a list." in writes[0]["text"])
ws_only = W.contract_doc_writes([dict(SAVE_API, doc="records/contracts/save-api.md")], ROLES, REPORT)
check("c: a doc without a member prefix goes to the workspace's records",
      len(ws_only) == 1 and ws_only[0]["where"] == "" and ws_only[0]["rel"] == "contracts/save-api.md", ws_only)
check("c: a contract the item does not touch is skipped",
      W.contract_doc_writes([SAVE_API], ROLES, REPORT, touched=["src/ui/x.ts"]) == [])
check("c: a doc path outside records is refused",
      W.contract_doc_writes([dict(SAVE_API, doc="backend:../x.md")], ROLES, REPORT) == [])

# the workspace on disk: members are folders with a .git, contracts.json in the workspace folder
WS = os.path.join(WORK, "ws")
BACK, UI = os.path.join(WORK, "backend"), os.path.join(WORK, "ui")
for d in (WS, BACK, UI):
    os.makedirs(os.path.join(d, ".git"), exist_ok=True)
with open(os.path.join(WS, "workspace.json"), "w", encoding="utf-8") as f:
    json.dump({"name": "shop", "members": [{"path": BACK, "role": "backend"}, {"path": UI, "role": "ui"}]}, f)
with open(os.path.join(WS, "contracts.json"), "w", encoding="utf-8") as f:
    json.dump([SAVE_API], f)
ws = W.Workspace(WS)
ws.engine_of = lambda role: None          # no member is open: the checks work from the plans alone

ws_items = [{"title": "save route", "member": "backend", "files": ["src/routes/saves.ts"]},
            {"title": "misc", "member": "ui", "files": ["src/other.ts"]}]
rows, _ = ws.read_plan(ws_items)
problems = ws._cross_problems(ws_items, rows)
check("a: workspace plan with no user item fails", len(problems) == 1, problems)
ws_items2 = ws_items + [{"title": "save ui", "member": "ui", "files": ["src/api/saves.ts"]}]
rows2, _ = ws.read_plan(ws_items2)
check("a: workspace plan with a user item passes", ws._cross_problems(ws_items2, rows2) == [])
ws_items3 = [{"title": "save route", "member": "backend", "files": ["src/routes/saves.ts"],
              "depends_on_external": [{"member": "ui", "item": "save ui"}]},
             {"title": "save ui", "member": "ui", "files": ["src/other.ts"]}]
rows3, _ = ws.read_plan(ws_items3)
check("a: workspace plan with an external link passes", ws._cross_problems(ws_items3, rows3) == [],
      ws._cross_problems(ws_items3, rows3))

# the member records the docs are written into
records = {}
for role, aos in (("backend", os.path.join(BACK, ".aos")), ("ui", os.path.join(UI, ".aos"))):
    records[role] = Records(aos).ensure()


class FakeEngine:
    def __init__(self, role):
        self.records = records[role]
        self.records_on = lambda: True


ws.engine_of = lambda role: FakeEngine(role) if role in records else None
done = ws.contract_docs_after_merge("backend", 7, REPORT)
check("c: the provider doc is written in the backend member's records",
      os.path.isfile(os.path.join(BACK, ".aos", "records", "contracts", "save-api.md")), done)
check("c: the ui member's records are untouched",
      not os.path.exists(os.path.join(UI, ".aos", "records", "contracts", "save-api.md")))
check("c: the workspace's own records are not written for a member doc",
      not os.path.exists(os.path.join(WS, "records", "contracts", "save-api.md")))
check("c: the write reports what it wrote", done.get("written") == ["save-api"], done)

print("FAILED: " + ", ".join(FAILS) if FAILS else "all checks passed")
sys.exit(1 if FAILS else 0)
