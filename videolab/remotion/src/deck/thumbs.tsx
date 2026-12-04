// Thumbnail templates for tech videos (VideoLab Studio > Thumbnail), from what works on
// youtube.com/@aishwaryasrinivasan: a diagram + a promise ("Explained in 7 Mins!"), 1-3 highlighted words,
// logos as the subject, old-vs-new, clean backgrounds. No face needed. 1280x720 still ("DeckThumb").
import React from 'react';
import {AbsoluteFill} from 'remotion';
import rough from 'roughjs';
import * as SI from 'simple-icons';
import {fontFamily} from './fonts';

export type ThumbTemplate = 'board' | 'logos' | 'vs' | 'word';
export type ThumbProps = {
  template: ThumbTemplate;
  title: string;                 // 2-5 words
  highlight?: string | null;     // word(s) of the title that get the highlight box
  badge?: string | null;         // "Explained in 7 Mins!" (empty = none)
  nodes?: string[] | null;       // board: diagram steps (from the video's Flow part)
  left?: string | null;          // vs: old way
  right?: string | null;         // vs: new way
  logos?: string[] | null;       // logos / word: brand names (simple-icons) — first = the main one
  bg?: 'auto' | 'light' | 'dark' | null;
  colors?: {a?: string | null; b?: string | null; c?: string | null} | null;
  font?: string | null;
};

type Cols = {a: string; b: string; c: string};
const YELLOW = '#FFE100';
const RED = '#E3262B';
const INK = '#0b0b0f';

