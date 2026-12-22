"""Project documents (aos/projectdocs.py): the list and its checks, sections found by heading, who gets which
text (planner, worker, report, reviewer, goal check), the survey's suggestions and the UI guide offer. Uses the
scene and fake agents of test_survey_wiring.py.
Run: python tests/test_project_docs.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import projectdocs as pd, survey  # noqa: E402
from test_survey_wiring import Scene, sh, wait  # noqa: E402

PRD = """# Shop
PRODUCT-START

## 1. Checkout
R-12: pay by card. CHECKOUT-TEXT
```
# not a heading
```
### Refunds
REFUND-TEXT

## 2. Search
SEARCH-TEXT
"""
GUIDE = "# UI guide\n\n## Tokens\nTOKENS-TEXT\n"


def refused(fn, *a):
    try:
        fn(*a)
    except ValueError as e:
        return str(e)
    raise AssertionError(f"{a} was accepted")


def put(repo, path, text):
    full = os.path.join(repo, *path.split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, "w", encoding="utf-8", newline="\n").write(text)


def case_functions():
    for bad in ("", "/etc/passwd", "C:/x.md", "../x.md", "docs/../../x.md", "docs/*.md", "a\nb.md"):
        assert pd.clean_path(bad) == "", bad
    assert pd.clean_path(".\\docs\\prd.md") == "docs/prd.md"
    warn = []
    got = pd.entries([{"path": "a.md", "kind": "look"}, {"path": "A.md", "kind": "look"}, {"path": "b.md", "kind": ["x"]},
                      "x", {"path": "c.md", "kind": "decisions", "give": "loud"}], warn)
    assert [g["path"] for g in got] == ["a.md", "c.md"] and len(warn) == 4, (got, warn)
    assert got[0]["judge"] is True and got[1]["judge"] is False and got[1]["give"] == ""
    title, body = pd.section(PRD, "checkout")
    assert title == "1. Checkout" and "CHECKOUT-TEXT" in body and "REFUND-TEXT" in body and "SEARCH-TEXT" not in body
    assert "not a heading" not in [h[1] for h in pd.headings(PRD)], "a # line in a code block is not a heading"
    assert pd.section(PRD, "refund")[0] == "Refunds" and pd.section(PRD, "nothing") == ("", "")
    print("OK (1) paths, entries and sections")


def case_list_and_briefs():
    s = Scene("pd_briefs")
    e = s.e
    d = e.cfg.data
    d["task_types"]["visual-check"] = dict(copy.deepcopy(d["task_types"]["t"]), produces="report")
    e.cfg.update(d)
    plain = {t: e.docs_parts({"id": 0, "parent_id": None, "task_type": t}, "build") for t in ("t", "ui")}
    assert plain == {"t": ("", ""), "ui": ("", "")} and e.docs_plan_text() == "" and e.docs_check_text() == ""
    assert '"docs"' not in e._plan_body("x"), "a project with no documents pays nothing"
    put(s.repo, "docs/prd.md", PRD)
    put(s.repo, "docs/ui-guide.md", GUIDE)
    sh(s.repo, "add", "-A")
    sh(s.repo, "commit", "-qm", "docs")
    e.project_doc_set({"path": "docs/prd.md", "kind": "product", "types": ["ui"]})
    e.project_doc_set({"path": "docs/ui-guide.md", "kind": "look"})
    assert "already listed" in refused(e.project_doc_set, {"path": "docs/prd.md", "kind": "look"})
    assert "unknown task type" in refused(e.project_doc_set, {"path": "x.md", "kind": "look", "types": ["nope"]})
    refused(e.project_doc_set, {"path": "../x.md", "kind": "look"})
    refused(e.project_doc_remove, "docs/none.md")

    plan = e._plan_body("add things")
    assert "docs/prd.md (product)" in plan and "1. Checkout; Refunds; 2. Search" in plan and "PRODUCT-START" in plan
    assert '"docs"' in plan and "also claims docs/ui-guide.md" in plan and "TOKENS-TEXT" not in plan
    assert "docs/prd.md" in e.docs_check_text() and "ui-guide" not in e.docs_check_text()

    def item(title, tt, files, docs):
        i = e._plan_item({"title": title, "task_type": tt, "files": files, "pass_mark": "it is done as asked",
                          "docs": docs}, 0, {})
        e.store.update("work_items", i, status="queued")
        return i
    ui = item("add fa", "ui", ["a.py"], ["docs/prd.md#Checkout", "docs/gone.md#X", "docs/prd.md#Nowhere"])
    t = item("add fb", "t", ["b.py"], [])
    assert e.item_docs(e.store.get("work_items", ui)) == ["docs/prd.md#Checkout", "docs/prd.md#Nowhere"]
    for i in (ui, t):
        wait(e, lambda i=i: e.store.get("work_items", i)["status"] == "ready")
    work = {k: next(b for b in s.briefs("work") if k in b) for k in ("add fa", "add fb")}
    a = work["add fa"]
    assert "TOKENS-TEXT" in a and "CHECKOUT-TEXT" in a and "SEARCH-TEXT" not in a and '"Nowhere"' in a, a[-3000:]
    assert a.index("TOKENS-TEXT") < a.index("CHECKOUT-TEXT") < a.index("## Work item #"), "the shared text comes first"
    assert "Project documents" not in work["add fb"] and "docs/prd.md" not in work["add fb"], "no document, no line"
    rev = {k: next(b for b in s.briefs("review") if k in b) for k in ("add fa", "add fb")}
    assert "## Judge against these" in rev["add fa"] and "CHECKOUT-TEXT" in rev["add fa"] and "TOKENS-TEXT" in rev["add fa"]
    assert "Judge against these" not in rev["add fb"]
    child = e.create_item("again", task_type="ui", parent_id=ui, status="proposed")
    assert "CHECKOUT-TEXT" in e.docs_parts(e.store.get("work_items", child), "build")[1], "a later attempt keeps them"
    vc = e.store.get("work_items", e.create_item("look", task_type="visual-check", status="proposed"))
    assert e.docs_parts(vc, "report")[0].startswith("## Judge against these project documents")

    # Long documents are cut, and the parts of one brief stay under the total.
    put(s.repo, "docs/ui-guide.md", GUIDE + "x y z\n" * 9000)
    shared, _ = e.docs_parts(vc, "report")
    assert len(shared) < pd.WHOLE_LIMIT + 600 and "read the rest in docs/ui-guide.md" in shared
    e.project_doc_set({"path": "docs/prd.md", "kind": "product", "judge": False}, "docs/prd.md")
    assert "CHECKOUT-TEXT" not in "".join(e.docs_parts(e.store.get("work_items", ui), "judge")), "judge off"
    # A Unity game's brief and bible keep their own settings.
    was = e.packs_active
    e.packs_active = lambda *a, **k: ["software", "game-unity"]
    assert "design_brief" in refused(e.project_doc_set, {"path": "docs/design-brief.md", "kind": "product"})
    assert [g["setting"] for g in e.project_docs_status()["game"]] == ["design_brief", "art_bible"]
    e.packs_active = was
    # A missing file gives nothing, and Settings says so.
    os.remove(os.path.join(s.repo, "docs", "ui-guide.md"))
    assert e.docs_parts(vc, "report")[0] == ""
    assert [x["exists"] for x in e.state()["project_docs"]["items"]] == [True, False]
    print("OK (2) plan, worker, report, reviewer and goal check get their documents; other types get nothing")


def case_plan_again():
    """A conversation that has planned before is told of the documents only when they changed."""
    s = Scene("pd_again")
    e = s.e
    put(s.repo, "docs/prd.md", PRD)
    before = e._plan_snapshot()["docs"]
    e.project_doc_set({"path": "docs/prd.md", "kind": "product"})
    after = e._plan_snapshot()["docs"]
    assert before != after == e._plan_snapshot()["docs"]
    put(s.repo, "docs/prd.md", PRD + "\n## 3. Export\n")
    assert e._plan_snapshot()["docs"] != after
    print("OK (3) a later plan notices new and changed documents")


def case_survey_and_guide():
    text = open(os.path.join(HERE, "fake_survey_agent.py"), encoding="utf-8").read().split('GOOD = """')[1].split('"""')[0]
    parsed = survey.parse(text)
    assert parsed["settings"]["project_docs"] == [] and not parsed["warnings"], "an older survey has no such key"
    text = text.replace('"copy_files"', '"project_docs": [{"path": "docs/prd.md", "kind": "product", "about": "x"},'
                        '{"path": "docs/no.md", "kind": "look"}, {"path": "docs/GUIDE.md", "kind": "architecture"}], "copy_files"')
    s = Scene("pd_survey")
    e = s.e
    put(s.repo, "docs/prd.md", PRD)
    put(s.repo, "docs/GUIDE.md", "# Guide\n")
    os.makedirs(os.path.dirname(s.project_md()), exist_ok=True)
    open(s.project_md(), "w", encoding="utf-8").write(text)
    e.store.kv_set("survey:settings", json.dumps(survey.parse(text)["settings"]))
    got = next(x for x in e.survey_settings_diff() if x["key"] == "project_docs")
    assert [x["path"] for x in got["set"]] == ["docs/prd.md", "docs/GUIDE.md"], "only files that exist are suggested"
    assert "docs/GUIDE.md" in e.survey_brief_text("t")
    e.survey_settings_apply()
    assert [x["path"] for x in e.project_docs()] == ["docs/prd.md", "docs/GUIDE.md"]
    assert not [x for x in e.survey_settings_diff() if x["key"] == "project_docs"]
    e.project_doc_set({"path": "docs/GUIDE.md", "kind": "architecture", "types": ["t"]}, "docs/GUIDE.md")
    assert "docs/GUIDE.md" not in e.survey_brief_text("t"), "listed once, not twice"

    assert not s.cards("ui_guide"), "not a web project"
    e.set_packs(["web"])
    card, = s.cards("ui_guide")
    assert [a["label"] for a in card["acts"]] == ["Write it", "Not now"] and card["act"] and card["decline"]
    e.ui_guide_dismiss()
    assert not s.cards("ui_guide")
    e.store.kv_set("project_docs:guide_hidden", "")
    e.paused = True
    r = e.ui_guide_run()
    item = e.store.get("work_items", r["id"])
    assert item["files"] == ["docs/ui-guide.md"] and item["task_type"] == "ui" and not s.cards("ui_guide")
    refused(e.ui_guide_run)
    print("OK (4) survey suggestions are applied once; the UI guide offer, Not now and Write it")


if __name__ == "__main__":
    case_functions()
    case_list_and_briefs()
    case_plan_again()
    case_survey_and_guide()
    print("ALL OK")
    sys.stdout.flush()
    os._exit(0)
