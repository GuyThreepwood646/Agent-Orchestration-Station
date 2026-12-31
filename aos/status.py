"""Work item statuses: the names the code groups them by, and the status changes AOS expects.

A group is a tuple of statuses that one part of the code asks about together. Groups that look alike but differ
stay separate, because each one answers a different question. The modules that used to define them import the
names from here, so old imports keep working.
"""

# Items that hold their files: running, or waiting on a step that still holds them.
ACTIVE_ITEM = ("running", "review", "ready", "merging", "needs_input", "waiting_vgac", "held")
# Work waiting to start or going, plus failed work still waiting on the user. A plan must not duplicate these.
# Reports, no_changes and settled items stay out of the plan brief.
IN_FLIGHT = ("queued", "proposed") + ACTIVE_ITEM + ("failed", "conflict", "test_failed")
# Statuses with nothing left to do. failed, conflict and test_failed are final but wait on you.
SETTLED_ITEM = ("merged", "applied", "cancelled", "reported", "no_changes", "sent_back", "retried")
# Items that wait for the user to answer, retry or drop them. A consult about one stays in view.
WAITS_ON_YOU = ("needs_input", "failed", "conflict", "test_failed")
# Statuses an item does not leave by itself. The store stamps their end time.
FINAL_ITEM = ("merged", "applied", "cancelled", "reported", "failed", "no_changes", "conflict", "test_failed", "sent_back",
              "retried")
# What lets the items that wait on an item start: it, or a later attempt at it, merged, gave its report, or
# found its work already on the base branch (no_changes is only set when the session said ALREADY DONE).
DEP_DONE = ("merged", "applied", "reported", "no_changes")
# Of those, the ones that hold up what waits on them as if they had failed: they followed their if_blocked and left
# conditions of the pass mark open (work_items.undelivered says why).
DELIVERED = f"status IN {DEP_DONE} AND undelivered=''"
# A survey item that is still open: the map of a workspace is not built yet.
OPEN_STATUSES = ("queued", "proposed", "running", "needs_input", "failed")
# Done for the contract check: the item's work is in, or it was dropped on purpose. sent_back is not in it.
SETTLED = ("merged", "applied", "reported", "no_changes", "cancelled")



def gave_up(item):
    """Whether item is finished but could not be done: what waits on it does not have its work."""
    return bool(item and item["undelivered"] and item["status"] in DEP_DONE)


# Items that move on by themselves. Failed items and questions left for the user do not.
PROGRESSING = ("queued", "proposed", "running", "review", "ready", "merging", "waiting_vgac")
# Landed work for the optimizer: merged, or a report that counts as a result.
MERGED = ("merged", "reported")
# A dependency in another workspace member may start once it is accepted by review (not merged yet).
ACCEPTED = ("ready", "merging", "held") + DEP_DONE
# Accepted, and its change may still be in its worktree.
UNMERGED = ("ready", "merging", "held")
# Statuses of an item whose work is done or being merged: a plan cannot replace it.
REPLACE_KEEP = ("merged", "applied", "reported", "merging", "held")

# Statuses a cancel can start from: anything in flight except a batch that is merging the item now.
_CANCELLABLE = tuple(s for s in IN_FLIGHT if s != "merging")

# The status changes AOS makes on purpose, as {to: (from, ...)}. Each entry names the code that makes the change.
# Store.update checks every change of an item's status against this table. A change that is not listed is still
# saved, and it is logged once for each (from, to) pair. Inserts are not checked: a new item starts as queued or
# proposed.
EXPECTED_CHANGES = {
    # approve, approve_all and a survey's own queueing (proposed); a question answered or a requeue (needs_input);
    # a session that could not run and is handed back (running); a VGAC wait lifted (waiting_vgac)
    "queued": ("proposed", "needs_input", "running", "waiting_vgac"),
    # a plan's status choice when auto-approve is off (queued, from a repeated plan)
    "proposed": ("queued",),
    # start_session and _start_session_run: the session takes the item
    "running": ("queued",),
    # a session that ends for review (running); a batch blocked on protected files (ready); a consult
    # that restores files (needs_input); a held item sent back to review after its change set was reverted (held)
    "review": ("running", "ready", "needs_input", "held"),
    # a session with no review, or review accepted (running, review); the orchestrator accepts a stuck
    # review (needs_input); a batch's protected-file block lifted (merging)
    "ready": ("running", "review", "needs_input", "merging"),
    # _run_batch takes ready items into a batch
    "merging": ("ready",),
    # the session asks you (running); a consult asks you (any item in flight, or one a review sent back)
    "needs_input": ("running", "sent_back") + _CANCELLABLE,
    # the session starts VGAC builds and waits on them (running)
    "waiting_vgac": ("running",),
    # a batch leaves the item held (merging)
    "held": ("merging",),
    # a batch finds merge conflicts (merging); a change set finds them (held)
    "conflict": ("merging", "held"),
    # a batch's tests fail (merging); a change set's tests fail (held)
    "test_failed": ("merging", "held"),
    # a batch merges the item (merging); a change set merges it (held); the checkout's applied item is marked
    # done (applied)
    "merged": ("merging", "held", "applied"),
    # a batch applies the item to your checkout (merging); a change set does (held)
    "applied": ("merging", "held"),
    # cancel by you (any status but merging), a split, a consult's drop, a stopped session (in flight, not merging);
    # you cancel a finished-as-no-change, sent back or superseded attempt (no_changes, sent_back, retried)
    "cancelled": _CANCELLABLE + ("no_changes", "sent_back", "retried"),
    # a survey report is given (running)
    "reported": ("running",),
    # the session says ALREADY DONE (running)
    "no_changes": ("running",),
    # a review sends the item back (running, review); the asset check sends a reported vgac item back (reported)
    "sent_back": ("running", "review", "reported"),
    # the next attempt replaces it (failed, no_changes, conflict, test_failed, needs_input, review); you retry a
    # reported item (reported)
    "retried": ("failed", "no_changes", "conflict", "test_failed", "needs_input", "review", "reported"),
    # a session fails to start, to finish or to pass its guard (running)
    "failed": ("running",),
}
