import React from 'react';
import {AbsoluteFill, Audio, Easing, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {loadFont as loadInter} from '@remotion/google-fonts/Inter';
import {loadFont as loadNotoSansDeva} from '@remotion/google-fonts/NotoSansDevanagari';
import type {BowlRow, CricketProps, CricketScene, CricketThumbProps, FieldPos, Team} from './types';

const inter = loadInter('normal', {weights: ['400', '600', '800'], subsets: ['latin']});
const deva = loadNotoSansDeva('normal', {weights: ['400', '600', '800'], subsets: ['devanagari']});
/** Latin glyphs from Inter, Devanagari from Noto (the browser falls back per glyph). */
export const FONT = `${inter.fontFamily}, ${deva.fontFamily}, sans-serif`;

const XFADE = 12;
// looks: the same five as the data Shorts (navy = the original night stadium)
type Look = {bg: string; base: string; lights: boolean; turf: boolean; ink: string; muted: string; card: string; edge: string; gold: string; red: string};
const LOOKS: Record<string, Look> = {
  navy: {bg: 'radial-gradient(ellipse 90% 70% at 50% -5%, #1e3a6e 0%, #0b1730 45%, #040812 100%)', base: '#040812', lights: true, turf: true,
    ink: '#f8fafc', muted: 'rgba(226,232,240,0.72)', card: 'rgba(15,23,42,0.72)', edge: 'rgba(148,163,184,0.22)', gold: '#facc15', red: '#ef4444'},
  neon: {bg: 'radial-gradient(ellipse 90% 70% at 50% -5%, #14301a 0%, #060c07 55%, #020302 100%)', base: '#020302', lights: true, turf: false,
    ink: '#f7fee7', muted: 'rgba(217,249,157,0.7)', card: 'rgba(10,20,10,0.78)', edge: 'rgba(163,230,53,0.35)', gold: '#a3e635', red: '#f43f5e'},
  paper: {bg: 'linear-gradient(180deg, #f6efdd 0%, #ece2c8 100%)', base: '#f4ecd8', lights: false, turf: false,
    ink: '#1c1917', muted: 'rgba(41,37,36,0.72)', card: 'rgba(255,255,255,0.78)', edge: 'rgba(28,25,23,0.2)', gold: '#dc2626', red: '#b91c1c'},
  team: {bg: '', base: '#050a18', lights: true, turf: true,
    ink: '#ffffff', muted: 'rgba(255,255,255,0.75)', card: 'rgba(0,0,0,0.45)', edge: 'rgba(255,255,255,0.25)', gold: '#ffffff', red: '#ef4444'},
  electric: {bg: 'radial-gradient(ellipse 90% 70% at 50% -5%, #5b21b6 0%, #1e0b3d 50%, #0b0420 100%)', base: '#0b0420', lights: true, turf: false,
    ink: '#f5f3ff', muted: 'rgba(221,214,254,0.75)', card: 'rgba(30,11,61,0.75)', edge: 'rgba(34,211,238,0.35)', gold: '#22d3ee', red: '#f43f5e'},
};
let TH: Look = LOOKS.navy;
let TEAM_BG = '';
let RED = TH.red;
let INK = TH.ink;
let MUTED = TH.muted;
let CARD = TH.card;
let CARD_EDGE = TH.edge;
let GOLD = TH.gold;
export const applyLook = (name: string | undefined, teamColour: string) => {
  TH = LOOKS[name ?? 'navy'] ?? LOOKS.navy;
  TEAM_BG = `radial-gradient(ellipse 90% 70% at 50% -5%, ${teamColour} 0%, #0b1220 70%, #050a18 100%)`;
  RED = TH.red; INK = TH.ink; MUTED = TH.muted; CARD = TH.card; CARD_EDGE = TH.edge; GOLD = TH.gold;
};

// ---------------------------------------------------------------- helpers
/** roomy = no captions on screen (silent videos): scenes use the full height and draw bigger on phones. */
const RoomyCtx = React.createContext(false);
const useLayout = () => {
  const {width, height, fps} = useVideoConfig();
  const roomy = React.useContext(RoomyCtx);
  const vertical = height > width;
  return {width, height, fps, vertical, roomy, u: (Math.min(width, height) / 100) * (vertical && roomy ? 1.18 : 1)};
};

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

const useEnter = (delay: number, damping = 200, len = 22) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return spring({frame: frame - delay, fps, config: {damping}, durationInFrames: len});
};

const teamOf = (teams: Record<string, Team>, key: string): Team =>
  teams[key] ?? {short: key, name: key, color: '#334155', accent: '#94a3b8'};

/** "356" / "133/3" -> animated runs, same suffix. */
const CountScore: React.FC<{score: string; t: number}> = ({score, t}) => {
  const m = score.match(/^(\d+)(.*)$/);
  if (!m) return <>{score}</>;
  return (
    <>
      {Math.round(Number(m[1]) * t)}
      {m[2]}
    </>
  );
};

// ---------------------------------------------------------------- backdrop: night stadium + turf
export const Backdrop: React.FC<{accent: string}> = ({accent}) => {
  const frame = useCurrentFrame();
  const {height} = useVideoConfig();
  const sway = Math.sin(frame / 70) * 4;
  return (
    <AbsoluteFill style={{background: TH.bg || TEAM_BG}}>
      {(TH.lights ? [-1, 1] : []).map((s) => (
        <div
          key={s}
          style={{
            position: 'absolute',
            top: -height * 0.2,
            left: s < 0 ? '8%' : undefined,
            right: s > 0 ? '8%' : undefined,
            width: '28%',
            height: height * 1.1,
            background: 'linear-gradient(180deg, rgba(219,234,254,0.16), rgba(219,234,254,0))',
            transform: `rotate(${s * (24 + sway)}deg)`,
            transformOrigin: 'top center',
            filter: 'blur(30px)',
          }}
        />
      ))}
      <div
        style={{
          position: 'absolute',
          left: '-20%',
          right: '-20%',
          bottom: 0,
          height: '30%',
          background: 'repeating-linear-gradient(90deg, #14532d 0 7%, #166534 7% 14%)',
          backgroundPosition: `${(frame * 0.6) % 1000}px 0`,
          transform: 'perspective(900px) rotateX(58deg)',
          transformOrigin: 'bottom',
          opacity: TH.turf ? 0.55 : 0,
          maskImage: 'linear-gradient(180deg, transparent, black 55%)',
          WebkitMaskImage: 'linear-gradient(180deg, transparent, black 55%)',
        }}
      />
      <AbsoluteFill style={{background: `radial-gradient(circle at 50% 120%, ${accent}22, transparent 60%)`}} />
      {/* floodlight shimmer + drifting light specks keep the frame alive */}
      <AbsoluteFill style={{background: `radial-gradient(ellipse 60% 30% at ${50 + Math.sin(frame / 90) * 18}% 2%, rgba(219,234,254,${0.1 + 0.05 * Math.sin(frame / 23)}), transparent 70%)`}} />
      {SPECKS.map((k, i) => {
        const y = (((k.y - frame * k.v) % 110) + 110) % 110 - 5;
        return (
          <div key={i} style={{position: 'absolute', left: `${k.x + Math.sin(frame / 40 + i) * 1.5}%`, top: `${y}%`, width: k.r, height: k.r,
            borderRadius: '50%', background: `radial-gradient(circle, ${i % 3 ? 'rgba(219,234,254,0.7)' : accent}, transparent 70%)`,
            opacity: k.o * (0.6 + 0.4 * Math.sin(frame / 15 + i))}} />
        );
      })}
    </AbsoluteFill>
  );
};
const SPECKS = Array.from({length: 26}, (_, i) => {
  const r = (n: number) => ((Math.sin(i * 12.9898 + n * 78.233) * 43758.5453) % 1 + 1) % 1;
  return {x: r(1) * 100, y: r(2) * 100, v: 0.03 + r(3) * 0.08, r: 3 + r(4) * 7, o: 0.25 + r(5) * 0.45};
});

