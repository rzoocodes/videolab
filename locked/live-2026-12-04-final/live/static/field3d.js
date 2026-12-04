/* Field view in 3D: low-poly players on a real-looking ground, acting out each ball.
   Same interface as fieldview.js (window.fieldView: caption, colours, state, field, ball).
   World: metres-ish, ground centre (0,0), striker's stumps at z=-10, bowler's at z=+10, camera behind the bowler.
   Shot angles come from the engine: 0 = square leg (screen right), pi/2 = straight (towards camera), pi = point. */
import * as THREE from "/static/three.module.min.js";

const PI = Math.PI, host = document.getElementById("fv");
const rnd = (a, b) => a + Math.random() * (b - a);
const easeIO = t => t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2, easeOut = t => 1 - Math.pow(1 - t, 3), lin = t => t;
const anim = (ms, fn, ease = easeIO) => new Promise(res => { const t0 = performance.now(); const f = now => { const raw = Math.min(1, (now - t0) / ms); fn(ease(raw), raw); raw < 1 ? requestAnimationFrame(f) : res(); }; requestAnimationFrame(f); });
const wait = ms => new Promise(r => setTimeout(r, ms));

/* ---------- renderer, camera, light */
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(1.5, devicePixelRatio || 1));
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
host.style.position = "relative";
renderer.domElement.style.cssText = "position:absolute;inset:0;width:100%;height:100%;border-radius:16px";
host.appendChild(renderer.domElement);
const overlay = document.createElement("div"); overlay.style.cssText = "position:absolute;inset:0;pointer-events:none;overflow:hidden"; host.appendChild(overlay);

const scene = new THREE.Scene();
scene.background = new THREE.Color("#bcd3ea");
scene.fog = new THREE.Fog("#bcd3ea", 150, 280);
const camera = new THREE.PerspectiveCamera(38, 1, 1, 600);
scene.add(new THREE.HemisphereLight("#ffffff", "#3f6b47", 1.15));
const sun = new THREE.DirectionalLight("#fff6e0", 2.1);
sun.position.set(-40, 80, 30); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -80, right: 80, top: 80, bottom: -80, near: 10, far: 240 });
scene.add(sun);

function resize() { const w = host.clientWidth || 880, h = host.clientHeight || 690; renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); }
new ResizeObserver(resize).observe(host); resize();

