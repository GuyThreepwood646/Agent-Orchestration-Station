"""What each Needs you card asks of the user, which decides whether a button may be highlighted.

  decision  two or more real answers, and the facts to choose between them are in the records or the code. Nothing is
            highlighted by default: a fixed highlight points at the same button whatever the facts are.
            Advice never decides: the user presses, plan approval included.
  owner     only the user can say: trust, permission, contracts, taste, money, their own setup. Never highlighted, and
            never advised on.
  simple    one obvious next step, so its main button is highlighted.

Every kind of card is listed here with its reason; tests/test_advice.py fails when a new one is not. A kind that is
missing all the same counts as owner, so that nothing is highlighted by accident."""

import re

DECISION, OWNER, SIMPLE = "decision", "owner", "simple"

KINDS = {
    # ---- decisions
    "wizard_affected": (DECISION, "whether the listed work is really out of date is in the items and the plan"),
    "wizard_drift": (DECISION, "whether a change to a plan document should stay is in its diff and who made it"),
    "wizard_matter": (DECISION, "whether an assumption holds, or still applies, is in the plan and the build"),
    "goal_aside": (DECISION, "what is left of the goal, and whether another goal covers it, is in the records"),
    "goal_offer": (DECISION, "whether the listed work is still wanted is in the goal and the plan"),
    "goal_unmet": (DECISION, "what is missing is in the goal check's report"),
    "goal_run": (DECISION, "why the run stopped, and whether going on would help, is in its waves"),
    "item_question": (DECISION, "the code and the plan bear on most questions an agent asks"),
    "orchestrator_questions": (DECISION, "the plan and earlier answers bear on most questions before a plan"),
    "proposed": (DECISION, "whether the plan does what was asked is in the goal and the approved documents"),
    "item_failed": (DECISION, "whether another attempt can succeed is in the attempts so far"),
    "review_stuck": (DECISION, "whether the reviewer's objection holds is in the review and the change"),
    "blocked_dependency": (DECISION, "whether the item still needs the dead one is in both briefs"),
    "dropped_dependency": (DECISION, "whether the waiting items still need the cancelled one is in their briefs"),
    "records_proposal": (DECISION, "whether the rule is true and new is in the records"),
    "records_batch": (DECISION, "whether the rules are true and new is in the records"),
    "kept_rules": (DECISION, "whether another project's rule fits this one is in this project"),
    "upkeep_result": (DECISION, "whether the finding is worth an item is in the check's result"),
    "vgac_unclaimed": (DECISION, "whether the files belong to the game is in the game"),
    "batch_held": (DECISION, "whether the uncommitted changes are finished work is in their diff"),
    "checkout_off_base": (DECISION, "whether the branch's own commits are ready to merge is in those commits"),
    # ---- only the user
    "trust": (OWNER, "trust: the repository's settings run commands"),
    "command_blocked": (OWNER, "permission for a command, a GPU or a service"),
    "protect_blocked": (OWNER, "protected files take effect once merged"),
    "no_tests": (OWNER, "accepting that work merges untested is a risk only the user can take"),
    "setup": (OWNER, "project setup changes the commands that test every merge, or accepts merging untested"),
    "survey_settings": (OWNER, "the settings can hold commands AOS then runs"),
    "cannot_meet": (OWNER, "letting an item start that cannot be met is the user's own call"),
    "contract_approve": (OWNER, "a change to an agreed contract"),
    "contract_candidates": (OWNER, "what counts as a contract"),
    "ws_candidates": (OWNER, "what counts as a contract between projects"),
    "readback": (OWNER, "whether the new orchestrator understood the user"),
    "owner_rate": (OWNER, "a person's rating"),
    "fun_genre": (OWNER, "taste: what kind of game it is meant to be"),
    "fun_criteria": (OWNER, "taste: what the game is judged by"),
    "fun_correct": (OWNER, "changes how the user's own ratings are used"),
    "wizard_spend": (OWNER, "money"),
    "remote_push": (OWNER, "publishes work outside this PC"),
    "ws_push": (OWNER, "publishes work outside this PC"),
    "packs": (OWNER, "what the user wants AOS to use"),
    "chapter_mode": (OWNER, "how the user likes to work"),
    "optimizer_suggestion": (OWNER, "the user chooses models and settings"),
    "model_trial_offer": (OWNER, "the user chooses models"),
    "codex_unguarded": (OWNER, "the user chooses models, and what may run unguarded"),
    # ---- one obvious next step
    "signed_out": (SIMPLE, "sign in"),
    "jira_auth": (SIMPLE, "fix the sign-in in Settings"),
    "requirement": (SIMPLE, "install it and check again"),
    "provider_missing": (SIMPLE, "install it, or change it in Settings"),
    "effort_unset": (SIMPLE, "set it in Settings"),
    "guard_old_claude": (SIMPLE, "update it"),
    "ollama_context": (SIMPLE, "set it and try again"),
    "remote_failed": (SIMPLE, "try again"),
    "remote_sync_hold": (SIMPLE, "settle it in git and check again"),
    "plan_failed": (SIMPLE, "try again"),
    "wizard_launch": (SIMPLE, "try again"),
    "local_held": (SIMPLE, "clear the way and try again"),
    "ws_landing": (SIMPLE, "try again"),
    "batch_untracked": (SIMPLE, "clear them: the same files are in the merge, and the others are stashed"),
    "vgac_commit": (SIMPLE, "commit the files the item made"),
    "vgac_held": (SIMPLE, "look at it in VGAC"),
    "usage_limit": (SIMPLE, "wait: it carries on by itself"),
    "guard_missing": (SIMPLE, "fix the CLI and try again"),
    "idle_stopped": (SIMPLE, "ask again"),
    "chapter_ask": (SIMPLE, "a fresh orchestrator for new work"),
    "survey_first": (SIMPLE, "an offer"),
    "survey_stale": (SIMPLE, "an offer"),
    "ui_guide": (SIMPLE, "an offer"),
    "ws_map": (SIMPLE, "an offer"),
    "rules_review": (SIMPLE, "an offer"),
    "optimizer_offer": (SIMPLE, "an offer"),
    "unity_check": (SIMPLE, "an offer"),
    "wizard_draft": (SIMPLE, "read it"),
    "wizard_reply": (SIMPLE, "read it"),
    "wizard_epic": (SIMPLE, "go on with the plan"),
}