export const Badge: React.FC<{team: Team; size: number}> = ({team, size}) => (
  <div
    style={{
      width: size,
      height: size,
      borderRadius: '50%',
      background: `radial-gradient(circle at 35% 30%, ${team.color}, ${team.color} 55%, #000 140%)`,
      border: `${size * 0.06}px solid ${team.accent}`,
      boxShadow: `0 0 ${size * 0.35}px ${team.accent}55, inset 0 0 ${size * 0.15}px #0008`,
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      color: INK,
      fontFamily: FONT,
      fontWeight: 800,
      fontSize: size * (team.short.length > 2 ? 0.3 : 0.36),
      letterSpacing: '0.02em',
      flexShrink: 0,
    }}
  >
    {team.short}
  </div>
);

const Kicker: React.FC<{text: string; color?: string; delay?: number}> = ({text, color, delay = 0}) => {
  const {u} = useLayout();
  const e = useEnter(delay);
  return (
    <div
      style={{
        display: 'inline-block',
        padding: `${0.5 * u}px ${1.4 * u}px`,
        borderRadius: 999,
        background: color ?? 'rgba(250,204,21,0.15)',
        color: color ? INK : GOLD,
        border: color ? 'none' : '1px solid rgba(250,204,21,0.45)',
        fontFamily: FONT,
        fontWeight: 800,
        fontSize: 2 * u,
        letterSpacing: '0.14em',
        textTransform: 'uppercase',
        opacity: e,
        transform: `translateY(${(1 - e) * 2 * u}px)`,
      }}
    >
      {text}
    </div>
  );
};

const Headline: React.FC<{text: string; size?: number; delay?: number; align?: 'left' | 'center'}> = ({text, size = 6, delay = 4, align = 'center'}) => {
  const {u} = useLayout();
  const e = useEnter(delay);
  return (
    <div
      style={{
        fontFamily: FONT,
        fontWeight: 800,
        fontSize: size * u,
        lineHeight: 1.15,
        color: INK,
        textAlign: align,
        textShadow: '0 4px 24px rgba(0,0,0,0.6)',
        opacity: e,
        transform: `translateY(${(1 - e) * 3 * u}px)`,
      }}
    >
      {text}
    </div>
  );
};

const Card: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => {
  const {u} = useLayout();
  return (
    <div
      style={{
        background: CARD,
        border: `1px solid ${CARD_EDGE}`,
        borderRadius: 2 * u,
        backdropFilter: 'blur(8px)',
        boxShadow: '0 20px 60px rgba(0,0,0,0.45)',
        boxSizing: 'border-box',
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/** Where scene content lives: below the header, above the captions. */
const Stage: React.FC<{children: React.ReactNode; gap?: number}> = ({children, gap = 3}) => {
  const {u, vertical, height, roomy} = useLayout();
  return (
    <AbsoluteFill
      style={{
        top: vertical ? height * 0.1 : 11 * u,
        bottom: vertical ? height * (roomy ? 0.1 : 0.27) : (roomy ? 9 : 17) * u,
        left: vertical ? 5 * u : 7 * u,
        right: vertical ? 5 * u : 7 * u,
        height: 'auto',
        width: 'auto',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: gap * u,
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- scenes
const IntroScene: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const {u, vertical} = useLayout();
  const keys = Object.keys(p.teams);
  const l = useEnter(4, 14, 30);
  const r = useEnter(9, 14, 30);
  const vs = useEnter(16, 10, 25);
  const size = vertical ? 30 * u : 24 * u;
  const subIn = useEnter(28);
  return (
    <Stage gap={vertical ? 5 : 3.5}>
      {s.kicker ? <Kicker text={s.kicker} delay={18} /> : null}
      <div style={{display: 'flex', alignItems: 'center', gap: (vertical ? 5 : 7) * u}}>
        <div style={{transform: `translateX(${-(1 - l) * 50 * u}px)`, opacity: l, textAlign: 'center'}}>
          <Badge team={teamOf(p.teams, keys[0])} size={size} />
          <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 2.6 * u, color: MUTED, marginTop: 1.5 * u}}>{teamOf(p.teams, keys[0]).name}</div>
        </div>
        <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 9 * u, color: GOLD, transform: `scale(${vs})`, textShadow: '0 0 40px rgba(250,204,21,0.5)'}}>VS</div>
        <div style={{transform: `translateX(${(1 - r) * 50 * u}px)`, opacity: r, textAlign: 'center'}}>
          <Badge team={teamOf(p.teams, keys[1])} size={size} />
          <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 2.6 * u, color: MUTED, marginTop: 1.5 * u}}>{teamOf(p.teams, keys[1]).name}</div>
        </div>
      </div>
      {s.headline ? <Headline text={s.headline} size={vertical ? 7 : 6.5} delay={22} /> : null}
      {s.sub ? <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 2.8 * u, color: MUTED, opacity: subIn}}>{s.sub}</div> : null}
    </Stage>
  );
};

const ScoreboardScene: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const {u, vertical, fps} = useLayout();
  const frame = useCurrentFrame();
  const rows = s.innings ?? [];
  const per = Math.min(45, Math.max(20, (s.duration * 0.6) / Math.max(1, rows.length)));
  const footer = useEnter(rows.length * per + 10, 12, 25);
  return (
    <Stage gap={2.4}>
      {s.kicker ? <Kicker text={s.kicker} /> : null}
      {s.headline ? <Headline text={s.headline} size={5} /> : null}
      <div style={{display: 'flex', flexDirection: 'column', gap: 1.6 * u, width: vertical ? '100%' : 76 * u * 1.5}}>
        {rows.map((r, i) => {
          const d = 8 + i * per;
          const e = spring({frame: frame - d, fps, config: {damping: 200}, durationInFrames: 20});
          const count = interpolate(frame, [d, d + per * 0.9], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
          const t = teamOf(p.teams, r.team);
          return (
            <Card
              key={i}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 2.4 * u,
                padding: `${1.6 * u}px ${2.6 * u}px`,
                borderLeft: `${0.8 * u}px solid ${t.accent}`,
                opacity: e,
                transform: `translateX(${(1 - e) * -8 * u}px)`,
              }}
            >
              <Badge team={t} size={7.5 * u} />
              <div style={{flex: 1, minWidth: 0}}>
                <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 3.4 * u, color: INK}}>{t.name}</div>
                <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 2.1 * u, color: MUTED, letterSpacing: '0.08em', textTransform: 'uppercase'}}>
                  {r.label}
                  {r.note ? ` · ${r.note}` : ''}
                </div>
              </div>
              <div style={{textAlign: 'right'}}>
                <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 6 * u, color: INK, lineHeight: 1, fontVariantNumeric: 'tabular-nums'}}>
                  <CountScore score={r.score} t={count} />
                </div>
                {r.overs ? <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 2 * u, color: MUTED}}>{r.overs} ov</div> : null}
              </div>
            </Card>
          );
        })}
      </div>
      {s.footer ? (
        <div
          style={{
            padding: `${1.2 * u}px ${3 * u}px`,
            borderRadius: 999,
            background: p.accent,
            color: '#111827',
            fontFamily: FONT,
            fontWeight: 800,
            fontSize: 3.4 * u,
            transform: `scale(${footer})`,
            boxShadow: `0 0 50px ${p.accent}88`,
          }}
        >
          {s.footer}
        </div>
      ) : null}
    </Stage>
  );
};

// ----- top-down field (viewBox 0..1000; bowler's end at the top, striker at the bottom, right-hander's off side = right)
const POS: Record<FieldPos, [number, number]> = {
  keeper: [500, 668],
  'first slip': [538, 662],
  'second slip': [570, 653],
  'third slip': [601, 641],
  gully: [652, 612],
  point: [785, 560],
  cover: [760, 395],
  'mid-off': [590, 245],
  'mid-on': [410, 245],
  midwicket: [240, 420],
  'square leg': [215, 590],
  'fine leg': [330, 875],
  'third man': [700, 885],
  bowler: [500, 418],
};
const DEFAULT_FIELD: FieldPos[] = ['keeper', 'first slip', 'second slip', 'third slip', 'gully', 'cover', 'mid-off', 'mid-on', 'square leg', 'fine leg'];
const STRIKER: [number, number] = [507, 583];
const STUMPS: [number, number] = [500, 598];

