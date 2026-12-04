/**
 * Animation kit for custom tech explainers (projects/<tech project>/inbox/<video>/animation.tsx).
 *
 * An animation is a React component `export default (props: TechProps) => ...` that draws ONLY the stage
 * (the diagram). VideoLab's Tech composition adds the background, voice, music, captions, Shorts hook and
 * handle around it.
 *
 * Timing: everything is a pure function of the frame. `useStage(props)` gives
 *   frame  - the global frame (also correct inside a Short, which is a slice of the long video)
 *   S[i]   - the frame where narration part i starts (from your recording)
 *   sp(f)  - a 0→1 spring starting at frame f;  fade(a, b) - 0→1 linear between frames a and b
 *   vertical, W, H - 16:9 = 1920x1080, Shorts = 1080x1920 (lay out with `pick(horizontal, vertical)`)
 * Draw inside <Stage> (an SVG in W x H coordinates); use <Html> for text blocks.
 *
 * Editable texts: `export const TEXT = {"title": "…"};` (JSON style) in animation.tsx, then
 * `const t = useText(props, TEXT)`. They show up in the Studio's props editor and can be saved there.
 */
import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {BODY, HEAD, MONO} from './theme';
import type {TechProps} from './types';

export {BODY, HEAD, MONO};

export const C = {
  cyan: '#22d3ee',
  violet: '#a78bfa',
  green: '#34d399',
  orange: '#fb923c',
  red: '#f87171',
  yellow: '#facc15',
  slate: '#64748b',
  muted: '#8b95ad',
  text: '#e8edf7',
  line: 'rgba(255,255,255,0.14)',
  panel: 'rgba(13,18,32,0.94)',
  bg: '#070b16',
};

export type Pt = {x: number; y: number};

export const ease = (p: number) => {
  const q = Math.min(1, Math.max(0, p));
  return q < 0.5 ? 2 * q * q : 1 - Math.pow(-2 * q + 2, 2) / 2;
};
export const lerp = (a: Pt, b: Pt, p: number): Pt => {
  const e = ease(p);
  return {x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e};
};
/** Position `t` frames into a trip along `points`, `hop` frames per leg; null when not travelling. */
export const travel = (points: Pt[], hop: number, t: number): Pt | null => {
  if (t < 0 || t > hop * (points.length - 1)) return null;
  const i = Math.min(points.length - 2, Math.floor(t / hop));
  return lerp(points[i], points[i + 1], (t - i * hop) / hop);
};
/** Shorten the segment a→b by `da` at a and `db` at b (lines that stop at a box edge). */
export const trim = (a: Pt, b: Pt, da: number, db: number): [Pt, Pt] => {
  const dx = b.x - a.x, dy = b.y - a.y, L = Math.hypot(dx, dy) || 1;
  return [{x: a.x + (dx * da) / L, y: a.y + (dy * da) / L}, {x: b.x - (dx * db) / L, y: b.y - (dy * db) / L}];
};

