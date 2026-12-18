"""The workspace ws_landing card on the page: it renders with its own buttons (Retry, Hold, and Revert all only
when the card offers it), each button posts {folder, set, act} to /api/workspaces/landing, disables the card's
buttons while the request runs, shows the endpoint's error on failure, and redraws on success.
The page's functions are run in node against a stub post(); no server is started.
Run: python tests/test_landing_card_ui.py"""
import os
import re
import shutil
import subprocess
import sys

from tool_skip import have

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK = os.path.join(ROOT, ".tmp", "landing-card-ui")

page = open(os.path.join(ROOT, "aos", "static", "index.html"), encoding="utf-8").read()
assert 'if (e.kind === "ws_landing") return wsLandingCard(e);' in page, "needCard does not route ws_landing"
assert "/api/workspaces/landing" in page, "the landing endpoint is not called from the page"
block = page[page.index("// --- ws action cards"):page.index("// --- end ws action cards")]
esc_line = next(l for l in page.splitlines() if l.startswith("const esc = "))
needcard = page[page.index("function needCard(e) {"):page.index("// --- ws action cards")]

JS = r'''
const assert = require("assert");
let postImpl = async () => {}, refreshed = 0;
const WS = {folder: "F:/ws"};
const posted = [];
async function post(url, body) { posted.push([url, body]); return postImpl(url, body); }
async function refreshWorkspace() { refreshed++; }
const unesc = s => s.replace(/&quot;/g, '"').replace(/&amp;/g, "&");
function fakeCard(html) {
  const buttons = [...html.matchAll(/<button[^>]*>/g)].map(() => ({disabled: false}));
  const box = {textContent: "x"};
  const card = {querySelector: () => box, querySelectorAll: () => buttons};
  return {btn: {closest: () => card}, buttons, box};
}
const ev = (ids, moved, held, text, extra = {}) => ({who: "workspace W", set: "cs1", moved, held, text,
  acts: ids.map(id => ({id, label: {retry: "Retry", hold: "Hold", revert_all: "Revert all"}[id]})), ...extra});
const LOCAL = ev(["retry", "revert_all", "hold"], {app: "applied"}, ["lib #4"],
  "Change set cs1 is partly landed. Landed: app (applied to the checkout). Held: lib #4. Push rejected by remote");
const PLAIN = ev(["retry", "hold"], {}, ["lib #4", "app #2"], "Change set cs1 did not land; nothing moved. Held: lib #4, app #2. Conflict");

// 1. Rendering: buttons, the title, the state and the reason; Revert all only when the card offers it.
let html = wsLandingCard(LOCAL);
for (const s of [">Retry<", ">Hold<", ">Revert all<", "Change set cs1 is partly landed.", "Landed: app (applied to the checkout)",
                 "Held: lib #4", "Push rejected by remote"]) assert.ok(html.includes(s), "missing " + s + " in " + html);
assert.ok(html.includes('class="b primary"') && html.includes("Retry"), "Retry is not the primary button");
html = wsLandingCard(PLAIN);
assert.ok(html.includes(">Retry<") && html.includes(">Hold<"), "plain card lacks Retry or Hold");
assert.ok(!html.includes("Revert all"), "Revert all shown outside Local Mode");
assert.ok(html.includes("Change set cs1 did not land.") && html.includes("Held: lib #4, app #2") && html.includes("Conflict"));
console.log("render: ok");

// 2. Each button posts its act to the endpoint with the folder and the set.
const expected = {retry: "retry", revert_all: "revert_all", hold: "hold"};
for (const card of [LOCAL, PLAIN]) {
  const html2 = wsLandingCard(card);
  const onclicks = [...html2.matchAll(/onclick="([^"]*)"/g)].map(m => unesc(m[1]));
  for (const code of onclicks) {
    const f = fakeCard(html2);
    posted.length = 0;
    await new Function("wsCardAct", "btn", "return " + code.replace("this", "btn"))(wsCardAct, f.btn);
    const want = [...html2.matchAll(/>([^<]+)<\/button>/g)].length;
    assert.strictEqual(posted.length, 1, code);
    assert.strictEqual(posted[0][0], "/api/workspaces/landing", code);
    assert.deepStrictEqual(posted[0][1].folder, "F:/ws");
    assert.strictEqual(posted[0][1].set, "cs1");
    assert.ok(Object.values(expected).includes(posted[0][1].act), code);
    assert.ok(want >= 2);
  }
}
console.log("buttons post the right body: ok");

// 3. While the request runs the card's buttons are disabled; on success the view is redrawn.
{
  const f = fakeCard(wsLandingCard(LOCAL));
  let release;
  postImpl = () => new Promise(r => { release = r; });
  refreshed = 0;
  const p = wsCardAct(f.btn, "/api/workspaces/landing", {set: "cs1", act: "retry"});
  assert.ok(f.buttons.length === 3 && f.buttons.every(b => b.disabled), "buttons not disabled while running");
  release();
  await p;
  assert.strictEqual(refreshed, 1, "no redraw on success");
}
console.log("disabled while running, redraw on success: ok");

// 4. On failure the endpoint's error text is shown and the buttons come back.
{
  const f = fakeCard(wsLandingCard(LOCAL));
  postImpl = async () => { throw new Error("change set cs1 is not waiting for you"); };
  refreshed = 0;
  await wsCardAct(f.btn, "/api/workspaces/landing", {set: "cs1", act: "retry"});
  assert.strictEqual(f.box.textContent, "change set cs1 is not waiting for you");
  assert.ok(f.buttons.every(b => !b.disabled), "buttons stayed disabled after a failure");
  assert.strictEqual(refreshed, 0);
}
console.log("failure shows the error and re-enables: ok");
// 5. ws_push: title, pushed shas, waiting, error; its buttons post {set, act} to the landing endpoint.
const pushCard = (state, acts, extra = {}) => ({who: "workspace W", kind: "ws_push", set: "cs2", state, roles: ["lib"],
  pushed: {app: "abcdef1234567"}, skipped: [], failed: [], error: "", text: "", acts, ...extra});
const PUSH_ASK = pushCard("ask", [{id: "push", label: "Push"}, {id: "dismiss", label: "Not now"}]);
const PUSH_FAIL = pushCard("failed", [{id: "retry", label: "Retry push"}, {id: "dismiss", label: "Not now"}],
  {failed: ["lib"], error: "rejected: non-fast-forward"});
html = needCard(PUSH_ASK);
for (const s of [">Push<", ">Not now<", "Change set cs2 is ready to push.", "Pushed: app abcdef1", "Waiting: lib"])
  assert.ok(html.includes(s), "ws_push ask missing " + s + " in " + html);
assert.ok(!html.includes("Retry"), "ws_push ask shows Retry");
html = needCard(PUSH_FAIL);
for (const s of [">Retry push<", ">Not now<", "Change set cs2 failed to push.", "Failed: lib", "rejected: non-fast-forward"])
  assert.ok(html.includes(s), "ws_push failed missing " + s + " in " + html);
for (const [card, want] of [[PUSH_ASK, ["push", "dismiss"]], [PUSH_FAIL, ["retry", "dismiss"]]]) {
  const h = needCard(card);
  const codes = [...h.matchAll(/onclick="([^"]*)"/g)].map(m => unesc(m[1]));
  assert.strictEqual(codes.length, 2, h);
  for (let i = 0; i < codes.length; i++) {
    const f = fakeCard(h);
    posted.length = 0;
    await new Function("wsCardAct", "btn", "return " + codes[i].replace("this", "btn"))(wsCardAct, f.btn);
    assert.deepStrictEqual(posted, [["/api/workspaces/landing", {folder: "F:/ws", set: "cs2", act: want[i]}]], codes[i]);
  }
}
console.log("ws_push: buttons and bodies: ok");

// 6. remote_push: a held push shows its reason and no Push button; decline stays.
const RP = {kind: "remote_push", who: "push: app/main", text: "Push 2 commits", acts: []};
html = needCard(RP);
assert.ok(html.includes("remotePush()") && html.includes(">Push<"), "an unheld push lost its Push button");
html = needCard({...RP, held: "Remote is ahead; pull first"});
assert.ok(!html.includes("remotePush()") && !html.includes(">Push<"), "a held push still shows Push");
assert.ok(html.includes("Remote is ahead; pull first") && html.includes(">Not now<") && html.includes("remoteAct('dismiss')"));
console.log("remote_push: held hides Push, decline kept: ok");
console.log("test_landing_card_ui: all ok");
'''

if os.path.isdir(WORK):
    shutil.rmtree(WORK)
os.makedirs(WORK)
script = os.path.join(WORK, "landing_card_ui.js")
with open(script, "w", encoding="utf-8") as f:
    f.write("(async () => {\n" + esc_line + "\n" + needcard + "\nfunction needNote(ph) { return ''; }\n" + block + "\n" + JS
            + "})().catch(e => { console.error(e); process.exit(1); });\n")

node = shutil.which("node")
if not have("node", node):
    shutil.rmtree(WORK, ignore_errors=True)
    sys.exit(0)
res = subprocess.run([node, script], capture_output=True, text=True)
sys.stdout.write(res.stdout)
if res.returncode != 0:
    sys.stderr.write(res.stderr)
    sys.exit(1)
shutil.rmtree(WORK, ignore_errors=True)
