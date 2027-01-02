"""Other machines on this network that take seat-free jobs over SSH (Settings > Machines).

One list for all of AOS: the machine rows live in the app settings file (.aos-app.json, key "machines"; load_app,
save_app), not in each project. A row is a name, a fixed IP address, the SSH login (user, port, key), the folder
AOS works in there, optional hours, an optional hard cap on jobs at once (slots; 0 = none), wake details (MAC and
broadcast address), time limits, on or off, and the hardware record. No AOS software is installed there:
everything runs over ssh, with the machine's own git, bash and tools.

Each project keeps, behind its trust gate, which job kinds it sends to each machine and its own setup and test
commands there (the `machine_use` setting), and what a test job reserves (`test_reservation`). for_project joins
the two. Older per-project `machines` rows are merged into the app list once (adopt_into_app; the same name or
address is one machine, the newest hardware check wins) and, until the project's Settings are saved again, still
give that project's kinds and commands. A repo's own config is never rewritten here.

Job kinds (KINDS): `test` (the batch's test command, aos/remote.py) and `blender-render` (the 3D review's Blender
renders, aos/geom.py). Unity never goes to another machine: Unity Personal allows one computer, so it is no job
kind here, and tool checks in the batch (unity, blender) stay on this PC as before.

Placement (place) works the way this PC admits work (Engine.fits): live readings from the machine (threads, RAM,
VRAM, CPU use; room, cached ROOM_CACHE_S) less what is reserved there, against the job's need and this PC's
headroom limits. What is reserved is kept on the machine itself, in a ledger file in its work folder
(LEDGER_NAME), changed under a lock by the job's own ssh call (take_lines, release_lines): every project, session
and process on this PC, and any other AOS computer, sees the same reservations. An entry expires at the job's
deadline, so a crash leaves only an entry that drops out.

This module holds what does not run a job: cleaning rows (tidy), the app list and the migration, the address
warning, the Add machine check (check), the hardware record and its benchmark, hours, Wake-on-LAN (wake), live
room and placement, and the in-memory job record used when there is no database (MemoryJobs). aos/remote.py runs
the jobs.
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
# A machine row in the app list (APP_FIELDS), plus the per-project part (PROJECT_FIELDS) in a joined row.
DEFAULT = {"name": "", "address": "", "user": "", "port": 22, "identity_file": "", "folder": "~/aos-remote",
           "kinds": ["test"], "slots": 0, "hours": "", "mac": "", "broadcast": "", "enabled": True,
           "setup_command": "", "test_command": "", "connect_timeout_s": 5, "wake_wait_s": 90, "hardware": {}}
PROJECT_FIELDS = ("kinds", "setup_command", "test_command")
APP_FIELDS = tuple(k for k in DEFAULT if k not in PROJECT_FIELDS)
# What a test job reserves on a machine when the project sets nothing (Settings > Machines; test_reservation).
TEST_RESERVATION = {"cpu": 2, "ram_gb": 2.0, "vram_gb": 0.0}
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
        m["slots"] = _num(m["slots"], 0, 0, 64)          # an optional hard cap; 0 = none (room decides)
        m["connect_timeout_s"] = _num(m["connect_timeout_s"], 5, 1, 120)
        m["wake_wait_s"] = _num(m["wake_wait_s"], 90, 0, 600)
        kinds = m["kinds"] if isinstance(m["kinds"], list) else []
        m["kinds"] = [k for k in KINDS if k in kinds]
        m["hours"] = norm_hours(m["hours"])
        m["mac"] = norm_mac(m["mac"])
        b = m["broadcast"].strip() if isinstance(m["broadcast"], str) else ""
        m["broadcast"] = b if is_ip(b) else ""
        m["enabled"] = m["enabled"] is not False
        m["hardware"] = dict(m["hardware"]) if isinstance(m["hardware"], dict) else {}
        if "gpus" in m["hardware"]:
            m["hardware"]["gpus"] = real_gpus(m["hardware"]["gpus"])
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


# ------------------------------------------------------------------------------- the app list and projects
APP_KEY = "machines"                 # the machine rows in .aos-app.json
ADOPTED_KEY = "machines_adopted"     # project folder -> digest of its older rows, once merged into the app list
APP_LOCK = threading.RLock()         # every read-change-write of the app file's machine rows (App._save too)
_APP_CACHE = {}                      # path -> ((mtime, size), rows)


def _settings_path(path=None):
    if path:
        return path
    from .app import settings_path
    return settings_path()


def _read_settings(path):
    import json
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def tidy_app(rows):
    """App-list rows: cleaned like tidy, without the per-project fields."""
    return [{k: m[k] for k in APP_FIELDS} for m in tidy(rows)]


def load_app(path=None):
    """The machine rows of the app settings file, cleaned. Read again only when the file changed."""
    path = _settings_path(path)
    try:
        st = os.stat(path)
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        return []
    hit = _APP_CACHE.get(path)
    if hit and hit[0] == key:
        return [dict(m) for m in hit[1]]
    rows = tidy_app(_read_settings(path).get(APP_KEY))
    _APP_CACHE[path] = (key, rows)
    return [dict(m) for m in rows]


def _write_settings(path, fn):
    """Change the app settings file under APP_LOCK: fn(dict) edits the dict read from disk, which is written back.
    An App that holds the settings in memory keeps the machine rows from disk when it saves (App._save)."""
    from .supervisor import write_json
    with APP_LOCK:
        d = _read_settings(path)
        fn(d)
        write_json(path, d)
        _APP_CACHE.pop(path, None)
        return d


def save_app(rows, path=None):
    """Replace the app list (Settings > Machines). Returns the rows as saved."""
    clean = tidy_app(rows)
    _write_settings(_settings_path(path), lambda d: d.__setitem__(APP_KEY, clean))
    return clean


def _checked(m):
    try:
        return int((m.get("hardware") or {}).get("checked") or 0)
    except (TypeError, ValueError):
        return 0


def _same(a, b):
    return ((a.get("name") or "").lower() == (b.get("name") or "").lower()
            or bool(a.get("address")) and a.get("address") == b.get("address"))


def adopt(app_rows, project_rows, source=""):
    """Older per-project rows merged into the app list. Pure: (rows, notes). The same name, or the same address,
    is one machine. When they differ, the row with the newer hardware check wins (the app row on a tie) and a
    note says so. A project's kinds and commands are not part of the app list; the project keeps them."""
    out = [dict(m) for m in tidy_app(app_rows)]
    notes = []
    for r in tidy_app(project_rows):
        r = dict(r, slots=0)        # the old per-project "jobs at once" no longer decides: room does
        hit = next((m for m in out if _same(m, r)), None)
        if hit is None:
            if any(m["name"].lower() == r["name"].lower() for m in out):
                r["name"] = (r["name"] + " " + r["address"])[:40]
            out.append(r)
            notes.append(f"machine {r['name']} ({r['address']}) added to the list for all projects"
                         + (f" from {source}" if source else ""))
            continue
        diff = [k for k in APP_FIELDS if k not in ("hardware", "slots", "name") and hit.get(k) != r.get(k)]
        if _checked(r) > _checked(hit):
            keep = dict(r, name=hit["name"])
            if diff:
                notes.append(f"machine {hit['name']}: the row from {source or 'a project'} has the newer hardware "
                             f"check, so its {', '.join(diff)} replace the list's")
            out[out.index(hit)] = keep
        elif diff:
            notes.append(f"machine {hit['name']}: kept the list's {', '.join(diff)}; {source or 'a project'} had "
                         "other values with an older hardware check")
    return out, notes


