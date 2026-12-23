"""TEMPORARY (2026-12-23): a snapshot of what the PC is doing while making a worktree is slow, to find why copies
of a large project sometimes take minutes (orchestration/full-audit/evidence/slow-copies.md).
Review after 10 records or on 2027-01-06, whichever comes first; then remove all of it:
  - this module, aos/slowlog.py
  - its calls in aos/engine.py (search for "slowlog": the import, Engine._slow and its three uses)
  - the setting slow_copy_log in aos/config.py
  - its row in docs/configuration.md
  - tests/test_slowlog.py
  - the log file .aos/logs/slow-copies.jsonl in each project
A copy, a reuse of a parked folder or a spare folder that is still running after THRESHOLD_S gets one snapshot on
its own thread (at most one every GAP_S per AOS, never two at once, about 5 s in all). Fast copies cost one timer.
Names only: no command lines, environment or paths. Failures are swallowed after one log line."""
import contextlib
import json
import os
import subprocess
import sys
import threading
import time

import psutil

THRESHOLD_S = 120
GAP_S = 600
KEEP = 50
SAMPLE_S = 1.0
BUDGET_S = 5.0
FILE = "slow-copies.jsonl"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_busy = threading.Lock()             # one snapshot at a time
_last = [0.0]                        # when the last one began
_file_lock = threading.Lock()


def _procs_nt():
    """{pid: (name, cpu seconds, io bytes)} for every process from one NtQuerySystemInformation call (Windows, no
    admin needed, protected processes included). psutil asks each process in turn: about 7 ms each, 3 s a pass."""
    import ctypes
    import struct
    ntdll = ctypes.WinDLL("ntdll")
    size = ctypes.c_ulong(1 << 20)
    for _ in range(5):
        buf = ctypes.create_string_buffer(size.value)
        st = ntdll.NtQuerySystemInformation(5, buf, size, ctypes.byref(size))   # SystemProcessInformation
        if st == 0:
            break
        if st & 0xFFFFFFFF != 0xC0000004:                                        # anything but "too small"
            raise OSError(f"NtQuerySystemInformation {st & 0xFFFFFFFF:#x}")
        size = ctypes.c_ulong(size.value + (1 << 16))
    else:
        raise OSError("NtQuerySystemInformation: buffer")
    raw, out, off = buf.raw, {}, 0
    while True:
        nxt = struct.unpack_from("<I", raw, off)[0]
        user, kernel = struct.unpack_from("<qq", raw, off + 40)
        nlen, ptr = struct.unpack_from("<H6xQ", raw, off + 56)
        pid = struct.unpack_from("<Q", raw, off + 80)[0]
        rd, wr = struct.unpack_from("<qq", raw, off + 232)
        name = ctypes.wstring_at(ptr, nlen // 2) if ptr and nlen else ("System Idle Process" if pid == 0 else "?")
        out[pid] = (name, (user + kernel) / 1e7, rd + wr)
        if not nxt:
            return out, 0
        off += nxt


def _procs():
    """{pid: (name, cpu seconds, io bytes or None)}; io_counters of protected processes needs admin."""
    if os.name == "nt" and sys.maxsize > 2**32:
        return _procs_nt()
    out, denied = {}, 0
    for p in psutil.process_iter(["name"]):
        try:
            ct = p.cpu_times()
            cpu = ct.user + ct.system
        except psutil.Error:
            continue
        try:
            io = p.io_counters()
            io = io.read_bytes + io.write_bytes
        except psutil.Error:
            io, denied = None, denied + 1
        out[p.pid] = (p.info["name"] or "?", cpu, io)
    return out, denied


def snapshot(state=None):
    """What the PC is doing now, sampled over SAMPLE_S. state(): AOS's own figures (sessions, other copies)."""
    t_start, rec, admin = time.time(), {}, []
    cpu_n = psutil.cpu_count() or 1
    psutil.cpu_percent(None)
    d0 = psutil.disk_io_counters()
    p0, _ = _procs()
    time.sleep(SAMPLE_S)
    d1 = psutil.disk_io_counters()
    p1, denied = _procs()
    dt = max(time.time() - t_start, 0.001)
    rec["cpu_pct"] = psutil.cpu_percent(None)
    rec["mem_free_gb"] = round(psutil.virtual_memory().available / 2**30, 1)
    if d0 and d1:
        n = (d1.read_count - d0.read_count) + (d1.write_count - d0.write_count)
        ms = (d1.read_time - d0.read_time) + (d1.write_time - d0.write_time)
        rec["disk"] = {"read_mb_s": round((d1.read_bytes - d0.read_bytes) / dt / 2**20, 1),
                       "write_mb_s": round((d1.write_bytes - d0.write_bytes) / dt / 2**20, 1),
                       "ops_s": round(n / dt), "avg_ms_per_op": round(ms / n, 2) if n else 0,
                       "busy_pct": min(100, round(ms / (dt * 1000) * 100))}
    cpu, io = [], []
    for pid, (name, c1, i1) in p1.items():
        if pid in p0 and pid:
            cpu.append((round((c1 - p0[pid][1]) / dt * 100 / cpu_n, 1), name, pid))
            if i1 is not None and p0[pid][2] is not None:
                io.append((round((i1 - p0[pid][2]) / dt / 2**20, 2), name, pid))
    rec["top_cpu_pct"] = [{"name": n, "pid": p, "pct": c} for c, n, p in sorted(cpu, reverse=True)[:10]]
    rec["top_io_mb_s"] = [{"name": n, "pid": p, "mb_s": v} for v, n, p in sorted(io, reverse=True)[:10]]
    msm = [c for c, n, p in cpu if n.lower() == "msmpeng.exe"]
    if msm:
        rec["msmpeng_cpu_pct"] = msm[0]
    else:
        admin.append("MsMpEng CPU (not readable or not running)")
    if denied:
        admin.append(f"disk I/O of {denied} processes")
    t = time.perf_counter()
    try:
        subprocess.run(["git", "--version"], capture_output=True, timeout=3, creationflags=NO_WINDOW)
        rec["git_version_ms"] = round((time.perf_counter() - t) * 1000)
    except (OSError, subprocess.SubprocessError):
        rec["git_version_ms"] = None
    if state:
        rec.update(state())
    rec["needs_admin_left_out"] = admin
    rec["snapshot_s"] = round(time.time() - t_start, 2)
    return rec


def _upsert(path, rec):
    """Write rec (replacing the line with its id), keeping the newest KEEP records."""
    with _file_lock:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            with open(path, encoding="utf-8") as f:
                rows = [json.loads(x) for x in f if x.strip()]
        except (OSError, ValueError):
            rows = []
        rows = [r for r in rows if r.get("id") != rec["id"]] + [rec]
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows[-KEEP:])


