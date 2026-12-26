"""What each Needs you card asks of the user, which decides whether a button may be highlighted.

  decision  two or more real answers, and the facts to choose between them are in the records or the code. Nothing is
            highlighted by default: a fixed highlight points at the same button whatever the facts are.
  owner     only the user can say: trust, permission, contracts, approval gates, taste, money, their own setup. Never
            highlighted, and never advised on.
  simple    one obvious next step, so its main button is highlighted.

Every kind of card is listed here with its reason; tests/test_advice.py fails when a new one is not. A kind that is
missing all the same counts as owner, so that nothing is highlighted by accident."""

DECISION, OWNER, SIMPLE = "decision", "owner", "simple"

KINDS = {
    # ---- decisions
    "wizard_affected": (DECISION, "whether the listed work is really out of date is in the items and the plan"),
    "wizard_drift": (DECISION, "whether a change to a plan document should stay is in its diff and who made it"),
    "wizard_matter": (DECISION, "whether an assumption holds, or still applies, is in the plan and the build"),
    "goal_aside": (DECISION, "what is left of the goal, and whether another goal covers it, is in the records"),
    "goal_unmet": (DECISION, "what is missing is in the goal check's report"),
    "goal_run": (DECISION, "why the run stopped, and whether going on would help, is in its waves"),
    "item_question": (DECISION, "the code and the plan bear on most questions an agent asks"),
    "orchestrator_questions": (DECISION, "the plan and earlier answers bear on most questions before a plan"),
    "item_failed": (DECISION, "whether another attempt can succeed is in the attempts so far"),
    "review_stuck": (DECISION, "whether the reviewer's objection holds is in the review and the change"),
    "blocked_dependency": (DECISION, "whether the item still needs the dead one is in both briefs"),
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
    "survey_settings": (OWNER, "the settings can hold commands AOS then runs"),
    "contract_approve": (OWNER, "a change to an agreed contract"),
    "contract_candidates": (OWNER, "what counts as a contract"),
    "ws_candidates": (OWNER, "what counts as a contract between projects"),
    "proposed": (OWNER, "the approval gate for AOS's own plan"),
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
