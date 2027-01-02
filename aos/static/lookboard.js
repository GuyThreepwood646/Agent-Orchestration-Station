/* The Look board, one step at a time: reference pictures, art style, directions (choose or combine), refine (one
   change at a time, the colours), the style test, the open questions and the lock. Each step says what it is for and
   what to do now, has one main action and a way back, and the "Tell the coach" box sits above every step.
   Opened from the Look stage and from Settings, Project.
   Loaded after the page's own script and uses its $, esc, q, post, toast, setHTML and repo.
   It asks for nothing until it is opened. */

const LB = {open: false, repo: "", data: null, error: "", timer: null, images: new Map(), take: {}, draft: {}, styles: {},
            checked: {}, edit: "", result: null, lockError: "", big: null, at: 0, width: 0, said: {}, scrollY: 0, loading: false, again: false,
            picks: null, picksKey: "", sending: "", told: "", asks: {}, more: {}, combining: false, notes: {}, prop: {}};
const LB_PARTS = [["palette", "Palette"], ["shapes", "Shapes"], ["lighting", "Light"], ["detail", "Detail"]];
const LB_FOUR = ["hero", "prop", "building", "game_view"];
const LB_SEVEN = [...LB_FOUR, "creature", "wide_scene", "menu"];
const LB_SUBJECT = {hero: "Hero", prop: "Key prop", building: "Building or setting", game_view: "Game camera view",
                    creature: "Creature or enemy", wide_scene: "Wide scene", menu: "Menu with words"};
const LB_CHECKS = {style_match: "Style match", fits_brief: "Fits the brief", reads_in_play: "Reads in play",
                   belongs_together: "Belongs together", can_be_built: "Can be built", own_thing: "Its own thing"};
// The guided steps; "steps" are the board's own steps that each one covers.
const LB_GUIDE = [
  {id: "refs", label: "References", steps: ["refs"],
   purpose: "Pictures you like steer everything after them: the styles the coach suggests, the colours and every picture it asks for."},
  {id: "styles", label: "Art style", steps: ["styles"],
   purpose: "The art style sets how every picture and model of the game is made. Nothing is drawn until you pick one."},
  {id: "directions", label: "Directions", steps: ["words", "choose"],
   purpose: "Three takes on your styles, drawn on the same four subjects so that only the look changes."},
  {id: "refine", label: "Refine", steps: ["refine"],
   purpose: "Improve the direction you chose, one change at a time. Every earlier version is kept."},
  {id: "test", label: "Style test", steps: ["test"],
   purpose: "Seven more subjects in the chosen look, to see whether it holds together as one game."},
  {id: "questions", label: "Open questions", steps: ["questions"],
   purpose: "The facts the look needs before it locks: the camera, the player's size and the interface font."},
  {id: "lock", label: "Lock", steps: ["lock"],
   purpose: "Locking saves the look as the game's art rules. Every picture and model made after this follows them."}];
const LB_BOXES = {refs: ["lbRefsBox"], styles: ["lbStylesBox"], directions: ["lbCoachBox", "lbGridBox", "lbCombineBox"],
                  refine: ["lbRefine", "lbPalette"], test: ["lbTest"], questions: ["lbAsksBox"], lock: ["lbLockBox"]};
const LB_ORDER = ["refs", "styles", "words", "choose", "refine", "test", "questions", "lock"];

const lbBtn = (label, act, data = {}, primary, off) =>
  `<button type="button" class="b${primary ? " primary" : ""}" data-lb="${act}"`
  + Object.entries(data).map(([k, v]) => ` data-${k}="${esc(v)}"`).join("") + `${off ? " disabled" : ""}>${esc(label)}</button>`;
// Model and AOS text may name subjects by their keys ("game_view"); people read the plain names.
const lbPlain = t => String(t ?? "").replace(/\b(game_view|wide_scene|hero|prop|building|creature|menu)\b(?=[ :,.)]|$)/g,
  (m, k) => k.includes("_") ? LB_SUBJECT[k].toLowerCase() : m);
// The finer points of a step sit folded below its main choice; each fold stays as the owner left it.
const lbMore = (key, summary, body) => body ? `<details class="lbMoreBox" data-more="${key}"${LB.more[key] ? " open" : ""}>`
  + `<summary>${summary}</summary><div class="lbMoreBody">${body}</div></details>` : "";
const LB_MAKERS = {vgac: "AI-made 3D models", blender: "Blender scripts"};
const lbName = (k, d) => k.toUpperCase() + (d && d.title ? " - " + d.title : "");
const lbKeys = () => Object.keys(LB.data.directions).sort();
const lbColours = k => {
  const c = (LB.data.directions[k] && LB.data.directions[k].record.palette) || [];
  return Array.isArray(c) ? c : [];
};
const lbHex = h => /^#[0-9a-f]{6}$/i.test(h || "") ? h : "#000000";
const lbDoneFour = k => LB_FOUR.every(s => ((LB.data.directions[k] || {pictures: {}}).pictures[s] || {}).status === "done");

// Directions drawn before the references or styles changed, or before the styles now selected.
function lbStale(d) {
  if (!Object.keys(d.directions).length || d.status === "approved") return false;
  const saved = (d.styles || {}).picked || [];
  return !!d.stale || (!!LB.picks && LB.picks.slice().sort().join() !== saved.slice().sort().join());
}
const lbRedraw = d => {
  const none = !(LB.picks || []).length;
  return none ? lbBtn("Pick a style to redraw", "back", {step: "styles"}, true, lbHere(d) === "styles")
    : lbBtn("Redraw with these changes", "pick", {}, true, !lbCanAct(d) || d.busy || !!LB.sending);
};

/* ---- the working state ---- */
const LB_SENDING = {pick: "Sending your styles to the coach", forme: "Asking the coach to pick styles",
  say: "Sending your words to the coach", answer: "Sending your answer to the coach", combine: "Asking the coach to combine them",
  test: "Asking the coach for the style test", accept: "Sending the change to the picture tool",
  redraw: "Sending to the picture tool", redrawall: "Sending to the picture tool", retry: "Sending to the picture tool",
  lock: "Locking the look"};

// A picture AOS's picture tool has still to make (one the owner uploads is not).
const lbComing = p => p.tool !== "upload" && (p.status === "pending" || p.status === "drawing");
// The picture on the card now, else the next in the queue: {name, running}.
function lbNext(d) {
  const all = [...Object.entries(d.directions).flatMap(([k, x]) => Object.entries(x.pictures).map(([s, p]) => ({p, of: `take ${k.toUpperCase()}`, s}))),
    ...Object.entries(d.test || {}).map(([s, p]) => ({p, of: "the style test", s}))].filter(x => lbComing(x.p)).sort((a, b) => a.p.id - b.p.id);
  const now = all.find(x => x.p.status === "drawing" && !String(x.p.note).startsWith("Queued"));
  const at = now || all[0];
  return at ? {name: `${at.of}: the ${(LB_SUBJECT[at.s] || at.s).toLowerCase()}`, running: !!now} : null;
}
// How far the current pictures are: {done, of, coming, failed, why}.
function lbCount(d) {
  const pics = lbStale(d) ? [] : [...Object.values(d.directions).flatMap(x => Object.values(x.pictures)), ...Object.values(d.test || {})]
    .filter(p => p.tool !== "upload");
  const held = d.step === "refs" || d.step === "styles" || lbStale(d) ? 0 : d.waiting;
  const going = pics.filter(lbComing);
  return {done: pics.filter(p => p.status === "done").length, of: pics.length + held, coming: going.length + held,
    failed: pics.filter(p => p.status === "failed").length,
    why: going.map(p => p.note).find(n => String(n).startsWith("Queued"))
      || (going.length && going.every(p => p.status === "pending") ? going[0].note : "")};
}

