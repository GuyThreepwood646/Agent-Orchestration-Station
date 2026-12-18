"""Pushing the base branch and keeping it in step with a remote (the `remote` setting).

Everything here is opt-in: with push and sync both off nothing in this module runs. Only the engine calls it
(agents stay unable to push: aos/guard.py). The rules, in code:

- A push is one plain fast-forward of the base branch, `refs/heads/<b>:refs/heads/<b>`. Never --force,
  --force-with-lease, --delete, --mirror, --all, tags or any other ref; never a rebase or a merge of remote
  history. A remote that moved makes the push fail as "rejected", and a person decides.
- Git never waits for a prompt: GIT_TERMINAL_PROMPT=0, GCM_INTERACTIVE=never, no stdin, a timeout.
- Local Mode (git_ops.in_local_mode) refuses here too, besides the engine not calling.
"""
import json
import os
import re
import subprocess
import threading
import time

from . import git_ops, setlanding

TIMEOUT = 60                 # seconds a fetch or push may take before it counts as unreachable
PUSH_MODES = ("off", "ask", "auto")
SYNC_MODES = ("off", "before-batch")
REMOTE_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]*$")   # a configured name, never a URL or an option
BRANCH_NAME = re.compile(r"^[A-Za-z0-9_][^\s~^:?*\[\\]*$")    # no leading - or +, no refspec characters
STATUS_TTL = 30.0


class RemoteHold(RuntimeError):
    """A batch holds because the local base branch and the remote's have diverged (a Needs you card)."""


def _env():
    env = dict(os.environ)
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    return env


def _run(repo, args, timeout=TIMEOUT):
    """(returncode, stdout, stderr). Never prompts, never waits past the timeout (returncode 124)."""
    try:
        p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", stdin=subprocess.DEVNULL, timeout=timeout, env=_env(),
                           creationflags=git_ops.NO_WINDOW)
    except subprocess.TimeoutExpired:
        return 124, "", f"timed out after {timeout} s"
    return p.returncode, p.stdout, p.stderr


def classify(text):
    """The kind of a failed fetch or push, from git's message: rejected (the remote moved), auth (credentials
    are needed), unreachable (network, host, timeout) or other."""
    t = (text or "").lower()
    if "[rejected]" in t or "non-fast-forward" in t or "fetch first" in t:
        return "rejected"
    if any(s in t for s in ("authentication failed", "could not read username", "could not read password",
                            "terminal prompts disabled", "permission denied", "invalid username or password",
                            "the requested url returned error: 401", "the requested url returned error: 403",
                            "host key verification failed", "access denied", "authorization failed")):
        return "auth"
    if any(s in t for s in ("could not resolve host", "unable to access", "connection refused", "timed out",
                            "connection timed out", "network is unreachable", "could not read from remote",
                            "does not appear to be a git repository", "no route to host", "connection reset",
                            "unable to connect")):
        return "unreachable"
    return "other"


def _check(repo, remote, branch):
    if git_ops.in_local_mode(repo):
        raise git_ops.LocalModeRefused("Local Mode: AOS never pushes or syncs your repository")
    if not isinstance(remote, str) or not REMOTE_NAME.match(remote):
        raise ValueError(f"'{remote}' is not a usable remote name")
    if not isinstance(branch, str) or not BRANCH_NAME.match(branch) or \
            _run(repo, ["check-ref-format", f"refs/heads/{branch}"])[0] != 0:
        raise ValueError(f"'{branch}' is not a usable branch name")


def _result(code, out, err):
    text = (err.strip() or out.strip())
    if code == 0:
        return {"ok": True, "kind": "", "message": text[-600:]}
    return {"ok": False, "kind": classify(text), "message": text[-600:] or f"git exited with {code}"}


def fetch(repo, remote, branch):
    """Fetch the remote's copy of one branch into refs/remotes/<remote>/<branch> (no tags, nothing else).
    {"ok", "kind", "message"}. A remote that has no such branch yet is fine: there is nothing to sync."""
    _check(repo, remote, branch)
    # The + is on the remote-tracking ref only (a copy of the remote's branch); it forces nothing remote.
    code, out, err = _run(repo, ["fetch", "--no-tags", "--no-recurse-submodules", remote,
                                 f"+refs/heads/{branch}:refs/remotes/{remote}/{branch}"])
    if code != 0 and "couldn't find remote ref" in err.lower():
        return {"ok": True, "kind": "", "message": f"{remote} has no {branch} yet"}
    return _result(code, out, err)


