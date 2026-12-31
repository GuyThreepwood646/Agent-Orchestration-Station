/* The New project wizard: the Start dialog, Basics, the stage screen, the Plan tab, the launch page and its
   Needs you cards. Loaded after the page's own script and
   uses its $, esc, md, post, q, toast, setHTML, usd, S, repo, wsFolder, curTab, render and switchRepo.
   The *Html functions only build strings, so they also run outside a browser.
   A project without a wizard record costs nothing here: no request is made and nothing is drawn. */

const WZ_STAGES = {quick: ["quick"], standard: ["explore", "brief", "product", "look", "technical", "epics", "ready"],
                   thorough: ["explore", "brief", "product", "look", "technical", "epics", "ready"]};
const WZ_LABEL = {quick: "Quick plan", explore: "Explore", brief: "Brief", product: "Design", look: "Look", technical: "Technical",
                  epics: "Epics", ready: "Readiness"};                           // the labels the tabs use
// Rough estimates; the costs are from a few real plans.
const WZ_COST = {quick: "about 10 answers, 20 to 40 minutes, about $1",
                 standard: "about 50 answers, 2 to 4 hours, about $4.60",
                 thorough: "about 60 answers, 3 to 6 hours, about $6 to $7"};
const WZ_TOPICS = [["accounts", "Will people sign in?"], ["payments", "Will it take money?"],
  ["personal-data", "Does it keep personal data?"], ["minors", "Could children use it?"],
  ["regulated", "Is it in a regulated field (health, finance, law)?"], ["user-content", "Do users post content others see?"],
  ["multiplayer", "Do people play or work in it together, live?"], ["ai-content", "Does it show AI-made content to users?"]];
const WZ_STEPS = [["docs", "Record the documents"], ["packs", "Set the packs"], ["engine", "Create the Unity project"],
  ["config", "Set the commands"], ["foundation", "Build the foundation"], ["settle", "Settle contracts and survey"],
  ["epic", "Plan the first epic"]];
const WZ_STATE_WORD = {todo: "not started", open: "in progress", approved: "approved", skipped: "skipped"};
const WZ_CARDS = ["wizard_reply", "wizard_matter", "wizard_spend", "wizard_launch", "wizard_epic", "wizard_drift", "wizard_affected", "wizard_draft"];

const wzMoney = n => n == null ? "" : "$" + Number(n).toFixed(2);
const wzText = t => `<div style="white-space:pre-wrap">${md(String(t ?? ""))}</div>`;
const wzBtn = (label, act, data = {}, primary = false, off = false) =>
  `<button type="button" class="b${primary ? " primary" : ""}" data-wz="${esc(act)}"`
  + Object.entries(data).map(([k, v]) => ` data-${k}="${esc(v)}"`).join("") + (off ? " disabled" : "") + `>${esc(label)}</button>`;
const wzDone = s => s === "approved" || s === "skipped";
const wzLeft = s => !wzDone(s.status) && !(s.extra && s.status === "todo");      // a stage that may be left holds nothing

/* ---- The guided frame every step shares with the look board: where you are in the whole wizard, what the step is
   for, what to do now, one main action and a Back button. Its parts reuse the look board's classes (lookboard.css). ---- */
// What each stage is for, as the owner reads it; the coach's own instructions live in aos-planning/stages.
const WZ_PURPOSE = {
  quick: "One conversation that writes the product, the technical plan and the epics. About 6 to 10 questions, 20 to 40 minutes.",
  explore: "Turns a loose idea into one concept worth building. The coach offers three takes and you pick or combine. About 3 to 5 questions, 10 to 20 minutes.",
  brief: "Settles who it is for, what version 1 is and what would make you stop. Every later stage reads it. About 4 to 6 questions, 15 to 30 minutes.",
  product: "Says exactly what the product does, feature by feature, so a builder never has to ask. About 6 to 10 questions, 30 to 60 minutes.",
  look: "Sets how it looks: colours, type and the feel of each screen. About 4 to 8 questions, 15 to 30 minutes.",
  technical: "Picks the tools and building blocks it is made with, the rules that keep its parts fitting together, and how AOS tests it. About 3 to 6 questions, 15 to 30 minutes.",
  epics: "Cuts the work into epics and sets the order they are built in. About 1 to 3 questions, 10 to 20 minutes.",
  ready: "A critic who has not seen the conversations reads the whole plan. You choose which findings the coach fixes. About 1 to 3 answers, 10 to 20 minutes."};
const wzOrder = p => ["basics", ...(p.stages || []).map(s => s.id), "launch"];
function wzLabel(p, v) {
  if (v === "basics") return "Basics";
  if (v === "launch") return "Launch";
  if (v === "plan") return "Overview";
  const s = (p.stages || []).find(x => x.id === v);
  return (s && s.label) || WZ_LABEL[v] || v;
}
// The step before this one; the overview goes back to wherever the owner came from.
function wzPrev(p, view) {
  if (view === "plan") return WZ.prev && WZ.prev !== "plan" ? WZ.prev : null;
  const o = wzOrder(p), i = o.indexOf(view);
  return i > 0 ? o[i - 1] : null;
}
function wzNextOf(p, view) { const o = wzOrder(p), i = o.indexOf(view); return i >= 0 && i < o.length - 1 ? o[i + 1] : null; }
const wzBackBtn = (p, view) => { const v = wzPrev(p, view); return v ? wzBtn("Back to " + wzLabel(p, v).toLowerCase(), "view", {view: v}) : ""; };
function wzHeadHtml(p, view, purpose, now) {
  const o = wzOrder(p), i = o.indexOf(view);
  return `<div class="lbStepHead wzHead"><div class="lbStepTop">${wzBackBtn(p, view)}`
    + (i >= 0 && (p.stages || []).length ? `<span class="lbCount">Step ${i + 1} of ${o.length}</span>` : "") + `</div><h2>${esc(wzLabel(p, view))}</h2>`
    + (purpose ? `<p class="lbPurpose">${esc(purpose)}</p>` : "") + `<p class="lbNow" role="status">${esc(now)}</p></div><!--wzhead-->`;
}
// The foot: secondary actions and what is being done on the left, Back and the one main action on the right.
function wzFootHtml(p, view, main, more = "") {
  return `<div class="lbFoot"><span class="lbRow">${more}<span class="wzDoing" role="status">${esc(WZ.doing || "")}</span></span>`
    + `<span class="lbRow">${p ? `<span class="wzFootBack">${wzBackBtn(p, view)}</span>` : ""}${main}</span></div>`;
}
const wzTellHtml = (id, label, placeholder, button, act, extra = "") =>
  `<div class="lbSayRow"><label for="${id}" class="lbSayLabel">${esc(label)}</label><textarea id="${id}" rows="1" placeholder="${esc(placeholder)}"></textarea>`
  + `<button type="button" class="b" data-wz="${act}"${act === "send" ? ' id="wzSend"' : ""}>${esc(button)}</button></div>${extra}`;

/* ---- Start dialog ---- */
function wzStartHtml(st) {
  if (st.phase === "checking") return `<div class="muted">Checking the folder...</div>`;
  if (st.phase === "creating") return `<div class="muted">Creating the project...</div>`;
  if (st.phase === "failed") return `<div class="warn">The project was not created.</div>${wzText(st.why)}`;
  const c = st.check;
  if (!c) return `<div class="muted">Type an idea, then choose where the project folder goes.</div>`;
  if (!c.ok) return `<div class="warn">${esc(c.why || "This folder cannot be used.")}</div>`
    + (c.existing ? wzBtn("Open it as an existing project", "openexisting", {path: c.path}) : "");
  return `<div class="mono">${esc(c.path)}</div>${c.why ? `<div class="warn">${esc(c.why)}</div>` : ""}<div class="muted">AOS will:</div><ol>`
    + ["make this folder and start a git repository", "add README.md (the name and your idea) and .gitignore",
       "make the first commit", "open the project, and ask you a few questions about it"].map(x => `<li>${x}</li>`).join("")
    + `</ol>`;
}

function wzDrivesHtml(drives, need) {
  return (drives || []).map(d => wzBtn(`${d.path} ${d.free_gb} GB free${d.system ? " (system drive)" : ""}${d.free_gb < need ? ", low space" : ""}`, "drive", {path: d.path})).join(" ");
}

/* ---- Basics ---- */
// Only the depths whose stages are written; the deepest up to standard is picked. depths: {app: [...], game: [...]}.
function wzDepthsHtml(depths, path, cur) {
  const ready = (depths || {})[path] || [], pick = ready.includes(cur) ? cur : ["standard", "quick"].find(d => ready.includes(d));
  const best = ready.includes("standard") ? "standard" : "";
  const note = {quick: "Leaves out the brief, the readiness review and the separate design and technical talks. You can raise the depth later from the overview.",
                standard: "The right depth for most projects.", thorough: "The same stages as standard, asked in more depth."};
  return `<legend>How deep to plan</legend>` + ready.map(d =>
    `<label class="wzChoice"><input type="radio" name="wzDepth" value="${d}"${d === pick ? " checked" : ""}> <b>${d[0].toUpperCase() + d.slice(1)}${d === best ? " (recommended)" : ""}</b><span class="muted">${note[d] || ""} Stages: ${WZ_STAGES[d].map(x => WZ_LABEL[x] || x).join(", ")}${d === "quick" && path === "game" ? ", Look (short, optional)" : ""}. ${WZ_COST[d][0].toUpperCase() + WZ_COST[d].slice(1)}. Rough estimates.</span></label>`).join("");
}