// What is being sent, written or drawn, above the step's content.
function lbWorkHtml(d) {
  if (d.status === "approved") return "";
  const {done, of, coming, failed, why} = lbCount(d);
  const drawing = coming > 0, next = drawing ? lbNext(d) : null;
  if (!LB.sending && !d.busy && !drawing) return "";
  const title = LB.sending || (drawing ? (next ? `${next.running ? "Drawing" : "Waiting to draw"} ${next.name}, ` : "Drawing your pictures: ") + `${done} of ${of} done`
    : Object.keys(d.directions).length ? "The coach or the critic is working"
      : lbHere(d) === "directions" ? "The coach is writing the directions. Pictures follow." : "The coach is working");
  const more = [drawing && LB.sending ? `${done} of ${of} pictures done.` : "", drawing && d.busy ? "The coach is also working." : "",
    drawing && why ? why + "." : "", drawing && failed ? `${failed} failed.` : "",
    "This can take a few minutes. Wait here or keep going; the board updates by itself."].filter(Boolean).join(" ");
  return `<div class="lbWork" role="status"><span class="lbSpin" aria-hidden="true"></span><div><b>${esc(title)}</b>`
    + `<span>${esc(more)}</span>${drawing ? `<progress max="${of}" value="${done}"></progress>` : ""}</div></div>`;
}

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
  const out = [lbWorkHtml(d)];
  if (!d.catalogue) out.push(`<div class="lbNote warn" role="alert">AOS is still running its earlier Look board. Restart AOS to use these steps; until then some buttons are refused.</div>`);
  if (lbStale(d) && !LB.sending) out.push(`<div class="lbNote warn lbStaleNote" role="alert"><div><b>These directions are out of date</b>`
    + `<span>The references or art styles changed after they were drawn. Redraw to get directions from what you have now; the old pictures are kept as earlier versions.</span></div>`
    + lbBtn("Keep these anyway", "keep", {}, false, !lbCanAct(d)) + `</div>`);
  if (d.camera_changes.length) out.push(`<div class="lbNote warn"><b>Camera or player size changed since your first answer</b><ul>`
    + d.camera_changes.map(c => `<li>${esc(c.what.replace(/_/g, " "))}: was ${esc(c.was)}, now ${esc(c.now === undefined || c.now === null ? "not set" : c.now)}${c.direction ? ` (direction ${esc(c.direction.toUpperCase())})` : ""}</li>`).join("")
    + `</ul></div>`);
  if (d.flags.length) out.push(`<details class="lbNote"><summary>AOS flagged ${d.flags.length} thing(s) for the coach</summary><ul>${d.flags.map(f => `<li>${esc(lbPlain(f))}</li>`).join("")}</ul></details>`);
  return out.join("");
}

/* ---- the guided steps ---- */
const lbGuide = d => LB_GUIDE.filter(g => !(d.quick && (g.id === "refine" || g.id === "test")));
const lbHere = d => (LB_GUIDE.find(g => g.steps.includes(d.step)) || LB_GUIDE[2]).id;
const lbCanAct = d => d.status === "open" || d.status === "todo" || d.status === undefined;
const lbStyleName = id => ((LB.data.catalogue || []).find(s => s.id === id) || {name: id}).name;
const lbList = xs => xs.length < 2 ? xs.join("") : xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1];

// The step list: done and reached steps can be gone back to; the rest are only named.
function lbProgressHtml(d) {
  const guide = lbGuide(d), here = lbHere(d);
  const reached = LB_ORDER.indexOf(d.reached || d.step), locked = d.status === "approved";
  const at = guide.findIndex(g => g.id === here);
  return `<ol class="lbProgress" aria-label="Steps">` + guide.map((g, i) => {
    const can = !locked && i !== at && LB_ORDER.indexOf(g.steps[g.steps.length - 1]) <= Math.max(reached, LB_ORDER.indexOf(d.step))
      && !(g.id === "refine" && !d.chosen) && !(g.id === "test" && !Object.keys(d.test || {}).length)
      && !((g.id === "questions" || g.id === "lock") && !d.chosen);
    const inner = `<span class="lbNum">${i + 1}</span><span>${esc(g.label)}</span>`;
    const cls = i === at ? "now" : lbComplete(d, g.id) ? "done" : "";
    return `<li class="${cls}">` + (i === at ? `<span class="lbStepNow" aria-current="step">${inner}</span>`
      : can ? `<button type="button" class="lbStepGo" data-lb="back" data-step="${g.steps[g.steps.length - 1]}">${inner}</button>`
        : `<span class="lbStepOff">${inner}</span>`) + `</li>`;
  }).join("") + `</ol>`;
}

// A tick in the step list means the step is finished, not only passed.
function lbComplete(d, id) {
  const reached = Math.max(LB_ORDER.indexOf(d.reached || d.step), LB_ORDER.indexOf(d.step));
  const test = Object.values(d.test || {});
  if (lbStale(d) && ["directions", "refine", "test", "lock"].includes(id)) return false;
  return {refs: reached > 0, styles: ((d.styles || {}).picked || []).length > 0 || Object.keys(d.directions).length > 0,
          directions: !!d.chosen, refine: test.length > 0, test: test.length === LB_SEVEN.length && test.every(p => p.status === "done"),
          questions: !lbOpenAsks(d).length, lock: d.status === "approved"}[id];
}

// What to do now, which depends on where the step stands.
function lbNow(d) {
  const here = lbHere(d), n = Object.keys(d.directions).length;
  if (d.status === "approved") return "The look is locked. Reopen the Look stage to change it.";
  if (lbStale(d) && here !== "refs") return "";          // the out-of-date notice below says it
  if (here === "refs") return d.refs.length ? "Say what to take from each picture and what to ignore, then go on to the art style."
    : "Got screenshots or art you love? Drop them in. No pictures is fine too: skip ahead.";
  if (here === "styles") {
    const s = d.styles || {};
    if (s.for_me && !(s.proposed || []).length) return "The coach is choosing styles for you. Its suggestion appears here.";
    if (s.for_me) return "Check the coach's suggestion below. Change the selection if you like, then draw.";
    return "Pick the style that feels like your game, or a few to compare. Torn? Let the coach pick.";
  }
  if (here === "directions") {
    if (!n) return d.busy ? "The coach is working. If it asks you something, the question shows above."
      : d.coach && d.coach.ask ? "Answer the coach's question above. It writes the directions after that."
        : "Waiting for the coach to write the directions. Tell it anything that should change.";
    if (d.chosen && d.quick) return "Go on to the open questions.";
    const drawing = Object.values(d.directions).some(x => Object.values(x.pictures).some(p => p.status !== "done"));
    return drawing ? "The pictures are being drawn. Look them over as they arrive."
      : d.chosen ? `You chose ${d.chosen.toUpperCase()}. Go on to refine it, or choose another.`
        : "Which one feels most like your game? Choose it. You can still change details after.";
  }
  if (here === "refine") return Object.keys(d.test).length ? "Keep refining, or see the style test again."
    : "Accept, reword or reject the critic's change, and adjust the colours. Then run the style test.";
  if (here === "test") return "Do these look like one game? If yes, go on. If not, go back to Refine.";
  if (here === "questions") return "Check each answer and fill in any that are open. The coach's answers are filled in already.";
  return lbMissing(d).length ? "Finish what the list below asks, then lock." : "Read the summary, then lock the look.";
}