/* ---------- ground */
const R = 65, SZ = -10;                                   // boundary radius; striker's stumps
function grassTex() {
  const c = document.createElement("canvas"); c.width = c.height = 1024; const g = c.getContext("2d");
  for (let i = 0; i < 16; i++) { g.fillStyle = i % 2 ? "#3c9a5c" : "#358f55"; g.fillRect(i * 64, 0, 64, 1024); }
  const v = g.createRadialGradient(512, 512, 200, 512, 512, 512); v.addColorStop(0, "rgba(255,255,255,0)"); v.addColorStop(1, "rgba(0,40,10,.18)");
  g.fillStyle = v; g.fillRect(0, 0, 1024, 1024);
  g.strokeStyle = "rgba(255,255,255,.5)"; g.lineWidth = 3; g.setLineDash([18, 16]);
  g.beginPath(); g.arc(512, 512 + 512 * (-SZ / 2) / R * 0, 512 * 30 / R, 0, PI * 2); g.stroke();
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t;
}
const lambert = c => new THREE.MeshLambertMaterial({ color: c });
const field = new THREE.Mesh(new THREE.CircleGeometry(R, 96), new THREE.MeshLambertMaterial({ map: grassTex() }));
field.rotation.x = -PI / 2; field.receiveShadow = true; scene.add(field);
const outer = new THREE.Mesh(new THREE.RingGeometry(R, R + 7, 96), lambert("#2c7347"));
outer.rotation.x = -PI / 2; outer.position.y = -.01; outer.receiveShadow = true; scene.add(outer);
const ropeMat = lambert("#ffffff");
const rope = new THREE.Mesh(new THREE.TorusGeometry(R, .4, 8, 160), ropeMat); rope.rotation.x = PI / 2; rope.position.y = .3; scene.add(rope);
function crowdTex() {
  const c = document.createElement("canvas"); c.width = 2048; c.height = 160; const g = c.getContext("2d");
  g.fillStyle = "#7c8ba1"; g.fillRect(0, 0, 2048, 160);
  for (let r = 0; r < 6; r++) { g.fillStyle = r % 2 ? "#6b7a90" : "#75849a"; g.fillRect(0, r * 27, 2048, 2); }
  const cols = ["#e2e8f0", "#f59e0b", "#3b82f6", "#facc15", "#ef4444", "#94a3b8", "#166534", "#f8fafc", "#22c55e"];
  for (let i = 0; i < 6000; i++) { g.fillStyle = cols[(Math.random() * cols.length) | 0]; g.globalAlpha = .75; g.fillRect(Math.random() * 2048, Math.random() * 160, 2, 3); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = THREE.RepeatWrapping; t.repeat.x = 3; return t;
}
const stands = new THREE.Mesh(new THREE.CylinderGeometry(R + 26, R + 8, 14, 96, 1, true), new THREE.MeshLambertMaterial({ map: crowdTex(), side: THREE.BackSide }));
stands.position.y = 6; scene.add(stands);
const pitch = new THREE.Mesh(new THREE.PlaneGeometry(3.2, 22), lambert("#d8bd88"));
pitch.rotation.x = -PI / 2; pitch.position.set(0, .02, 0); pitch.receiveShadow = true; scene.add(pitch);
for (const z of [-8.8, 8.8]) { const l = new THREE.Mesh(new THREE.PlaneGeometry(3.6, .12), new THREE.MeshBasicMaterial({ color: "#fff" })); l.rotation.x = -PI / 2; l.position.set(0, .03, z); scene.add(l); }
function stumpSet(z) {
  const g = new THREE.Group(); g.position.z = z; scene.add(g); g.pieces = [];
  for (const x of [-.22, 0, .22]) { const s = new THREE.Mesh(new THREE.CylinderGeometry(.06, .06, 1.6, 8), lambert("#f5ecd0")); s.position.set(x, .8, 0); s.castShadow = true; g.add(s); g.pieces.push(s); }
  for (const x of [-.11, .11]) { const b = new THREE.Mesh(new THREE.BoxGeometry(.24, .05, .05), lambert("#f5ecd0")); b.position.set(x, 1.63, 0); g.add(b); g.pieces.push(b); }
  g.pieces.forEach(p => { p.home = p.position.clone(); p.homeR = p.rotation.clone(); });
  return g;
}
const stumpsFar = stumpSet(SZ), stumpsNear = stumpSet(-SZ);

/* ---------- people: low-poly bodies with jointed limbs */
const SKIN = ["#c68a5e", "#e0ac83", "#8d5a3b", "#a8714d"].map(lambert);
const TEAM = { bat: { shirt: lambert("#facc15"), trousers: lambert("#ca9a0c"), accent: lambert("#166534") },
               bowl: { shirt: lambert("#1e3a8a"), trousers: lambert("#172e6e"), accent: lambert("#dc2626") } };
const WHITE = lambert("#f8fafc"), DARK = lambert("#111827"), BAT = lambert("#e3c18c"), SHOE = lambert("#f1f5f9"), GRILLE = lambert("#cbd5e1");
function limb(len, rad, m) {
  const pivot = new THREE.Group(), mesh = new THREE.Mesh(new THREE.CapsuleGeometry(rad, len - rad * 2, 4, 8), m);
  mesh.position.y = -len / 2; mesh.castShadow = true; pivot.add(mesh); return pivot;
}
function person({ team, skin, umpire = false, helmet = false, bat = false, pads = false, gloves = false }) {
  const T = umpire ? { shirt: WHITE, trousers: DARK, accent: DARK } : TEAM[team];
  const p = new THREE.Group(), body = new THREE.Group(); p.add(body); body.position.y = 1.0;
  p.legs = [-.13, .13].map(x => { const hip = limb(.48, .1, T.trousers); hip.position.set(x, 0, 0); const knee = limb(.5, .085, pads ? WHITE : T.trousers); knee.position.y = -.48; hip.add(knee); hip.knee = knee;
    const shoe = new THREE.Mesh(new THREE.BoxGeometry(.13, .08, .26), SHOE); shoe.position.set(0, -.5, .05); knee.add(shoe); body.add(hip); return hip; });
  if (pads) p.legs.forEach(h => { const pad = new THREE.Mesh(new THREE.BoxGeometry(.2, .55, .12), WHITE); pad.position.set(0, -.26, .08); h.knee.add(pad); });
  const torso = new THREE.Mesh(new THREE.CapsuleGeometry(.2, .42, 4, 10), T.shirt); torso.position.y = .42; torso.scale.set(1.15, 1, .75); body.add(torso);
  const trim = new THREE.Mesh(new THREE.TorusGeometry(.13, .035, 6, 16), T.accent); trim.rotation.x = PI / 2; trim.position.y = .78; body.add(trim);
  const head = new THREE.Mesh(new THREE.SphereGeometry(.15, 14, 12), skin); head.position.y = .97; body.add(head);
  if (helmet) { const h = new THREE.Mesh(new THREE.SphereGeometry(.18, 14, 10, 0, PI * 2, 0, PI * .6), T.accent); h.position.y = 1.0; body.add(h);
    const g = new THREE.Mesh(new THREE.TorusGeometry(.13, .015, 4, 12, PI), GRILLE); g.position.set(0, .94, .1); g.rotation.set(.3, 0, PI); body.add(g); }
  else if (umpire) { const brim = new THREE.Mesh(new THREE.CylinderGeometry(.27, .27, .02, 16), WHITE); brim.position.y = 1.07; body.add(brim); const top = new THREE.Mesh(new THREE.CylinderGeometry(.14, .16, .14, 14), WHITE); top.position.y = 1.14; body.add(top); }
  else { const c = new THREE.Mesh(new THREE.SphereGeometry(.16, 14, 8, 0, PI * 2, 0, PI / 2), T.accent); c.position.y = 1.0; body.add(c);
    const pk = new THREE.Mesh(new THREE.BoxGeometry(.2, .02, .16), T.accent); pk.position.set(0, 1.0, .17); body.add(pk); }
  p.arms = [-.27, .27].map(x => { const sh = limb(.36, .065, T.shirt); sh.position.set(x, .74, 0); const el = limb(.34, .055, skin); el.position.y = -.36; sh.add(el); sh.elbow = el;
    if (gloves) { const gl = new THREE.Mesh(new THREE.SphereGeometry(.08, 8, 6), WHITE); gl.position.y = -.36; el.add(gl); }
    body.add(sh); return sh; });
  if (bat) { const b = new THREE.Group(); const blade = new THREE.Mesh(new THREE.BoxGeometry(.11, .55, .05), BAT); blade.position.y = -.45;
    const handle = new THREE.Mesh(new THREE.CylinderGeometry(.02, .02, .3, 6), DARK); handle.position.y = -.08; b.add(blade, handle); p.arms[1].elbow.add(b); b.position.y = -.34; p.bat = b; }
  p.body = body; p.scale.setScalar(2.4);
  p.traverse(o => { if (o.isMesh) o.castShadow = true; });
  p.phase = Math.random() * 6;
  scene.add(p); return p;
}

/* ---------- poses: joint angles, blended over time */
const KEYS = ["by", "bx", "bry", "bz", "l0x", "l0z", "k0", "l1x", "l1z", "k1", "a0x", "a0z", "e0", "a1x", "a1z", "e1"];
function getJ(p) { const b = p.body, [L, Rr] = p.legs, [a, c] = p.arms;
  return { by: b.position.y, bx: b.rotation.x, bry: b.rotation.y, bz: b.rotation.z, l0x: L.rotation.x, l0z: L.rotation.z, k0: L.knee.rotation.x, l1x: Rr.rotation.x, l1z: Rr.rotation.z, k1: Rr.knee.rotation.x,
           a0x: a.rotation.x, a0z: a.rotation.z, e0: a.elbow.rotation.x, a1x: c.rotation.x, a1z: c.rotation.z, e1: c.elbow.rotation.x }; }
function setJ(p, j) { const b = p.body, [L, Rr] = p.legs, [a, c] = p.arms;
  b.position.y = j.by; b.rotation.x = j.bx; b.rotation.y = j.bry; b.rotation.z = j.bz; L.rotation.x = j.l0x; L.rotation.z = j.l0z; L.knee.rotation.x = j.k0;
  Rr.rotation.x = j.l1x; Rr.rotation.z = j.l1z; Rr.knee.rotation.x = j.k1; a.rotation.x = j.a0x; a.rotation.z = j.a0z; a.elbow.rotation.x = j.e0; c.rotation.x = j.a1x; c.rotation.z = j.a1z; c.elbow.rotation.x = j.e1; }
const BASE = { by: 1, bx: 0, bry: 0, bz: 0, l0x: 0, l0z: 0, k0: 0, l1x: 0, l1z: 0, k1: 0, a0x: 0, a0z: -.08, e0: 0, a1x: 0, a1z: .08, e1: 0 };
const POSE = {
  stand: {},
  ready: { by: .9, bx: .25, l0x: -.35, l1x: -.35, k0: .7, k1: .7, l0z: .14, l1z: -.14, a0x: -.7, a1x: -.7, e0: -.6, e1: -.6 },
  keeper: { by: .6, bx: .3, l0x: -1.1, l1x: -1.1, k0: 1.9, k1: 1.9, l0z: .4, l1z: -.4, a0x: -1.3, a1x: -1.3, a0z: -.15, a1z: .15 },
  stance: { by: .94, bx: .15, l0z: .12, l1z: -.12, k0: .3, k1: .3, a0x: -.55, a1x: -.55, a0z: .35, a1z: -.05, e1: -.3 },
  backlift: { by: .94, bx: .1, l0z: .12, l1z: -.12, k0: .3, k1: .3, a0x: -2.2, a1x: -2.3, a0z: .4, a1z: .1, e0: -.4, e1: -.5 },
  drive: { by: .9, bx: .35, l0x: -.6, k0: .5, l1x: .3, k1: .3, a0x: -1.2, a1x: -1.1, a0z: .1, a1z: -.1, e0: -.2, e1: -.2 },
  follow: { by: .95, bx: .1, l0x: -.4, k0: .3, l1x: .2, a0x: -2.7, a1x: -2.8, a0z: -.2, a1z: -.4, e0: -.8, e1: -.9 },
  defend: { by: .9, bx: .4, l0x: -.55, k0: .6, l1x: .15, k1: .2, a0x: -.9, a1x: -.8, e0: -.5, e1: -.4 },
  leave: { by: .96, bx: -.05, l0z: .1, l1z: -.1, a0x: -2.9, a1x: -2.9, e0: -.3, e1: -.3 },
  run: {},
  bowl1: { bx: -.15, a1x: -1.0, a0x: -2.6, a0z: -.2, l0x: -.8, k0: .6 },
  release: { bx: .45, a1x: -3.6, a0x: .3, l0x: -.5, k0: .2, l1x: .6, k1: .8 },
  pickup: { by: .7, bx: 1.0, l0x: -.9, k0: 1.3, l1x: .2, k1: .6, a1x: -1.4, a0x: -.9, e1: -.2 },
  throw: { by: .95, bx: -.1, a1x: -2.6, a1z: .6, e1: -1.4, a0x: -1.3, a0z: -.5, l0x: -.5, l1x: .4 },
  catch: { by: 1, bx: -.15, a0x: -2.9, a1x: -2.9, a0z: .15, a1z: -.15, e0: -.2, e1: -.2 },
  celebrate: { by: 1.05, bx: -.15, a0x: -3.0, a1x: -3.0, a0z: -.4, a1z: .4, l0x: -.2, k0: .4 },
  appeal: { by: 1.0, bx: -.3, a0x: -2.8, a1x: -2.8, a0z: -.3, a1z: .3, l0x: -.4, k0: .3 },
  finger: { a1x: -3.0, e1: 0 },
  wide: { a0z: -1.55, a1z: 1.55 },
  sad: { bx: .45, a0x: .1, a1x: .1, a0z: -.05, a1z: .05 },
  dive: { by: .45, bz: 1.35, bx: .2, a0x: -2.8, a1x: -2.8, l0x: .2, l1x: -.2, k0: .3, k1: .2 },
};
const pose = (name, extra = {}) => ({ ...BASE, ...POSE[name], ...extra });
function toPose(p, name, ms = 250, extra = {}) { const a = getJ(p), b = pose(name, extra); p.posing = (p.posing || 0) + 1; const id = p.posing;
  return anim(ms, t => { if (p.posing !== id) return; const j = {}; for (const k of KEYS) j[k] = a[k] + (b[k] - a[k]) * t; setJ(p, j); }); }
function runFrame(p, t, speed = 1, lean = .18) {
  const s = Math.sin(t * 9 * speed), c = Math.cos(t * 9 * speed), j = getJ(p);
  Object.assign(j, { l0x: s * .8, l1x: -s * .8, k0: Math.max(0, -c) * 1.2 + .2, k1: Math.max(0, c) * 1.2 + .2, a0x: -s * .7, a1x: s * .7, e0: -.9, e1: -.9, by: 1 + Math.abs(s) * .06, bx: lean, bz: 0, l0z: 0, l1z: 0 });
  setJ(p, j);
}
// move along the ground, running (or walking), facing the way they go; then settle into a pose
function moveTo(p, x, z, ms, { speed = 1, then = "ready", face = null, ease = easeIO, lean } = {}) {
  const x0 = p.position.x, z0 = p.position.z, d = Math.hypot(x - x0, z - z0);
  p.posing = (p.posing || 0) + 1; const id = p.posing;
  if (d > .3) p.rotation.y = Math.atan2(x - x0, z - z0);
  const t0 = performance.now() / 1000;
  return anim(ms, t => { p.position.x = x0 + (x - x0) * t; p.position.z = z0 + (z - z0) * t; if (p.posing === id && d > .3) runFrame(p, performance.now() / 1000 - t0, speed, lean ?? (speed < .6 ? .05 : .18)); }, ease)
    .then(() => { if (face) faceTo(p, ...face); return then && p.posing === id ? toPose(p, then, 220) : null; });
}
const faceTo = (p, x, z) => { p.rotation.y = Math.atan2(x - p.position.x, z - p.position.z); };

/* ---------- the cast */
const S = { x: .6, z: -9.3 }, NONS = { x: -3.2, z: 9.4 }, UMP = { x: -3.4, z: 12.2 }, KEEP = { x: .2, z: -15 };
const BOWLER_HOME = { x: 3.2, z: 25 };
const at = (a, r) => [S.x + r * Math.cos(a), SZ + r * Math.sin(a)];
function ropeDist(a) { const ux = Math.cos(a), uz = Math.sin(a), b = ux * S.x + uz * SZ, c = S.x * S.x + SZ * SZ - R * R; return -b + Math.sqrt(b * b - c); }
const RING = { point: 25, backpoint: 25, cover: 28.5, extracover: 30, midoff: 31.5, midon: 31.5, midwicket: 28, squareleg: 25, backsquare: 24.5, shortfine: 19.5, shortthird: 20.5 };
const CLOSE = { slip1: 9.5, slip2: 11, gully: 14, shortleg: 7.5, sillypoint: 7.5, legslip: 9.5 };
function spotXZ(sp, mirror) { const a = mirror ? PI - sp.angle : sp.angle;
  const r = sp.kind === "deep" ? ropeDist(a) - 4.5 : sp.kind === "close" ? (CLOSE[sp.key] || 10) : (RING[sp.key] || 27); return at(a, r); }
const DEFAULT = [["point", PI + .05, "ring"], ["cover", PI - .55, "ring"], ["midoff", PI / 2 + .35, "ring"], ["midon", PI / 2 - .35, "ring"],
  ["midwicket", .45, "ring"], ["squareleg", -.15, "ring"], ["fineleg", -PI / 2 + .45, "deep"], ["thirdman", PI + .95, "deep"],
  ["deepmid", .45, "deep"]].map(([key, angle, kind]) => ({ key, angle, kind }));

const keeper = person({ team: "bowl", skin: SKIN[1], gloves: true, pads: true });
const FIELDERS = DEFAULT.map((sp, i) => { const f = person({ team: "bowl", skin: SKIN[i % 4] }); const [x, z] = spotXZ(sp, false); f.position.set(x, 0, z); f._spot = sp; return f; });
const bowler = person({ team: "bowl", skin: SKIN[2] });
const striker = person({ team: "bat", skin: SKIN[3], helmet: true, bat: true, pads: true, gloves: true });
const nonstriker = person({ team: "bat", skin: SKIN[0], helmet: true, bat: true, pads: true, gloves: true });
const umpire = person({ team: null, skin: SKIN[2], umpire: true });
let F = { keeper }; FIELDERS.forEach(f => { F[f._spot.key] = f; });
let SPOTS = { keeper: [KEEP.x, KEEP.z] }; FIELDERS.forEach(f => { SPOTS[f._spot.key] = [f.position.x, f.position.z]; });
const fieldTeam = [keeper, ...FIELDERS, bowler];

let lefty = false;
function home(instant = false) {
  const tasks = [];
  const place = (p, x, z, then, look) => { if (instant) { p.position.set(x, 0, z); setJ(p, pose(then)); if (look) faceTo(p, ...look); } else tasks.push(moveTo(p, x, z, 1300, { speed: .5, then, face: look })); };
  place(keeper, KEEP.x, KEEP.z, "keeper", [0, 10]);
  for (const k in SPOTS) if (k !== "keeper" && F[k]) place(F[k], ...SPOTS[k], "ready", [S.x, SZ]);
  place(bowler, BOWLER_HOME.x, BOWLER_HOME.z, "stand", [0, SZ]);
  place(striker, lefty ? -S.x : S.x, S.z, "stance", null);
  place(nonstriker, NONS.x, NONS.z, "stand", [0, SZ]);
  place(umpire, UMP.x, UMP.z, "stand", [0, SZ]);
  return Promise.all(tasks).then(() => { striker.rotation.y = 0; setJ(striker, pose("stance", { bry: lefty ? PI / 2 : -PI / 2 })); });
}
home(true);

/* ---------- ball and trail */
const ball = new THREE.Mesh(new THREE.SphereGeometry(.32, 14, 12), new THREE.MeshLambertMaterial({ color: "#e11d48", emissive: "#550010" }));
ball.castShadow = true; ball.visible = false; scene.add(ball);
const TRAIL_N = 48, trailPos = new Float32Array(TRAIL_N * 3);
const trailGeo = new THREE.BufferGeometry(); trailGeo.setAttribute("position", new THREE.BufferAttribute(trailPos, 3)); trailGeo.setDrawRange(0, 0);
const trailMat = new THREE.LineBasicMaterial({ color: "#fde047", transparent: true, opacity: .85 });
const trail = new THREE.Line(trailGeo, trailMat); scene.add(trail);
let trailPts = [], trailOn = false;
function setBall(x, y, z) { ball.visible = true; ball.position.set(x, y, z); if (trailOn) { trailPts.push(x, y, z); if (trailPts.length > TRAIL_N * 3) trailPts.splice(0, 3); trailPos.set(trailPts); trailGeo.setDrawRange(0, trailPts.length / 3); trailGeo.attributes.position.needsUpdate = true; } }
function clearTrail() { trailPts = []; trailGeo.setDrawRange(0, 0); }
// ball from a to b ([x,y,z]); peak = extra height at the middle; bounces = little hops for a ball along the ground
function fly(a, b, ms, peak = 0, ease = lin, bounces = 0) {
  return anim(ms, (t, raw) => {
    let y = a[1] + (b[1] - a[1]) * t + peak * 4 * t * (1 - t);
    if (bounces) y += Math.abs(Math.sin(t * PI * bounces)) * (1 - t) * 1.2;
    setBall(a[0] + (b[0] - a[0]) * t, Math.max(.3, y), a[2] + (b[2] - a[2]) * t);
  }, ease);
}
const bp = () => [ball.position.x, ball.position.y, ball.position.z];

/* ---------- camera director: wide broadcast view, closer for the delivery, then follows the ball */
const WIDE = { pos: new THREE.Vector3(0, 40, 66), look: new THREE.Vector3(0, 0, -6) };
const BOWLCAM = { pos: new THREE.Vector3(2.2, 15, 36), look: new THREE.Vector3(0, 2.2, -8) };
const camPos = WIDE.pos.clone(), camLook = WIDE.look.clone(), goalPos = WIDE.pos.clone(), goalLook = WIDE.look.clone();
let follow = null, camK = .05;
function cam(view, k = .05) { follow = null; goalPos.copy(view.pos); goalLook.copy(view.look); camK = k; }
function followBall(k = .07) { follow = true; camK = k; }
// frame a spot on the ground with the striker's end still in view
function camAt(x, z, k = .05, w = .8, zoom = 1) { follow = null; camK = k;
  const lx = x * w + S.x * (1 - w), lz = z * w + SZ * (1 - w), d = Math.hypot(x - S.x, z - SZ);
  goalLook.set(lx, 1.5, lz); goalPos.set(lx * .6, (17 + d * .32) * zoom, lz + (30 + d * .22) * zoom); }

/* ---------- labels: small dark tags with initials, projected from 3D */
function tag(p, text, colr = "#ffffff") {
  if (!p._tag) { p._tag = document.createElement("div"); p._tag.style.cssText = "position:absolute;transform:translate(-50%,-100%);background:rgba(15,23,42,.86);color:#fff;font:800 19px Inter,sans-serif;padding:3px 10px;border-radius:8px;white-space:nowrap;transition:opacity .2s"; overlay.appendChild(p._tag); }
  p._tag.textContent = text || ""; p._tag.style.color = colr; p._tag.style.display = text ? "block" : "none";
}
const tagged = () => [striker, nonstriker, bowler, keeper, umpire, ...FIELDERS].filter(p => p._tag && p._tag.style.display !== "none");
const v3 = new THREE.Vector3();
function placeTags() {
  const w = renderer.domElement.clientWidth, h = renderer.domElement.clientHeight;
  for (const p of tagged()) { v3.set(p.position.x, 6.2, p.position.z).project(camera);
    p._tag.style.left = ((v3.x + 1) / 2 * w).toFixed(0) + "px"; p._tag.style.top = ((1 - v3.y) / 2 * h).toFixed(0) + "px"; p._tag.style.opacity = v3.z < 1 ? 1 : 0; }
}

/* ---------- render loop (30 fps is plenty for a stream) */
let last = 0, busy = false;
function loop(now) {
  requestAnimationFrame(loop);
  if (now - last < 32) return; last = now;
  const t = now / 1000;
  if (!busy) FIELDERS.forEach(f => { if (!f.posing || f._idle) f.body.position.y = .9 + Math.sin(t * 2 + f.phase) * .012; });
  if (follow && ball.visible) {
    const b = ball.position, mx = b.x * .75 + S.x * .25, mz = b.z * .75 + SZ * .25, d = Math.hypot(b.x - S.x, b.z - SZ);
    goalLook.set(mx, Math.min(b.y, 8) * .5, mz);
    goalPos.set(mx * .55, 16 + d * .35, mz + 34 + d * .25);
  }
  camPos.lerp(goalPos, camK); camLook.lerp(goalLook, camK);
  camera.position.copy(camPos); camera.lookAt(camLook);
  renderer.render(scene, camera); placeTags();
}
requestAnimationFrame(loop);

/* ---------- names */
const initials = n => { const w = String(n || "").replace(/[()]/g, "").trim().split(/\s+/).filter(x => /^[A-Z]/.test(x));
  return w.length > 1 ? w.map(x => x[0]).join("").slice(0, 3) : w.length ? w[0].slice(0, 3).toUpperCase() : ""; };
let names = { striker: "", non: "", bowler: "" };
function restTags() { tag(striker, names.striker ? names.striker + "*" : ""); tag(nonstriker, names.non); tag(bowler, names.bowler); FIELDERS.concat([keeper]).forEach(f => tag(f, "")); }
let FIELD = null;
const isLefty = name => { const h = FIELD && FIELD.hands || {}; const last = String(name || "").trim().split(/\s+/).pop().toLowerCase();
  return Object.keys(h).some(n => n.toLowerCase() === String(name || "").toLowerCase() || n.split(/\s+/).pop().toLowerCase() === last); };
function setState(st) {
  const bats = st && st.batsmen || [], p = bats.find(b => b.is_striker), q = bats.find(b => b !== p && b.name);
  const bw = st && st.bowler || (st && st.bowlers || [])[0];
  names = { striker: p ? initials(p.name) : "", non: q ? initials(q.name) : "", bowler: bw && bw.name ? initials(bw.name) : "" };
  if (!busy) restTags();
}
function setField(info) {
  if (!info || !info.spots || info.spots.length !== 9) return;
  const sig = JSON.stringify([info.hand, info.spots.map(x => x.key + (x.player || ""))]);
  const changed = !FIELD || sig !== FIELD._sig; FIELD = { ...info, _sig: sig };
  const lab = document.getElementById("fset"), ph = String(info.phase || "").replace(" overs", "").replace(" field", "");
  if (lab) lab.textContent = `Likely field · ${ph} · ${info.deep} out${info.fromCommentary ? ` · ${info.fromCommentary} from commentary` : ""}${info.hand === "L" ? " · left-hander" : ""}`;
  if (!changed) return;
  const mirror = info.hand === "L", targets = info.spots.map(sp => ({ sp, xz: spotXZ(sp, mirror) }));
  const free = FIELDERS.slice(), next = { keeper }, spots = { keeper: [KEEP.x, KEEP.z] };
  const dist = (f, xz) => Math.hypot(f.position.x - xz[0], f.position.z - xz[1]);
  targets.sort((a, b) => Math.min(...free.map(f => dist(f, b.xz))) - Math.min(...free.map(f => dist(f, a.xz))));
  for (const t of targets) { let bi = 0, bd = 1e9; free.forEach((f, i) => { const d = dist(f, t.xz); if (d < bd) { bd = d; bi = i; } });
    const f = free.splice(bi, 1)[0]; f._spot = t.sp; next[t.sp.key] = f; spots[t.sp.key] = t.xz; }
  F = next; SPOTS = spots;
  if (!busy) FIELDERS.forEach(f => moveTo(f, ...SPOTS[f._spot.key], 1600, { speed: .5, face: [S.x, SZ] }));
}
function colours(bat, bowl, col) {
  const set = (T, code) => { const [c, a] = col(code); T.shirt.color.set(c); T.trousers.color.set(c).multiplyScalar(.82); T.accent.color.set(a); };
  set(TEAM.bat, bat); set(TEAM.bowl, bowl);
}
function nearest(x, z, skip = ["keeper"]) { let best = null, d = 1e9; for (const k in F) { if (skip.includes(k)) continue; const f = F[k], dd = (f.position.x - x) ** 2 + (f.position.z - z) ** 2; if (dd < d) { d = dd; best = f; } } return best; }
function where(a, deep) {
  let d = a * 180 / PI; while (d > 180) d -= 360; while (d <= -180) d += 360;
  if (d > -105 && d <= -75) return "behind the wicket";
  if (d > -75 && d <= -30) return deep ? "fine leg" : "short fine leg";
  if (d > -30 && d <= 15) return deep ? "deep square leg" : "square leg";
  if (d > 15 && d <= 55) return deep ? "deep midwicket" : "midwicket";
  if (d > 55 && d <= 80) return deep ? "long-on" : "mid-on";
  if (d > 80 && d <= 100) return deep ? "straight" : "back to the bowler";
  if (d > 100 && d <= 125) return deep ? "long-off" : "mid-off";
  if (d > 125 && d <= 160) return deep ? "deep cover" : "cover";
  if (d > 160 || d <= -160) return deep ? "deep point" : "point";
  return deep ? "third man" : "gully";
}
const POSNAME = { keeper: "the keeper", slip1: "slip", slip2: "slip", gully: "gully" };
const cap1 = s => s ? s[0].toUpperCase() + s.slice(1) : s;
function catcher(details) { const m = /\bc\s+(?:&\s*b\s+)?([A-Z][\w'.-]*(?:\s+[A-Z][\w'.-]*)*)\s+b\s/.exec(String(details || "")); return m ? initials(m[1]) : ""; }