function wzBasicsHtml(w, opts, reopened, depths, p) {
  const t = w.topics || {};
  p = p || {wizard: w, stages: []};
  const sel = (id, label, items, cur) => `<label class="wzField">${esc(label)}<select id="${id}">`
    + items.map(([v, l]) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(l)}</option>`).join("") + `</select></label>`;
  const area = (id, label, v, hint) => `<label class="wzField">${label}<textarea id="${id}" rows="2" placeholder="${esc(hint)}">${esc(v || "")}</textarea></label>`;
  const opt = ` <span class="muted">optional</span>`;
  const kind = w.kind || (w.path === "game" ? "game" : "web app");
  const first = (p.stages || [])[0];
  const now = w.depth ? "Change what you need and save. The stages that depend on a changed answer reopen."
    : `Choose the kind and the depth; the rest is optional. Save, and ${first ? "the " + wzLabel(p, first.id) + " stage" : "the first stage"} opens with the coach.`;
  const sure = WZ_TOPICS.filter(([k]) => t[k] && t[k] !== "unsure").length;
  return wzHeadHtml(p, "basics", "A few facts that shape every stage: what you are making, how deep to plan, and the time and money you have.", now)
    + `<section class="lbTell" aria-label="Tell the coach">${wzTellHtml("wzFirstNote", "Tell the coach", "Anything it should know before it starts: a game you love, a must-have, a no-go", "Keep for the coach", "firstnote")}
      <div class="muted wzTellNote">${wzNote() ? "Kept. It goes with your first message to the coach." : "It goes with your first message to the coach."}</div></section>
    <section class="wzBasics">
    ${reopened && reopened.length ? `<div class="warn" role="status">Reopened: ${reopened.map(esc).join(", ")}</div>` : ""}
    ${sel("wzKind", "What are you making?", [["web app", "Web app"], ["game", "Unity game"], ["other", "Something else"]], kind)}
    <div class="muted">AOS has packs for web apps and Unity games. Other kinds can be planned, but there is no pack for them.</div>
    <div id="wzGameOnly"${kind === "game" ? "" : ' style="display:none"'}>
    <label class="wzField">Genre<input id="wzGenre" list="wzGenres" value="${esc(w.genre || "")}"></label>
    <datalist id="wzGenres">${((opts && opts.genres) || []).map(g => `<option value="${esc(g)}">`).join("")}</datalist>
    <div class="muted">AOS judges a game's fun by its genre. It knows the ones in the list; for another it can draft a profile for you to approve.</div>
    <label class="wzField"><span>Main feeling${opt}</span><input id="wzFeeling" value="${esc(w.feeling || "")}" placeholder="What should a player feel most?"></label>
    <label class="wzField"><span>Session length${opt}</span><input id="wzSession" value="${esc(w.session || "")}" placeholder="30 minutes"></label>
    ${opts && opts.unity && opts.unity.length ? sel("wzUnity", "Unity version", opts.unity.map(v => [v, v]), w.unity || opts.unity[0]) : ""}
    </div>
    <fieldset id="wzDepths">${wzDepthsHtml(depths, kind === "game" ? "game" : "app", w.depth)}</fieldset>
    ${area("wzMeans", `<span>Your hours a week and money to spend${opt}</span>`, w.means, "6 hours a week, $20 a month")}
    <div class="muted">The coach sizes version 1 to fit these.</div>
    ${area("wzWhy", `<span>Why are you building it?${opt}</span>`, w.why, "To learn, to sell, for my kids...")}
    <details class="lbMoreBox"${sure ? " open" : ""}><summary>Things that add checks to the plan (accounts, money, children's data...)</summary>
      <div class="muted">Each Yes adds the questions and checks that topic needs. Not sure lets the coach ask when it matters.</div>
      ${WZ_TOPICS.map(([k, l]) => sel("wzTopic-" + k, l, [["unsure", "Not sure"], ["yes", "Yes"], ["no", "No"]], t[k] || "unsure")).join("")}</details>
    </section>
    <div class="wzFoot">${wzFootHtml(null, "basics", wzBtn(w.depth ? "Save" : `Save and start ${first ? wzLabel(p, first.id) : "planning"}`, "basics", {}, true))}</div>`;
}

/* ---- Stage ---- */
function wzStageState(d, busy) {
  if (busy || (d.live != null && d.live !== false)) return "working";
  if (d.pending) return "waiting";
  if (d.failed || d.status === "failed") return "failed";
  if (d.status === "approved" || d.status === "skipped") return d.status;
  const turns = d.turns || [];
  if (!turns.length) return "todo";
  const docs = d.docs || [];
  const open = docs.some(x => wzSections(x).some(s => s.open));
  if (docs.length && docs.every(x => x.text) && !open && !(d.checks || []).some(c => c.level === "error")
      && turns[turns.length - 1].who !== "you") return "ready";
  return "turn";
}
const WZ_STATUS = {todo: "Not started", working: "Working", turn: "Your turn", failed: "Failed", waiting: "Waiting for the provider",
                   ready: "Ready to approve", approved: "Approved", skipped: "Skipped"};

function wzSections(doc) { const s = doc.sections; return Array.isArray(s) ? s : (s && s.sections) || []; }

// Line diff (longest common subsequence). Documents are limited to a few tens of thousands of characters.
function wzDiff(a, b) {
  const x = a.split("\n"), y = b.split("\n"), n = x.length, m = y.length;
  const t = Array.from({length: n + 1}, () => new Int32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--)
    t[i][j] = x[i] === y[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
  const out = [];
  let i = 0, j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && x[i] === y[j]) { out.push([" ", x[i]]); i++; j++; }
    else if (j < m && (i >= n || t[i][j + 1] >= t[i + 1][j])) out.push(["+", y[j++]]);
    else out.push(["-", x[i++]]);
  }
  return out;
}

// "You decide", "you decide." and the like are one option, whichever copy the planner wrote.
const wzIsDecide = o => /^you decide\.?$/i.test(String(o || "").trim());

// The coach's open question with its options, when the last word is the coach's. The recommended option is marked
// with an outline, not filled, so the page keeps one filled button.
function wzAskHtml(d, state) {
  const turns = d.turns || [], t = turns[turns.length - 1], a = t && t.who !== "you" && t.ask;
  if (!a || state === "working" || wzDone(state)) return "";
  // The planner may offer "You decide" among its options; AOS adds one only when it did not.
  const options = a.options || [];
  return `<div class="wzAsk"><b>${esc(a.question)}</b>${a.why ? `<div class="muted">${esc(a.why)}</div>` : ""}<div class="wzRow">`
    + options.map((o, n) => n === a.recommend ? wzBtn(o + " (recommended)", "say", {text: o}).replace('class="b"', 'class="b wzRec"') : wzBtn(o, "say", {text: o})).join("")
    + (options.some(wzIsDecide) ? "" : wzBtn("You decide", "say", {text: "You decide."})) + `</div></div>`;
}
function wzTurnsHtml(d, state, askApart) {
  const turns = d.turns || [];
  let h = turns.map((t, k) => {
    const you = t.who === "you";
    let body = `<div class="wzTurn${you ? " you" : ""}"><div class="muted">${esc(you ? (t.text.startsWith("AOS:") ? "AOS" : "You") : t.who === "critic" ? "Critic" : "Coach")}</div>${wzText(t.text)}`;
    if (!askApart && k === turns.length - 1) body += wzAskHtml(d, state);
    return body + `</div>`;
  }).join("");
  if (state === "working") h += `<div class="wzTurn" aria-live="polite"><div class="muted">Coach is working...</div>${d.live ? wzText(d.live) : ""}</div>`;
  return h || `<div class="empty">Nothing said yet.</div>`;
}

// What to do now on a stage screen, by its state.
function wzStageNow(d, state, p) {
  const checks = d.checks || [], turns = d.turns || [], last = turns[turns.length - 1];
  const open = (d.docs || []).reduce((n, x) => n + wzSections(x).filter(s => s.open).length, 0);
  const nx = p && wzNextOf(p, d.id);
  if (state === "todo") return "Press Start. The coach asks one question at a time: pick an option or answer in your own words." + (d.optional ? " This stage is optional." : "");
  if (state === "working") return "The coach is working. Its reply appears in the conversation, and the draft fills in as it writes.";
  if (state === "waiting") return "Waiting for the provider. Your message is kept and goes by itself when it is free.";
  if (state === "failed") return "The last turn failed. Your message is back in the box above: send it again.";
  if (state === "approved") return `Approved.${nx ? ` Go on to ${wzLabel(p, nx)}, or reopen this stage to change it.` : " Reopen this stage to change it."}`;
  if (state === "skipped") return "Skipped. Reopen it any time to do it after all.";
  if (checks.some(c => c.level === "error")) return "The checks found errors in the draft. Ask the coach to fix them, then approve.";
  if (state === "ready") return "The draft is complete. Read it through, then approve: it becomes the plan the next stages build on.";
  const ask = last && last.who !== "you" && last.ask;
  return (ask ? "Answer the coach's question just below: pick an option, or type your own answer in Tell the coach."
    : "Your turn: type your reply in Tell the coach, just below.") + (open ? ` ${open} part${open === 1 ? " of the draft is" : "s of the draft are"} still open; answering the coach closes ${open === 1 ? "it" : "them"}.` : "");
}

// The status line under the conversation: what the coach is doing or waiting for, and what is wrong.
function wzStageBarHtml(d, state, result) {
  const id = d.id;
  const checks = (result && result.problems && result.problems.length ? result.problems : d.checks) || [];
  const look = d.look || {};
  let h = "";
  if (d.board) h += ((look.lines || []).length ? `<div class="wzLook" role="status">${look.lines.map(x => `<div>${esc(x)}</div>`).join("")}</div>` : "")
    + `<div class="wzRow"><button type="button" class="b${look.see ? " primary" : ""}" data-lbopen>${look.see ? "Go to the look board" : "Open the board"}</button>`
    + (look.ask && state !== "working" ? wzBtn("Ask the coach for them", "say", {text: look.ask}) : "") + `</div>`;
  // Not "Your turn" while pictures are still on their way.
  h += `<div class="wzRow"><b role="status" class="wzState s-${state}">${state === "turn" && look.busy ? "" : WZ_STATUS[state]}</b></div>`;
  if (state === "failed") {
    const f = d.failed || {};
    h += `<div class="warn">${esc(f.reason || "The last turn failed.")} Your message is back in the text box.</div>`;
  }
  if (state === "waiting") {
    const p = d.pending || {};
    h += `<div class="warn">${esc(p.why || p.reason || "The provider is not available now.")} Your message is kept and sent by itself.</div>`
      + (p.text ? `<div class="muted">Kept: ${esc(p.text)}</div>` : "");
  }
  h += wzChecksHtml(checks, result && result.warnings);
  if (result && result.conflict) h += `<div class="warn">You edited this file and the plan has a newer draft. Which do you keep?</div>`
    + `<div class="wzRow">${wzBtn("Keep the draft", "keep", {stage: id, keep: "draft"}, true)}${wzBtn("Keep my edit", "keep", {stage: id, keep: "mine"})}</div>`;
  return h;
}

// The foot of a stage screen: the one main action for the state, Back, and Skip, Stop or Reopen beside them.
function wzStageFootHtml(d, state, result, p) {
  const id = d.id;
  const checks = (result && result.problems && result.problems.length ? result.problems : d.checks) || [];
  const wrong = checks.some(c => c && c.level === "error");
  let main = "", more = "";
  if (state === "working") { more = wzBtn("Stop the coach", "stop"); main = `<span class="muted">Wait for the coach</span>`; }
  else if (state === "approved" || state === "skipped") {
    more = wzBtn("Reopen", "reopen", {stage: id});
    const nx = p && wzNextOf(p, id);
    main = nx ? wzBtn("Next: " + wzLabel(p, nx), "view", {view: nx}, true) : "";
  } else {
    if (state === "todo") main = wzBtn("Start this stage", "start", {}, true);
    else if (wrong) main = wzBtn("Ask it to fix these", "fix", {}, true);
    else if (d.capped) { main = wzBtn("Continue", "say", {text: "Continue."}, true); more = wzBtn("Approve this stage", "approve", {stage: id}); }
    else main = wzBtn("Approve this stage", "approve", {stage: id}, state === "ready");
    if (d.optional) more += wzBtn("Skip this stage", "skip", {stage: id});
  }
  return wzFootHtml(p, id, main, more);
}
function wzCheckLine(c) { return typeof c === "string" ? c : `${c.level}: ${[c.doc, c.where].filter(Boolean).join(" ")}: ${c.text}`; }
function wzChecksHtml(checks, warnings) {
  const all = [...(checks || []), ...(warnings || [])];
  return all.length ? `<ul class="wzChecks">${all.map(c => `<li class="${c.level === "error" ? "warn" : "muted"}">${esc(wzCheckLine(c))}</li>`).join("")}</ul>` : "";
}

// A planning file by what it holds, not by its path.
const WZ_DOC_NAME = {brief: "Brief", product: "What it does", architecture: "Technical plan", epics: "Build order (epics)",
                     look: "Look", decisions: "Decisions", "open-matters": "Open questions"};
const wzDocName = path => { const b = String(path || "").split("/").pop().replace(/\.md$/, ""); return WZ_DOC_NAME[b] || b.replace(/[-_]/g, " "); };
// The template's blanks, such as "<name>", are taken out; a part left with only a blank says it is not written yet.
const WZ_BLANK = /<[a-z][\w -]*>/gi;
const wzUnfill = t => String(t || "").replace(WZ_BLANK, "").replace(/\s+/g, " ").trim();
// A draft as headings, lists and text: the template's notes to the coach (HTML comments) are left out, and a part with
// nothing written yet says so.
function wzDocBody(text) {
  const lines = String(text || "").replace(/<!--[\s\S]*?-->/g, "")
    .replace(/docs\/planning\/([\w-]+)\.md(?:#([^;,\n]+))?/g, (m, f, h) => wzDocName(f) + (h ? `, ${h.trim()}` : "")).split("\n");
  let h = "", list = false, part = null, said = false;
  const close = () => { if (list) { h += "</ul>"; list = false; } };
  const endPart = () => { if (part !== null && !said) h += `<p class="muted wzNotYet">Not written yet.</p>`; };
  for (const raw of lines) {
    let l = raw.trim();
    if (!l) { close(); continue; }
    const head = l.match(/^(#{1,4})\s+(.*)$/);
    if (head) {
      close();
      if (head[1].length === 1) { endPart(); part = null; continue; }      // the file's own title repeats the name above
      endPart(); part = head[2]; said = false;
      h += `<h4>${md(wzUnfill(head[2]))}</h4>`;
      continue;
    }
    if (WZ_BLANK.test(raw)) {                        // a line with a blank keeps only what is written; a bare label goes
      WZ_BLANK.lastIndex = 0;
      const rest = wzUnfill(l);
      if (!rest.replace(/^([-*]|\d+\.)?\s*[^:]*:?\s*$/, "").trim() && !/:\s*\S/.test(rest)) continue;
      l = rest;
    }
    said = true;
    const item = l.match(/^(?:[-*]|\d+\.)\s+(.*)$/);
    if (item) { if (!list) { h += "<ul>"; list = true; } h += `<li>${md(item[1])}</li>`; }
    else { close(); h += `<p>${md(l)}</p>`; }
  }
  close(); endPart();
  return h || `<p class="muted">Nothing written yet.</p>`;
}
function wzDocsHtml(d) {
  const docs = d.docs || [];
  if (!docs.length) return `<div class="empty">No draft yet. The coach writes it here as you talk.</div>`;
  const open = docs.some(x => wzSections(x).some(s => s.open));
  return (open ? `<div class="muted wzOpenHint">Parts marked open still need an answer. They close as you answer the coach.</div>` : "") + docs.map(x => {
    const old = typeof x.approved === "string" ? x.approved : null;
    const changed = old !== null && old !== x.text;
    return `<h3 class="wzDocName">${esc(wzDocName(x.path))}</h3><div class="wzRow">`
      + wzSections(x).map(s => `<span class="chip${s.open ? " s-queued" : ""}">${esc(wzUnfill(s.name) || "Not written yet")}${s.open ? " (open)" : ""}</span>`).join("")
      + `</div><div class="wzDoc">${wzDocBody(x.text)}</div>`
      + (changed ? `<details><summary>Changes against the approved copy</summary><pre class="wzDiff">`
        + wzDiff(old, x.text || "").map(([k, l]) => `<span class="${k === "+" ? "add" : k === "-" ? "del" : ""}">${k} ${esc(l)}</span>`).join("\n")
        + `</pre></details>` : "");
  }).join("");
}

/* ---- The Look stage of a game: all of it happens on the look board (lookboard.js), so its screen holds only
   where the board stands and the one button that opens it, never a second coach chat. ---- */
function wzLookHtml(d) {
  const look = d.look || {}, g = look.guide, st = d.status || "todo";
  const done = st === "approved" || st === "skipped";
  const where = st === "approved" ? "The look is locked." : st === "skipped" ? "This stage was skipped."
    : st === "todo" ? "Not started. The look board takes you through it one step at a time, starting with reference pictures."
      : g ? `Step ${g.n} of ${g.of}: ${g.label}` : "";
  const p = WZ.plan || {stages: []};
  let h = wzHeadHtml(p, d.id, "Sets the game's art style and rules, chosen from pictures on the look board.", where) + `<section class="wzLookStage">`
    + ((look.lines || []).length && !done && st !== "todo" ? `<div class="wzLook">${look.lines.map(x => `<div>${esc(x)}</div>`).join("")}</div>` : "")
    + `<div class="wzRow">`;
  if (st === "approved" || st === "skipped") h += wzBtn("Reopen", "reopen", {stage: d.id}) + (st === "approved" ? `<button type="button" class="b" data-lbopen>See the look board</button>` : "");
  else h += `<button type="button" class="b primary" data-lbopen>${st === "todo" ? "Start: open the look board" : "Open the look board"}</button>`
    + (d.optional ? wzBtn("Skip this stage", "skip", {stage: d.id}) : "");
  h += `</div>`;
  const docs = d.docs || [];
  if (docs.length) h += `<details class="wzLookDocs"><summary>Drafts the coach wrote (${docs.length})</summary>${wzDocsHtml(d)}</details>`;
  return h + `</section><div class="wzFoot">${wzFootHtml(p, d.id, done && wzNextOf(p, d.id) ? wzBtn("Next: " + wzLabel(p, wzNextOf(p, d.id)), "view", {view: wzNextOf(p, d.id)}, true) : "")}</div>`;
}
function wzLookDraw(d, main) {
  if (WZ.built !== "lookstage") { WZ.built = "lookstage"; main._html = null; main.innerHTML = `<div id="wzLookBox"></div>`; }
  setHTML("#wzLookBox", wzLookHtml(d));
}

/* ---- Plan tab and launch ---- */
// The whole wizard as numbered steps: done ones ticked, the one to do next marked, every one a button.
function wzStripHtml(p, view) {
  const w = p.wizard || {}, o = wzOrder(p);
  const stage = v => (p.stages || []).find(s => s.id === v);
  const word = v => {
    if (v === "basics") return w.depth ? "saved" : "to do";
    if (v === "launch") return w.state && w.state !== "planning" ? w.state : "last step";
    const s = stage(v);
    return (s.extra && s.status === "todo" ? "optional" : WZ_STATE_WORD[s.status] || s.status) + (s.open ? `, ${s.open} open` : "");
  };
  const done = v => v === "basics" ? !!w.depth : v === "launch" ? !!w.state && w.state !== "planning" : wzDone(stage(v).status);
  // Next: the first unfinished step after the one shown (from the overview, the first unfinished step of all).
  const at = view === "plan" ? -1 : o.indexOf(view);
  const next = w.depth && w.state === "planning" ? o.find((v, i) => i > at && !done(v)) || "" : "";
  const items = o.map((v, i) => {
    const label = wzLabel(p, v), says = `${label}: ${word(v)}`;
    const inner = `<span class="lbNum">${i + 1}</span><span>${esc(label)}</span>` + (v === next ? `<span class="wzNextTag">next</span>` : "");
    const cls = v === view ? "now" : done(v) ? "done" : v === next ? "next" : "";
    return `<li class="${cls}">` + (v === view ? `<span class="lbStepNow" aria-current="step" aria-label="${esc(says)}">${inner}</span>`
      : `<button type="button" class="lbStepGo" data-wz="view" data-view="${esc(v)}" aria-label="${esc(says)}">${inner}</button>`) + `</li>`;
  }).join("");
  return `<div class="wzStripRow"><ol class="lbProgress" aria-label="Wizard steps">${items}</ol>`
    + `<button type="button" class="b wzOverBtn${view === "plan" ? " on" : ""}" data-wz="view" data-view="plan"${view === "plan" ? ' aria-current="page"' : ""}>Overview</button></div>`
    + (next ? `<div class="wzStripNext">Next: ${esc(wzLabel(p, next))}</div>` : "")
    + (w.depth ? "" : `<div class="muted wzStripNote">The stages appear once you choose how deep to plan.</div>`);
}

function wzStepsHtml(w) {
  const L = w.launch || {}, steps = WZ_STEPS.filter(([k]) => k !== "engine" || w.path === "game");
  const at = steps.findIndex(([k]) => k === L.step);
  return `<ol class="wzSteps">` + steps.map(([k, l], i) => {
    const done = at < 0 ? w.state === "building" || w.state === "complete" : i < at;
    const now = i === at;
    return `<li class="${done ? "done" : now ? "now" : ""}">${esc(l)} <span class="muted">${done ? "done" : now ? (L.error ? "failed" : "running") : "waiting"}</span></li>`;
  }).join("") + `</ol>`
  + (L.note && !L.error ? `<div class="muted">${esc(L.note)}</div>` : "")
  + (L.error ? `<div class="warn">${esc(L.error)}</div><div class="wzRow">${wzBtn("Try again", "launch", {action: "retry"}, true)}${wzBtn("Do it by hand", "launch", {action: "by_hand"})}</div>` : "");
}

const wzOpenMatters = p => (p.matters || []).filter(m => !m.state || m.state === "open");

// Why Start building cannot be pressed yet, each with the button that goes to where it is put right.
function wzLaunchMissing(p) {
  const pre = p.preview || {}, cmds = pre.commands || {};
  const due = wzOpenMatters(p).filter(m => ["design", "launch", "E1"].includes(m.due) && m.kind !== "decision");
  const left = (p.stages || []).filter(wzLeft), out = [];
  if (left.length) out.push({text: left.length === 1 ? `${wzLabel(p, left[0].id)} is not approved yet.`
      : `${left.length} stages are not approved yet: ${left.map(s => wzLabel(p, s.id)).join(", ")}.`,
    act: wzBtn("Go to " + wzLabel(p, left[0].id), "view", {view: left[0].id}, true)});
  due.filter(m => m.blocking).forEach(m => out.push({text: `Blocks the launch: ${m.text}`,
    act: wzBtn("Settle it", "matter", {id: m.id, action: "done"}, !out.length) + wzBtn("Go on with the assumption", "matter", {id: m.id, action: "assume"})}));
  if (!Object.values(cmds).some(Boolean)) {
    const where = (p.stages || []).find(s => s.id === "technical" || s.id === "quick");
    out.push({text: "AOS does not know yet how to test and build it. " + (where ? `The ${wzLabel(p, where.id)} stage settles that.` : ""),
      act: where ? wzBtn("Go to " + wzLabel(p, where.id), "view", {view: where.id}) : ""});
  }
  return out;
}

function wzLaunchHtml(p) {
  const w = p.wizard;
  if (w.state !== "planning") {
    const L = w.launch || {}, step = WZ_STEPS.find(([k]) => k === L.step);
    const now = L.error ? "A launch step failed. Try it again, or do it by hand and tell AOS it is done."
      : w.state === "launching" ? `AOS is setting the project up${step ? ": " + step[1].toLowerCase() : ""}. This takes a few minutes; you can leave this page.`
        : "The project is launched. Its epics are on the overview.";
    return wzHeadHtml(p, "launch", "", now) + `<section>${wzStepsHtml(w)}</section>`;
  }
  const e1 = (p.epics || []).find(e => e.id === "E1"), pre = p.preview || {}, cmds = pre.commands || {};
  const due = wzOpenMatters(p).filter(m => ["design", "launch", "E1"].includes(m.due) && m.kind !== "decision");
  const loose = due.filter(m => !m.blocking && m.kind !== "task");
  const unfinished = (p.stages || []).filter(wzLeft);
  const commands = Object.entries(cmds).filter(([, v]) => v);
  const missing = wzLaunchMissing(p);
  const why = unfinished.length ? `Finish or skip first: ${unfinished.map(s => s.label || s.id).join(", ")}`
    : missing.length ? missing[0].text : "";
  const models = Object.entries(pre.models || {});
  const tasks = wzOpenMatters(p).filter(m => m.kind === "task" && !due.includes(m));
  const ready = !missing.length;
  const now = ready ? "Everything is in place. Check the first epic and the commands, then start building."
    : `Not ready yet: ${missing.length} thing${missing.length === 1 ? "" : "s"} to put right. Each has a button below.`;
  return wzHeadHtml(p, "launch", "Launch hands the plan to the builders: AOS records the documents, sets the project up and plans the first epic.", now)
    + `<section class="wzReady ${ready ? "ok" : "no"}">`
    + (ready ? `<h3>Ready to build</h3><p>Pressing Start building lets AOS run the project's tests and builds the way the plan says.</p>`
      : `<h3>Not ready, because</h3><ul class="wzMissing">${missing.map(m => `<li><span>${esc(m.text)}</span><span class="wzRow">${m.act}</span></li>`).join("")}</ul>`)
    + `<div class="wzRow">${wzBtn("Start building", "launch", {action: "start"}, true, !!why)}</div></section>
    <section><h3>First epic</h3>${e1 ? `<div><b>${esc(e1.name)}</b><br>${esc(e1.outcome)}</div><div class="muted">Done when</div><ol>${(e1.done || []).map(x => `<li>${esc(x)}</li>`).join("")}</ol>` : `<div class="muted">No first epic yet. The Epics stage writes it.</div>`}
    ${due.length ? `<h3>Due by launch</h3>${due.map(m => wzMatterHtml(m)).join("")}` : ""}
    ${loose.length ? `<div class="wzRow">${wzBtn(loose.length === 1 ? "Go on with the one that does not block" : `Go on with all ${loose.length} that do not block`, "matter", {action: "assume_all"})}</div><div class="muted">Start building goes on with those you leave open, and records them as assumptions.</div>` : ""}
    </section>
    <details class="lbMoreBox"><summary>Exact commands, setup tasks, this machine, cost and models</summary>
    <h3>Commands AOS will run</h3>${commands.length ? commands.map(([k, v]) => `<div class="mono">${esc(k)}: ${esc(v)}</div>`).join("") : `<div class="muted">Not known yet.</div>`}
    <h3>Setup tasks</h3>${tasks.map(m => wzMatterHtml(m)).join("") || `<div class="muted">None.</div>`}
    ${(pre.missing || []).length ? `<h3>Not on this machine yet</h3>${pre.missing.map(x => `<div class="warn">${esc(x)}</div>`).join("")}<div class="muted">You can start without these. Settings, Requirements, says how to add them.</div>` : ""}
    <h3>Cost and models</h3><div>Planning so far: ${esc(wzMoney(p.spend))}</div>
    ${models.map(([k, v]) => `<div class="mono">${esc(k)}: ${esc(v)}</div>`).join("") || `<div class="muted">Models not reported yet.</div>`}
    <div>${pre.auto_approve === true ? "Planned items start without your approval." : pre.auto_approve === false ? "Planned items wait for your approval." : "Planned items follow this project's approval setting."}</div>
    </details>`;
}

