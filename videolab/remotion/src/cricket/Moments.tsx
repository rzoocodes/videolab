/** Upright Shorts/Reels: a match's big moments acted out on the recap's top-down field (wickets, sixes, fours,
 * milestones), with a scoreboard above and a moment card below. Silent; every fact comes from the ball-by-ball. */
import React from 'react';
import {AbsoluteFill, Easing, Sequence, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Backdrop, Badge, FONT} from './Cricket';
import type {FieldPos, Team} from './types';

export type Moment = {
  kind: 'wicket' | 'six' | 'four' | 'runs';
  how?: 'caught' | 'bowled' | 'caught and bowled' | 'lbw' | 'stumped' | 'run out' | null;
  position?: FieldPos | null; // where the catch was taken
  angle?: number | null; // shot direction: 0 square leg, pi/2 straight, pi point, -pi/2 behind
  word: string; // "SIX!", "OUT!", "FIFTY!"
  colour: string;
  who: string;
  det: string;
  over: string; // "23.4"
  matchup: string; // "Moqim to Rathnayake"
  bat: string;
  bowl: string;
  before: string;
  after: string;
  overBefore: string;
  overAfter: string;
  ctxBefore?: string | null;
  ctxAfter?: string | null;
  from: number;
  duration: number;
};

export type MomentsProps = {
  durationInFrames: number;
  teams: Record<string, Team>;
  headline: string;
  event: string;
  channel: string;
  handle: string;
  intro: {a: string; b: string; ev: string; duration: number};
  outro: {result: string; ask: string; from: number};
  moments: Moment[];
};

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const INK = '#f8fafc';
const MUTED = 'rgba(226,232,240,0.72)';
const CARD = 'rgba(15,23,42,0.82)';
const EDGE = 'rgba(148,163,184,0.22)';
const RED = '#ef4444';
const teamOf = (t: Record<string, Team>, k: string): Team => t[k] ?? {short: k, name: k, color: '#334155', accent: '#94a3b8'};

// ----- field geometry (same as the recap: viewBox 0..1000, bowler's end at the top, striker at the bottom, off side right)
const POS: Record<FieldPos, [number, number]> = {
  keeper: [500, 668], 'first slip': [538, 662], 'second slip': [570, 653], 'third slip': [601, 641], gully: [652, 612],
  point: [785, 560], cover: [760, 395], 'mid-off': [590, 245], 'mid-on': [410, 245], midwicket: [240, 420],
  'square leg': [215, 590], 'fine leg': [330, 875], 'third man': [700, 885], bowler: [500, 418],
};
const DEFAULT_FIELD: FieldPos[] = ['keeper', 'first slip', 'second slip', 'gully', 'point', 'cover', 'mid-off', 'mid-on', 'midwicket', 'square leg', 'fine leg'];
const STRIKER: [number, number] = [507, 583];
const STUMPS: [number, number] = [500, 598];
const C: [number, number] = [500, 500];
const ROPE = 470;

type Seg = {a: [number, number]; b: [number, number]; f0: number; f1: number; lift: number};
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const ballAt = (segs: Seg[], f: number) => {
  if (f < segs[0].f0) return null;
  const s = segs.find((g) => f <= g.f1) ?? segs[segs.length - 1];
  const t = Math.min(1, Math.max(0, (f - s.f0) / (s.f1 - s.f0)));
  return {x: lerp(s.a[0], s.b[0], t), y: lerp(s.a[1], s.b[1], t), z: Math.sin(t * Math.PI) * s.lift};
};
/** Point at distance r from the centre along the shot from the striker (angle in the batter's terms). */
const along = (angle: number, r: number): [number, number] => {
  const dx = -Math.cos(angle), dy = -Math.sin(angle);
  // solve |S + t*d - C| = r for t > 0
  const ox = STRIKER[0] - C[0], oy = STRIKER[1] - C[1];
  const b = ox * dx + oy * dy, c = ox * ox + oy * oy - r * r;
  const t = -b + Math.sqrt(Math.max(0, b * b - c));
  return [STRIKER[0] + dx * t, STRIKER[1] + dy * t];
};
const nearestPos = (x: number, y: number, skip: FieldPos[]) => {
  let best: FieldPos = 'cover', d = 1e9;
  for (const k of Object.keys(POS) as FieldPos[]) {
    if (skip.includes(k)) continue;
    const dd = (POS[k][0] - x) ** 2 + (POS[k][1] - y) ** 2;
    if (dd < d) { d = dd; best = k; }
  }
  return best;
};