function lbStepHeadHtml(d) {
  const g = LB_GUIDE.find(x => x.id === lbHere(d)), guide = lbGuide(d);
  const prev = guide[guide.indexOf(g) - 1];
  return `<div class="lbStepHead"><div class="lbStepTop">`
    + (prev && d.status !== "approved" ? lbBtn("Back to " + prev.label.toLowerCase(), "back", {step: prev.steps[prev.steps.length - 1]}) : "")
    + `<span class="lbCount">Step ${guide.indexOf(g) + 1} of ${guide.length}</span></div><h2>${esc(g.label)}</h2>`
    + `<p class="lbPurpose">${esc(g.purpose)}</p>` + (lbNow(d) ? `<p class="lbNow">${esc(lbNow(d))}</p>` : "") + `</div>`;
}

// One main action, and Back, at the foot of every step.
function lbFootHtml(d) {
  const here = lbHere(d), guide = lbGuide(d), i = guide.findIndex(g => g.id === here), open = lbCanAct(d);
  const prev = guide[i - 1], locked = d.status === "approved";
  const back = prev ? lbBtn("Back to " + prev.label.toLowerCase(), "back", {step: prev.steps[prev.steps.length - 1]}, false, locked) : "";
  let main = "", more = "";
  if (here === "refs") main = lbBtn(d.refs.length ? "Next: art style" : "Skip to art style", "refs", {}, true, !open);
  else if (lbStale(d)) { main = lbRedraw(d); if (here === "styles") more = lbBtn("Pick for me", "forme", {}, false, !open || d.busy); }
  else if (here === "styles") {
    const picks = LB.picks || [], saved = (d.styles || {}).picked || [];
    const same = picks.length && picks.slice().sort().join() === saved.slice().sort().join();
    const n = Object.keys(d.directions).length;
    more = lbBtn("Pick for me", "forme", {}, false, !open || d.busy);
    if (n && same) { main = lbBtn(d.chosen ? `Next: directions (${d.chosen.toUpperCase()} chosen)` : "Next: choose a direction", "keep", {}, true, !open); more += lbBtn("Draw again in these styles", "pick", {}, false, !open || d.busy); }
    else main = lbBtn(!picks.length ? "Pick a style first" : `Draw directions in ${picks.length === 1 ? lbStyleName(picks[0]) : picks.length + " styles"}`, "pick", {}, true, !open || !picks.length || d.busy);
  } else if (here === "directions") {
    const k = d.chosen;
    main = k ? lbBtn(d.quick ? "Next: open questions" : `Go on with ${k.toUpperCase()}`, "back", {step: d.quick ? "questions" : "refine"}, true, !open)
      : lbCount(d).coming ? lbBtn(`Drawing: ${lbCount(d).done} of ${lbCount(d).of} done`, "none", {}, true, true)
        : d.busy && !lbKeys().length ? lbBtn("The coach is writing", "none", {}, true, true)
          : `<span class="muted">Choose one above to go on</span>`;
    if (!d.quick && lbKeys().filter(x => x !== "d").length > 1) more = lbBtn(LB.combining ? "Done combining" : "Combine two directions", "combining", {}, false, !open);
  } else if (here === "refine") {
    const ran = Object.keys(d.test).length > 0, ready = open && !d.busy && d.chosen && lbDoneFour(d.chosen);
    main = ran ? lbBtn("See the style test", "back", {step: "test"}, true, !open) : lbBtn("Run the style test", "test", {}, true, !ready);
    if (ran) more = lbBtn("Run the style test again", "test", {}, false, !ready);
  } else if (here === "test") main = lbBtn("Next: open questions", "back", {step: "questions"}, true, !open);
  else if (here === "questions") { main = lbBtn("Save and go to lock", "answers", {next: 1}, true, !open); more = lbBtn("Save", "answers", {}, false, !open); }
  if (here === "lock") main = d.status === "approved" ? "" : lbBtn("Lock the look", "lock", {}, true, lbMissing(d).length > 0 || d.busy || !open);
  if (LB.sending) main = lbBtn(LB.sending, "none", {}, true, true);
  return lbSaidHtml("foot") + `<div class="lbFoot"><span class="lbRow">${more}</span><span class="lbRow">${back}${main}</span></div>`;
}

// The box for the owner's own words, on every step, with the coach's last message below it.
function lbTellHtml(d) {
  const c = d.coach, open = lbCanAct(d) && d.status !== "approved";
  const ask = c && c.fresh && c.ask && !d.busy && open ? `<div class="lbAsk"><b>${esc(c.ask.question || "")}</b><div class="lbRow">`
    + (c.ask.options || []).map((o, n) => lbBtn(n === c.ask.recommend ? o + " (recommended)" : o, "answer", {text: o}, n === c.ask.recommend)).join("")
    + `</div></div>` : "";
  const text = c ? lbPlain(c.text || "") : "", long = text.length > 160;
  const reply = !c ? "" : c.fresh
    ? `<div class="lbCoach"><span class="lbWho">Coach${d.busy ? ", working" : ""}</span>`
      + (long ? `<details><summary>${esc(text.replace(/\s+/g, " ").slice(0, 120).trim())}... <span class="lbMore">Show all</span></summary><div class="lbCoachText">${esc(text)}</div></details>`
        : `<div class="lbCoachText">${esc(text)}</div>`) + ask + `</div>`
    : lbMore("coach", "The coach's last message, from an earlier step", `<div class="lbCoachText">${esc(text)}</div>`);
  return `<section class="lbTell" aria-label="Tell the coach">`
    + `<div class="lbSayRow"><label for="lbSay" class="lbSayLabel">Tell the coach</label><textarea id="lbSay" class="lbGrow" rows="1" placeholder="Darker, more like a woodcut, drop the pixel option"${open ? "" : " disabled"}>${esc(LB.told)}</textarea>`
    + lbBtn(d.busy ? "Coach is working" : "Send", "say", {}, false, !open || d.busy) + `</div>`
    + lbSaidHtml("tell") + reply
    + (d.untold ? `<div class="lbNote" role="status">Your choice is kept. It goes to the coach as soon as it is free.</div>` : "")
    + `</section>`;
}

// The art styles to pick from: VGAC's looks and a few more, each with an example picture.
function lbStylesHtml(d) {
  const s = d.styles || {}, open = lbCanAct(d), picks = LB.picks || [];
  const hint = (s.proposed || []).length && s.for_me ? `<div class="lbNote" role="status">The coach suggests ${esc(lbList(s.proposed.map(lbStyleName)))}.`
    + (s.why ? ` ${esc(s.why)}` : "") + ` They are selected below.</div>` : "";
  return hint + `<div class="lbStyles" role="group" aria-label="Art styles">` + (d.catalogue || []).map(c => {
    const on = picks.includes(c.id);
    return `<button type="button" class="lbStyle${on ? " on" : ""}" data-lb="stylepick" data-id="${esc(c.id)}" aria-pressed="${on}"${open ? "" : " disabled"}>`
      + `<span class="lbStyleShot"><img src="/static/stylepics/${esc(c.id)}.webp" alt=""></span>`
      + `<span class="lbStyleName"><span class="lbTick" aria-hidden="true"></span>${esc(c.name)}</span><span class="lbStyleAbout">${esc(c.about)}</span>`
      + (c.added ? `<span class="lbStyleVgac">3D models start from the ${esc(lbStyleName(c.vgac).toLowerCase())} style</span>` : "")
      + `</button>`;
  }).join("") + `</div><p class="muted">${picks.length ? `${picks.length} picked. ` : ""}With several styles, the three directions are spread across them.</p>`;
}

