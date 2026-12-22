"""The page's polling: while a refresh is under way a poll starts none (slow answers would pile up), and a refresh
asked for by a click then runs once more after it. A refresh that fails does not stop the polling.
Run: python tests/test_poll_ui.py"""
import os
import shutil
import subprocess
import sys

from tool_skip import have

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
page = open(os.path.join(ROOT, "aos", "static", "index.html"), encoding="utf-8").read()
assert "setInterval(poll, 2000)" in page and "setInterval(refresh," not in page
block = page[page.index("let refreshing = false"):page.index("const REFRESH_LIMIT")]
JS = r'''
const assert = require("assert");
const waiting = [];
let runs = 0;
function refreshOnce() { runs++; return new Promise((ok, no) => waiting.push({ok, no})); }
const tick = () => new Promise(r => setImmediate(r));
(async () => {
  poll(); poll(); poll();
  assert.equal(runs, 1, "polls piled up");
  waiting.shift().ok(); await tick();
  assert.equal(runs, 1, "a skipped poll must not run later");
  poll(); refresh(); refresh();
  assert.equal(runs, 2);
  waiting.shift().ok(); await tick();
  assert.equal(runs, 3, "a click during a refresh gets one fresh result");
  waiting.shift().ok(); await tick();
  assert.equal(runs, 3);
  refresh().catch(() => {}); waiting.shift().no(new Error("x")); await tick();
  poll();
  assert.equal(runs, 5, "a failure stopped the polling");
  console.log("OK polling");
})().catch(e => { console.error(e); process.exit(1); });
'''
node = shutil.which("node")
if not have("node", node):
    sys.exit(0)
sys.exit(subprocess.run([node, "-e", block + JS]).returncode)
