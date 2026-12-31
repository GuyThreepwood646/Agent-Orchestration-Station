// The 3D part of the review tab: one WebGL canvas showing one model, or two side by side with one camera.
// An ES module, loaded only when the tab is first opened. three.js is served from /static/vendor/three/.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const PERSON_M = 1.8;
const INSIDE = 0xff2bd6;                      // back faces: a colour no game palette is likely to hold

// Words such as "warm low sun" or "cool teal" (style.json lighting), or a hex colour in them.
const TONES = [["teal", 0x67bdb3], ["moon", 0x9fb4e8], ["blue", 0x86a8ff], ["orange", 0xffa14d], ["amber", 0xffbf5e],
               ["pink", 0xff9fc0], ["green", 0x9fd09a], ["purple", 0xb59cf0], ["warm", 0xffc98f], ["cool", 0x9fc3ff]];
function tone(words, fallback) {
  const s = String(words || "").toLowerCase(), hex = s.match(/#[0-9a-f]{6}\b/);
  if (hex) return new THREE.Color(hex[0]);
  const t = TONES.find(([w]) => s.includes(w));
  return new THREE.Color(t ? t[1] : fallback);
}

function lights(preset, lighting) {
  let sky = 0xffffff, ground = 0x777777, amb = 1.2, key = new THREE.Color(0xffffff), keyI = 2.2,
      fill = new THREE.Color(0xffffff), fillI = 0.8, up = 45, back = 0x8a8f96;
  if (preset === "night") {
    sky = 0x7d91d6; ground = 0x2a3046; amb = 1.9; key.set(0xaebfee); keyI = 1.5; fill.set(0xffb066); fillI = 0.9; back = 0x10131c;
  } else if (preset === "game") {
    const l = lighting || {}, words = String(l.key || "").toLowerCase();
    key = tone(l.key, 0xfff4e6); fill = tone(l.fill, 0xdbe6ff);
    up = words.includes("low") ? 18 : words.includes("high") || words.includes("noon") ? 70 : 45;
    sky = fill.getHex(); ground = 0x4d4a46; amb = 0.9; keyI = 2.4; fillI = 0.7; back = 0x767c84;
  }
  const g = new THREE.Group(), rad = up * Math.PI / 180;
  g.add(new THREE.HemisphereLight(sky, ground, amb));
  const k = new THREE.DirectionalLight(key, keyI);
  k.position.set(Math.cos(rad) * 0.7, Math.sin(rad), Math.cos(rad) * 0.7).multiplyScalar(10);
  const f = new THREE.DirectionalLight(fill, fillI);
  f.position.set(-7, 3, -4);
  g.add(k, f);
  return {group: g, back};
}

function person() {
  const g = new THREE.Group(), mat = new THREE.MeshStandardMaterial({color: 0x6f86a8, roughness: 0.9});
  const part = (geo, x, y) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, 0); g.add(m); };
  part(new THREE.SphereGeometry(0.12, 24, 16), 0, PERSON_M - 0.12);
  part(new THREE.CapsuleGeometry(0.17, 0.42, 6, 16), 0, 1.18);
  for (const x of [-0.1, 0.1]) part(new THREE.CapsuleGeometry(0.075, 0.67, 4, 12), x, 0.41);
  return g;
}

function dispose(root) {
  root.traverse(o => {
    if (o.geometry) o.geometry.dispose();
    for (const m of [].concat(o.material || [])) {
      for (const v of Object.values(m)) if (v && v.isTexture) v.dispose();
      m.dispose();
    }
  });
}