# What the options of a decision card do: {kind: [(id, label, what it cancels or loses, do(engine, card))]}. The page,
# the phone and Telegram all act through act(). do is None where the user has to write or change something first: the
# page opens that form. What is lost comes from here, never from an adviser, and is always shown.
_goal = lambda action: lambda e, c: e.goal_run_action(action, c.get("check"))  # noqa: E731
_item = lambda action: lambda e, c: e.item_action(c["item"], action)  # noqa: E731
_NO_UNDO = "It cannot be undone."
_FIXED = {
    "goal_aside": [("carry", "Carry on after the new goal", "", _goal("carry_aside")),
                   ("drop", "Drop it", "What is left of the goal is no longer planned. " + _NO_UNDO, _goal("drop_aside"))],
    "goal_unmet": [("another", "Plan another wave", "", _goal("another")),
                   ("accept", "Accept as it is", "What the check found missing is no longer planned.", _goal("accept"))],
    "goal_run": [("resume", "Carry on", "", _goal("resume")),
                 ("dismiss", "Dismiss", "The run stays stopped, and what is left is not planned.", _goal("dismiss"))],
    "item_failed": [("requeue", "Retry", "", _item("requeue")),
                    ("start_clean", "Start clean", "The new attempt does not use the work so far.", _item("start_clean")),
                    ("cancel", "Cancel the item", "Items that wait for it cannot start.", _item("cancel"))],
    "review_stuck": [("accept", "Accept", "The reviewer is overruled, and the work can merge.", _item("accept")),
                     ("send_back", "Send back", "", None),
                     ("rereview", "Review again", "", _item("rereview"))],
    "blocked_dependency": [("retry", "Retry the dependency", "", lambda e, c: e.item_action(c["dead"], "requeue")),
                           ("edit", "Edit", "", None),
                           ("cancel", "Cancel", "Items that wait for it cannot start.", _item("cancel"))],
    "dropped_dependency": [("plan", "Plan the follow-up", "", lambda e, c: e.dropped_dep_plan(c["dead"])),
                           ("drop", "Drop the dependency", "The waiting items start without it.",
                            lambda e, c: e.dropped_dep_drop(c["dead"]))],
    "proposed": [("approve", "Approve all", "", lambda e, c: e.approve_all([int(i) for i in c["key"][1:].split(",")])),
                 ("look", "Look at them first", "", None)],
    "records_proposal": [("approve", "Approve", "", lambda e, c: e.decide_proposal(c["proposal"], True, keep=c.get("keep", False))),
                         ("trim", "Trim and approve", "", lambda e, c: e.trim_proposal(c["proposal"])),
                         ("reject", "Reject", "The proposal is gone. " + _NO_UNDO, lambda e, c: e.decide_proposal(c["proposal"], False))],
    "kept_rules": [("adopt", "Adopt", "", lambda e, c: e.decide_kept(True, c["keys"])),
                   ("no", "Not now", "", lambda e, c: e.decide_kept(False, c["keys"]))],
    "upkeep_result": [("plan", "Plan this", "", lambda e, c: e.upkeep_answer(c["check"], "plan")),
                      ("no", "Not now", "", lambda e, c: e.upkeep_answer(c["check"], "decline"))],
    "batch_held": [("commit", "Commit them", "", lambda e, c: e.settle_checkout("commit")),
                   ("stash", "Stash them", "The changes leave the checkout; git keeps them in its stash.",
                    lambda e, c: e.settle_checkout("stash"))],
    "wizard_drift": [("take", "Take the change in", "The approved text is replaced.", lambda e, c: e.wizard_epic(c["path"], "take")),
                     ("restore", "Put the approved one back", "The change is taken out of the document.",
                      lambda e, c: e.wizard_epic(c["path"], "restore"))],
}
_LOSES = {("wizard_affected", "apply_all"): "The items under Replace are cancelled and new ones made.",
          ("wizard_matter", "drop"): "It is not asked again."}