type Seg = {a: [number, number]; b: [number, number]; f0: number; f1: number; lift: number};
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const ballAt = (segs: Seg[], f: number): {x: number; y: number; z: number} | null => {
  if (f < segs[0].f0) return null;
  const s = segs.find((g) => f <= g.f1) ?? segs[segs.length - 1];
  const t = Math.min(1, Math.max(0, (f - s.f0) / (s.f1 - s.f0)));
  return {x: lerp(s.a[0], s.b[0], t), y: lerp(s.a[1], s.b[1], t), z: Math.sin(t * Math.PI) * s.lift};
};

export const Field: React.FC<{s: CricketScene; p: CricketProps; size: number}> = ({s, p, size}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {vertical} = useLayout();  // Shorts: the word sits on the ground, clear of the match tag (2026-12-03)
  const w = s.wicket!;
  const bowlTeam = teamOf(p.teams, w.bowling);
  const batTeam = teamOf(p.teams, w.batting);
  const target: FieldPos | null =
    w.how === 'caught' || w.how === 'run out' ? (w.position ?? 'keeper') : w.how === 'stumped' ? 'keeper' : w.how === 'caught and bowled' ? 'bowler' : null;
  const field = [...DEFAULT_FIELD];
  if (target && target !== 'bowler' && !field.includes(target)) field[field.length - 1] = target;

  const RELEASE = 50;
  const HIT = 72;
  const END = 92;
  const segs: Seg[] = [
    {a: [499, 420], b: [503, 535], f0: RELEASE, f1: 63, lift: 18},
    {a: [503, 535], b: STRIKER, f0: 63, f1: HIT, lift: 10},
    w.how === 'bowled'
      ? {a: STRIKER, b: STUMPS, f0: HIT, f1: HIT + 8, lift: 2}
      : w.how === 'lbw'
      ? {a: STRIKER, b: [STRIKER[0] - 4, STRIKER[1] + 6], f0: HIT, f1: HIT + 4, lift: 0}
      : {a: STRIKER, b: POS[target ?? 'keeper'], f0: HIT, f1: END, lift: w.how === 'caught and bowled' ? 40 : 14},
  ];
  const done = segs[2].f1;
  const ball = ballAt(segs, frame);
  const trail: string[] = [];
  for (let f = RELEASE; f <= Math.min(frame, done); f += 1) {
    const b = ballAt(segs, f);
    if (b) trail.push(`${b.x.toFixed(1)},${(b.y - b.z).toFixed(1)}`);
  }
  const runUp = interpolate(frame, [20, RELEASE], [0, 1], {...clamp, easing: Easing.inOut(Easing.quad)});
  const bowlerY = lerp(300, 408, runUp);
  const appear = spring({frame, fps, config: {damping: 200}, durationInFrames: 20});
  const hit = spring({frame: frame - done, fps, config: {damping: 9}, durationInFrames: 25});
  const flash = interpolate(frame, [done, done + 6, done + 30], [0, 1, 0], clamp);
  const bails = interpolate(frame, [done, done + 25], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  const stamp = {bowled: 'BOWLED!', lbw: 'LBW!', stumped: 'STUMPED!', 'run out': 'RUN OUT!', caught: 'CAUGHT!', 'caught and bowled': 'CAUGHT!'}[w.how];

  return (
    <div style={{position: 'relative', width: size, height: size, opacity: appear, transform: `scale(${0.92 + 0.08 * appear})`}}>
      <svg viewBox="0 0 1000 1000" width={size} height={size} style={{overflow: 'visible'}}>
        <defs>
          <radialGradient id="turf" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#2f9e55" />
            <stop offset="100%" stopColor="#14532d" />
          </radialGradient>
          <clipPath id="ground">
            <circle cx="500" cy="500" r="480" />
          </clipPath>
        </defs>
        <circle cx="500" cy="500" r="490" fill="#0b2e1a" />
        <g clipPath="url(#ground)">
          <rect x="0" y="0" width="1000" height="1000" fill="url(#turf)" />
          {Array.from({length: 10}).map((_, i) => (
            <rect key={i} x={i * 100} y="0" width="50" height="1000" fill="#ffffff" opacity="0.035" />
          ))}
        </g>
        <circle cx="500" cy="500" r="470" fill="none" stroke="#f8fafc" strokeWidth="5" opacity="0.75" />
        <circle cx="500" cy="500" r="275" fill="none" stroke="#f8fafc" strokeWidth="3" strokeDasharray="14 12" opacity="0.4" />
        <rect x="476" y="388" width="48" height="224" rx="6" fill="#d6b77a" />
        <line x1="470" x2="530" y1="410" y2="410" stroke="#fff" strokeWidth="3" />
        <line x1="470" x2="530" y1="590" y2="590" stroke="#fff" strokeWidth="3" />
        {/* stumps */}
        <rect x="494" y="398" width="12" height="6" fill="#fff" />
        <g transform={`translate(0 ${w.how === 'bowled' ? bails * -8 : 0})`}>
          <rect x="494" y="595" width="12" height="6" fill={w.how === 'bowled' && frame >= done ? GOLD : '#fff'} />
        </g>
        {w.how === 'bowled' && frame >= done
          ? [-1, 1].map((d) => <rect key={d} x={497 + d * bails * 40} y={592 + bails * 30} width="8" height="3" fill={GOLD} opacity={1 - bails * 0.6} transform={`rotate(${d * bails * 160} ${500 + d * bails * 40} ${593 + bails * 30})`} />)
          : null}
        {/* fielders */}
        {field.map((f, i) => {
          const [x, y] = POS[f];
          const e = spring({frame: frame - 6 - i * 2, fps, config: {damping: 12}, durationInFrames: 20});
          const isTarget = f === target;
          return (
            <g key={f} transform={`translate(${x} ${y}) scale(${e})`}>
              {isTarget ? <circle r={30 + hit * 30} fill="none" stroke={GOLD} strokeWidth={6} opacity={flash} /> : null}
              <circle r="17" fill={bowlTeam.color} stroke={isTarget && frame >= done ? GOLD : bowlTeam.accent} strokeWidth="5" />
            </g>
          );
        })}
        {/* bowler */}
        <circle cx="490" cy={bowlerY} r="17" fill={bowlTeam.color} stroke={target === 'bowler' && frame >= done ? GOLD : bowlTeam.accent} strokeWidth="5" />
        {target === 'bowler' ? <circle cx="490" cy={bowlerY} r={30 + hit * 30} fill="none" stroke={GOLD} strokeWidth={6} opacity={flash} /> : null}
        {/* batter + bat */}
        <circle cx={STRIKER[0] + 14} cy={STRIKER[1] + 4} r="17" fill={batTeam.color} stroke={batTeam.accent} strokeWidth="5" />
        <line x1={STRIKER[0] + 4} y1={STRIKER[1] + 8} x2={STRIKER[0] - 6} y2={STRIKER[1] - 14} stroke="#e7c98d" strokeWidth="8" strokeLinecap="round" />
        {/* ball trail + ball */}
        {trail.length > 1 ? <polyline points={trail.join(' ')} fill="none" stroke={GOLD} strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" opacity="0.85" /> : null}
        {ball && frame <= done + 40 ? (
          <>
            <ellipse cx={ball.x} cy={ball.y + 4} rx="9" ry="5" fill="#000" opacity="0.35" />
            <circle cx={ball.x} cy={ball.y - ball.z} r={9 + ball.z * 0.15} fill={RED} stroke="#fff" strokeWidth="2" />
          </>
        ) : null}
      </svg>
      <div
        style={{
          position: 'absolute',
          left: 0,
          right: 0,
          top: vertical ? '30%' : '2%',
          textAlign: 'center',
          fontFamily: FONT,
          fontWeight: 800,
          fontSize: size * (vertical ? 0.13 : 0.11),
          color: GOLD,
          WebkitTextStroke: `${size * 0.006}px #111827`,
          textShadow: '0 8px 30px rgba(0,0,0,0.7)',
          transform: `scale(${hit}) rotate(-8deg)`,
          opacity: interpolate(frame, [done, done + 3, done + 55, done + 70], [0, 1, 1, 0], clamp),
        }}
      >
        {stamp}
      </div>
    </div>
  );
};

const WicketScene: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const {u, vertical, width, height} = useLayout();
  const w = s.wicket!;
  const e = useEnter(70);
  const how =
    w.how === 'bowled' ? `b ${w.bowler}`
    : w.how === 'lbw' ? `lbw b ${w.bowler}`
    : w.how === 'stumped' ? `st ${w.fielder ?? ''} b ${w.bowler}`
    : w.how === 'run out' ? `run out (${w.fielder ?? ''})`
    : w.how === 'caught and bowled' ? `c & b ${w.bowler}`
    : `c ${w.fielder ?? '?'} b ${w.bowler}`;
  const size = vertical ? width * 0.78 : height * 0.66;
  const info = (
    <Card style={{padding: `${2.4 * u}px ${3 * u}px`, width: vertical ? '100%' : 62 * u, opacity: e, transform: `translateY(${(1 - e) * 4 * u}px)`}}>
      <div style={{display: 'flex', alignItems: 'center', gap: 1.6 * u, marginBottom: 1.2 * u}}>
        <Kicker text={s.kicker ?? 'Wicket'} color={RED} delay={70} />
        <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 3 * u, color: MUTED, fontVariantNumeric: 'tabular-nums'}}>
          {teamOf(p.teams, w.batting).short} {w.at}
        </div>
      </div>
      <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 6.4 * u, color: INK, lineHeight: 1.05}}>{w.batter}</div>
      <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 4 * u, color: GOLD, marginTop: 0.6 * u}}>{w.runs}</div>
      <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 3 * u, color: INK, marginTop: 1 * u}}>{how}</div>
      {w.detail ? <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 2.5 * u, color: MUTED, marginTop: 0.8 * u}}>{w.detail}</div> : null}
    </Card>
  );
  return (
    <AbsoluteFill
      style={{
        top: vertical ? height * 0.12 : 10 * u,
        bottom: vertical ? height * 0.24 : 15 * u,
        height: 'auto',
        width: 'auto',
        display: 'flex',
        flexDirection: vertical ? 'column' : 'row',
        alignItems: 'center',
        justifyContent: 'center',
        gap: (vertical ? 2 : 6) * u,
        padding: `0 ${5 * u}px`,
      }}
    >
      <Field s={s} p={p} size={size} />
      {info}
    </AbsoluteFill>
  );
};

