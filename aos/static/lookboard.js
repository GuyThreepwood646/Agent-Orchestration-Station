/* The Look board: the directions side by side, choose and combine, one change at a time, the colours, the
   reference pictures, the style test and the lock. Opened from the Look stage and from Settings, Project.
   Loaded after the page's own script and uses its $, esc, q, post, toast, setHTML and repo.
   It asks for nothing until it is opened. */

const LB = {open: false, repo: "", data: null, error: "", timer: null, images: new Map(), take: {}, draft: {}, styles: {},
            checked: {}, edit: "", result: null, lockError: "", big: null, at: 0, width: 0, said: {}, scrollY: 0, loading: false, again: false};
const LB_PARTS = [["palette", "Palette"], ["shapes", "Shapes"], ["lighting", "Light"], ["detail", "Detail"]];
const LB_FOUR = ["hero", "prop", "building", "game_view"];
const LB_SEVEN = [...LB_FOUR, "creature", "wide_scene", "menu"];
const LB_SUBJECT = {hero: "Hero", prop: "Key prop", building: "Building or setting", game_view: "Game camera view",
                    creature: "Creature or enemy", wide_scene: "Wide scene", menu: "Menu with words"};
const LB_CHECKS = {style_match: "Style match", fits_brief: "Fits the brief", reads_in_play: "Reads in play",
                   belongs_together: "Belongs together", can_be_built: "Can be built", own_thing: "Its own thing"};
const LB_STEPS = [["words", "Words"], ["choose", "Choose"], ["refine", "Refine"], ["test", "Style test"]];

const lbBtn = (label, act, data = {}, primary, off) =>
  `<button type="button" class="b${primary ? " primary" : ""}" data-lb="${act}"`
  + Object.entries(data).map(([k, v]) => ` data-${k}="${esc(v)}"`).join("") + `${off ? " disabled" : ""}>${esc(label)}</button>`;
const lbName = (k, d) => k.toUpperCase() + (d && d.title ? " - " + d.title : "");
const lbKeys = () => Object.keys(LB.data.directions).sort();
const lbColours = k => {
  const c = (LB.data.directions[k] && LB.data.directions[k].record.palette) || [];
  return Array.isArray(c) ? c : [];
};
const lbHex = h => /^#[0-9a-f]{6}$/i.test(h || "") ? h : "#000000";
const lbDoneFour = k => LB_FOUR.every(s => ((LB.data.directions[k] || {pictures: {}}).pictures[s] || {}).status === "done");

/* ---- pictures ---- */
function lbPicture(where, subject, p, label) {
  if (!p) return `<figure class="lbPic"><div class="lbEmpty">Not asked for</div><figcaption>${esc(label)}</figcaption></figure>`;
  const at = {where, subject};
  let body;
  if (p.status === "done") {
    body = `<button type="button" class="lbShot" data-lb="big" data-where="${esc(where)}" data-subject="${esc(subject)}" aria-label="Enlarge: ${esc(label)}"><img data-pic="${p.id}" alt="${esc(label)}"></button>`;
  } else {
    const word = p.status === "failed" ? "Failed" : p.status === "drawing" ? (String(p.note).startsWith("Queued") ? "Queued" : "Drawing...") : "Waiting to be drawn";
    body = `<div class="lbEmpty${p.status === "failed" ? " bad" : ""}" role="status"><b>${word}</b>`
      + `<span>${esc(p.status === "failed" ? p.error : p.note)}</span><span class="lbRow">`
      + (p.status === "failed" ? lbBtn("Retry", "retry", {id: p.id}, true) : "")
      + (p.status !== "drawing" ? `<label class="b lbFile">Upload instead<input type="file" accept="image/png,image/jpeg,image/webp" data-instead="${p.id}" data-subject="${esc(subject)}"></label>` : "")
      + `</span></div>`;
  }
  const old = p.old_palette
    ? `<div class="lbOld">Drawn before the palette change. ${lbBtn("Draw again", "redraw", at)}</div>` : "";
  const flags = (p.flags || []).length ? `<div class="lbFlags">${p.flags.map(esc).join("<br>")}</div>` : "";
  return `<figure class="lbPic">${body}<figcaption>${esc(label)}</figcaption>${old}${flags}</figure>`;
}

function lbHydrate() {
  document.querySelectorAll("#lbRoot img[data-pic], #lbBig img[data-pic]").forEach(img => {
    const id = img.dataset.pic;
    let got = LB.images.get(id);
    if (!got) {
      got = lbGet("/api/plan/pictures/image?id=" + id).then(j => j.data);
      LB.images.set(id, got);
      got.catch(() => LB.images.delete(id));
    }
    got.then(src => { if (img.dataset.pic === id && img.getAttribute("src") !== src) img.src = src; }, () => {});
  });
}

