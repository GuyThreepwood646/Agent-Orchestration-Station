"""Manual check of the Jira MCP fetch against a real Atlassian site. Skipped (exit 0) unless AOS_LIVE_JIRA_KEY
is set. It starts the real claude CLI once, which talks to Atlassian through the MCP server you added to Claude
Code and signed in to with /mcp. Read-only. Not part of any test run.

    set AOS_LIVE_JIRA_KEY=PROJ-123          (optional: AOS_LIVE_JIRA_SERVER, default atlassian)
    python tests/live_jira_mcp.py"""
import os
import shutil
import sys
import tempfile

key = os.environ.get("AOS_LIVE_JIRA_KEY", "").strip()
if not key:
    print("skipped: set AOS_LIVE_JIRA_KEY to a ticket key (such as PROJ-123) to run this against a real site")
    sys.exit(0)
from tool_skip import have  # noqa: E402

if not have("claude", shutil.which("claude")):
    sys.exit(0)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aos import config  # noqa: E402
from aos.trackers import Ref, TrackerError, jira_mcp  # noqa: E402

repo = os.getcwd()
proj = {"jira": {"source": "mcp", "mcp_server": os.environ.get("AOS_LIVE_JIRA_SERVER", "atlassian")}}
ctx = {"repo": repo, "provider": config.DEFAULTS["providers"]["claude"],
       "aos_dir": os.path.join(tempfile.gettempdir(), "aos-live-jira")}
t = jira_mcp.JiraMcpTracker({}, proj, ctx)
if not t.configured():
    print(f"not set up: server {t.project['mcp_server']!r} is not defined for {repo} (claude mcp add ...), or claude is missing")
    sys.exit(1)
print("command:", " ".join(t.command("<mcp.json>")))
try:
    tk = t.fetch(Ref("jira", key))
except TrackerError as e:
    print(f"failed: {e.reason} (status {e.status})")
    sys.exit(1)
print(f"{tk.key}: {tk.summary}\nstatus {tk.status}, type {tk.type}, {len(tk.comments)} comments, "
      f"{len(tk.children)} children, {len(tk.attachments)} attachments")