/* ---------- moments */
function scatter(g) {
  g.pieces.forEach((p, i) => { const vx = (i % 3 - 1) * rnd(2, 4) + rnd(-1, 1), vz = -rnd(3, 6) * Math.sign(g.position.z || -1) * -1, vy = rnd(3, 6), spin = rnd(4, 9);
    anim(900, (t, raw) => { const s = raw * .9; p.position.set(p.home.x + vx * s, Math.max(.05, p.home.y + vy * s - 9 * s * s), p.home.z + vz * s * .4); p.rotation.x = spin * s; p.rotation.z = spin * s * .6; }, lin); });
}
function restoreStumps() { [stumpsFar, stumpsNear].forEach(g => g.pieces.forEach(p => { p.position.copy(p.home); p.rotation.copy(p.homeR); })); }
async function jump(p, n = 2, h = .5) { await toPose(p, "celebrate", 200); await anim(n * 420, (t, raw) => { p.position.y = Math.abs(Math.sin(raw * PI * n)) * h * 2.4; }, lin); p.position.y = 0; }
function ropeFlash(colr) { ropeMat.color.set(colr); return wait(1100).then(() => ropeMat.color.set("#ffffff")); }
async function swing(p, shotAngle, kind) {
  // the batter turns towards the shot as the bat comes through
  const face = Math.atan2(Math.cos(shotAngle), Math.sin(shotAngle)) - PI / 2 * 0;
  const dir = { bry: Math.atan2(Math.cos(shotAngle), Math.sin(shotAngle)) };
  if (kind === "defend") { await toPose(p, "defend", 160, { bry: lefty ? PI / 2 : -PI / 2 }); return; }
  if (kind === "leave") { await toPose(p, "leave", 200, { bry: lefty ? PI / 2 : -PI / 2 }); return; }
  await toPose(p, "drive", 140, dir);
  toPose(p, "follow", 380, { bry: dir.bry * .8 + (lefty ? PI / 2 : -PI / 2) * .2 });
}
function runBetween(n) {
  return (async () => { for (let i = 0; i < Math.min(n, 3); i++) {
    const a = [striker.position.x, striker.position.z], b = [nonstriker.position.x, nonstriker.position.z];
    await Promise.all([moveTo(striker, b[0] + .8, b[1], 900, { speed: 1.2, then: null, ease: lin }), moveTo(nonstriker, a[0] - .8, a[1], 900, { speed: 1.2, then: null, ease: lin })]);
  } toPose(striker, "stand", 250); toPose(nonstriker, "stand", 250); })();
}