// Before there are directions: what the coach is doing in the styles picked.
function lbCoachHtml(d) {
  if (Object.keys(d.directions).length) return "";
  const picked = ((d.styles || {}).picked || []).map(lbStyleName);
  return `<div class="lbNote" role="status">${picked.length ? `Your styles: ${esc(lbList(picked))}. ` : ""}`
    + (d.busy ? "The coach is writing the directions." : "The coach writes three directions after any questions it has. AOS then draws each one.")
    + `</div>`;
}

// The open questions: what the record needs before the lock, filled in with what the coach wrote.
const LB_ASKS = [["feel", "", "Feel, in three words", "snug, hushed, uncanny"], ["avoid", "", "It must not look like", "gore, horror gloom"],
  ["camera", "kind", "Camera", "third-person, top-down, side-on"], ["camera", "distance_m", "Camera distance in metres", "6", true],
  ["camera", "pitch_deg", "Camera angle down, in degrees", "30", true], ["camera", "player_screen_share", "Player height on screen, in percent", "25", true],
  ["scale", "player", "Player height", "1.7 m"], ["ui", "font", "Interface font", "a round sans serif, 3 sizes"]];
function lbAsksHtml(d) {
  const rec = d.record || {}, open = lbCanAct(d);
  const value = (k, f) => {
    if (LB.asks[k + "." + f] !== undefined) return LB.asks[k + "." + f];
    const v = f ? (rec[k] || {})[f] : rec[k];
    if (v === undefined || v === null) return "";
    if (Array.isArray(v)) return v.join(", ");
    return f === "player_screen_share" ? String(Math.round(v * 100)) : String(v);
  };
  // Only what the lock needs counts as open; the camera's numbers help the pictures but are optional.
  const need = LB_ASKS.filter(a => !a[4]), empty = need.filter(([k, f]) => !value(k, f)).length;
  const field = ([k, f, label, eg, optional]) => {
    const v = value(k, f);
    const attrs = `data-ask="${k}.${f}" placeholder="${esc("For example " + eg)}"${open ? "" : " disabled"}`;
    const box = optional && f !== "kind" ? `<input ${attrs} value="${esc(v)}">`
      : `<textarea class="lbGrow" rows="1" ${attrs}>${esc(v)}</textarea>`;
    return `<label class="${v || optional ? "" : "open"}"><span>${esc(label)}</span>${box}`
      + `${v || optional ? "" : `<span class="muted">Not answered yet</span>`}</label>`;
  };
  return `<p class="lbTally">${empty ? `${empty} of ${need.length} still to answer` : "All answered. Nice."}</p>`
    + `<div class="lbAsks">${need.map(field).join("")}</div>`
    + lbMore("camera", "More camera details (optional)", `<div class="lbAsks">${LB_ASKS.filter(a => a[4]).map(field).join("")}</div>`)
    + lbSaidHtml("asks");
}
function lbAsksRecord() {
  const out = {};
  document.querySelectorAll("#lbRoot [data-ask]").forEach(el => {
    const [k, f] = el.dataset.ask.split("."), v = el.value.trim();
    if (!v) return;
    if (!f) { out[k] = v.split(",").map(x => x.trim()).filter(Boolean); return; }
    (out[k] = out[k] || {})[f] = f === "player_screen_share" ? Number(v) / 100 : v;
  });
  return out;
}

function lbNotesHtml(k, own) {
  const c = own.critique;
  if (LB.data.quick) return "";
  if (!c) return `<div class="lbCritic"><div class="muted">The critic has not read this one yet.</div></div>`;
  if (!c.ok) return `<div class="lbCritic"><div class="warn">No readable notes: ${esc(c.error || "the reply had no block")}</div>${lbBtn("Ask again", "critique", {direction: k})}</div>`;
  const b = c.biggest;
  return `<div class="lbCritic"><details data-more="critic-${k}"${LB.more["critic-" + k] ? " open" : ""}><summary><span class="lbClamp">${b ? `<b>Biggest problem:</b> ${esc(lbPlain(b.problem))}` : esc(lbPlain(c.summary))}</span>`
    + ` <span class="lbMore">Critic's notes</span></summary><p>${esc(lbPlain(c.summary))}</p><dl>`
    + Object.entries(c.checks || {}).map(([n, v]) => `<dt>${esc(LB_CHECKS[n] || n)}</dt><dd>${esc(lbPlain(v))}</dd>`).join("")
    + `</dl></details></div>`;
}

function lbColumnHtml(k, own) {
  const d = LB.data, stale = lbStale(d), open = d.status === "open" && !stale, rec = own.record;
  const chosen = d.chosen === k && !stale;
  const held = !d.quick && !chosen && LB_FOUR.some(s => own.pictures[s] ? lbComing(own.pictures[s]) : d.waiting > 0);
  const chips = stale || !LB.combining || k === "d" || lbKeys().filter(x => x !== "d").length < 2 ? "" :
    `<div class="lbChips" role="group" aria-label="Take from ${esc(k.toUpperCase())}"><span class="muted lbChipsLabel">Take from ${esc(k.toUpperCase())}:</span>`
    + LB_PARTS.map(([p, l]) => `<button type="button" class="lbChip${LB.take[p] === k ? " on" : ""}" data-lb="take" data-part="${p}" data-direction="${k}" aria-pressed="${LB.take[p] === k}"${open ? "" : " disabled"}>${l}</button>`).join("")
    + `</div>`;
  const from = own.from ? `<div class="muted">Combined: ${Object.entries(own.from).map(([p, x]) => `${esc(p)} from ${esc(x.toUpperCase())}`).join(", ")}</div>` : "";
  const head = `<div class="lbTitle"><h3>${esc(lbName(k, own))}${chosen ? ` <span class="lbMark">Chosen</span>` : ""}${stale ? ` <span class="lbOutMark">Out of date</span>` : ""}</h3>`
    + from + `<p>${esc(rec.style_words || "")}</p>`
    + `<div class="lbSwatches">${lbColours(k).map(c => `<span style="background:${lbHex(c.hex)}" title="${esc(`${c.name || ""} ${c.hex}: ${c.job || ""}`)}"></span>`).join("")}</div>`
    + (own.contrast.length ? `<div class="warn">${own.contrast.length} colour pair(s) too close in brightness.</div>` : "")
    + `<div class="lbChoose">${lbBtn(chosen ? "Chosen" : `Choose ${k.toUpperCase()}` + (held ? " when drawn" : ""), "choose", {direction: k}, false, chosen || !open || held)}</div>${chips}</div>`;
  const pics = d.quick ? "" : lbPicture(k, "hero", own.pictures.hero, LB_SUBJECT.hero)
    + lbMore("pics-" + k, "Prop, building and game view", `<div class="lbThree">${LB_FOUR.slice(1).map(s => lbPicture(k, s, own.pictures[s], LB_SUBJECT[s])).join("")}</div>`);
  return `<article class="lbCol${chosen ? " chosen" : ""}${stale ? " stale" : ""}" data-col="${k}">${head}${pics}${lbNotesHtml(k, own)}</article>`;
}

function lbGridHtml(d) {
  const keys = lbKeys();
  if (!keys.length) return "";
  const rows = d.quick ? 2 : 4;
  return `<section>`
    + `<div class="lbSwipe"${keys.length < 2 ? " hidden" : ""}>${lbBtn("Previous", "slide", {by: -1})}<span id="lbAt" role="status"></span>${lbBtn("Next", "slide", {by: 1})}</div>`
    + `<div class="lbGrid" id="lbGrid" style="--cols:${keys.length};--rows:${rows}">`
    + keys.map(k => lbColumnHtml(k, d.directions[k])).join("") + `</div></section>`;
}