def _project_key(repo):
    return os.path.normcase(os.path.abspath(repo))


def _rows_digest(rows):
    import json
    return hashlib.sha1(json.dumps(tidy_app(rows), sort_keys=True).encode()).hexdigest()[:16]


def adopt_into_app(cfg, path=None, note=None):
    """Merge a trusted project's older `machines` rows into the app list, once per version of those rows (the app
    file records which). The repo's config is not changed. Returns the notes (also given to note)."""
    repo = getattr(cfg, "repo", None)
    rows = _get(cfg, "machines") or []
    if not repo or not rows or not getattr(cfg, "trusted", True):
        return []
    path = _settings_path(path)
    key, dig, box = _project_key(repo), _rows_digest(rows), {}

    def change(d):
        done = d.get(ADOPTED_KEY) if isinstance(d.get(ADOPTED_KEY), dict) else {}
        if done.get(key) == dig:
            box["skip"] = True
            return
        merged, box["notes"] = adopt(d.get(APP_KEY), rows, os.path.basename(repo.rstrip("\\/")))
        d[APP_KEY] = merged
        d[ADOPTED_KEY] = dict(done, **{key: dig})

    with APP_LOCK:
        if (_read_settings(path).get(ADOPTED_KEY) or {}).get(key) == dig:
            return []
        _write_settings(path, change)
    notes = box.get("notes") or []
    for n in notes:
        if note:
            note(n)
    return notes


def _adopted(cfg, path=None):
    repo = getattr(cfg, "repo", None)
    if not repo:
        return False
    d = _read_settings(_settings_path(path)).get(ADOPTED_KEY)
    return isinstance(d, dict) and d.get(_project_key(repo)) == _rows_digest(_get(cfg, "machines") or [])


def tidy_use(v):
    """The machine_use setting cleaned: {machine name: {"kinds", "setup_command", "test_command"}}."""
    out = {}
    for name, u in (v.items() if isinstance(v, dict) else []):
        if not isinstance(u, dict):
            continue
        name = re.sub(r"[^A-Za-z0-9._ -]", "", str(name)).strip()[:40]
        if not name:
            continue
        kinds = u.get("kinds") if isinstance(u.get("kinds"), list) else []
        out[name] = {"kinds": [k for k in KINDS if k in kinds],
                     "setup_command": u["setup_command"].strip() if isinstance(u.get("setup_command"), str) else "",
                     "test_command": u["test_command"].strip() if isinstance(u.get("test_command"), str) else ""}
    return out


def tidy_reservation(v):
    """test_reservation cleaned: {"cpu", "ram_gb", "vram_gb"}, TEST_RESERVATION where missing or out of range."""
    v = v if isinstance(v, dict) else {}
    out = {}
    for k, hi in (("cpu", 256), ("ram_gb", 1024), ("vram_gb", 256)):
        try:
            x = float(v.get(k, TEST_RESERVATION[k]))
        except (TypeError, ValueError):
            x = TEST_RESERVATION[k]
        out[k] = x if 0 <= x <= hi else TEST_RESERVATION[k]
    out["cpu"] = int(round(out["cpu"]))
    return out


def project_use(cfg, m):
    """This project's kinds and commands for machine m: its machine_use entry, else an older per-project row with
    the same name or address (until the project's Settings are saved), else nothing."""
    use = tidy_use(_get(cfg, "machine_use"))
    hit = next((u for n, u in use.items() if n.lower() == (m.get("name") or "").lower()), None)
    if hit is not None:
        return hit
    for r in tidy(_get(cfg, "machines") or []):
        if _same(r, m):
            return {k: r[k] for k in PROJECT_FIELDS}
    return {"kinds": [], "setup_command": "", "test_command": ""}


def for_project(cfg, app_rows=None):
    """The machines as this project uses them: each app row joined with this project's kinds and commands. Older
    per-project rows not yet merged into the app list (a plain dict config, or before adopt_into_app ran) join
    in memory, by the same rule. Local Mode: none."""
    if _get(cfg, "local_mode"):
        return []
    rows = load_app() if app_rows is None else tidy_app(app_rows)
    old = _get(cfg, "machines") or []
    if old and not _adopted(cfg):
        rows, _ = adopt(rows, old)
    return [dict(m, **project_use(cfg, m)) for m in rows]


def need_for(cfg, kind):
    """What a job of this kind reserves on a machine: {"cpu", "ram", "vram"} (Engine.fits' shape). Tests: the
    project's test_reservation; Blender renders: tools.blender's cpu, ram_gb and vram_gb."""
    if kind == "blender-render":
        b = ((_get(cfg, "tools") or {}).get("blender") or {})
        return {"cpu": float(b.get("cpu", 2)), "ram": float(b.get("ram_gb", 4)), "vram": float(b.get("vram_gb", 0))}
    r = tidy_reservation(_get(cfg, "test_reservation"))
    return {"cpu": float(r["cpu"]), "ram": r["ram_gb"], "vram": r["vram_gb"]}


def limits_for(cfg):
    """This PC's headroom limits, used for machines too: {"cpu_headroom_pct", "ram_headroom_gb", "vram_headroom_gb"}."""
    lim = _get(cfg, "limits") or {}
    return {"cpu_headroom_pct": float(lim.get("cpu_headroom_pct", 15)),
            "ram_headroom_gb": float(lim.get("ram_headroom_gb", 4.0)),
            "vram_headroom_gb": float(lim.get("vram_headroom_gb", 1.0))}


# ------------------------------------------------------------------------------------- live room and ledger
LEDGER_NAME = ".aos-ledger"      # in the work folder: one line per reservation (see _ledger_fns)
ROOM_CACHE_S = 20
ROOM_NO = 96                     # a job's exit code when the machine had no room when it took its reservation
_ROOM = {}                       # (name, address) -> (time, room or None)
_ROOM_LOCK = threading.Lock()


