"""Did a Claude session's replies come from the model AOS asked for?

Claude Code's stream-json output puts the serving model on every assistant record (`message.model`), and a
json-mode run names the models it used in the final result's `modelUsage`. Nothing in either output says
which reasoning effort was used, so effort is never checked here: AOS sets it with --effort and puts it
back on every correction, and that is all it claims (docs/how-it-works.md).

A mismatch is corrected by stopping the process and resuming the same conversation with the asked-for
--model and --effort and a one-line note as the prompt. The session's stdin is closed once the prompt is
delivered (no --input-format stream-json), so a model switch cannot be sent to the live process."""
import json
import re
import subprocess
import threading
import time

MAX_FIXES = 2          # corrections for one session before it is left alone
SYNTHETIC = "<synthetic>"


def norm(m):
    """A model id without its [1m] style suffix and trailing date, lower case."""
    m = re.sub(r"\[[^\]]*\]$", "", str(m or "").strip().lower())
    return re.sub(r"-\d{8}$", "", m)


FAMILIES = ("opus", "sonnet", "haiku", "fable")


def is_family(asked):
    return norm(asked) in FAMILIES


def same(asked, served, aliases=None):
    """True when the served id is exactly the asked-for model: equal after norm() (which drops a [1m]
    suffix and a trailing date), or an alias from the provider's "model_aliases" resolving to it. A bare
    family word ("opus") names no version, so it is never equal here: Guarded holds the first model served."""
    a, s = norm(asked), norm(served)
    if not a or not s:
        return True
    if a == s:
        return True
    target = norm((aliases or {}).get(a) or (aliases or {}).get(asked) or "")
    return bool(target) and target == s


def line_model(line):
    """The model a stream-json assistant record was served by, else "". Records of sub-agents
    (parent_tool_use_id set) are skipped: they may legitimately run on another model."""
    line = line.strip()
    if not line.startswith("{") or '"assistant"' not in line:
        return ""
    try:
        o = json.loads(line)
    except ValueError:
        return ""
    if not isinstance(o, dict) or o.get("type") != "assistant" or o.get("parent_tool_use_id"):
        return ""
    m = (o.get("message") or {}).get("model")
    return m if isinstance(m, str) and m and m != SYNTHETIC else ""


def result_models(line):
    """The models a final result event lists in modelUsage (json mode has no assistant records)."""
    if '"modelUsage"' not in line:
        return []
    try:
        o = json.loads(line.strip())
    except ValueError:
        return []
    mu = o.get("modelUsage") if isinstance(o, dict) else None
    return [k for k in mu if k != SYNTHETIC] if isinstance(mu, dict) else []


def mismatch(asked, text, aliases=None, held=""):
    """The wrong model a run's output shows, else "". Assistant records decide; a result's modelUsage
    counts only when the asked-for model is missing from it (a helper call may use another model)."""
    models, used = [], []
    for line in text.splitlines():
        m = line_model(line)
        if m:
            models.append(m)
        used += result_models(line)
    if is_family(asked):
        asked = held or (models or used or [""])[0]
    for m in models:
        if not same(asked, m, aliases):
            return m
    if not models and used and not any(same(asked, m, aliases) for m in used):
        return used[0]
    return ""


def usage_of(text):
    """Tokens in a run's assistant records (one count per message id, the last one seen), for a run that
    was stopped before it wrote a result event."""
    by_id = {}
    for line in text.splitlines():
        if '"assistant"' not in line or '"usage"' not in line:
            continue
        try:
            o = json.loads(line.strip())
        except ValueError:
            continue
        msg = o.get("message") if isinstance(o, dict) and o.get("type") == "assistant" else None
        u = msg.get("usage") if isinstance(msg, dict) else None
        if isinstance(u, dict):
            by_id[msg.get("id") or len(by_id)] = u
    t = {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0}
    for u in by_id.values():
        t["input"] += int(u.get("input_tokens") or 0)
        t["cache_read"] += int(u.get("cache_read_input_tokens") or 0)
        t["cache_write"] += int(u.get("cache_creation_input_tokens") or 0)
        t["output"] += int(u.get("output_tokens") or 0)
    return t


def reply_stats(text):
    """(replies, output tokens) of a run's own assistant replies, one per message id (its last usage
    record); synthetic and sub-agent records are left out. Used for the effort watch in Reports."""
    by_id = {}
    for line in text.splitlines():
        if '"assistant"' not in line or '"usage"' not in line:
            continue
        try:
            o = json.loads(line.strip())
        except ValueError:
            continue
        msg = o.get("message") if isinstance(o, dict) and o.get("type") == "assistant" else None
        if not isinstance(msg, dict) or o.get("parent_tool_use_id") or msg.get("model") == SYNTHETIC:
            continue
        u = msg.get("usage")
        if isinstance(u, dict):
            by_id[msg.get("id") or len(by_id)] = int(u.get("output_tokens") or 0)
    return len(by_id), sum(by_id.values())


def asked_of(cmd):
    """(model, effort) a command line was started with; "" for what it does not carry."""
    def after(flag):
        for i, a in enumerate(cmd[:-1]):
            if a == flag:
                return str(cmd[i + 1])
            if a.startswith(flag + "="):
                return a.split("=", 1)[1]
        return ""
    return after("--model"), after("--effort")