/* ---------- one ball */
async function play(e) {
  const k = e.kind, b = e.ball || {}, det = String(b.details || "").toLowerCase(), dir = e.dir || {};
  let angle = dir.angle, deep = !!dir.deep, posKey = dir.pos;
  if (angle == null && posKey === "keeper") angle = -PI / 2;
  if (angle == null && (posKey === "slip1" || posKey === "slip2")) angle = -PI / 2 - .35;
  if (angle == null && posKey === "gully") angle = -PI / 2 - .8;
  const known = angle != null;
  if (!known) angle = k === "dot" ? PI / 2 + rnd(-.5, .5) : rnd(0, 2 * PI);
  angle += rnd(-.05, .05);
  lefty = isLefty(b.batsman);
  const nameAngle = angle;
  if (lefty) angle = PI - angle;
  const W = d => where(nameAngle, d), L = ropeDist(angle);
  let caption = "";
  fv.caption(b.bowler && b.batsman ? `${b.bowler} to ${b.batsman}` : "Bowler running in");
  restTags(); tag(nonstriker, ""); tag(bowler, "");
  striker.position.x = lefty ? -S.x : S.x; setJ(striker, pose("stance", { bry: lefty ? PI / 2 : -PI / 2 }));

  // run-up: the camera drops in behind the bowler; the field walks in
  cam(BOWLCAM, .06);
  FIELDERS.forEach(f => { const x = f.position.x, z = f.position.z, d = Math.hypot(S.x - x, SZ - z); if (d > 6) moveTo(f, x + (S.x - x) / d * 1.6, z + (SZ - z) / d * 1.6, 1300, { speed: .45, face: [S.x, SZ] }); });
  bowler.position.set(1.4, 0, 27); faceTo(bowler, 1.0, 10);
  await moveTo(bowler, 1.0, 12, 1350, { speed: 1.25, then: null, ease: t => t, lean: .25 });
  toPose(striker, "backlift", 380, { bry: lefty ? PI / 2 : -PI / 2 });
  await toPose(bowler, "bowl1", 140); await toPose(bowler, "release", 160);
  moveTo(bowler, 1.2, 7.5, 900, { speed: .7, then: "stand", ease: easeOut });
  const release = [1.0 + .3, 5.6, 11.4], pitchAt = [S.x * .4 + rnd(-.3, .3), .3, k === "extra" ? -2 : SZ + rnd(3.5, 8)];
  clearTrail(); trailOn = false;
  await fly(release, pitchAt, 300, 0.4);
  const batPt = [S.x - (lefty ? -1 : 1) * .2, 1.6, S.z + .9];

  if (k === "extra" && /wide/.test(det)) {
    swing(striker, PI / 2, "leave");
    await fly(pitchAt, [S.x + (lefty ? 3 : -3), 1.4, KEEP.z + .8], 380);
    toPose(umpire, "wide", 300); caption = "Wide"; await wait(700); return finish(caption);
  }
  await fly(pitchAt, batPt, 200, .2);
  trailOn = true; clearTrail();

  if (k === "wicket") {
    if (/bowled/.test(det)) { swing(striker, PI / 2, "drive"); await fly(batPt, [0, 1, SZ], 160); scatter(stumpsFar); toPose(striker, "sad", 500); jump(bowler, 2); cam({ pos: new THREE.Vector3(4, 8, 6), look: new THREE.Vector3(0, 1.5, SZ) }, .08); await wait(1200); return finish("Bowled!", "BOWLED!"); }
    if (/lbw/.test(det)) { swing(striker, PI / 2, "defend"); await fly(batPt, [S.x, .9, S.z + .3], 120); toPose(bowler, "appeal", 250); await wait(700); await toPose(umpire, "finger", 300); toPose(striker, "sad", 500); await wait(600); return finish("LBW", "LBW!"); }
    if (/stumped/.test(det)) { moveTo(striker, S.x, S.z + 2.5, 400, { speed: 1, then: "drive" }); await fly(batPt, [KEEP.x, 1.4, KEEP.z + .5], 260); await moveTo(keeper, .2, SZ - 1.2, 280, { then: "pickup" }); scatter(stumpsFar); toPose(striker, "sad", 500); await wait(700); return finish("Stumped", "STUMPED!"); }
    if (/run out/.test(det)) {
      swing(striker, angle, "drive");
      const p = at(angle, Math.min(L * .45, 28)), f = nearest(...p);
      moveTo(striker, NONS.x + 1, NONS.z - 6, 1400, { speed: 1.2 }); moveTo(nonstriker, S.x - 1, S.z + 4, 1400, { speed: 1.2 });
      camAt(p[0], p[1], .06); tag(f, cap1(W(false)), "#fde047");
      await Promise.all([moveTo(f, p[0], p[1] - .8, 800, { then: "pickup", speed: 1.3 }), fly(batPt, [p[0], .3, p[1]], 800, 0, easeOut, 2)]);
      await toPose(f, "throw", 160); await fly(bp(), [-.2, 1.2, -SZ + .2], 420, 1.5); scatter(stumpsNear); jump(f, 2); return finish("Run out", "RUN OUT!");
    }
    // caught: the fielder nearest the landing spot runs under it
    swing(striker, angle, "drive");
    const close = !deep && (posKey === "keeper" || /keeper|slip|gully/.test(det));
    const p = posKey && F[posKey] ? [F[posKey].position.x, F[posKey].position.z] : at(angle, deep ? L - 6 : Math.min(L * .5, 30));
    const f = posKey === "keeper" ? keeper : nearest(...p, []);
    if (close) cam({ pos: new THREE.Vector3(5, 9, -1), look: new THREE.Vector3(0, 2, SZ - 3) }, .08); else camAt(p[0], p[1], .05, .92, .72);
    tag(f, catcher(b.details) || cap1(POSNAME[posKey] || W(deep)), "#fde047");
    const dur = close ? 380 : 1500;
    await Promise.all([moveTo(f, p[0], p[1] + .6, dur * .9, { speed: 1.2, then: "catch", face: [S.x, SZ] }), fly(batPt, [p[0], 4.6, p[1] + .5], dur, close ? 1.5 : (deep ? 26 : 13))]);
    ball.visible = false; caption = "Caught at " + (POSNAME[posKey] || W(deep));
    jump(f, 3); FIELDERS.filter(o => o !== f).slice(0, 3).forEach(o => moveTo(o, o.position.x + (f.position.x - o.position.x) * .3, o.position.z + (f.position.z - o.position.z) * .3, 900, { then: "celebrate" }));
    toPose(striker, "sad", 500); await wait(1100); return finish(caption, "CAUGHT!");
  }

  if (k === "six") {
    swing(striker, angle, "drive");
    const p = at(angle, L + rnd(10, 16)), f = nearest(...at(angle, L - 5));
    followBall(.06); moveTo(f, ...at(angle + rnd(-.04, .04), L - 3), 1300, { speed: 1.1, then: "catch", face: [S.x, SZ] }); tag(f, cap1(W(true)), "#fde047");
    await fly(batPt, [p[0], 9, p[1]], 1700, 40, t => t);
    ropeFlash("#a855f7"); caption = W(true) === "straight" ? "SIX straight down the ground" : "SIX over " + W(true);
    toPose(f, "sad", 400); await wait(800); return finish(caption);
  }
  if (k === "four") {
    swing(striker, angle, "drive");
    const p = at(angle, L + 1), f = nearest(...p);
    camAt(p[0], p[1], .055); tag(f, cap1(W(true)), "#fde047");
    const side = Math.sign(Math.cos(angle) - f.position.x / 60) || 1;
    const chase = moveTo(f, ...at(angle + .03 * side, L - 2.5), 1150, { speed: 1.35, then: null }).then(() => toPose(f, "dive", 220, { bz: 1.35 * side }));
    await fly(batPt, [p[0], .3, p[1]], 1300, 0, easeOut, 3);
    ropeFlash("#3b82f6"); await chase; caption = "FOUR through " + W(true); await wait(700); return finish(caption);
  }
  if (k === "runs" || k === "extra") {
    const n = Math.max(1, b.runs || 1), r = deep ? L - rnd(6, 12) : Math.min(L * .6, 22 + n * 5);
    swing(striker, angle, n >= 2 ? "drive" : "defend");
    const p = at(angle, r), f = nearest(...p);
    if (r > 18) camAt(p[0], p[1], .05);
    tag(f, cap1(W(deep)), "#fde047");
    const runs = runBetween(n);
    await Promise.all([moveTo(f, p[0], p[1] - .6, 1000, { speed: 1.2, then: "pickup" }), fly(batPt, [p[0], .3, p[1]], 1050, deep ? 9 : 0, easeOut, deep ? 1 : 2)]);
    await toPose(f, "throw", 180);
    const to = [KEEP.x, 1.6, SZ - 1.2];
    moveTo(keeper, .2, SZ - 1.2, 400, { then: "catch" });
    await fly(bp(), to, Math.max(500, r * 22), Math.min(6, r * .2));
    await runs; caption = `${n} run${n > 1 ? "s" : ""}${known ? " to " + W(deep) : ""}`; return finish(caption);
  }
  // dot: defended to a close fielder, or left to the keeper
  if (known && !/keeper/.test(posKey || "")) {
    swing(striker, angle, "defend");
    const p = at(angle, Math.min(rnd(9, 17), L * .3)), f = nearest(...p);
    moveTo(f, p[0], p[1] - .5, 650, { speed: 1, then: "pickup" }); tag(f, cap1(W(false)), "#fde047");
    await fly(batPt, [p[0], .3, p[1]], 650, 0, easeOut, 1); caption = "Dot ball · " + W(false);
  } else { swing(striker, PI / 2, "leave"); trailOn = false; await fly(batPt, [KEEP.x, 1.5, KEEP.z + .8], 260); toPose(keeper, "catch", 200); caption = "Dot ball"; }
  await wait(300); return finish(caption);
}
async function finish(caption, word) { fv.caption(caption); return { word }; }

