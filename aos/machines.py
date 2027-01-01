"""Other machines on this network that take seat-free jobs over SSH (Settings > Machines; the `machines` setting).

A machine is a row: a name, a fixed IP address, the SSH login (user, port, key), the folder AOS works in there,
the job kinds it takes, how many at once, optional hours, and wake details (MAC and broadcast address). No AOS
software is installed there: everything runs over ssh, with the machine's own git, bash and tools.

Job kinds (KINDS): `test` (the batch's test command, aos/remote.py) and `blender-render` (the 3D review's Blender
renders, aos/geom.py). Unity never goes to another machine: Unity Personal allows one computer, so it is no job
kind here, and tool checks in the batch (unity, blender) stay on this PC as before.

This module holds what does not run a job: cleaning a row (tidy), the address warning, the Add machine check
(check), the hardware record and its benchmark (hardware), hours, Wake-on-LAN (wake), placement (place) and the
in-memory job record used when there is no database (MemoryJobs). aos/remote.py runs the jobs.
"""
import hashlib
import ipaddress
import os
import re
import shlex
import socket
import threading
import time

KINDS = ("test", "blender-render")
# What each kind returns, copied back over the job's own SSH connection (aos/remote.py). Paths are relative to
# the folder the job ran in; a pattern may use * and **. A test also returns its output; a render returns its
# out folder (pictures and manifest.json).
RETURNS = {
    "test": ["junit*.xml", "test-results/**", "TestResults/**", "coverage.xml", "reports/**"],
    "blender-render": ["out/**"],
}
# The fix for a missing piece, shown on the Add machine check (Debian or Ubuntu commands; Harold runs Linux).
FIXES = {
    "git": "sudo apt install -y git",
    "bash": "sudo apt install -y bash",
    "blender": "sudo apt install -y blender   (or: sudo snap install blender --classic)",
    "flock": "sudo apt install -y util-linux",
    "timeout": "sudo apt install -y coreutils",
    "tar": "sudo apt install -y tar",
    "base64": "sudo apt install -y coreutils",
    "systemd-inhibit": "(part of systemd; without it the machine may sleep during a job)",
}
DEFAULT = {"name": "", "address": "", "user": "", "port": 22, "identity_file": "", "folder": "~/aos-remote",
           "kinds": ["test"], "slots": 1, "hours": "", "mac": "", "broadcast": "", "enabled": True,
           "setup_command": "", "test_command": "", "connect_timeout_s": 5, "wake_wait_s": 90, "hardware": {}}
HOST_WARNING = ("This is a host name, not an IP address. On this network a short name once reached the wrong PC: "
                "give the machine a fixed IP address (a DHCP reservation on the router) and use that.")
SPEED_CAP = 4.0                # a slow machine gets at most four times this PC's time limit


def _word(v, pattern=r"^[A-Za-z0-9._:\[\]%-]*$"):
    """A value that goes onto the ssh command line: one word, never an option."""
    v = v.strip() if isinstance(v, str) else ""
    return v if (not v.startswith("-") and re.match(pattern, v)) else ""


def _num(v, default, lo, hi):
    """An int within lo..hi; anything else is the default."""
    try:
        v = int(v)
    except (TypeError, ValueError):
        return default
    return v if lo <= v <= hi else default


def norm_mac(v):
    """aa:bb:cc:dd:ee:ff from any common spelling, or "" when it is not a MAC address."""
    h = re.sub(r"[^0-9A-Fa-f]", "", v) if isinstance(v, str) else ""
    return ":".join(h[i:i + 2] for i in range(0, 12, 2)).lower() if len(h) == 12 else ""


def norm_hours(v):
    """"HH:MM-HH:MM" (it may run past midnight) or "" for any time."""
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$", v) if isinstance(v, str) else None
    if not m:
        return ""
    a, b, c, d = (int(x) for x in m.groups())
    if a > 23 or c > 23 or b > 59 or d > 59:
        return ""
    return f"{a:02d}:{b:02d}-{c:02d}:{d:02d}"


