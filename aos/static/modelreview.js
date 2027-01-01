/* The 3D review tab: the queue, the verdicts, the pinned comments and the badge. The canvas itself is in
   modelstage.js, loaded when the tab is first opened. Loaded after the page's own script and uses its
   $, esc, q, post, toast, setHTML, curTab, repo, wsFolder and S.
   A project with no models published costs one small request now and then, and the tab stays hidden. */

const MR = {repo: "", list: null, asset: "", detail: null, mode: "now", stage: null, loading: false,
            shown: "", sel: null, pin: null, pinning: false, paint: "", preset: "studio", toggles: {}, busy: false};
const MR_WORD = {to_review: "To review", approve: "Approved", fix: "Fix sent", rethink: "Rethink sent"};
const MR_VERDICTS = [["approve", "Approve", "Keep this version as it is. Nothing new is made"],
                     ["fix", "Fix", "The maker repairs this model, following your note and pin"],
                     ["rethink", "Rethink", "The maker starts over with a different method"]];
// Where the work item a Fix or Rethink became stands, in the owner's words.
const MR_STAGE = {proposed: "proposed: it waits for you to start it", queued: "queued: it starts when its turn comes",
  running: "being worked on", starting: "starting", needs_input: "waiting for your answer",
  waiting_vgac: "waiting for the asset generator", review: "done, waiting for review", ready: "done, waiting to merge",
  merging: "merging", merged: "done. The new version appears here when it is published",
  sent_back: "sent back for another try", failed: "failed. See the Work tab", conflict: "stuck on a merge conflict",
  test_failed: "failed its tests", no_changes: "ended with no changes", cancelled: "cancelled"};

const mrBtn = (label, act, data = "", on = false, cls = "") =>
  `<button type="button" class="b${on ? " primary" : ""}${cls}" data-mr="${act}" data-v="${esc(data)}" aria-pressed="${on}">${esc(label)}</button>`;
const mrVersion = () => MR.detail && MR.detail.versions.find(v => v.hash === MR.detail.current);
const mrDraftKey = () => `aos.mr.${repo}|${MR.asset}|${MR.detail ? MR.detail.current : ""}`;

function mrSkeleton() {
  $("#mrRoot").innerHTML = `<div class="mrGrid">
    <section class="mrQueue"><h2>Models</h2><div id="mrList"></div></section>
    <section class="mrMain">
      <div id="mrHead"></div>
      <div class="mrBar" id="mrViews"></div>
      <div class="mrStage"><canvas id="mrCanvas" aria-label="3D model. Drag to turn it, scroll or pinch to zoom."></canvas>
        <div id="mrTags"></div><div id="mrSaid" class="mrOver"></div><div id="mrNote" class="mrOver" role="status"></div></div>
      <div class="mrBar" id="mrTools"></div>
      <div class="mrBar" id="mrColours"></div>
    </section>
    <section class="mrSide">
      <h3>Your verdict</h3>
      <div id="mrNext" role="status"></div>
      <label class="mrField">Note for the maker<textarea id="mrText" rows="3" placeholder="What is wrong, or what to keep"></textarea></label>
      <div id="mrPin"></div>
      <div class="mrBar mrVerdicts">${MR_VERDICTS.map(([k, l, tip]) =>
        `<button type="button" class="b mrV ${k}" data-mr="verdict" data-v="${k}" aria-pressed="false" title="${esc(tip)}">${l}</button>`).join("")}</div>
      <ul class="mrHelp">${MR_VERDICTS.map(([k, l, tip]) => `<li><b class="${k}">${l}</b> ${esc(tip)}</li>`).join("")}</ul>
      <h3>Pinned comments</h3><div id="mrComments"></div>
      <h3>Critic</h3><div id="mrCritic"></div>
    </section></div>`;
  $("#mrText").oninput = e => localStorage.setItem(mrDraftKey(), e.target.value);
  $("#mrRoot").onclick = mrClick;
}