def ahead_behind(repo, local_ref, remote_ref):
    """(ahead, behind): commits local_ref has that remote_ref lacks, and the reverse. A remote ref that does not
    exist yet counts as empty, so everything on local_ref is ahead. Reads local refs only."""
    if git_ops.git(repo, "rev-parse", "--verify", "-q", remote_ref, check=False).returncode != 0:
        return int(git_ops.git(repo, "rev-list", "--count", local_ref)), 0
    a, b = git_ops.git(repo, "rev-list", "--left-right", "--count", f"{local_ref}...{remote_ref}").split()
    return int(a), int(b)


def push(repo, remote, branch):
    """Push the one branch as a plain fast-forward: refs/heads/<b>:refs/heads/<b>, nothing else. {"ok", "kind",
    "message"}; kind is rejected, auth, unreachable or other. Not retried here."""
    _check(repo, remote, branch)
    code, out, err = _run(repo, ["push", "--no-follow-tags", "--no-recurse-submodules", remote,
                                 f"refs/heads/{branch}:refs/heads/{branch}"])
    return _result(code, out, err)


def plural(n, word="commit"):
    return f"{n} {word}{'' if n == 1 else 's'}"


class RemoteMixin:
    """Engine methods for the `remote` setting: sync before a batch, push after a landing, status, and the
    Needs you cards. Persistent bits (the last push, a failed push, a sync hold) live in the kv table."""

    def _remote_init(self):
        self._rstat = None                       # (time, status dict, head sha, remote_eff() it was read with)
        self._push_lock = threading.Lock()

    # ---------------------------------------------------------------- settings
    def remote_eff(self):
        """(name, push, sync) as in force: off for both in Local Mode, when untrusted or when the name is bad."""
        r = self.cfg.data.get("remote")
        r = r if isinstance(r, dict) else {}
        name = r.get("name") if isinstance(r.get("name"), str) and REMOTE_NAME.match(r.get("name") or "") else ""
        push = r.get("push") if r.get("push") in PUSH_MODES else "off"
        sync = r.get("sync") if r.get("sync") in SYNC_MODES else "off"
        if self.local_mode or not self.cfg.trusted or not name:
            return name or "origin", "off", "off"
        return name, push, sync

    def _remote_kv(self, key):
        raw = self.store.kv_get(key)
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            return None

    def remote_fail(self):
        return self._remote_kv("remote_fail")

    def remote_hold(self):
        """The sync hold, while sync is on; None otherwise."""
        return self._remote_kv("remote_hold") if self.remote_eff()[2] == "before-batch" else None

    # ---------------------------------------------------------------- status
    def remote_status(self):
        """{"remote","push","sync","ahead","behind","last_push","error"}, cached for 30 s. Reads local refs
        only: a status poll never fetches."""
        eff = self.remote_eff()
        c = self._rstat
        if c and time.time() - c[0] < STATUS_TTL and c[3] == eff:       # new settings: read it again at once
            return dict(c[1])
        name, push, sync = eff
        last = self.store.kv_get("remote_last_push")
        out = {"remote": name, "push": push, "sync": sync, "ahead": 0, "behind": 0,
               "last_push": float(last) if last else None, "error": ""}
        head = ""
        if push != "off" or sync != "off":
            base = self.cfg["base_branch"]
            try:
                head = git_ops.rev(self.repo, f"refs/heads/{base}")
                out["ahead"], out["behind"] = ahead_behind(self.repo, f"refs/heads/{base}",
                                                           f"refs/remotes/{name}/{base}")
            except Exception as e:                                  # noqa: BLE001
                out["error"] = str(e)[:300]
            fail = self.remote_fail()
            if fail:
                out["error"] = f"{fail['kind']}: {fail['message']}"[:300]
        self._rstat = (time.time(), out, head, eff)
        return dict(out)

    def _remote_head(self):
        self.remote_status()
        return self._rstat[2] if self._rstat else ""

    # ---------------------------------------------------------------- sync before a batch
    def _sync_before_batch(self, note):
        """Called first in a batch. Fetch; fast-forward the local base when the remote is ahead of it; hold the
        batch (RemoteHold) when the two have diverged. A fetch that fails (offline, signed out) skips the sync:
        the batch lands on what is local, and the failure shows in the status line."""
        name, _, sync = self.remote_eff()
        if sync != "before-batch":
            return
        base = self.cfg["base_branch"]
        res = fetch(self.repo, name, base)
        self._rstat = None
        if not res["ok"]:
            note(f"sync skipped, could not fetch {name}: {res['kind']}: {res['message'][:300]}")
            self.log("batch", f"sync skipped, could not fetch {name} ({res['kind']})")
            return
        ahead, behind = ahead_behind(self.repo, f"refs/heads/{base}", f"refs/remotes/{name}/{base}")
        if behind and ahead:
            self._set_hold(name, base, ahead, behind)
            raise RemoteHold(f"{base} and {name}/{base} have diverged ({plural(ahead)} here, {behind} there); "
                             "the batch waits for you in Needs you")
        self.store.kv_set("remote_hold", "")
        if behind:
            target = git_ops.rev(self.repo, f"refs/remotes/{name}/{base}")
            self._fast_forward_base(base, target, note)            # the batch's own fast-forward path
            note(f"synced: {base} fast-forwarded {plural(behind)} from {name} to {target[:10]}")
            self.log("batch", f"{base} fast-forwarded {plural(behind)} from {name} before the batch")

    def _set_hold(self, name, base, ahead, behind):
        self.store.kv_set("remote_hold", json.dumps({"ts": time.time(), "remote": name, "branch": base,
                                                     "ahead": ahead, "behind": behind}))

    def remote_check(self):
        """Check again: fetch now. A hold clears when the branches no longer diverge."""
        name, _, sync = self.remote_eff()
        if sync != "before-batch":
            raise ValueError("sync is off")
        base = self.cfg["base_branch"]
        res = fetch(self.repo, name, base)
        self._rstat = None
        if not res["ok"]:
            raise ValueError(f"could not fetch {name}: {res['kind']}: {res['message'][:300]}")
        ahead, behind = ahead_behind(self.repo, f"refs/heads/{base}", f"refs/remotes/{name}/{base}")
        if ahead and behind:
            self._set_hold(name, base, ahead, behind)
            return {"state": "diverged", "ahead": ahead, "behind": behind}
        self.store.kv_set("remote_hold", "")
        return {"state": "clear", "ahead": ahead, "behind": behind}

    def remote_sync_off(self):
        import copy
        data = copy.deepcopy(self.cfg.data)
        data["remote"] = dict(data.get("remote") or {}, sync="off")
        self.cfg.update(data)
        self.store.kv_set("remote_hold", "")
        self._rstat = None
        self.log("batch", "sync with the remote turned off")
        return {"ok": True}

    # ---------------------------------------------------------------- push
    def _set_hold_reason(self):
        """Why a change set of this member's workspace forbids pushing its base now, or ''."""
        role = self.workspace_role()
        return setlanding.hold_reason(self.workspace, role) if role else ""

    def _set_covers(self):
        role = self.workspace_role()
        return bool(role) and setlanding.covered(self.workspace, role)

    def push_now(self):
        """Push the base branch when it is ahead of the remote's. ValueError when there is nothing to push or
        pushing is not allowed; a push git refuses comes back as {"ok": False, "kind", "message"} and a card."""
        self._need_trust()
        if self.local_mode:
            raise ValueError("Off in Local Mode: AOS never pushes in Local Mode")
        name, push_mode, _ = self.remote_eff()
        if push_mode == "off":
            raise ValueError("pushing is off: turn it on in Settings, Remote")
        held = self._set_hold_reason()
        if held:
            raise ValueError(held)
        base = self.cfg["base_branch"]
        if git_ops.git(self.repo, "rev-parse", "--verify", "-q", f"refs/heads/{base}", check=False).returncode:
            raise ValueError(f"there is no branch {base} to push")
        if git_ops.git(self.repo, "remote", "get-url", name, check=False).returncode:
            raise ValueError(f"this repository has no remote named {name}")
        ahead, behind = ahead_behind(self.repo, f"refs/heads/{base}", f"refs/remotes/{name}/{base}")
        if not ahead:
            raise ValueError(f"nothing to push: {base} is not ahead of {name}/{base}"
                             + (f" ({plural(behind)} behind)" if behind else ""))
        if not self._push_lock.acquire(blocking=False):
            raise ValueError("a push is already running")
        try:
            res = push(self.repo, name, base)
        finally:
            self._push_lock.release()
        self._rstat = None
        if res["ok"]:
            self.store.kv_set("remote_last_push", str(time.time()))
            self.store.kv_set("remote_fail", "")
            self.log("batch", f"pushed {plural(ahead)} to {name}/{base}")
            return {"ok": True, "pushed": ahead, "remote": name, "branch": base}
        self.store.kv_set("remote_fail", json.dumps({"ts": time.time(), "kind": res["kind"], "remote": name,
                                                     "branch": base, "message": res["message"]}))
        self.log("error", f"push to {name}/{base} failed ({res['kind']}): {res['message'][:200]}")
        return {"ok": False, "kind": res["kind"], "message": res["message"]}

    def _after_landing(self):
        """After a batch moved the base branch: auto pushes at once, ask waits for its card. A rejected or
        failed push is never retried by itself: the failure card must be dealt with first."""
        self._rstat = None
        try:
            if self.remote_eff()[1] == "auto" and not self.remote_fail() and not self._set_covers():
                self.push_now()
        except Exception as e:                                      # noqa: BLE001
            self.log("batch", f"push not done: {e}"[:300])

    def remote_dismiss(self):
        """Not now / Dismiss: hide the ask card for this head, and drop a failed-push card."""
        self.store.kv_set("remote_push_dismissed", self._remote_head())
        self.store.kv_set("remote_fail", "")
        self._rstat = None
        return {"ok": True}

    # ---------------------------------------------------------------- Needs you
    def remote_needs(self):
        name, push_mode, sync = self.remote_eff()
        if push_mode == "off" and sync == "off":
            return []
        base, out = self.cfg["base_branch"], []
        hold, fail = self.remote_hold(), self.remote_fail()
        if hold:
            out.append({"who": f"sync: {name}/{base}", "key": f"rs{int(hold['ts'])}", "kind": "remote_sync_hold",
                        "ts": hold["ts"], "ahead": hold["ahead"], "behind": hold["behind"],
                        "acts": [{"id": "check", "label": "Check again"}, {"id": "sync_off", "label": "Turn sync off"}],
                        "act": "remote_check", "decline": "remote_sync_off",
                        "text": f"Batches are waiting: {base} and {name}/{base} have both moved on "
                                f"({plural(hold['ahead'])} here that {name} lacks, {plural(hold['behind'])} there that "
                                "AOS lacks). AOS does not merge or rebase your remote history. Bring them together "
                                f"yourself in your checkout, then Check again, or turn sync off."})
        held = self._set_hold_reason() if push_mode != "off" else ""
        if held:
            st = self.remote_status()
            head = self._rstat[2] if self._rstat else ""
            if st["ahead"] and head and self.store.kv_get("remote_push_dismissed") != head:
                out.append({"who": f"push: {name}/{base}", "key": f"rh{head[:10]}", "kind": "remote_push",
                            "ts": time.time(), "ahead": st["ahead"], "remote": name, "branch": base, "held": held,
                            "acts": [{"id": "dismiss", "label": "Not now"}], "decline": "remote_dismiss",
                            "text": f"Push of {base} to {name}/{base} is held: {held}."})
        elif push_mode != "off" and self._set_covers():
            pass                                 # the set's own card (setlanding.cards) speaks for this member
        elif push_mode != "off" and fail:
            tail = {"auth": f" Push once yourself from a terminal in {self.repo} to sign in (git push {name} {base}), "
                            "then Retry.",
                    "rejected": f" {name} has commits {base} here lacks. AOS never forces a push or rebases: bring "
                                "them in yourself (pull or merge), then Retry.",
                    "unreachable": " Check the network and the remote's address, then Retry."}.get(fail["kind"], "")
            out.append({"who": f"push: {name}/{base}", "key": f"rf{int(fail['ts'])}", "kind": "remote_failed",
                        "ts": fail["ts"], "fail": fail["kind"], "message": fail["message"],
                        "acts": [{"id": "retry", "label": "Retry"}, {"id": "dismiss", "label": "Dismiss"}],
                        "act": "remote_push", "decline": "remote_dismiss",
                        "text": f"Pushing {base} to {name} failed ({fail['kind']}): {fail['message'][:300]}{tail}"})
        elif push_mode == "ask":
            st = self.remote_status()
            head = self._rstat[2] if self._rstat else ""
            if st["ahead"] and head and self.store.kv_get("remote_push_dismissed") != head:
                out.append({"who": f"push: {name}/{base}", "key": f"rp{head[:10]}", "kind": "remote_push",
                            "ts": time.time(), "ahead": st["ahead"], "remote": name, "branch": base,
                            "acts": [{"id": "push", "label": "Push"}, {"id": "dismiss", "label": "Not now"}],
                            "act": "remote_push", "decline": "remote_dismiss",
                            "text": f"Push {plural(st['ahead'])} to {name}/{base}"})
        return out