def tidy(rows):
    """The machines setting cleaned: each row complete and typed, names unique, unsafe words dropped."""
    out, seen = [], set()
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        m = {**DEFAULT, **{k: r[k] for k in DEFAULT if k in r}}
        m["address"] = _word(m["address"])
        m["user"] = _word(m["user"], r"^[A-Za-z0-9._-]*$")
        m["name"] = re.sub(r"[^A-Za-z0-9._ -]", "", str(m["name"] or "")).strip()[:40] or m["address"]
        if not m["name"] or m["name"].lower() in seen:
            continue
        seen.add(m["name"].lower())
        for k in ("identity_file", "folder", "setup_command", "test_command"):
            m[k] = m[k].strip() if isinstance(m[k], str) else DEFAULT[k]
        m["folder"] = m["folder"] or DEFAULT["folder"]
        m["port"] = _num(m["port"], 22, 1, 65535)
        m["slots"] = _num(m["slots"], 1, 1, 64)
        m["connect_timeout_s"] = _num(m["connect_timeout_s"], 5, 1, 120)
        m["wake_wait_s"] = _num(m["wake_wait_s"], 90, 0, 600)
        kinds = m["kinds"] if isinstance(m["kinds"], list) else []
        m["kinds"] = [k for k in KINDS if k in kinds]
        m["hours"] = norm_hours(m["hours"])
        m["mac"] = norm_mac(m["mac"])
        b = m["broadcast"].strip() if isinstance(m["broadcast"], str) else ""
        m["broadcast"] = b if is_ip(b) else ""
        m["enabled"] = m["enabled"] is not False
        m["hardware"] = m["hardware"] if isinstance(m["hardware"], dict) else {}
        out.append(m)
    return out


def from_remote_tests(rt):
    """The machines row an older `remote_tests` setting becomes (the settings migration), or None."""
    host = (rt.get("host") or "").strip() if isinstance(rt, dict) else ""
    if not host:
        return None
    user, _, address = host.rpartition("@")
    return {**DEFAULT, "name": address, "address": address, "user": user, "port": rt.get("port") or 22,
            "identity_file": rt.get("identity_file") or "", "folder": rt.get("folder") or DEFAULT["folder"],
            "setup_command": rt.get("setup_command") or "", "test_command": rt.get("test_command") or "",
            "connect_timeout_s": rt.get("connect_timeout_s") or 5, "enabled": bool(rt.get("enabled")),
            "kinds": ["test"]}


def is_ip(v):
    try:
        ipaddress.ip_address(v.strip("[]"))
        return True
    except ValueError:
        return False


def address_warning(m):
    return "" if is_ip(m.get("address") or "") else HOST_WARNING


def spec(m):
    """The connection details aos/remote.py's ssh helpers take."""
    host = m["address"] if not m.get("user") else f"{m['user']}@{m['address']}"
    return {"host": host, "port": m.get("port") or 22, "identity_file": m.get("identity_file") or "",
            "folder": m.get("folder") or DEFAULT["folder"], "setup_command": m.get("setup_command") or "",
            "test_command": m.get("test_command") or "", "connect_timeout_s": m.get("connect_timeout_s") or 5,
            "name": m.get("name") or m["address"]}


def within_hours(m, now=None):
    h = m.get("hours") or ""
    if not h:
        return True
    t = time.localtime(now if now is not None else time.time())
    cur = t.tm_hour * 60 + t.tm_min
    a, b = h.split("-")
    start, end = (int(a[:2]) * 60 + int(a[3:]), int(b[:2]) * 60 + int(b[3:]))
    return start <= cur < end if start <= end else (cur >= start or cur < end)


def wakeable(m):
    return bool(m.get("mac"))


# --------------------------------------------------------------------------------------------- placement
def place(machines, kind, running, now=None, exclude=()):
    """The machine a job of this kind goes to, or None: it runs on this PC. A machine qualifies when it is on,
    takes the kind, is within its hours and has a free slot (running: machine name -> jobs running there).
    The least loaded wins, then the fastest by its benchmark. Unity is no kind here, so it is never placed."""
    if kind not in KINDS:
        return None
    ok = [m for m in machines or [] if m.get("enabled", True) and kind in (m.get("kinds") or [])
          and m.get("name") not in exclude and within_hours(m, now)
          and running.get(m.get("name"), 0) < int(m.get("slots") or 1)]
    ok.sort(key=lambda m: (running.get(m["name"], 0) / int(m.get("slots") or 1),
                           (m.get("hardware") or {}).get("bench_ms") or 10 ** 9))
    return ok[0] if ok else None


_LOCAL_BENCH = None
BENCH_BYTES = 200 * 1000 * 1000


