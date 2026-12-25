"""The dashboard on the owner's phone over NordVPN Meshnet (Settings: Phone).

The dashboard page gives full control of AOS, so it goes to this PC and to one paired phone only. Off by
default; anything wrong or missing in the settings means off. The requests are checked in server.py
(make_handler with phone, PhoneServer).
"""
import hashlib
import hmac
import ipaddress
import re
import secrets
import threading
import time

import psutil

# Tests replace the names below. No setting, API call or environment variable reaches them.
MESHNET = ipaddress.ip_network("100.64.0.0/10")
CHECK_S = 5                        # seconds between looks at whether the address is on this PC
CODE_S = 600                       # how long a pairing code is valid
CODE_TRIES = 5                     # wrong tries before a code is void
_now = time.time


def _addresses():
    """[(adapter, IPv4 address)] of this PC."""
    return [(name, a.address) for name, addrs in psutil.net_if_addrs().items()
            for a in addrs if a.family.name == "AF_INET"]


def _meshnet_ip(value):
    """value as one IPv4 address inside Meshnet's range, or "" when it is anything else."""
    try:
        ip = ipaddress.IPv4Address(value.strip()) if isinstance(value, str) else None
    except ValueError:
        return ""
    return str(ip) if ip is not None and ip in MESHNET else ""


def normalize(d):
    """The saved settings as they may be used. A bad value anywhere turns the phone dashboard off."""
    d = d if isinstance(d, dict) else {}
    address, phone_ip, dev = _meshnet_ip(d.get("address")), _meshnet_ip(d.get("phone_ip")), d.get("device")
    good = bool(address and phone_ip and address != phone_ip)
    if dev is not None:
        ok = (good and isinstance(dev, dict) and dev.get("ip") == phone_ip
              and isinstance(dev.get("hash"), str) and re.fullmatch(r"[0-9a-f]{64}", dev["hash"])
              and type(dev.get("paired")) in (int, float) and 0 <= dev["paired"] < 1e11)
        dev = {"hash": dev["hash"], "ip": phone_ip, "paired": dev["paired"]} if ok else None
        good = good and bool(ok)
    return {"on": good and d.get("on") is True, "address": address, "phone_ip": phone_ip, "device": dev}