// ------------------------------------------------------------------ logos (simple-icons, CC0)
type Icon = {title: string; hex: string; path: string};
const norm = (s: string) => s.toLowerCase().replace(/\+/g, 'plus').replace(/\./g, 'dot').replace(/#/g, 'sharp').replace(/&/g, 'and').replace(/[^a-z0-9]/g, '');
let INDEX: Map<string, Icon> | null = null;
export const findIcon = (name?: string | null): Icon | null => {
  if (!name) return null;
  if (!INDEX) {
    INDEX = new Map();
    for (const v of Object.values(SI) as unknown[]) {
      const i = v as Icon & {slug?: string};
      if (i && typeof i === 'object' && i.path && i.title) {
        INDEX.set(norm(i.title), i);
        if (i.slug) INDEX.set(i.slug, i);
      }
    }
  }
  return INDEX.get(norm(name)) ?? null;
};

/** app-icon tile: brand colour gradient, white logo, glossy top, soft shadow; unknown names get their initials */
const Tile: React.FC<{name: string; size: number; tilt?: number; style?: React.CSSProperties; fam: string}> = ({name, size, tilt = 0, style, fam}) => {
  const ic = findIcon(name);
  const hex = ic ? `#${ic.hex}` : '#334155';
  const light = ic ? parseInt(ic.hex.slice(0, 2), 16) * 0.3 + parseInt(ic.hex.slice(2, 4), 16) * 0.59 + parseInt(ic.hex.slice(4, 6), 16) * 0.11 > 200 : false;
  return (
    <div style={{position: 'absolute', width: size, height: size, borderRadius: size * 0.24, transform: `rotate(${tilt}deg)`,
      background: `linear-gradient(160deg, ${hex}, ${shade(hex, -0.28)})`, boxShadow: `0 ${size * 0.12}px ${size * 0.3}px rgba(15,23,42,0.35), inset 0 ${size * 0.03}px 0 rgba(255,255,255,0.35)`,
      display: 'flex', alignItems: 'center', justifyContent: 'center', overflow: 'hidden', ...style}}>
      <div style={{position: 'absolute', left: 0, right: 0, top: 0, height: '48%', background: 'linear-gradient(180deg, rgba(255,255,255,0.28), rgba(255,255,255,0))'}} />
      {ic ? (
        <svg viewBox="0 0 24 24" width={size * 0.56} height={size * 0.56}><path d={ic.path} fill={light ? INK : '#fff'} /></svg>
      ) : (
        <span style={{fontFamily: fam, fontWeight: 900, fontSize: size * 0.36, color: '#fff'}}>{initials(name)}</span>
      )}
    </div>
  );
};
const initials = (s: string) => s.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
const shade = (hex: string, k: number) => {
  const n = parseInt(hex.slice(1), 16);
  const f = (c: number) => Math.max(0, Math.min(255, Math.round(c + (k < 0 ? c * k : (255 - c) * k))));
  return `rgb(${f(n >> 16)}, ${f((n >> 8) & 255)}, ${f(n & 255)})`;
};

// ------------------------------------------------------------------ text with highlight boxes
const Title: React.FC<{text: string; hi?: string | null; size: number; color: string; hiBg: string; hiInk: string; fam: string; align?: 'left' | 'center'; upper?: boolean; maxW: number}> =
  ({text, hi, size: base, color, hiBg, hiInk, fam, align = 'left', upper = true, maxW}) => {
    let size = base;
    // never wider than maxW: shrink until the longest word fits (bold caps ≈ 0.72 em per letter)
    const longest = Math.max(1, ...text.split(/\s+/).map((w) => w.length));
    size = Math.min(size, maxW / (longest * (upper ? 0.74 : 0.62)));
    const hiWords = new Set((hi ?? '').toLowerCase().split(/\s+/).filter(Boolean).map((w) => w.replace(/[^a-z0-9]/g, '')));
    const words = text.split(/\s+/).filter(Boolean);
    return (
      <div style={{display: 'flex', flexWrap: 'wrap', justifyContent: align === 'center' ? 'center' : 'flex-start', gap: `${size * 0.1}px ${size * 0.24}px`, maxWidth: maxW,
        fontFamily: fam, fontWeight: 900, fontSize: size, lineHeight: 1.0, letterSpacing: -size * 0.015, textTransform: upper ? 'uppercase' : 'none'}}>
        {words.map((w, i) => {
          const on = hiWords.has(w.toLowerCase().replace(/[^a-z0-9]/g, ''));
          return <span key={i} style={on ? {background: hiBg, color: hiInk, padding: `${size * 0.04}px ${size * 0.12}px ${size * 0.02}px`, borderRadius: size * 0.08,
            boxDecorationBreak: 'clone'} : {color}}>{w}</span>;
        })}
      </div>
    );
  };

/** "Explained in 7 Mins!" — the time promise, the part after "in" on yellow */
const Badge: React.FC<{text: string; fam: string; dark?: boolean; style?: React.CSSProperties}> = ({text, fam, dark, style}) => {
  if (!text) return null;
  // the time promise gets the yellow box: "7 Mins!" / "7 min" (else everything after "in")
  const m = text.match(/^(.*?)(\d+\s*(?:mins?|minutes?)\b!?)(.*)$/i) ?? text.match(/^(.*?\bin\b\s*)(.+)()$/i);
  return (
    <div style={{position: 'absolute', display: 'flex', alignItems: 'center', fontFamily: fam, fontWeight: 800, fontSize: 46, color: dark ? '#fff' : INK,
      transform: 'rotate(-2deg)', ...style}}>
      {m ? <>{m[1]}<span style={{background: YELLOW, color: INK, padding: '2px 14px', borderRadius: 8, margin: '0 10px'}}>{m[2]}</span>{m[3]}</> : text}
    </div>
  );
};

// ------------------------------------------------------------------ backgrounds
const Light: React.FC = () => (
  <AbsoluteFill style={{background: 'linear-gradient(135deg, #ffffff 0%, #f1f4fb 55%, #e9eefc 100%)'}}>
    <AbsoluteFill style={{backgroundImage: 'linear-gradient(rgba(15,23,42,0.045) 1px, transparent 1px), linear-gradient(90deg, rgba(15,23,42,0.045) 1px, transparent 1px)', backgroundSize: '40px 40px'}} />
  </AbsoluteFill>
);
const Dark: React.FC<{glow: string}> = ({glow}) => (
  <AbsoluteFill style={{background: `radial-gradient(circle at 72% 50%, ${glow}55 0%, rgba(11,15,26,0) 45%), #0b0f1a`}} />
);
const Whiteboard: React.FC = () => (
  <AbsoluteFill style={{background: 'linear-gradient(180deg, #c9ccd1, #9aa0a8)', padding: 16}}>
    <div style={{flex: 1, borderRadius: 6, background: 'radial-gradient(circle at 50% 40%, #ffffff 0%, #f3f3ef 70%, #e9e9e3 100%)',
      boxShadow: 'inset 0 0 0 2px rgba(0,0,0,0.08), inset 0 0 60px rgba(0,0,0,0.06)'}} />
  </AbsoluteFill>
);

// ------------------------------------------------------------------ hand-drawn bits for the board (static rough.js)
const gen = rough.generator();
const RoughPaths: React.FC<{d: ReturnType<typeof gen.rectangle>}> = ({d}) => (
  <>{gen.toPaths(d).map((p, i) => <path key={i} d={p.d} stroke={p.stroke} strokeWidth={p.strokeWidth} fill={p.fill ?? 'none'} strokeLinecap="round" />)}</>
);

// ------------------------------------------------------------------ the 4 templates
const Board: React.FC<{p: ThumbProps; fam: string; C: Cols}> = ({p, fam, C}) => {
  const nodes = (p.nodes?.length ? p.nodes : ['Step 1', 'Step 2', 'Step 3']).slice(0, 4);
  const n = nodes.length;
  const W = 1280, bw = n === 4 ? 250 : n === 2 ? 380 : 320, gap = (W - 120 - bw * n) / Math.max(1, n - 1), y = 280, bh = 210;
  const cols = [C.a, C.b, C.c, '#16a34a'];
  return (
    <>
      <Whiteboard />
      <div style={{position: 'absolute', left: 64, top: 52}}>
        <Title text={p.title} hi={p.highlight} size={84} color={INK} hiBg={YELLOW} hiInk={INK} fam={fam} maxW={1150} />
      </div>
      <svg width={1280} height={720} style={{position: 'absolute', left: 0, top: 0}}>
        {nodes.map((_, i) => {
          const x = 60 + i * (bw + gap);
          return (
            <g key={i}>
              <RoughPaths d={gen.rectangle(x, y, bw, bh, {stroke: cols[i % 4], strokeWidth: 4, roughness: 1.4, seed: 7 + i * 13,
                fill: `${cols[i % 4]}22`, fillStyle: 'hachure', hachureGap: 10, fillWeight: 1.6})} />
              <RoughPaths d={gen.circle(x + 26, y - 8, 44, {stroke: INK, strokeWidth: 3, roughness: 1.2, seed: 3 + i, fill: '#fff', fillStyle: 'solid'})} />
              {i < n - 1 ? <RoughPaths d={gen.linearPath([[x + bw + 12, y + bh / 2], [x + bw + gap - 14, y + bh / 2]], {stroke: INK, strokeWidth: 4, roughness: 1.1, seed: 40 + i})} /> : null}
              {i < n - 1 ? <RoughPaths d={gen.linearPath([[x + bw + gap - 32, y + bh / 2 - 16], [x + bw + gap - 14, y + bh / 2], [x + bw + gap - 32, y + bh / 2 + 16]], {stroke: INK, strokeWidth: 4, roughness: 0.8, seed: 60 + i})} /> : null}
            </g>
          );
        })}
      </svg>
      {nodes.map((t, i) => {
        const x = 60 + i * (bw + gap);
        return (
          <React.Fragment key={i}>
            <div style={{position: 'absolute', left: x + 4, top: y - 30, width: 44, textAlign: 'center', fontFamily: fam, fontWeight: 900, fontSize: 28, color: INK}}>{i + 1}</div>
            <div style={{position: 'absolute', left: x, top: y, width: bw, height: bh, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center',
              fontFamily: fam, fontWeight: 900, fontSize: t.length > 12 ? 40 : 52, color: INK, padding: '0 14px', lineHeight: 1.05}}>{t}</div>
          </React.Fragment>
        );
      })}
      <Badge text={p.badge ?? ''} fam={fam} style={{left: 64, bottom: 64}} />
    </>
  );
};

const Logos: React.FC<{p: ThumbProps; fam: string; dark: boolean; C: Cols}> = ({p, fam, dark, C}) => {
  const [main, ...rest] = (p.logos?.length ? p.logos : [p.title.split(/\s+/)[0]]).slice(0, 4);
  const cx = 1050, cy = 400, big = 260;
  // small logos in a column left of the big one, joined to it by dotted curves
  const ys = rest.length === 1 ? [340] : rest.length === 2 ? [230, 470] : [140, 320, 500];
  const spots = rest.map((_, i) => [700, ys[i]]);
  return (
    <>
      {dark ? <Dark glow={C.a} /> : <Light />}
      <div style={{position: 'absolute', left: 60, top: 0, bottom: 150, display: 'flex', alignItems: 'center'}}>
        <Title text={p.title} hi={p.highlight} size={p.title.length > 18 ? 84 : 100} color={dark ? '#fff' : INK} hiBg={dark ? YELLOW : RED} hiInk={dark ? INK : '#fff'} fam={fam} maxW={560} />
      </div>
      <svg width={1280} height={720} style={{position: 'absolute', left: 0, top: 0}}>
        {spots.map(([x, y], i) => (
          <g key={i}>
            <path d={`M ${x + 60} ${y + 60} C ${(x + cx) / 2} ${y + 60}, ${(x + cx) / 2 - 40} ${cy}, ${cx - big / 2 + 20} ${cy}`} stroke={dark ? 'rgba(255,255,255,0.6)' : '#475569'}
              strokeWidth={5} strokeDasharray="4 14" strokeLinecap="round" fill="none" />
            <circle cx={cx - big / 2 + 16} cy={cy} r={9} fill={C.a} />
          </g>
        ))}
      </svg>
      {spots.map(([x, y], i) => <Tile key={i} name={rest[i]} size={120} tilt={i % 2 ? 6 : -6} style={{left: x, top: y}} fam={fam} />)}
      <Tile name={main} size={big} tilt={-4} style={{left: cx - big / 2, top: cy - big / 2}} fam={fam} />
      <Badge text={p.badge ?? ''} fam={fam} dark={dark} style={{left: 60, bottom: 60}} />
    </>
  );
};

const Versus: React.FC<{p: ThumbProps; fam: string; dark: boolean}> = ({p, fam, dark}) => {
  const L = p.left || 'Old way', R = p.right || 'New way';
  const ink = dark ? '#fff' : INK;
  const mark = (ok: boolean) => (
    <div style={{position: 'absolute', right: -22, top: -22, width: 70, height: 70, borderRadius: 35, background: ok ? '#16a34a' : RED, border: '5px solid #fff',
      display: 'flex', alignItems: 'center', justifyContent: 'center', boxShadow: '0 8px 20px rgba(0,0,0,0.25)'}}>
      <svg viewBox="0 0 24 24" width={38} height={38} fill="none" stroke="#fff" strokeWidth={4} strokeLinecap="round" strokeLinejoin="round">
        {ok ? <path d="M5 12.5 10 17 19 7" /> : <path d="M6 6l12 12M18 6 6 18" />}
      </svg>
    </div>
  );
  const side = (name: string, x: number, ok: boolean) => (
    <div style={{position: 'absolute', left: x, top: 210, width: 380, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 26}}>
      <div style={{position: 'relative', width: 230, height: 230}}>
        <Tile name={name} size={230} style={{left: 0, top: 0, filter: ok ? 'none' : 'grayscale(0.55)'}} fam={fam} />
        {mark(ok)}
      </div>
      <div style={{fontFamily: fam, fontWeight: 900, fontSize: name.length > 14 ? 44 : 54, color: ink, textAlign: 'center', textTransform: 'uppercase', lineHeight: 1.0,
        textDecoration: ok ? 'none' : `line-through 4px ${RED}`, opacity: ok ? 1 : 0.8}}>{name}</div>
    </div>
  );
  return (
    <>
      {dark ? <Dark glow="#16a34a" /> : <Light />}
      <div style={{position: 'absolute', left: 0, right: 0, top: 48, display: 'flex', justifyContent: 'center'}}>
        <Title text={p.title} hi={p.highlight} size={78} color={ink} hiBg={YELLOW} hiInk={INK} fam={fam} align="center" maxW={1150} />
      </div>
      {side(L, 120, false)}
      <svg width={1280} height={720} style={{position: 'absolute', left: 0, top: 0}}>
        <path d="M 520 330 C 600 270, 680 270, 750 320" stroke={ink} strokeWidth={10} fill="none" strokeLinecap="round" />
        <path d="M 722 290 L 756 324 L 712 338" stroke={ink} strokeWidth={10} fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {side(R, 780, true)}
      <Badge text={p.badge ?? ''} fam={fam} dark={dark} style={{left: 0, right: 0, bottom: 44, justifyContent: 'center'}} />
    </>
  );
};

const Word: React.FC<{p: ThumbProps; fam: string; dark: boolean; C: Cols}> = ({p, fam, dark, C}) => {
  const main = p.logos?.[0] || p.title.split(/\s+/)[0];
  return (
    <>
      {dark ? <Dark glow={findIcon(main) ? `#${findIcon(main)!.hex}` : C.a} /> : <Light />}
      <div style={{position: 'absolute', left: 64, top: 0, bottom: 120, display: 'flex', alignItems: 'center'}}>
        <Title text={p.title} hi={p.highlight} size={p.title.length > 16 ? 112 : 140} color={dark ? '#fff' : INK} hiBg={YELLOW} hiInk={INK} fam={fam} maxW={720} />
      </div>
      <Tile name={main} size={380} tilt={6} style={{left: 820, top: 150}} fam={fam} />
      <Badge text={p.badge ?? ''} fam={fam} dark={dark} style={{left: 64, bottom: 64}} />
    </>
  );
};

/** no logos chosen: the title's words that are known brands (e.g. "Docker kya hai?" -> Docker) */
const autoLogos = (p: ThumbProps) => p.logos?.length ? p.logos : p.title.split(/\s+/).map((w) => w.replace(/[^\w.+#]/g, '')).filter((w) => w.length > 1 && findIcon(w));

export const DeckThumb: React.FC<ThumbProps> = (props) => {
  const p = {...props, logos: autoLogos(props)};
  const fam = fontFamily(p.font);
  const C = {a: p.colors?.a || '#2563eb', b: p.colors?.b || '#ea580c', c: p.colors?.c || '#dc2626'};
  const dark = p.bg === 'dark' || (p.bg !== 'light' && p.template === 'word');
  return (
    <AbsoluteFill style={{overflow: 'hidden', fontSynthesis: 'none'}}>
      {p.template === 'logos' ? <Logos p={p} fam={fam} dark={dark} C={C} />
        : p.template === 'vs' ? <Versus p={p} fam={fam} dark={dark} />
        : p.template === 'word' ? <Word p={p} fam={fam} dark={dark} C={C} />
        : <Board p={p} fam={fam} C={C} />}
    </AbsoluteFill>
  );
};

export const thumbDemo: ThumbProps = {
  template: 'board', title: 'Docker Explained', highlight: 'Docker', badge: 'Explained in 7 Mins!',
  nodes: ['Dockerfile', 'Image', 'Container'], left: 'Virtual Machine', right: 'Docker', logos: ['Docker', 'GitHub', 'Kubernetes', 'Node.js'], bg: 'auto',
};