export const ProgressScene: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const {u, vertical, fps, width, height} = useLayout();
  const frame = useCurrentFrame();
  const g = s.progress!;
  const team = teamOf(p.teams, g.team);
  const t = interpolate(frame, [15, Math.max(40, s.duration * 0.85)], [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
  const span = Math.max(1, g.endScore - g.startScore);
  const cur = g.startScore + t * span;
  const pos = (score: number) => (score - g.startScore) / span;
  const wk = g.startWkts + g.marks.filter((m) => m.kind === 'wicket' && m.score <= cur + 0.01).length;
  const len = vertical ? height * 0.42 : width * 0.74;
  const wrapW = vertical ? width * 0.86 : len;
  const wrapH = vertical ? len : 26 * u;
  const at = (q: number): React.CSSProperties => (vertical ? {left: 18 * u, top: q * len} : {left: q * len, top: wrapH / 2});
  const ticks: number[] = [];
  for (let r = Math.ceil(g.startScore / 25) * 25; r <= g.endScore; r += 25) {
    if (g.marks.every((m) => Math.abs(m.score - r) > span * 0.06)) ticks.push(r); // no tick under a label
  }
  // vertical: labels keep a minimum gap so wickets that fell close together stay readable
  const labelY: number[] = [];
  if (vertical) {
    const gapY = 5.6 * u;
    g.marks.forEach((m, i) => labelY.push(Math.max(pos(m.score) * len, i ? labelY[i - 1] + gapY : -Infinity)));
    for (let i = labelY.length - 1; i >= 0; i--) {         // pushed past the end: pull back up
      const lim = i === labelY.length - 1 ? len + 2 * u : labelY[i + 1] - gapY;
      if (labelY[i] > lim) labelY[i] = lim;
    }
  }
  return (
    <Stage gap={vertical ? 3 : 2.5}>
      {s.kicker ? <Kicker text={s.kicker} /> : null}
      {s.headline ? <Headline text={s.headline} size={vertical ? 5 : 4.6} /> : null}
      <div style={{display: 'flex', alignItems: 'center', gap: 2 * u}}>
        <Badge team={team} size={8 * u} />
        <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 9 * u, color: INK, fontVariantNumeric: 'tabular-nums', lineHeight: 1}}>
          {Math.round(cur)}/{wk}
        </div>
      </div>
      <div style={{position: 'relative', width: wrapW, height: wrapH}}>
        {/* rail + progress */}
        <div
          style={{
            position: 'absolute',
            background: 'rgba(148,163,184,0.25)',
            borderRadius: 99,
            ...(vertical ? {left: 18 * u - 0.5 * u, top: 0, width: 1 * u, height: len} : {left: 0, top: wrapH / 2 - 0.5 * u, height: 1 * u, width: len}),
          }}
        />
        <div
          style={{
            position: 'absolute',
            background: `linear-gradient(${vertical ? '180deg' : '90deg'}, ${team.accent}, ${p.accent})`,
            borderRadius: 99,
            boxShadow: `0 0 20px ${p.accent}`,
            ...(vertical ? {left: 18 * u - 0.5 * u, top: 0, width: 1 * u, height: len * t} : {left: 0, top: wrapH / 2 - 0.5 * u, height: 1 * u, width: len * t}),
          }}
        />
        {ticks.map((r) => (
          <div
            key={r}
            style={{
              position: 'absolute',
              ...at(pos(r)),
              transform: vertical ? 'translate(-150%, -50%)' : 'translate(-50%, 140%)',
              fontFamily: FONT,
              fontWeight: 600,
              fontSize: 1.8 * u,
              color: 'rgba(226,232,240,0.45)',
              ...(vertical ? {left: 14 * u} : {}),
            }}
          >
            {r}
          </div>
        ))}
        {g.marks.map((m, i) => {
          const q = pos(m.score);
          const shownAt = 15 + (Math.max(40, s.duration * 0.85) - 15) * easeInv(q);
          const e = spring({frame: frame - shownAt, fps, config: {damping: 11}, durationInFrames: 22});
          const isW = m.kind === 'wicket';
          const above = i % 2 === 0;
          const dot = 4.4 * u;
          const shift = vertical ? labelY[i] - q * len : 0;
          return (
            <div key={i} style={{position: 'absolute', ...at(q), width: 0, height: 0}}>
              {vertical && Math.abs(shift) > 1 ? (
                <svg style={{position: 'absolute', left: 0, top: Math.min(0, shift) - 2, overflow: 'visible'}} width={4 * u} height={Math.abs(shift) + 4}>
                  <path d={`M ${dot / 2} ${shift < 0 ? Math.abs(shift) + 2 : 2} L ${3.6 * u} ${shift < 0 ? 2 : Math.abs(shift) + 2}`}
                        stroke="rgba(226,232,240,0.45)" strokeWidth={0.3 * u} fill="none" opacity={e} />
                </svg>
              ) : null}
              <div
                style={{
                  position: 'absolute',
                  left: -dot / 2,
                  top: -dot / 2,
                  width: dot,
                  height: dot,
                  borderRadius: isW ? '50%' : 0.8 * u,
                  background: isW ? RED : GOLD,
                  color: isW ? INK : '#111827',
                  transform: `scale(${e}) rotate(${isW ? 0 : 45}deg)`,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontFamily: FONT,
                  fontWeight: 800,
                  fontSize: 2.2 * u,
                  boxShadow: `0 0 18px ${isW ? RED : GOLD}`,
                }}
              >
                <span style={{transform: `rotate(${isW ? 0 : -45}deg)`}}>{isW ? 'W' : '★'}</span>
              </div>
              <div
                style={{
                  position: 'absolute',
                  whiteSpace: 'nowrap',
                  opacity: e,
                  fontFamily: FONT,
                  textAlign: vertical ? 'left' : 'center',
                  ...(vertical
                    ? {left: 4 * u, top: shift, transform: 'translateY(-50%)'}
                    : {left: 0, transform: `translate(-50%, ${above ? '-100%' : '0'})`, top: above ? -4 * u : 4 * u}),
                }}
              >
                <div style={{fontWeight: 800, fontSize: 2.6 * u, color: isW ? INK : GOLD}}>{m.label}</div>
                {m.sub ? <div style={{fontWeight: 600, fontSize: 2 * u, color: MUTED}}>{m.sub}</div> : null}
              </div>
            </div>
          );
        })}
      </div>
    </Stage>
  );
};
/** inverse of easeInOutCubic: when (0..1) the rail reaches q */
const easeInv = (q: number) => {
  let lo = 0;
  let hi = 1;
  for (let i = 0; i < 24; i++) {
    const m = (lo + hi) / 2;
    if (Easing.inOut(Easing.cubic)(m) < q) lo = m;
    else hi = m;
  }
  return lo;
};

