import argparse
import sys
import webbrowser

from .app import App
from .server import bind, serve


def main():
    ap = argparse.ArgumentParser(prog="aos",
                                 description="Orchestrate Claude, Antigravity and Ollama agents on your git repos.")
    ap.add_argument("repo", nargs="?", help="optional: a git repository to open at start (you can open more in the app)")
    ap.add_argument("--port", type=int, default=8877)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    app = App()
    try:
        httpd = bind(app, a.port)
    except OSError:
        sys.exit(f"AOS: port {a.port} is in use. AOS may already be running: "
                 f"open http://127.0.0.1:{a.port}, or start this one with --port and another number.")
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
    try:
        serve(httpd, a.port)
    except KeyboardInterrupt:
        pass
    finally:
        app.shutdown()     # stop running sessions and any service AOS started (Ollama)


if __name__ == "__main__":
    main()
