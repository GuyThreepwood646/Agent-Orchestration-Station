"""Planning documents and replies (aos/planform.py, aos/planstages.py): two worked examples, an app and a game, pass
and give their goals to the character, a broken set is caught, and a reply's tail is read."""
import isolate  # noqa: F401
import sys

from aos import planform, planstages, projectdocs

PRODUCT, ARCH, EPICS = planstages.PRODUCT, planstages.ARCHITECTURE, planstages.EPICS


def fill(doc, path, depth="standard", extra=(), **bodies):
    """The template with every section written; bodies replace a section's text, extra adds sections."""
    heads = [h[1] for h in projectdocs.headings(planstages.template_text(doc, path, depth)) if h[0] == 2]
    bodies = {k.replace("_", " ").lower(): v for k, v in bodies.items()}
    title = planstages.template_text(doc, path, depth).split("\n")[0].replace("<Name>", "Demo")
    parts = [f"## {h}\n{bodies.get(h.lower(), 'Settled for this test.')}" for h in heads]
    return "\n\n".join([title] + parts + [f"## {h}\n{b}" for h, b in extra]) + "\n"


def req(n, what, mark="it is shown after a reload of the page."):
    return f"- R-{n} {what}. Pass: {mark}"


def web():
    return {
        PRODUCT: fill(PRODUCT, "app", extra=[
            ("Week plan", "\n".join([req(1, "A week shows seven days"), req(2, "A dish can be added"),
                                     req(3, "A failed save is shown"), req(12, "A dish can be moved")])),
            ("Shopping list", req(4, "A list is made") + "\n" + req(5, "Amounts are added"))]),
        planstages.UX: fill(planstages.UX, "app", extra=[("Week screen", "Seven days.")]),
        planstages.UI_GUIDE: fill(planstages.UI_GUIDE, "app"),
        ARCH: fill(ARCH, "app", extra=[("Saving data", "Browser storage.")],
                   commands="- test: npm test\n- install: npm ci\n- dev: npm run dev -- --port {port}\n"
                            "- url: http://127.0.0.1:{port}/",
                   shared_contracts="- api | HTTP API | owner: src/server | used by: src/web | "
                                    "files: src/shared/api.ts | change: with-users"),
        EPICS: """# Demo: epics

## E1 Plan one week
Outcome: One person can fill a week with dishes and still have it after a reload.
In: week view, add, move and remove a dish, saved in this browser.
Out: shopping list, sharing, accounts.
Requirements: R-1, R-2, R-3, R-12
Read: docs/planning/product.md#Week plan; docs/planning/ux.md#Week screen; docs/planning/architecture.md#Saving data
Done when:
1. A dish added to Tuesday is on Tuesday after a reload.
2. A dish can be moved and removed with the keyboard only.
3. When saving fails, a message says so and the dish stays on screen.

## E2 Shopping list
Outcome: The week's dishes become one shopping list with amounts added up.
Requirements: R-4, R-5
"""}


def game():
    return {
        PRODUCT: fill(PRODUCT, "game", extra=[
            ("Lantern beam", "\n".join([req(1, "The keeper moves"), req(3, "The beam burns a shadow"),
                                        req(4, "The beam drains oil")])),
            ("Night waves", req(7, "A night is 90 s"))]),
        planstages.DESIGN_BRIEF: fill(planstages.DESIGN_BRIEF, "game", fun_bar="Fun bar: 7 out of 10"),
        planstages.UX: fill(planstages.UX, "game"),
        planstages.ART_BIBLE: fill(planstages.ART_BIBLE, "game"),
        ARCH: fill(ARCH, "game", extra=[("Scenes and input", "One scene.")],
                   commands="- unity: 6000.4.3f1\n- unity folder: game", shared_contracts="None yet."),
        EPICS: """# Demo: epics

## E1 Survive one night
Outcome: The player holds off shadows with the lantern for one 90 second night and wants another go.
In: keeper movement, aimed beam, oil, one shadow type, one arena, win and lose screens, restart.
Out: upgrades, story, second enemy, meta progress, final art.
Requirements: R-1, R-3, R-4, R-7
Read: docs/planning/product.md#Core loop; docs/planning/product.md#Lantern beam; docs/planning/product.md#Night waves; docs/planning/architecture.md#Scenes and input
Done when:
1. A night can be won, lost and restarted without leaving Play mode.
2. A shadow lit for 1.5 s dies; one lit for 1 s does not.
3. With no oil the beam stays off.
"""}


assert "aos.engine" not in sys.modules

WEB_GOAL = ("E1 Plan one week. One person can fill a week with dishes and still have it after a reload. In scope: week "
            "view, add, move and remove a dish, saved in this browser. Not in scope: shopping list, sharing, accounts. "
            "Plan this epic only; later epics are not part of this goal.")