function lbCombineHtml(d) {
  const picked = Object.entries(LB.take);
  if (!picked.length || lbStale(d)) return "";
  return `<div class="lbCombine"><span>Combine: ${picked.map(([p, k]) => `${esc(LB_PARTS.find(x => x[0] === p)[1].toLowerCase())} from ${esc(k.toUpperCase())}`).join(", ")}</span>`
    + `<span class="lbRow">${lbBtn("Make direction D", "combine", {}, true, d.busy || d.status !== "open")}${lbBtn("Clear", "untake")}</span></div>`;
}

// The owner's reference pictures as a grid of thumbnails, each with its notes folded under it, and a tile that
// adds more: choose several at once or drop them anywhere on the step.
function lbRefsHtml(d) {
  const open = lbCanAct(d) && d.status !== "approved", n = d.refs.length;
  const add = !open ? "" : `<label class="lbFile lbAddTile${n ? "" : " lbEmptyDrop"}">`
    + `<span class="lbAddWord">${n ? "Add more" : "Add pictures"}</span><span class="muted">${n ? "or drop them here" : "Choose several at once, or drop them here"}</span>`
    + `<input type="file" id="lbAdd" multiple accept="image/png,image/jpeg,image/webp"></label>`;
  const busy = LB.adding ? `<div class="lbNote" role="status">Adding pictures: ${LB.adding.at} of ${LB.adding.of}</div>` : "";
  const at = s => d.refs.filter(r => s.includes((r.read || {}).state)).length;
  const going = at(["new", "queued", "running", "down"]), bad = at(["stuck", "failed"]);
  const count = going || bad ? `<div class="lbReading" role="status">`
    + [going ? `${going} of ${n} picture${n === 1 ? "" : "s"} still to be read` : "", bad ? `${bad} need${bad === 1 ? "s" : ""} a look` : ""].filter(Boolean).join(". ")
    + `</div>` : "";
  return `<section>${busy}${count}<div class="lbRefGrid">`
    + d.refs.map((r, i) => {
      const draft = LB.notes[r.id] || {}, take = draft.take ?? r.take, ignore = draft.ignore ?? r.ignore;
      const notes = [take, ignore].filter(Boolean).length;
      return `<figure class="lbRef"><div class="lbRefPic"><img data-pic="${r.id}" alt="Reference picture ${i + 1}">`
        + `<button type="button" class="lbRefOff" data-lb="unref" data-id="${r.id}" aria-label="Remove reference picture ${i + 1}" title="Remove"${open ? "" : " disabled"}>Remove</button></div>`
        + `<figcaption>${esc(r.name || `Picture ${i + 1}`)}</figcaption>`
        + lbStateHtml(r, open)
        + lbMore("ref-" + r.id, notes ? `Notes (${notes})` : "Add notes", `<label>Take<textarea class="lbGrow" rows="1" data-note="take" data-ref="${r.id}" placeholder="what to copy from it">${esc(take)}</textarea></label>`
          + `<label>Ignore<textarea class="lbGrow" rows="1" data-note="ignore" data-ref="${r.id}" placeholder="what not to copy">${esc(ignore)}</textarea></label>`
          + `<span class="lbRow">${lbBtn("Save notes", "note", {id: r.id}, false, !open)}</span>`
          + lbReadHtml(r, open, Object.keys(d.directions).length > 0))
        + `</figure>`;
    }).join("") + add + `</div>`
    + lbSaidHtml("refs") + (d.named.length ? `<ul>${d.named.map(n => `<li><b>${esc(n.name)}</b>: take ${esc(n.take || "not said")}; ignore ${esc(n.ignore || "not said")}</li>`).join("")}</ul>` : "")
    + `</section>`;
}

// Where the reading of one picture stands, on the card whether or not its notes are open.
const LB_READ = {new: "Waiting to start", queued: "In VGAC's queue", running: "Reading", stuck: "Looks stuck",
  failed: "Could not read it", down: "VGAC is not answering", done: "Colours and style read"};
