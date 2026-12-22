"""Landing a change set: the parts members' batches hold (items "held") move every member's base together.

A member's batch merges and tests a set's items as usual but leaves them held (Engine._batch). Once every item of
the set is held or already landed, land() builds each member's integration worktree, runs the workspace's
integration check, and moves the members one by one. Moving several branches is not atomic: when a member cannot
move, the rest stay held and the workspace shows a card (cards(), act()). A branch already moved is never
rewritten. In Local Mode "moving" is applying the member's patch to its checkout, and the applied ones can be
reverted together.

Once a set is in every member, the members with remote.push on are pushed together (landed, push_set). Pushing
several remotes is not atomic either: a failure is kept in the set's record and shown as one card. While a set is
only partly moved, no member that already moved may push its base (hold_reason)."""
import os
import re
import subprocess
import threading
import time

from . import devserver, git_ops, wtsetup
from .deadlock import DEP_DONE

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
KEY = "landings"                  # workspace kv: {change set id: record}
SNOOZE = 24 * 3600                # how long Hold hides the card
CHECKS = "set_checks"             # workspace kv: the history of set checks, for Reports


class Failed(Exception):
    """The set itself is wrong (the integration check, or a member's tests): it goes back."""


def _records(ws):
    return ws._kv(KEY) or {}


def _record(ws, cs, rec):
    with ws.__dict__.setdefault("kv_lock", threading.Lock()):
        data = _records(ws)
        if rec is None:
            data.pop(cs, None)
        else:
            data[cs] = rec
        ws._kv(KEY, data)


def checks(ws):
    """[{"set", "at", "result": "passed"|"integration_failed"|"tests_failed", "seconds", "items": {role: [ids]}}].
    "items" are the ones a failure sent back."""
    return ws._kv(CHECKS) or []


def _log_check(ws, cs, result, seconds=0.0, items=None):
    with ws.__dict__.setdefault("kv_lock", threading.Lock()):
        ws._kv(CHECKS, (checks(ws) + [{"set": cs, "at": time.time(), "result": result, "seconds": seconds,
                                       "items": items or {}}])[-2000:])


def held_items(eng, cs):
    return eng.store.query("SELECT * FROM work_items WHERE status='held' AND change_set=? ORDER BY ready_at, id", (cs,))


def _members(ws):
    """[(role, engine)] of the working members, in the workspace's order."""
    return [(ws._role(m), ws.engine_of(ws._role(m))) for m in ws.working]


def waiting(ws):
    """Change sets that are complete and not waiting for the user, oldest id first."""
    if not ws.trusted or not ws.working or any(not e for _, e in _members(ws)):
        return []                 # a closed member's items cannot be seen: nothing lands without them
    records, out = _records(ws), []
    for cs, rows in sorted(ws.change_sets().items()):
        states = {r["status"] for r in rows}
        if "held" in states and states <= {"held", *DEP_DONE} and cs not in records_blocked(records):
            out.append(cs)
    return out


def records_blocked(records):
    return {cs for cs, r in records.items() if r.get("state") in ("blocked", "snoozed")}


def kick(ws):
    """advance() on its own thread when a set waits for it (the engine's tick: after a restart or a busy member)."""
    lock = ws.__dict__.setdefault("land_lock", threading.Lock())
    if not lock.locked() and waiting(ws):
        threading.Thread(target=advance, args=(ws,), daemon=True).start()


def advance(ws):
    """Land every change set that is ready for it. Safe to call at any time."""
    lock = ws.__dict__.setdefault("land_lock", threading.Lock())
    if not lock.acquire(blocking=False):
        return
    try:
        tried = set()
        while True:
            cs = next((c for c in waiting(ws) if c not in tried), None)
            if not cs:
                return
            tried.add(cs)
            land(ws, cs)
    finally:
        lock.release()


def land(ws, cs):
    """Check one complete set and move its members. False when a member is busy (tried again later)."""
    members = dict(_members(ws))
    if any(e._draining for e in members.values()):
        return False
    locked = []
    for eng in members.values():
        if not eng.batch_lock.acquire(blocking=False):
            for e in locked:
                e.batch_lock.release()
            return False
        locked.append(eng)
    done = []
    try:
        with _critical(members.values()):
            done = _land(ws, cs, members)
    except Exception as e:                                      # noqa: BLE001
        _block(ws, cs, members, str(e))
    finally:
        for eng in locked:
            eng.batch_lock.release()
    if done:
        landed(ws, cs, done)
    return True


