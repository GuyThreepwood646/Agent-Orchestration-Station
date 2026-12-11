"""Stand-in for a project's dev server: listens on the port given as --port (it must equal $PORT), answers every
request with 404 (any status counts as up), and starts a child that outlives it unless the whole tree is stopped.
FAKE_DEV_MODE=never makes it listen on nothing at all. Every start is recorded in $FAKE_DEV_PIDS."""
import http.server
import json
import os
import subprocess
import sys
import time

port = int(sys.argv[sys.argv.index("--port") + 1])
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
with open(os.environ["FAKE_DEV_PIDS"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"pid": os.getpid(), "child": child.pid, "port": port, "env_port": os.environ.get("PORT"),
                        "aos_port": os.environ.get("AOS_PORT"), "cwd": os.getcwd()}) + "\n")
if os.environ.get("FAKE_DEV_MODE") == "never":
    print("compiling... still compiling...", flush=True)
    print("ERROR: could not bind the port (fake)", flush=True)
    time.sleep(600)


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def log_message(self, *a):
        pass


http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