const initials = (name: string) =>
  name
    .split(/\s+/)
    .map((w) => w[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

const PlayerScene: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const {u, vertical, fps} = useLayout();
  const frame = useCurrentFrame();
  const pl = s.player!;
  const team = teamOf(p.teams, pl.team);
  const av = useEnter(0, 13, 30);
  const count = interpolate(frame, [12, 12 + Math.min(70, s.duration * 0.35)], [0, pl.value], {...clamp, easing: Easing.out(Easing.cubic)});
  const max = Math.max(1, ...pl.bars.map((b) => b.value));
  const glow = 0.5 + 0.5 * Math.sin(frame / 12);
  const factsStart = 30;
  const barsStart = factsStart + pl.facts.length * 14 + 10;
  return (
    <Stage gap={vertical ? 3 : 2}>
      {s.kicker ? <Kicker text={s.kicker} /> : null}
      <div style={{display: 'flex', flexDirection: vertical ? 'column' : 'row', alignItems: 'center', gap: (vertical ? 3 : 7) * u}}>
        <div style={{textAlign: 'center', transform: `scale(${av})`}}>
          <div
            style={{
              width: 30 * u,
              height: 30 * u,
              borderRadius: '50%',
              margin: '0 auto',
              background: `radial-gradient(circle at 40% 30%, ${team.color}, #0b1220 120%)`,
              border: `${1 * u}px solid ${team.accent}`,
              boxShadow: `0 0 ${4 + glow * 5}vmin ${team.accent}88`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              position: 'relative',
              fontFamily: FONT,
              fontWeight: 800,
              fontSize: 11 * u,
              color: INK,
            }}
          >
            {initials(pl.name)}
            <div style={{position: 'absolute', right: -1 * u, bottom: 0, fontSize: 8 * u}}>🏏</div>
          </div>
          <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 4.6 * u, color: INK, marginTop: 2 * u}}>{pl.name}</div>
          <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 2.4 * u, color: MUTED, letterSpacing: '0.12em', textTransform: 'uppercase'}}>{team.name}</div>
        </div>
        <div style={{display: 'flex', flexDirection: 'column', gap: 1.6 * u, alignItems: vertical ? 'center' : 'flex-start', minWidth: vertical ? undefined : 60 * u}}>
          <div style={{display: 'flex', alignItems: 'baseline', gap: 1.5 * u}}>
            <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 18 * u, lineHeight: 0.9, color: GOLD, textShadow: '0 0 40px rgba(250,204,21,0.45)', fontVariantNumeric: 'tabular-nums'}}>
              {Math.round(count)}
            </div>
            <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 3.6 * u, color: INK, letterSpacing: '0.1em'}}>{pl.unit}</div>
          </div>
          <div style={{display: 'flex', flexWrap: 'wrap', gap: 1 * u, justifyContent: vertical ? 'center' : 'flex-start'}}>
            {pl.facts.map((f, i) => {
              const e = spring({frame: frame - factsStart - i * 14, fps, config: {damping: 14}, durationInFrames: 20});
              return (
                <div
                  key={i}
                  style={{
                    padding: `${0.7 * u}px ${1.6 * u}px`,
                    borderRadius: 999,
                    background: 'rgba(255,255,255,0.08)',
                    border: `1px solid ${CARD_EDGE}`,
                    fontFamily: FONT,
                    fontWeight: 600,
                    fontSize: 2.4 * u,
                    color: INK,
                    transform: `scale(${e})`,
                  }}
                >
                  {f}
                </div>
              );
            })}
          </div>
          {pl.bars.length ? (
            <Card style={{padding: `${1.6 * u}px ${2.2 * u}px`, width: vertical ? 80 * u : 60 * u, display: 'flex', flexDirection: 'column', gap: 1.2 * u}}>
              <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 1.9 * u, color: MUTED, letterSpacing: '0.14em'}}>PARTNERSHIPS</div>
              {pl.bars.map((b, i) => {
                const k = interpolate(frame, [barsStart + i * 18, barsStart + i * 18 + 30], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
                return (
                  <div key={i}>
                    <div style={{display: 'flex', justifyContent: 'space-between', fontFamily: FONT, fontWeight: 600, fontSize: 2.3 * u, color: INK}}>
                      <span>{b.label}</span>
                      <span style={{fontWeight: 800, color: GOLD, fontVariantNumeric: 'tabular-nums'}}>{Math.round(b.value * k)}</span>
                    </div>
                    <div style={{height: 1.2 * u, borderRadius: 99, background: 'rgba(148,163,184,0.2)', marginTop: 0.5 * u}}>
                      <div style={{height: '100%', width: `${(b.value / max) * 100 * k}%`, borderRadius: 99, background: `linear-gradient(90deg, ${team.accent}, ${GOLD})`}} />
                    </div>
                  </div>
                );
              })}
            </Card>
          ) : null}
        </div>
      </div>
    </Stage>
  );
};

const NoteScene: React.FC<{s: CricketScene}> = ({s}) => {
  const {u, vertical} = useLayout();
  const icon = useEnter(0, 9, 28);
  const subIn = useEnter(20);
  return (
    <Stage gap={3}>
      {s.icon ? <div style={{fontSize: (vertical ? 22 : 16) * u, transform: `scale(${icon}) rotate(${(1 - icon) * -20}deg)`}}>{s.icon}</div> : null}
      {s.kicker ? <Kicker text={s.kicker} color={RED} delay={8} /> : null}
      {s.headline ? <Headline text={s.headline} size={vertical ? 6.5 : 6} delay={12} /> : null}
      {s.sub ? (
        <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 3.2 * u, color: MUTED, textAlign: 'center', maxWidth: 140 * u, opacity: subIn}}>{s.sub}</div>
      ) : null}
    </Stage>
  );
};