def _ledger_fns(folder):
    """Shell functions for the ledger in the work folder. A line: expiry (the machine's epoch seconds), cpu,
    ram GB, vram GB, id, who. aos_lock/aos_unlock: flock when the machine has it, else a mkdir lock.
    aos_room: live readings and the ledger's unexpired sums into shell variables."""
    f = _folder_expr(folder)
    return "\n".join([
        f"aos_f={f}; aos_l=\"$aos_f/{LEDGER_NAME}\"",
        'aos_lock() { mkdir -p "$aos_f" || return 1; if command -v flock >/dev/null 2>&1; then exec 8>>"$aos_l.lock"; '
        'flock -w 60 8; else aos_i=0; until mkdir "$aos_l.d" 2>/dev/null; do aos_i=$((aos_i+1)); '
        'if [ $aos_i -gt 600 ]; then rm -rf "$aos_l.d"; aos_i=0; fi; sleep 0.1; done; fi; }',
        'aos_unlock() { if command -v flock >/dev/null 2>&1; then flock -u 8; exec 8>&-; else rmdir "$aos_l.d" '
        '2>/dev/null; fi; true; }',
        'aos_cpu() { awk \'/^cpu /{t=0; for(i=2;i<=NF;i++) t+=$i; print t, $5+$6}\' /proc/stat 2>/dev/null; }',
        'aos_room() { aos_t=$(nproc 2>/dev/null || echo 1); '
        "aos_mt=$(awk '/^MemTotal:/{print $2}' /proc/meminfo 2>/dev/null); "
        "aos_ma=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo 2>/dev/null); "
        "[ -n \"$aos_ma\" ] || aos_ma=$(awk '/^MemFree:/{print $2}' /proc/meminfo 2>/dev/null); "
        'aos_s1=$(aos_cpu); sleep 0.5; aos_s2=$(aos_cpu); '
        "aos_busy=$(echo \"$aos_s1 $aos_s2\" | awk '{dt=$3-$1; di=$4-$2; print (dt>0 ? int(100*(dt-di)/dt) : 0)}'); "
        # A test stand-in for a real machine may set this (sshd passes no such variable).
        '[ -n "$AOS_TEST_CPU_PCT" ] && aos_busy=$AOS_TEST_CPU_PCT; '
        "aos_g=$(command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi --query-gpu=memory.used,memory.total "
        "--format=csv,noheader,nounits 2>/dev/null | tr -d ' \\r' | paste -sd ';' || true); "
        'aos_now=$(date +%s); aos_res="0 0 0 0"; [ -f "$aos_l" ] && aos_res=$(awk -v now="$aos_now" '
        "'$1>now{c+=$2; r+=$3; v+=$4; n++} END{print c+0, r+0, v+0, n+0}' \"$aos_l\"); true; }",
    ])


def room_script(m):
    """One short read: live readings and the ledger's reservations (parse_room)."""
    return "\n".join([_ledger_fns(m.get("folder")), "aos_room",
                      'echo AOS-ROOM; echo "threads=$aos_t"; echo "ram_kb=$aos_mt"; echo "avail_kb=$aos_ma"; '
                      'echo "cpu_pct=$aos_busy"; echo "gpus=$aos_g"; echo "res=$aos_res"',
                      # The reservations themselves, for Settings > Machines: what runs there now, and whose.
                      '[ -f "$aos_l" ] && awk -v now="$aos_now" \'$1>now{print "job=" $2, $3, $4, $6}\' "$aos_l"; true'])


def parse_room(text):
    """{"threads", "ram_gb", "avail_gb", "cpu_pct", "gpus": [{"used_gb", "total_gb"}], "res": {"cpu", "ram",
    "vram", "n"}} from room_script's output, or None."""
    if "AOS-ROOM" not in (text or ""):
        return None
    f, jobs = {}, []
    for line in text.split("AOS-ROOM", 1)[1].splitlines():
        k, sep, v = line.strip().partition("=")
        if k == "job" and sep:
            w = v.split()
            try:
                parts = (w[3] if len(w) > 3 else "").split("/")
                jobs.append({"cpu": float(w[0]), "ram": float(w[1]), "vram": float(w[2]),
                             "host": parts[0] if parts else "", "project": parts[1] if len(parts) > 1 else "",
                             "kind": parts[2] if len(parts) > 4 and parts[2] in KINDS else "",
                             "ref": parts[3] if len(parts) > 4 else ""})
            except (ValueError, IndexError):
                pass
        elif sep:
            f[k] = v.strip()
    try:
        room = {"threads": int(f.get("threads") or 1), "ram_gb": round(int(f["ram_kb"]) / 1048576, 2),
                "avail_gb": round(int(f["avail_kb"]) / 1048576, 2), "cpu_pct": float(f.get("cpu_pct") or 0)}
        c, r, v, n = (f.get("res") or "0 0 0 0").split()[:4]
        room["res"] = {"cpu": float(c), "ram": float(r), "vram": float(v), "n": int(float(n))}
    except (KeyError, ValueError):
        return None
    gpus = []
    for g in (f.get("gpus") or "").split(";"):
        try:
            used, total = (float(x) for x in g.split(",")[:2])
            gpus.append({"used_gb": round(used / 1024, 2), "total_gb": round(total / 1024, 2)})
        except ValueError:
            continue
    room["gpus"] = gpus
    room["jobs"] = jobs
    return room


def live(m, call=None, fresh=False, now=None):
    """The machine's room now (parse_room) over one short ssh call, kept ROOM_CACHE_S; None when it does not
    answer (it then counts as having no room)."""
    key, now = (m.get("name"), m.get("address")), now if now is not None else time.time()
    with _ROOM_LOCK:
        hit = _ROOM.get(key)
        if hit and not fresh and now - hit[0] < ROOM_CACHE_S:
            return hit[1]
    from . import remote
    call = call or remote._call
    code, out = call(remote.ssh_argv(spec(m), "bash -c " + shlex.quote(room_script(m))),
                     int(m.get("connect_timeout_s") or 5) + 10)
    room = parse_room(out) if code == 0 else None
    with _ROOM_LOCK:
        _ROOM[key] = (now, room)
    return room


def _reserve_cached(m, need):
    """A job just took its reservation there: count it in the cached reading until the next read."""
    with _ROOM_LOCK:
        hit = _ROOM.get((m.get("name"), m.get("address")))
        if hit and hit[1]:
            r = hit[1]["res"]
            r.update(cpu=r["cpu"] + need["cpu"], ram=r["ram"] + need["ram"], vram=r["vram"] + need["vram"], n=r["n"] + 1)


def room_snapshot(rows):
    """{name: {"at": epoch seconds, "room": room or None}} from the cached readings only (no ssh call): what
    Settings > Machines shows, with its age. A machine never read this run is left out."""
    with _ROOM_LOCK:
        out = {}
        for m in rows:
            hit = _ROOM.get((m.get("name"), m.get("address")))
            if hit:
                out[m["name"]] = {"at": hit[0], "room": hit[1]}
        return out


def kind_notes(m, test_command=""):
    """Why a job kind is unavailable on machine m for a project with this test command: {"test": reason or "",
    "blender-render": reason or ""}, from the saved hardware record (no ssh call). Empty: nothing known against it."""
    hw = m.get("hardware") or {}
    have = set(hw.get("tools") or []) | set((hw.get("versions") or {}).keys())
    cmd = (m.get("test_command") or "").strip() or (test_command or "").strip()
    out = {"test": "", "blender-render": ""}
    first = (cmd.split() or [""])[0].lower()
    if not cmd:
        out["test"] = ("this project has no test command, and batch checks always run on this PC "
                       "(Settings > Testing > Project setup)")
    elif first in ("unity", "blender"):
        out["test"] = (f"the test command runs {first}, and {first} checks always run on this PC "
                       "(Settings > Testing > Project setup)")
    elif hw.get("checked") and hw.get("tools"):
        tool = _toolchain(cmd)
        if tool and tool not in have:
            out["test"] = f"{tool} is not installed there, and `{cmd}` needs it"
    if hw.get("checked") and hw.get("tools") is not None and "blender" not in have and not hw.get("blender"):
        out["blender-render"] = "Blender is not installed there"
    return out