class PhoneDash:
    """Serves the dashboard on this PC's Meshnet address, to one paired phone. The 127.0.0.1 server never
    depends on it."""

    def __init__(self, app, port):
        self.app, self.port = app, port
        self._lock = threading.RLock()      # settings["phone_dashboard"] and the code
        self._code = None                   # {"code", "expires", "tries"}, in memory only
        self._httpd = self._thread = None   # touched only by the listener thread
        self._error = ""
        self._unsaved = ""                  # why the settings file does not hold the settings in memory
        self._stopping = False
        self._wake = threading.Event()
        self._cv = threading.Condition()
        self._asked = self._done = 0        # save() waits until the listener thread has acted on it
        app.settings["phone_dashboard"] = normalize(app.settings.get("phone_dashboard"))
        self._runner = threading.Thread(target=self._run, daemon=True, name="phone-dashboard")
        self._runner.start()

    # -- settings
    def cfg(self):
        return normalize(self.app.settings.get("phone_dashboard"))

    def candidates(self):
        """This PC's Meshnet addresses, NordVPN's adapters first."""
        out = [{"address": a, "adapter": name} for name, a in _addresses() if _meshnet_ip(a)]
        return sorted(out, key=lambda c: "nord" not in c["adapter"].lower())

    def save(self, on, address, phone_ip):
        if not isinstance(on, bool):
            raise ValueError("on must be true or false")
        with self._lock:
            cur = self.cfg()
            try:
                new = self._checked(on, address, phone_ip, cur)
            except ValueError:
                if on or not cur["on"]:
                    raise
                new = cur                   # turning off always works, whatever the address fields hold
            same = (new["address"], new["phone_ip"]) == (cur["address"], cur["phone_ip"])
            if not on or not same:
                self._code = None
            self.app.settings["phone_dashboard"] = {"on": on, "address": new["address"], "phone_ip": new["phone_ip"],
                                                    "device": cur["device"] if same else None}
            written = self._write()
            if on and not written:          # never on when that could not be saved; off stays off
                self.app.settings["phone_dashboard"] = cur
            elif not same:
                self._drop()
            asked = self._poke()
        if on and not written:
            raise ValueError("AOS could not save the phone settings, so nothing was changed. Try again.")
        with self._cv:                      # so the reply says whether it is listening
            self._cv.wait_for(lambda: self._done >= asked or self._stopping, 3)

    def _write(self):
        """Save the settings file. When that fails, memory still rules, and the listener thread tries again:
        an old pairing left in the file would be back after a restart."""
        try:
            self.app._save()
            self._unsaved = ""
        except Exception as e:
            self._unsaved = (f"Could not write the phone settings: {getattr(e, 'strerror', None) or e}. AOS keeps "
                             "trying. Until it works, a restart brings the old settings back.")
        return not self._unsaved

    def _drop(self):
        """Close the phone's open connections, all but the one whose request this is."""
        httpd = self._httpd
        if httpd:
            httpd.drop()

    def _checked(self, on, address, phone_ip, cur):
        out = {}
        for key, value, whose in (("address", address, "This PC's"), ("phone_ip", phone_ip, "The phone's")):
            text = value.strip() if isinstance(value, str) else value
            if text in ("", None):
                if on:
                    raise ValueError(f"{whose} Meshnet address is missing")
                out[key] = ""
                continue
            out[key] = _meshnet_ip(text)
            if not out[key]:
                raise ValueError(f"{whose} address must be one Meshnet address, such as 100.101.102.103 "
                                 "(from 100.64.0.0 to 100.127.255.255)")
        if out["address"] and out["address"] == out["phone_ip"]:
            raise ValueError("The phone and this PC cannot have the same address")
        if out["address"] and out["address"] != cur["address"] \
                and out["address"] not in [c["address"] for c in self.candidates()]:
            raise ValueError(f"{out['address']} is not an address of this PC. Is Meshnet on in NordVPN?")
        return out

    # -- pairing
    def _live_code(self):
        c = self._code
        if c and (_now() >= c["expires"] or not self.cfg()["on"]):
            c = self._code = None
        return c

    def start_pairing(self):
        with self._lock:
            if not self.cfg()["on"]:
                raise ValueError("Turn on the dashboard on your phone first")
            self._code = {"code": f"{secrets.randbelow(10 ** 8):08d}", "expires": _now() + CODE_S, "tries": 0}

    def try_pair(self, ip, code):
        """The new phone's secret, for its cookie. ValueError says why not. Only its hash is kept."""
        with self._lock:
            cfg, c = self.cfg(), self._live_code()
            if not cfg["on"] or ip != cfg["phone_ip"]:
                raise ValueError("This phone cannot be paired")
            if not c:
                raise ValueError("There is no valid code now. Get a new one on the PC.")
            given = re.sub(r"\s", "", code) if isinstance(code, str) else ""
            if not hmac.compare_digest(given.encode("utf-8", "replace"), c["code"].encode()):
                c["tries"] += 1
                if c["tries"] >= CODE_TRIES:
                    self._code = None
                    raise ValueError("Too many wrong codes. Get a new one on the PC.")
                raise ValueError("That code is not right")
            self._code = None
            secret = secrets.token_urlsafe(32)
            self.app.settings["phone_dashboard"] = dict(cfg, device={
                "hash": hashlib.sha256(secret.encode()).hexdigest(), "ip": ip, "paired": _now()})
            if not self._write():
                self.app.settings["phone_dashboard"] = cfg
                raise ValueError("AOS could not save the pairing. Get a new code on the PC and try again.")
            self._drop()
            return secret

    def unpair(self):
        with self._lock:
            self._code = None
            self.app.settings["phone_dashboard"] = dict(self.cfg(), device=None)
            self._write()                   # a failure shows in status()
            self._drop()

    def peer_ok(self, ip, address):
        """May this peer talk to the listener on address at all?"""
        cfg = self.cfg()
        return cfg["on"] and cfg["address"] == address and ip == cfg["phone_ip"]

    def allowed(self, ip, cookie_secret):
        cfg = self.cfg()
        dev = cfg["device"]
        if not (cfg["on"] and dev and cookie_secret and ip == dev["ip"] == cfg["phone_ip"]):
            return False
        return hmac.compare_digest(hashlib.sha256(cookie_secret.encode("utf-8", "replace")).hexdigest(), dev["hash"])

    def status(self):
        with self._lock:
            cfg, c = self.cfg(), self._live_code()
            c = dict(c) if c else None
        dev, addr, phone, thread = cfg["device"], cfg["address"], cfg["phone_ip"], self._thread
        firewall = ('New-NetFirewallRule -DisplayName "AOS phone dashboard" -Direction Inbound -Action Allow '
                    f"-Protocol TCP -LocalAddress {addr} -LocalPort {self.port} -RemoteAddress {phone}")
        return {"on": cfg["on"], "address": addr, "phone_ip": phone, "port": self.port,
                "candidates": self.candidates(), "listening": bool(cfg["on"] and thread and thread.is_alive()),
                "error": " ".join(e for e in (self._unsaved, self._error if cfg["on"] else "") if e),
                "url": f"http://{addr}:{self.port}/" if addr else "",
                "paired": bool(dev), "paired_at": dev["paired"] if dev else None,
                "code": c["code"] if c else "", "code_expires": c["expires"] if c else None,
                "firewall": firewall if addr and phone else ""}

    # -- listener
    def _poke(self):
        with self._cv:
            self._asked += 1
            asked = self._asked
        self._wake.set()
        return asked

    def _run(self):
        while not self._stopping:
            asked = self._asked
            try:
                self._look()
            except Exception as e:          # fail closed, and try again at the next look
                self._error = f"{type(e).__name__}: {e}"
                self._close()
            with self._cv:
                self._done = asked
                self._cv.notify_all()
            self._wake.wait(CHECK_S)
            self._wake.clear()
        self._close()
        self._write_again()

    def _write_again(self):
        if self._unsaved:
            with self._lock:
                self._write()

    def _look(self):
        self._write_again()
        cfg = self.cfg()
        want = cfg["address"] if cfg["on"] else ""
        here = bool(want) and want in [c["address"] for c in self.candidates()]
        if self._httpd and not (here and self._httpd.server_address[0] == want and self._thread.is_alive()):
            self._close()
        if not want:
            self._error = ""
        elif not here:
            self._error = f"{want} is not on this PC now. Is Meshnet on in NordVPN? AOS keeps trying."
        elif not self._httpd:
            from .server import bind_phone
            try:
                httpd = bind_phone(self.app, self, want, self.port)
            except OSError as e:
                self._error = f"Could not listen on {want}, port {self.port}: {e.strerror or e}. AOS keeps trying."
                return
            self._httpd = httpd
            self._thread = threading.Thread(target=httpd.serve_forever, args=(0.25,), daemon=True, name="phone-listener")
            self._thread.start()
            self._error = ""

    def _close(self):
        httpd, thread, self._httpd, self._thread = self._httpd, self._thread, None, None
        if httpd:
            if thread and thread.is_alive():
                httpd.shutdown()
            httpd.server_close()

    def stop(self):
        self._stopping = True
        self._poke()
        self._runner.join(10)