/* ---- the parts of the page ---- */
function lbNoticesHtml(d) {
  const out = [];
  if (d.busy) out.push(`<div class="lbNote" role="status">The coach or the critic is working. The board updates by itself.</div>`);
  if (d.waiting) out.push(`<div class="lbNote">${d.waiting} picture request(s) from the coach are still to be sent.</div>`);
  if (d.camera_changes.length) out.push(`<div class="lbNote warn"><b>Camera or player size changed since your first answer</b><ul>`
    + d.camera_changes.map(c => `<li>${esc(c.what.replace(/_/g, " "))}: was ${esc(c.was)}, now ${esc(c.now === undefined || c.now === null ? "not set" : c.now)}${c.direction ? ` (direction ${esc(c.direction.toUpperCase())})` : ""}</li>`).join("")
    + `</ul></div>`);
  if (d.flags.length) out.push(`<details class="lbNote"><summary>AOS flagged ${d.flags.length} thing(s) for the coach</summary><ul>${d.flags.map(f => `<li>${esc(f)}</li>`).join("")}</ul></details>`);
  return out.join("");
}

function lbStepsHtml(d) {
  const at = LB_STEPS.findIndex(([k]) => k === d.step);
  return LB_STEPS.filter(([k]) => !(d.quick && (k === "refine" || k === "test"))).map(([k, label], i) =>
    k === d.step ? `<b aria-current="step">${label}</b>`
      : i < at && d.status === "open" ? lbBtn("Back to " + label.toLowerCase(), "back", {step: k})
        : `<span class="muted">${label}</span>`).join("");
}

function lbNotesHtml(k, own) {
  const c = own.critique;
  if (LB.data.quick) return "";
  if (!c) return `<div class="lbCritic"><h4>Critic</h4><div class="muted">Not read yet.</div></div>`;
  if (!c.ok) return `<div class="lbCritic"><h4>Critic</h4><div class="warn">No readable notes: ${esc(c.error || "the reply had no block")}</div>${lbBtn("Ask again", "critique", {direction: k})}</div>`;
  const b = c.biggest;
  return `<div class="lbCritic"><h4>Critic</h4><p>${esc(c.summary)}</p><dl>`
    + Object.entries(c.checks || {}).map(([n, v]) => `<dt>${esc(LB_CHECKS[n] || n)}</dt><dd>${esc(v)}</dd>`).join("")
    + (b ? `<dt>Biggest problem</dt><dd>${esc(b.problem)}</dd>` : "") + `</dl></div>`;
}

function lbColumnHtml(k, own) {
  const d = LB.data, open = d.status === "open", rec = own.record, chosen = d.chosen === k;
  const chips = k === "d" || lbKeys().filter(x => x !== "d").length < 2 ? "" :
    `<div class="lbChips" role="group" aria-label="Take from ${esc(k.toUpperCase())}"><span class="muted">Take from ${esc(k.toUpperCase())}:</span>`
    + LB_PARTS.map(([p, l]) => `<button type="button" class="lbChip${LB.take[p] === k ? " on" : ""}" data-lb="take" data-part="${p}" data-direction="${k}" aria-pressed="${LB.take[p] === k}"${open ? "" : " disabled"}>${l}</button>`).join("")
    + `</div>`;
  const from = own.from ? `<div class="muted">Combined: ${Object.entries(own.from).map(([p, x]) => `${esc(p)} from ${esc(x.toUpperCase())}`).join(", ")}</div>` : "";
  const head = `<div class="lbTitle"><h3>${esc(lbName(k, own))}${chosen ? ` <span class="lbMark">Chosen</span>` : ""}</h3>`
    + from + `<p>${esc(rec.style_words || "")}</p>`
    + `<div class="lbSwatches">${lbColours(k).map(c => `<span style="background:${lbHex(c.hex)}" title="${esc(`${c.name || ""} ${c.hex}: ${c.job || ""}`)}"></span>`).join("")}</div>`
    + (own.contrast.length ? `<div class="warn">${own.contrast.length} colour pair(s) too close in brightness.</div>` : "")
    + `<div class="lbRow">${lbBtn(chosen ? "Chosen" : "Choose this", "choose", {direction: k}, !chosen, chosen || !open)}</div>${chips}</div>`;
  const pics = d.quick ? "" : LB_FOUR.map(s => lbPicture(k, s, own.pictures[s], LB_SUBJECT[s])).join("");
  return `<article class="lbCol${chosen ? " chosen" : ""}" data-col="${k}">${head}${pics}${lbNotesHtml(k, own)}</article>`;
}

function lbGridHtml(d) {
  const keys = lbKeys();
  if (!keys.length) return `<section><h2>Directions</h2><div class="muted">No directions yet. Answer the coach's questions on the Look stage; three directions appear here.</div></section>`;
  const rows = d.quick ? 2 : 6;
  return `<section><h2>Directions</h2>`
    + `<div class="lbSwipe"${keys.length < 2 ? " hidden" : ""}>${lbBtn("Previous", "slide", {by: -1})}<span id="lbAt" role="status"></span>${lbBtn("Next", "slide", {by: 1})}</div>`
    + `<div class="lbGrid" id="lbGrid" style="--cols:${keys.length};--rows:${rows}">`
    + keys.map(k => lbColumnHtml(k, d.directions[k])).join("") + `</div></section>`;
}

