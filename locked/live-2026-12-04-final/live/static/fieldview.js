/* Field view: a broadcast-style tilted field seen from behind the bowler, acting out each ball.
   Plane units: striker at (500,330), bowler's end at (500,470); +y is towards the camera.
   Shot angles come from the engine: 0 = square leg (screen right), pi/2 = straight (towards camera), pi = point (left). */
(function () {
  const NS = "http://www.w3.org/2000/svg", PI = Math.PI;
  const C = { x: 500, y: 420 }, R = 390, S = { x: 500, y: 334 }, NONS = { x: 486, y: 486 }, UMP = { x: 470, y: 520 };
  const FULL = [0, 0, 1000, 860];
  const host = document.getElementById("fv");
  const el = (tag, attrs = {}, parent) => { const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); if (parent) parent.appendChild(n); return n; };
  const lin = t => t;
  const easeIO = t => t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2, easeOut = t => 1 - Math.pow(1 - t, 3);
  // REPLAY: SLOW stretches every animation and pause (slow motion); the replay re-uses the ball's random draws so it plays the same way
  let SLOW = 1, DRAWS = null, REDRAW = null, lastPlay = null;
  const anim = (ms, fn, ease = easeIO) => new Promise(res => { const t0 = performance.now(); const f = now => { const t = Math.min(1, (now - t0) / (ms * SLOW)); fn(ease(t), t); t < 1 ? requestAnimationFrame(f) : res(); }; requestAnimationFrame(f); });
  const wait = ms => new Promise(r => setTimeout(r, ms * SLOW));
  const rnd = (a, b) => { let u; if (REDRAW) u = REDRAW.length ? REDRAW.shift() : Math.random(); else { u = Math.random(); if (DRAWS) DRAWS.push(u); } return a + u * (b - a); };
  const at = (a, r) => [S.x + r * Math.cos(a), S.y + r * Math.sin(a)];
  function rope(a) { const ux = Math.cos(a), uy = Math.sin(a), dx = S.x - C.x, dy = S.y - C.y, b = ux * dx + uy * dy; return -b + Math.sqrt(b * b - (dx * dx + dy * dy - R * R)); }

  /* ---------- scene */
  const svg = el("svg", { viewBox: FULL.join(" "), class: "fvsvg" }, host);
  const defs = el("defs", {}, svg);
  defs.innerHTML = `
    <pattern id="mow" width="70" height="860" patternUnits="userSpaceOnUse"><rect width="35" height="860" fill="#3a9a5e"/><rect x="35" width="35" height="860" fill="#35905a"/></pattern>
    <radialGradient id="vign" cx="50%" cy="45%" r="60%"><stop offset="60%" stop-color="#000" stop-opacity="0"/><stop offset="100%" stop-color="#000" stop-opacity=".22"/></radialGradient>
    <radialGradient id="ballg" cx="35%" cy="35%"><stop offset="0%" stop-color="#fff"/><stop offset="45%" stop-color="#f87171"/><stop offset="100%" stop-color="#b91c1c"/></radialGradient>
    <linearGradient id="trailg" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="#fde047" stop-opacity="0"/><stop offset="100%" stop-color="#fde047" stop-opacity=".95"/></linearGradient>
    <filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feDropShadow dx="0" dy="5" stdDeviation="4" flood-color="#000" flood-opacity=".35"/></filter>
    <radialGradient id="shadowg"><stop offset=".55" stop-color="#000" stop-opacity=".35"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
    <pattern id="mowx" width="1000" height="70" patternUnits="userSpaceOnUse"><rect width="1000" height="35" fill="#fff" opacity=".035"/></pattern>
    <linearGradient id="pitchg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#c9a76c"/><stop offset=".18" stop-color="#dcc28d"/><stop offset=".5" stop-color="#e4cd9c"/><stop offset=".82" stop-color="#dcc28d"/><stop offset="1" stop-color="#c9a76c"/></linearGradient>
    <linearGradient id="tier" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8e9db1"/><stop offset="1" stop-color="#b9c4d2"/></linearGradient>
    <path id="adring" d="M ${C.x - (R + 15)},${C.y} a ${R + 15},${R + 15} 0 1,1 ${2 * (R + 15)},0 a ${R + 15},${R + 15} 0 1,1 ${-2 * (R + 15)},0"/>`;
  // stands: three tiers, each with its own crowd
  el("circle", { cx: C.x, cy: C.y, r: R + 70, fill: "#7f8ea3" }, svg);
  el("circle", { cx: C.x, cy: C.y, r: R + 58, fill: "#93a2b6" }, svg);
  el("circle", { cx: C.x, cy: C.y, r: R + 44, fill: "#a7b4c5" }, svg);
  const crowd = el("g", {}, svg), CROWD = ["#e2e8f0", "#f8fafc", "#94a3b8", "#64748b", "#f59e0b", "#3b82f6", "#facc15", "#ef4444", "#22c55e", "#1e3a8a"];
  const fans = [];
  for (let rr = R + 30; rr <= R + 67; rr += 4.5) { const n = Math.round(2 * PI * rr / 7.5);
    for (let i = 0; i < n; i++) { const a = (i + (rr % 2) * .5) / n * 2 * PI;
      fans.push(el("circle", { cx: (C.x + rr * Math.cos(a)).toFixed(1), cy: (C.y + rr * Math.sin(a)).toFixed(1), r: 2.3, fill: CROWD[(Math.random() * CROWD.length) | 0], opacity: .8 }, crowd)); } }
  // sight screens behind both ends (straight past the bowler and past the keeper)
  [[S.x, C.y - R - 52], [S.x, C.y + R + 52]].forEach(([x, y]) => el("rect", { x: x - 70, y: y - 16, width: 140, height: 32, rx: 4, fill: "#f8fafc", stroke: "#cbd5e1", "stroke-width": 2 }, svg));
  // boundary boards: coloured panels with the channel name running round the ground
  el("circle", { cx: C.x, cy: C.y, r: R + 22, fill: "#1e293b" }, svg);
  el("circle", { cx: C.x, cy: C.y, r: R + 15, fill: "none", stroke: "#2563eb", "stroke-width": 13, "stroke-dasharray": "60 60" }, svg);
  el("circle", { cx: C.x, cy: C.y, r: R + 15, fill: "none", stroke: "#0f172a", "stroke-width": 13, "stroke-dasharray": "60 60", "stroke-dashoffset": 60 }, svg);
  const ad = el("text", { "font-family": "Inter, sans-serif", "font-weight": 800, "font-size": 10, fill: "#fff", "letter-spacing": 2, dy: 3.5 }, svg);
  el("textPath", { href: "#adring" }, ad).textContent = "RZOO LIVE  •  LIVE CRICKET  •  ".repeat(16);
  // replays zoom the camera, and the browser re-fitted all these letters on every frame (about 22 frames a second instead of 60).
  // So a replay shows a picture of the same letters, each in its exact place; the normal view keeps the real text.
  const adImg = el("image", { x: C.x - R - 30, y: C.y - R - 30, width: 2 * R + 60, height: 2 * R + 60, visibility: "hidden" }, svg);
  let adKey = "", adUrl = "";
  function adPicture() {
    const cs = getComputedStyle(ad), key = cs.fontFamily + cs.fontWeight + cs.fill; if (key === adKey) return;
    adKey = key;
    try {
      const k = 2.5, W = Math.ceil((2 * R + 60) * k), c = document.createElement("canvas"), g = c.getContext("2d"); c.width = c.height = W;
      g.fillStyle = cs.fill; g.font = `${cs.fontWeight} ${10 * k}px ${cs.fontFamily}`;
      const t = ad.textContent.replace(/\s+/g, " ").trim(), n = Math.min(t.length, ad.getNumberOfChars()); let last = -9;
      for (let i = 0; i < n; i++) {
        const p = ad.getStartPositionOfChar(i); let a = (Math.atan2(p.y - C.y, p.x - C.x) + 3 * PI) % (2 * PI); if (i < 5 && a > PI) a -= 2 * PI;   // 0 at the start of the ring
        if (a < last - 1) break;   // once round: the rest isn't drawn
        last = a; if (t[i] === " ") continue;
        g.save(); g.translate((p.x - C.x + R + 30) * k, (p.y - C.y + R + 30) * k); g.rotate(ad.getRotationOfChar(i) * PI / 180); g.fillText(t[i], 0, 0); g.restore();
      }
      c.toBlob(b => { if (!b) return; const old = adUrl; adUrl = URL.createObjectURL(b); adImg.setAttribute("href", adUrl); if (old) URL.revokeObjectURL(old); });
    } catch (e) { adKey = ""; adUrl = ""; }
  }
  const adSwap = on => { const pic = on && adUrl; adImg.setAttribute("visibility", pic ? "visible" : "hidden"); ad.setAttribute("visibility", pic ? "hidden" : "visible"); };
  el("circle", { cx: C.x, cy: C.y, r: R + 8, fill: "#2f7d4f" }, svg);
  el("circle", { cx: C.x, cy: C.y, r: R, fill: "url(#mow)" }, svg);
  el("circle", { cx: C.x, cy: C.y, r: R, fill: "url(#mowx)" }, svg);              // cross-cut: a checked pattern
  const ropeC = el("circle", { cx: C.x, cy: C.y, r: R, fill: "none", stroke: "#fff", "stroke-width": 5 }, svg);
  el("circle", { cx: S.x, cy: (S.y + 470) / 2, r: 205, fill: "none", stroke: "#fff", "stroke-opacity": .55, "stroke-width": 3, "stroke-dasharray": "14 12" }, svg);
  // the square: a lighter strip of pitches, then this pitch, worn at the ends
  el("rect", { x: 452, y: 310, width: 96, height: 184, rx: 4, fill: "#5cae74", opacity: .5 }, svg);
  el("rect", { x: 483, y: 316, width: 34, height: 172, rx: 3, fill: "url(#pitchg)" }, svg);
  [[492, 352], [508, 356], [495, 452], [506, 448]].forEach(([x, y]) => el("ellipse", { cx: x, cy: y, rx: 6, ry: 4, fill: "#a8854f", opacity: .45 }, svg));  // footmarks
  el("line", { x1: 476, x2: 524, y1: 346, y2: 346, stroke: "#fff", "stroke-width": 2.5 }, svg);
  el("line", { x1: 476, x2: 524, y1: 458, y2: 458, stroke: "#fff", "stroke-width": 2.5 }, svg);
  el("line", { x1: 484, x2: 516, y1: 335, y2: 335, stroke: "#fff", "stroke-width": 1.6, opacity: .8 }, svg);       // bowling creases
  el("line", { x1: 484, x2: 516, y1: 469, y2: 469, stroke: "#fff", "stroke-width": 1.6, opacity: .8 }, svg);
  [[478, 336, 352], [522, 336, 352], [478, 452, 468], [522, 452, 468]].forEach(([x, a, b]) => el("line", { x1: x, x2: x, y1: a, y2: b, stroke: "#fff", "stroke-width": 1.6, opacity: .8 }, svg));  // return creases
  // the crowd shifts about all the time; buzz() makes it busier for a big moment
  let buzzUntil = 0;
  setInterval(() => { if (host.classList.contains("replaying")) return; const n = performance.now() < buzzUntil ? 40 : 10;
    for (let i = 0; i < n; i++) { const f = fans[(Math.random() * fans.length) | 0]; f.setAttribute("fill", CROWD[(Math.random() * CROWD.length) | 0]); f.setAttribute("opacity", (.55 + Math.random() * .45).toFixed(2)); } }, 220);
  const buzz = ms => { buzzUntil = performance.now() + ms; };
  const stumpsFar = el("g", {}, svg), stumpsNear = el("g", {}, svg);
  [-6, 0, 6].forEach(dx => { el("rect", { x: 499 + dx, y: 322, width: 3, height: 14, fill: "#fff7e0" }, stumpsFar); el("rect", { x: 499 + dx, y: 466, width: 3, height: 14, fill: "#fff7e0" }, stumpsNear); });
  el("circle", { cx: C.x, cy: C.y, r: R + 46, fill: "url(#vign)", "pointer-events": "none" }, svg);
  const trail = el("path", { d: "", fill: "none", stroke: "url(#trailg)", "stroke-width": 6, "stroke-linecap": "round", opacity: 0 }, svg);
  const marks = el("g", {}, svg);
  const players = el("g", {}, svg);  // shadows are drawn per player (a live filter on the group repainted the field every frame)
  const groundPath = el("path", { d: "", fill: "none", stroke: "#fff", "stroke-width": 2.5, "stroke-dasharray": "6 8", opacity: 0 }, svg);
  const ballShadow = el("ellipse", { rx: 8, ry: 4, fill: "#000", opacity: 0 }, svg);
  const streak = el("line", { stroke: "#fff", "stroke-width": 5, "stroke-linecap": "round", opacity: 0 }, svg);
  const ball = el("circle", { r: 8, fill: "url(#ballg)", stroke: "#7f1d1d", "stroke-width": 1, opacity: 0 }, svg);
  const labels = el("g", {}, svg);

  function token(fill, ring, r = 15) {
    const g = el("g", {}, players);
    el("circle", { r: r + 7, cy: 5, fill: "url(#shadowg)" }, g);
    g._halo = el("circle", { r: r + 9, fill: "none", stroke: "#fde047", "stroke-width": 4, opacity: 0 }, g);
    g._body = el("circle", { r, fill, stroke: ring, "stroke-width": 4 }, g);
    el("circle", { r: r * .42, cy: -r * .12, fill: "rgba(255,255,255,.28)" }, g);
    g._r = r; return g;
  }
  const put = (g, x, y) => { g._x = x; g._y = y; g.setAttribute("transform", `translate(${x.toFixed(1)},${y.toFixed(1)})`); };
  const go = (g, x, y, ms, e = easeIO) => { const x0 = g._x, y0 = g._y; return anim(ms, t => put(g, x0 + (x - x0) * t, y0 + (y - y0) * t), e); };

  // the field: keeper plus nine fielders. They start in a default T20 field; the engine's likely field
  // (fieldset.py: phase, bowler type, batter's hand, positions named in the commentary) moves them between balls.
  const KEEPER = [S.x, S.y - 44];
  const CLOSE_R = { slip1: 58, slip2: 66, gully: 84, shortleg: 46, sillypoint: 46, legslip: 56 };
  const RING_R = { point: 150, backpoint: 148, cover: 172, extracover: 182, midoff: 190, midon: 190, midwicket: 168,
                   squareleg: 150, backsquare: 148, shortfine: 118, shortthird: 124 };
  function spotXY(sp, mirror) {
    const a = mirror ? PI - sp.angle : sp.angle;
    const r = sp.kind === "deep" ? rope(a) - 26 : sp.kind === "close" ? (CLOSE_R[sp.key] || 60) : (RING_R[sp.key] || 165);
    return at(a, r);
  }
  const DEFAULT = [["point", PI + .05, "ring"], ["cover", PI - .55, "ring"], ["midoff", PI / 2 + .35, "ring"], ["midon", PI / 2 - .35, "ring"],
    ["midwicket", .45, "ring"], ["squareleg", -.15, "ring"], ["fineleg", -PI / 2 + .45, "deep"], ["thirdman", PI + .95, "deep"],
    ["deepmid", .45, "deep"]].map(([key, angle, kind]) => ({ key, angle, kind, name: key }));
  const BOWLER_HOME = [522, 600];
  let SPOTS = { keeper: KEEPER };
  let F = { keeper: token("#1e3a8a", "#dc2626", 14) }; put(F.keeper, ...KEEPER);
  const FIELDERS = DEFAULT.map(sp => { const g = token("#1e3a8a", "#dc2626", 15); const xy = spotXY(sp, false); put(g, ...xy); g._spot = sp; F[sp.key] = g; SPOTS[sp.key] = xy; return g; });
  const bowler = token("#1e3a8a", "#dc2626"); put(bowler, ...BOWLER_HOME);
  const striker = token("#facc15", "#166534", 16); put(striker, S.x + 12, S.y + 4);
  const nonstriker = token("#facc15", "#166534", 16); put(nonstriker, NONS.x, NONS.y);
  const umpire = token("#f8fafc", "#0f172a", 12); put(umpire, UMP.x, UMP.y);
  const fieldTeam = [F.keeper, ...FIELDERS, bowler], batTeam = [striker, nonstriker];

  /* ---------- likely field: reassign the nine fielders to the new spots, each to the nearest free spot */
  let FIELD = null, busy = false;
  const isLefty = name => { const h = FIELD && FIELD.hands || {}; const last = String(name || "").trim().split(/\s+/).pop().toLowerCase();
    return Object.keys(h).some(n => n.toLowerCase() === String(name || "").toLowerCase() || n.split(/\s+/).pop().toLowerCase() === last); };
  function setField(info) {
    if (!info || !info.spots || info.spots.length !== 9) return;
    const sig = JSON.stringify([info.hand, info.spots.map(x => x.key + (x.player || ""))]);
    const changed = !FIELD || sig !== FIELD._sig;
    FIELD = { ...info, _sig: sig };
    const lab = document.getElementById("fset");
    const ph = String(info.phase || "").replace(" overs", "").replace(" field", "");
    if (lab) lab.textContent = `Likely field · ${ph} · ${info.deep} out${info.fromCommentary ? ` · ${info.fromCommentary} from commentary` : ""}${info.hand === "L" ? " · left-hander" : ""}`;
    if (!changed) return;
    const mirror = info.hand === "L";
    const targets = info.spots.map(sp => ({ sp, xy: spotXY(sp, mirror) }));
    const free = FIELDERS.slice(), next = { keeper: F.keeper }, spots = { keeper: KEEPER };
    // longest moves first get their nearest player, so nobody crosses the whole ground
    targets.sort((a, b) => Math.min(...free.map(g => Math.hypot(g._x - b.xy[0], g._y - b.xy[1]))) - Math.min(...free.map(g => Math.hypot(g._x - a.xy[0], g._y - a.xy[1]))));
    for (const t of targets) {
      let bi = 0, bd = 1e9; free.forEach((g, i) => { const d = Math.hypot(g._x - t.xy[0], g._y - t.xy[1]); if (d < bd) { bd = d; bi = i; } });
      const g = free.splice(bi, 1)[0]; g._spot = t.sp; next[t.sp.key] = g; spots[t.sp.key] = t.xy;
    }
    F = next; SPOTS = spots;
    if (!busy) FIELDERS.forEach(g => go(g, ...SPOTS[g._spot.key], 1400));  // between balls: walk to the new field now
  }

  function colours(bat, bowl, col) {
    const [bc, ba] = col(bat), [fc, fa] = col(bowl);
    batTeam.forEach(g => { g._body.setAttribute("fill", bc); g._body.setAttribute("stroke", ba); });
    fieldTeam.forEach(g => { g._body.setAttribute("fill", fc); g._body.setAttribute("stroke", fa); });
  }

  /* ---------- camera: ease the viewBox towards the action */
  let vb = FULL.slice();
  const setVB = v => { vb = v; svg.setAttribute("viewBox", v.map(n => n.toFixed(1)).join(" ")); };
  // STEADY: the camera stays on the whole ground (zooming in for the delivery and back out felt jumpy on stream);
  // wickets and boundaries still get a short shake.
  const STEADY0 = !/[?&]zoom=1/.test(location.search); let STEADY = STEADY0;
  function camTo(target, ms) { camFollow = null; if (STEADY) { setVB(FULL.slice()); return Promise.resolve(); } const v0 = vb.slice(); return anim(ms, t => setVB(v0.map((n, i) => n + (target[i] - n) * t))); }
  // follow mode: every frame the view eases towards a frame around the ball (and the striker's end)
  let camFollow = null, shakeUntil = 0, shaking = false;
  (function camLoop() { requestAnimationFrame(camLoop);
    if (camFollow) { const bx = +ball.getAttribute("cx") || S.x, by = +ball.getAttribute("cy") || S.y, g = frame(bx, by, camFollow.zoom);
      setVB(vb.map((n, i) => n + (g[i] - n) * camFollow.k)); }
    if (performance.now() < shakeUntil) { const j = 5 * (shakeUntil - performance.now()) / 500 * (svg.clientWidth || 1000) / vb[2];
      svg.style.translate = `${((Math.random() - .5) * j).toFixed(1)}px ${((Math.random() - .5) * j).toFixed(1)}px`; shaking = true; }
    else if (shaking) { svg.style.translate = ""; shaking = false; }
  })();
  const follow = (zoom = .75, k = .09) => { if (!STEADY) camFollow = { zoom, k }; };
  const shake = (ms = 500) => { shakeUntil = performance.now() + ms; };
  async function punch(x, y, zoom = .5, hold = 900) { camFollow = null; if (STEADY) { shake(450); await wait(hold); return; } await camTo(frame(x, y, zoom), 380); shake(450); await wait(hold); }
  const PITCHCAM = [330, 250, 340, 292];       // tight on the pitch as the bowler runs in
  function frame(x, y, zoom) {
    const w = FULL[2] * zoom, h = FULL[3] * zoom;
    const cx = Math.min(Math.max((S.x + x) / 2, w / 2 - 40), 1000 - w / 2 + 40), cy = Math.min(Math.max((S.y + y) / 2 + 30, h / 2 - 40), 860 - h / 2 + 40);
    return [cx - w / 2, cy - h / 2, w, h];
  }

  /* ---------- ball */
  let trailPts = [];
  let lastBall = null; const LIFT = .42;
  function setBall(x, y, h = 0) {
    const by = y - h * LIFT;                       // height shows as a smaller lift plus a bigger ball, so a shot
    ball.setAttribute("cx", x); ball.setAttribute("cy", by); ball.setAttribute("r", 8 + h / 22);   // towards the camera doesn't look like it veers off ball.setAttribute("opacity", 1);
    ballShadow.setAttribute("cx", x); ballShadow.setAttribute("cy", y + 2); ballShadow.setAttribute("rx", Math.max(3, 8 - h / 30)); ballShadow.setAttribute("ry", Math.max(1.5, 4 - h / 60));
    ballShadow.setAttribute("opacity", h > 3 ? Math.max(.12, .32 - h / 1200) : .18);
    // a speed streak behind a fast ball
    if (lastBall) { const dx = x - lastBall[0], dy = by - lastBall[1], sp = Math.hypot(dx, dy);
      if (sp > 6) { streak.setAttribute("x1", x - dx * 2.2); streak.setAttribute("y1", by - dy * 2.2); streak.setAttribute("x2", x); streak.setAttribute("y2", by); streak.setAttribute("opacity", Math.min(.55, sp / 40)); }
      else streak.setAttribute("opacity", 0); }
    lastBall = [x, by];
  }
  // a mark on the grass that fades: where the ball pitched or landed
  function spot(x, y, colr = "#f5e6c4", ms = 2600) {
    const m = el("ellipse", { cx: x, cy: y, rx: 7, ry: 3.5, fill: colr, opacity: .85 }, marks);
    anim(ms, t => m.setAttribute("opacity", (.85 * (1 - t)).toFixed(2)), lin).then(() => m.remove());
  }
  function addTrail(x, y) {
    trailPts.push([x, y]); if (trailPts.length > 60) trailPts.shift();
    trail.setAttribute("d", "M" + trailPts.map(p => p[0].toFixed(0) + "," + p[1].toFixed(0)).join(" L"));
    const a = trailPts[0], b = trailPts[trailPts.length - 1];
    const g = defs.querySelector("#trailg"); g.setAttribute("x1", a[0]); g.setAttribute("y1", a[1]); g.setAttribute("x2", b[0]); g.setAttribute("y2", b[1]);
  }
  let arcColour = "#fde047";  // kept for callers; the field view no longer draws a height arc
  // a lofted ball rises in an arc (the trail follows it through the air, a dashed line marks its path on the
  // ground, the shadow stays on the grass); a hard-hit ground ball skips a few times and slows down
  function travel(a, b, ms, peak = 0, ease = easeOut, mark = true, hops = 0) {
    trail.setAttribute("opacity", mark ? 1 : 0); lastBall = null;
    if (mark && peak >= 60) { groundPath.setAttribute("d", `M${a[0]},${a[1]} L${b[0]},${b[1]}`); groundPath.setAttribute("opacity", .55); }
    return anim(ms, (t, raw) => {
      const x = a[0] + (b[0] - a[0]) * t, y = a[1] + (b[1] - a[1]) * t;
      const hop = hops && raw < .6 ? hops * Math.abs(Math.sin(raw / .6 * PI * 3)) * (1 - raw / .6) : 0;
      const h = peak * 4 * raw * (1 - raw) + hop; setBall(x, y, h); if (mark) addTrail(x, y - h * LIFT);
    }, ease);
  }
  const hideBall = () => { ball.setAttribute("opacity", 0); ballShadow.setAttribute("opacity", 0); streak.setAttribute("opacity", 0); groundPath.setAttribute("opacity", 0); lastBall = null; };

  /* ---------- name tags: the striker always, plus the fielder in play */
  // pos: "above" (default) | "below" | "left" | "right" — the side tags keep the pitch strip clear
  function tag(g, text, colr = "#ffffff", pos = "above", small = false) {
    if (pos === true) pos = "below";
    if (g._tag) g._tag.remove(); g._tag = null; if (!text) return;
    const fs = small ? 17 : 21, h = small ? 27 : 32, w = Math.round(text.length * fs * .56 + (small ? 16 : 22));
    const [x, y] = pos === "below" ? [-w / 2, g._r + 8] : pos === "left" ? [-g._r - 10 - w, -h / 2]
      : pos === "right" ? [g._r + 10, -h / 2] : [-w / 2, -g._r - h - 10];
    const t = el("g", { transform: `translate(${x},${y})` }, g);
    el("rect", { width: w, height: h, rx: 8, fill: "#0f172a", opacity: .85 }, t);
    el("text", { x: w / 2, y: h * .7, "text-anchor": "middle", fill: colr, "font-family": "Inter, sans-serif", "font-weight": 800, "font-size": fs }, t).textContent = text;
    g._tag = t;
  }
  const cap1 = s => s ? s[0].toUpperCase() + s.slice(1) : s;
  // last name, keeping prefixes: "Amshi de Silva" -> "de Silva", "Rassie van der Dussen" -> "van der Dussen"
  const surname = n => { const w = String(n || "").trim().split(/\s+/); let i = w.length - 1;
    while (i > 0 && /^(de|da|du|van|von|der|den|le|la|ten|ter|al|el|ul|bin|ibn)$/i.test(w[i - 1])) i--; return w.slice(i).join(" "); };
  // initials on the field: "Virat Kohli" -> "VK", "Dhananjaya de Silva" -> "DS"; one-word names keep 3 letters
  const initials = n => { const w = String(n || "").replace(/[()]/g, "").trim().split(/\s+/).filter(x => /^[A-Z]/.test(x));
    return w.length > 1 ? w.map(x => x[0]).join("").slice(0, 3) : w.length ? w[0].slice(0, 3).toUpperCase() : ""; };
  let strikerTag = "", nonTag = "", bowlTag = "", names = {};
  // name tags: striker (with *), non-striker, and the bowler with today's figures (below the token, clear of the non-striker's)
  // between balls: striker beside the crease, non-striker and bowler smaller, all off the pitch strip
  function restTags() { tag(striker, strikerTag, "#ffffff", "left"); tag(nonstriker, nonTag, "#ffffff", "right", true);
    tag(bowler, bowlTag, "#ffffff", "below", true); }
  function setState(st) {
    const bats = st && st.batsmen || [];
    const p = bats.find(b => b.is_striker), q = bats.find(b => b !== p && b.name);
    names = { striker: p ? initials(p.name) : "", non: q ? initials(q.name) : "", bowler: "" };
    strikerTag = p ? `${initials(p.name)}*` : "";
    nonTag = q ? initials(q.name) : "";
    const bw = st && st.bowler || (st && st.bowlers || [])[0];
    names.bowler = bw && bw.name ? initials(bw.name) : "";
    bowlTag = names.bowler;
    if (!busy) restTags();
  }
function howOut(details) {   // the kind of dismissal, from words ("Caught by X!!") or the scorecard form ("c X b Y", "st †X b Y", "lbw b Y", "b Y")
  const t = String(details || "").replace(/&dagger;|†/g, "").replace(/^\s*out\s+/i, "");
  const card = t.slice(0, 120).split(/\s\d|,|!/)[0];  // "ADS Fletcher st Perera b Ghazanfar" (stops at the score)
  if (/\brun out\b/i.test(card)) return "run out";
  if (/\bst\s+[A-Z]/.test(card)) return "stumped";
  if (/\blbw\b/i.test(card)) return "lbw";
  if (/\bhit wicket\b/i.test(card)) return "hit wicket";
  if (/\bc\s*&\s*b\b/.test(card) || /\bc\s+[A-Z]/.test(card)) return "caught";
  if (/\bb\s+[A-Z]/.test(card)) return "bowled";
  const w = t.slice(0, 40).toLowerCase();             // Cricbuzz words: "Caught by X!!", "Stumped!!", "Bowled!!"
  return /\brun out\b/.test(w) ? "run out" : /\bstumped\b/.test(w) ? "stumped" : /\blbw\b/.test(w) ? "lbw"
    : /\bhit wicket\b/.test(w) ? "hit wicket" : /\bcaught\b/.test(w) ? "caught" : /\bbowled\b/.test(w) ? "bowled" : "";
  }
  function catcher(details) { const m = /\bc\s+(?:&\s*b\s+)?([A-Z][\w'.-]*(?:\s+[A-Z][\w'.-]*)*)\s+b\s/.exec(String(details || "")); return m ? initials(m[1]) : ""; }

  /* ---------- marks and labels */
  function pop(x, y, text, colr, sz = 1) {
    const g = el("g", { transform: `translate(${x},${y})` }, marks);
    el("circle", { r: 30, fill: colr, stroke: "#fff", "stroke-width": 4 }, g);
    el("text", { "text-anchor": "middle", y: 12, fill: "#fff", "font-family": "Space Grotesk, Inter, sans-serif", "font-weight": 700, "font-size": 34 }, g).textContent = text;
    anim(450, t => g.setAttribute("transform", `translate(${x},${y}) scale(${sz * (.3 + .7 * t + .15 * Math.sin(t * PI))})`));
    return g;
  }
  function ripple(x, y, colr) {
    const c = el("circle", { cx: x, cy: y, r: 6, fill: "none", stroke: colr, "stroke-width": 4 }, marks);
    anim(800, t => { c.setAttribute("r", 6 + 40 * t); c.setAttribute("opacity", 1 - t); }, easeOut).then(() => c.remove());
  }
  // nothing happening: the rope keeps pulsing exactly like the event flash, in gold, until the next ball (2026-12-02)
  let lastAct = performance.now(), idleOn = false, pulsing = false;
  const poke = () => { lastAct = performance.now(); idleOn = false; };
  setInterval(() => {
    idleOn = !busy && !host.classList.contains("replaying") && performance.now() - lastAct >= 3000;
    if (!idleOn || pulsing) return;
    pulsing = true; ropeC.setAttribute("stroke", "#fde68a");
    anim(1800, t => { if (idleOn) ropeC.setAttribute("stroke-width", 5 + 2.5 * Math.sin(t * PI)); })
      .then(() => { if (idleOn) { ropeC.setAttribute("stroke", "#fff"); ropeC.setAttribute("stroke-width", 5); } setTimeout(() => { pulsing = false; }, 250); });
  }, 100);
  function ropeFlash(colr) { poke(); ropeC.setAttribute("stroke", colr); return anim(1100, t => ropeC.setAttribute("stroke-width", 5 + 9 * Math.sin(t * PI))).then(() => ropeC.setAttribute("stroke", "#fff")); }
  // a ball into the deep: the stretch of rope nearest it lights up and settles (2026-12-02)
  function ropeLocal(x, y, colr = "#ffffff") {
    poke();
    const a = Math.atan2(y - C.y, x - C.x), sp = .26, pt = t => [C.x + R * Math.cos(a + t), C.y + R * Math.sin(a + t)];
    const [x0, y0] = pt(-sp), [x1, y1] = pt(sp);
    const arc = el("path", { d: `M${x0},${y0} A${R},${R} 0 0 1 ${x1},${y1}`, fill: "none", stroke: colr, "stroke-linecap": "round", "stroke-width": 5, opacity: 0 }, svg);
    return anim(1000, t => { arc.setAttribute("stroke-width", 5 + 8 * Math.sin(t * PI)); arc.setAttribute("opacity", Math.sin(t * PI).toFixed(2)); }).then(() => arc.remove());
  }
  function halo(g, colr = "#fde047") { g._halo.setAttribute("stroke", colr); g._halo.setAttribute("opacity", 1); }
  function nearest(x, y, skip = ["keeper"]) { let best = null, d = 1e9; for (const k in F) { if (skip.includes(k)) continue; const dd = (F[k]._x - x) ** 2 + (F[k]._y - y) ** 2; if (dd < d) { d = dd; best = F[k]; } } return best; }

  // English fielding position for an angle (degrees: 0 square leg, 90 straight, 180 point, -90 behind)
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
    const lefty = isLefty(b.batsman);
    const nameAngle = angle;
    if (lefty) angle = PI - angle;  // field positions are the batter's: a left-hander's cover is on screen right
    const W = d => where(nameAngle, d);
    const L = rope(angle);
    let caption = "";
    fv.caption(b.bowler && b.batsman ? `${b.bowler} to ${b.batsman}` : "Bowler running in");
    // in action: names only, no scores or figures (they come back when the play resets)
    // during the ball: only the striker's name; the fielder in play gets the yellow tag
    tag(striker, initials(b.batsman) || names.striker, "#ffffff", "left"); tag(nonstriker, ""); tag(bowler, "");
    bowler.parentNode.appendChild(bowler); bowler.parentNode.insertBefore(umpire, bowler);  // bowler's tag above the umpire

    // run-up: the field walks in, the bowler runs in and delivers
    const walkIn = fieldTeam.filter(g => g !== bowler && g !== F.keeper).map(g => go(g, g._x + (S.x - g._x) * .04, g._y + (S.y - g._y) * .04, 900));
    camTo(PITCHCAM, 900);
    await go(bowler, 506, 484, 1000, t => t * t * (3 - 2 * t));
    const release = [503, 470], pitchAt = [500 + rnd(-4, 4), k === "extra" ? 380 : rnd(372, 402)];
    trailPts = [];
    await travel(release, pitchAt, 260, 14, t => t, false);
    ripple(pitchAt[0], pitchAt[1], "rgba(255,255,255,.7)"); spot(pitchAt[0], pitchAt[1], "#b08a52", 3200);
    const batPt = [S.x + 2, S.y + 10];

    if (k === "extra" && /wide/.test(det)) {
      await travel(pitchAt, [S.x - 34, S.y - 40], 300, 0, t => t, false); caption = "Wide";
      return finish(caption);
    }
    await travel(pitchAt, batPt, 170, 10, t => t, false);
    anim(260, t => striker._body.setAttribute("r", striker._r * (1 + .25 * Math.sin(t * PI))));  // the swing

    if (k === "wicket") {
      const how = howOut(b.details);
      if (how === "bowled") { await bowledHit(batPt); buzz(2500); ropeFlash("#ef4444"); await punch(500, 330, .42, 700); return finish("Bowled!", "BOWLED!"); }
      if (how === "lbw") { halo(striker, "#ef4444"); buzz(2500); ropeFlash("#ef4444"); await punch(S.x, S.y + 20, .45, 600); return finish("LBW", "LBW!"); }
      if (how === "stumped") { await travel(batPt, [F.keeper._x, F.keeper._y], 220, 0, t => t, false); await go(F.keeper, S.x, S.y - 14, 260); scatter(stumpsFar); buzz(2500); ropeFlash("#ef4444"); await punch(500, 335, .42, 600); return finish("Stumped", "STUMPED!"); }
      if (how === "run out") {
        const p = at(angle, Math.min(L * .45, 170)), f = nearest(...p);
        go(striker, NONS.x + 6, NONS.y - 70, 900);
        follow(.75, .1); await Promise.all([go(f, ...p, 700), travel(batPt, p, 700, 0, easeOut, true, 10)]); halo(f); tag(f, cap1(W(false)), "#fde047");
        await travel(p, [NONS.x + 14, 474], 420, 20); scatter(stumpsNear); buzz(2500); ropeFlash("#ef4444"); await punch(500, 470, .42, 600); return finish("Run out", "RUN OUT!");
      }
      if (how !== "caught") { halo(striker, "#ef4444"); buzz(2500); ropeFlash("#ef4444"); await wait(600); return finish("Out", "WICKET!"); }   // unknown: no made-up catch
      // caught: the fielder nearest the landing spot runs under it
      const close = !deep && (posKey === "keeper" || /keeper|slip|gully/.test(det));
      const p = posKey && F[posKey] ? [F[posKey]._x, F[posKey]._y] : at(angle, deep ? L - 40 : Math.min(L * .5, 190));
      const f = posKey === "keeper" ? F.keeper : nearest(...p, []);
      if (close) camTo(frame(...p, .55), 400); else follow(.7, .08);
      arcColour = "#f87171"; tag(f, catcher(b.details) || cap1(POSNAME[posKey] || W(deep)), "#fde047");
      await Promise.all([go(f, p[0], p[1] + 4, 900), travel(batPt, p, close ? 300 : 1100, close ? 30 : (deep ? 300 : 160))]);
      halo(f, "#ef4444"); ripple(p[0], p[1], "#ef4444"); buzz(2500); ropeFlash("#ef4444");
      caption = "Caught at " + (POSNAME[posKey] || W(deep));
      await punch(p[0], p[1], .5, 600); return finish(caption, "CAUGHT!");
    }

    if (k === "six") {
      const p = at(angle, L + rnd(28, 40));
      follow(.72, .07);
      const f = nearest(...at(angle, L - 20));
      go(f, ...at(angle, L - 22), 1100); arcColour = "#c084fc"; tag(f, cap1(W(true)), "#fde047");
      await travel(batPt, p, 1350, 340);
      ripple(p[0], p[1], "#a855f7"); pop(p[0], p[1] - 40, "6", "#9333ea"); ropeFlash("#a855f7"); buzz(3000);
      caption = (W(true) === "straight" ? "SIX straight down the ground" : "SIX over " + W(true)); await punch(p[0], p[1], .55, 700); return finish(caption);
    }
    if (k === "four") {
      const p = at(angle, L - 2), f = nearest(...p);
      follow(.74, .09);
      const chase = go(f, ...at(angle + (f._x < p[0] ? -.04 : .04), L - 28), 1100); tag(f, cap1(W(true)), "#fde047");
      await travel(batPt, p, 1050, 0, easeOut, true, 12);
      pop(p[0], p[1] - 34, "4", "#2563eb"); ropeFlash("#3b82f6"); buzz(2200); await chase;
      caption = "FOUR through " + W(true); await punch(p[0], p[1], .6, 500); return finish(caption);
    }
    if (k === "runs" || k === "extra") {
      const n = Math.max(1, b.runs || 1), r = deep ? L - rnd(40, 70) : Math.min(L * .6, 150 + n * 30);
      const p = at(angle, r), f = nearest(...p);
      follow(r > 200 ? .8 : .66, .08);
      const field = go(f, ...p, 950); arcColour = "#fde047"; tag(f, cap1(W(deep)), "#fde047");
      const runs = (async () => { for (let i = 0; i < Math.min(n, 3); i++) { const sa = [striker._x, striker._y], na = [nonstriker._x, nonstriker._y]; await Promise.all([go(striker, na[0] + 12, na[1], 650), go(nonstriker, sa[0] - 12, sa[1], 650)]); } })();
      await travel(batPt, p, 950, deep ? 90 : 0, easeOut, true, deep ? 0 : 8); halo(f); if (deep) { spot(p[0], p[1], "#e2e8f0"); ropeLocal(p[0], p[1]); }
      await field; await travel(p, [F.keeper._x, F.keeper._y + 6], 600, 40, easeIO, false);
      // after the throw comes in: the runs show under the fielder, hold a moment, then fade (2026-12-02)
      const rp = k === "runs" ? pop(p[0], p[1] + 46, String(n), "#334155", .75) : null, t0 = performance.now();
      await runs;
      if (rp) { await wait(Math.max(0, 1300 - (performance.now() - t0))); await anim(300, t => rp.setAttribute("opacity", 1 - t)); rp.remove(); }
      caption = `${n} run${n > 1 ? "s" : ""}${known ? " to " + W(deep) : ""}`; return finish(caption);
    }
    // dot: defended to a close fielder, or left to the keeper
    if (known && !/keeper/.test(posKey || "")) {
      const p = at(angle, Math.min(rnd(60, 110), L * .3)), f = nearest(...p);
      follow(.6, .1); go(f, ...p, 600); tag(f, cap1(W(false)), "#fde047"); await travel(batPt, p, 600); caption = "Dot ball · " + W(false);
    } else { await travel(batPt, [F.keeper._x, F.keeper._y + 8], 260, 6, t => t, false); caption = "Dot ball"; }
    return finish(caption);
  }

  function scatter(g) {
    [...g.children].forEach((r, i) => { const dx = (i - 1) * 18 + rnd(-4, 4), dy = rnd(-26, -12), rot = (i - 1) * 50 + rnd(-10, 10);
      anim(600, t => r.setAttribute("transform", `translate(${dx * t},${dy * t}) rotate(${rot * t} ${r.getAttribute("x")} ${r.getAttribute("y")})`), easeOut); });
  }
  /* bowled (2026-12-02): the batter steps aside, bigger stumps with bails, a flash, bails fly, stumps cartwheel, a slow beat at the hit */
  let bigSt = null;
  async function bowledHit(batPt) {
    const BASE = 338, H = 38, xs = [490, 497, 504], WD = 6, wood = "#fff7e0", edge = "rgba(90,60,20,.55)";
    stumpsFar.setAttribute("opacity", 0);
    const g = bigSt = el("g", { opacity: 0 }); svg.insertBefore(g, players);
    const st = xs.map(x => el("rect", { x, y: BASE - H, width: WD, height: H, rx: 1.2, fill: wood, stroke: edge, "stroke-width": .8 }, g));
    const bails = [[489.5, 8.5], [498.5, 8.5]].map(([x, w]) => el("rect", { x, y: BASE - H - 3, width: w, height: 2.6, rx: 1, fill: wood, stroke: edge, "stroke-width": .6 }, g));
    anim(140, t => g.setAttribute("opacity", t));
    tag(striker, ""); go(striker, S.x + 44, S.y + 14, 200, easeOut);  // the name tag would sit on the stumps                     // beaten: the batter is pushed aside, the stumps are clear
    await travel(batPt, [500, BASE - 12], 190, 0, t => t, false);
    // impact: a flash and a ring, then the slow beat
    const fl = el("circle", { cx: 500, cy: BASE - 16, r: 14, fill: "#fff", opacity: .95 }, g);
    const ring = el("circle", { cx: 500, cy: BASE - 16, r: 10, fill: "none", stroke: "#fff", "stroke-width": 6 }, g);
    anim(320, t => { fl.setAttribute("r", 14 + 26 * t); fl.setAttribute("opacity", (.95 * (1 - t)).toFixed(2)); }, easeOut).then(() => fl.remove());
    anim(900, t => { ring.setAttribute("r", 10 + 100 * t); ring.setAttribute("opacity", (1 - t).toFixed(2)); ring.setAttribute("stroke-width", 6 * (1 - t) + .5); }, easeOut).then(() => ring.remove());
    hideBall(); await wait(180);
    // bails fly off spinning in an arc; the stumps cartwheel back (away from the bowler = up the screen)
    bails.forEach((b, i) => { const dx = (i ? 1 : -1) * (22 + rnd(0, 8)), up = 38 + rnd(0, 10), spin = (i ? 1 : -1) * (520 + rnd(0, 200)), cx = +b.getAttribute("x") + 3.7, cy = BASE - H - 1.7;
      anim(1000, (t, r) => b.setAttribute("transform", `translate(${dx * r},${-up * Math.sin(PI * r) - 8 * r}) rotate(${spin * r} ${cx} ${cy})`), t => t); });
    [[-22, -3, -3], [-7, 0, -7], [18, 3, -3]].forEach(([rot, dx, dy], i) => { const cx = xs[i] + WD / 2;
      anim(900, t => st[i].setAttribute("transform", `translate(${dx * t},${dy * t}) rotate(${rot * t} ${cx} ${BASE})`), easeOut); });
    await wait(1000);
  }
  async function finish(caption, word) { fv.caption(caption); return { word }; }

  async function reset() {
    hideBall(); trail.setAttribute("opacity", 0); trailPts = []; camFollow = null;
    fieldTeam.forEach(g => tag(g, "")); restTags();
    marks.innerHTML = "";
    [...stumpsFar.children, ...stumpsNear.children].forEach(r => r.removeAttribute("transform"));
    if (bigSt) { const g = bigSt; bigSt = null; anim(400, t => g.setAttribute("opacity", 1 - t)).then(() => { g.remove(); stumpsFar.removeAttribute("opacity"); }); }
    [...fieldTeam, ...batTeam].forEach(g => g._halo.setAttribute("opacity", 0));
    await Promise.all([camTo(FULL, 1100), ...Object.keys(SPOTS).filter(k => F[k]).map(k => go(F[k], ...SPOTS[k], 1200)), go(bowler, ...BOWLER_HOME, 1400),
      go(striker, S.x + 12, S.y + 4, 800), go(nonstriker, NONS.x, NONS.y, 800)]);
  }


  /* ---------- over recap: every run of the over drawn on the grass (stays until cleared) */
  const marksG = el("g", {}, svg); svg.insertBefore(marksG, players);
  let marksOn = false, recapId = 0;
  function recapClear(ms = 600) { if (!marksOn) return Promise.resolve(); marksOn = false; recapId++; const g = [...marksG.childNodes, ...(typeof topG !== "undefined" ? topG.childNodes : [])]; const p0 = +(players.getAttribute("opacity") || 1); anim(ms, t => { if (!marksOn) players.setAttribute("opacity", (p0 + (1 - p0) * t).toFixed(2)); });
    return anim(ms, t => g.forEach(n => n.setAttribute("opacity", ((+n.dataset.o || 1) * (1 - t)).toFixed(2)))).then(() => g.forEach(n => n.remove())); }
  async function recapMarks(list, opt = {}) {
    marksG.innerHTML = ""; if (typeof topG !== "undefined") topG.innerHTML = ""; marksOn = true; const id = ++recapId;
    if (opt.cam !== false) camTo(FULL, 900);
    // lines are the hero: dim the grass a touch and fade the players back
    const dimR = el("circle", { cx: C.x, cy: C.y, r: R - 4, fill: "#020617", opacity: 0 }, marksG);  // inside the rope: the rope still flashes on 4s and 6s dimR.dataset.o = .22;
    anim(500, t => { if (id !== recapId) return; dimR.setAttribute("opacity", (.22 * t).toFixed(3)); players.setAttribute("opacity", (1 - .6 * t).toFixed(2)); });
    for (let i = 0; i < list.length; i++) {
      const s = list[i]; if (!marksOn || id !== recapId) return;
      if (opt.onShot) opt.onShot(i);
      const a = s.angle, L = rope(a), runs = +s.runs || 0;
      const r = runs >= 6 ? L + 34 : runs === 4 ? L - 4 : s.deep ? L * .78 : Math.min(L * .5, 70 + runs * 45);
      const [ex, ey] = at(a, r), mx = (S.x + ex) / 2, my = (S.y + ey) / 2 - (runs >= 6 ? 150 : runs === 4 ? 30 : 12);
      const colr = runs >= 6 ? "#d8b4fe" : runs === 4 ? "#4ade80" : "#ffffff", w = runs >= 4 ? 5 : 3.5, o = s.dim ? .35 : 1;
      const g = el("g", { opacity: o }, marksG); g.dataset.o = o;
      const gid = `rg${recapId}_${i}`;
      const gr = el("linearGradient", { id: gid, gradientUnits: "userSpaceOnUse", x1: S.x, y1: S.y, x2: ex.toFixed(0), y2: ey.toFixed(0) }, g);
      el("stop", { offset: 0, "stop-color": colr, "stop-opacity": .12 }, gr); el("stop", { offset: 1, "stop-color": colr, "stop-opacity": 1 }, gr);
      const d = `M${S.x} ${S.y} Q${mx.toFixed(0)} ${my.toFixed(0)} ${ex.toFixed(0)} ${ey.toFixed(0)}`;
      const draw = [];
      if (runs >= 6) draw.push(el("path", { d: `M${S.x} ${S.y} L${ex.toFixed(0)} ${ey.toFixed(0)}`, fill: "none", stroke: "#000", "stroke-width": 4, "stroke-linecap": "round", opacity: .22, pathLength: 1, "stroke-dasharray": 1, "stroke-dashoffset": 1 }, g)); // shadow on the grass: the six was in the air
      draw.push(el("path", { d, fill: "none", stroke: colr, "stroke-width": w + 8, "stroke-linecap": "round", opacity: .16, pathLength: 1, "stroke-dasharray": 1, "stroke-dashoffset": 1 }, g));
      draw.push(el("path", { d, fill: "none", stroke: `url(#${gid})`, "stroke-width": w, "stroke-linecap": "round", pathLength: 1, "stroke-dasharray": 1, "stroke-dashoffset": 1 }, g));
      const ms = opt.quick ? 170 : opt.fast ? 260 : runs >= 4 ? 800 : 560;
      await anim(ms, t => draw.forEach(p => p.setAttribute("stroke-dashoffset", 1 - t)), easeOut);
      if (runs >= 4) {
        el("circle", { cx: ex, cy: ey, r: 13, fill: colr, stroke: "#0f172a", "stroke-width": 2.5 }, g);
        el("text", { x: ex, y: ey + 5, "text-anchor": "middle", fill: "#0f172a", "font-family": "Inter, sans-serif", "font-weight": 800, "font-size": 15 }, g).textContent = runs;
      } else {  // 1s, 2s, 3s: the runs show while the line lands, then shrink to a dot (2026-12-02)
        const dot = el("circle", { cx: ex, cy: ey, r: 11, fill: colr, stroke: "#0f172a", "stroke-width": 2 }, g);
        const num = el("text", { x: ex, y: ey + 5, "text-anchor": "middle", fill: "#0f172a", "font-family": "Inter, sans-serif", "font-weight": 800, "font-size": 14 }, g);
        num.textContent = runs;
        setTimeout(() => anim(300, t => { dot.setAttribute("r", 11 - 5 * t); num.setAttribute("opacity", 1 - t); }).then(() => num.remove()), opt.quick ? 380 : 750);
      }
      if (!opt.fast && !opt.quick) { ripple(ex, ey, colr); ropeFlash(runs >= 4 ? colr : "#e2e8f0"); }  // the rope answers every ball of the recap
      else if (opt.fast && runs >= 4) { ripple(ex, ey, colr); ropeFlash(colr); }
      else if (opt.quick && runs >= 4) { ripple(ex, ey, colr); ropeFlash(colr); await wait(260); }  // batter recap: the rope lights on each four and six
      await wait(opt.quick ? 30 : opt.fast ? 60 : runs >= 4 ? 420 : 260);
    }
    if (opt.onShot && id === recapId) opt.onShot(list.length);
  }


  /* ---------- bowler: a spell on the field (runs conceded faint, wickets in red) and a catch moment */
  const topG = el("g", {}, svg);  // labels sit above the players
  function tagAt(x, y, text, colr = "#ef4444", g = topG) {
    const t = el("g", { transform: `translate(${x.toFixed(0)},${y.toFixed(0)})` }, g), w = text.length * 11 + 26;
    el("rect", { x: -w / 2, y: -46, width: w, height: 30, rx: 15, fill: "#0f172a", opacity: .92, stroke: colr, "stroke-width": 2.5 }, t);
    el("text", { y: -25, "text-anchor": "middle", fill: "#fff", "font-family": "Inter, sans-serif", "font-weight": 800, "font-size": 17 }, t).textContent = text;
    anim(260, k => t.setAttribute("opacity", k)); return t;
  }
  function wicketMark(w, big) {
    const L = rope(w.angle ?? PI / 2), g = el("g", {}, marksG), red = "#ef4444";
    const who = w.bat ? w.bat.split(" ").pop().toUpperCase() + " · " : "";
    if (w.how === "caught" && w.angle != null) {
      const r = w.deep ? L * .86 : Math.min(L * .42, 150), [x, y] = at(w.angle, r), [sx, sy] = at(w.angle, 46);
      const d = `M${sx.toFixed(0)} ${sy.toFixed(0)} Q${((sx + x) / 2).toFixed(0)} ${((sy + y) / 2 - 120).toFixed(0)} ${x.toFixed(0)} ${y.toFixed(0)}`;
      el("path", { d, fill: "none", stroke: red, "stroke-width": 5, "stroke-linecap": "round", "stroke-dasharray": "2 12", opacity: .95 }, g);
      el("circle", { cx: x, cy: y, r: big ? 30 : 22, fill: "none", stroke: red, "stroke-width": 5 }, g);
      el("circle", { cx: x, cy: y, r: big ? 13 : 10, fill: red, stroke: "#fff", "stroke-width": 3 }, g);
      ripple(x, y, red);
      return { g, x, y, tag: tagAt(x, y - (big ? 10 : 4), `${who}c ${w.fielder}`, red) };
    }
    // bowled / lbw / stumped: at the striker's stumps
    el("circle", { cx: S.x, cy: S.y + 14, r: 26, fill: "none", stroke: red, "stroke-width": 5 }, g);
    ripple(S.x, S.y + 14, red);
    const lab = w.how === "lbw" ? "LBW" : w.how === "stumped" ? "STUMPED" : w.how === "bowled" ? "BOWLED" : w.how === "caught" ? `c ${w.fielder}` : "OUT";
    return { g, x: S.x, y: S.y + 14, tag: tagAt(S.x, S.y - 8, who + lab, red) };
  }
  // an earlier wicket steps back: its label and lines fade, a small numbered red dot stays
  function wicketShrink(m, n) {
    const t = m.tag, g = m.g;
    anim(400, k => { t.setAttribute("opacity", 1 - k); g.setAttribute("opacity", 1 - k); }).then?.(() => { t.remove(); g.remove(); });
    setTimeout(() => { t.remove(); g.remove(); }, 450);
    const d = el("g", { opacity: 0 }, topG);
    el("circle", { cx: m.x, cy: m.y, r: 13, fill: "#ef4444", stroke: "#fff", "stroke-width": 3 }, d);
    el("text", { x: m.x, y: m.y + 6, "text-anchor": "middle", fill: "#fff", "font-family": "Inter, sans-serif", "font-weight": 900, "font-size": 16 }, d).textContent = n;
    anim(400, k => d.setAttribute("opacity", k));
  }
  async function recapSpell(balls, opt = {}) {
    // runs conceded first, quick and faint (where they went), then each wicket in red, one at a time
    await recapMarks(balls.filter(b => b.angle != null && b.runs > 0).map(b => ({ dim: true, ...b })), { quick: true, labels: false, cam: opt.cam });
    const id = recapId, ws = balls.filter(b => b.wicket); let prev = null;
    for (let i = 0; i < ws.length; i++) {
      if (id !== recapId) return;
      const w = ws[i];
      if (prev) wicketShrink(prev, i);
      opt.onWicket?.(i, w);
      prev = wicketMark({ ...w.wicket, angle: w.angle, deep: w.deep, bat: w.bat }); ropeFlash("#ef4444");
      await wait(2200);
    }
    if (id !== recapId) return;
    if (prev && ws.length > 1) wicketShrink(prev, ws.length);
    opt.onEnd?.();
  }
  async function catchMoment(w) {
    marksG.innerHTML = ""; topG.innerHTML = ""; marksOn = true; recapId++;
    const L = rope(w.angle), r = w.deep ? L * .86 : Math.min(L * .42, 150), [x, y] = at(w.angle, r);
    camTo([x - 330, y - 280, 660, 568], 900); await wait(950);
    wicketMark({ ...w, how: "caught" }, true);
    tagAt(x, y + 92, where(w.angle, w.deep), "#fde047");
    ropeFlash("#ef4444"); await wait(2600);
    camTo(FULL, 1100);
  }
  let queue = Promise.resolve();
  const fv = window.fieldView = {
    caption: t => { const c = document.getElementById("fcap"); if (c) c.textContent = t; },
    ropeFlash, colours, state: setState, field: setField, recap: recapMarks, recapClear, recapSpell, catchMoment,
    ball(e) { poke(); adPicture(); const run = queue.then(() => { busy = true; poke(); DRAWS = []; lastPlay = { e, draws: DRAWS }; return play(e).finally(() => { DRAWS = null; }); }); queue = run.then(() => wait(700)).then(reset).catch(err => console.error(err)).finally(() => { busy = false; poke(); }); return run.catch(err => (console.error(err), {})); },
    // the last ball again, slowed down, the camera close on it, under a REPLAY badge
    replay(slow = 2.2) {
      if (!lastPlay) return Promise.resolve();
      const L = lastPlay, box = host.parentNode;
      const run = queue.then(async () => {
        busy = true;
        if (getComputedStyle(box).position === "static") box.style.position = "relative";
        const badge = document.createElement("div"); badge.className = "fvreplay";
        badge.innerHTML = '<span class="dot"></span>REPLAY<small>slow motion</small>'; box.appendChild(badge);
        host.classList.add("replaying"); adSwap(true);
        SLOW = slow; STEADY = false; REDRAW = L.draws.slice();
        try { await play(L.e); await wait(350); }
        finally { SLOW = 1; STEADY = STEADY0; REDRAW = null; badge.remove(); host.classList.remove("replaying"); adSwap(false); }
      });
      queue = run.then(() => wait(300)).then(reset).catch(err => console.error(err)).finally(() => { busy = false; });
      return run.catch(err => console.error(err));
    },
  };
  const css = document.createElement("style");
  css.textContent = `.fvreplay{position:absolute;top:70px;left:44px;z-index:5;display:flex;align-items:center;gap:10px;padding:8px 16px;border-radius:10px;
    background:#dc2626;color:#fff;font:800 26px/1 Inter,sans-serif;letter-spacing:.08em;box-shadow:0 4px 18px rgba(0,0,0,.35)}
  .fvreplay small{font:600 17px/1 Inter,sans-serif;letter-spacing:.02em;opacity:.9;text-transform:none}
  .fvreplay .dot{width:12px;height:12px;border-radius:50%;background:#fff;animation:fvblink 1s steps(2) infinite}
  @keyframes fvblink{50%{opacity:0}}
  #fv.replaying{box-shadow:inset 0 0 0 5px #dc2626}
  #fv{contain:layout paint}.fvsvg{will-change:transform}`;
  document.head.appendChild(css);
})();