_MATTER = {"assume": "assumed", "drop": "dropped"}


_ANSWER = re.compile(r"^\W*OPTION:[\s*_]*(.+?)[\s*_]*$", re.M | re.I)


def answers(text):
    """(the question, [its answers]): whoever asked a choice puts each answer on a line of its own, "OPTION: ...". Anything
    but 2 to 5 different short ones leaves the question as it was, to be answered in words."""
    found = list(dict.fromkeys(" ".join(a.split()) for a in _ANSWER.findall(str(text or ""))))
    if not 2 <= len(found) <= 5 or any(len(a) > 300 for a in found):
        return text, []
    return _ANSWER.sub("", text).strip(), found


def _asked(card):
    """The one question a card asks; several at once are answered in words."""
    qs = [card.get("question")] if card["kind"] == "item_question" else card.get("questions") or []
    return answers(qs[0])[1] if len(qs) == 1 else []


def _chosen(question, answer):
    """What the asker gets: whoever asked wrote the answers too, so the user's choice goes back with the question."""
    q, room = " ".join(answers(question)[0].split()), 340 - len(answer)     # a longer answer counts as a pasted ticket
    return f'To the question "{q[:room] + ("..." if len(q) > room else "")}" the answer chosen is: {answer}'


def _answer_item(answer):
    def do(e, c):
        now = e.store.get("work_items", c["item"])
        if not now or now["status"] != "needs_input" or now["review"] != c["question"]:
            raise ValueError("the item no longer asks this")
        return e.item_action(c["item"], "answer", _chosen(c["question"], answer))
    return do


def _answer_plan(answer):
    def do(e, c):
        if (e.orchestrator_questions() or {}).get("questions") != c["questions"]:
            raise ValueError("the orchestrator no longer asks this")
        return e.answer_orchestrator(_chosen(c["questions"][0], answer))
    return do


def _options(card):
    kind = card["kind"]
    if sort_of(card) != DECISION:
        return []
    if kind == "item_question":
        return [(f"answer{n}", a, "", _answer_item(a)) for n, a in enumerate(_asked(card), 1)]
    if kind == "orchestrator_questions":
        return [(f"answer{n}", a, "", _answer_plan(a)) for n, a in enumerate(_asked(card), 1)]
    if kind == "wizard_affected":
        return [(a["id"], a["label"], _LOSES.get((kind, a["id"]), ""),
                 lambda e, c, a=a["id"]: e.wizard_epic("affected", a)) for a in card.get("acts") or []]
    if kind == "wizard_matter":
        return [(a["id"], a["label"], _LOSES.get((kind, a["id"]), ""),
                 lambda e, c, a=a["id"]: e.matter_later(c["matter"]) if a == "later" else e.matter_set(c["matter"], _MATTER[a]))
                for a in card.get("acts") or []]
    if kind == "goal_offer":
        return [("continue", card.get("go") or "Continue as a goal run", "", _goal("continue_offer")),
                ("enough", "No, that is enough", "What the plan listed as left is not planned.", _goal("drop_offer"))]
    out = _FIXED.get(kind, [])
    if kind == "blocked_dependency" and not card.get("dead"):
        out = [o for o in out if o[0] != "retry"]
    if kind == "records_proposal":
        p = card.get("p") or {}
        if p.get("trimming") or (p.get("trim") or {}).get("text"):
            return []                             # another question by now: is the trimmed version right
        if not p.get("applies"):
            out = [o for o in out if o[0] != "approve"]
    return out


def options(card):
    """[{"id", "label", "loses", "form"}] of a decision card, or [] when its answer is not a choice between buttons."""
    return [{"id": i, "label": label, "loses": loses, "form": do is None} for i, label, loses, do in _options(card)]


def act(engine, card, option):
    """Carry out one option of a card. ValueError when the card does not have it, or it needs the user's own words."""
    do = next((o[3] for o in _options(card) if o[0] == option), "none")
    if do == "none":
        raise ValueError("the card has no such option any more; look at it again")
    if do is None:
        raise ValueError("this option needs your own words: open it on the page")
    return do(engine, card)


def sort_of(card):
    """decision, owner or simple, for one card: a few kinds say different things at different times."""
    kind = card["kind"]
    if kind == "wizard_affected" and card.get("replan") or kind == "batch_held" and not card.get("dirty") \
            or kind == "checkout_off_base" and not card.get("ahead") or kind == "goal_run" and card.get("state") == "done":
        return SIMPLE
    if kind == "wizard_matter" and card.get("matter_kind") == "task":
        return OWNER                              # only the user knows whether they did it
    return KINDS.get(kind, (OWNER, ""))[0]


def mark(cards):
    """The cards, each with its sort, for the page."""
    for c in cards:
        c["sort"] = sort_of(c)
    return cards