def real_gpus(gpus):
    """Graphics cards only: lspci entries that are a vendor and a bare device number ("Intel Corporation Device
    7f2f") are other chips on the display bus, not a card."""
    return [g for g in gpus or [] if isinstance(g, str) and g.strip()
            and not (re.search(r"\bDevice [0-9A-Fa-f]{4}\b", g) and "[" not in g)]


def forget_room(m=None):
    with _ROOM_LOCK:
        if m is None:
            _ROOM.clear()
        else:
            _ROOM.pop((m.get("name"), m.get("address")), None)


def fits(m, room, need, limits):
    """(ok, reason, score): room for a job needing need ({"cpu", "ram", "vram"}) on machine m, the way
    Engine.fits decides for this PC: reserved plus need within threads and RAM less headroom, the need within
    available RAM, live CPU under the busy line, VRAM on the roomiest card (no NVIDIA card: it counts as RAM), and
    the optional hard cap (slots). score: the free threads it would have left, times its benchmark speed."""
    if not room:
        return False, "does not answer", 0.0
    res, lim = room["res"], limits
    cap = int(m.get("slots") or 0)
    if cap and res["n"] >= cap:
        return False, f"at its cap of {cap} jobs", 0.0
    if res["n"] and res["cpu"] + need["cpu"] > room["threads"]:
        return False, "CPU threads fully reserved", 0.0
    if room["cpu_pct"] > 100 - lim["cpu_headroom_pct"]:
        return False, f"CPU busy ({room['cpu_pct']:g}%)", 0.0
    ram_need, ram_res = need["ram"], res["ram"]
    if need["vram"] > 0 and not room["gpus"]:
        ram_need, ram_res = ram_need + need["vram"], ram_res + res["vram"]
    if ram_res + ram_need > room["ram_gb"] - lim["ram_headroom_gb"]:
        return False, "RAM fully reserved", 0.0
    if ram_need > room["avail_gb"] - lim["ram_headroom_gb"]:
        return False, "RAM low", 0.0
    if need["vram"] > 0 and room["gpus"]:
        best = max(g["total_gb"] - g["used_gb"] for g in room["gpus"])
        if best - res["vram"] - lim["vram_headroom_gb"] < need["vram"]:
            return False, f"no card with {need['vram']:g} GB VRAM free", 0.0
    idle = room["threads"] * (1 - room["cpu_pct"] / 100.0)
    free = max(0.0, min(room["threads"] - res["cpu"], idle) - need["cpu"]) + 0.01
    b = (m.get("hardware") or {}).get("bench_ms")
    speed = (local_bench_ms() / float(b)) if b else 1.0
    return True, "", free * speed


def take_lines(need, limits, cap, secs, jid, who):
    """Shell lines (after _ledger_fns) that take this job's reservation under the ledger's lock: stale entries
    drop, the room is read again and checked like fits(); no room prints AOS-NO-ROOM and exits ROOM_NO. The job's
    id goes in $aos_id for release_lines; a trap releases it when the script ends or is hung up."""
    who = re.sub(r"[^A-Za-z0-9._/-]", "-", who)[:120] or "aos"
    c, r, v = (float(need[k]) for k in ("cpu", "ram", "vram"))
    return "\n".join([
        f"aos_id={jid}-$$-$(date +%s)",
        "aos_lock || { echo 'AOS-NO-ROOM the ledger could not be locked'; exit %d; }" % ROOM_NO,
        'aos_now=$(date +%s); if [ -f "$aos_l" ]; then awk -v now="$aos_now" \'$1>now\' "$aos_l" > "$aos_l.$$" '
        '&& mv -f "$aos_l.$$" "$aos_l"; fi',
        "aos_room",
        f"aos_v=$(awk -v t=\"$aos_t\" -v mt=\"$aos_mt\" -v ma=\"$aos_ma\" -v busy=\"$aos_busy\" -v g=\"$aos_g\" "
        f"-v res=\"$aos_res\" -v c={c:g} -v r={r:g} -v v={v:g} -v hc={limits['cpu_headroom_pct']:g} "
        f"-v hr={limits['ram_headroom_gb']:g} -v hv={limits['vram_headroom_gb']:g} -v cap={int(cap or 0)} "
        "'BEGIN{split(res, a, \" \"); rc=a[1]; rr=a[2]; rv=a[3]; n=a[4]; ramt=mt/1048576; rama=ma/1048576; "
        "if (cap>0 && n>=cap) {print \"at its cap of \" cap \" jobs\"; exit} "
        "if (n>0 && rc+c>t) {print \"CPU threads fully reserved\"; exit} "
        "if (busy>100-hc) {print \"CPU busy (\" busy \"%)\"; exit} "
        "rn=r; rx=rr; if (v>0 && g==\"\") {rn=r+v; rx=rr+rv} "
        "if (rx+rn>ramt-hr) {print \"RAM fully reserved\"; exit} "
        "if (rn>rama-hr) {print \"RAM low\"; exit} "
        "if (v>0 && g!=\"\") {best=-1; k=split(g, gs, \";\"); for (i=1;i<=k;i++) {split(gs[i], u, \",\"); "
        "f=(u[2]-u[1])/1024; if (f>best) best=f} if (best-rv-hv<v) {print \"no card with \" v \" GB VRAM free\"; exit}} "
        "print \"ok\"}')",
        'if [ "$aos_v" != ok ]; then aos_unlock; echo "AOS-NO-ROOM $aos_v"; exit %d; fi' % ROOM_NO,
        f'echo "$((aos_now + {int(secs)})) {c:g} {r:g} {v:g} $aos_id {who}" >> "$aos_l"',
        "aos_unlock",
        "trap 'aos_release' EXIT",
        "trap 'exit 129' HUP INT TERM",
    ])


def release_lines():
    """The shell function that drops this job's ledger entry (the EXIT trap of take_lines calls it)."""
    return ('aos_release() { aos_lock && { [ -f "$aos_l" ] && awk -v id="$aos_id" \'$5!=id\' "$aos_l" > "$aos_l.$$" '
            '&& mv -f "$aos_l.$$" "$aos_l"; aos_unlock; }; true; }')


def ledger_block(m, need, limits, secs, jid, who_):
    """The start of a job script that holds a reservation for the whole job: the ledger functions, the release
    trap and the take (set +e around it; the script runs under set -e)."""
    return "\n".join([_ledger_fns(m.get("folder")), release_lines(), "set +e",
                      take_lines(need, limits, m.get("slots") or 0, secs, jid, who_), "set -e"])