const RELEASE = 26, PITCH = 37, HIT = 45;
/** When the ball's action is over (stamp, card and score change happen here). */
export const doneAt = (m: Pick<Moment, 'kind' | 'how'>) =>
  m.kind === 'six' ? HIT + 34 : m.kind === 'four' ? HIT + 30 : m.kind === 'runs' ? HIT + 26 :
  m.how === 'bowled' ? HIT + 8 : m.how === 'lbw' ? HIT + 4 : HIT + 20;

const MomentField: React.FC<{m: Moment; teams: Record<string, Team>; size: number}> = ({m, teams, size}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const bowlT = teamOf(teams, m.bowl), batT = teamOf(teams, m.bat);
  const wk = m.kind === 'wicket';
  const how = m.how ?? 'caught';
  const angle = m.angle ?? (m.kind === 'six' ? Math.PI / 2 - 0.4 : m.kind === 'four' ? Math.PI - 0.5 : Math.PI / 2 + 0.6);
  const target: FieldPos | null = wk
    ? (how === 'caught' || how === 'run out' ? (m.position ?? 'keeper') : how === 'stumped' ? 'keeper' : how === 'caught and bowled' ? 'bowler' : null)
    : null;
  const field = [...DEFAULT_FIELD];
  if (target && target !== 'bowler' && !field.includes(target)) field[field.length - 1] = target;
  // boundary: a fielder gives chase from the nearest spot
  const end = wk ? null : m.kind === 'six' ? along(angle, ROPE + 90) : m.kind === 'four' ? along(angle, ROPE - 6) : along(angle, 330);
  const chaser = end ? nearestPos(end[0], end[1], ['keeper', 'first slip', 'second slip', 'third slip', 'bowler']) : null;
  if (chaser && !field.includes(chaser)) field[field.length - 1] = chaser;
  const done = doneAt(m);
  const segs: Seg[] = [
    {a: [499, 420], b: [503, 535], f0: RELEASE, f1: PITCH, lift: 18},
    {a: [503, 535], b: STRIKER, f0: PITCH, f1: HIT, lift: 10},
    wk
      ? how === 'bowled'
        ? {a: STRIKER, b: STUMPS, f0: HIT, f1: done, lift: 2}
        : how === 'lbw'
        ? {a: STRIKER, b: [STRIKER[0] - 4, STRIKER[1] + 6], f0: HIT, f1: done, lift: 0}
        : {a: STRIKER, b: POS[target ?? 'keeper'], f0: HIT, f1: done, lift: how === 'caught and bowled' ? 40 : 30}
      : {a: STRIKER, b: end!, f0: HIT, f1: done, lift: m.kind === 'six' ? 260 : m.kind === 'four' ? 6 : 20},
  ];
  const ball = ballAt(segs, frame);
  const trail: string[] = [];
  for (let f = RELEASE; f <= Math.min(frame, done); f += 1) {
    const b = ballAt(segs, f);
    if (b) trail.push(`${b.x.toFixed(1)},${(b.y - b.z * 0.55).toFixed(1)}`);
  }
  const runUp = interpolate(frame, [4, RELEASE], [0, 1], {...clamp, easing: Easing.inOut(Easing.quad)});
  const bowlerY = lerp(300, 408, runUp);
  const appear = spring({frame, fps, config: {damping: 200}, durationInFrames: 14});
  const hit = spring({frame: frame - done, fps, config: {damping: 9}, durationInFrames: 25});
  const flash = interpolate(frame, [done, done + 6, done + 30], [0, 1, 0], clamp);
  const bails = interpolate(frame, [done, done + 25], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  const stamp = wk
    ? ({bowled: 'BOWLED!', lbw: 'LBW!', stumped: 'STUMPED!', 'run out': 'RUN OUT!', caught: 'CAUGHT!', 'caught and bowled': 'CAUGHT!'} as const)[how]
    : m.kind === 'six' ? 'SIX!' : m.kind === 'four' ? 'FOUR!' : m.word;
  const stampColour = m.kind === 'six' ? '#c084fc' : m.kind === 'four' ? '#4ade80' : '#facc15';
  // a fielder running after the ball
  const chase = interpolate(frame, [HIT + 4, done + 6], [0, m.kind === 'six' ? 0.55 : 0.8], {...clamp, easing: Easing.out(Easing.quad)});
  const rope = !wk && m.kind !== 'runs' ? interpolate(frame, [done - 2, done + 8, done + 40], [0, 1, 0], clamp) : 0;
  // gentle camera: push towards where the ball goes after the hit
  const focus = wk ? POS[target ?? 'keeper'] ?? STUMPS : end!;
  const cam = interpolate(frame, [HIT, done + 8], [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
  const zoom = 1 + 0.22 * cam;
  const fx = lerp(500, focus[0], 0.45 * cam), fy = lerp(520, focus[1], 0.45 * cam);
  const vb = 1000 / zoom;
  const viewBox = `${(fx - vb / 2).toFixed(1)} ${(fy - vb / 2).toFixed(1)} ${vb.toFixed(1)} ${vb.toFixed(1)}`;

  return (
    <div style={{position: 'relative', width: size, height: size, opacity: appear, transform: `scale(${0.94 + 0.06 * appear})`}}>
      <svg viewBox={viewBox} width={size} height={size} style={{overflow: 'hidden', borderRadius: '50%'}}>
        <defs>
          <radialGradient id="mturf" cx="50%" cy="50%" r="50%"><stop offset="0%" stopColor="#2f9e55" /><stop offset="100%" stopColor="#14532d" /></radialGradient>
          <clipPath id="mground"><circle cx="500" cy="500" r="480" /></clipPath>
        </defs>
        <rect x="-500" y="-500" width="2000" height="2000" fill="#0b2e1a" />
        {/* crowd ring */}
        <circle cx="500" cy="500" r="560" fill="none" stroke="#1e293b" strokeWidth="150" />
        {Array.from({length: 220}).map((_, i) => {
          const a = (i / 220) * Math.PI * 2, rr = 520 + (i % 4) * 22;
          const col = ['#e2e8f0', '#94a3b8', '#facc15', '#3b82f6', '#ef4444', bowlT.accent, batT.color][i % 7];
          const bob = Math.sin(frame / 5 + i) * (rope ? 5 : 1.5);
          return <circle key={i} cx={500 + rr * Math.cos(a)} cy={500 + rr * Math.sin(a) + bob} r="7" fill={col} opacity="0.75" />;
        })}
        <g clipPath="url(#mground)">
          <rect x="0" y="0" width="1000" height="1000" fill="url(#mturf)" />
          {Array.from({length: 10}).map((_, i) => <rect key={i} x={i * 100} y="0" width="50" height="1000" fill="#ffffff" opacity="0.035" />)}
        </g>
        <circle cx="500" cy="500" r={ROPE} fill="none" stroke={rope ? stampColour : '#f8fafc'} strokeWidth={5 + rope * 12} opacity={0.75 + rope * 0.25} />
        <circle cx="500" cy="500" r="275" fill="none" stroke="#f8fafc" strokeWidth="3" strokeDasharray="14 12" opacity="0.4" />
        <rect x="476" y="388" width="48" height="224" rx="6" fill="#d6b77a" />
        <line x1="470" x2="530" y1="410" y2="410" stroke="#fff" strokeWidth="3" />
        <line x1="470" x2="530" y1="590" y2="590" stroke="#fff" strokeWidth="3" />
        <rect x="494" y="398" width="12" height="6" fill="#fff" />
        <g transform={`translate(0 ${wk && how === 'bowled' ? bails * -8 : 0})`}>
          <rect x="494" y="595" width="12" height="6" fill={wk && how === 'bowled' && frame >= done ? '#facc15' : '#fff'} />
        </g>
        {wk && how === 'bowled' && frame >= done
          ? [-1, 1].map((d) => <rect key={d} x={497 + d * bails * 40} y={592 + bails * 30} width="8" height="3" fill="#facc15" opacity={1 - bails * 0.6} transform={`rotate(${d * bails * 160} ${500 + d * bails * 40} ${593 + bails * 30})`} />)
          : null}
        {/* fielders */}
        {field.map((f, i) => {
          let [x, y] = POS[f];
          if (f === chaser && end) { x = lerp(x, end[0], chase); y = lerp(y, end[1], chase); }
          const e = spring({frame: frame - 2 - i, fps, config: {damping: 12}, durationInFrames: 16});
          const isTarget = f === target;
          return (
            <g key={f} transform={`translate(${x} ${y}) scale(${e})`}>
              {isTarget ? <circle r={30 + hit * 30} fill="none" stroke="#facc15" strokeWidth={6} opacity={flash} /> : null}
              <circle r="17" fill={bowlT.color} stroke={isTarget && frame >= done ? '#facc15' : bowlT.accent} strokeWidth="5" />
            </g>
          );
        })}
        <circle cx="490" cy={bowlerY} r="17" fill={bowlT.color} stroke={target === 'bowler' && frame >= done ? '#facc15' : bowlT.accent} strokeWidth="5" />
        {target === 'bowler' ? <circle cx="490" cy={bowlerY} r={30 + hit * 30} fill="none" stroke="#facc15" strokeWidth={6} opacity={flash} /> : null}
        <circle cx="494" cy="598" r="15" fill={batT.color} stroke={batT.accent} strokeWidth="4" opacity="0" />
        <circle cx={STRIKER[0] + 14} cy={STRIKER[1] + 4} r="17" fill={batT.color} stroke={batT.accent} strokeWidth="5" />
        <line x1={STRIKER[0] + 4} y1={STRIKER[1] + 8} x2={STRIKER[0] - 6} y2={STRIKER[1] - 14} stroke="#e7c98d" strokeWidth="8" strokeLinecap="round"
          transform={frame >= HIT - 3 && frame < HIT + 8 ? `rotate(${interpolate(frame, [HIT - 3, HIT + 8], [-40, 60], clamp)} ${STRIKER[0] + 4} ${STRIKER[1] + 8})` : undefined} />
        <circle cx="500" cy="440" r="17" fill={batT.color} stroke={batT.accent} strokeWidth="5" opacity="0.9" />
        {trail.length > 1 ? <polyline points={trail.join(' ')} fill="none" stroke={wk ? '#facc15' : stampColour} strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" opacity="0.85" /> : null}
        {ball && frame <= done + 40 ? (
          <>
            <ellipse cx={ball.x} cy={ball.y + 4} rx={9 - Math.min(5, ball.z / 60)} ry="5" fill="#000" opacity={0.35 - Math.min(0.25, ball.z / 800)} />
            <circle cx={ball.x} cy={ball.y - ball.z * 0.55} r={9 + ball.z * 0.06} fill={RED} stroke="#fff" strokeWidth="2" />
          </>
        ) : null}
      </svg>
      <div style={{position: 'absolute', left: 0, right: 0, top: '6%', textAlign: 'center', fontFamily: FONT, fontWeight: 800, fontSize: size * 0.13,
        color: stampColour, WebkitTextStroke: `${size * 0.006}px #111827`, textShadow: '0 8px 30px rgba(0,0,0,0.7)',
        transform: `scale(${hit}) rotate(-8deg)`, opacity: interpolate(frame, [done, done + 3, done + 60, done + 75], [0, 1, 1, 0], clamp)}}>
        {stamp}
      </div>
    </div>
  );
};

const Scoreboard: React.FC<{m: Moment; teams: Record<string, Team>}> = ({m, teams}) => {
  const frame = useCurrentFrame();
  const done = doneAt(m);
  const after = frame >= done;
  const pulse = interpolate(frame, [done, done + 6, done + 14], [1, 1.16, 1], clamp);
  const t = teamOf(teams, m.bat);
  return (
    <div style={{position: 'absolute', left: 48, right: 48, top: 120, height: 210, borderRadius: 34, background: CARD, border: `1px solid ${EDGE}`,
      display: 'flex', alignItems: 'center', gap: 30, padding: '0 36px', boxShadow: '0 24px 60px rgba(0,0,0,.45)', overflow: 'hidden'}}>
      <div style={{position: 'absolute', left: 0, top: 0, bottom: 0, width: 16, background: `linear-gradient(180deg, ${t.color}, ${t.accent})`}} />
      <Badge team={t} size={130} />
      <div style={{display: 'flex', flexDirection: 'column', gap: 6, minWidth: 0}}>
        <div style={{display: 'flex', alignItems: 'baseline', gap: 20}}>
          <span style={{fontFamily: FONT, fontWeight: 800, fontSize: 108, lineHeight: 1, color: INK, transform: `scale(${pulse})`, transformOrigin: 'left center', display: 'inline-block'}}>
            {after ? m.after : m.before}</span>
          <span style={{fontFamily: FONT, fontWeight: 700, fontSize: 34, color: MUTED}}>{after ? m.overAfter : m.overBefore} ov</span>
        </div>
        <div style={{fontFamily: FONT, fontWeight: 700, fontSize: 32, color: '#fde047', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis'}}>
          {(after ? m.ctxAfter : m.ctxBefore) || t.name}</div>
      </div>
    </div>
  );
};

const MomentCard: React.FC<{m: Moment}> = ({m}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const done = doneAt(m);
  const enter = spring({frame, fps, config: {damping: 200}, durationInFrames: 14});
  const res = spring({frame: frame - done - 4, fps, config: {damping: 11}, durationInFrames: 22});
  const after = frame >= done + 4;
  return (
    <div style={{position: 'absolute', left: 48, right: 48, top: 1420, height: 360, borderRadius: 38, background: CARD, border: `1px solid ${EDGE}`,
      padding: '30px 40px', display: 'flex', flexDirection: 'column', gap: 10, overflow: 'hidden', boxShadow: '0 24px 60px rgba(0,0,0,.5)',
      opacity: enter, transform: `translateY(${(1 - enter) * 40}px)`}}>
      <div style={{position: 'absolute', inset: 0, background: `radial-gradient(ellipse at 15% 25%, ${m.colour}55, transparent 65%)`, opacity: after ? res : 0}} />
      <span style={{alignSelf: 'flex-start', fontFamily: FONT, fontWeight: 800, fontSize: 26, letterSpacing: '0.08em', padding: '8px 18px', borderRadius: 999,
        background: 'rgba(255,255,255,.1)', color: MUTED, position: 'relative'}}>OVER {m.over}</span>
      {after ? (
        <>
          <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 124, lineHeight: 1, color: m.colour, transform: `scale(${0.5 + 0.5 * res})`, transformOrigin: 'left center', position: 'relative'}}>{m.word}</div>
          <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 52, lineHeight: 1.05, color: INK, textTransform: 'uppercase', position: 'relative'}}>{m.who}</div>
          <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 32, color: MUTED, position: 'relative'}}>{m.det}</div>
        </>
      ) : (
        <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 60, color: INK, marginTop: 30, textTransform: 'uppercase', position: 'relative'}}>{m.matchup}</div>
      )}
    </div>
  );
};