export function createStage(canvas, onTap) {
  const renderer = new THREE.WebGLRenderer({canvas, antialias: true, preserveDrawingBuffer: true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  const camera = new THREE.PerspectiveCamera(40, 1, 0.01, 2000);
  const controls = new OrbitControls(camera, canvas);
  const loader = new GLTFLoader();
  const marker = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12),
                                new THREE.MeshBasicMaterial({color: 0xff9d00, depthTest: false, transparent: true}));
  marker.renderOrder = 10; marker.visible = false;
  let panes = [], box = new THREE.Box3(), size = 1, dirty = true, ticket = 0;
  const opt = {preset: "studio", lighting: null, wire: false, inside: false, person: false};
  const draw = () => { dirty = true; };
  controls.addEventListener("change", draw);

  function makePane(model) {
    const scene = new THREE.Scene(), meshes = [];
    scene.add(model);
    model.traverse(o => { if (o.isMesh) meshes.push(o); });
    for (const m of meshes) {
      // Own materials per mesh, so that painting or wireframing one part leaves the others alone.
      m.material = Array.isArray(m.material) ? m.material.map(x => x.clone()) : m.material.clone();
      m.userData.sides = [].concat(m.material).map(x => x.side);
      const shell = m.clone(false);
      shell.material = new THREE.MeshBasicMaterial({color: INSIDE, side: THREE.BackSide});
      shell.userData = {shell: true};
      m.parent.add(shell);
      m.userData.shell = shell;
    }
    const bounds = new THREE.Box3().setFromObject(model), man = person();
    man.position.set(bounds.max.x + 0.45, bounds.min.y, (bounds.min.z + bounds.max.z) / 2);
    scene.add(man);
    return {scene, model, meshes, man, bounds, light: null};
  }

  function apply() {
    for (const p of panes) {
      if (p.light) p.scene.remove(p.light);
      const l = lights(opt.preset, opt.lighting);
      p.light = l.group;
      p.scene.add(l.group);
      p.scene.background = new THREE.Color(l.back);
      p.man.visible = opt.person;
      for (const m of p.meshes) {
        [].concat(m.material).forEach((x, i) => { x.wireframe = opt.wire; x.side = opt.inside ? THREE.FrontSide : m.userData.sides[i]; x.needsUpdate = true; });
        m.userData.shell.visible = opt.inside;
      }
    }
    draw();
  }

  function setMarker(point) {
    marker.visible = !!point;
    if (point && panes[0]) { panes[0].scene.add(marker); marker.position.fromArray(point); marker.scale.setScalar(size * 0.015); }
    draw();
  }

  // aspect: of the canvas the view was saved on. On a narrower one, step back so that the same things show.
  function look(position, target, aspect) {
    controls.target.fromArray(target);
    camera.position.fromArray(position).sub(controls.target)
      .multiplyScalar(Math.max(1, (aspect || 0) / camera.aspect)).add(controls.target);
    controls.update();
    draw();
  }

  // Front is +Z, as glTF has it; the model's own left is then +X.
  const DIRS = {three: [0.6, 0.45, 1], front: [0, 0, 1], back: [0, 0, -1], left: [1, 0, 0], right: [-1, 0, 0], top: [0, 1, 0.001]};
  // Far enough along dir to see the whole model, and the person beside it when they are shown.
  function fit(dir) {
    const all = box.clone();
    if (opt.person) panes.forEach(p => all.union(new THREE.Box3().setFromObject(p.man)));
    const c = all.getCenter(new THREE.Vector3()), across = all.getSize(new THREE.Vector3()).length();
    const half = Math.tan(camera.fov * Math.PI / 360), far = across / 2 / half / Math.min(1, camera.aspect) * 1.15;
    look(dir.normalize().multiplyScalar(far).add(c).toArray(), c.toArray());
  }
  const view = name => fit(new THREE.Vector3(...DIRS[name]));
  const refit = () => fit(camera.position.clone().sub(controls.target));

  // What the player sees, from style.json camera {kind, distance_m, pitch_deg}.
  function playerView(cam) {
    const c = box.getCenter(new THREE.Vector3());
    const d = Number(cam.distance_m) || (cam.kind === "first-person" ? 2 : 5);
    const p = (Number(cam.pitch_deg) || 0) * Math.PI / 180;
    const target = [c.x, c.y, c.z];
    let pos = [c.x, c.y + Math.sin(p) * d, c.z + Math.cos(p) * d];
    if (cam.kind === "first-person") pos = [c.x, box.min.y + 1.65, c.z + d];
    camera.fov = 60; camera.updateProjectionMatrix();
    look(pos, target);
  }

  // Load one or two GLBs (ArrayBuffers). keepView: the same asset again, so the camera stays put.
  async function show(buffers, keepView) {
    const mine = ++ticket;
    const models = await Promise.all(buffers.map(b => loader.parseAsync(b, "")));
    if (mine !== ticket) return false;
    const count = panes.length;
    setMarker(null);
    panes.forEach(p => dispose(p.scene));
    panes = models.map(g => makePane(g.scene));
    box = panes.reduce((all, p) => all.union(p.bounds), new THREE.Box3());
    size = Math.max(box.getSize(new THREE.Vector3()).length(), 0.05);
    camera.near = size / 200; camera.far = size * 100 + 50;
    resize();
    apply();
    if (!keepView) { camera.fov = 40; camera.updateProjectionMatrix(); view("three"); }
    else if (count !== panes.length) refit();          // each side is narrower, or wider again
    return true;
  }

  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    const two = panes.length > 1, stacked = two && w < h;
    canvas.parentElement.dataset.split = !two ? "" : stacked ? "column" : "row";     // places the version labels
    camera.aspect = (two && !stacked ? w / 2 : w) / (stacked ? h / 2 : h);
    camera.updateProjectionMatrix();
    draw();
  }
  new ResizeObserver(resize).observe(canvas);

  function frame() {
    requestAnimationFrame(frame);
    if (!dirty || !panes.length || !canvas.clientWidth) return;
    dirty = false;
    const w = canvas.clientWidth, h = canvas.clientHeight, two = panes.length > 1, stacked = two && w < h;
    renderer.setScissorTest(two);
    panes.forEach((p, i) => {
      const r = !two ? [0, 0, w, h] : stacked ? [0, i ? 0 : h / 2, w, h / 2] : [i * w / 2, 0, w / 2, h];
      renderer.setViewport(...r);
      renderer.setScissor(...r);
      renderer.render(p.scene, camera);
    });
  }
  frame();

  // A tap, not a drag: the part and the spot under it, in the first pane only.
  let down = null;
  canvas.addEventListener("pointerdown", e => { down = [e.clientX, e.clientY]; });
  canvas.addEventListener("pointerup", e => {
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6 || panes.length !== 1) return;
    const r = canvas.getBoundingClientRect(), ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2), camera);
    const hit = ray.intersectObjects(panes[0].meshes, false)[0];
    if (hit) onTap(hit.object, hit.point.toArray().map(n => +n.toFixed(4)));
  });

  return {
    show, view, playerView, setMarker, look,
    set(changes) {
      const person = opt.person;
      Object.assign(opt, changes);
      apply();
      if (opt.person !== person && panes.length) refit();
    },
    cameraView: () => ({position: camera.position.toArray().map(n => +n.toFixed(4)),
                        target: controls.target.toArray().map(n => +n.toFixed(4)), aspect: +camera.aspect.toFixed(4)}),
    // A try-on only: nothing is saved, and Reset loads the model's own colours again.
    paint(mesh, hex) {
      for (const m of [].concat(mesh.material)) { m.color.set(hex); m.map = null; m.vertexColors = false; m.needsUpdate = true; }
      draw();
    },
  };
}