function lbStateHtml(r, open) {
  const s = r.read;
  if (!s) return "";
  const word = LB_READ[s.state] + (s.state === "queued" && s.ahead ? `, ${s.ahead} ahead` : "");
  const time = s.since && ["new", "queued", "running", "stuck", "down"].includes(s.state) ? `<span class="lbSince" data-since="${s.since}"></span>` : "";
  const why = s.why && s.state !== "down" ? `<span class="lbWhy">${esc(s.why)}</span>` : "";
  const again = ["stuck", "failed", "down"].includes(s.state) ? lbBtn("Retry", "reread", {id: r.id}, false, !open) : "";
  const colours = s.state === "done" && (r.swatches || []).length
    ? `<span class="lbSwatchesInline">${r.swatches.map(c => `<span style="background:${lbHex(c.hex)}" title="${esc(c.hex)}"></span>`).join("")}</span>` : "";
  return `<div class="lbState lbState-${s.state}"><span class="lbSign" aria-hidden="true"></span><span class="lbStateWord">${word}</span>${time}${colours}${why}${again}</div>`;
}
function lbSince() {
  document.querySelectorAll("#lbRoot [data-since]").forEach(el => {
    const s = Math.max(0, Math.floor(Date.now() / 1000 - el.dataset.since));
    const text = s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${Math.floor(s / 3600)} h ${Math.floor(s / 60) % 60} min`;
    if (el.textContent !== text) el.textContent = text;
  });
}

// What VGAC read from one reference picture: its colours and a paragraph on its style.
function lbReadHtml(r, open, canCopy) {
  const swatches = (r.swatches || []).map(s => `<button type="button" class="lbSwatch" data-lb="swatch" data-ref="${r.id}" data-hex="${esc(s.hex)}" title="Copy ${esc(s.hex)} to the colours" aria-label="Copy ${esc(s.hex)} to the colours"${open && canCopy ? "" : " disabled"}><span class="lbDot" style="background:${lbHex(s.hex)}"></span>${esc(s.hex)}</button>`).join("");
  const text = LB.styles[r.id] !== undefined ? LB.styles[r.id] : r.style || "";
  return `<div class="lbRead">`
    + (swatches ? `<div class="lbSwatches">${swatches}</div><div class="muted">${canCopy ? "Tap a colour to copy it to the colours above." : "Copy once there are directions."}</div>` : "")
    + `<label>Style words<textarea class="lbGrow" rows="3" data-style="${r.id}" placeholder="Filled in once the picture is read">${esc(text)}</textarea></label>`
    + `<span class="lbRow">${lbBtn("Save words", "savestyle", {id: r.id}, false, !open)}</span>`
    + `<div class="lbNote" role="status">${esc(r.note || "")}</div></div>`;
}

function lbRefineHtml(d) {
  const k = d.chosen, own = d.directions[k];
  if (!own || d.quick) return "";
  const open = d.status === "open", p = d.proposal;
  if (p && LB.prop.of !== p.subject + "|" + p.problem) LB.prop = {};     // a new proposal: earlier edits were for another
  let h = `<section><div class="lbFourRow">${LB_FOUR.map(s => lbPicture(k, s, own.pictures[s], LB_SUBJECT[s])).join("")}</div>`;
  if (p) h += `<div class="lbProposal"><h3>One change to the ${esc((LB_SUBJECT[p.subject] || p.subject).toLowerCase())}</h3>`
    + `<p><b>Problem:</b> ${esc(p.problem)}</p><label>Change<textarea id="lbChange" class="lbGrow" rows="1">${esc(LB.prop.change ?? p.change)}</textarea></label>`
    + lbMore("prompt", "The exact words sent to the picture tool", `<label>Edit instruction<textarea id="lbPrompt" class="lbGrow" rows="4">${esc(LB.prop.prompt ?? p.prompt)}</textarea></label>`)
    + ((p.flags || []).length ? `<div class="warn">${p.flags.map(esc).join("<br>")}</div>` : "")
    + `<div class="lbRow">${lbBtn("Accept and draw", "accept", {}, true, !open)}${lbBtn("Save my wording", "reword", {}, false, !open)}${lbBtn("Reject", "reject", {}, false, !open)}</div></div>`;
  else h += `<div class="lbProposal"><h3>No change waiting</h3><p class="muted">The critic has nothing to suggest right now. Happy with ${esc(lbName(k, own))}? Run the style test.</p><div class="lbRow">${lbBtn("Ask the critic again", "critique", {direction: k}, false, !open)}</div></div>`;
  h += lbMore("versions", "Every version so far", LB_FOUR.map(s => {
    const pic = own.pictures[s];
    if (!pic) return "";
    return `<div class="lbStrip"><h4>${LB_SUBJECT[s]}</h4><ol>` + pic.versions.map((v, i) =>
      `<li class="${v.id === pic.id ? "now" : ""}"><button type="button" class="lbShot" data-lb="version" data-id="${v.id}" data-label="${esc(`${LB_SUBJECT[s]}, version ${i + 1}`)}" aria-label="Enlarge version ${i + 1}"><img data-pic="${v.id}" alt="Version ${i + 1}"></button>`
      + `<span>${i + 1}. ${esc(v.change || (i ? "Drawn again" : "First drawing"))}</span>`
      + (v.id === pic.id ? `<b>In use</b>` : lbBtn("Restore", "restore", {direction: k, subject: s, id: v.id}, false, !open))
      + `</li>`).join("") + `</ol></div>`;
  }).join("") + (d.rejected.length ? `<div class="muted">Rejected: ${d.rejected.map(esc).join("; ")}</div>` : ""));
  return h + `</section>`;
}

function lbPaletteHtml(d) {
  const keys = d.chosen && d.step === "refine" ? [d.chosen] : lbKeys();
  if (!keys.length) return "";
  const k = keys.includes(LB.edit) ? LB.edit : d.chosen || keys[0], open = d.status === "open";
  LB.edit = k;
  const colours = LB.draft[k] || lbColours(k), own = d.directions[k];
  const warned = LB.checked[k] || {problems: [], warnings: own.contrast};
  const old = [...Object.values(own.pictures), ...(k === d.chosen ? Object.values(d.test) : [])].some(p => p.old_palette);
  return `<section>` + lbMore("colours", `Colours <span class="lbSwatchesInline">${colours.map(c => `<span style="background:${lbHex(c.hex)}"></span>`).join("")}</span>`, `${keys.length > 1 ? `<div class="lbRow">${keys.map(x => lbBtn(x.toUpperCase(), "editing", {direction: x}, x === k)).join("")}</div>` : ""}`
    + `<div class="lbPal">` + colours.map((c, i) => `<div class="lbColour">`
      + `<input type="color" data-pal="hex" data-i="${i}" value="${lbHex(c.hex).toLowerCase()}" aria-label="Colour ${i + 1}">`
      + `<input data-pal="hex" data-i="${i}" value="${esc(c.hex)}" aria-label="Hex of colour ${i + 1}" class="lbHexBox">`
      + `<input data-pal="name" data-i="${i}" value="${esc(c.name)}" aria-label="Plain name of colour ${i + 1}" placeholder="plain name">`
      + `<input data-pal="job" data-i="${i}" value="${esc(c.job)}" aria-label="Job of colour ${i + 1}" placeholder="job">`
      + lbBtn("Remove", "uncolour", {i}) + `<div class="lbNear warn" data-near="${i}">${esc(lbNear(c.hex, warned.warnings))}</div></div>`).join("") + `</div>`
    + `<div id="lbWarn">${lbWarnHtml(warned)}</div>${lbSaidHtml("palette")}`
    + `<div class="lbRow">${lbBtn("Add a colour", "colour")}${lbBtn("Save colours", "savepal", {}, true, !open || !LB.draft[k])}${lbBtn("Discard", "droppal", {}, false, !LB.draft[k])}`
    + (old ? lbBtn("Draw the old pictures again", "redrawall", {direction: k}, false, !open) : "") + `</div>`
    + `<div class="muted">Saving draws nothing. Pictures made before the change are marked until you draw them again.</div>`) + `</section>`;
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
const LB_PARTS_ALL = ["lbProgressBox", "lbStepBox", "lbTop", "lbRefsBox", "lbStylesBox", "lbCoachBox", "lbGridBox",
                      "lbCombineBox", "lbRefine", "lbPalette", "lbTest", "lbAsksBox", "lbLockBox", "lbTell", "lbFootBox"];
const lbSaidHtml = where => LB.said[where] ? `<div class="lbNote" role="status">${esc(LB.said[where])}</div>` : "";
const lbWarnHtml = w => w.problems.map(x => `<div class="warn">${esc(x)}</div>`).join("")
  + w.warnings.map(x => `<div class="warn">Warning: ${esc(x)}</div>`).join("");

function lbTestHtml(d) {
  if (d.quick || d.step !== "test") return "";
  return `<section><div class="muted">Do these look like one game? If not, go back to Refine.</div><div class="lbSheet">`
    + LB_SEVEN.map(s => lbPicture("test", s, d.test[s], LB_SUBJECT[s])).join("") + `</div></section>`;
}

// The answers the lock needs that the record does not hold yet, whatever step the board is at.
const lbOpenAsks = d => [["feel", "", "Feel"], ["avoid", "", "What it must not look like"], ["camera", "kind", "Camera"],
                         ["scale", "player", "Player height"], ["ui", "font", "Interface font"]]
  .filter(([k, f]) => { const rec = d.record || {}, v = f ? (rec[k] || {})[f] : rec[k]; return v === undefined || v === "" || (Array.isArray(v) && !v.length); });

// What stands between the board and the lock, each with the step that puts it right.
function lbMissing(d) {
  if (!d.chosen) return [{text: "Choose a direction.", step: "choose"}];
  const out = [], rec = d.record || {}, own = d.directions[d.chosen];
  if (!d.quick) {
    LB_FOUR.forEach(s => { if ((own.pictures[s] || {}).status !== "done") out.push({text: `${LB_SUBJECT[s]} of the direction is not drawn.`, step: "refine"}); });
    if (!Object.keys(d.test || {}).length) out.push({text: "The style test has not been run.", step: "refine"});
    else LB_SEVEN.forEach(s => { if ((d.test[s] || {}).status !== "done") out.push({text: `${LB_SUBJECT[s]} of the style test is not drawn.`, step: "test"}); });
  }
  if (d.waiting) out.push({text: "Some pictures the coach asked for are not started yet.", step: d.quick ? "choose" : "refine"});
  const open = lbOpenAsks(d);
  if (open.length) out.push({text: `Open questions: ${open.map(x => x[2].toLowerCase()).join(", ")}.`, step: "questions"});
  return out;
}
const LB_STEP_NAME = {choose: "Directions", refine: "Refine", test: "Style test", questions: "Open questions"};

function lbLockHtml(d) {
  const own = d.directions[d.chosen];
  if (!own) return "";
  const rec = {...d.record, ...own.record}, camera = rec.camera || {};
  const avoid = [...new Set([...(d.record.avoid || []), ...(own.record.avoid || [])])];
  const row = (k, v) => v ? `<dt>${k}</dt><dd>${esc(v)}</dd>` : "";
  const missing = lbMissing(d), locked = d.status === "approved";
  const r = LB.result;
  const hero = !d.quick && own.pictures.hero && own.pictures.hero.status === "done" ? `<img data-pic="${own.pictures.hero.id}" alt="">` : "";
  return `<section class="lbLock"><div class="lbLockCard">${hero}<div><h3>${esc(lbName(d.chosen, own))}</h3><p>${esc(rec.style_words || "")}</p>`
    + `<div class="lbSwatches">${lbColours(d.chosen).map(c => `<span style="background:${lbHex(c.hex)}" title="${esc(`${c.name} ${c.hex}: ${c.job}`)}"></span>`).join("")}</div>`
    + `<p class="muted">Feel: ${esc((rec.feel || []).join(", ") || "not said")}</p></div></div>`
    + (!locked && missing.length ? `<div class="lbNote lbMissing"><b>Before it can lock</b><ul>${missing.map(m => `<li><span>${esc(m.text)}</span>`
      + lbBtn("Go to " + LB_STEP_NAME[m.step].toLowerCase(), "back", {step: m.step}) + `</li>`).join("")}</ul></div>` : "")
    + lbMore("lockall", "Everything the lock saves", `<dl>`
    + row("Direction", lbName(d.chosen, own)) + row("Feel", (rec.feel || []).join(", ")) + row("Never", avoid.join(", "))
    + row("Style", rec.style_words) + row("Camera", [camera.kind, camera.distance_m && `${camera.distance_m} m`, camera.pitch_deg !== undefined && `${camera.pitch_deg} degrees`, camera.player_screen_share && `player ${Math.round(camera.player_screen_share * 100)} percent of height`].filter(Boolean).join(", "))
    + row("Sizes", Object.entries(rec.scale || {}).map(([k, v]) => `${k} ${v}`).join(", "))
    + row("Shapes", Object.entries(rec.shapes || {}).map(([k, v]) => `${k}: ${v}`).join("; "))
    + row("Light", Object.entries(rec.lighting || {}).map(([k, v]) => `${k}: ${v}`).join("; "))
    + row("Made with", (rec.makers || []).map(m => LB_MAKERS[m] || m).join(", ")) + row("References", d.refs.length ? `${d.refs.length} of yours` : "")
    + `</dl><ul class="lbList">${lbColours(d.chosen).map(c => `<li class="lbColourRow"><span class="lbDot" style="background:${lbHex(c.hex)}"></span><span>${esc(c.name)}</span><span class="lbHex">${esc(c.hex)}</span><span>${esc(c.job)}</span></li>`).join("")}</ul>`)
    + `<p class="muted">You can change the look later. Pictures and models made before the change are then checked again.</p>`
    + (locked ? `<div class="lbNote" role="status">The look is locked.</div>` : (LB.lockError ? `<div class="warn">${esc(LB.lockError)}</div>` : "")
      + (r && !r.ok ? (r.problems || []).concat(r.warnings || []).map(c => `<div class="warn">${esc(typeof c === "string" ? c : [c.doc, c.where, c.text].filter(Boolean).join(" "))}</div>`).join("") : "")
      + (r && r.conflict ? `<div class="warn">You edited a file that the lock writes. Which do you keep?</div><div class="lbRow">${lbBtn("Keep the draft", "lock", {keep: "draft"})}${lbBtn("Keep my edit", "lock", {keep: "mine"})}</div>` : ""))
    + `</section>`;
}

/* ---- drawing ---- */
// A part that holds the field being typed in is left alone; the next draw takes it.
// A field whose text the board keeps (notes, words, answers, the coach box, a proposal) is drawn anew and the
// cursor put back where it was, so new pictures still appear while the owner types beside them.
const LB_KEPT = ["data-note", "data-style", "data-ask"];
function lbSet(id, html) {
  const el = $("#" + id), now = document.activeElement;
  if (el.contains(now) && /^(INPUT|TEXTAREA)$/.test(now.tagName) && now.type !== "file") {
    const attr = LB_KEPT.find(a => now.hasAttribute(a));
    const sel = attr ? `[${attr}="${now.getAttribute(attr)}"]` + (attr === "data-note" ? `[data-ref="${now.dataset.ref}"]` : "")
      : ["lbSay", "lbChange", "lbPrompt"].includes(now.id) ? "#" + now.id : "";
    if (!sel) return;
    const [a, b] = [now.selectionStart, now.selectionEnd];
    setHTML(el, html);
    const back = el.querySelector(sel);
    if (back) { back.focus(); try { back.setSelectionRange(a, b); } catch (e) { /* not a text field */ } }
    return;
  }
  setHTML(el, html);
}

// A field as tall as its text, so a whole proposal reads before it is accepted.
function lbGrow() {          // a field inside a closed fold has no height; it is sized when the fold opens
  document.querySelectorAll("#lbRoot textarea.lbGrow").forEach(t => {
    t.style.height = "auto";
    if (t.scrollHeight) t.style.height = t.scrollHeight + t.offsetHeight - t.clientHeight + "px";
  });
}

function lbDraw() {
  const d = LB.data;
  if (!LB.open) return;
  if (!d) {
    LB_PARTS_ALL.forEach(id => { setHTML("#" + id, ""); $("#" + id).hidden = id !== "lbGridBox"; });
    setHTML("#lbGridBox", `<section><div class="muted">${esc(LB.error || "Loading the board...")}</div></section>`);
    return;
  }
  for (const [p, k] of Object.entries(LB.take)) if (!d.directions[k]) delete LB.take[p];
  // The picks follow the board until the owner changes them, and again when the coach suggests new ones.
  const s = d.styles || {}, key = JSON.stringify([s.picked || [], s.for_me ? s.proposed || [] : []]);
  if (LB.picks === null || key !== LB.picksKey) {
    LB.picks = [...(s.for_me && (s.proposed || []).length ? s.proposed : s.picked || [])];
    LB.picksKey = key;
  }
  const here = lbHere(d);
  if (here !== LB.here) { LB.here = here; window.scrollTo(0, 0); }
  // Out of date: nothing built on the old directions is shown as if it were current.
  const old = lbStale(d) ? ["lbRefine", "lbPalette", "lbTest", "lbLockBox"] : [];
  LB_PARTS_ALL.forEach(id => { $("#" + id).hidden = old.includes(id) || !["lbProgressBox", "lbTell", "lbStepBox", "lbTop", "lbFootBox"].includes(id) && !LB_BOXES[here].includes(id); });
  const grid = $("#lbGrid"), left = grid ? grid.scrollLeft : 0;
  lbSet("lbProgressBox", lbProgressHtml(d));
  lbSet("lbTell", lbTellHtml(d));
  lbSet("lbStepBox", lbStepHeadHtml(d));
  lbSet("lbTop", lbNoticesHtml(d));
  lbSet("lbStylesBox", here === "styles" ? lbStylesHtml(d) : "");
  lbSet("lbCoachBox", here === "directions" ? lbCoachHtml(d) : "");
  lbSet("lbAsksBox", here === "questions" ? lbAsksHtml(d) : "");
  lbSet("lbFootBox", lbFootHtml(d));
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
  lbSince();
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
  catch (e) { LB.said = {foot: e.message}; return {failed: e.message}; }    // said beside the buttons too, not only in a toast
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
  if (a === "combining") { LB.combining = !LB.combining; if (!LB.combining) LB.take = {}; return lbDraw(); }
  if (a === "stylepick") {
    LB.picks = LB.picks.includes(v.id) ? LB.picks.filter(x => x !== v.id) : [...LB.picks, v.id];
    return lbDraw();
  }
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
  if (LB.sending && LB_SENDING[a]) return;
  b.disabled = true;                               // no second press while it is on its way
  delete LB.said.foot;
  if (LB_SENDING[a]) { LB.sending = LB_SENDING[a]; lbDraw(); }
  if (a === "refs") await lbAct({action: "refs"});
  else if (a === "pick" || a === "forme" || a === "keep") {
    const j = await lbAct(a === "pick" ? {action: "styles", pick: LB.picks} : a === "forme" ? {action: "styles", for_me: true} : {action: "styles", keep: true});
    if (!j.failed && j.said) LB.said = {tell: j.said};
    if (!j.failed && a === "keep") LB.picks = null;              // back to the styles the directions have
  } else if (a === "say" || a === "answer") {
    const text = a === "say" ? $("#lbSay").value.trim() : v.text;
    if (!text) { LB.said = {tell: "Type what should change first."}; LB.sending = ""; b.disabled = false; return lbDraw(); }
    const j = await lbAct({action: "say", text, answer: a === "answer"});
    if (!j.failed) { if (a === "say") LB.told = ""; LB.said = {tell: j.said}; }
  } else if (a === "answers") {
    const j = await lbAct({action: "answers", record: lbAsksRecord(), next: !!v.next});
    if (!j.failed) { LB.asks = {}; LB.said = {asks: j.said}; }
  } else if (a === "choose") await lbAct({action: "choose", direction: v.direction});
  else if (a === "combine") { const j = await lbAct({action: "combine", take: LB.take}); if (!j.failed) LB.take = {}; }
  else if (a === "critique") await lbAct({action: "critique", direction: v.direction});
  else if (a === "accept" || a === "reword" || a === "reject") {
    const p = d.proposal || {};
    const j = await lbAct(a === "reject" ? {action: a} : {action: a, prompt: LB.prop.prompt ?? p.prompt, change: LB.prop.change ?? p.change});
    if (!j.failed) LB.prop = {};
  } else if (a === "test") await lbAct({action: a});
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
    const j = await lbAct({action: "style", picture: Number(v.id), style: box.value, ...lbNotesOf(v.id)});
    if (!j.failed) { delete LB.styles[v.id]; delete LB.notes[v.id]; LB.said = {refs: "Words and notes saved."}; }
  } else if (a === "note" || a === "unref") {
    const j = await lbAct({action: "reference", picture: Number(v.id), ...lbNotesOf(v.id), remove: a === "unref"});
    if (!j.failed) { delete LB.notes[v.id]; LB.said = {refs: a === "unref" ? "Removed." : "Notes saved."}; }
  } else if (a === "reread") {
    await lbAct({action: "reread", picture: Number(v.id)});
  } else if (a === "lock") {
    const j = await lbAct(v.keep ? {action: "lock", keep: v.keep} : {action: "lock"});
    LB.lockError = j.failed || "";
    LB.result = j.failed ? null : j;
    lbDraw();
  }
  b.disabled = false;
  if (LB.sending) { await lbLoad(); LB.sending = ""; lbDraw(); }
}

async function lbChosen(e) {
  const input = e.target;
  if (input.type !== "file" || !input.files.length) return;
  const files = [...input.files];
  if (input.id === "lbAdd") {
    input.value = "";
    return lbAddFiles(files);
  } else if (input.dataset.instead) {
    await lbPost("/api/plan/pictures/upload", {stage: "look", subject: input.dataset.subject, id: Number(input.dataset.instead), data: await lbFile(files[0])});
  }
  input.value = "";
}

// Several reference pictures, one after another, saying how far it has got. A file that is not a picture, or
// that AOS refuses, is skipped and the rest still go.
async function lbAddFiles(files) {
  const pics = [...files].filter(f => /^image\/(png|jpeg|webp)$/.test(f.type));
  const skipped = files.length - pics.length;
  let added = 0;
  for (const [i, f] of pics.entries()) {
    LB.adding = {at: i + 1, of: pics.length};
    lbDraw();
    const j = await lbAct({action: "reference", data: await lbFile(f), name: f.name});
    if (!j.failed) added++;
  }
  LB.adding = null;
  LB.said = {refs: `Added ${added} picture${added === 1 ? "" : "s"}.` + (skipped ? ` ${skipped} file${skipped === 1 ? " was" : "s were"} not PNG, JPEG or WEBP.` : "")
    + (added < pics.length ? ` ${pics.length - added} could not be added.` : "")};
  lbDraw();
  return added;
}

// A reference picture's take and ignore notes as the owner has them now: what is typed, else what is saved.
function lbNotesOf(id) {
  const r = ((LB.data && LB.data.refs) || []).find(x => String(x.id) === String(id)) || {}, draft = LB.notes[id] || {};
  return {take: draft.take ?? r.take ?? "", ignore: draft.ignore ?? r.ignore ?? ""};
}

// Notes save themselves when the owner leaves the field, so a redraw, Back or a step jump never loses them.
async function lbNoteLeft(e) {
  const t = e.target;
  if (!t.dataset || !t.dataset.note || !LB.notes[t.dataset.ref]) return;
  const id = t.dataset.ref, sent = {...LB.notes[id]};
  const j = await lbAct({action: "reference", picture: Number(id), ...lbNotesOf(id)});
  if (!j.failed && JSON.stringify(LB.notes[id]) === JSON.stringify(sent)) { delete LB.notes[id]; LB.said = {refs: "Notes saved."}; }
}

function lbTyped(e) {
  const t = e.target;
  if (t.dataset.style) LB.styles[t.dataset.style] = t.value;   // kept while the board is drawn anew
  if (t.dataset.note) (LB.notes[t.dataset.ref] = LB.notes[t.dataset.ref] || {})[t.dataset.note] = t.value;
  if ((t.id === "lbChange" || t.id === "lbPrompt") && LB.data && LB.data.proposal) {
    LB.prop.of = LB.data.proposal.subject + "|" + LB.data.proposal.problem;
    LB.prop[t.id === "lbChange" ? "change" : "prompt"] = t.value;
  }
  if (t.id === "lbSay") LB.told = t.value;
  if (t.dataset.ask) LB.asks[t.dataset.ask] = t.value;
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
                     result: null, lockError: "", big: null, at: 0, width: 0, said: {}, scrollY: window.scrollY,
                     picks: null, picksKey: "", sending: "", told: "", asks: {}, here: "", more: {}, combining: false, adding: null,
                     notes: {}, prop: {}});
  LB.images.clear();
  let root = $("#lbRoot");
  if (!root) {
    root = document.createElement("div");
    root.id = "lbRoot";
    root.setAttribute("role", "region");
    root.setAttribute("aria-label", "Look board");
    root.innerHTML = `<div class="lbHead"><h1>Set the look</h1>${lbBtn("Close", "close")}</div>`
      + LB_PARTS_ALL.map(id => `<div id="${id}"></div>`).join("");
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
    root.addEventListener("change", lbNoteLeft);
    root.addEventListener("input", lbTyped);
    // Pictures dropped anywhere on the References step are added, as many as are dropped.
    root.addEventListener("dragover", e => {
      if (!LB.data || lbHere(LB.data) !== "refs" || !e.dataTransfer || ![...e.dataTransfer.types].includes("Files")) return;
      e.preventDefault();
      root.classList.add("lbDropping");
    });
    root.addEventListener("dragleave", e => { if (e.target === root || !root.contains(e.relatedTarget)) root.classList.remove("lbDropping"); });
    root.addEventListener("drop", e => {
      root.classList.remove("lbDropping");
      if (!LB.data || lbHere(LB.data) !== "refs" || !e.dataTransfer || !e.dataTransfer.files.length) return;
      e.preventDefault();
      lbAddFiles(e.dataTransfer.files);
    });
    root.addEventListener("toggle", e => { if (e.target.dataset && e.target.dataset.more) { LB.more[e.target.dataset.more] = e.target.open; lbGrow(); } }, true);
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
