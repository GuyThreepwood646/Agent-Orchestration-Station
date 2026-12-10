"""Stand-in for a CLI that may be signed out. argv: <signed-in flag file> [fake_agent args...].

Without the flag file it does what Antigravity does when signed out: prints its sign-in prompt and waits
(here 60 seconds) for a code that never comes. With the flag file it is fake_agent.py.
"""
import os
import runpy
import sys
import time

flag = sys.argv[1]
if not os.path.exists(flag):
    print("Authentication required. Please visit the URL to log in:", flush=True)
    print("  https://accounts.example.test/o/oauth2/auth?state=x", flush=True)
    print("Waiting for authentication (timeout 60s)...", flush=True)
    time.sleep(60)
    print("error: authentication failed or timed out", flush=True)
    sys.exit(1)
sys.argv = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_agent.py")] + sys.argv[2:]
runpy.run_path(sys.argv[0], run_name="__main__")
