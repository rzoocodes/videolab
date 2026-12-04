window.ready=document.fonts.ready.then(()=>{const NS="http://www.w3.org/2000/svg",PI=Math.PI,C={x:500,y:420},R=390,S={x:500,y:334},FULL=[0,0,1000,860],host=$("fv");const el=(tag,attrs={},parent)=>{const n=document.createElementNS(NS,tag);for(const k in attrs)n.setAttribute(k,attrs[k]);if(parent)parent.appendChild(n);return n};
const _r=Math.random;let sd=7;Math.random=()=>(sd=sd*16807%2147483647)/2147483647;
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
  el("textPath", { href: "#adring" }, ad).textContent = "CRICKET  •  HIGHLIGHTS  •  ".repeat(16);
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
Math.random=_r;svg.setAttribute("width",3480);svg.setAttribute("height",2992);const im=new Image();im.src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(new XMLSerializer().serializeToString(svg));return im.decode().then(()=>{const c=document.createElement("canvas");c.width=3480;c.height=2992;c.getContext("2d").drawImage(im,0,0);host.replaceChildren(c)})});