function wzMatterHtml(m) {
  const id = m.id;
  return `<div class="wzMatter"><span>${esc(m.text)} <span class="muted">${esc([m.kind, m.due && "due " + m.due, m.state !== "open" && m.state, m.blocking && "blocking"].filter(Boolean).join(", "))}</span></span>`
    + (!m.state || m.state === "open" ? `<span class="wzRow">` + (m.kind === "task" ? wzBtn("Done", "matter", {id, action: "done"}, true)
      : wzBtn("Settle it", "matter", {id, action: "done"}, true) + wzBtn("Go on with the assumption", "matter", {id, action: "assume"}))
      + wzBtn("Does not apply", "matter", {id, action: "drop"}) + `</span>` : "") + `</div>`;
}

function wzOverviewHtml(p) {
  const ready = (p.depths || {})[p.wizard.path] || [];
  const w = p.wizard, st = w.state, over = p.limit && p.spend >= p.limit;
  const head = {planning: "Planning", launching: "Launching", building: "Building", abandoned: "Abandoned", complete: "Complete"}[st] || st;
  const docs = [];
  Object.entries(w.stages || {}).forEach(([id, s]) => Object.keys(s.hashes || {}).forEach(path => docs.push([path, id])));
  const epics = (p.epics || []).map(e => {
    const s = e.state === "waits" ? "waits for you (see Needs you)" : (e.state !== "todo" && e.state) || (e.thin ? "not written in full" : "not started");
    const act = st !== "building" ? "" : ["building", "planning", "stuck"].includes(s) ? wzBtn("Stop here", "epic", {id: e.id, action: "stop"})
      : s === "done" || e.state === "waits" ? "" : e.thin ? (!(p.later || {}).epic ? `<span class="muted">Writing later epics in full is not available yet</span>` : wzBtn("Plan it", "epic", {id: e.id, action: "plan"}, true)) : wzBtn("Start", "epic", {id: e.id, action: "start"}, true);
    return `<div class="wzMatter"><span><b>${esc(e.id)} ${esc(e.name)}</b> <span class="muted">${esc(s)}</span><br>${esc(e.outcome)}</span>${act}</div>`;
  }).join("");
  const open = (p.matters || []).filter(m => m.kind !== "task");
  const tasks = (p.matters || []).filter(m => m.kind === "task");
  const nx = wzOverviewNext(p);
  const now = st === "planning" ? (nx ? `Next: ${wzLabel(p, nx)}.` : "Choose a step above.")
    : st === "launching" ? "AOS is setting the project up. The steps below show where it is."
      : st === "building" ? "The project is being built. Start or stop epics below; what needs you shows in Needs you."
        : "Planning is stopped. Every file stays; Carry on picks it up again.";
  return wzHeadHtml(p, "plan", "Everything the plan holds so far: spend, documents, epics, and the list of assumptions, risks and tasks.", now)
    + `<section><h2>${esc(head)} <span class="sub">${esc(w.depth || "")}</span></h2>
    ${st === "launching" || (w.launch && w.launch.step) ? wzStepsHtml(w) : ""}
    ${st === "complete" ? `<div>No more epics are planned. Every file stays.</div><div>${wzBtn("Carry on", "state", {action: "resume"}, true)}</div>` : ""}
    ${st === "abandoned" ? `<div>Planning is stopped. Every file stays.</div><div>${wzBtn("Carry on", "state", {action: "resume"}, true)}</div>` : ""}
    <div>Planning spend: ${esc(wzMoney(p.spend))}${p.limit ? ` of ${esc(wzMoney(p.limit))}` : ""}${over ? ` <span class="warn">limit reached</span>` : ""}
      ${p.limit ? wzBtn("Raise the limit by half", "raiselimit", {value: (p.limit * 1.5).toFixed(2)}) : ""}</div>
    ${wzChecksHtml(p.checks)}
    ${(p.life && p.life.away || []).length ? `<div><b>Decided while you were away</b><ul>${p.life.away.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
    ${(w.late || []).length ? `<div>Stages added by the deeper plan: ${w.late.map(id => wzBtn(id, "view", {view: id})).join(" ")}</div>` : ""}
    <div class="wzRow">${["planning", "building"].includes(st) && w.depth === "quick" && ready.includes("standard") ? wzBtn("Raise to Standard", "state", {action: "raise_depth", value: "standard"}) : ""}
      ${["planning", "building"].includes(st) && (w.depth === "quick" || w.depth === "standard") && ready.includes("thorough") ? wzBtn("Raise to Thorough", "state", {action: "raise_depth", value: "thorough"}) : ""}
      ${st !== "abandoned" && st !== "complete" ? wzBtn("Abandon planning", "abandon") : ""}</div></section>
  <section><h2>Documents</h2>${docs.map(([path, id]) => `<div>${wzBtn(path, "view", {view: id})}</div>`).join("") || `<div class="muted">None approved yet. Open a stage above to read its draft.</div>`}</section>
  <section><h2>Epics</h2>${epics || `<div class="muted">No epics yet.</div>`}</section>
  <section><h2>Register</h2>${open.map(wzMatterHtml).join("") || `<div class="muted">No assumptions, risks or decisions yet.</div>`}</section>
  <section><h2>Checklist</h2>${tasks.map(wzMatterHtml).join("") || `<div class="muted">No setup tasks.</div>`}</section>`;
}

const wzOverviewNext = p => p.wizard.state === "planning" ? wzDefaultView(p) : "";

/* ---- Needs you cards ---- */
// The impact card: the changed requirements and the queued items as keep, edit and replace, then the work not stopped.
function wzImpact(e) {
  const row = (i, more = "") => `<li>#${esc(i.id)} ${esc(i.title)} <span class="muted">${esc(i.status)}${i.why ? ": " + esc(i.why) : ""}</span>${more}</li>`;
  const group = (name, list, more) => `<div style="margin-top:8px"><b>${name}</b> <span class="muted">${list.length}</span></div>`
    + (list.length ? `<ul style="margin:2px 0">${list.map(i => row(i, more ? more(i) : "")).join("")}</ul>` : `<div class="muted">None</div>`);
  const said = (e.said || []).map(r => `<li>${esc(r.id)}<div class="muted">Was: ${esc(r.old || "not there")}</div><div>Now: ${esc(r.new || "removed")}</div></li>`).join("");
  const p = e.impact;
  return (said ? `<ul style="margin:6px 0 0">${said}</ul>` : "")
    + group("Keep", p.keep)
    + group("Edit", p.edit, i => Object.entries(i.set || {}).map(([k, v]) => `<div>New ${k === "pass_mark" ? "pass mark" : "brief"}: ${esc(v)}</div>`).join(""))
    + group("Replace", p.replace, i => `<div>New item: ${esc(i.new)}</div>`)
    + ((e.running || []).length ? group("Running, not stopped", e.running) : "")
    + ((e.merged || []).length ? group("Merged, built to the old text", e.merged) : "")
    + `<div class="muted" style="margin-top:8px">Keep all queued: nothing changes; the queued items run as they are.</div>
      <div class="muted">Apply edits: the items under Edit get their new text; those under Replace stay as they are.</div>
      <div class="muted">Apply edits and replacements: the edits are made, and each item under Replace is cancelled for its new one.</div>`;
}
function wizardCard(e) {
  let body = "", btns = "";
  const stage = e.stage || "";
  if (e.kind === "wizard_reply") btns = wzBtn("Open it", "open", {view: stage}, true) + " " + wzBtn("Not now", "hide", {key: e.key, ts: e.ts});
  else if (e.kind === "wizard_matter") btns = (e.acts || []).map((a, i) => wzBtn(a.label, "matter", {id: e.matter, action: a.id}, !i)).join(" ");
  else if (e.kind === "wizard_spend") btns = wzBtn("Raise by half", "raiselimit", {value: (Number(e.limit) * 1.5).toFixed(2)}, true, !(e.limit > 0))
    + " " + wzBtn("Stop planning", "abandon");
  else if (e.kind === "wizard_launch") btns = wzBtn("Try again", "launch", {action: "retry"}, true) + " " + wzBtn("Do it by hand", "launch", {action: "by_hand"});
  else if (e.kind === "wizard_epic") {
    body = e.written ? "" : `<textarea class="wzLessons" rows="2" style="width:100%;margin-top:6px" aria-label="What did you learn?" placeholder="What did you learn?"></textarea>`;
    btns = (e.written ? wzBtn("Start it", "epic", {id: e.epic, action: "start"}, true) : wzBtn("Plan it", "epic", {id: e.epic, action: "plan"}, true)) + " " + wzBtn("Stop here", "epic", {id: e.epic, action: "stop"});
  } else if (e.kind === "wizard_affected") {
    const m = (e.merged || []).length;
    body = e.impact ? wzImpact(e) : `<ul>${(e.items || []).map(i => `<li>#${esc(i.id)} ${esc(i.title)} <span class="muted">${esc(i.status)}${i.why ? ": " + esc(i.why) : ""}</span></li>`).join("")}</ul>`
      + (m ? `<div class="muted">Merged, built to the old text:</div><ul>${(e.merged || []).map(i => `<li>#${esc(i.id)} ${esc(i.title)}${i.why ? ` <span class="muted">${esc(i.why)}</span>` : ""}</li>`).join("")}</ul>` : "");
    if (e.replan) btns = wzBtn("Try again", "epic", {id: "affected", action: "retry"}, true) + " " + wzBtn("Leave it", "epic", {id: "replan", action: "leave"});
    else btns = (e.acts || []).map(a => wzBtn(a.label, "epic", {id: "affected", action: a.id}, a.id === "apply_edits")).join(" ");
  } else if (e.kind === "wizard_draft") {
    btns = wzBtn("Open it", "open", {view: e.stage}, true) + " " + wzBtn("Put it aside", "epic", {id: e.stage, action: "discard"});
  } else btns = wzBtn("Take the change in", "epic", {id: e.path, action: "take"}, true) + " " + wzBtn("Put the approved one back", "epic", {id: e.path, action: "restore"});
  return `${e.who ? `<b>${esc(e.who)}</b><br>` : ""}${esc(e.text)}${body}<div style="margin-top:6px">${btns}</div>`;
}
function wzHiddenList() { try { return JSON.parse(localStorage.getItem("aos.wzHidden") || "[]"); } catch (e) { return []; } }
// "Not now" lasts until the card is raised again.
function wzHideKey(key, ts) { return `${repo}|${key}|${ts}`; }
function wizardShown(e) {
  if (!WZ_CARDS.includes(e.kind)) return true;
  return !wzHiddenList().includes(wzHideKey(e.key, e.ts));
}

/* ---- Page glue ---- */
const WZ = {repo: null, view: "", plan: null, stage: null, key: "", at: 0, loading: false, again: false, built: "", opts: null,
            reopened: [], result: null, failedShown: "", goto: null, prev: "", doing: "", firstNote: null, gotoAt: 0, files: [], startFiles: {}, start: {phase: "", check: null, drives: [], identity: true}};

function wzDefaultView(p) {
  const w = p.wizard;
  if (!w.depth) return "basics";
  if (w.state !== "planning") return "plan";
  const s = (p.stages || []).find(wzLeft);
  return s ? s.id : "launch";
}
const wzIsStage = v => !!v && !["plan", "basics", "launch"].includes(v);

// Called by the page after each poll and on a tab change.
function wizardRender() {
  const tab = $("#wzTab"), w = S && S.wizard;
  if (!tab) return;
  // A poll that was on its way before the project existed has put the page back on another project: go again.
  if (WZ.goto && WZ.goto !== repo && Date.now() - WZ.gotoAt < 20000 && ((A && A.repos) || []).some(r => r.path === WZ.goto)) { switchRepo(WZ.goto); return; }
  tab.style.display = w ? "" : "none";
  const machine = $("#machinePanel");
  if (machine) machine.style.display = w && curTab === "plan" ? "none" : "";      // the conversation needs the room
  const bar = $("#repo") && $("#repo").closest(".toolbar");                         // the work tools and the folder path
  if (bar) bar.style.display = w && curTab === "plan" ? "none" : "";
  if (!w) { if (curTab === "plan") document.querySelector('nav button[data-tab="work"]').click(); return; }
  if (WZ.repo !== repo) Object.assign(WZ, {repo, view: "", plan: null, stage: null, key: "", built: "", reopened: [], result: null, failedShown: ""});
  if (WZ.goto === repo) { WZ.goto = null; tab.click(); return; }
  if (curTab !== "plan") return;
  const key = JSON.stringify([w.state, w.stage, w.busy, w.epic]);
  if (!WZ.plan || key !== WZ.key || w.busy || Date.now() - WZ.at > 10000) { WZ.key = key; wzLoad(); }
}

async function wzGet(url) {
  const r = await fetch(q(url)), j = await r.json();
  if (!r.ok) throw new Error(j.error || ("Error " + r.status));
  return j;
}
// The feedback list under the Plan tab: every owner message, newest first. Full text opens on tap.
const FB_KIND = {fix: "Fix", adjust: "Adjust", add: "Add", later: "Later", direction: "Direction", answer: "Answer", none: "No kind"};
async function fbLoad(mine) {
  let j;
  try { j = await wzGet("/api/feedback"); } catch (e) { return; }
  if (mine === repo) fbDraw(j.records || []);
}
function fbRowHtml(r) {
  const short = r.message.length > 140 ? r.message.slice(0, 140) + "..." : r.message;
  const from = r.source === "telegram" ? "Telegram" : "Chat";
  const items = r.items.map(i => `<button type="button" class="b shrink" onclick="showItems(${+i.id})">#${+i.id}${i.title ? " " + esc(i.title) : ""}</button>`).join(" ");
  const targets = [items, r.epic ? `<span class="fbTag">Epic ${esc(r.epic)}</span>` : ""].filter(Boolean).join(" ");
  return `<div class="fbRow">
    <div class="fbMeta"><span>${esc(when(r.ts))}</span><span class="fbTag">${from}</span><span class="fbTag">${esc(FB_KIND[r.kind] || r.kind)}</span>${r.dropped ? `<span class="fbTag fbDrop">Dropped</span>` : ""}</div>
    <details><summary>${esc(short)}</summary><div class="fbFull">${esc(r.message)}</div>${r.summary ? `<div>${esc(r.summary)}</div>` : ""}</details>
    ${targets ? `<div class="fbTargets">${targets}</div>` : `<div class="muted">No target</div>`}
    ${r.dropped ? `<div class="fbDropped">${esc(r.dropped)}</div>` : ""}
    <div>${r.landed ? `Landed: ${esc(r.landed)}` : `<span class="muted">Not landed yet</span>`}</div>
  </div>`;
}
function fbDraw(rows) {
  const box = $("#fbList");
  if (!box) return;
  box.style.display = "";
  setHTML("#fbList", `<h2>Feedback <span class="muted">${rows.length}</span></h2>` +
    (rows.length ? rows.map(fbRowHtml).join("") : `<div class="muted">Nothing yet. What you tell the orchestrator shows here.</div>`));
}

async function wzLoad() {
  if (WZ.loading) { WZ.again = true; return; }
  WZ.loading = true;
  const mine = repo;
  try {
    const p = await wzGet("/api/plan");
    if (mine !== repo || !p.wizard) return;
    WZ.plan = p; WZ.at = Date.now();
    fbLoad(mine);
    if (!WZ.view) WZ.view = wzDefaultView(p);
    if (WZ.view === "basics" && !WZ.opts) WZ.opts = await wzGet("/api/newproject/options?idea=").catch(() => ({}));
    if (wzIsStage(WZ.view)) {
      const id = WZ.view, d = await wzGet("/api/plan/stage?id=" + encodeURIComponent(id));
      if (mine !== repo || id !== WZ.view) return;
      WZ.stage = d;
    }
    wzDraw();
  } catch (e) { toast(e.message); }
  finally { WZ.loading = false; if (WZ.again) { WZ.again = false; wzLoad(); } }
}

function wzShow(view) {
  if (view !== WZ.view) WZ.prev = WZ.view;
  WZ.view = view; WZ.result = null; WZ.stage = null; WZ.built = "";
  wzLoad();
}

const wzCanChange = (p, view) => view === "plan" && p.wizard.state !== "abandoned" && !!(p.later || {}).change;
function wzDraw() {
  const p = WZ.plan, main = $("#wzMain");
  if (!p || !main) return;
  setHTML("#wzStrip", wzStripHtml(p, WZ.view));
  const view = WZ.view;
  if (view === "basics") {
    // Built once: a redraw would throw away what is being typed.
    if (WZ.built !== "basics") {
      WZ.built = "basics"; main._html = null; main.innerHTML = wzBasicsHtml(p.wizard, WZ.opts, WZ.reopened, p.depths, p);
      $("#wzFirstNote").value = wzNote() || "";
    }
    return;
  }
  if (wzIsStage(view)) {
    const d = WZ.stage;
    if (!d) return;
    if (d.board) return wzLookDraw(d, main);
    if (WZ.built !== view) {
      WZ.built = view; main._html = null;
      main.innerHTML = `<div id="wzHeadBox"></div><div id="wzAskBox"></div>
        <section class="lbTell" aria-label="Tell the coach">${wzTellHtml("wzSay", "Tell the coach", `Answer it, or tell it anything: a change of direction, a detail it missed${PHONE.matches ? "" : ". Ctrl+Enter sends"}`, "Send", "send",
          `<div class="wzAttachRow"><label class="wzAttach">Attach files<input type="file" id="wzAttach" multiple></label> <span class="muted" id="wzAttachNames"></span></div>`)}</section>
        <div class="wzStage"><section><h2>Conversation</h2><div id="wzTurns"></div><div id="wzBar"></div></section>
        <section><h2>Draft <span class="sub">what the coach has written so far</span></h2><div id="wzDocs"></div></section></div>
        <div class="wzFoot" id="wzFoot"></div>`;
    }
    const state = wzStageState(d, !!(S.wizard && S.wizard.busy && S.wizard.stage === d.id));
    setHTML("#wzHeadBox", wzHeadHtml(p, view, WZ_PURPOSE[view] || "", wzStageNow(d, state, p)));
    // The coach's open question is the page's real action, so it stands above the box and the conversation.
    // Once the draft is complete, approving is the main action and the question stays in the conversation.
    const ask = state === "ready" ? "" : wzAskHtml(d, state), last = (d.turns || [])[(d.turns || []).length - 1];
    setHTML("#wzAskBox", ask ? `<section class="wzAskNow"><div class="lbWho">Coach asks</div>${last && last.text ? `<div class="wzAskSaid">${md(String(last.text).split("\n")[0].slice(0, 240))}</div>` : ""}${ask}</section>` : "");
    setHTML("#wzTurns", wzTurnsHtml(d, state, !!ask));
    setHTML("#wzBar", wzStageBarHtml(d, state, WZ.result));
    setHTML("#wzDocs", wzDocsHtml(d));
    setHTML("#wzFoot", wzStageFootHtml(d, state, WZ.result, p));
    $("#wzSend").disabled = state === "working" || state === "approved" || state === "skipped";
    $("#wzSend").textContent = state === "failed" ? "Send again" : state === "working" ? "Coach is working" : "Send";
    const back = state === "failed" && d.failed && d.failed.text;
    if (back && WZ.failedShown !== back && !$("#wzSay").value) { $("#wzSay").value = back; WZ.failedShown = back; }
    return;
  }
  if (WZ.built !== "plan") {
    WZ.built = "plan"; main._html = null; WZ.limitSeen = undefined;
    // The note, change and limit boxes stay outside the redrawn part, so typing in them is never thrown away.
    main.innerHTML = `<div id="wzBodyHead"></div>
      <section id="wzNoteBox" class="lbTell" aria-label="Tell the coach">${wzTellHtml("wzNote", "Tell the coach", "Something every later step should keep in mind", "Keep it", "note")}<div class="muted wzTellNote">Kept with the plan's decisions; the coach reads it in every later step.</div></section>
      <section id="wzChangeBox" class="lbTell" aria-label="Change the plan">${wzTellHtml("wzChange", "Change the plan", "What should change?", "Send the change", "change")}</section>
      <div id="wzBody"></div>
      <section id="wzLimitBox"><label class="wzField">Spend limit<input id="wzLimit" type="number" min="0" max="1000000" step="0.01" placeholder="No limit"></label> ${wzBtn("Save", "limit", {})}<div class="muted">Optional. Planning stops here and asks you, for when you are on a tight budget.</div></section>
      <div class="wzFoot" id="wzFoot"></div>`;
  }
  const [head, body] = (view === "launch" ? wzLaunchHtml(p) : wzOverviewHtml(p)).split("<!--wzhead-->");
  setHTML("#wzBodyHead", head);
  setHTML("#wzBody", body);
  const change = wzCanChange(p, view);
  $("#wzChangeBox").style.display = change ? "" : "none";
  $("#wzNoteBox").style.display = !change && p.wizard.state === "planning" ? "" : "none";
  $("#wzLimitBox").style.display = view === "launch" ? "none" : "";
  const nx = view === "plan" ? wzOverviewNext(p) : "";
  setHTML("#wzFoot", wzFootHtml(p, view, view === "launch" ? "" : nx ? wzBtn("Go to " + wzLabel(p, nx), "view", {view: nx}, true) : ""));
  if (WZ.limitSeen !== p.limit) {          // the box takes the saved figure only when that figure changes
    WZ.limitSeen = p.limit;
    $("#wzLimit").value = p.limit ? Number(p.limit).toFixed(2) : "";
  }
}

// The words for the coach typed on Basics, kept until the first message to a stage carries them.
function wzNote(text) {
  let all = {};
  try { all = JSON.parse(localStorage.getItem("aos.wzFirstNote") || "{}"); } catch (e) { all = {}; }
  if (text === undefined) return all[repo] || "";
  if (text) all[repo] = text; else delete all[repo];
  localStorage.setItem("aos.wzFirstNote", JSON.stringify(all));
  WZ.firstNote = all;
  return text;
}

async function wzReadFiles(input) {
  return Promise.all([...((input && input.files) || [])].map(async f => ({name: f.name, text: await f.text()})));
}

async function wzSend(text) {
  const stage = WZ.view, box = $("#wzSay"), attach = $("#wzAttach");
  const typed = box ? box.value.trim() : "";
  text = text || typed;
  const files = (WZ.startFiles[repo] || []).concat(await wzReadFiles(attach));
  if (!text && !files.length) return toast("Type a message first.");
  const note = wzNote();               // what the owner told the coach on Basics goes with the first message
  await post("/api/plan/send", {stage, text: (note ? `Before we start: ${note}\n\n` : "") + (text || "See the attached files."), files});
  delete WZ.startFiles[repo];
  if (note) wzNote("");
  WZ.result = null;
  if (box && (text === typed)) box.value = "";
  if (attach) { attach.value = ""; if ($("#wzAttachNames")) $("#wzAttachNames").textContent = ""; }
  wzLoad();
}

async function wzApprove(stage, keep) {
  WZ.result = await post("/api/plan/approve", keep ? {stage, keep} : {stage});
  if (WZ.result.ok) { WZ.view = ""; WZ.built = ""; WZ.result = null; }
  wzLoad();
}

async function wzBasics() {
  const v = id => ($("#" + id) ? $("#" + id).value : "");
  const kind = v("wzKind"), path = kind === "game" ? "game" : "app";
  const body = {path, depth: (document.querySelector('input[name="wzDepth"]:checked') || {}).value || "quick", kind,
                means: v("wzMeans"), why: v("wzWhy"), topics: Object.fromEntries(WZ_TOPICS.map(([k]) => [k, v("wzTopic-" + k)]))};
  if (path === "game") { body.genre = v("wzGenre"); body.feeling = v("wzFeeling"); body.session = v("wzSession"); if (v("wzUnity")) body.unity = v("wzUnity"); }
  if (v("wzFirstNote").trim()) wzNote(v("wzFirstNote").trim());
  const j = await post("/api/plan/basics", body);
  WZ.reopened = j.reopened || [];
  if (WZ.reopened.length) toast("Reopened: " + WZ.reopened.join(", "));
  WZ.view = ""; WZ.built = "";
  wzLoad();
}

// What the page says while a button's request is on its way, so no step sits silent.
const WZ_DOING = {basics: "Saving the basics...", send: "Sending to the coach...", say: "Sending to the coach...", start: "Starting the coach...",
  fix: "Sending to the coach...", approve: "Approving: saving and committing the documents...", keep: "Saving...", stop: "Stopping the coach...",
  skip: "Skipping...", reopen: "Reopening...", matter: "Saving...", launch: "Starting...", epic: "Working...", change: "Sending the change...",
  note: "Keeping your note...", state: "Saving...", limit: "Saving...", raiselimit: "Saving..."};
function wzDoing(text) {
  WZ.doing = text;
  if (typeof document !== "undefined" && document.querySelectorAll) document.querySelectorAll(".wzDoing").forEach(el => { el.textContent = text; });
}
async function wzClick(btn) {
  const a = btn.dataset.wz;
  if (!WZ_DOING[a]) return wzAct(btn);
  wzDoing(WZ_DOING[a]);
  try { return await wzAct(btn); } finally { wzDoing(""); }
}
async function wzAct(btn) {
  const a = btn.dataset.wz, d = btn.dataset;
  if (a === "view") return wzShow(d.view);
  if (a === "firstnote") {
    const text = $("#wzFirstNote").value.trim();
    wzNote(text);
    document.querySelectorAll(".wzTellNote").forEach(el => { el.textContent = text ? "Kept. It goes with your first message to the coach." : "It goes with your first message to the coach."; });
    return toast(text ? "Kept for the coach." : "Cleared.");
  }
  if (a === "open") { document.querySelector('nav button[data-tab="plan"]').click(); return d.view ? wzShow(d.view) : null; }
  if (a === "hide") { localStorage.setItem("aos.wzHidden", JSON.stringify([...wzHiddenList(), wzHideKey(d.key, d.ts)].slice(-200))); return renderNeeds(); }
  if (a === "drive") { $("#wzParent").value = d.path; return wzCheck(); }
  if (a === "openexisting") { wzCloseStart(); return openRepo(d.path); }
  if (a === "basics") return wzBasics();
  if (a === "send") return wzSend();
  if (a === "say") return wzSend(d.text);
  if (a === "start") return wzSend($("#wzSay").value.trim() || "Start.");
  if (a === "fix") {
    const list = ((WZ.result && WZ.result.problems) || (WZ.stage && WZ.stage.checks) || []).filter(c => c.level !== "warn");
    return wzSend("Fix these:\n" + list.map(wzCheckLine).join("\n"));
  }
  if (a === "approve" || a === "keep") return wzApprove(d.stage, d.keep);
  if (a === "stop") await post("/api/plan/stop", {});
  else if (a === "skip") {
    const reason = prompt("Skip this stage? Its document is not written, and later stages go on without it. You can reopen it any time.\n\nWhy skip it?");
    if (reason === null) return;
    await post("/api/plan/skip", {stage: d.stage, reason});
  } else if (a === "reopen") await post("/api/plan/reopen", {stage: d.stage});
  else if (a === "matter") await post("/api/plan/matter", {id: Number(d.id), action: d.action});
  else if (a === "launch") await post("/api/plan/launch", {action: d.action});
  else if (a === "epic") {
    const box = btn.closest(".need") && btn.closest(".need").querySelector(".wzLessons");
    await post("/api/plan/epic", box && box.value.trim() ? {id: d.id, action: d.action, lessons: box.value.trim()} : {id: d.id, action: d.action});
  } else if (a === "note") {
    const text = $("#wzNote").value.trim();
    if (!text) return toast("Type what the coach should keep in mind.");
    await post("/api/plan/matter", {action: "add", kind: "decision", text});
    $("#wzNote").value = "";
    toast("Kept with the plan's decisions.");
  } else if (a === "change") {
    const text = $("#wzChange").value.trim();
    if (!text) return toast("Say what should change.");
    await post("/api/plan/change", {text});
    $("#wzChange").value = "";
  } else if (a === "state") await post("/api/plan/state", d.value ? {action: d.action, value: d.value} : {action: d.action});
  else if (a === "limit") await post("/api/plan/state", {action: "set_limit", value: $("#wzLimit").value.trim() === "" ? 0 : Number($("#wzLimit").value)});
  else if (a === "raiselimit") await post("/api/plan/state", {action: "raise_limit", value: Number(d.value)});
  else if (a === "abandon") {
    if (!confirm("Stop planning this project? Every file stays, and you can carry on later.")) return;
    await post("/api/plan/state", {action: "abandon"});
  }
  WZ.at = 0;
  wzDraw(); wzLoad();
}

/* ---- Start dialog glue ---- */
function wzStartOpen() {
  Object.assign(WZ.start, {phase: "", check: null});
  const el = $("#wzStart");
  el.innerHTML = `<div class="box"><div class="top"><b id="wzStartTitle">New project</b><button type="button" class="b" id="wzStartClose">Close</button></div><div class="body">
    <label class="wzField">Your idea<textarea id="wzIdea" rows="4"></textarea></label>
    <label class="wzField">Notes or files to start from (optional)<input type="file" id="wzStartFiles" multiple></label>
    <label class="wzField">Name (the folder's name)<input id="wzName" maxlength="50"></label>
    <label class="wzField">Where<span class="wzRow"><input id="wzParent" placeholder="Folder that will hold the project"><button type="button" class="b" id="wzBrowse">Browse...</button></span></label>
    <div class="wzRow" id="wzDrives"></div>
    <div id="wzIdent" hidden><div class="muted">Git has no name and email yet. They are set for this project only.</div>
      <label class="wzField">Your name<input id="wzGitName"></label><label class="wzField">Email<input id="wzGitMail" type="email"></label></div>
    <div id="wzStartState" role="status"></div></div>
    <div class="foot"><button type="button" class="b primary" id="wzCreate" disabled>Create project</button></div></div>`;
  el.style.display = "flex";
  $("#wzStartClose").onclick = wzCloseStart;
  $("#wzCreate").onclick = wzCreate;
  $("#wzIdea").onchange = wzOptions;
  $("#wzName").oninput = () => { $("#wzName").dataset.typed = "1"; };
  $("#wzName").onchange = wzCheck;
  $("#wzParent").onchange = wzCheck;
  $("#wzBrowse").onclick = async () => {
    const j = await post("/api/browse", {initial: $("#wzParent").value, title: "Choose the folder that will hold the project"});
    if (j.path) { $("#wzParent").value = j.path; wzCheck(); }
  };
  wzStartDraw(); wzOptions();
  $("#wzIdea").focus();
}
function wzCloseStart() { $("#wzStart").style.display = "none"; $("#newProjectBtn").focus(); }
function wzStartDraw() {
  const s = WZ.start;
  setHTML("#wzStartState", wzStartHtml(s));
  setHTML("#wzDrives", wzDrivesHtml(s.drives, (s.unity || []).length ? 20 : 10));
  $("#wzIdent").hidden = s.identity !== false;
  $("#wzCreate").disabled = !(s.check && s.check.ok) || s.phase === "creating" || s.phase === "checking";
}
async function wzOptions() {
  try {
    const r = await fetch("/api/newproject/options?idea=" + encodeURIComponent($("#wzIdea").value)), j = await r.json();
    if (!r.ok) throw new Error(j.error || ("Error " + r.status));
    Object.assign(WZ.start, {drives: j.drives, identity: j.identity, unity: j.unity});
    const name = $("#wzName");
    if (!name.dataset.typed && j.name) { name.value = j.name; wzCheck(); }
    wzStartDraw();
  } catch (e) { toast(e.message); }
}
async function wzCheck() {
  const parent = $("#wzParent").value.trim(), name = $("#wzName").value.trim();
  Object.assign(WZ.start, {check: null, phase: parent && name ? "checking" : ""});
  wzStartDraw();
  if (!parent || !name) return;
  try {
    const c = await post("/api/newproject/check", {parent, name});
    if ($("#wzParent").value.trim() !== parent || $("#wzName").value.trim() !== name) return;    // an older answer
    Object.assign(WZ.start, {check: c, phase: ""});
  } catch (e) { Object.assign(WZ.start, {phase: "", check: {ok: false, why: e.message}}); }
  wzStartDraw();
}
async function wzCreate() {
  const idea = $("#wzIdea").value.trim();
  if (!idea) { toast("Write your idea first."); return $("#wzIdea").focus(); }
  const body = {parent: $("#wzParent").value.trim(), name: $("#wzName").value.trim(), idea};
  if (WZ.start.identity === false) {
    body.ident = {name: $("#wzGitName").value.trim(), email: $("#wzGitMail").value.trim()};
    if (!body.ident.name || !body.ident.email) return toast("Git needs your name and email.");
  }
  const files = await wzReadFiles($("#wzStartFiles"));
  WZ.start.phase = "creating"; wzStartDraw();
  try {
    const j = await post("/api/newproject/create", body);
    if (files.length) WZ.startFiles[j.path] = files;      // sent with the first stage message
    WZ.goto = j.path; WZ.gotoAt = Date.now();
    wzCloseStart();
    switchRepo(j.path);
  } catch (e) { Object.assign(WZ.start, {phase: "failed", why: e.message || "Failed."}); wzStartDraw(); }
}

if (typeof document !== "undefined" && document.addEventListener) {
  document.addEventListener("click", e => {
    const btn = e.target.closest && e.target.closest("[data-wz]");
    if (btn) Promise.resolve(wzClick(btn)).catch(() => {});     // post() has already shown the error
  });
  document.addEventListener("change", e => {                      // web apps and games can have different depths ready
    if (e.target.id === "wzAttach" && $("#wzAttachNames")) $("#wzAttachNames").textContent = [...e.target.files].map(f => f.name).join(", ");
    if (e.target.id === "wzKind" && $("#wzGameOnly")) $("#wzGameOnly").style.display = e.target.value === "game" ? "" : "none";
    if (e.target.id === "wzKind" && WZ.plan) $("#wzDepths").innerHTML = wzDepthsHtml(WZ.plan.depths,
      e.target.value === "game" ? "game" : "app", (document.querySelector('input[name="wzDepth"]:checked') || {}).value);
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && $("#wzStart") && $("#wzStart").style.display === "flex") wzCloseStart();
    if (e.key === "Enter" && e.ctrlKey && e.target.id === "wzSay" && !$("#wzSend").disabled) wzSend().catch(() => {});
  });
  const open = $("#newProjectBtn");
  if (open) open.onclick = wzStartOpen;
}