def who(project="", jid="", kind="", ref=""):
    """The ledger's "who" for a job from this PC: host/project/kind/ref/pid, ref being what the job is for (batch-7,
    session-12, job-3). No secrets. Settings > Machines shows it."""
    clean = lambda v: re.sub(r"[^A-Za-z0-9._-]", "-", str(v or ""))[:40] or "-"      # noqa: E731
    return "/".join(clean(x) for x in (socket.gethostname(), project, kind or "job", ref or f"job-{jid}",
                                           os.getpid()))


# --------------------------------------------------------------------------------------------- placement
def place(machines, kind, need=None, limits=None, now=None, exclude=(), read=None):
    """(machine, why): the machine a job of this kind goes to, or (None, why): it runs on this PC. A machine
    qualifies when it is on, takes the kind, is within its hours and has room (fits: live readings less the
    ledger's reservations, this PC's headroom). Among those the roomiest, weighted by its benchmark, wins. When
    none has room but one that takes the kind did not answer and can be woken, that one is returned (the caller
    wakes it). read(m) -> room stands in for the ssh reading in tests. Unity is no kind here, so it is never
    placed."""
    if kind not in KINDS:
        return None, "not a job kind for other machines"
    need = need or {"cpu": 1.0, "ram": 1.0, "vram": 0.0}
    limits = limits or {"cpu_headroom_pct": 15.0, "ram_headroom_gb": 4.0, "vram_headroom_gb": 1.0}
    read = read or live
    ok = [m for m in machines or [] if m.get("enabled", True) and kind in (m.get("kinds") or [])
          and m.get("name") not in exclude and within_hours(m, now)]
    if not ok:
        return None, "none takes it now" if machines else "none set"
    best, best_score, why, asleep = None, -1.0, [], None
    for m in ok:
        room = read(m)
        good, reason, score = fits(m, room, need, limits)
        if good and score > best_score:
            best, best_score = m, score
        elif not good:
            why.append(f"{m['name']}: {reason}")
            if room is None and wakeable(m) and asleep is None:
                asleep = m
    if best:
        return best, ""
    if asleep:
        return asleep, "asleep"
    return None, "; ".join(why)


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
# Project test commands: the first word -> the tool the machine needs for it (checked by the probe).
TOOLCHAINS = {"dotnet": "dotnet", "python": "python3", "python3": "python3", "pytest": "python3", "py": "python3",
              "uv": "python3", "node": "node", "npm": "node", "npx": "node", "yarn": "node", "pnpm": "node",
              "bun": "bun", "cargo": "cargo", "go": "go", "make": "make", "mvn": "mvn", "gradle": "gradle"}
VERSIONED = ("dotnet", "python3", "node", "blender")
VPN_NAMES = r"^(tun|tap|wg|nordlynx|nordtun|ppp|tailscale|zt|proton|mullvad|utun|ipsec|vti|gpd|cscotun)"
LOW_DISK_GB = 10


def _folder_expr(folder):
    """The work folder as a shell word: a leading ~ becomes "$HOME", the rest is quoted."""
    f = (folder or DEFAULT["folder"]).strip()
    if f == "~" or f.startswith("~/"):
        return '"$HOME"' + (shlex.quote(f[1:]) if len(f) > 1 else "")
    return shlex.quote(f)


def _probe_script(m, tools_extra=()):
    """One script for the Add machine check: the tools it needs for its kinds and for the open projects' test
    commands, then the hardware record: CPU, RAM, graphics, disks, network links (wired, Wi-Fi, VPN), power,
    tool versions, free space in the work folder, sleep support and the benchmark. Read-only and bounded: each
    version query has a time limit where `timeout` exists."""
    tools = ["git", "bash", "tar", "base64", "flock", "timeout", "systemd-inhibit"]
    if "blender-render" in (m.get("kinds") or []):
        tools.append("blender")
    for t in list(VERSIONED) + [x for x in tools_extra if re.match(r"^[A-Za-z0-9._+-]+$", x or "")]:
        if t not in tools:
            tools.append(t)
    lines = ["echo AOS-PROBE"]
    lines += [f"command -v {t} >/dev/null 2>&1 && echo have={t} || echo miss={t}" for t in tools]
    lines += [
        # A version: the tool's first output line, at most 20 s each.
        'ver() { command -v "$1" >/dev/null 2>&1 || return 0; if command -v timeout >/dev/null 2>&1; then '
        'timeout 20 "$@" 2>/dev/null; else "$@" 2>/dev/null; fi | head -1; }',
        'echo "ver_dotnet=$(ver dotnet --version)"',
        'echo "ver_python3=$(ver python3 --version)"',
        'echo "ver_node=$(ver node --version)"',
        'echo "ver_blender=$(ver blender --version)"',
        'echo "os=$(. /etc/os-release 2>/dev/null; echo "$PRETTY_NAME")"',
        'echo "cores=$(nproc 2>/dev/null)"',
        "echo \"cpu=$(awk -F: '/model name/{sub(/^ */,\"\",$2); print $2; exit}' /proc/cpuinfo 2>/dev/null)\"",
        "echo \"ram_kb=$(awk '/MemTotal/{print $2}' /proc/meminfo 2>/dev/null)\"",
        "echo \"ram_free_kb=$(awk '/MemAvailable/{print $2}' /proc/meminfo 2>/dev/null)\"",
        # Graphics: nvidia-smi's names and memory, else lspci's display controllers only (VGA, 3D, Display).
        "echo \"gpus=$( { command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi --query-gpu=name,memory.total "
        "--format=csv,noheader 2>/dev/null; } || { command -v lspci >/dev/null 2>&1 && lspci 2>/dev/null "
        "| grep -E 'VGA compatible controller|3D controller|Display controller' | cut -d: -f3-; } "
        "| sed 's/^ *//' | paste -sd ';')\"",
        "echo \"disks=$(lsblk -dno NAME,SIZE,ROTA,TYPE 2>/dev/null | awk '$4==\"disk\"{print $1\" \"$2\" \"($3==\"1\"?"
        "\"hdd\":\"ssd\")}' | paste -sd ';')\"",
        "echo \"free_home=$(df -h --output=avail \"$HOME\" 2>/dev/null | tail -1 | tr -d ' ')\"",
        # Free space where jobs run: the work folder, or its nearest existing parent before the first job.
        f"f={_folder_expr(m.get('folder'))}; while [ ! -d \"$f\" ] && [ \"$f\" != / ] && [ -n \"$f\" ]; do "
        "f=$(dirname \"$f\"); done; echo \"work_free_kb=$(df -Pk \"$f\" 2>/dev/null | awk 'NR==2{print $4}')\"",
        "echo \"sleep=$(cat /sys/power/state 2>/dev/null)\"",
        # Network links: name, kind (wired, wifi, vpn), state, speed in Mbit/s, MAC, wake setting. Loopback and
        # other virtual links (bridges, containers) are left out; VPN links are kept because they change routing.
        "for d in /sys/class/net/*; do n=${d##*/}; [ \"$n\" = lo ] && continue; t=$(cat \"$d/type\" 2>/dev/null); "
        f"if echo \"$n\" | grep -qiE '{VPN_NAMES}' || [ \"$t\" = 65534 ]; then k=vpn; "
        "elif [ -d \"$d/wireless\" ] || [ -e \"$d/phy80211\" ]; then k=wifi; "
        "elif readlink -f \"$d\" | grep -q /virtual/; then continue; else k=wired; fi; "
        "st=$(cat \"$d/operstate\" 2>/dev/null); sp=$(cat \"$d/speed\" 2>/dev/null); "
        "if [ \"$k\" = wifi ] && command -v iw >/dev/null 2>&1; then "
        "sp=$(iw dev \"$n\" link 2>/dev/null | awk '/tx bitrate/{print int($3); exit}'); fi; "
        "echo \"link=$n $k ${st:-unknown} ${sp:--1} $(cat \"$d/address\" 2>/dev/null) "
        "$(cat \"$d/device/power/wakeup\" 2>/dev/null)\"; done",
        # Power: each supply's type, online flag, status and charge.
        "for p in /sys/class/power_supply/*; do [ -e \"$p/type\" ] || continue; echo \"power=$(cat \"$p/type\") "
        "$(cat \"$p/online\" 2>/dev/null || echo -) $(cat \"$p/status\" 2>/dev/null || echo -) "
        "$(cat \"$p/capacity\" 2>/dev/null || echo -)\"; done",
        f"s=$(date +%s%N); head -c {BENCH_BYTES} /dev/zero | sha256sum >/dev/null; e=$(date +%s%N); "
        "echo \"bench_ms=$(( (e - s) / 1000000 ))\"",
    ]
    return "\n".join(lines)