const Intro: React.FC<{p: MomentsProps}> = ({p}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const ks = Object.keys(p.teams);
  const A = teamOf(p.teams, ks[0]), B = teamOf(p.teams, ks[1] ?? '');
  const s1 = spring({frame, fps, config: {damping: 14}, durationInFrames: 20});
  const s2 = spring({frame: frame - 10, fps, config: {damping: 10}, durationInFrames: 24});
  const out = interpolate(frame, [p.intro.duration - 10, p.intro.duration], [1, 0], clamp);
  const L = Math.max(p.intro.a.length, p.intro.b.length);
  const fs = L > 9 ? Math.max(70, (112 * 9) / L) : 112;
  return (
    <AbsoluteFill style={{opacity: out, background: `linear-gradient(160deg, ${A.color} 0%, ${A.color} 49.6%, ${B.color} 50.4%, ${B.color} 100%)`,
      display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 34, fontFamily: FONT, color: INK, textAlign: 'center', padding: '0 60px'}}>
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 20}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 30, transform: `translateX(${(1 - s1) * -500}px)`}}><Badge team={A} size={150} /></div>
        <div style={{fontWeight: 800, fontSize: fs, lineHeight: 0.95, textShadow: '0 8px 30px rgba(0,0,0,.4)', transform: `translateX(${(1 - s1) * -700}px)`}}>{p.intro.a}</div>
        <div style={{width: 130, height: 130, borderRadius: '50%', background: '#fde047', color: '#111', fontWeight: 800, fontSize: 58, display: 'flex', alignItems: 'center', justifyContent: 'center', transform: `scale(${s1})`}}>VS</div>
        <div style={{fontWeight: 800, fontSize: fs, lineHeight: 0.95, textShadow: '0 8px 30px rgba(0,0,0,.4)', transform: `translateX(${(1 - s1) * 700}px)`}}>{p.intro.b}</div>
        <div style={{transform: `translateX(${(1 - s1) * 500}px)`}}><Badge team={B} size={150} /></div>
      </div>
      <div style={{fontWeight: 800, fontSize: 36, letterSpacing: '0.08em', textTransform: 'uppercase', opacity: 0.92}}>{p.intro.ev}</div>
      <div style={{fontWeight: 800, fontSize: 80, lineHeight: 1, background: '#fde047', color: '#111', padding: '20px 36px', borderRadius: 24, transform: `scale(${s2})`}}>{p.headline}</div>
    </AbsoluteFill>
  );
};