def local_bench_ms():
    """This PC's time for the fixed benchmark (sha256 of 200 MB of zeros, one thread), measured once."""
    global _LOCAL_BENCH
    if _LOCAL_BENCH is None:
        h, block, t = hashlib.sha256(), bytes(1000 * 1000), time.perf_counter()
        for _ in range(BENCH_BYTES // len(block)):
            h.update(block)
        _LOCAL_BENCH = max(1, int((time.perf_counter() - t) * 1000))
    return _LOCAL_BENCH


def scaled_timeout(m, seconds):
    """A time limit for this machine: this PC's limit times how much slower it ran the benchmark (never less
    than this PC's limit, at most SPEED_CAP times it). No benchmark yet: this PC's limit."""
    b = (m.get("hardware") or {}).get("bench_ms")
    if not b:
        return seconds
    return int(seconds * max(1.0, min(SPEED_CAP, float(b) / local_bench_ms())))


class MemoryJobs:
    """The job record when there is no database (tests, a render outside AOS): the same calls as the store's."""

    def __init__(self):
        self.lock, self.rows, self.next = threading.Lock(), {}, 1

    def job_start(self, kind, machine, commit="", deadline=None, item_id=None, batch_id=None):
        with self.lock:
            jid, self.next = self.next, self.next + 1
            self.rows[jid] = {"id": jid, "kind": kind, "machine": machine, "commit_sha": commit, "state": "running",
                              "started": time.time(), "deadline": deadline, "item_id": item_id, "batch_id": batch_id,
                              "exit_code": None, "note": ""}
            return jid

    def job_finish(self, jid, state, exit_code=None, note=""):
        with self.lock:
            r = self.rows.get(jid)
            if not r or r["state"] != "running":
                if r:
                    r["note"] = (r["note"] + " | late result dropped: " + note).strip(" |")
                return False
            r.update(state=state, exit_code=exit_code, note=note, ended=time.time())
            return True

    def job_give_up(self, jid, why):
        with self.lock:
            r = self.rows.get(jid)
            if r and r["state"] == "running":
                r.update(state="gave_up", note=why, ended=time.time())
                return True
            return False

    def jobs_running(self, now=None):
        now = now or time.time()
        out = {}
        with self.lock:
            for r in self.rows.values():
                if r["state"] == "running" and (r["deadline"] is None or r["deadline"] > now):
                    out[r["machine"]] = out.get(r["machine"], 0) + 1
        return out


MEMORY = MemoryJobs()


# ------------------------------------------------------------------------------------------------- wake
def magic_packet(mac):
    m = norm_mac(mac)
    if not m:
        raise ValueError(f"'{mac}' is not a MAC address")
    return b"\xff" * 6 + bytes.fromhex(m.replace(":", "")) * 16


def wake(m):
    """Send a Wake-on-LAN magic packet for this machine from this PC (UDP broadcast, port 9). False when the
    machine has no wake details or the packet could not be sent."""
    if not wakeable(m):
        return False
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.sendto(magic_packet(m["mac"]), (m.get("broadcast") or "255.255.255.255", 9))
        finally:
            s.close()
        return True
    except (OSError, ValueError):
        return False


def answers(m, timeout=None):
    """True when the machine's SSH port takes a connection."""
    try:
        with socket.create_connection((m["address"].strip("[]"), int(m.get("port") or 22)),
                                      timeout=timeout or int(m.get("connect_timeout_s") or 5)):
            return True
    except (OSError, ValueError):
        return False


def wake_and_wait(m, note, wait_s=None):
    """Wake a machine that does not answer, then wait once, bounded, for its SSH port. True when it answers."""
    if not wakeable(m):
        note(f"{m['name']} does not answer and cannot be woken (no MAC address set)")
        return False
    if not wake(m):
        note(f"{m['name']} does not answer; the wake packet could not be sent")
        return False
    wait_s = m.get("wake_wait_s", 90) if wait_s is None else wait_s
    note(f"{m['name']} does not answer: sent a wake packet, waiting up to {wait_s} s")
    end = time.time() + wait_s
    while time.time() < end:
        if answers(m, timeout=3):
            note(f"{m['name']} woke up")
            return True
        time.sleep(min(3, max(0.0, end - time.time())))
    note(f"{m['name']} did not wake within {wait_s} s")
    return False


# ------------------------------------------------------------------------------------- check and hardware
def _probe_script(m):
    """One script for the Add machine check: the tools it needs for its kinds, then the hardware record."""
    tools = ["git", "bash", "tar", "base64", "flock", "timeout", "systemd-inhibit"]
    if "blender-render" in (m.get("kinds") or []):
        tools.append("blender")
    lines = ["echo AOS-PROBE"]
    lines += [f"command -v {t} >/dev/null 2>&1 && echo have={t} || echo miss={t}" for t in tools]
    if "blender-render" in (m.get("kinds") or []):
        lines.append("command -v blender >/dev/null 2>&1 && echo \"blender_version=$(blender --version 2>/dev/null "
                     "| head -1)\"")
    lines += [
        'echo "os=$(. /etc/os-release 2>/dev/null; echo "$PRETTY_NAME")"',
        'echo "cores=$(nproc 2>/dev/null)"',
        "echo \"ram_kb=$(awk '/MemTotal/{print $2}' /proc/meminfo 2>/dev/null)\"",
        "echo \"gpus=$( (command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi --query-gpu=name,memory.total "
        "--format=csv,noheader) || (command -v lspci >/dev/null 2>&1 && lspci | grep -iE 'vga|3d' | cut -d: -f3) "
        "| sed 's/^ *//' | paste -sd ';')\"",
        "echo \"disks=$(lsblk -dno NAME,SIZE,ROTA,TYPE 2>/dev/null | awk '$4==\"disk\"{print $1\" \"$2\" \"($3==\"1\"?"
        "\"hdd\":\"ssd\")}' | paste -sd ';')\"",
        "echo \"free_home=$(df -h --output=avail \"$HOME\" 2>/dev/null | tail -1 | tr -d ' ')\"",
        "echo \"sleep=$(cat /sys/power/state 2>/dev/null)\"",
        f"s=$(date +%s%N); head -c {BENCH_BYTES} /dev/zero | sha256sum >/dev/null; e=$(date +%s%N); "
        "echo \"bench_ms=$(( (e - s) / 1000000 ))\"",
    ]
    return "\n".join(lines)


def parse_probe(text):
    have, miss, facts = [], [], {}
    for line in text.splitlines():
        k, sep, v = line.strip().partition("=")
        if not sep:
            continue
        if k == "have":
            have.append(v)
        elif k == "miss":
            miss.append(v)
        else:
            facts[k] = v.strip()
    hw = {"os": facts.get("os", ""), "gpus": [g for g in facts.get("gpus", "").split(";") if g.strip()],
          "disks": [d for d in facts.get("disks", "").split(";") if d.strip()], "free_home": facts.get("free_home", ""),
          "sleep": facts.get("sleep", "").split(), "blender": facts.get("blender_version", ""),
          "checked": int(time.time())}
    for k, conv in (("cores", int), ("bench_ms", int)):
        try:
            hw[k] = conv(facts.get(k))
        except (TypeError, ValueError):
            pass
    try:
        hw["ram_gb"] = round(int(facts["ram_kb"]) / 1024 / 1024, 1)
    except (KeyError, ValueError):
        pass
    if hw.get("bench_ms"):
        hw["speed_vs_here"] = round(local_bench_ms() / hw["bench_ms"], 2)
    return have, miss, hw


def _key_fix(m):
    key = (m.get("identity_file") or "").strip() or r"$env:USERPROFILE\.ssh\id_ed25519"
    target = spec(m)["host"]
    port = f" -p {m['port']}" if int(m.get("port") or 22) != 22 else ""
    return (f'ssh-keygen -t ed25519 (once, if you have no key), then: type "{key}.pub" | ssh{port} {target} '
            '"mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys"')


def check(m, call=None):
    """The Add machine check: {"ok", "steps": [{"name", "ok", "detail", "fix"}], "hardware", "warning"}.
    Steps: the address, the machine answers, SSH signs in with no prompt, git and bash, one check per job kind,
    then the hardware record (cores, RAM, GPUs, disks, sleep support and the benchmark). call: (argv, timeout)
    -> (exit code or None, output), aos/remote.py's runner by default."""
    from . import remote
    call = call or remote._call
    steps = []

    def step(name, ok, detail="", fix=""):
        steps.append({"name": name, "ok": ok, "detail": detail, "fix": fix})
        return ok

    m = (tidy([m]) or [None])[0]
    if not m or not m["address"]:
        step("Address", False, "No address set.", "Give the machine's fixed IP address, such as 192.168.1.40.")
        return {"ok": False, "steps": steps, "hardware": {}, "warning": ""}
    warning = address_warning(m)
    step("Address", True, warning or f"{m['address']} is an IP address.")
    if not answers(m) and not remote.SSH:      # tests stand a fake ssh in for the network
        how = ("It has wake details: AOS sends a wake packet before a job." if wakeable(m)
               else "It cannot be woken: no MAC address is set.")
        step("Answers", False, f"Nothing answers on {m['address']} port {m['port']}. {how}",
             "Turn the machine on and check its cable. On it: sudo apt install -y openssh-server && "
             "sudo systemctl enable --now ssh")
        return {"ok": False, "steps": steps, "hardware": {}, "warning": warning}
    step("Answers", True, f"{m['address']} port {m['port']} answers.")
    r = spec(m)
    code, out = call(remote.ssh_argv(r, "bash -c " + shlex.quote(_probe_script(m))), int(m["connect_timeout_s"]) + 90)
    if code is None or "AOS-PROBE" not in out:
        text = (out or "").strip()
        if code is None:
            fix, why = "Check the machine is not busy or asleep, then Check again.", "No answer within the time limit."
        elif "Host key verification failed" in text or "host key" in text.lower():
            fix = f"Run once in PowerShell and accept the key: ssh -p {m['port']} {r['host']}"
            why = "This PC does not know the machine's host key yet."
        elif "Permission denied" in text or "password" in text.lower():
            fix, why = _key_fix(m), "SSH asked for a password: the key is not set up there."
        else:
            fix, why = _key_fix(m), text[-300:] or f"ssh exit {code}"
        step("SSH sign-in", False, why, fix)
        return {"ok": False, "steps": steps, "hardware": {}, "warning": warning}
    step("SSH sign-in", True, f"Signed in as {r['host']} with no prompt.")
    have, miss, hw = parse_probe(out.split("AOS-PROBE", 1)[1])
    for t in ("git", "bash", "tar", "base64"):
        step(t, t in have, "" if t in have else f"{t} is missing there.", "" if t in have else FIXES[t])
    if "test" in m["kinds"]:
        extra = [t for t in ("flock", "timeout") if t in miss]
        step("Job kind: test", True, "Ready." if not extra else
             "Ready, without " + " and ".join(extra) + " (runs are not queued or time-limited there).",
             "; ".join(FIXES[t] for t in extra))
    if "blender-render" in m["kinds"]:
        ok = "blender" in have
        step("Job kind: blender-render", ok, hw.get("blender") or ("Blender found." if ok else "Blender is missing."),
             "" if ok else FIXES["blender"])
    step("Stays awake during jobs", "systemd-inhibit" in have,
         "systemd-inhibit holds off sleep while a job runs." if "systemd-inhibit" in have
         else "No systemd-inhibit: the machine may sleep in the middle of a job.",
         "" if "systemd-inhibit" in have else FIXES["systemd-inhibit"])
    step("Wake", True, (f"Can be woken: MAC {m['mac']}." if wakeable(m) else "Cannot be woken: no MAC address set.")
         + ("" if "mem" in hw.get("sleep", []) or not hw.get("sleep") else " It reports no suspend-to-RAM."))
    ok = all(s["ok"] for s in steps if s["name"] in ("Address", "Answers", "SSH sign-in", "git", "bash", "tar",
                                                       "base64", "Job kind: blender-render"))
    return {"ok": ok, "steps": steps, "hardware": hw, "warning": warning}


def env_for_sessions(cfg):
    """The blender-render machines as text for sessions' environment (AOS_MACHINES; aos/geom.py reads it),
    from the trusted config only. Empty when none takes renders."""
    import json
    if _get(cfg, "local_mode"):
        return ""
    rows = [m for m in (_get(cfg, "machines") or []) if m.get("enabled") and "blender-render" in m.get("kinds", [])]
    return json.dumps(rows) if rows else ""


def _get(cfg, key):
    try:
        return cfg[key]
    except (KeyError, TypeError):
        return None


def secretish(path):
    """True for a file that must never be sent to another machine."""
    b = os.path.basename(path).lower()
    return b == ".env" or b.startswith(".env.") or b.endswith((".pem", ".key")) or b in ("id_rsa", "id_ed25519",
                                                                                         "worktree_setup.env")