const BowlingScene: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const {u, vertical, fps} = useLayout();
  const frame = useCurrentFrame();
  const b = s.bowling!;
  const team = teamOf(p.teams, b.team);
  const cols = ['O', 'M', 'R', 'W'];
  const cell = (v: React.ReactNode, strong = false, color = INK): React.ReactNode => (
    <div style={{width: (vertical ? 10 : 9) * u, textAlign: 'center', fontFamily: FONT, fontWeight: strong ? 800 : 600, fontSize: 3.2 * u, color, fontVariantNumeric: 'tabular-nums'}}>{v}</div>
  );
  const row = (r: BowlRow, i: number) => {
    const e = spring({frame: frame - 14 - i * 10, fps, config: {damping: 200}, durationInFrames: 18});
    return (
      <div
        key={i}
        style={{
          display: 'flex',
          alignItems: 'center',
          padding: `${1.2 * u}px ${2 * u}px`,
          borderRadius: 1.2 * u,
          background: r.highlight ? `linear-gradient(90deg, ${team.accent}33, transparent)` : 'transparent',
          borderLeft: `${0.6 * u}px solid ${r.highlight ? team.accent : 'transparent'}`,
          opacity: e,
          transform: `translateX(${(1 - e) * 6 * u}px)`,
        }}
      >
        <div style={{flex: 1, fontFamily: FONT, fontWeight: r.highlight ? 800 : 600, fontSize: 3.2 * u, color: INK}}>{r.name}</div>
        {cell(r.o)}
        {cell(r.m)}
        {cell(r.r)}
        {cell(r.w, true, r.w > 0 ? GOLD : INK)}
      </div>
    );
  };
  return (
    <Stage gap={2.4}>
      {s.kicker ? <Kicker text={s.kicker} /> : null}
      {s.headline ? <Headline text={s.headline} size={vertical ? 5 : 4.6} /> : null}
      <Card style={{padding: `${2 * u}px ${2 * u}px`, width: vertical ? '100%' : 110 * u}}>
        <div style={{display: 'flex', alignItems: 'center', padding: `0 ${2 * u}px ${1 * u}px`, borderBottom: `1px solid ${CARD_EDGE}`, marginBottom: 0.8 * u}}>
          <div style={{flex: 1, display: 'flex', alignItems: 'center', gap: 1.4 * u}}>
            <Badge team={team} size={5 * u} />
            <span style={{fontFamily: FONT, fontWeight: 800, fontSize: 2.4 * u, color: MUTED, letterSpacing: '0.14em'}}>BOWLING</span>
          </div>
          {cols.map((c) => (
            <div key={c} style={{width: (vertical ? 10 : 9) * u, textAlign: 'center', fontFamily: FONT, fontWeight: 800, fontSize: 2.4 * u, color: MUTED}}>{c}</div>
          ))}
        </div>
        {b.rows.map(row)}
      </Card>
    </Stage>
  );
};

const SituationScene: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const {u, vertical, fps} = useLayout();
  const frame = useCurrentFrame();
  const big = s.big;
  const count = big ? interpolate(frame, [8, 60], [0, big.value], {...clamp, easing: Easing.out(Easing.cubic)}) : 0;
  const tiles = s.tiles ?? [];
  const qAt = 50 + tiles.length * 12;
  const q = spring({frame: frame - qAt, fps, config: {damping: 12}, durationInFrames: 25});
  const pulse = 1 + 0.025 * Math.sin((frame - qAt) / 6) * (frame > qAt + 25 ? 1 : 0);
  return (
    <Stage gap={vertical ? 3 : 2.2}>
      {s.kicker ? <Kicker text={s.kicker} /> : null}
      {big ? (
        <div style={{textAlign: 'center'}}>
          <div style={{fontFamily: FONT, fontWeight: 800, fontSize: (vertical ? 24 : 19) * u, lineHeight: 0.95, color: GOLD, textShadow: '0 0 50px rgba(250,204,21,0.45)', fontVariantNumeric: 'tabular-nums'}}>
            {big.prefix ?? ''}
            {Math.round(count)}
          </div>
          <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 3.6 * u, color: INK, letterSpacing: '0.12em'}}>{big.label}</div>
        </div>
      ) : null}
      <div style={{display: 'flex', flexDirection: vertical ? 'column' : 'row', gap: 1.6 * u, width: vertical ? '90%' : undefined}}>
        {tiles.map((t, i) => {
          const e = spring({frame: frame - 40 - i * 12, fps, config: {damping: 14}, durationInFrames: 20});
          return (
            <Card key={i} style={{padding: `${1.6 * u}px ${2.6 * u}px`, display: 'flex', alignItems: 'center', gap: 1.6 * u, transform: `scale(${e})`, minWidth: vertical ? undefined : 34 * u}}>
              {t.icon ? <div style={{fontSize: 5 * u}}>{t.icon}</div> : null}
              <div>
                <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 4.4 * u, color: INK, lineHeight: 1}}>{t.value}</div>
                <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 2.3 * u, color: MUTED}}>{t.label}</div>
              </div>
            </Card>
          );
        })}
      </div>
      {s.question ? (
        <div
          style={{
            padding: `${1.4 * u}px ${3.4 * u}px`,
            borderRadius: 2 * u,
            background: p.accent,
            color: '#111827',
            fontFamily: FONT,
            fontWeight: 800,
            fontSize: (vertical ? 4.6 : 4) * u,
            textAlign: 'center',
            transform: `scale(${q * pulse})`,
            boxShadow: `0 0 60px ${p.accent}88`,
          }}
        >
          {s.question}
        </div>
      ) : null}
    </Stage>
  );
};

// ---------------------------------------------------------------- Shorts builder templates (2026-12-03)
const TossScene: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const {u, vertical, fps} = useLayout();
  const frame = useCurrentFrame();
  const t = s.toss!;
  const team = teamOf(p.teams, t.won);
  const spin = interpolate(frame, [0, 34], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  const lift = Math.sin(spin * Math.PI) * 18 * u;
  const land = spring({frame: frame - 30, fps, config: {damping: 9}, durationInFrames: 22});
  const size = (vertical ? 34 : 24) * u;
  return (
    <Stage gap={vertical ? 4 : 3}>
      {s.kicker ? <Kicker text={s.kicker} /> : null}
      <div style={{transform: `translateY(${-lift}px) rotateY(${spin * 1800}deg) scale(${0.85 + 0.15 * land})`, perspective: 800}}>
        <Badge team={team} size={size} />
      </div>
      <Headline text={s.headline ?? `${team.name} won the toss`} size={vertical ? 7 : 6} delay={30} />
      {s.sub ? <div style={{fontFamily: FONT, fontWeight: 700, fontSize: 3.4 * u, color: GOLD, letterSpacing: '0.12em', textTransform: 'uppercase', opacity: useEnter(38)}}>{s.sub}</div> : null}
    </Stage>
  );
};

const XiScene: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const {u, vertical, fps} = useLayout();
  const frame = useCurrentFrame();
  const cols = s.xi ?? [];
  return (
    <Stage gap={vertical ? 2.4 : 2}>
      {s.kicker ? <Kicker text={s.kicker} /> : null}
      <div style={{display: 'flex', gap: 2 * u, width: '100%'}}>
        {cols.map((c, ci) => {
          const team = teamOf(p.teams, c.team);
          return (
            <Card key={ci} style={{flex: 1, padding: `${2 * u}px ${2.2 * u}px`, borderTop: `${0.7 * u}px solid ${team.accent}`}}>
              <div style={{display: 'flex', alignItems: 'center', gap: 1.4 * u, marginBottom: 1.4 * u}}>
                <Badge team={team} size={7 * u} />
                <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 3.2 * u, color: INK}}>{team.name}</div>
              </div>
              {c.players.map((n, i) => {
                const e = spring({frame: frame - 6 - i * 3 - ci * 2, fps, config: {damping: 16}, durationInFrames: 14});
                const tag = /\((c|wk)\)/.exec(n);
                return (
                  <div key={i} style={{fontFamily: FONT, fontWeight: 600, fontSize: 2.55 * u, lineHeight: 1.62, color: INK, opacity: e, transform: `translateX(${(1 - e) * (ci ? 3 : -3) * u}px)`, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis'}}>
                    {n.replace(/\s*\((c|wk)\)/g, '')}
                    {tag ? <span style={{color: GOLD, fontWeight: 800, fontSize: 2 * u, marginLeft: 0.8 * u}}>{n.includes('(c)') ? 'C' : ''}{n.includes('(wk)') ? 'WK' : ''}</span> : null}
                  </div>
                );
              })}
            </Card>
          );
        })}
      </div>
    </Stage>
  );
};