def landed(ws, cs, engines):
    """Called once, with no batch lock held, when a set is in every member: engines are those whose base it
    moved (on this attempt or an earlier partial one). Those with push on are pushed together: at once when all
    of them say auto, else after one card for the set."""
    on, skipped = [], []
    for eng in engines:
        eng._rstat = None
        (on if eng.remote_eff()[1] != "off" else skipped).append(eng)
    if not on:
        return
    push = {"roles": [e.workspace_role() for e in on], "skipped": [e.workspace_role() for e in skipped],
            "pushed": {}, "failed": "", "error": "", "at": time.time()}
    if skipped:
        on[0].log("batch", f"change set {cs}: not pushed, push is off: {', '.join(push['skipped'])}")
    auto = all(e.remote_eff()[1] == "auto" for e in on)
    broken = next((e for e in on if e.remote_fail()), None) if auto else None
    if broken:                                   # a failed push is never retried by itself
        push.update(failed=broken.workspace_role(), error="an earlier push failed: " + broken.remote_fail()["message"])
    _record(ws, cs, {"push": push})
    if auto and not broken:
        try:
            push_set(ws, cs)
        except Exception as e:                                  # noqa: BLE001
            on[0].log("batch", f"change set {cs}: push not done: {e}"[:300])


# ---------------------------------------------------------------- pushing a set
def hold_reason(ws, role):
    """Why this member's base may not be pushed now: it holds commits of a set that is only partly moved."""
    for cs, rec in _records(ws).items():
        if role not in (rec.get("moved") or {}) and role not in (rec.get("moving") or []):
            continue
        rows = ws.change_sets().get(cs, [])
        closed = [r for r, eng in _members(ws) if not eng]
        behind = sorted({r["member"] for r in rows if r["status"] not in DEP_DONE}) or closed
        if behind:                                               # else it is all in, or was given up
            return (f"change set {cs} is only partly landed (waiting for {', '.join(behind)}), so its commits "
                    "are not pushed alone")
    return ""


def _unpushed(rec):
    """The roles a set's push still has to reach."""
    push = None if rec.get("state") else rec.get("push")
    return [r for r in push["roles"] if r not in push["pushed"]] if push else []


def covered(ws, role):
    """True while a set's own push (or its card) speaks for this member."""
    return any(role in _unpushed(rec) for rec in _records(ws).values())


def _has_work(eng):
    """Whether the member still has something of the set to push (an unreadable remote counts as yes)."""
    if eng.remote_eff()[1] == "off":
        return False
    st = eng.remote_status()
    return bool(st["ahead"] or st["error"])


def push_set(ws, cs):
    """Push each member of the set that is not up yet, in order; stop at the first failure. Plain pushes only."""
    with ws.__dict__.setdefault("set_push_lock", threading.Lock()):
        rec = _records(ws).get(cs) or {}
        left = _unpushed(rec)
        if not left:
            raise ValueError(f"change set {cs} has nothing waiting to be pushed")
        engines = dict(_members(ws))
        closed = [r for r in left if not engines.get(r)]
        if closed:
            raise ValueError("open these workspace members first: " + ", ".join(closed))
        push = rec["push"]
        push.update(failed="", error="")
        for role in left:
            eng = engines[role]
            eng._rstat = None
            try:
                if _has_work(eng):
                    res = eng.push_now()
                    if not res["ok"]:
                        raise ValueError(f"{res['kind']}: {res['message']}")
                if eng.remote_eff()[1] == "off":
                    push["roles"].remove(role)
                    push["skipped"].append(role)
                else:
                    push["pushed"][role] = git_ops.rev(eng.repo, eng.cfg["base_branch"])
            except Exception as e:                              # noqa: BLE001
                push.update(failed=role, error=str(e)[:600], at=time.time())
                _record(ws, cs, rec)
                eng.log("error", f"change set {cs}: push of {role} failed: {e}"[:400])
                return push
            _record(ws, cs, rec)
        _record(ws, cs, None)
        return push