function lbCombineHtml(d) {
  const picked = Object.entries(LB.take);
  if (!picked.length) return "";
  return `<div class="lbCombine"><span>Combine: ${picked.map(([p, k]) => `${esc(LB_PARTS.find(x => x[0] === p)[1].toLowerCase())} from ${esc(k.toUpperCase())}`).join(", ")}</span>`
    + `<span class="lbRow">${lbBtn("Make direction D", "combine", {}, true, d.busy || d.status !== "open")}${lbBtn("Clear", "untake")}</span></div>`;
}

function lbRefsHtml(d) {
  const open = d.status === "open";
  return `<section><h2>Reference pictures</h2><div class="lbRefs">`
    + d.refs.map(r => `<figure class="lbRef"><img data-pic="${r.id}" alt="Reference picture ${r.id}">`
      + `<label>Take<input data-note="take" data-ref="${r.id}" value="${esc(r.take)}" placeholder="what to copy from it"></label>`
      + `<label>Ignore<input data-note="ignore" data-ref="${r.id}" value="${esc(r.ignore)}" placeholder="what not to copy"></label>`
      + `<span class="lbRow">${lbBtn("Save notes", "note", {id: r.id}, false, !open)}${lbBtn("Remove", "unref", {id: r.id}, false, !open)}</span>`
      + lbReadHtml(r, open, Object.keys(d.directions).length > 0) + `</figure>`).join("")
    + `</div>` + (open ? `<label class="b lbFile">Add pictures<input type="file" id="lbAdd" multiple accept="image/png,image/jpeg,image/webp"></label>` : "")
    + lbSaidHtml("refs") + (d.named.length ? `<ul>${d.named.map(n => `<li><b>${esc(n.name)}</b>: take ${esc(n.take || "not said")}; ignore ${esc(n.ignore || "not said")}</li>`).join("")}</ul>` : "")
    + `</section>`;
}

// What VGAC read from one reference picture: its colours and a paragraph on its style.
function lbReadHtml(r, open, canCopy) {
  const swatches = (r.swatches || []).map(s => `<button type="button" class="lbSwatch" data-lb="swatch" data-ref="${r.id}" data-hex="${esc(s.hex)}" title="Copy ${esc(s.hex)} to the colours" aria-label="Copy ${esc(s.hex)} to the colours"${open && canCopy ? "" : " disabled"}><span class="lbDot" style="background:${lbHex(s.hex)}"></span>${esc(s.hex)}</button>`).join("");
  const text = LB.styles[r.id] !== undefined ? LB.styles[r.id] : r.style || "";
  return `<div class="lbRead">`
    + (swatches ? `<div class="lbSwatches">${swatches}</div><div class="muted">${canCopy ? "Tap a colour to copy it to the colours above." : "Copy once there are directions."}</div>` : "")
    + `<label>Style words<textarea class="lbGrow" rows="3" data-style="${r.id}" placeholder="VGAC writes these">${esc(text)}</textarea></label>`
    + `<span class="lbRow">${lbBtn("Save words", "savestyle", {id: r.id}, false, !open)}</span>`
    + `<div class="lbNote" role="status">${esc(r.note || (r.swatches ? "" : "Waiting for VGAC to read this picture."))}</div></div>`;
}

function lbRefineHtml(d) {
  const k = d.chosen, own = d.directions[k];
  if (!own || d.quick) return "";
  const open = d.status === "open", p = d.proposal;
  let h = `<section><h2>Refine ${esc(lbName(k, own))}</h2>`;
  if (p) h += `<div class="lbProposal"><h3>One change to the ${esc((LB_SUBJECT[p.subject] || p.subject).toLowerCase())}</h3>`
    + `<p><b>Problem:</b> ${esc(p.problem)}</p><label>Change<textarea id="lbChange" class="lbGrow" rows="1">${esc(p.change)}</textarea></label>`
    + `<label>Edit instruction<textarea id="lbPrompt" class="lbGrow" rows="4">${esc(p.prompt)}</textarea></label>`
    + ((p.flags || []).length ? `<div class="warn">${p.flags.map(esc).join("<br>")}</div>` : "")
    + `<div class="lbRow">${lbBtn("Accept and draw", "accept", {}, true, !open)}${lbBtn("Save my wording", "reword", {}, false, !open)}${lbBtn("Reject", "reject", {}, false, !open)}</div></div>`;
  else h += `<div class="muted">No change is proposed now.</div><div class="lbRow">${lbBtn("Ask the critic again", "critique", {direction: k}, false, !open)}</div>`;
  h += LB_FOUR.map(s => {
    const pic = own.pictures[s];
    if (!pic) return "";
    return `<div class="lbStrip"><h4>${LB_SUBJECT[s]}</h4><ol>` + pic.versions.map((v, i) =>
      `<li class="${v.id === pic.id ? "now" : ""}"><button type="button" class="lbShot" data-lb="version" data-id="${v.id}" data-label="${esc(`${LB_SUBJECT[s]}, version ${i + 1}`)}" aria-label="Enlarge version ${i + 1}"><img data-pic="${v.id}" alt="Version ${i + 1}"></button>`
      + `<span>${i + 1}. ${esc(v.change || (i ? "Drawn again" : "First drawing"))}</span>`
      + (v.id === pic.id ? `<b>In use</b>` : lbBtn("Restore", "restore", {direction: k, subject: s, id: v.id}, false, !open))
      + `</li>`).join("") + `</ol></div>`;
  }).join("");
  if (d.rejected.length) h += `<div class="muted">Rejected: ${d.rejected.map(esc).join("; ")}</div>`;
  if (d.step === "refine") h += `<div class="lbRow">${lbBtn("Run the style test", "test", {}, true, !open || d.busy || !lbDoneFour(k))}</div>`;
  return h + `</section>`;
}