const WormScene: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const {u, vertical} = useLayout();
  const frame = useCurrentFrame();
  const lines = s.worm?.lines ?? [];
  const W = 1000, H = 620, pad = 60;
  const maxO = Math.max(...lines.map((l) => l.points.length - 1), 1);
  const maxR = Math.max(...lines.flatMap((l) => l.points), 1) * 1.08;
  const X = (o: number) => pad + (o * (W - pad - 20)) / maxO;
  const Y = (r: number) => H - pad - (r * (H - pad - 30)) / maxR;
  const k = interpolate(frame, [10, 90], [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
  const step = maxR > 250 ? 100 : 50;
  return (
    <Stage gap={vertical ? 2.6 : 2}>
      {s.kicker ? <Kicker text={s.kicker} /> : null}
      {s.headline ? <Headline text={s.headline} size={vertical ? 6 : 5} /> : null}
      <Card style={{width: '100%', padding: `${1.6 * u}px`}}>
        <svg viewBox={`0 0 ${W} ${H}`} style={{width: '100%', display: 'block'}}>
          {Array.from({length: Math.floor(maxR / step)}, (_, i) => (i + 1) * step).map((r) => (
            <g key={r}>
              <line x1={pad} x2={W - 20} y1={Y(r)} y2={Y(r)} stroke="rgba(148,163,184,0.25)" strokeDasharray="6 10" />
              <text x={pad - 12} y={Y(r) + 8} fill={MUTED} fontSize={24} fontFamily={FONT} textAnchor="end">{r}</text>
            </g>
          ))}
          {[0, 5, 10, 15, 20].filter((o) => o <= maxO).map((o) => (
            <text key={o} x={X(o)} y={H - pad + 36} fill={MUTED} fontSize={24} fontFamily={FONT} textAnchor="middle">{o}</text>
          ))}
          {lines.map((l, i) => {
            const team = teamOf(p.teams, l.team);
            const n = l.points.length - 1;
            const shown = k * maxO;
            const pts = l.points.filter((_, o) => o <= shown).map((r, o) => `${X(o)},${Y(r)}`);
            const fo = Math.min(shown, n), lo = Math.floor(fo), fr = fo - lo;
            const hr = lo < n ? l.points[lo] + (l.points[lo + 1] - l.points[lo]) * fr : l.points[n];
            pts.push(`${X(fo)},${Y(hr)}`);
            const col = team.accent;
            return (
              <g key={i}>
                <polyline points={pts.join(' ')} fill="none" stroke={col} strokeWidth={9} strokeLinecap="round" strokeLinejoin="round" style={{filter: `drop-shadow(0 0 10px ${col}88)`}} />
                <circle cx={X(fo)} cy={Y(hr)} r={12} fill={col} stroke="#0b1220" strokeWidth={4} />
                <text x={X(fo) - 18} y={Y(hr) - 22 + i * 64} fill={col} fontSize={34} fontWeight={800} fontFamily={FONT} textAnchor="end">{team.short} {Math.round(hr)}</text>
              </g>
            );
          })}
        </svg>
      </Card>
    </Stage>
  );
};

const StatsScene: React.FC<{s: CricketScene}> = ({s}) => {
  const {u, vertical, fps} = useLayout();
  const frame = useCurrentFrame();
  const st = s.stats ?? [];
  return (
    <Stage gap={vertical ? 2.6 : 2}>
      {s.kicker ? <Kicker text={s.kicker} /> : null}
      {s.headline ? <Headline text={s.headline} size={vertical ? 6 : 5} /> : null}
      <div style={{display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 1.8 * u, width: '100%'}}>
        {st.map((x, i) => {
          const e = spring({frame: frame - 10 - i * 7, fps, config: {damping: 14}, durationInFrames: 18});
          const v = interpolate(frame, [12 + i * 7, 55 + i * 7], [0, x.value], {...clamp, easing: Easing.out(Easing.cubic)});
          return (
            <Card key={i} style={{padding: `${2.6 * u}px ${2 * u}px`, textAlign: 'center', transform: `scale(${e})`}}>
              <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 9 * u, lineHeight: 1, color: GOLD, fontVariantNumeric: 'tabular-nums', textShadow: '0 0 30px rgba(250,204,21,0.35)'}}>
                {Math.round(v)}{x.suffix ?? ''}
              </div>
              <div style={{fontFamily: FONT, fontWeight: 700, fontSize: 2.5 * u, color: MUTED, letterSpacing: '0.1em', textTransform: 'uppercase', marginTop: 0.8 * u}}>{x.label}</div>
            </Card>
          );
        })}
      </div>
    </Stage>
  );
};

const SceneBody: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  switch (s.type) {
    case 'intro':
      return <IntroScene s={s} p={p} />;
    case 'scoreboard':
      return <ScoreboardScene s={s} p={p} />;
    case 'wicket':
      return s.wicket ? <WicketScene s={s} p={p} /> : null;
    case 'progress':
      return s.progress ? <ProgressScene s={s} p={p} /> : null;
    case 'player':
      return s.player ? <PlayerScene s={s} p={p} /> : null;
    case 'note':
      return <NoteScene s={s} />;
    case 'bowling':
      return s.bowling ? <BowlingScene s={s} p={p} /> : null;
    case 'situation':
      return <SituationScene s={s} p={p} />;
    case 'toss':
      return s.toss ? <TossScene s={s} p={p} /> : null;
    case 'xi':
      return s.xi ? <XiScene s={s} p={p} /> : null;
    case 'worm':
      return s.worm ? <WormScene s={s} p={p} /> : null;
    case 'stats':
      return s.stats ? <StatsScene s={s} /> : null;
    default:
      return null;
  }
};

// ---------------------------------------------------------------- overlays
const Header: React.FC<{p: CricketProps}> = ({p}) => {
  const {u, vertical, height} = useLayout();
  const e = useEnter(0);
  return (
    <div
      style={{
        position: 'absolute',
        top: vertical ? height * 0.04 : 3.4 * u,
        left: 5 * u,
        right: 5 * u,
        display: 'flex',
        justifyContent: vertical ? 'center' : 'space-between',
        alignItems: 'center',
        opacity: e,
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 1.2 * u,
          padding: `${0.8 * u}px ${1.8 * u}px`,
          borderRadius: 999,
          background: 'rgba(2,6,23,0.6)',
          border: `1px solid ${CARD_EDGE}`,
          fontFamily: FONT,
          fontWeight: 800,
          fontSize: 2.1 * u,
          color: '#f8fafc', // always light: these sit on a dark box in every look
          letterSpacing: '0.06em',
        }}
      >
        <span style={{width: 1.2 * u, height: 1.2 * u, borderRadius: '50%', background: p.accent, boxShadow: `0 0 10px ${p.accent}`}} />
        {p.header}
      </div>
      {p.handle && !vertical ? <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 2.1 * u, color: MUTED}}>{p.handle}</div> : null}
    </div>
  );
};

