"""The New project wizard's screens (aos/static/wizard.js): each screen is built in each of its states
from recorded replies, what people and models wrote is escaped, buttons post what the routes expect, and a project
without a wizard makes no request. The page's functions run in node against stubs; no server is started.
Run: python tests/test_wizard_ui.py"""
import os
import shutil
import subprocess
import sys

from tool_skip import have

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK = os.path.join(ROOT, ".tmp", "wizard-ui")


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


page = read("aos", "static", "index.html")
for hook in ('href="/static/wizard.css"', 'src="/static/wizard.js"', 'id="newProjectBtn"', 'data-tab="plan" id="wzTab"',
             'data-pane="plan"', 'id="wzStrip"', 'id="wzMain"', 'id="wzStart"', "return wizardCard(e)",
             "wizardRender()", "wizardShown(e)"):
    assert hook in page, "index.html lacks " + hook
lines = page.splitlines()
helpers = "\n".join(next(l for l in lines if l.startswith(p)) for p in ("const esc = ", "const md = "))
needcard = page[page.index("function needCard(e) {"):page.index("// --- ws action cards")]

JS = r'''
const assert = require("assert");
const has = (h, ...xs) => xs.forEach(x => assert.ok(h.includes(x), "missing " + x + " in " + h));
const lacks = (h, ...xs) => xs.forEach(x => assert.ok(!h.includes(x), "unexpected " + x + " in " + h));
const EVIL = '<img src=x onerror="a()">';
const clean = h => lacks(h, "<img");

// Needs you: each wizard kind has an act and a decline, and the page routes it here.
for (const kind of WZ_CARDS) {
  const h = needCard({kind, key: kind, who: EVIL, text: EVIL, ts: 1, matter: 3, epic: "E2", limit: 20, stage: "product"});
  clean(h);
  assert.ok((h.match(/data-wz=/g) || []).length >= 2, kind + " needs an act and a decline: " + h);
}
has(needCard({kind: "wizard_epic", key: "e", text: "", epic: "E2"}), "What did you learn?", "Plan it", "Stop here");

// Start dialog: empty, checking, refused, creating, failed, ready.
has(wzStartHtml({phase: "", check: null}), "Type an idea");
has(wzStartHtml({phase: "checking"}), "Checking");
has(wzStartHtml({phase: "creating"}), "Creating");
const refused = wzStartHtml({check: {ok: false, why: EVIL, existing: true, path: "F:/x"}});
has(refused, "Open it as an existing project"); clean(refused);
const failed = wzStartHtml({phase: "failed", why: "Made: F:/x/a. git init failed " + EVIL}); has(failed, "not created", "Made:"); clean(failed);
has(wzStartHtml({check: {ok: true, path: "F:/x/a"}}), "F:/x/a", "AOS will", "first commit");
has(wzDrivesHtml([{path: "C:/", free_gb: 5, system: true}], 10), "system drive", "low space");

// Basics: first time and edited later.
const first = wzBasicsHtml({}, {unity: ["6000.4"]}, [], {app: ["quick", "standard"], game: ["quick"]});
for (const [k] of WZ_TOPICS) has(first, "wzTopic-" + k);
has(first, "stages: explore, brief", "stages: quick", "$", "6000.4"); lacks(first, "reopen", 'value="thorough"');
has(first, 'value="standard" checked');
const only = wzDepthsHtml({app: ["quick"]}, "app", ""); has(only, 'value="quick" checked'); lacks(only, "standard");
const later = wzBasicsHtml({depth: "quick", why: EVIL}, null, ["product", "epics"]); has(later, "Reopened: product, epics"); clean(later);

// Stage: every state.
const coach = {who: "coach", text: "**Hi** " + EVIL, ask: {question: "Where?", options: ["Browser", "Server"], recommend: 0, why: "No accounts"}};
const base = {id: "product", status: "open", turns: [coach], checks: [], docs: [{path: "docs/planning/product.md", text: "# P\n<!-- open -->", approved: null, sections: [{name: "Week", open: true}]}]};
const cases = {
  todo: {...base, status: "todo", turns: [], docs: []},
  working: {...base, live: "Writing " + EVIL},
  turn: base,
  failed: {...base, failed: {reason: "timed out", text: "my words"}},
  waiting: {...base, pending: {text: "kept words", why: "usage limit"}},
  ready: {...base, docs: [{path: "d.md", text: "done", sections: [{name: "Week", open: false}]}]},
  approved: {...base, status: "approved"},
  skipped: {...base, status: "skipped"}};
for (const [want, d] of Object.entries(cases)) {
  const state = wzStageState(d, false);
  assert.strictEqual(state, want);
  const h = wzStageBarHtml(d, state, null) + wzTurnsHtml(d, state) + wzDocsHtml(d);
  has(h, WZ_STATUS[want]); clean(h);
}
assert.strictEqual(wzStageState(base, true), "working");
has(wzTurnsHtml(base, "turn"), "Browser (recommended)", 'data-text="Server"', "You decide", "<b>Hi</b>");
lacks(wzTurnsHtml(base, "working"), "You decide");
lacks(wzStageBarHtml(base, "turn", null), "Skip this stage");
has(wzStageBarHtml({...base, optional: true}, "turn", null), "Skip this stage");
has(wzStageBarHtml(cases.working, "working", null), 'data-wz="stop"');
has(wzStageBarHtml(cases.approved, "approved", null), "Reopen");
has(wzDocsHtml(base), "Week (open)");
has(wzDocsHtml({docs: [{path: "a", text: "one\ntwo", approved: "one\nold", sections: []}]}), 'class="add">+ two', 'class="del">- old');
const bad = wzStageBarHtml(base, "turn", {ok: false, problems: [{level: "error", doc: "a.md", where: "Week", text: EVIL}], conflict: true});
has(bad, "Ask it to fix these", "Keep my edit"); clean(bad);

// Plan tab: planning, launching with ticks, building, abandoned.
const plan = (state, extra = {}) => ({wizard: {state, path: "app", depth: "quick", stages: {quick: {hashes: {"docs/planning/product.md": "h"}}}, ...extra},
  stages: [{id: "quick", label: "Quick", status: "approved", open: 0}],
  epics: [{id: "E1", name: EVIL, outcome: "Plan a week", done: ["It stays"], thin: false}, {id: "E2", name: "List", outcome: "o", thin: true, state: "done"}],
  matters: [{id: 1, kind: "risk", text: EVIL, state: "open", due: "launch", blocking: true}, {id: 2, kind: "task", text: "Get a key", state: "open"}],
  spend: 4, limit: 20, checks: []});
for (const [state, word] of [["planning", "Planning"], ["building", "Building"], ["abandoned", "Carry on"], ["launching", "Launching"]]) {
  const h = wzOverviewHtml(plan(state, {launch: state === "launching" ? {step: "config"} : {}}));
  has(h, word, "$4.00", "Register", "Checklist", "docs/planning/product.md"); clean(h);
}
const over = extra => { const b = plan("building"); b.epics[1].state = "todo"; return wzOverviewHtml({...b, ...extra}); };
has(over({}), "Writing later epics in full is not available yet"); lacks(over({}), "Plan it", "Raise to");
has(over({depths: {app: ["quick", "standard"]}, later: {epic: true}}), "Plan it", "Raise to Standard");
assert.ok(!wzCanChange(plan("building"), "plan") && wzCanChange({...plan("building"), later: {change: true}}, "plan"));
const steps = wzStepsHtml({path: "app", state: "launching", launch: {step: "config"}});
has(steps, 'class="done">Set the packs', 'class="now">Set the commands'); lacks(steps, "Unity");
has(wzStripHtml(plan("planning"), "quick"), 'aria-current="step"', "approved");

// Launch: blocked, ready, running, failed at a step.
const ready = {...plan("planning"), matters: [], preview: {commands: {test: "npm test"}, models: {feature: "sonnet"}, auto_approve: false}};
has(wzLaunchHtml(ready), "npm test", "Plan a week", "wait for your approval");
lacks(wzLaunchHtml(ready), "disabled");
for (const blocked of [{...ready, matters: plan("planning").matters}, {...ready, preview: {}},
                       {...ready, stages: [{id: "quick", status: "open"}]}]) has(wzLaunchHtml(blocked), "disabled");
has(wzLaunchHtml(plan("launching", {launch: {step: "docs"}})), "running");
has(wzLaunchHtml(plan("launching", {launch: {step: "foundation", error: EVIL}})), "failed", "Try again", "Do it by hand");
clean(wzLaunchHtml(plan("launching", {launch: {step: "foundation", error: EVIL}})));

assert.strictEqual(wzDefaultView({wizard: {state: "planning"}}), "basics");
assert.strictEqual(wzDefaultView({wizard: {state: "planning", depth: "s"}, stages: [{id: "brief", status: "approved"}, {id: "product", status: "todo"}]}), "product");

// Buttons post what the routes expect.
(async () => {
  const click = d => wzClick({dataset: d, closest: () => ({querySelector: () => ({value: "slow saves"})})});
  await click({wz: "matter", id: "3", action: "assume"});
  await click({wz: "launch", action: "start"});
  await click({wz: "epic", id: "E2", action: "plan"});
  await click({wz: "raiselimit", value: "30.00"});
  await click({wz: "keep", stage: "product", keep: "mine"});
  assert.deepStrictEqual(posted, [["/api/plan/matter", {id: 3, action: "assume"}], ["/api/plan/launch", {action: "start"}],
    ["/api/plan/epic", {id: "E2", action: "plan", lessons: "slow saves"}], ["/api/plan/state", {action: "raise_limit", value: 30}],
    ["/api/plan/approve", {stage: "product", keep: "mine"}]]);
  // No wizard record: the tab is hidden and nothing is fetched.
  fetched = 0; S = {wizard: null}; curTab = "work";
  wizardRender();
  assert.strictEqual(fetched, 0);
  assert.strictEqual(tabStyle.display, "none");
  console.log("test_wizard_ui: all ok");
})().catch(e => { console.error(e); process.exit(1); });
'''

STUBS = r'''
const posted = [], tabStyle = {};
let fetched = 0, S = {wizard: null}, curTab = "work", repo = "F:/p", wsFolder = "";
const $ = s => s === "#wzTab" ? {style: tabStyle, click() {}} : null;
const q = u => u, toast = () => {}, setHTML = () => {}, renderNeeds = () => {};
const post = async (url, body) => { posted.push([url, body]); return {ok: true}; };
const fetch = async () => { fetched++; return {ok: true, json: async () => ({})}; };
function needNote() { return ""; }
'''

if os.path.isdir(WORK):
    shutil.rmtree(WORK)
os.makedirs(WORK)
script = os.path.join(WORK, "wizard_ui.js")
with open(script, "w", encoding="utf-8") as f:
    f.write("\n".join([STUBS, helpers, read("aos", "static", "wizard.js"), needcard, JS]))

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