def _push_card(ws, cs, rec):
    push, engines = rec["push"], dict(_members(ws))
    left = [r for r in _unpushed(rec) if not engines.get(r) or _has_work(engines[r])]
    if not left:                                                 # pushed some other way
        _record(ws, cs, None)
        return None
    failed = push["failed"]
    up = ", ".join(f"{r} ({v[:10]})" for r, v in push["pushed"].items())
    text = (f"Change set {cs} landed, but pushing {failed} failed. Pushed: {up or 'none'}. Not pushed: "
            f"{', '.join(left)}. {push['error']}" if failed else
            f"Change set {cs} landed. Push it: {', '.join(left)}.")
    if push["skipped"]:
        text += f" Push is off for {', '.join(push['skipped'])}."
    return {"who": "workspace " + ws.name, "member": "", "key": f"setpush-{cs}-{int(push['at'])}",
            "kind": "ws_push", "ts": push["at"], "set": cs, "state": "failed" if failed else "ask",
            "roles": left, "pushed": push["pushed"], "skipped": push["skipped"], "failed": failed,
            "error": push["error"], "text": text,
            "acts": [{"id": "retry", "label": "Retry push"} if failed else {"id": "push", "label": "Push"},
                     {"id": "dismiss", "label": "Not now"}]}


def _push_act(ws, cs, rec, what):
    if what in ("push", "retry"):
        push_set(ws, cs)
    elif what == "dismiss":
        engines = dict(_members(ws))
        for role in _unpushed(rec):
            if engines.get(role):
                engines[role].remote_dismiss()
        _record(ws, cs, None)
    else:
        raise ValueError(f"unknown action {what!r}")
    return {"set": cs, "record": _records(ws).get(cs)}


class _critical:
    """Every member's critical section, so a reload does not start in the middle of a landing."""
    def __init__(self, engines):
        self.sections = [e._critical() for e in engines]

    def __enter__(self):
        for s in self.sections:
            s.__enter__()

    def __exit__(self, *exc):
        for s in reversed(self.sections):
            s.__exit__(*exc)