def session_id_of(text):
    for line in text.splitlines():
        if '"session_id"' in line and line.lstrip().startswith("{"):
            try:
                v = json.loads(line).get("session_id")
            except ValueError:
                continue
            if isinstance(v, str) and v:
                return v
    return ""


def note_text(served, asked, effort):
    at = f" at {effort} effort" if effort else ""
    return (f"AOS: you were served {served} instead of {asked}; you are back on {asked}{at}. "
            "Carry on where you left off.")


def resume_command(cmd, conv):
    """cmd with its conversation set to conv (an existing --resume pair is replaced), the prompt left for
    the caller: the note goes to stdin, or into a -p=... argument for a CLI that takes it there."""
    out, skip = [], False
    for a in cmd:
        if skip:
            skip = False
            continue
        if a == "--resume":
            skip = True
            continue
        out.append(a)
    return out + ["--resume", conv]


class Guarded:
    """Stands in for a session's Popen (pid, poll, wait). Watches the log for a wrong model; on one it stops
    the process and starts the conversation again, up to MAX_FIXES times, then lets the run end and tells
    on_fault. `start(cmd, stdin_text)` launches a process and returns it; `stop(proc)` kills it; `event`
    gets (kind, text) for the log; `halted()` is True when AOS itself stopped the session."""

    def __init__(self, first, cmd, log_path, start, stop, event, halted, aliases=None, on_fix=None,
                 on_fault=None, arg_prompt=False, poll_s=0.5, kill_on_fault=False, on_killed=None):
        self.proc, self.cmd, self.log_path = first, list(cmd), log_path
        self.asked, self.effort = asked_of(cmd)
        self.start, self.stop, self.event, self.halted = start, stop, event, halted
        self.aliases, self.on_fix, self.on_fault = aliases, on_fix, on_fault
        self.arg_prompt, self.poll_s, self.kill_on_fault = arg_prompt, poll_s, kill_on_fault
        self.fixes, self.code, self.held, self.on_killed = 0, None, "", on_killed
        self._done = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    @property
    def pid(self):
        return self.proc.pid

    def poll(self):
        return self.code if self._done.is_set() else None

    def wait(self, timeout=None):
        """As Popen.wait: with a timeout, a caller can show the output as it grows (Engine._wait_watching)."""
        if not self._done.wait(timeout):
            raise subprocess.TimeoutExpired("session", timeout)
        return self.code

    def _size(self):
        try:
            with open(self.log_path, "rb") as f:
                return f.seek(0, 2)
        except OSError:
            return 0

    def _read(self, start):
        try:
            with open(self.log_path, "rb") as f:
                f.seek(start)
                return f.read().decode("utf-8", "replace")
        except OSError:
            return ""

    def _run(self):
        try:
            start = self._size()
            while True:
                bad = self._watch(start)
                if self.halted():
                    break
                if not bad:
                    break
                if self.fixes >= MAX_FIXES:
                    self.event("session", f"still served {bad} instead of {self.asked} after {MAX_FIXES} "
                                          "corrections; left as it is")
                    if self.on_fault:
                        self.on_fault(bad, self.asked)
                    break
                self.fixes += 1
                text = self._read(start)
                if self.on_killed:
                    self.on_killed(usage_of(text))
                conv = session_id_of(text)
                if not conv:
                    self.event("session", f"served {bad} instead of {self.asked}, but its conversation id is "
                                          "unknown, so it cannot be put back")
                    if self.on_fault:
                        self.on_fault(bad, self.asked)
                    break
                note = note_text(bad, self.held or self.asked, self.effort)
                if self.on_fix:
                    self.on_fix(bad, self.asked, self.effort, self.fixes)
                cmd = resume_command(self.cmd, conv)
                if self.arg_prompt:
                    cmd = [a for a in cmd if not (a.startswith("-p=") or a.startswith("--print="))] + ["-p=" + note]
                    note_in = None
                else:
                    note_in = note
                start = self._size()
                self.proc = self.start(cmd, note_in)
        except Exception as e:                      # noqa: BLE001 - a broken check must not hang the session
            self.event("error", f"model check stopped: {e}")
            try:
                self.proc.wait()
            except Exception:                       # noqa: BLE001
                pass
        finally:
            try:
                self.code = self.proc.wait()
            finally:
                self._done.set()

    def _watch(self, start):
        """Follow the log from `start` until the process ends or a wrong model shows. Returns the wrong
        model (the process is stopped) or "". After the process ends the whole run is read once more."""
        pos, tail, late = start, "", ""
        while True:
            alive = self.proc.poll() is None
            try:
                with open(self.log_path, "rb") as f:
                    f.seek(pos)
                    chunk = f.read()
            except OSError:
                chunk = b""
            pos += len(chunk)
            text = tail + chunk.decode("utf-8", "replace")
            cut = text.rfind("\n") + 1
            lines, tail = text[:cut], text[cut:]
            if not self.halted() and not late:
                for line in lines.splitlines():
                    m = line_model(line)
                    if m and is_family(self.asked) and not self.held:
                        self.held = m                  # a bare family word: hold the first version served
                    if m and not same(self.held or self.asked, m, self.aliases):
                        if self.fixes < MAX_FIXES or self.kill_on_fault:
                            if alive:
                                self.stop(self.proc)
                            self.proc.wait()
                            return m
                        late = m            # past the limit a read-only answer is let finish
                        break
            if not alive:
                return "" if self.halted() else (late or mismatch(self.asked, self._read(start), self.aliases, self.held))
            time.sleep(self.poll_s)