function mrDraw() {
  if (!MR.list) return;
  setHTML("#mrList", MR.list.assets.map(a =>
    `<button type="button" class="mrItem${a.asset === MR.asset ? " on" : ""}" data-mr="open" data-v="${esc(a.asset)}">
       <span>${esc(a.asset)}</span><span class="mrState ${esc(a.status)}">${MR_WORD[a.status]} - v${a.version}</span></button>`).join("")
    || `<div class="empty">No models yet.</div>`);
  const d = MR.detail, v = mrVersion(), style = MR.list.style || {};
  if (!d || !v) { setHTML("#mrHead", `<div class="muted">Choose a model.</div>`); return; }
  const said = v.verdict;
  // A verdict button reads as chosen once it has been said of this version.
  document.querySelectorAll('#mrRoot [data-mr="verdict"]').forEach(b => {
    const on = !!said && said.word === b.dataset.v;
    b.classList.toggle("on", on);
    b.setAttribute("aria-pressed", on);
    b.disabled = MR.busy;
    b.textContent = MR.busy === b.dataset.v ? "Sending..." : MR_VERDICTS.find(x => x[0] === b.dataset.v)[1];
  });
  setHTML("#mrNext", mrNext(v));
  setHTML("#mrHead", `<h2>${esc(d.asset)} <span class="sub">version ${d.version} of ${d.versions.length}</span></h2>
    <div class="muted">${MR_WORD[d.status]}${v.work ? ` as #${v.work.item}, ${esc((MR_STAGE[v.work.status] || v.work.status).split(":")[0].split(".")[0])}` : ""}${d.approved_before ? `: approved before, as version ${d.approved_before}` : ""}</div>`);
  const modes = d.before ? mrBtn("Now", "mode", "now", MR.mode === "now") + mrBtn("Before", "mode", "before", MR.mode === "before")
    + mrBtn("Side by side", "mode", "side", MR.mode === "side") : "";
  setHTML("#mrViews", modes + ["front", "back", "left", "right", "top"].map(n => mrBtn(n[0].toUpperCase() + n.slice(1), "view", n)).join("")
    + (style.camera ? mrBtn("Player's eye", "eye") : ""));
  setHTML("#mrTools", [["studio", "Studio"], ["game", "Game light"], ["night", "Night"]].map(([k, l]) => mrBtn(l, "light", k, MR.preset === k)).join("")
    + [["person", "1.8 m person"], ["inside", "Inside-out faces"], ["wire", "Wireframe"]].map(([k, l]) => mrBtn(l, "toggle", k, !!MR.toggles[k])).join(""));
  const pal = (Array.isArray(style.palette) ? style.palette : []).filter(c => c && /^#[0-9a-f]{6}$/i.test(c.hex || ""));
  setHTML("#mrColours", pal.length ? `<span class="muted">Try a colour, then tap a part:</span>` + pal.map(c =>
    `<button type="button" class="mrSwatch${MR.paint === c.hex ? " on" : ""}" data-mr="paint" data-v="${c.hex}" style="background:${c.hex}" title="${esc(c.job || c.hex)}" aria-label="${esc(c.job || c.hex)}"></button>`).join("")
    + mrBtn("Reset colours", "reset") : "");
  setHTML("#mrPin", `<div class="mrBar">${mrBtn(MR.pinning ? "Tap the model..." : "Pin to a spot", "pinmode", "", MR.pinning)}`
    + (MR.pin ? mrBtn("Save comment", "comment") + mrBtn("Remove pin", "unpin") : "") + `</div>`
    + (MR.pin ? `<div class="muted">A spot is pinned. Save it as a comment, or send it with Fix or Rethink.</div>` : ""));
  const picked = MR.mode === "now" ? v.comments[MR.sel] : null;
  setHTML("#mrSaid", picked ? esc(picked.text) : "");
  const number = h => (d.versions.find(x => x.hash === h) || {}).n;
  const before = d.before ? `<span class="mrTag">v${number(d.before)} (before)</span>` : "";
  const now = `<span class="mrTag">v${d.version} (current)</span>`;
  setHTML("#mrTags", MR.mode === "side" ? before + now : MR.mode === "before" ? before : now);
  setHTML("#mrComments", v.comments.map((c, i) => `<button type="button" class="mrItem${picked === c ? " on" : ""}" data-mr="goto" data-v="${i}" aria-pressed="${picked === c}"><span>${esc(c.text)}</span></button>`).join("")
    || `<div class="muted">None on this version.</div>`);
  setHTML("#mrCritic", v.critic ? `<div class="mrCritic">${esc(v.critic)}</div>` : `<div class="muted">No critic text for this version.</div>`);
}

// What the verdict on this version started, and where that work is now.
function mrNext(v) {
  const said = v.verdict, when = said ? ` on ${esc(said.at.slice(0, 16).replace("T", " "))}` : "";
  const note = said && said.note ? `<blockquote>${esc(said.note)}</blockquote>` : "";
  if (!said) return `<div class="mrNext">Not reviewed yet. Your verdict goes on version ${v.n}.</div>`;
  if (said.word === "approve") return `<div class="mrNext approve"><b>Approved</b>${when}. Nothing more is made for this version.${note}</div>`;
  const word = said.word === "fix" ? "Fix" : "Rethink", w = v.work;
  if (!("work" in v)) return `<div class="mrNext ${said.word}"><b>${word} sent</b>${when}.${note}</div>`;   // an older AOS
  if (!w) return `<div class="mrNext ${said.word}"><b>${word} saved</b>${when}, but no work item made this version, so nothing was sent to a maker.${note}</div>`;
  const moved = w.item !== w.sent ? ` (a later try of #${w.sent})` : "";
  const why = w.notes && !/^Merged in batch/.test(w.notes) ? `<div class="muted">${esc(w.notes)}</div>` : "";
  return `<div class="mrNext ${said.word}"><b>${word} sent</b>${when}. ${said.word === "fix" ? "A maker will repair this model" : "A maker will make it again a different way"} as work item <b>#${w.item}</b>${moved}.
    <div class="mrStage2">Now: ${esc(MR_STAGE[w.status] || w.status.replace(/_/g, " "))}</div>${why}${note}</div>`;
}

const mrNote = text => setHTML("#mrNote", text ? esc(text) : "");

async function mrGet(url) {
  const r = await fetch(q(url)), j = await r.json();
  if (!r.ok) throw new Error(j.error || "No answer from AOS");
  return j;
}

// Put the current version (and, in Before or Side by side, the one before it) on the canvas.
async function mrShow(keepView) {
  const d = MR.detail;
  if (!d) return;
  const want = MR.mode === "before" ? [d.before] : MR.mode === "side" ? [d.before, d.current] : [d.current];
  try {
    if (!MR.stage) {
      const m = await import("/static/modelstage.js");
      MR.stage = MR.stage || m.createStage($("#mrCanvas"), mrTap);
    }
    mrNote("Loading...");
    const buffers = await Promise.all(want.map(async h => {
      const r = await fetch(q(`/api/review3d/file?v=${h}`));
      if (!r.ok) throw new Error("the model file is missing");
      return r.arrayBuffer();
    }));
    MR.stage.set({preset: MR.preset, lighting: (MR.list.style || {}).lighting, ...MR.toggles});
    if (await MR.stage.show(buffers, keepView)) { mrNote(""); MR.shown = d.current; }
  } catch (e) { mrNote("This model cannot be shown: " + e.message); }
}

async function mrOpen(asset) {
  const same = asset === MR.asset;
  MR.asset = asset;
  try {
    const d = await mrGet(`/api/review3d/asset?asset=${encodeURIComponent(asset)}`);
    if (MR.asset !== asset) return;                 // another one was chosen meanwhile
    MR.detail = d; MR.mode = "now"; MR.sel = null; MR.pin = null; MR.pinning = false;
    $("#mrText").value = localStorage.getItem(mrDraftKey()) || "";
    mrDraw();
    await mrShow(same);
  } catch (e) { toast(e.message); }
}

function mrTap(mesh, point) {
  if (MR.pinning) {
    MR.sel = null;
    MR.pin = {point, camera: MR.stage.cameraView()};
    MR.pinning = false;
    MR.stage.setMarker(point);
    mrDraw();
  } else if (MR.paint) MR.stage.paint(mesh, MR.paint);
}

async function mrSend(path, body) {
  const d = MR.detail, key = mrDraftKey();
  const got = await post(q(path), {asset: d.asset, version: d.current, ...body});
  localStorage.removeItem(key);
  $("#mrText").value = "";
  MR.pin = null;
  if (MR.stage) MR.stage.setMarker(null);
  return got;
}

async function mrClick(e) {
  const b = e.target.closest("[data-mr]");
  if (!b || MR.busy || b.disabled) return;
  const act = b.dataset.mr, v = b.dataset.v, st = MR.stage;
  if (act === "open") return mrOpen(v);
  if (!MR.detail) return;
  if (act === "mode") { MR.mode = v; MR.sel = null; MR.pin = null; MR.pinning = false; mrDraw(); return mrShow(true); }
  if (act === "view" && st) st.view(v);
  if (act === "eye" && st) st.playerView(MR.list.style.camera);
  if (act === "light") { MR.preset = v; if (st) st.set({preset: v}); }
  if (act === "toggle") { MR.toggles[v] = !MR.toggles[v]; if (st) st.set({[v]: MR.toggles[v]}); }
  if (act === "paint") MR.paint = MR.paint === v ? "" : v;
  if (act === "reset") { MR.paint = ""; mrShow(true); }
  if (act === "pinmode") {
    MR.pinning = !MR.pinning;
    if (MR.pinning) { MR.sel = null; if (st) st.setMarker(null); }
    if (MR.pinning && MR.mode !== "now") { MR.mode = "now"; mrShow(true); }     // pins go on the current version
  }
  if (act === "unpin") { MR.pin = null; if (st) st.setMarker(null); }
  if (act === "goto" && st) {
    const c = mrVersion().comments[+v];
    if (MR.mode !== "now") { MR.mode = "now"; await mrShow(true); }
    st.look(c.camera.position, c.camera.target, c.camera.aspect);
    st.setMarker(c.point);
    MR.sel = +v;
  }
  if (act === "comment" || act === "verdict") {
    const text = $("#mrText").value.trim();
    if (act === "comment" && !text) return toast("Write the comment first.");
    MR.busy = act === "verdict" ? v : true;
    if (act === "verdict") mrDraw();
    try {
      if (act === "comment") { await mrSend("/api/review3d/comment", {text, ...MR.pin}); await mrOpen(MR.asset); }
      else {
        const got = await mrSend("/api/review3d/verdict", {verdict: v, note: text, ...(MR.pin || {})});
        if (got && got.work) toast(got.work);
        await mrPoll(true);
        // After Approve, on to the next one that waits. After Fix or Rethink, stay, so what it started shows.
        const next = v === "approve" && MR.list.assets.find(a => a.status === "to_review" && a.asset !== MR.asset);
        await mrOpen(next ? next.asset : MR.asset);
      }
    } catch (err) { /* post has already said why */ }
    MR.busy = false;
  }
  mrDraw();
}

function mrBadge() {
  const tab = $("#mrTab"), n = MR.list ? MR.list.to_review : 0, any = !!(MR.list && MR.list.assets.length);
  tab.style.display = any ? "" : "none";
  setHTML("#mrBadge", n ? `${n}<span class="mrSr"> to review</span>` : "");
  if (!any && curTab === "models") document.querySelector('nav button[data-tab="work"]').click();
}

async function mrPoll(force) {
  if (MR.repo !== repo) {
    Object.assign(MR, {repo, list: null, asset: "", detail: null, shown: "", pin: null});
    mrNote("");
    mrBadge();
  }
  if (!S || !repo || wsFolder || (document.hidden && !force)) return;
  const asked = repo;
  let list;
  try { list = await mrGet("/api/review3d"); } catch (e) { return; }     // the next poll asks again
  if (asked !== repo) return;
  MR.list = list;
  mrBadge();
  if (curTab !== "models") return;
  const mine = list.assets.find(a => a.asset === MR.asset);
  if (!mine) { if (list.assets[0]) await mrOpen(list.assets[0].asset); return; }
  if (MR.detail && mine.current !== MR.detail.current) { toast("A new version arrived."); await mrOpen(MR.asset); return; }
  const w = (mrVersion() || {}).work;
  if (w && !MR.busy && !["merged", "failed", "cancelled"].includes(w.status)) {
    // The work a Fix or Rethink started moves on: fetch where it is, keeping the view and the draft.
    try {
      const d = await mrGet(`/api/review3d/asset?asset=${encodeURIComponent(MR.asset)}`);
      if (MR.detail && d.asset === MR.asset && d.current === MR.detail.current) MR.detail.versions = d.versions;
    } catch (e) { /* the next poll asks again */ }
  }
  mrDraw();
}

mrSkeleton();
$("#mrTab").addEventListener("click", () => mrPoll(true));
setInterval(() => mrPoll(false), 5000);