def _land(ws, cs, members):
    """The members whose base holds the set once all of it has landed; else an empty value."""
    parts = {role: held_items(eng, cs) for role, eng in members.items()}
    parts = {role: items for role, items in parts.items() if items}
    if not parts:
        return
    log_path = os.path.join(ws.folder, "logs", f"set-{cs}.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    rec = _records(ws).get(cs) or {}
    rec.pop("files", None)
    integ = ws.commands
    check = bool((integ.get("test") or {}).get("command"))
    with open(log_path, "a", encoding="utf-8") as logf:
        def note(msg):
            logf.write(str(msg) + "\n")
            logf.flush()

        start = logf.tell()
        note(f"\n===== change set {cs}, {time.strftime('%Y-%m-%d %H:%M:%S')} =====")
        built = {}
        checking = None                  # when the integration check started
        try:
            for role, eng in members.items():
                if role in parts or check:
                    built[role] = _build(eng, cs, parts.get(role, []), note)
                    if built[role] is None:
                        return                      # a conflict: those items were sent back
            trees = {role: built[role]["base_tree"] for role in parts}
            if check and not (rec.get("passed") and all(rec["passed"].get(r) == t for r, t in trees.items())):
                checking = time.time()
                _integration(ws, integ, members, built, note, log_path)
                _log_check(ws, cs, "passed", time.time() - checking)
            rec["passed"] = dict(rec.get("passed") or {}, **trees) if check else {}
        except Failed as e:
            note(f"FAIL: {e}")
            with open(log_path, encoding="utf-8", errors="replace") as f:
                f.seek(start)
                tail = f.read()[-4000:]
            _send_back(cs, members, parts, str(e), tail)
            _log_check(ws, cs, "integration_failed" if checking else "tests_failed",
                       time.time() - checking if checking else 0.0,
                       {role: [i["id"] for i in items] for role, items in parts.items()})
            rec.pop("passed", None)
            _record(ws, cs, rec if rec.get("moved") else None)   # an earlier partial move still holds pushes
            return
        rec.pop("push", None)
        rec["moving"] = list(parts)              # from here a base may move before "moved" says so
        _record(ws, cs, rec)
        for role, items in parts.items():
            eng, b = members[role], built[role]
            try:
                _move(eng, items, b, rec, role, log_path, note)
            finally:
                _record(ws, cs, rec)          # what moved, and what is in the way, for the card
    _record(ws, cs, None)
    roles = list(rec.get("moved") or {})
    next(iter(members.values())).log("batch", f"change set {cs}: landed in {', '.join(roles)}")
    return [members[r] for r in roles]


def _build(eng, cs, items, note):
    """The member's integration worktree at its base plus the set's held items. None when one conflicts."""
    eng._need_trust()
    local = eng.local_mode
    blocker = eng._main_checkout_blocker()
    if blocker and items:
        raise RuntimeError(f"{eng.workspace_role()}: {blocker}")
    if not local:
        eng._sync_before_batch(note)
    base_head = git_ops.snapshot(eng.repo) if local else git_ops.rev(eng.repo, eng.cfg["base_branch"])
    wt = eng._integration_wt(base_head)
    sessions = {i["id"]: eng.store.get("sessions", i["session_id"]) for i in items}
    build, test, _ = eng._integration_ops(wt, base_head, sessions, note)
    conflicts = build(items)
    if conflicts:
        for it in conflicts:
            eng.store.update("work_items", it["id"], status="conflict", notes=f"Change set {cs}: conflict.")
            eng._free_worktree(sessions[it["id"]], keep_branch=False)
            eng._next_attempt(it, "redo after conflict",
                              f"The previous attempt (#{it['id']}) conflicted with work merged meanwhile. "
                              "Re-implement it on top of the current code.", None)
        return None
    base_tree = git_ops.rev(eng.repo, f"{base_head}^{{tree}}")
    # The member's batch tested these items on that base; on any other, its tests run again.
    if items and eng.store.kv_get(f"set_base:{cs}") != base_tree:
        note(f"{eng.workspace_role()}: the base moved since these items were tested; testing again")
        if not test(items):
            raise Failed(f"{eng.workspace_role()}'s tests failed on the current base")
        eng.store.kv_set(f"set_base:{cs}", base_tree)
        build(items)
    return {"wt": wt, "base_head": base_head, "base_tree": base_tree, "sessions": sessions, "local": local,
            "new_head": None if local else git_ops.rev(wt, "HEAD")}


def _integration(ws, integ, members, built, note, log_path):
    """Start integration.start in the integration worktrees, run integration.test, stop what was started."""
    by_name = {r.lower(): r for r in members}

    def role_of(entry):
        role = by_name.get(str(entry.get("member", "")).lower())
        if not role:
            raise RuntimeError(f"integration settings name an unknown member: {entry.get('member')!r}")
        return role

    host = next(iter(members.values()))
    dashboard = host.dashboard_port()
    taken = {dashboard, 8877}
    for eng in members.values():
        taken |= {p for e in eng.wt_registry.load().values() for p in e.get("ports", [])}
    ports = {}
    for role, eng in members.items():
        got = wtsetup.pick_ports(taken, eng.cfg["worktree_setup"]["ports"]["start"], 1)
        if not got:
            raise RuntimeError("no free port for the integration check")
        ports[role], taken = got[0], taken | set(got)

    def fill(text, role):
        def one(m):
            key = m.group(1)
            if key == "port":
                return str(ports[role])
            name, _, what = key.rpartition(".")
            if what == "port" and name.lower() in by_name:
                return str(ports[by_name[name.lower()]])
            return built[role]["wt"] if key == "worktree" else m.group(0)
        return re.sub(r"\{([\w.-]+)\}", one, str(text))

    prepared = {}

    def env_for(role, entry):
        eng, wt = members[role], built[role]["wt"]
        if role not in prepared:
            prepared[role] = eng._prepare_worktree(wt, "integration", os.path.join(eng.logs, "prep-integration.log"),
                                                   "integration")["env"] if eng._ws_active("integration") else {}
        env = {**os.environ, **prepared[role], **wtsetup.port_env([ports[role]])}
        env.update({k: fill(v, role) for k, v in (entry.get("env") or {}).items()})
        env["AOS_DASHBOARD_PORT"] = str(dashboard)
        return env

    test = integ["test"]
    starts = integ.get("start") or []
    for entry in [*starts, test]:                        # settings problems hold the set; they are not its fault
        role = role_of(entry)
        allowed, why = members[role]._test_allowed(fill(entry.get("command", ""), role), "batch")
        if not allowed:
            raise RuntimeError(f"the integration command for {role} may not run: {why}")
    servers = []
    try:
        for n, entry in enumerate(starts):
            role = role_of(entry)
            eng = members[role]
            argv = _split(fill(entry["command"], role))
            url = fill(entry.get("ready") or "http://127.0.0.1:{port}", role)
            why = devserver.vet(argv, url, ports[role], dashboard)
            if why:
                raise RuntimeError(f"the integration service for {role} may not start: {why}")
            server = devserver.DevServer(argv, built[role]["wt"], env_for(role, entry),
                                         f"{log_path[:-4]}-service{n}.log", url, ports[role])
            note(f"starting {role}: {' '.join(argv)} ({url})")
            try:
                server.start(eng.cfg["dev_server"]["start_timeout_s"])
            except wtsetup.SetupError as e:
                raise Failed(f"the {role} service did not start: {e}")
            servers.append(server)
        role = role_of(test)
        command = fill(test["command"], role)
        note(f"$ {command}   (in {role})")
        try:
            p = subprocess.run(command, shell=True, cwd=built[role]["wt"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env_for(role, test),
                               timeout=members[role].cfg["test_timeout_minutes"] * 60, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise Failed("the integration test timed out")
        note((p.stdout + p.stderr)[-20000:])
        if p.returncode != 0:
            raise Failed(f"the integration test exited {p.returncode}")
        note("PASS")
    finally:
        for server in servers:
            server.stop()


def _split(command):
    from .engine import split_command
    return split_command(command)


def _send_back(cs, members, parts, why, tail):
    for role, items in parts.items():
        eng = members[role]
        for it in items:
            s = eng.store.get("sessions", it["session_id"])
            eng.store.update("work_items", it["id"], status="test_failed", notes=f"Change set {cs}: {why}"[:500],
                             review=f"The change set failed its integration check: {why}"[:500])
            eng._next_attempt(it, "integration check failed",
                              "A previous attempt is already in your worktree. It is part of a change across several "
                              f"repositories, which failed when checked together: {why}. Fix your part. End of the "
                              "integration log:\n\n```\n" + tail + "\n```", eng._carry(s), session=s)


def _move(eng, items, b, rec, role, log_path, note):
    """Move one member: fast-forward its base (Local Mode: apply its patch), then settle its items."""
    base = eng.cfg["base_branch"]
    ids = [i["id"] for i in items]
    bid = eng.store.insert("batches", status="running", items=ids, started=time.time(), log_path=log_path)
    try:
        if b["local"]:
            build = eng._integration_ops(b["wt"], b["base_head"], b["sessions"], note)[0]
            build(items)                    # an install or a test may have touched the worktree
            patch = git_ops.diff_patch(b["wt"], b["base_head"])
            ok, msg = git_ops.check_patch(eng.repo, patch)
            if not ok:
                rec["files"] = eng._files_in_the_way(msg, patch)
                raise RuntimeError(f"{role}: the change does not apply over your edits to "
                                   f"{', '.join(rec['files'][:8])}")
            path = eng._batch_patch_path(bid)
            eng._write_patch_file(path, patch)
            git_ops.apply_patch(eng.repo, patch)
            eng._save_local_batches(eng._local_batches() + [{
                "batch": bid, "at": time.time(), "status": "applied", "held_files": [], "patch": path,
                "items": [{"id": i, "files": eng._patch_files(i)} for i in ids]}])
            rec.setdefault("applied", {})[role] = bid
        else:
            if git_ops.rev(eng.repo, base) != b["base_head"]:
                raise RuntimeError(f"{role}: {base} moved while the set was checked")
            try:
                eng._fast_forward_base(base, b["new_head"], note)
            except Exception as e:
                h, eng.held_untracked = eng.held_untracked, None          # the set's own card covers it
                if h:
                    rec["files"] = h["same"] + h["differ"]
                    raise RuntimeError(f"{role}: untracked files are in the way of the merge: "
                                       f"{', '.join(rec['files'][:8])}")
                raise RuntimeError(f"{role}: {base} could not move: {e}")
    except Exception:
        eng.store.update("batches", bid, status="error", ended=time.time())
        raise
    rec.setdefault("moved", {})[role] = b["new_head"] or "applied"
    for it in items:
        s = b["sessions"][it["id"]]
        if b["local"]:
            eng.store.update("work_items", it["id"], status="applied",
                             notes=f"Applied to your checkout in batch {bid} (not committed).")
            eng._record_applied(it, eng._read_patch(it["id"]))
        else:
            eng.store.update("work_items", it["id"], status="merged", notes=f"Merged in batch {bid}.")
            eng._record_merge(it, s, b["new_head"], b["base_head"])
        eng.contracts_after_merge(it, s)
        eng._workspace_contract_docs(it, s)
        if s["worktree"]:
            git_ops.remove_worktree(eng.repo, s["worktree"], None if b["local"] else s["branch"])
            eng.store.update("sessions", s["id"], worktree=None)
        elif s["branch"] and not b["local"]:
            git_ops.git(eng.repo, "branch", "-D", s["branch"], check=False)
        if not b["local"]:
            eng._drop_ancestor_branches(it)
    eng.store.update("batches", bid, status="done", merged=ids, failed=[], ended=time.time())
    if not b["local"]:
        eng.capture_screens_soon()


def _block(ws, cs, members, error):
    rec = _records(ws).get(cs) or {}
    rec.pop("moving", None)
    rec.update(state="blocked", error=error[:600], at=time.time())
    _record(ws, cs, rec)
    next(iter(members.values())).log("error", f"change set {cs} is held: {error}"[:400])


# ---------------------------------------------------------------- the card
def cards(ws):
    out = []
    for cs, rec in _records(ws).items():
        if _unpushed(rec):
            card = _push_card(ws, cs, rec)
            if card:
                out.append(card)
        if rec.get("state") not in ("blocked", "snoozed"):
            continue
        held = [f"{role} #{i['id']}" for role, eng in _members(ws) if eng for i in held_items(eng, cs)]
        if not held:
            _record(ws, cs, None)
            continue
        if rec["state"] == "snoozed" and time.time() < rec.get("until", 0):
            continue
        moved = rec.get("moved") or {}
        acts = [{"id": "retry", "label": "Retry"}]
        if rec.get("applied"):
            acts.append({"id": "revert_all", "label": "Revert all"})
        acts.append({"id": "hold", "label": "Hold"})
        done = ", ".join(f"{r} ({'applied to the checkout' if v == 'applied' else 'moved to ' + v[:10]})"
                         for r, v in moved.items())
        out.append({"who": "workspace " + ws.name, "member": "", "key": f"land-{cs}-{int(rec.get('at', 0))}",
                    "kind": "ws_landing", "ts": rec.get("at", 0), "set": cs, "moved": moved, "held": held,
                    "files": (rec.get("files") or [])[:300], "acts": acts,
                    "text": (f"Change set {cs} is partly landed. Landed: {done}. " if moved else
                             f"Change set {cs} did not land; nothing moved. ")
                            + f"Held: {', '.join(held)}. {rec.get('error', '')}"})
    return out


def act(ws, cs, what):
    """A button on a set's card: retry, hold, or revert_all (Local Mode); push, retry or dismiss once landed."""
    ws._need_trust()
    rec = _records(ws).get(cs)
    if rec and _unpushed(rec):
        return _push_act(ws, cs, rec, what)
    if not rec or rec.get("state") not in ("blocked", "snoozed"):
        raise ValueError(f"change set {cs} is not waiting for you")
    if what == "hold":
        rec.update(state="snoozed", until=time.time() + SNOOZE)
        _record(ws, cs, rec)
    elif what == "retry":
        rec.pop("state", None)
        _record(ws, cs, rec)
        advance(ws)
    elif what == "revert_all":
        _revert_all(ws, cs, rec)
    else:
        raise ValueError(f"unknown action {what!r}")
    return {"set": cs, "record": _records(ws).get(cs)}


def _revert_all(ws, cs, rec):
    applied = [(ws.engine_of(role), bid) for role, bid in (rec.get("applied") or {}).items()]
    if not applied or any(not eng for eng, _ in applied):
        raise ValueError("open every member that was applied first")
    for eng, bid in applied:                    # all or nothing: check every one before touching any
        _, b = eng._local_batch(bid, "applied")
        with open(b["patch"], encoding="utf-8", errors="surrogateescape", newline="") as f:
            ok, msg = git_ops.check_patch(eng.repo, f.read(), reverse=True)
        if not ok:
            raise ValueError(f"{eng.workspace_role()} cannot be reverted: you changed the files since. Nothing "
                             f"was changed. {msg[:300]}")
    for eng, bid in reversed(applied):
        eng.local_revert(bid)
    for role, eng in _members(ws):
        for it in held_items(eng, cs) if eng else []:
            eng.store.update("work_items", it["id"], status="review", notes=f"Change set {cs} was reverted.",
                             review="Reverted with its change set. Accept it to apply it again, or send it back.")
    _record(ws, cs, None)