async function reset() {
  ball.visible = false; clearTrail(); trailOn = false; restoreStumps(); cam(WIDE, .045);
  [umpire, striker, nonstriker, bowler, keeper, ...FIELDERS].forEach(p => { p.position.y = 0; });
  await home(); restTags();
}

let queue = Promise.resolve();
const fv = window.fieldView = {
  caption: t => { const c = document.getElementById("fcap"); if (c) c.textContent = t; },
  colours, state: setState, field: setField,
  ball(e) { const run = queue.then(() => { busy = true; return play(e); }); queue = run.then(() => wait(700)).then(reset).catch(err => console.error(err)).finally(() => { busy = false; }); return run.catch(err => (console.error(err), {})); },
};
window.dispatchEvent(new Event("fieldview-ready"));

// ?demo=1: play sample balls on a loop (to watch the animations when no match is on)
if (new URLSearchParams(location.search).get("demo") === "1") {
  const B = (kind, details, dir, extra = {}) => ({ kind, dir, ball: { batsman: "Nishan Madushka", bowler: "Ahmed Daniyal", details, ...extra } });
  const SAMPLES = [B("four", "four, driven through covers", { angle: PI - .5, deep: true }, { runs: 4 }),
    B("dot", "no run, defended to cover", { angle: PI - .55 }), B("runs", "2 runs, worked to deep square leg", { angle: -.1, deep: true }, { runs: 2 }),
    B("wicket", "out Caught by Nazir!! c Rohail Nazir b Daniyal, lofted to deep midwicket", { angle: .5, deep: true }, { is_wicket: true }),
    B("six", "six, over long-on", { angle: PI / 2 - .35, deep: true }, { runs: 6 }), B("runs", "1 run, pushed to mid-off", { angle: PI / 2 + .35 }, { runs: 1 }),
    B("wicket", "out bowled, through the gate", {}, { is_wicket: true }), B("dot", "no run, left alone", {}),
    B("wicket", "out Caught by Sufyan!! edged to first slip", { pos: "slip1" }, { is_wicket: true }), B("extra", "wide, down the leg side", {}, { runs: 1 })];
  let i = 0; const next = () => fv.ball(SAMPLES[i++ % SAMPLES.length]).then(() => wait(4500)).then(next);
  setTimeout(next, 1500);
}