const Outro: React.FC<{p: MomentsProps}> = ({p}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame, fps, config: {damping: 200}, durationInFrames: 16});
  const ask = spring({frame: frame - 14, fps, config: {damping: 12}, durationInFrames: 20});
  return (
    <AbsoluteFill style={{background: 'rgba(5,11,24,0.9)', opacity: s, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
      gap: 36, padding: '0 70px', textAlign: 'center', fontFamily: FONT}}>
      <div style={{fontWeight: 800, fontSize: 92, lineHeight: 1.03, color: INK, textTransform: 'uppercase', transform: `translateY(${(1 - s) * 60}px)`}}>{p.outro.result}</div>
      <div style={{fontWeight: 800, fontSize: 52, lineHeight: 1.2, color: '#fde047', transform: `scale(${ask})`}}>{p.outro.ask}</div>
      <div style={{fontWeight: 800, fontSize: 40, color: MUTED, letterSpacing: '0.06em'}}>{p.handle}</div>
    </AbsoluteFill>
  );
};

export const CricketMoments: React.FC<MomentsProps> = (p) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const cur = p.moments.findIndex((m) => frame >= m.from && frame < m.from + m.duration);
  const endFade = interpolate(frame, [durationInFrames - 12, durationInFrames], [1, 0], clamp);
  return (
    <AbsoluteFill style={{backgroundColor: '#040812', fontFamily: FONT, opacity: endFade}}>
      <Backdrop accent="#facc15" />
      {/* top strip */}
      <div style={{position: 'absolute', left: 48, right: 48, top: 44, height: 56, display: 'flex', alignItems: 'center', gap: 14, fontWeight: 800, fontSize: 26, letterSpacing: '0.06em', color: INK}}>
        <span style={{width: 16, height: 16, borderRadius: '50%', background: RED, display: 'block', opacity: 0.6 + 0.4 * Math.sin(frame / 6)}} />
        <span>{p.channel}</span>
        <span style={{marginLeft: 'auto', color: MUTED, fontSize: 24, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: 640}}>{p.event}</span>
      </div>
      {p.moments.map((m, i) => (
        <Sequence key={i} from={m.from} durationInFrames={m.duration} name={`${i}-${m.kind}`}>
          <Scoreboard m={m} teams={p.teams} />
          <div style={{position: 'absolute', left: 30, right: 30, top: 370, height: 1020, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
            <MomentField m={m} teams={p.teams} size={1000} />
          </div>
          <MomentCard m={m} />
        </Sequence>
      ))}
      {/* footer: headline + which moment */}
      <div style={{position: 'absolute', left: 48, right: 48, top: 1810, height: 60, display: 'flex', alignItems: 'center', gap: 18}}>
        <span style={{fontWeight: 800, fontSize: 30, letterSpacing: '0.08em', color: '#fde047', whiteSpace: 'nowrap'}}>{p.headline}</span>
        <span style={{marginLeft: 'auto', display: 'flex', gap: 10}}>
          {p.moments.map((_, i) => <i key={i} style={{width: 22, height: 22, borderRadius: '50%', display: 'block', background: i <= cur ? '#fde047' : 'rgba(255,255,255,.18)'}} />)}
        </span>
      </div>
      <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 12, background: 'rgba(255,255,255,.12)'}}>
        <div style={{height: '100%', width: `${(frame / durationInFrames) * 100}%`, background: '#fde047', boxShadow: '0 0 18px #fde047'}} />
      </div>
      <Sequence from={0} durationInFrames={p.intro.duration}><Intro p={p} /></Sequence>
      <Sequence from={p.outro.from}><Outro p={p} /></Sequence>
    </AbsoluteFill>
  );
};