function lbPaletteHtml(d) {
  const keys = lbKeys();
  if (!keys.length) return "";
  const k = keys.includes(LB.edit) ? LB.edit : d.chosen || keys[0], open = d.status === "open";
  LB.edit = k;
  const colours = LB.draft[k] || lbColours(k), own = d.directions[k];
  const warned = LB.checked[k] || {problems: [], warnings: own.contrast};
  const old = [...Object.values(own.pictures), ...(k === d.chosen ? Object.values(d.test) : [])].some(p => p.old_palette);
  return `<section><h2>Colours</h2><div class="lbRow">${keys.map(x => lbBtn(x.toUpperCase(), "editing", {direction: x}, x === k)).join("")}</div>`
    + `<div class="lbPal">` + colours.map((c, i) => `<div class="lbColour">`
      + `<input type="color" data-pal="hex" data-i="${i}" value="${lbHex(c.hex).toLowerCase()}" aria-label="Colour ${i + 1}">`
      + `<input data-pal="hex" data-i="${i}" value="${esc(c.hex)}" aria-label="Hex of colour ${i + 1}" class="lbHexBox">`
      + `<input data-pal="name" data-i="${i}" value="${esc(c.name)}" aria-label="Plain name of colour ${i + 1}" placeholder="plain name">`
      + `<input data-pal="job" data-i="${i}" value="${esc(c.job)}" aria-label="Job of colour ${i + 1}" placeholder="job">`
      + lbBtn("Remove", "uncolour", {i}) + `<div class="lbNear warn" data-near="${i}">${esc(lbNear(c.hex, warned.warnings))}</div></div>`).join("") + `</div>`
    + `<div id="lbWarn">${lbWarnHtml(warned)}</div>${lbSaidHtml("palette")}`
    + `<div class="lbRow">${lbBtn("Add a colour", "colour")}${lbBtn("Save colours", "savepal", {}, true, !open || !LB.draft[k])}${lbBtn("Discard", "droppal", {}, false, !LB.draft[k])}`
    + (old ? lbBtn("Draw the old pictures again", "redrawall", {direction: k}, false, !open) : "") + `</div>`
    + `<div class="muted">Saving draws nothing. Pictures made before the change are marked until you draw them again.</div></section>`;
}
// What the warnings say of one colour, to stand beside it.
function lbNear(hex, warnings) {
  const mine = `(${String(hex).toLowerCase()})`;
  return warnings.filter(w => w.toLowerCase().includes(mine)).map(w => {
    const m = /^(.+?) \((#[0-9a-f]{6})\) and (.+?) \((#[0-9a-f]{6})\) are too close in brightness: ([\d.]+:1)/i.exec(w);
    if (!m) return w;
    const other = `(${m[2].toLowerCase()})` === mine ? [m[3], m[4]] : [m[1], m[2]];
    return `Too close in brightness to ${other[0]} (${other[1]}): ${m[5]}`;
  }).join(". ");
}
const lbSaidHtml = where => LB.said[where] ? `<div class="lbNote" role="status">${esc(LB.said[where])}</div>` : "";
const lbWarnHtml = w => w.problems.map(x => `<div class="warn">${esc(x)}</div>`).join("")
  + w.warnings.map(x => `<div class="warn">Warning: ${esc(x)}</div>`).join("");

function lbTestHtml(d) {
  if (d.quick || d.step !== "test") return "";
  return `<section><h2>Style test</h2><div class="muted">Do these look like one game? If not, go back to Refine.</div><div class="lbSheet">`
    + LB_SEVEN.map(s => lbPicture("test", s, d.test[s], LB_SUBJECT[s])).join("") + `</div></section>`;
}

function lbMissing(d) {
  if (!d.chosen) return ["Choose a direction."];
  if (d.quick) return [];
  const own = d.directions[d.chosen], out = [];
  LB_FOUR.forEach(s => { if ((own.pictures[s] || {}).status !== "done") out.push(`${LB_SUBJECT[s]} of the direction is not drawn.`); });
  if (d.step !== "test") out.push("The style test has not been run.");
  else LB_SEVEN.forEach(s => { if ((d.test[s] || {}).status !== "done") out.push(`${LB_SUBJECT[s]} of the style test is not drawn.`); });
  if (d.waiting) out.push("Some picture requests are not sent yet.");
  return out;
}

function lbLockHtml(d) {
  const own = d.directions[d.chosen];
  if (!own) return "";
  const rec = {...d.record, ...own.record}, camera = rec.camera || {};
  const avoid = [...new Set([...(d.record.avoid || []), ...(own.record.avoid || [])])];
  const row = (k, v) => v ? `<dt>${k}</dt><dd>${esc(v)}</dd>` : "";
  const missing = lbMissing(d), locked = d.status === "approved";
  const r = LB.result;
  return `<section class="lbLock"><h2>Lock summary</h2>`
    + (!locked && missing.length ? `<div class="lbNote">Before it can lock:<ul>${missing.map(m => `<li>${esc(m)}</li>`).join("")}</ul></div>` : "")
    + `<dl>`
    + row("Direction", lbName(d.chosen, own)) + row("Feel", (rec.feel || []).join(", ")) + row("Never", avoid.join(", "))
    + row("Style", rec.style_words) + row("Camera", [camera.kind, camera.distance_m && `${camera.distance_m} m`, camera.pitch_deg !== undefined && `${camera.pitch_deg} degrees`, camera.player_screen_share && `player ${Math.round(camera.player_screen_share * 100)} percent of height`].filter(Boolean).join(", "))
    + row("Sizes", Object.entries(rec.scale || {}).map(([k, v]) => `${k} ${v}`).join(", "))
    + row("Shapes", Object.entries(rec.shapes || {}).map(([k, v]) => `${k}: ${v}`).join("; "))
    + row("Light", Object.entries(rec.lighting || {}).map(([k, v]) => `${k}: ${v}`).join("; "))
    + row("Made by", (rec.makers || []).join(", ")) + row("References", d.refs.length ? `${d.refs.length} of yours` : "")
    + `</dl><ul class="lbList">${lbColours(d.chosen).map(c => `<li class="lbColourRow"><span class="lbDot" style="background:${lbHex(c.hex)}"></span><span>${esc(c.name)}</span><span class="lbHex">${esc(c.hex)}</span><span>${esc(c.job)}</span></li>`).join("")}</ul>`
    + `<p>Locking writes docs/look/style.json and the art bible, and commits them.</p>`
    + (locked ? `<div class="lbNote" role="status">The look is locked.</div>` : (LB.lockError ? `<div class="warn">${esc(LB.lockError)}</div>` : "")
      + (r && !r.ok ? (r.problems || []).concat(r.warnings || []).map(c => `<div class="warn">${esc(typeof c === "string" ? c : [c.doc, c.where, c.text].filter(Boolean).join(" "))}</div>`).join("") : "")
      + (r && r.conflict ? `<div class="warn">You edited a file that the lock writes. Which do you keep?</div><div class="lbRow">${lbBtn("Keep the draft", "lock", {keep: "draft"})}${lbBtn("Keep my edit", "lock", {keep: "mine"})}</div>` : "")
      + `<div class="lbRow">${lbBtn("Lock the look", "lock", {}, true, missing.length > 0 || d.busy)}</div>`)
    + `</section>`;
}

/* ---- drawing ---- */
// A part that holds the field being typed in is left alone; the next draw takes it.
function lbSet(id, html) {
  const el = $("#" + id), now = document.activeElement;
  if (el.contains(now) && /^(INPUT|TEXTAREA)$/.test(now.tagName) && now.type !== "file") return;
  setHTML(el, html);
}

// A field as tall as its text, so a whole proposal reads before it is accepted.
function lbGrow() {
  document.querySelectorAll("#lbRoot textarea.lbGrow").forEach(t => {
    t.style.height = "auto";
    t.style.height = t.scrollHeight + t.offsetHeight - t.clientHeight + "px";
  });
}

function lbDraw() {
  const d = LB.data;
  if (!LB.open) return;
  if (!d) {
    ["lbSteps", "lbTop", "lbRefine", "lbPalette", "lbTest", "lbLockBox", "lbRefsBox", "lbCombineBox"].forEach(id => setHTML("#" + id, ""));
    setHTML("#lbGridBox", `<section><div class="muted">${esc(LB.error || "Loading the board...")}</div></section>`);
    return;
  }
  for (const [p, k] of Object.entries(LB.take)) if (!d.directions[k]) delete LB.take[p];
  const grid = $("#lbGrid"), left = grid ? grid.scrollLeft : 0;
  lbSet("lbSteps", lbStepsHtml(d));
  lbSet("lbTop", lbNoticesHtml(d));
  lbSet("lbGridBox", lbGridHtml(d));
  const now = $("#lbGrid");
  if (now && now !== grid) { now.scrollLeft = left; now.onscroll = lbAt; }      // drawn anew: stay where it was
  if (now) lbAt();
  lbSet("lbCombineBox", lbCombineHtml(d));
  lbSet("lbRefine", lbRefineHtml(d));
  lbSet("lbPalette", lbPaletteHtml(d));
  lbSet("lbTest", lbTestHtml(d));
  lbSet("lbLockBox", lbLockHtml(d));
  lbSet("lbRefsBox", lbRefsHtml(d));
  lbGrow();
  lbHydrate();
}

// On a phone one direction fills the width; this says which.
function lbAt() {
  const grid = $("#lbGrid"), out = $("#lbAt");
  if (!grid || !out) return;
  const keys = lbKeys(), width = grid.clientWidth;
  if (width !== LB.width) lbSnap();
  else if (grid.scrollWidth > width) LB.at = Math.round(grid.scrollLeft / Math.max(1, width));
  const i = Math.max(0, Math.min(keys.length - 1, LB.at));
  const text = `${lbName(keys[i], LB.data.directions[keys[i]])}, ${i + 1} of ${keys.length}`;
  if (out.textContent !== text) out.textContent = text;
  grid.dataset.at = i;
  // The Colours tab follows the direction on screen, on a phone only, and never over unsaved colour edits or
  // while the palette holds focus; there the owner's own direction choice stands.
  const palFocus = !!(document.activeElement && $("#lbPalette") && $("#lbPalette").contains(document.activeElement));
  const unsaved = Object.keys(LB.draft).length > 0;
  if (window.matchMedia("(max-width: 760px)").matches && !unsaved && !palFocus && LB.edit !== keys[i]) {
    LB.edit = keys[i];
    lbSet("lbPalette", lbPaletteHtml(LB.data));
  }
}

// After a resize (a turned phone, a resized window) the direction that was in view comes back whole. The browser
// may have moved the scroller by then, so the place is taken from LB.at, not from the scroller.
function lbSnap() {
  const grid = $("#lbGrid");
  if (!grid) return;
  LB.width = grid.clientWidth;
  grid.scrollLeft = LB.at * LB.width;
}

/* ---- the large picture ---- */
// What Previous and Next go through: the same subject across the directions, then the next subject.
function lbSetOf(where) {
  const d = LB.data;
  if (where === "test") return LB_SEVEN.filter(s => (d.test[s] || {}).status === "done")
    .map(s => ({id: d.test[s].id, label: `Style test: ${LB_SUBJECT[s]}`}));
  return LB_FOUR.flatMap(s => lbKeys().map(k => ({k, s, p: d.directions[k].pictures[s]})))
    .filter(x => x.p && x.p.status === "done").map(x => ({id: x.p.id, label: `${lbName(x.k, d.directions[x.k])}: ${LB_SUBJECT[x.s]}`, k: x.k, s: x.s}));
}

function lbBigDraw() {
  const box = $("#lbBig"), big = LB.big;
  box.hidden = !big;
  if (!big) { box._html = null; box.innerHTML = ""; return; }
  const item = big.list[big.i];
  setHTML(box, `<div class="lbBigBar"><span role="status">${esc(item.label)} (${big.i + 1} of ${big.list.length})</span>${lbBtn("Close", "shut")}</div>`
    + `<div class="lbBigPic"><img data-pic="${item.id}" alt="${esc(item.label)}"></div>`
    + (big.list.length > 1 ? `<div class="lbBigBar">${lbBtn("Previous", "step", {by: -1})}${lbBtn("Next", "step", {by: 1})}</div>` : ""));
  lbHydrate();
}
function lbStep(by) {
  if (!LB.big) return;
  LB.big.i = (LB.big.i + by + LB.big.list.length) % LB.big.list.length;
  lbBigDraw();
}

/* ---- talking to AOS ---- */
async function lbGet(url) {
  const r = await fetch(q(url)), j = await r.json();
  if (!r.ok) throw new Error(j.error || ("Error " + r.status));
  return j;
}

async function lbLoad() {
  if (!LB.open) return;
  if (LB.repo !== repo) return lbClose();
  if (LB.loading) { LB.again = true; return; }
  LB.loading = true;
  const mine = repo;
  try {
    const d = await lbGet("/api/plan/look");
    if (mine === repo) { LB.data = d; LB.error = ""; }
  } catch (e) {
    LB.data = null;
    LB.error = /no Look board/.test(e.message)
      ? "This project has no Look board yet. A board belongs to the Look stage of a game's plan made with New project. Setting the look of an existing game comes later."
      : e.message;
  } finally { LB.loading = false; }
  lbDraw();
  if (LB.again) { LB.again = false; return lbLoad(); }
}

async function lbPost(url, body) {
  try { return await post(url, body); }
  catch (e) { return {failed: e.message}; }              // post has already said why
  finally { setTimeout(lbLoad, 0); }
}
const lbAct = body => lbPost("/api/plan/look", body);

const lbFile = file => new Promise((done, fail) => {
  const r = new FileReader();
  r.onload = () => done(r.result);
  r.onerror = () => fail(new Error("the file cannot be read"));
  r.readAsDataURL(file);
});

let lbChecking = null;
function lbCheck(k) {
  clearTimeout(lbChecking);
  lbChecking = setTimeout(async () => {
    const j = await lbPost("/api/plan/look", {action: "palette", direction: k, palette: LB.draft[k]});
    if (j.failed || !LB.draft[k]) return;
    LB.checked[k] = j;
    const box = $("#lbWarn");
    if (box && LB.edit === k) {
      box.innerHTML = lbWarnHtml(j);
      document.querySelectorAll("#lbRoot [data-near]").forEach(el => {
        el.textContent = lbNear((LB.draft[k][Number(el.dataset.near)] || {}).hex, j.warnings);
      });
    }
  }, 400);
}
function lbDraft() {
  const k = LB.edit;
  if (!LB.draft[k]) LB.draft[k] = lbColours(k).map(c => ({hex: c.hex || "", name: c.name || "", job: c.job || ""}));
  return LB.draft[k];
}

async function lbClick(e) {
  const b = e.target.closest("[data-lb]");
  if (!b || b.disabled) return;
  const a = b.dataset.lb, v = b.dataset, d = LB.data;
  if (a === "close") return lbClose();
  if (a === "shut") { LB.big = null; return lbBigDraw(); }
  if (a === "step") return lbStep(Number(v.by));
  if (a === "slide") { const g = $("#lbGrid"); return g.scrollTo({left: (Number(g.dataset.at || 0) + Number(v.by)) * g.clientWidth, behavior: "smooth"}); }
  if (a === "big") {
    const list = lbSetOf(v.where === "test" ? "test" : "directions");
    const i = list.findIndex(x => v.where === "test" ? x.id === d.test[v.subject].id : x.k === v.where && x.s === v.subject);
    LB.big = {list, i: Math.max(0, i)};
    return lbBigDraw();
  }
  if (a === "version") {
    const strip = [...b.closest("ol").querySelectorAll('[data-lb="version"]')];
    LB.big = {list: strip.map(x => ({id: x.dataset.id, label: x.dataset.label})), i: strip.indexOf(b)};
    return lbBigDraw();
  }
  if (a === "take") {
    if (LB.take[v.part] === v.direction) delete LB.take[v.part]; else LB.take[v.part] = v.direction;
    return lbDraw();
  }
  if (a === "untake") { LB.take = {}; return lbDraw(); }
  if (a === "editing") { LB.edit = v.direction; return lbDraw(); }
  if (a === "colour") { lbDraft().push({hex: "#888888", name: "", job: ""}); lbDraw(); return lbCheck(LB.edit); }
  if (a === "uncolour") { lbDraft().splice(Number(v.i), 1); lbDraw(); return lbCheck(LB.edit); }
  if (a === "swatch") {
    const have = (LB.draft[LB.edit] || lbColours(LB.edit)).find(c => String(c.hex).toLowerCase() === v.hex.toLowerCase());
    if (have) {
      const called = have.name || have.job;
      LB.said = {palette: `${v.hex} is already in the colours${called ? ` (${called})` : ""}`};
      return lbDraw();
    }
    const from = (d.refs || []).find(r => String(r.id) === v.ref);
    lbDraft().push({hex: v.hex, name: `from ${(from && from.name) || `reference ${v.ref}`}`.slice(0, 80), job: ""});
    LB.said = {palette: `${v.hex} is in the colours, not saved yet.`};
    lbDraw();
    return lbCheck(LB.edit);
  }
  if (a === "droppal") { delete LB.draft[LB.edit]; delete LB.checked[LB.edit]; return lbDraw(); }
  if (a === "savepal") {
    const k = LB.edit, j = await lbAct({action: "palette", direction: k, palette: LB.draft[k], save: true});
    if (!j.failed) { delete LB.draft[k]; delete LB.checked[k]; LB.said = {palette: "Colours saved. Older pictures are marked."}; }
    return;
  }
  b.disabled = true;                               // no second press while it is on its way
  if (a === "choose") await lbAct({action: "choose", direction: v.direction});
  else if (a === "combine") { const j = await lbAct({action: "combine", take: LB.take}); if (!j.failed) LB.take = {}; }
  else if (a === "critique") await lbAct({action: "critique", direction: v.direction});
  else if (a === "accept" || a === "reword") await lbAct({action: a, prompt: $("#lbPrompt").value, change: $("#lbChange").value});
  else if (a === "reject" || a === "test") await lbAct({action: a});
  else if (a === "back") await lbAct({action: "back", step: v.step});
  else if (a === "restore") await lbAct({action: "restore", direction: v.direction, subject: v.subject, picture: Number(v.id)});
  else if (a === "redraw") await lbAct({action: "redraw", direction: v.where, subject: v.subject});
  else if (a === "redrawall") {
    const k = v.direction, sets = [[k, d.directions[k].pictures], ...(k === d.chosen ? [["test", d.test]] : [])];
    for (const [where, slots] of sets)
      for (const [subject, p] of Object.entries(slots)) if (p.old_palette) await lbAct({action: "redraw", direction: where, subject});
  } else if (a === "retry") await lbPost("/api/plan/pictures/retry", {id: Number(v.id)});
  else if (a === "savestyle") {
    const box = document.querySelector(`#lbRoot [data-style="${v.id}"]`);
    const j = await lbAct({action: "style", picture: Number(v.id), style: box.value});
    if (!j.failed) { delete LB.styles[v.id]; LB.said = {refs: "Words saved."}; }
  } else if (a === "note" || a === "unref") {
    const field = n => (document.querySelector(`#lbRoot [data-note="${n}"][data-ref="${v.id}"]`) || {}).value || "";
    const j = await lbAct({action: "reference", picture: Number(v.id), take: field("take"), ignore: field("ignore"), remove: a === "unref"});
    if (!j.failed) LB.said = {refs: a === "unref" ? "Removed." : "Notes saved."};
  } else if (a === "lock") {
    const j = await lbAct(v.keep ? {action: "lock", keep: v.keep} : {action: "lock"});
    LB.lockError = j.failed || "";
    LB.result = j.failed ? null : j;
    lbDraw();
  }
  b.disabled = false;
}

async function lbChosen(e) {
  const input = e.target;
  if (input.type !== "file" || !input.files.length) return;
  const files = [...input.files];
  if (input.id === "lbAdd") {
    for (const f of files) await lbAct({action: "reference", data: await lbFile(f), name: f.name});
  } else if (input.dataset.instead) {
    await lbPost("/api/plan/pictures/upload", {stage: "look", subject: input.dataset.subject, id: Number(input.dataset.instead), data: await lbFile(files[0])});
  }
  input.value = "";
}

function lbTyped(e) {
  const t = e.target;
  if (t.dataset.style) LB.styles[t.dataset.style] = t.value;   // kept while the board is drawn anew
  if (t.classList.contains("lbGrow")) return lbGrow();
  if (!t.dataset.pal) return;
  const row = lbDraft()[Number(t.dataset.i)];
  if (!row) return;
  row[t.dataset.pal] = t.value;
  LB.said = {};
  if (t.dataset.pal === "hex") t.closest(".lbColour").querySelectorAll('[data-pal="hex"]').forEach(x => {
    if (x !== t && /^#[0-9a-f]{6}$/i.test(t.value)) x.value = t.type === "color" ? t.value : t.value.toLowerCase();
  });
  t.closest("section").querySelectorAll('[data-lb="savepal"], [data-lb="droppal"]').forEach(x => x.disabled = false);
  lbCheck(LB.edit);
}

/* ---- opening and closing ---- */
function lbOpen() {
  Object.assign(LB, {open: true, repo, data: null, error: "", take: {}, draft: {}, styles: {}, checked: {}, edit: "",
                     result: null, lockError: "", big: null, at: 0, width: 0, said: {}, scrollY: window.scrollY});
  LB.images.clear();
  let root = $("#lbRoot");
  if (!root) {
    root = document.createElement("div");
    root.id = "lbRoot";
    root.setAttribute("role", "region");
    root.setAttribute("aria-label", "Look board");
    root.innerHTML = `<div class="lbHead"><h1>Look board</h1><div id="lbSteps" class="lbRow"></div>${lbBtn("Close", "close")}</div>`
      + ["lbTop", "lbGridBox", "lbCombineBox", "lbRefine", "lbPalette", "lbTest", "lbLockBox", "lbRefsBox"].map(id => `<div id="${id}"></div>`).join("");
    const big = document.createElement("div");
    big.id = "lbBig";
    big.hidden = true;
    big.setAttribute("role", "dialog");
    big.setAttribute("aria-modal", "true");
    big.setAttribute("aria-label", "Picture");
    document.body.append(root, big);
    window.addEventListener("resize", () => { if (LB.open && LB.data) { lbSnap(); lbAt(); lbGrow(); } });
    for (const el of [root, big]) el.addEventListener("click", lbClick);
    root.addEventListener("change", lbChosen);
    root.addEventListener("input", lbTyped);
    let from = null;                               // a swipe on the large picture goes to the next one
    big.addEventListener("touchstart", e => { from = e.touches[0].clientX; }, {passive: true});
    big.addEventListener("touchend", e => {
      const by = from === null ? 0 : e.changedTouches[0].clientX - from;
      if (Math.abs(by) > 50) lbStep(by < 0 ? 1 : -1);
      from = null;
    });
    document.addEventListener("keydown", e => {
      if (!LB.big) return;
      if (e.key === "Escape") { LB.big = null; lbBigDraw(); }
      if (e.key === "ArrowLeft") lbStep(-1);
      if (e.key === "ArrowRight") lbStep(1);
    });
  }
  document.body.classList.add("lbOpen");
  window.scrollTo(0, 0);
  lbDraw();
  lbLoad();
  clearInterval(LB.timer);
  LB.timer = setInterval(() => { if (!document.hidden) lbLoad(); }, 3000);
}

function lbClose() {
  LB.open = false;
  LB.big = null;
  clearInterval(LB.timer);
  lbBigDraw();
  document.body.classList.remove("lbOpen");
  window.scrollTo(0, LB.scrollY);
}

document.addEventListener("click", e => {
  if (e.target.closest && e.target.closest("[data-lbopen]")) lbOpen();
});
