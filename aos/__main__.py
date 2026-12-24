import argparse
import sys
import threading
import webbrowser


def main():
    ap = argparse.ArgumentParser(prog="aos",
                                 description="Orchestrate Claude, Antigravity and Ollama agents on your git repos.")
    ap.add_argument("repo", nargs="?", help="optional: a git repository to open at start (you can open more in the app)")
    ap.add_argument("--port", type=int, default=8877)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--dev", action="store_true",
                    help="dev mode: restart AOS when its code changes; running agent sessions carry on")
    a = ap.parse_args()
    if a.dev:
        # The supervisor must not import AOS's own modules: those are the code it restarts.
        from . import supervisor
        sys.exit(supervisor.main(a))
    worker(a)


def worker(a):
    from .app import App
    from .server import bind, serve
    app = App()
    try:
        httpd = bind(app, a.port)
    except OSError:
        sys.exit(f"AOS: port {a.port} is in use. AOS may already be running: "
                 f"open http://127.0.0.1:{a.port}, or start this one with --port and another number.")
    app.request_stop = lambda: threading.Thread(target=httpd.shutdown, daemon=True).start()
    app.start_dev()             # no-op unless the dev supervisor started this process
    app.start_phone()
    for msg in app.reopen_last():
        print(f"AOS: could not reopen {msg}", file=sys.stderr)
    if a.repo:
        try:
            app.open(a.repo)
        except Exception as e:
            print(f"AOS: could not open {a.repo}: {e}", file=sys.stderr)
    if not a.no_browser:
        webbrowser.open(f"http://127.0.0.1:{a.port}")
    try:                        # last: the phone reaches nothing before the repos are open
        app.start_phone_dash(a.port)
    except Exception as e:      # this dashboard never depends on the phone's
        print(f"AOS: the dashboard on the phone did not start: {e}", file=sys.stderr)
    handover = False
    try:
        serve(httpd, a.port)
    except KeyboardInterrupt:
        pass
    finally:
        handover = app.reload_state == "restarting"
        app.shutdown(handover=handover)     # a full shutdown also stops the sessions and services AOS started
    if handover:
        sys.exit(3)                         # the dev supervisor starts a new worker on the new code


if __name__ == "__main__":
    main()