def _links(lines):
    out = []
    for v in lines:
        w = v.split()
        if len(w) < 3:
            continue
        try:
            speed = int(w[3]) if len(w) > 3 else -1
        except ValueError:
            speed = -1
        out.append({"name": w[0], "kind": w[1], "up": w[2] in ("up", "unknown") if w[1] == "vpn" else w[2] == "up",
                    "speed_mbps": speed if speed > 0 else None, "mac": norm_mac(w[4]) if len(w) > 4 else "",
                    "wake": w[5] if len(w) > 5 else ""})
    return out


def _power(lines):
    """{"battery": bool, "on_battery": bool, "charge": int or None} from the power= lines."""
    mains, bats = [], []
    for v in lines:
        w = v.split()
        if len(w) < 2:
            continue
        if w[0] == "Battery":
            bats.append(w)
        elif w[0] in ("Mains", "USB", "USB_C", "USB_PD"):
            mains.append(w[1] == "1")
    charge = None
    if bats and len(bats[0]) > 3 and bats[0][3].isdigit():
        charge = int(bats[0][3])
    discharging = any(len(b) > 2 and b[2] == "Discharging" for b in bats)
    on_battery = bool(bats) and ((bool(mains) and not any(mains)) or (not mains and discharging))
    return {"battery": bool(bats), "on_battery": on_battery, "charge": charge}


def parse_probe(text):
    have, miss, facts, links, power = [], [], {}, [], []
    for line in text.splitlines():
        k, sep, v = line.strip().partition("=")
        if not sep:
            continue
        if k == "have":
            have.append(v)
        elif k == "miss":
            miss.append(v)
        elif k == "link":
            links.append(v)
        elif k == "power":
            power.append(v)
        else:
            facts[k] = v.strip()
    versions = {}
    for t in VERSIONED:
        v = facts.get("ver_" + t, "")
        if v or t in have:
            versions[t] = v or "found"
    hw = {"os": facts.get("os", ""), "cpu": facts.get("cpu", ""),
          "gpus": real_gpus([g.strip() for g in facts.get("gpus", "").split(";") if g.strip()]),
          "disks": [d for d in facts.get("disks", "").split(";") if d.strip()], "free_home": facts.get("free_home", ""),
          "sleep": facts.get("sleep", "").split(), "blender": versions.get("blender", ""),
          "versions": versions, "tools": sorted(set(have)), "links": _links(links), "power": _power(power),
          "checked": int(time.time())}
    for k, conv in (("cores", int), ("bench_ms", int)):
        try:
            hw[k] = conv(facts.get(k))
        except (TypeError, ValueError):
            pass
    for src, dst in (("ram_kb", "ram_gb"), ("ram_free_kb", "ram_free_gb"), ("work_free_kb", "work_free_gb")):
        try:
            hw[dst] = round(int(facts[src]) / 1024 / 1024, 1)
        except (KeyError, ValueError):
            pass
    if hw.get("bench_ms"):
        hw["speed_vs_here"] = round(local_bench_ms() / hw["bench_ms"], 2)
    return have, miss, hw


# ----------------------------------------------------------------------------------------- suggestions
def _toolchain(cmd):
    """The tool a test command needs there: its first word, mapped (python -> python3), or "" for a shell."""
    try:
        words = shlex.split(cmd or "")
    except ValueError:
        words = (cmd or "").split()
    while words and "=" in words[0] and not words[0].startswith("="):   # FOO=1 dotnet test
        words = words[1:]
    if not words:
        return ""
    w = os.path.basename(words[0]).lower()
    if w in ("bash", "sh", "env", "exec"):
        return ""
    return TOOLCHAINS.get(w, w)


