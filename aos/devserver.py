"""The project's dev server (web pack), run by AOS and not by the agent.

AOS starts the configured command in a prepared worktree, with the worktree's own port in PORT and AOS_PORT,
waits until the URL answers (any HTTP status counts), and stops the whole process tree when the session or
the batch run ends. The output goes to a log the item can open. It never starts on the AOS dashboard's port,
and the URL must be on this machine."""
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

import psutil

from . import wtsetup
from .hardware import Hardware

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


class DevServerError(wtsetup.SetupError):
    """The dev server could not be started or never answered: an infrastructure failure, not the agent's."""


def fill(text, port):
    return str(text).replace("{port}", str(port))


def url_port(url):
    try:
        u = urlsplit(url)
        return u.port or (443 if u.scheme == "https" else 80), (u.hostname or "").lower()
    except ValueError:
        return None, ""


def vet(argv, url, port, dashboard_port):
    """The plain reason this server may not start, or ''."""
    if not argv:
        return "dev_server.command is empty"
    if wtsetup.has_shell_words(argv) or os.path.basename(argv[0]).lower().rsplit(".", 1)[0] in wtsetup.SHELLS:
        return ("dev_server.command is run without a shell, so it cannot use &&, | or a shell program. "
                "Put the steps in one script and run that")
    if port is None:
        return "no port: turn on Ports under Preparing worktrees, the dev server needs its own"
    if port == dashboard_port:
        return f"port {port} is the AOS dashboard's: the dev server never starts there"
    uport, host = url_port(url)
    if host not in LOCAL_HOSTS:
        return f"dev_server.url must be on this machine (localhost or 127.0.0.1), not {host or url}"
    if uport == dashboard_port:
        return f"dev_server.url points at the AOS dashboard's port {uport}"
    return ""


def answers(url, timeout=2.0):
    """True when something answers the URL with any HTTP status."""
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):
        return False


class DevServer:
    def __init__(self, argv, cwd, env, log_path, url, port):
        self.argv, self.cwd, self.env, self.log_path, self.url, self.port = argv, cwd, env, log_path, url, port
        self.proc = None

    def start(self, timeout_s, poll=0.3, cancel=None):
        """Start it and wait for the URL. Raises DevServerError (after stopping it) when the command cannot
        run, exits early or never answers, or when cancel() says so; the message ends with the log's tail."""
        prog = shutil.which(self.argv[0])
        if not prog:
            raise DevServerError(f"dev server: '{self.argv[0]}' was not found on PATH",
                                 {"error": f"dev server: '{self.argv[0]}' was not found on PATH"})
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        with open(self.log_path, "wb") as log:
            log.write(f"$ {' '.join(self.argv)}\n(cwd {self.cwd}, port {self.port})\n\n".encode())
            log.flush()
            self.proc = subprocess.Popen([prog, *self.argv[1:]], cwd=self.cwd, env=self.env,
                                         stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                         creationflags=NO_WINDOW | NEW_GROUP)
        end = time.time() + timeout_s
        while True:
            if cancel and cancel():
                self._fail("the start was cancelled")
            code = self.proc.poll()
            if code is not None:
                self._fail(f"the dev server exited with code {code} before {self.url} answered")
            if answers(self.url):
                return
            if time.time() > end:
                self._fail(f"the dev server did not answer at {self.url} within {timeout_s} s")
            time.sleep(poll)

    def _fail(self, why):
        self.stop()
        msg = f"{why}. End of its log:\n{wtsetup.log_tail(self.log_path, 600)}"
        raise DevServerError(msg, {"ok": False, "error": msg})

    def stop(self, stop_wait=10):
        """Stop the server and everything it started."""
        p, self.proc = self.proc, None
        if p is None:
            return
        try:
            tree = [psutil.Process(p.pid)]
            tree += tree[0].children(recursive=True)
        except psutil.Error:
            tree = []
        Hardware.kill_tree(p.pid)
        # Stopped means gone: wait for the whole tree to exit, then kill what is left and wait again.
        _, alive = psutil.wait_procs(tree, timeout=stop_wait)
        for q in alive:
            try:
                q.kill()
            except psutil.Error:
                pass
        if alive:
            psutil.wait_procs(alive, timeout=stop_wait)
        try:
            p.wait(timeout=stop_wait)
        except subprocess.TimeoutExpired:
            pass