GAME_GOAL = ("E1 Survive one night. The player holds off shadows with the lantern for one 90 second night and wants "
             "another go. In scope: keeper movement, aimed beam, oil, one shadow type, one arena, win and lose screens, "
             "restart. Not in scope: upgrades, story, second enemy, meta progress, final art. Plan this epic only; "
             "later epics are not part of this goal.")
assert (len(WEB_GOAL), len(GAME_GOAL)) == (271, 347)
for path, docs, want in (("app", web(), WEB_GOAL), ("game", game(), GAME_GOAL)):
    for stage in (None, "epics"):
        assert planform.check(docs, path, "standard", stage) == [], planform.check(docs, path, "standard", stage)
    first, second = planform.epics(docs[EPICS])[0], planform.epics(docs[EPICS])[-1]
    goal = planform.epic_goal(first)
    assert goal.split("\n\n")[0] == want, goal
    assert f'are in {PRODUCT}: {", ".join(first["requirements"])}.\nGive each item' in goal
    for ref in first["read"]:
        doc, name = projectdocs.split_ref(ref)
        assert projectdocs.section(docs[doc], name)[0] == name, ref
assert planform.epics(web()[EPICS])[1]["thin"]
assert planform.commands(web()[ARCH])["dev"] == "npm run dev -- --port {port}"
assert planform.commands(game()[ARCH])["unity_folder"] == "game"
assert planform.contract_lines(web()[ARCH])[0]["files"] == ["src/shared/api.ts"]


def errors(docs, path, *wanted):
    got = [f"{p['level']} {p['doc']} {p['where']}: {p['text']}" for p in planform.check(docs, path, "standard")]
    for w in wanted:
        assert any(w in g for g in got), (w, got)


bad = web()
bad[PRODUCT] = bad[PRODUCT].replace("R-2 A dish can be added. Pass:", "R-1 A dish can be added. Pass:") \
    .replace("## Measures\nSettled for this test.", "## Measures\n<!-- open -->") + "- R-9 No mark at all.\n"
bad[ARCH] = bad[ARCH].replace("- test: npm test\n", "").replace("npm ci", "npm ci && rm x") \
    .replace("- api |", "- apis |")
bad[EPICS] = bad[EPICS].replace("#Week screen", "#Week").replace("When saving fails, a message says so and", "Then")
errors(bad, "app", "R-1 is used twice", "has no pass mark", "still marked open", "no test command", "shell operator",
       "not a contract line", "#Week is not a heading", "no 'Done when:' line is a failure case", "R-2 is not in")

bad = game()
bad[PRODUCT] = bad[PRODUCT].replace("## Core loop\n", "## Loop\n") + "\n## Extra\n" + "word " * 700 + "\nTBD\n"
bad[EPICS] = bad[EPICS].replace("R-1, R-3, R-4, R-7", "R-3, R-4")
errors(bad, "game", "Core loop: the template's heading is missing", "a section holds 3000", "TBD is left",
       "R-7: in no epic", "#Core loop is not a heading")

changed = web()
changed[PRODUCT] = changed[PRODUCT].replace("R-12 ", "R-13 ")
assert any(p["text"] == "renumbered to R-13"
           for p in planform.check(changed, "app", "standard", "change", approved=web()))

# templates: every one starts open, and a quick plan leaves the longer sections out
for path in planstages.PATHS:
    for doc in planstages.TEMPLATES:
        assert planform.progress(planstages.template_text(doc, path, "standard"))["open"], doc
    for row in planstages.stage_rows(path, "quick"):
        assert planstages.instructions(row["id"], path, "quick", {"payments": "no"})
assert "Measures" not in planstages.template_text(PRODUCT, "app", "quick")
assert "Add one section per feature" in planstages.template_text(PRODUCT, "app", "quick")

# replies: a good tail, none, and a broken one
good = planform.parse_reply('Saved.\n\n```aos\n{"ask": {"question": "Where?", "options": ["a", "b"], "recommend": 1},\n'
                            ' "decided": [{"topic": "s", "text": "Browser", "by": "x"}], "matters": [], "done": true}\n```\n')
assert good["ok"] and good["done"] and good["message"] == "Saved." and good["ask"]["recommend"] == 1
assert good["decided"][0]["by"] == "assumed"
none = planform.parse_reply("Just words.")
assert none == {"message": "Just words.", "ask": None, "decided": [], "matters": [], "done": False, "ok": False}
broken = planform.parse_reply('Saved.\n\n```aos\n{"done": tru\n```')
assert not broken["ok"] and not broken["done"] and broken["message"] == "Saved."
print("ok")