const Captions: React.FC<{p: CricketProps}> = ({p}) => {
  const frame = useCurrentFrame();
  const {u, vertical, height} = useLayout();
  const cur = p.captions.find((c) => frame >= c.from && frame < c.to);
  if (!cur) return null;
  const f3 = Math.max(1, Math.min(3, Math.floor((cur.to - cur.from) / 2) - 0.01));   // very short chunks: shorter fades
  const o = cur.to - cur.from < 3 ? 1 : interpolate(frame, [cur.from, cur.from + f3, cur.to - f3, cur.to], [0, 1, 1, 0], clamp);
  return (
    <div style={{position: 'absolute', left: 4 * u, right: 4 * u, bottom: vertical ? height * 0.14 : 5 * u, display: 'flex', justifyContent: 'center', opacity: o}}>
      <div
        style={{
          padding: `${0.8 * u}px ${2.2 * u}px`,
          borderRadius: 1.4 * u,
          background: 'rgba(2,6,23,0.72)',
          fontFamily: FONT,
          fontWeight: 800,
          fontSize: (vertical ? 4.6 : 3.6) * u,
          lineHeight: 1.35,
          color: '#f8fafc', // always light: these sit on a dark box in every look
          textAlign: 'center',
        }}
      >
        {cur.text}
      </div>
    </div>
  );
};

const Enter: React.FC<{children: React.ReactNode; first: boolean; dur: number; idx: number}> = ({children, first, dur, idx}) => {
  const frame = useCurrentFrame();
  const o = first ? 1 : interpolate(frame, [0, XFADE], [0, 1], clamp);
  const pop = first ? 1 : interpolate(frame, [0, XFADE + 6], [1.06, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  const push = interpolate(frame, [0, Math.max(dur, 1)], [1, 1.07], clamp);            // slow camera push-in
  const dir = idx % 2 ? 1 : -1;
  const drift = interpolate(frame, [0, Math.max(dur, 1)], [0, dir * 1.2], clamp);       // and a gentle sideways drift
  return <AbsoluteFill style={{opacity: o, transform: `scale(${pop * push}) translateX(${drift}%)`}}>{children}</AbsoluteFill>;
};

/** A bright sweep across the frame on every cut. */
const CutFlash: React.FC = () => {
  const frame = useCurrentFrame();
  const x = interpolate(frame, [0, 14], [-60, 160], {...clamp, easing: Easing.inOut(Easing.cubic)});
  const o = interpolate(frame, [0, 4, 14], [0, 0.55, 0], clamp);
  return <AbsoluteFill style={{pointerEvents: 'none', opacity: o,
    background: `linear-gradient(105deg, transparent ${x - 30}%, rgba(255,255,255,0.35) ${x}%, transparent ${x + 30}%)`}} />;
};

/** Shorts: how far through the video (keeps people watching to the end). */
const ProgressBar: React.FC<{accent: string}> = ({accent}) => {
  const frame = useCurrentFrame();
  const {durationInFrames, width, height} = useVideoConfig();
  const u = Math.min(width, height) / 100;
  return (
    <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 1.1 * u, background: 'rgba(255,255,255,0.12)'}}>
      <div style={{height: '100%', width: `${(frame / durationInFrames) * 100}%`, background: accent, boxShadow: `0 0 ${2 * u}px ${accent}`}} />
    </div>
  );
};

export const Cricket: React.FC<CricketProps> = (props) => {
  applyLook(props.look, props.teams?.[0]?.color ?? '#1e3a6e');
  const p = props.look && props.look !== 'navy' ? {...props, accent: GOLD} : props;
  const {fps, durationInFrames} = useVideoConfig();
  const frame = useCurrentFrame();
  const speaking = (f: number) => p.narration.some((n) => f >= n.from - 6 && f < n.from + n.duration + 6);
  const musicVolume = (f: number) => {
    if (!p.music) return 0;
    const fade = Math.min(interpolate(f, [0, fps], [0, 1], clamp), interpolate(f, [durationInFrames - fps * 2, durationInFrames], [1, 0], clamp));
    return (speaking(f) ? p.music.duck : p.music.volume) * fade;
  };
  const endFade = interpolate(frame, [durationInFrames - 15, durationInFrames], [1, 0], clamp);
  return (
    <RoomyCtx.Provider value={!p.showCaptions}>
    <AbsoluteFill style={{backgroundColor: TH.base}}>
      <AbsoluteFill style={{opacity: endFade}}>
        <Backdrop accent={p.accent} />
        {p.scenes.map((s, i) => (
          <Sequence key={i} from={s.from} durationInFrames={Math.max(1, s.duration + (i + 1 < p.scenes.length ? XFADE : 0))} name={`${i}-${s.type}`}>
            <Enter first={i === 0} dur={s.duration + XFADE} idx={i}>
              <SceneBody s={s} p={p} />
            </Enter>
          </Sequence>
        ))}
        {p.scenes.slice(1).map((s, i) => (
          <Sequence key={`f${i}`} from={Math.max(0, s.from - 4)} durationInFrames={16}>
            <CutFlash />
          </Sequence>
        ))}
        <Header p={p} />
        {p.showCaptions ? <Captions p={p} /> : null}
        {p.vertical ? <ProgressBar accent={p.accent} /> : null}
      </AbsoluteFill>
      {p.narration.map((n, i) => (
        <Sequence key={`n${i}`} from={n.from} durationInFrames={n.duration + 2}>
          <Audio src={staticFile(n.src)} />
        </Sequence>
      ))}
      {p.sfx.map((x, i) => (
        <Sequence key={`x${i}`} from={x.from} durationInFrames={fps * 2}>
          <Audio src={staticFile(x.src)} volume={x.volume} />
        </Sequence>
      ))}
      {p.music ? <Audio src={staticFile(p.music.src)} volume={musicVolume} loop /> : null}
    </AbsoluteFill>
    </RoomyCtx.Provider>
  );
};

// ---------------------------------------------------------------- thumbnail (1280x720 still)
export const CricketThumb: React.FC<CricketThumbProps> = (t) => {
  const W = 1280;
  const u = 7.2;
  const lt = teamOf(t.teams, t.left);
  const rt = teamOf(t.teams, t.right);
  const bt = teamOf(t.teams, t.bigTeam);
  return (
    <AbsoluteFill>
      <Backdrop accent={t.accent} />
      <AbsoluteFill style={{background: 'linear-gradient(90deg, rgba(2,6,23,0.85) 0%, rgba(2,6,23,0.2) 60%, transparent)'}} />
      <div style={{position: 'absolute', left: 5 * u, top: 5 * u, display: 'flex', alignItems: 'center', gap: 2 * u}}>
        <Badge team={lt} size={12 * u} />
        <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 5 * u, color: GOLD}}>VS</div>
        <Badge team={rt} size={12 * u} />
        <div style={{marginLeft: 1.5 * u, padding: `${0.8 * u}px ${2 * u}px`, borderRadius: 999, background: RED, color: INK, fontFamily: FONT, fontWeight: 800, fontSize: 3.2 * u, letterSpacing: '0.08em'}}>
          {t.kicker}
        </div>
      </div>
      <div style={{position: 'absolute', left: 5 * u, bottom: 6 * u, width: W * 0.58}}>
        {t.lines.map((l, i) => (
          <div
            key={i}
            style={{
              fontFamily: FONT,
              fontWeight: 800,
              fontSize: 14 * u,
              lineHeight: 1.02,
              color: i % 2 ? GOLD : INK,
              textTransform: 'uppercase',
              WebkitTextStroke: `${0.5 * u}px #020617`,
              paintOrder: 'stroke fill',
              textShadow: '0 8px 30px rgba(0,0,0,0.8)',
            }}
          >
            {l}
          </div>
        ))}
      </div>
      <div style={{position: 'absolute', right: 5 * u, top: 18 * u, bottom: 6 * u, width: W * 0.36, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
        <div
          style={{
            width: 58 * u,
            height: 58 * u,
            borderRadius: '50%',
            background: `radial-gradient(circle at 40% 30%, ${bt.color}, #0b1220 120%)`,
            border: `${1.6 * u}px solid ${bt.accent}`,
            boxShadow: `0 0 ${12 * u}px ${bt.accent}aa`,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 30 * u, lineHeight: 0.9, color: GOLD, WebkitTextStroke: `${0.6 * u}px #020617`, paintOrder: 'stroke fill'}}>{t.big}</div>
          <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 5.4 * u, color: INK, letterSpacing: '0.08em'}}>{t.bigLabel}</div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