export const useStage = (props: TechProps) => {
  const local = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const frame = local + (props.offset ?? 0);
  const S = props.partStarts ?? props.scenes.map((s) => s.from);
  const vertical = height > width;
  const sp = (at: number, damping = 14) => spring({frame: frame - at, fps, config: {damping}, durationInFrames: 30});
  const fade = (a: number, b: number) =>
    interpolate(frame, [a, b], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  /** index of the narration part being spoken now */
  const part = Math.max(0, S.filter((s) => s <= frame).length - 1);
  const end = (props.offset ?? 0) + props.durationInFrames;
  return {frame, local, fps, S, part, end, vertical, W: vertical ? 1080 : 1920, H: vertical ? 1920 : 1080, sp, fade,
    pick: <T,>(h: T, v: T) => (vertical ? v : h)};
};

/** On-screen texts: the animation's `TEXT` defaults, overridden by what was saved in the Studio. */
export const useText = <T extends Record<string, string>>(props: TechProps, defaults: T): T => ({...defaults, ...(props.text ?? {})} as T);

export const Stage: React.FC<{W: number; H: number; children: React.ReactNode}> = ({W, H, children}) => (
  <svg viewBox={`0 0 ${W} ${H}`} style={{position: 'absolute', inset: 0, width: '100%', height: '100%'}}>{children}</svg>
);

/** HTML layer in stage pixels (for text blocks). */
export const Html: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => (
  <AbsoluteFill style={style}>{children}</AbsoluteFill>
);

export const Line: React.FC<{a: Pt; b: Pt; da?: number; db?: number; color?: string; dashed?: boolean; opacity?: number; width?: number}> = ({
  a, b, da = 0, db = 0, color = C.line, dashed, opacity = 1, width = 3,
}) => {
  const [p, q] = trim(a, b, da, db);
  return <line x1={p.x} y1={p.y} x2={q.x} y2={q.y} stroke={color} strokeWidth={width} strokeDasharray={dashed ? '10 12' : undefined} opacity={opacity} />;
};

export const Arrow: React.FC<{a: Pt; b: Pt; da?: number; db?: number; color?: string; opacity?: number}> = ({a, b, da = 0, db = 0, color = C.muted, opacity = 1}) => {
  const [p, q] = trim(a, b, da, db);
  const ang = Math.atan2(q.y - p.y, q.x - p.x);
  const h = 16;
  return (
    <g opacity={opacity}>
      <line x1={p.x} y1={p.y} x2={q.x - Math.cos(ang) * 6} y2={q.y - Math.sin(ang) * 6} stroke={color} strokeWidth={3} />
      <path d={`M ${q.x} ${q.y} L ${q.x - h * Math.cos(ang - 0.45)} ${q.y - h * Math.sin(ang - 0.45)} L ${q.x - h * Math.cos(ang + 0.45)} ${q.y - h * Math.sin(ang + 0.45)} Z`} fill={color} />
    </g>
  );
};

/** A node card. `s` = appear progress (0..1, e.g. sp(S[1])), `rot` tips it over (degrees, around its corner). */
export const Box: React.FC<{
  at: Pt; w?: number; h?: number; label: string; color?: string; s?: number; rot?: number; glow?: number; dy?: number;
  children?: React.ReactNode;
}> = ({at, w = 260, h = 150, label, color = C.cyan, s = 1, rot = 0, glow = 0, dy = 0, children}) => (
  <g transform={`translate(${at.x} ${at.y + dy}) rotate(${rot} ${w / 2} ${h / 2}) scale(${s})`} opacity={Math.min(1, s * 1.4)}>
    <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={20} fill={C.panel} stroke={color} strokeWidth={3}
      style={{filter: `drop-shadow(0 0 ${8 + glow * 30}px ${color}${glow > 0.05 ? 'aa' : '55'})`}} />
    <text x={0} y={-h / 2 + 42} textAnchor="middle" fontFamily={HEAD} fontWeight={700} fontSize={30} fill={C.text}>{label}</text>
    {children}
  </g>
);

/** Small text inside a Box (y relative to the box centre). */
export const BoxText: React.FC<{y: number; color?: string; size?: number; children: React.ReactNode}> = ({y, color = C.muted, size = 22, children}) => (
  <text x={0} y={y} textAnchor="middle" fontFamily={MONO} fontSize={size} fill={color}>{children}</text>
);

/** Row of load pips (open connections, queue depth …). */
export const Pips: React.FC<{n: number; max?: number; color?: string; y?: number}> = ({n, max = 8, color = C.cyan, y = 4}) => (
  <g>
    {Array.from({length: max}).map((_, i) => (
      <rect key={i} x={-((max * 22 - 6) / 2) + i * 22} y={y} width={16} height={16} rx={4} fill={i < Math.min(n, max) ? color : 'rgba(255,255,255,0.08)'} />
    ))}
  </g>
);

const Person: React.FC<{x: number; y: number; c: string}> = ({x, y, c}) => (
  <g>
    <circle cx={x} cy={y - 16} r={13} fill={c} />
    <path d={`M ${x - 22} ${y + 26} Q ${x - 22} ${y + 2} ${x} ${y + 2} Q ${x + 22} ${y + 2} ${x + 22} ${y + 26} Z`} fill={c} />
  </g>
);

export const Users: React.FC<{at: Pt; label?: string; opacity?: number}> = ({at, label = 'Users', opacity = 1}) => (
  <g opacity={opacity}>
    <Person x={at.x - 50} y={at.y + 10} c={C.slate} />
    <Person x={at.x + 50} y={at.y + 10} c={C.slate} />
    <Person x={at.x} y={at.y - 5} c="#cbd5e1" />
    <text x={at.x} y={at.y + 85} textAnchor="middle" fontFamily={HEAD} fontWeight={700} fontSize={30} fill="#94a3b8">{label}</text>
  </g>
);

export const Database: React.FC<{at: Pt; label?: string; color?: string; s?: number}> = ({at, label = 'Database', color = C.violet, s = 1}) => (
  <g transform={`translate(${at.x} ${at.y}) scale(${s})`} opacity={Math.min(1, s * 1.4)}>
    <path d="M -80 -50 L -80 50 A 80 24 0 0 0 80 50 L 80 -50" fill={C.panel} stroke={color} strokeWidth={3} />
    <ellipse cx={0} cy={-50} rx={80} ry={24} fill={C.panel} stroke={color} strokeWidth={3} />
    <path d="M -80 0 A 80 24 0 0 0 80 0" fill="none" stroke={color} strokeWidth={2} opacity={0.5} />
    <text x={0} y={115} textAnchor="middle" fontFamily={HEAD} fontWeight={700} fontSize={28} fill={C.text}>{label}</text>
  </g>
);

/** A queue: `n` items waiting (newest on the left). */
export const Queue: React.FC<{at: Pt; n: number; label?: string; color?: string; slots?: number; s?: number}> = ({at, n, label = 'Queue', color = C.orange, slots = 6, s = 1}) => (
  <g transform={`translate(${at.x} ${at.y}) scale(${s})`} opacity={Math.min(1, s * 1.4)}>
    <rect x={-slots * 22 - 10} y={-36} width={slots * 44 + 20} height={72} rx={16} fill={C.panel} stroke={C.line} strokeWidth={3} />
    {Array.from({length: slots}).map((_, i) => (
      <rect key={i} x={-slots * 22 + i * 44} y={-24} width={36} height={48} rx={8} fill={i >= slots - Math.min(n, slots) ? color : 'rgba(255,255,255,0.06)'} />
    ))}
    <text x={0} y={80} textAnchor="middle" fontFamily={HEAD} fontWeight={700} fontSize={28} fill={C.text}>{label}</text>
  </g>
);

/** A moving request / message. `n` = number label, `tag` = 1-letter label. */
export const Dot: React.FC<{at: Pt | null; color?: string; r?: number; n?: number; tag?: string; opacity?: number}> = ({at, color = C.cyan, r, n, tag, opacity = 1}) => {
  if (!at) return null;
  const rad = r ?? (n !== undefined || tag ? 21 : 10);
  return (
    <g opacity={opacity}>
      <circle cx={at.x} cy={at.y} r={rad} fill={color} style={{filter: `drop-shadow(0 0 10px ${color})`}} />
      {n !== undefined || tag ? (
        <text x={at.x} y={at.y + 8} textAnchor="middle" fontFamily={MONO} fontWeight={700} fontSize={22} fill={C.bg}>{tag ?? n}</text>
      ) : null}
    </g>
  );
};

/** Outline ring (health check ping, broadcast …). */
export const Ring: React.FC<{at: Pt | null; color?: string; r?: number}> = ({at, color = C.violet, r = 14}) =>
  at ? <circle cx={at.x} cy={at.y} r={r} fill="none" stroke={color} strokeWidth={4} /> : null;

export const Label: React.FC<{at: Pt; text: string; color?: string; size?: number; anchor?: 'start' | 'middle' | 'end'; mono?: boolean; opacity?: number}> = ({
  at, text, color = C.muted, size = 24, anchor = 'middle', mono = true, opacity = 1,
}) => (
  <text x={at.x} y={at.y} textAnchor={anchor} fontFamily={mono ? MONO : HEAD} fontWeight={mono ? 400 : 700} fontSize={size} fill={color} opacity={opacity}>{text}</text>
);

/** Section label in the top-left corner (e.g. ROUND ROBIN). Pass p = sp(start). */
export const Chip: React.FC<{text: string; color?: string; p?: number; vertical?: boolean}> = ({text, color = C.cyan, p = 1, vertical}) => (
  <div style={{position: 'absolute', left: vertical ? '50%' : 90, top: vertical ? 330 : 70, opacity: p,
    transform: `${vertical ? 'translateX(-50%) ' : ''}translateY(${(1 - p) * -20}px)`,
    fontFamily: MONO, fontWeight: 700, fontSize: 30, letterSpacing: 3, color, padding: '12px 22px',
    border: `2px solid ${color}`, borderRadius: 14, background: 'rgba(7,11,22,0.7)', whiteSpace: 'nowrap'}}>{text}</div>
);

/** Big centred title (HTML). */
export const Title: React.FC<{children: React.ReactNode; p?: number; top?: number; size?: number}> = ({children, p = 1, top = 90, size = 76}) => (
  <div style={{position: 'absolute', top, width: '100%', textAlign: 'center', opacity: p, transform: `translateY(${(1 - p) * -30}px)`,
    fontFamily: HEAD, fontWeight: 700, fontSize: size, color: '#f1f5f9', padding: '0 60px', boxSizing: 'border-box'}}>{children}</div>
);