def suggest(hardware, projects, machine=None):
    """What this machine is suited for, from its hardware record (parse_probe) and the open projects
    ([{"name", "test_command"}]). Pure: nothing is applied here. Returns {"kinds", "room", "mac", "reasons":
    [{"what", "take", "why"}], "warnings": [str]}; "mac" is the wired port's address to wake it by, or ""."""
    hw = hardware or {}
    m = machine or {}
    have = set(hw.get("tools") or []) | set((hw.get("versions") or {}).keys())
    ver = hw.get("versions") or {}
    cores, ram = int(hw.get("cores") or 0), float(hw.get("ram_gb") or 0)
    reasons, warnings, kinds = [], [], []

    # Tests: every open project with a test command needs its toolchain there.
    runnable, missing = [], []
    for p in projects or []:
        cmd = (m.get("test_command") or "").strip() or (p.get("test_command") or "").strip()
        if not cmd:
            continue
        tool = _toolchain(cmd)
        if not tool or tool in have:
            runnable.append((p.get("name") or "project", tool))
        else:
            missing.append((p.get("name") or "project", tool, cmd))
        if cmd.split()[0] == "python" and "python" not in have and "python3" in have:
            warnings.append(f"{p.get('name') or 'project'}: there is no `python` there, only python3: set Test "
                            "command there to use python3.")
    if runnable:
        kinds.append("test")
        names = ", ".join(n + (f" ({' '.join(x for x in (t, ver.get(t, '')) if x and x != 'found')})" if t else "")
                          for n, t in runnable)
        reasons.append({"what": "test", "take": True, "why": f"Can run the tests of {names}."})
    elif missing:
        reasons.append({"what": "test", "take": False, "why": "Cannot run the tests yet: "
                        + "; ".join(f"{n} needs {t} for `{c}`" for n, t, c in missing) + "."})
    else:
        reasons.append({"what": "test", "take": False, "why": "No open project has a test command."})
    for n, t, c in missing if runnable else []:
        warnings.append(f"{n} needs {t} for `{c}`, which is not there: its tests would fail on this machine.")

    # Blender renders: Blender present. The review renders use Workbench, so no graphics card is needed.
    if "blender" in have:
        kinds.append("blender-render")
        reasons.append({"what": "blender-render", "take": True, "why": f"{ver.get('blender') or 'Blender'} is "
                        "there; review renders use Workbench, which needs no graphics card."})
    else:
        reasons.append({"what": "blender-render", "take": False, "why": "Blender is not installed there ("
                        + FIXES["blender"].split("   ")[0] + "). Renders use Workbench, so any graphics will do."})

    # Room: the numbers placement uses (live readings less reservations), shown as what fits by the default
    # reservations and this PC's default headroom. No fixed count is set: the machine takes work while it has room.
    lim = limits_for({})
    usable_ram = max(0.0, ram - lim["ram_headroom_gb"])
    tr = TEST_RESERVATION
    tests_fit = int(min(cores // tr["cpu"] if cores else 0, usable_ram // tr["ram_gb"] if ram else 0))
    renders_fit = int(min(cores // 2 if cores else 0, usable_ram // 6 if ram else 0))   # Blender: 2 threads, 4+2 GB
    room = {"threads": cores, "ram_gb": ram, "usable_ram_gb": round(usable_ram, 1), "tests_fit": tests_fit,
            "renders_fit": renders_fit}
    if kinds:
        why = (f"{cores} threads and {ram:g} GB RAM ({usable_ram:g} GB after this PC's headroom of "
               f"{lim['ram_headroom_gb']:g} GB): room for about {tests_fit} test runs at {tr['cpu']} threads and "
               f"{tr['ram_gb']:g} GB each" + (f", or {renders_fit} Blender renders" if "blender-render" in kinds else "")
               + ", while nobody else uses it. Jobs go there while its live readings show room.")
    else:
        why = "Nothing it can take yet."
    reasons.append({"what": "room", "take": bool(kinds), "why": why})

    links = hw.get("links") or []
    wired = [x for x in links if x["kind"] == "wired"]
    wired_up = [x for x in wired if x["up"]]
    wifi_up = [x for x in links if x["kind"] == "wifi" and x["up"]]
    vpn_up = [x for x in links if x["kind"] == "vpn" and x["up"]]
    if wifi_up and not wired_up:
        sp = wifi_up[0].get("speed_mbps")
        warnings.append("On Wi-Fi only" + (f" ({sp} Mbit/s)" if sp else "") + (", its wired port is not connected"
                        if wired else "") + ": pushing the project there is slower than over a cable.")
    if vpn_up:
        warnings.append("A VPN is up (" + ", ".join(x["name"] for x in vpn_up) + "): it can change routing, so this "
                        "PC may not reach the machine, or pushes go the long way. Let the VPN allow local network "
                        "traffic, or turn it off there.")
    pw = hw.get("power") or {}
    if pw.get("on_battery"):
        c = pw.get("charge")
        warnings.append("Running on battery" + (f" ({c}%)" if c is not None else "")
                        + ": it may slow down or sleep during a job. Plug it in.")
    free = hw.get("work_free_gb")
    if free is not None and free < LOW_DISK_GB:
        warnings.append(f"Only {free:g} GB free in the work folder: projects and their builds may not fit.")
    mac = ""
    if not wired_up:
        warnings.append("Cannot be woken over the network: Wake-on-LAN needs a wired connection"
                        + (" and its wired port is not connected." if wired else ", and it has no wired port."))
    else:
        w = wired_up[0]
        if not norm_mac(m.get("mac") or "") and w.get("mac"):
            mac = w["mac"]
        elif norm_mac(m.get("mac") or "") not in [x.get("mac") for x in wired] and w.get("mac"):
            mac = w["mac"]
            warnings.append(f"The MAC address set is not its wired port's ({w['mac']}): a wake packet may not "
                            "reach it.")
        if w.get("wake") == "disabled":
            warnings.append(f"Wake-on-LAN looks off on {w['name']}: turn it on in the BIOS and with "
                            f"`sudo ethtool -s {w['name']} wol g`.")
    return {"kinds": kinds, "room": room, "mac": mac, "reasons": reasons, "warnings": warnings}


def _key_fix(m):
    key = (m.get("identity_file") or "").strip() or r"$env:USERPROFILE\.ssh\id_ed25519"
    target = spec(m)["host"]
    port = f" -p {m['port']}" if int(m.get("port") or 22) != 22 else ""
    return (f'ssh-keygen -t ed25519 (once, if you have no key), then: type "{key}.pub" | ssh{port} {target} '
            '"mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys"')


def check(m, call=None, projects=None):
    """The Add machine check: {"ok", "steps": [{"name", "ok", "detail", "fix"}], "hardware", "warning"}.
    Steps: the address, the machine answers, SSH signs in with no prompt, git and bash, one check per job kind,
    then the hardware record (parse_probe) and what the machine is suited for (suggest, for the open projects:
    [{"name", "test_command"}]). The probe runs in a login shell, as test jobs do, so it sees the same tools.
    call: (argv, timeout) -> (exit code or None, output), aos/remote.py's runner by default."""
    from . import remote
    call = call or remote._call
    steps = []

    def step(name, ok, detail="", fix=""):
        steps.append({"name": name, "ok": ok, "detail": detail, "fix": fix})
        return ok

    m = (tidy([m]) or [None])[0]
    if not m or not m["address"]:
        step("Address", False, "No address set.", "Give the machine's fixed IP address, such as 192.168.1.40.")
        return {"ok": False, "steps": steps, "hardware": {}, "warning": "", "suggestion": None}
    warning = address_warning(m)
    step("Address", True, warning or f"{m['address']} is an IP address.")
    if not answers(m) and not remote.SSH:      # tests stand a fake ssh in for the network
        how = ("It has wake details: AOS sends a wake packet before a job." if wakeable(m)
               else "It cannot be woken: no MAC address is set.")
        step("Answers", False, f"Nothing answers on {m['address']} port {m['port']}. {how}",
             "Turn the machine on and check its cable. On it: sudo apt install -y openssh-server && "
             "sudo systemctl enable --now ssh")
        return {"ok": False, "steps": steps, "hardware": {}, "warning": warning, "suggestion": None}
    step("Answers", True, f"{m['address']} port {m['port']} answers.")
    r = spec(m)
    extra = [_toolchain(m.get("test_command") or p.get("test_command") or "") for p in projects or []]
    script = _probe_script(m, [t for t in extra if t])
    code, out = call(remote.ssh_argv(r, "bash -lc " + shlex.quote(script)), int(m["connect_timeout_s"]) + 120)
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
        return {"ok": False, "steps": steps, "hardware": {}, "warning": warning, "suggestion": None}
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
    return {"ok": ok, "steps": steps, "hardware": hw, "warning": warning, "suggestion": suggest(hw, projects, m)}


# ------------------------------------------------------------------------------------------------- find
# Adapters Find skips: VPNs, virtual switches and tunnels (their subnets are not this network).
SKIP_ADAPTER = re.compile(r"vpn|nordlynx|tap-|tap\b|tun\b|wireguard|tailscale|zerotier|hyper-v|vethernet|virtualbox|"
                          r"vmware|wsl|docker|loopback|bluetooth|openvpn|tunnel|npcap|pseudo", re.I)
FIND_PORT = 22
FIND_TIMEOUT = 0.4          # seconds per TCP connect
FIND_WORKERS = 64
FIND_MAX_SUBNETS = 4
_PS_ADDRS = ("Get-NetIPAddress -AddressFamily IPv4 | ForEach-Object { $a = Get-NetAdapter -InterfaceIndex "
             "$_.InterfaceIndex -ErrorAction SilentlyContinue; [pscustomobject]@{ip=$_.IPAddress; "
             "prefix=[int]$_.PrefixLength; alias=$_.InterfaceAlias; desc=[string]$a.InterfaceDescription; "
             "up=[bool]($a.Status -eq 'Up'); hw=[bool]$a.HardwareInterface} } | ConvertTo-Json -Compress")


def _scan_net(ip, prefix):
    """The network Find scans for this address: its own subnet, narrowed to the /24 around it when larger."""
    return ipaddress.ip_network(f"{ip}/{max(24, min(30, int(prefix)))}", strict=False)


def subnets_windows(json_text):
    """[(this PC's address, network)] from the PowerShell adapter list (_PS_ADDRS): physical adapters that are up,
    not link-local or loopback, not a VPN or virtual switch."""
    import json
    try:
        rows = json.loads(json_text or "[]")
    except ValueError:
        return []
    rows = [rows] if isinstance(rows, dict) else rows
    out = []
    for r in rows if isinstance(rows, list) else []:
        try:
            ip = ipaddress.ip_address(r.get("ip") or "")
        except ValueError:
            continue
        name = f"{r.get('alias') or ''} {r.get('desc') or ''}"
        if (not r.get("up") or r.get("hw") is False or ip.is_link_local or ip.is_loopback
                or SKIP_ADAPTER.search(name)):
            continue
        out.append((str(ip), _scan_net(str(ip), r.get("prefix") or 24)))
    return out


def subnets_linux(text):
    """[(address, network)] from `ip -4 -o addr show` output, with the same skips as on Windows."""
    out = []
    for line in (text or "").splitlines():
        mt = re.search(r"^\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)/(\d+)", line)
        if not mt:
            continue
        dev, ip, prefix = mt.groups()
        a = ipaddress.ip_address(ip)
        if a.is_loopback or a.is_link_local or re.match(VPN_NAMES, dev) or SKIP_ADAPTER.search(dev) \
                or re.match(r"^(br-|veth|virbr|docker|lxc|cni|flannel)", dev):
            continue
        out.append((ip, _scan_net(ip, prefix)))
    return out


def parse_arp(text):
    """{ip: mac} from `arp -a` (Windows) or `ip neigh` (Linux): one IPv4 address and one MAC on a line.
    Broadcast and multicast entries are left out."""
    out = {}
    for line in (text or "").splitlines():
        mi = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", line)
        mm = re.search(r"\b([0-9A-Fa-f]{2}(?:[-:][0-9A-Fa-f]{2}){5})\b", line)
        if not (mi and mm):
            continue
        mac = norm_mac(mm.group(1))
        if mac == "ff:ff:ff:ff:ff:ff" or int(mac[:2], 16) & 1:     # broadcast, or multicast (01:00:5e...)
            continue
        out[mi.group(1)] = mac
    return out


def _run_text(argv, timeout=10):
    import subprocess
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return p.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


def local_subnets():
    if os.name == "nt":
        return subnets_windows(_run_text(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_ADDRS], 20))
    return subnets_linux(_run_text(["ip", "-4", "-o", "addr", "show"]))


def arp_table():
    return parse_arp(_run_text(["arp", "-a"] if os.name == "nt" else ["ip", "neigh"]))


def _port_open(ip, port=FIND_PORT, timeout=FIND_TIMEOUT):
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def find(saved=(), subnets=None, arp=None, probe=None, rdns=None):
    """Computers on this PC's local networks that answer on SSH port 22: [{"address", "mac", "name", "saved",
    "broadcast", "network"}], by address. Only a TCP connect is made to each address (in parallel, small timeouts,
    at most FIND_MAX_SUBNETS /24s); nothing signs in. The ARP table is read after the connects, so it has the MACs
    of the machines that answered. saved: the machines rows, to mark addresses already kept. subnets, arp, probe
    (ip -> bool) and rdns (ip -> name) stand in for the network in tests."""
    from concurrent.futures import ThreadPoolExecutor, wait
    nets = (local_subnets() if subnets is None else subnets)[:FIND_MAX_SUBNETS]
    probe = probe or _port_open
    targets = []
    for mine, net in nets:
        targets += [(str(h), net) for h in net.hosts() if str(h) != mine]
    with ThreadPoolExecutor(FIND_WORKERS) as ex:
        hits = [t for t, ok in zip(targets, ex.map(lambda t: probe(t[0]), targets)) if ok]
    table = arp_table() if arp is None else arp
    names = {}
    if hits:
        look = rdns or (lambda ip: socket.gethostbyaddr(ip)[0])
        ex = ThreadPoolExecutor(min(16, len(hits)))
        futs = {ex.submit(look, ip): ip for ip, _ in hits}
        done, _ = wait(futs, timeout=2)
        for f in done:
            try:
                names[futs[f]] = f.result() or ""
            except Exception:
                pass
        ex.shutdown(wait=False)
    kept = {(r.get("address") or "").strip(): r.get("name") or "" for r in saved or [] if isinstance(r, dict)}
    out = [{"address": ip, "mac": table.get(ip, ""), "name": names.get(ip, ""), "saved": kept.get(ip, ""),
            "broadcast": str(net.broadcast_address), "network": str(net)} for ip, net in hits]
    out.sort(key=lambda r: ipaddress.ip_address(r["address"]))
    return {"found": out, "networks": [str(n) for _, n in nets]}


def env_for_sessions(cfg):
    """What sessions' environment carries for the 3D review's renders (AOS_MACHINES; aos/geom.py reads it), from
    the trusted config only: {"rows": the machines this project sends blender-render to, "need": what a render
    reserves (tools.blender), "limits": this PC's headroom}. Empty when none takes renders."""
    import json
    rows = [m for m in for_project(cfg) if m.get("enabled") and "blender-render" in m.get("kinds", [])]
    if not rows:
        return ""
    return json.dumps({"rows": rows, "need": need_for(cfg, "blender-render"), "limits": limits_for(cfg),
                       "project": os.path.basename(str(getattr(cfg, "repo", "") or "").rstrip("\\/"))})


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