@contextlib.contextmanager
def watch(logs_dir, kind, who, on=True, state=None, log=None):
    """Around making one worktree. kind: copy, reuse or spare; who: the session (s12) or "spare". Never waits for
    the snapshot: a hung or failing one cannot hold up the start, a drain or a shutdown."""
    if not on:
        yield
        return
    path, t0, box = os.path.join(logs_dir, FILE), time.time(), {}
    def fire():
        if not _busy.acquire(blocking=False):
            return
        try:
            if time.time() - _last[0] < GAP_S:
                return
            _last[0] = time.time()
            rec = {"id": f"{int(t0 * 1000)}-{who}", "at": time.strftime("%Y-%m-%d %H:%M:%S"), "who": who,
                   "kind": kind, "seconds_so_far": round(time.time() - t0)}
            rec.update(snapshot(state))
            with _file_lock:
                box["rec"] = rec
                if "total_s" in box:
                    rec["total_s"] = box["total_s"]
            _upsert(path, rec)
        except Exception as e:
            if log:
                log(f"slow-copy snapshot failed: {type(e).__name__}: {e}")
        finally:
            _busy.release()
    timer = threading.Timer(THRESHOLD_S, fire)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()
        try:
            with _file_lock:
                box["total_s"] = round(time.time() - t0, 1)
                rec = box.get("rec")
                if rec is not None:
                    rec["total_s"] = box["total_s"]
            if rec is not None:
                _upsert(path, rec)
        except Exception as e:
            if log:
                log(f"slow-copy record failed: {type(e).__name__}: {e}")
