/** Cricket Short, "motion" look: the same scenes and voice as Cricket, with kinetic type, whip transitions,
 *  impact shakes/flashes, particles, light streaks, grain and word-by-word captions. */
import React from 'react';
import {AbsoluteFill, Audio, Easing, Sequence, interpolate, random, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {FONT, Field, ProgressScene, applyLook} from './Cricket';
import type {CricketProps, CricketScene, Team} from './types';

const XF = 10; // transition overlap (frames)
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const GOLD = '#facc15';
const RED = '#ef4444';
const INK = '#ffffff';

const useU = () => {
  const {width, height} = useVideoConfig();
  return {u: Math.min(width, height) / 100, width, height};
};
const teamOf = (p: CricketProps, k: string): Team => p.teams[k] ?? {short: k, name: k, color: '#334155', accent: '#94a3b8'};
const teamList = (p: CricketProps) => Object.values(p.teams);

/** damped shake after an impact at frame `at` */
const shake = (f: number, at: number, amp: number, len = 16) => {
  const k = f - at;
  if (k < 0 || k > len) return {x: 0, y: 0};
  const d = 1 - k / len;
  return {x: Math.sin(k * 2.7) * amp * d, y: Math.cos(k * 3.3) * amp * d * 0.7};
};
/** a word that slams in: big + blurred -> settled */
const slam = (f: number, at: number, fps: number) => {
  const s = spring({frame: f - at, fps, config: {damping: 11, mass: 0.6}, durationInFrames: 18});
  return {scale: interpolate(s, [0, 1], [2.6, 1]), blur: interpolate(s, [0, 0.8, 1], [18, 1, 0], clamp), opacity: interpolate(f - at, [0, 3], [0, 1], clamp)};
};
/** red/cyan split on big text, strongest right after an impact */
const split = (f: number, at: number, px: number) => {
  const k = interpolate(f - at, [0, 10], [1, 0.12], clamp) * (f >= at ? 1 : 0);
  return `${-px * k}px 0 rgba(255,40,80,0.85), ${px * k}px 0 rgba(0,220,255,0.85)`;
};

// ---------------------------------------------------------------- backdrop: both teams' colours + moving light
const Backdrop: React.FC<{p: CricketProps; tint: string}> = ({p, tint}) => {
  const f = useCurrentFrame();
  const {u, height} = useU();
  const [a, b] = teamList(p);
  const ca = a?.color ?? '#1e3a8a';
  const cb = b?.color ?? '#7c2d12';
  return (
    <AbsoluteFill style={{background: '#05060d', overflow: 'hidden'}}>
      <AbsoluteFill style={{background: `radial-gradient(ellipse 90% 55% at ${20 + Math.sin(f / 80) * 10}% 0%, ${ca}cc, transparent 70%)`}} />
      <AbsoluteFill style={{background: `radial-gradient(ellipse 90% 55% at ${80 + Math.cos(f / 90) * 10}% 100%, ${cb}cc, transparent 70%)`}} />
      <AbsoluteFill style={{background: `radial-gradient(circle at 50% 45%, ${tint}33, transparent 55%)`}} />
      {/* slow rotating light rays */}
      <AbsoluteFill style={{opacity: 0.18, mixBlendMode: 'screen',
        background: `repeating-conic-gradient(from ${f * 0.25}deg at 50% 40%, rgba(255,255,255,0.5) 0deg 4deg, transparent 4deg 22deg)`,
        maskImage: 'radial-gradient(circle at 50% 40%, black 0%, transparent 65%)', WebkitMaskImage: 'radial-gradient(circle at 50% 40%, black 0%, transparent 65%)'}} />
      {/* anamorphic light streaks drifting across */}
      {[0, 1, 2].map((i) => {
        const y = [0.18, 0.52, 0.81][i] * height;
        const x = ((f * (2 + i) + i * 400) % 1800) - 400;
        return <div key={i} style={{position: 'absolute', top: y, left: x * u / 10.8, width: 60 * u, height: 0.5 * u, borderRadius: 99,
          background: `linear-gradient(90deg, transparent, ${i === 1 ? ca : cb}, #fff, ${i === 1 ? ca : cb}, transparent)`, filter: `blur(${0.6 * u}px)`, opacity: 0.35}} />;
      })}
      {/* drifting embers */}
      {Array.from({length: 34}).map((_, i) => {
        const x = random(`ex${i}`) * 100;
        const sp = 0.05 + random(`es${i}`) * 0.12;
        const y = ((random(`ey${i}`) * 110 - f * sp) % 110 + 110) % 110 - 5;
        const r = 0.25 + random(`er${i}`) * 0.6;
        return <div key={i} style={{position: 'absolute', left: `${x + Math.sin(f / 30 + i) * 1.2}%`, top: `${y}%`, width: r * u, height: r * u, borderRadius: '50%',
          background: i % 3 ? '#fde68a' : '#ffffff', boxShadow: `0 0 ${r * 2 * u}px ${i % 2 ? ca : '#fde68a'}`, opacity: 0.35 + 0.35 * Math.sin(f / 12 + i)}} />;
      })}
      {/* turf glow at the bottom */}
      <AbsoluteFill style={{top: '78%', background: 'linear-gradient(180deg, transparent, rgba(22,101,52,0.45))'}} />
    </AbsoluteFill>
  );
};

/** film grain + vignette over everything */
const Finish: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width="100%" height="100%" style={{position: 'absolute', opacity: 0.09, mixBlendMode: 'overlay'}}>
        <filter id="grain">
          <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" seed={f % 12} />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="100%" height="100%" filter="url(#grain)" />
      </svg>
      <AbsoluteFill style={{background: 'radial-gradient(ellipse 85% 75% at 50% 48%, transparent 55%, rgba(0,0,0,0.65) 100%)'}} />
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- effects
const Flash: React.FC<{at: number; color?: string; strength?: number}> = ({at, color = '#ffffff', strength = 0.85}) => {
  const f = useCurrentFrame();
  const o = interpolate(f - at, [0, 2, 12], [0, strength, 0], clamp);
  return o > 0 ? <AbsoluteFill style={{background: color, opacity: o, mixBlendMode: 'screen', pointerEvents: 'none'}} /> : null;
};

/** sparks bursting out of a point */
const Burst: React.FC<{at: number; x: string; y: string; color?: string; n?: number; reach?: number; seed?: string}> = ({at, x, y, color = GOLD, n = 26, reach = 38, seed = 'b'}) => {
  const f = useCurrentFrame();
  const {u} = useU();
  const k = f - at;
  if (k < 0 || k > 40) return null;
  const t = Easing.out(Easing.cubic)(Math.min(1, k / 26));
  return (
    <div style={{position: 'absolute', left: x, top: y, width: 0, height: 0}}>
      <div style={{position: 'absolute', left: -reach * u * t, top: -reach * u * t, width: 2 * reach * u * t, height: 2 * reach * u * t, borderRadius: '50%',
        border: `${0.7 * u * (1 - t)}px solid ${color}`, opacity: 1 - t}} />
      {Array.from({length: n}).map((_, i) => {
        const ang = (i / n) * Math.PI * 2 + random(`${seed}a${i}`) * 0.4;
        const d = reach * u * t * (0.5 + random(`${seed}d${i}`) * 0.6);
        const len = (2 + random(`${seed}l${i}`) * 4) * u * (1 - t * 0.7);
        return <div key={i} style={{position: 'absolute', left: Math.cos(ang) * d, top: Math.sin(ang) * d, width: len, height: 0.45 * u, borderRadius: 99,
          background: i % 4 ? color : '#fff', boxShadow: `0 0 ${u}px ${color}`, transform: `rotate(${ang}rad)`, transformOrigin: '0 50%', opacity: 1 - t}} />;
      })}
    </div>
  );
};

/** speed lines during a whip */
const WhipLines: React.FC<{dir: number}> = ({dir}) => {
  const f = useCurrentFrame();
  const {u} = useU();
  const o = interpolate(f, [0, 3, XF + 2], [0, 0.9, 0], clamp);
  if (o <= 0) return null;
  return (
    <AbsoluteFill style={{opacity: o, pointerEvents: 'none'}}>
      {Array.from({length: 18}).map((_, i) => {
        const y = random(`wy${i}`) * 100;
        const w = 30 + random(`ww${i}`) * 50;
        const x = interpolate(f, [0, XF], dir > 0 ? [110, -w] : [-w, 110]);
        return <div key={i} style={{position: 'absolute', top: `${y}%`, left: `${x + random(`wx${i}`) * 20}%`, width: `${w}%`, height: (0.2 + random(`wh${i}`) * 0.5) * u,
          background: 'linear-gradient(90deg, transparent, rgba(255,255,255,0.9), transparent)'}} />;
      })}
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- pieces
const Tag: React.FC<{text: string; color?: string; at?: number}> = ({text, color = RED, at = 0}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {u} = useU();
  const s = spring({frame: f - at, fps, config: {damping: 14}, durationInFrames: 16});
  return (
    <div style={{display: 'inline-flex', overflow: 'hidden', padding: `${0.7 * u}px ${2 * u}px`, background: color, transform: `skewX(-12deg) scaleX(${s})`,
      transformOrigin: 'left', boxShadow: `0 0 ${3 * u}px ${color}88`}}>
      <span style={{display: 'block', transform: 'skewX(12deg)', fontFamily: FONT, fontWeight: 800, fontSize: 2.8 * u, letterSpacing: '0.16em', color: INK,
        textTransform: 'uppercase', whiteSpace: 'nowrap', opacity: interpolate(f - at, [6, 12], [0, 1], clamp)}}>{text}</span>
    </div>
  );
};

/** words of a line slam in one after another */
const SlamLine: React.FC<{text: string; at: number; size: number; color?: string; gap?: number; impact?: number}> = ({text, at, size, color = INK, gap = 5, impact}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {u} = useU();
  const words = text.split(/\s+/);
  return (
    <div style={{display: 'flex', flexWrap: 'wrap', justifyContent: 'center', columnGap: size * u * 0.28, rowGap: 0, maxWidth: 92 * u}}>
      {words.map((w, i) => {
        const s = slam(f, at + i * gap, fps);
        return (
          <span key={i} style={{display: 'inline-block', fontFamily: FONT, fontWeight: 800, fontSize: size * u, lineHeight: 1.02, color, letterSpacing: '-0.02em',
            textTransform: 'uppercase', opacity: s.opacity, transform: `scale(${s.scale})`, filter: `blur(${s.blur}px)`,
            textShadow: `${impact !== undefined ? split(f, at + i * gap, 0.8 * u) + ', ' : ''}0 ${u}px ${4 * u}px rgba(0,0,0,0.7)`}}>{w}</span>
        );
      })}
    </div>
  );
};

/** huge number that slams in and counts / rolls */
const BigNumber: React.FC<{text: string; at: number; size: number; color?: string; count?: boolean}> = ({text, at, size, color = GOLD, count = true}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {u} = useU();
  const s = slam(f, at, fps);
  const m = text.match(/^(\d+)(.*)$/);
  const shown = m && count ? `${Math.round(Number(m[1]) * interpolate(f - at, [0, 24], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)}))}${m[2]}` : text;
  return (
    <div style={{fontFamily: FONT, fontWeight: 800, fontSize: size * u, lineHeight: 0.9, color, letterSpacing: '-0.04em', fontVariantNumeric: 'tabular-nums',
      opacity: s.opacity, transform: `scale(${s.scale})`, filter: `blur(${s.blur}px)`, WebkitTextStroke: `${0.35 * u}px #0b0b12`, paintOrder: 'stroke fill',
      textShadow: `${split(f, at + 6, 1.2 * u)}, 0 0 ${8 * u}px ${color}88`}}>{shown}</div>
  );
};

/** replaces the emoji: a drawn motif behind the text */
const Motif: React.FC<{icon?: string | null; at: number; color: string}> = ({icon, at, color}) => {
  const f = useCurrentFrame();
  const {u} = useU();
  const k = f - at;
  const kind = icon === '🎯' ? 'target' : icon === '😮' ? 'shock' : 'burst';
  if (kind === 'target') {
    return (
      <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', top: '-12%'}}>
        <svg width={90 * u} height={90 * u} viewBox="-100 -100 200 200" style={{opacity: 0.55}}>
          {[90, 68, 46, 24].map((r, i) => {
            const e = interpolate(k, [i * 4, i * 4 + 18], [0, 1], {...clamp, easing: Easing.out(Easing.back(1.6))});
            return <circle key={r} r={r * e} fill="none" stroke={i % 2 ? '#fff' : color} strokeWidth={i === 3 ? 10 : 3} opacity={0.5 + i * 0.12} />;
          })}
          <g transform={`rotate(${k * 2})`}>
            <line x1="0" y1="0" x2="0" y2="-95" stroke={color} strokeWidth="2" opacity="0.8" />
            <path d="M0 0 L -14 -95 A 95 95 0 0 1 0 -95 Z" fill={color} opacity="0.25" />
          </g>
          <circle r={6 + Math.sin(k / 4) * 2} fill={color} />
        </svg>
      </AbsoluteFill>
    );
  }
  if (kind === 'shock') {
    // the score cracks: jagged red lightning + a red pulse
    const o = interpolate(k, [0, 4, 30], [0, 1, 0.45], clamp);
    return (
      <AbsoluteFill style={{opacity: o}}>
        <AbsoluteFill style={{background: `radial-gradient(circle at 50% 40%, ${RED}55, transparent 60%)`}} />
        <svg width="100%" height="100%" viewBox="0 0 100 178" preserveAspectRatio="none" style={{position: 'absolute'}}>
          {[[-1, 18], [1, 64], [-1, 122]].map(([d, y], i) => {
            const len = interpolate(k, [i * 3, i * 3 + 10], [0, 1], clamp);
            const pts = Array.from({length: 9}, (_, j) => `${d < 0 ? j * 12.5 * len : 100 - j * 12.5 * len},${y + (j % 2 ? 5 : -5) * (random(`c${i}${j}`) + 0.4)}`);
            return <polyline key={i} points={pts.join(' ')} fill="none" stroke={RED} strokeWidth="0.7" style={{filter: 'drop-shadow(0 0 1.5px #ff4d4d)'}} />;
          })}
        </svg>
      </AbsoluteFill>
    );
  }
  // burst: spiky star + rays behind the number
  const e = interpolate(k, [0, 14], [0, 1], {...clamp, easing: Easing.out(Easing.back(2))});
  const spikes = 16;
  const pts = Array.from({length: spikes * 2}, (_, i) => {
    const r = i % 2 ? 46 : 92;
    const a = (i / (spikes * 2)) * Math.PI * 2;
    return `${Math.cos(a) * r},${Math.sin(a) * r}`;
  }).join(' ');
  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', top: '-16%'}}>
      <svg width={95 * u} height={95 * u} viewBox="-100 -100 200 200" style={{transform: `scale(${e}) rotate(${k * 0.6}deg)`, opacity: 0.5}}>
        <defs>
          <radialGradient id="bst">
            <stop offset="0%" stopColor="#fff7cc" />
            <stop offset="45%" stopColor={color} />
            <stop offset="100%" stopColor={color} stopOpacity="0" />
          </radialGradient>
        </defs>
        <polygon points={pts} fill="url(#bst)" />
      </svg>
    </AbsoluteFill>
  );
};

/** the content area: below the header, above the captions */
const Stage: React.FC<{children: React.ReactNode; gap?: number}> = ({children, gap = 3}) => {
  const {u, height} = useU();
  return (
    <AbsoluteFill style={{top: height * 0.09, bottom: height * 0.25, left: 4 * u, right: 4 * u, height: 'auto', width: 'auto',
      display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: gap * u}}>
      {children}
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- scenes
const NoteMotion: React.FC<{s: CricketScene; p: CricketProps; first: boolean}> = ({s, p, first}) => {
  const f = useCurrentFrame();
  const {u} = useU();
  const kickNum = (s.kicker ?? '').match(/\d+\/\d+|\d+/)?.[0];
  const kickWords = (s.kicker ?? '').replace(kickNum ?? '', '').trim();
  const headHasNum = /\d/.test(s.headline ?? '');
  const [fromScore, toScore] = (s.headline ?? '').split(/\s+to\s+/);
  const isCollapse = headHasNum && !!toScore;
  const at0 = first ? 4 : 6;
  const team = teamList(p)[0];
  const sh = shake(f, at0 + 4, 1.4 * u);
  const sh2 = isCollapse ? shake(f, at0 + 40, 1.8 * u, 20) : {x: 0, y: 0};
  return (
    <AbsoluteFill style={{transform: `translate(${sh.x + sh2.x}px, ${sh.y + sh2.y}px)`}}>
      <Motif icon={s.icon} at={at0} color={isCollapse ? RED : s.icon === '🎯' ? '#22d3ee' : GOLD} />
      <Stage gap={2.6}>
        {isCollapse ? (
          <>
            {s.kicker ? <Tag text={s.kicker} at={at0} /> : null}
            <div style={{position: 'relative', height: 26 * u, width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
              <div style={{position: 'absolute', opacity: interpolate(f, [at0 + 36, at0 + 40], [1, 0], clamp)}}>
                <BigNumber text={fromScore} at={at0 + 4} size={24} color={INK} />
              </div>
              {f >= at0 + 40 ? <div style={{position: 'absolute'}}><BigNumber text={toScore} at={at0 + 40} size={24} color={RED} count={false} /></div> : null}
            </div>
            <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 4 * u, color: INK, letterSpacing: '0.04em', opacity: interpolate(f, [at0 + 50, at0 + 60], [0, 1], clamp),
              transform: `translateY(${interpolate(f, [at0 + 50, at0 + 60], [3 * u, 0], clamp)}px)`, textAlign: 'center'}}>{s.sub}</div>
          </>
        ) : (
          <>
            {kickNum && !headHasNum ? (
              <>
                <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 3.4 * u, letterSpacing: '0.3em', color: team?.color ?? GOLD,
                  opacity: interpolate(f, [at0, at0 + 8], [0, 1], clamp), textTransform: 'uppercase'}}>{kickWords}</div>
                <BigNumber text={kickNum} at={at0} size={30} />
              </>
            ) : s.kicker ? <Tag text={s.kicker} at={at0} color={s.icon === '🎯' ? '#0891b2' : RED} /> : null}
            {s.headline ? <SlamLine text={s.headline} at={at0 + (kickNum && !headHasNum ? 18 : 6)} size={headHasNum ? ((s.headline ?? '').length > 12 ? 9 : 11) : 8.5} color={headHasNum ? GOLD : INK} impact={0} /> : null}
            {s.sub ? (
              <div style={{padding: `${1 * u}px ${2.4 * u}px`, borderRadius: 99, background: 'rgba(255,255,255,0.1)', border: '1px solid rgba(255,255,255,0.25)',
                fontFamily: FONT, fontWeight: 800, fontSize: 3.6 * u, color: INK, opacity: interpolate(f, [at0 + 34, at0 + 44], [0, 1], clamp),
                transform: `scale(${interpolate(f, [at0 + 34, at0 + 44], [0.7, 1], {...clamp, easing: Easing.out(Easing.back(2))})})`}}>{s.sub}</div>
            ) : null}
          </>
        )}
      </Stage>
      <Flash at={at0 + 4} strength={first ? 0.45 : 0.35} />
      {isCollapse ? <Flash at={at0 + 40} color={RED} strength={0.6} /> : null}
      <Burst at={at0 + 4} x="50%" y="38%" color={isCollapse ? RED : GOLD} seed={`n${s.from}`} />
      <Sequence from={at0 + 2} durationInFrames={60}><Audio src={staticFile('sfx/bat_hit.mp3')} volume={first ? 0.8 : 0.5} /></Sequence>
      {isCollapse ? <Sequence from={at0 + 40} durationInFrames={40}><Audio src={staticFile('sfx/pop.wav')} volume={0.7} /></Sequence> : null}
    </AbsoluteFill>
  );
};

/** existing run rail, bigger, with a red hit on every wicket */
const ProgressMotion: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const f = useCurrentFrame();
  const {u} = useU();
  const g = s.progress!;
  const end = Math.max(40, s.duration * 0.85);
  const span = Math.max(1, g.endScore - g.startScore);
  const inv = (q: number) => {
    let lo = 0, hi = 1;
    for (let i = 0; i < 24; i++) { const m = (lo + hi) / 2; if (Easing.inOut(Easing.cubic)(m) < q) lo = m; else hi = m; }
    return lo;
  };
  const hits = g.marks.filter((m) => m.kind === 'wicket').map((m) => Math.round(15 + (end - 15) * inv((m.score - g.startScore) / span)));
  let sx = 0, sy = 0;
  hits.forEach((h) => { const k = shake(f, h, 0.9 * u, 12); sx += k.x; sy += k.y; });
  return (
    <AbsoluteFill style={{transform: `translate(${sx}px, ${sy}px) scale(1.06)`}}>
      <ProgressScene s={s} p={p} />
      {hits.map((h, i) => <Flash key={i} at={h} color={RED} strength={0.28} />)}
      {hits.map((h, i) => <Sequence key={`a${i}`} from={h} durationInFrames={30}><Audio src={staticFile('sfx/pop.wav')} volume={0.35} /></Sequence>)}
    </AbsoluteFill>
  );
};

const WICKET_DONE: Record<string, number> = {bowled: 80, lbw: 76, stumped: 92, 'run out': 92, caught: 92, 'caught and bowled': 92};
const WicketMotion: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {u, width, height} = useU();
  const w = s.wicket!;
  const done = WICKET_DONE[w.how] ?? 92;
  const size = width * 1.02;
  // camera: push in on the batter as the ball comes, punch at the impact, ease back out
  const zoom = interpolate(f, [0, 40, done - 2, done + 4, done + 40], [1, 1.08, 1.5, 1.62, 1.12], {...clamp, easing: Easing.inOut(Easing.cubic)});
  const sh = shake(f, done, 2.2 * u, 22);
  const card = spring({frame: f - done - 24, fps, config: {damping: 16}, durationInFrames: 22});
  const how = w.how === 'bowled' ? `b ${w.bowler}` : w.how === 'lbw' ? `lbw b ${w.bowler}` : w.how === 'caught and bowled' ? `c & b ${w.bowler}`
    : w.how === 'run out' ? `run out (${w.fielder ?? ''})` : w.how === 'stumped' ? `st ${w.fielder ?? ''} b ${w.bowler}` : `c ${w.fielder ?? '?'} b ${w.bowler}`;
  const bat = teamOf(p, w.batting);
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{top: height * 0.07, height: size, transform: `translate(${sh.x}px, ${sh.y}px)`, overflow: 'hidden', alignItems: 'center', justifyContent: 'center'}}>
        <div style={{transform: `scale(${zoom})`, transformOrigin: '50% 59%'}}>
          <Field s={s} p={p} size={size} />
        </div>
      </AbsoluteFill>
      <Flash at={done} strength={0.7} />
      <Burst at={done} x="50%" y={`${(height * 0.07 + size * 0.59) / height * 100}%`} color={GOLD} n={34} reach={46} seed="wk" />
      {/* lower third */}
      <div style={{position: 'absolute', left: 0, right: 0, top: height * 0.07 + size * 0.86, display: 'flex', flexDirection: 'column', alignItems: 'flex-start',
        transform: `translateX(${(1 - card) * -110}%)`}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 1.6 * u, marginLeft: 4 * u}}>
          <Tag text={s.kicker ?? 'Wicket'} at={done + 26} />
          <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 3.2 * u, color: INK, opacity: 0.85}}>{bat.short} {w.at}</div>
        </div>
        <div style={{marginTop: 1 * u, padding: `${1.6 * u}px ${4 * u}px ${1.8 * u}px`, width: '88%',
          background: `linear-gradient(90deg, ${bat.color}ee, ${bat.color}99 60%, transparent)`, clipPath: 'polygon(0 0, 100% 0, 94% 100%, 0 100%)'}}>
          <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 7 * u, color: INK, lineHeight: 1, textTransform: 'uppercase', letterSpacing: '-0.01em'}}>{w.batter}</div>
          <div style={{display: 'flex', gap: 2 * u, alignItems: 'baseline', marginTop: 0.6 * u}}>
            <span style={{fontFamily: FONT, fontWeight: 800, fontSize: 5 * u, color: GOLD}}>{w.runs}</span>
            <span style={{fontFamily: FONT, fontWeight: 800, fontSize: 3.4 * u, color: INK}}>{how}</span>
          </div>
        </div>
        {w.detail ? <div style={{marginLeft: 4 * u, marginTop: 1 * u, fontFamily: FONT, fontWeight: 600, fontSize: 2.8 * u, color: 'rgba(255,255,255,0.8)',
          opacity: interpolate(f, [done + 40, done + 50], [0, 1], clamp)}}>{w.detail}</div> : null}
      </div>
      <Sequence from={done} durationInFrames={90}><Audio src={staticFile('sfx/cheer_big.mp3')} volume={0.45} /></Sequence>
      <Sequence from={done + 22} durationInFrames={30}><Audio src={staticFile('sfx/whoosh.wav')} volume={0.3} /></Sequence>
    </AbsoluteFill>
  );
};

const initials = (n: string) => n.split(/\s+/).map((x) => x[0]).join('').slice(0, 2).toUpperCase();

const PlayerMotion: React.FC<{s: CricketScene; p: CricketProps}> = ({s, p}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {u, width, height} = useU();
  const pl = s.player!;
  const team = teamOf(p, pl.team);
  const slab = spring({frame: f, fps, config: {damping: 18}, durationInFrames: 20});
  const sixes = Number(pl.facts.find((x) => /six/i.test(x))?.match(/\d+/)?.[0] ?? 0);
  const numAt = 14;
  const sixAt = (i: number) => 44 + i * 9;
  const sh = shake(f, numAt + 8, 1.6 * u);
  const [first, ...rest] = pl.name.split(' ');
  return (
    <AbsoluteFill style={{transform: `translate(${sh.x}px, ${sh.y}px)`}}>
      {/* diagonal team slab */}
      <div style={{position: 'absolute', left: '-20%', right: '-20%', top: height * 0.2, height: height * 0.34, background: `linear-gradient(90deg, ${team.color}, ${team.color}aa)`,
        transform: `rotate(-8deg) translateX(${(1 - slab) * -120}%)`, boxShadow: `0 0 ${8 * u}px ${team.color}88`}} />
      <div style={{position: 'absolute', left: '-20%', right: '-20%', top: height * 0.2 + height * 0.34, height: 1.2 * u, background: GOLD,
        transform: `rotate(-8deg) translateX(${(1 - slab) * 120}%)`}} />
      {/* big initials watermark */}
      <div style={{position: 'absolute', right: -4 * u, top: height * 0.17, fontFamily: FONT, fontWeight: 800, fontSize: 46 * u, color: 'rgba(255,255,255,0.12)',
        transform: `rotate(-8deg) translateX(${interpolate(f, [0, s.duration], [6 * u, -6 * u])}px)`, letterSpacing: '-0.06em'}}>{initials(pl.name)}</div>
      <div style={{position: 'absolute', left: 6 * u, top: height * 0.1}}>
        {s.kicker ? <Tag text={s.kicker} at={4} color="#111827" /> : null}
      </div>
      <div style={{position: 'absolute', left: 6 * u, top: height * 0.24, transform: 'rotate(-8deg)', transformOrigin: 'left'}}>
        <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 5 * u, color: INK, opacity: interpolate(f, [6, 14], [0, 1], clamp), letterSpacing: '0.1em', textTransform: 'uppercase'}}>{first}</div>
        <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 11 * u, color: INK, lineHeight: 0.9, textTransform: 'uppercase',
          transform: `translateX(${interpolate(f, [8, 22], [-40 * u, 0], {...clamp, easing: Easing.out(Easing.cubic)})}px)`}}>{rest.join(' ')}</div>
      </div>
      <div style={{position: 'absolute', right: 6 * u, top: height * 0.31, display: 'flex', alignItems: 'baseline', gap: u}}>
        <BigNumber text={String(pl.value)} at={numAt} size={34} />
        <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 4 * u, color: INK, opacity: interpolate(f, [numAt + 10, numAt + 18], [0, 1], clamp)}}>{pl.unit}{/not out/i.test(pl.facts.join(' ')) ? '*' : ''}</div>
      </div>
      {/* one ball per six, each bursting in */}
      <div style={{position: 'absolute', left: 0, right: 0, top: height * 0.58, display: 'flex', justifyContent: 'center', gap: 3 * u}}>
        {Array.from({length: sixes}).map((_, i) => {
          const e = spring({frame: f - sixAt(i), fps, config: {damping: 9}, durationInFrames: 18});
          return (
            <div key={i} style={{position: 'relative', width: 13 * u, height: 13 * u, transform: `scale(${e})`}}>
              <div style={{width: '100%', height: '100%', borderRadius: '50%', background: 'radial-gradient(circle at 35% 30%, #ff8a8a, #b91c1c 60%, #450a0a)',
                boxShadow: `0 0 ${3 * u}px ${RED}aa`, display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: FONT, fontWeight: 800, fontSize: 6 * u, color: INK}}>6</div>
              <svg viewBox="0 0 100 100" style={{position: 'absolute', inset: 0}}><path d="M30 8 Q 50 50 30 92 M70 8 Q 50 50 70 92" stroke="#fde68a" strokeWidth="2.5" fill="none" strokeDasharray="5 4" /></svg>
            </div>
          );
        })}
      </div>
      {Array.from({length: sixes}).map((_, i) => <Burst key={i} at={sixAt(i)} x={`${50 + (i - (sixes - 1) / 2) * 16 * u / width * 100}%`} y={`${(height * 0.58 + 6.5 * u) / height * 100}%`} n={14} reach={14} seed={`s${i}`} />)}
      {Array.from({length: sixes}).map((_, i) => <Sequence key={`a${i}`} from={sixAt(i)} durationInFrames={40}><Audio src={staticFile('sfx/bat_hit.mp3')} volume={0.35} /></Sequence>)}
      <div style={{position: 'absolute', left: 4 * u, right: 4 * u, top: height * 0.67, display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: 1.4 * u}}>
        {pl.facts.filter((x) => !/six/i.test(x)).map((x, i) => {
          const e = spring({frame: f - 44 - sixes * 9 - i * 8, fps, config: {damping: 14}, durationInFrames: 18});
          return <div key={i} style={{padding: `${1 * u}px ${2.4 * u}px`, borderRadius: 99, background: 'rgba(0,0,0,0.45)', border: `2px solid ${team.color}`,
            fontFamily: FONT, fontWeight: 800, fontSize: 3.4 * u, color: INK, transform: `translateY(${(1 - e) * 6 * u}px)`, opacity: e}}>{x}</div>;
        })}
      </div>
      <Flash at={numAt + 6} strength={0.5} />
    </AbsoluteFill>
  );
};

const SituationMotion: React.FC<{s: CricketScene; p: CricketProps; tail: number}> = ({s, p, tail}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {u} = useU();
  const big = s.big;
  // slot-machine roll that lands on the target
  const landAt = 40;
  const rolling = f < landAt;
  const val = big ? (rolling ? Math.floor(random(`r${Math.floor(f / 2)}`) * 900 + 100) : big.value) : 0;
  const land = spring({frame: f - landAt, fps, config: {damping: 9}, durationInFrames: 20});
  const sh = shake(f, landAt, 2 * u);
  const tiles = s.tiles ?? [];
  const qAt = landAt + 30 + tiles.length * 10;
  const q = spring({frame: f - qAt, fps, config: {damping: 10}, durationInFrames: 22});
  const chase = teamList(p).find((t) => (s.question ?? '').includes(t.name)) ?? teamList(p)[1];
  return (
    <AbsoluteFill style={{transform: `translate(${sh.x}px, ${sh.y}px)`}}>
      <Stage gap={2.6}>
        {s.kicker ? <Tag text={s.kicker} at={2} color="#111827" /> : null}
        {big ? (
          <div style={{textAlign: 'center'}}>
            <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 34 * u, lineHeight: 0.85, color: rolling ? 'rgba(250,204,21,0.55)' : GOLD, letterSpacing: '-0.05em',
              fontVariantNumeric: 'tabular-nums', filter: rolling ? `blur(${0.5 * u}px)` : 'none', transform: `scale(${rolling ? 0.9 : 0.9 + 0.1 * land})`,
              WebkitTextStroke: `${0.4 * u}px #0b0b12`, paintOrder: 'stroke fill', textShadow: `${split(f, landAt, 1.4 * u)}, 0 0 ${10 * u}px rgba(250,204,21,0.5)`}}>
              {val}
            </div>
            <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 4.6 * u, color: INK, letterSpacing: '0.2em', opacity: interpolate(f, [landAt, landAt + 8], [0, 1], clamp)}}>{big.label}</div>
          </div>
        ) : null}
        <div style={{display: 'flex', gap: 1.4 * u, width: '100%', justifyContent: 'center'}}>
          {tiles.map((t, i) => {
            const e = spring({frame: f - landAt - 12 - i * 10, fps, config: {damping: 14}, durationInFrames: 18});
            return (
              <div key={i} style={{flex: 1, maxWidth: 30 * u, padding: `${1.6 * u}px ${1.4 * u}px`, background: 'rgba(0,0,0,0.45)', borderTop: `${0.6 * u}px solid ${[GOLD, RED, '#22d3ee'][i % 3]}`,
                transform: `translateY(${(1 - e) * 12 * u}px)`, opacity: e, textAlign: 'center'}}>
                <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 6 * u, color: INK, lineHeight: 1}}>{t.value}</div>
                <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 2.3 * u, color: 'rgba(255,255,255,0.75)', marginTop: 0.6 * u}}>{t.label}</div>
              </div>
            );
          })}
        </div>
        {s.question ? (
          <div style={{padding: `${1.8 * u}px ${3.6 * u}px`, background: `linear-gradient(90deg, ${chase?.color ?? '#1e3a8a'}, ${chase?.accent ?? RED})`,
            transform: `scale(${q * (1 + 0.03 * Math.sin((f - qAt) / 5) * (f > qAt + 20 ? 1 : 0))}) skewX(-6deg)`, boxShadow: `0 0 ${6 * u}px ${chase?.accent ?? RED}99`}}>
            <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 5.2 * u, color: INK, textAlign: 'center', transform: 'skewX(6deg)', textTransform: 'uppercase'}}>{s.question}</div>
          </div>
        ) : null}
        <div style={{fontFamily: FONT, fontWeight: 800, fontSize: 3.2 * u, color: GOLD, letterSpacing: '0.18em', opacity: interpolate(f, [qAt + 40, qAt + 50], [0, 1], clamp) * (0.7 + 0.3 * Math.sin(f / 6))}}>
          FOLLOW FOR THE CHASE ▶
        </div>
      </Stage>
      <Flash at={landAt} strength={0.6} />
      <Burst at={landAt} x="50%" y="34%" n={30} reach={44} seed="sit" />
      <Sequence from={landAt} durationInFrames={40}><Audio src={staticFile('sfx/pop.wav')} volume={0.6} /></Sequence>
      <Sequence from={landAt} durationInFrames={120}><Audio src={staticFile('sfx/cheer_small.mp3')} volume={0.3} /></Sequence>
    </AbsoluteFill>
  );
};

const Body: React.FC<{s: CricketScene; p: CricketProps; i: number; tail: number}> = ({s, p, i, tail}) => {
  switch (s.type) {
    case 'note': return <NoteMotion s={s} p={p} first={i === 0} />;
    case 'progress': return s.progress ? <ProgressMotion s={s} p={p} /> : null;
    case 'wicket': return s.wicket ? <WicketMotion s={s} p={p} /> : null;
    case 'player': return s.player ? <PlayerMotion s={s} p={p} /> : null;
    case 'situation': return <SituationMotion s={s} p={p} tail={tail} />;
    default: return <NoteMotion s={s} p={p} first={i === 0} />;
  }
};

/** whip in from one side, whip out to the other, slow push-in between */
const Whip: React.FC<{children: React.ReactNode; first: boolean; last: boolean; dur: number; dir: number}> = ({children, first, last, dur, dir}) => {
  const f = useCurrentFrame();
  const inK = first ? 1 : interpolate(f, [0, XF], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  const outK = last ? 0 : interpolate(f, [dur - XF, dur], [0, 1], {...clamp, easing: Easing.in(Easing.cubic)});
  const x = (1 - inK) * 70 * dir - outK * 70 * dir;
  const blur = (1 - inK) * 24 + outK * 24;
  const push = interpolate(f, [0, dur], [1, 1.06], clamp);
  return <AbsoluteFill style={{transform: `translateX(${x}%) scale(${push})`, filter: blur > 0.3 ? `blur(${blur}px)` : undefined, opacity: 1 - outK * 0.6}}>{children}</AbsoluteFill>;
};

// ---------------------------------------------------------------- overlays
const Header: React.FC<{p: CricketProps}> = ({p}) => {
  const {u, height} = useU();
  const [a, b] = teamList(p);
  return (
    <div style={{position: 'absolute', top: height * 0.035, left: 0, right: 0, display: 'flex', justifyContent: 'center'}}>
      <div style={{display: 'flex', alignItems: 'center', gap: 1.2 * u, padding: `${0.8 * u}px ${2 * u}px`, borderRadius: 99, background: 'rgba(0,0,0,0.55)',
        border: '1px solid rgba(255,255,255,0.2)', fontFamily: FONT, fontWeight: 800, fontSize: 2.4 * u, color: INK, letterSpacing: '0.08em'}}>
        <span style={{width: 1.4 * u, height: 1.4 * u, borderRadius: '50%', background: a?.color}} />
        <span style={{width: 1.4 * u, height: 1.4 * u, borderRadius: '50%', background: b?.color, marginLeft: -0.8 * u}} />
        {p.header}
      </div>
    </div>
  );
};

/** captions: big, word by word, the spoken word lit gold */
const Captions: React.FC<{p: CricketProps}> = ({p}) => {
  const f = useCurrentFrame();
  const {u, height} = useU();
  const cur = p.captions.find((c) => f >= c.from && f < c.to);
  if (!cur) return null;
  const words = cur.text.split(/\s+/);
  const weights = words.map((w) => w.length + 2);
  const total = weights.reduce((a, b) => a + b, 0);
  const prog = (f - cur.from) / Math.max(1, cur.to - cur.from);
  let acc = 0;
  const active = weights.findIndex((wt) => (acc += wt) / total > prog);
  const pop = interpolate(f - cur.from, [0, 5], [0.85, 1], {...clamp, easing: Easing.out(Easing.back(2))});
  return (
    <div style={{position: 'absolute', left: 5 * u, right: 5 * u, bottom: height * 0.12, display: 'flex', flexWrap: 'wrap', justifyContent: 'center',
      columnGap: 1.4 * u, transform: `scale(${pop})`}}>
      {words.map((w, i) => (
        <span key={i} style={{fontFamily: FONT, fontWeight: 800, fontSize: 6 * u, lineHeight: 1.2, color: i === active ? GOLD : i < active ? INK : 'rgba(255,255,255,0.6)',
          WebkitTextStroke: `${0.5 * u}px #000`, paintOrder: 'stroke fill', textShadow: '0 4px 18px rgba(0,0,0,0.8)',
          transform: `scale(${i === active ? 1.1 : 1})`, display: 'inline-block', margin: `0 ${0.5 * u}px`}}>{w}</span>
      ))}
    </div>
  );
};

const ProgressBar: React.FC<{p: CricketProps}> = ({p}) => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const {u} = useU();
  const [a, b] = teamList(p);
  return (
    <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 1.2 * u, background: 'rgba(255,255,255,0.1)'}}>
      <div style={{height: '100%', width: `${(f / durationInFrames) * 100}%`, background: `linear-gradient(90deg, ${a?.color}, ${GOLD}, ${b?.color})`, boxShadow: `0 0 ${2 * u}px ${GOLD}`}} />
    </div>
  );
};

export const CricketMotion: React.FC<CricketProps> = (props) => {
  applyLook('navy', teamList(props)[0]?.color ?? '#1e3a6e');
  const p = props;
  const {fps, durationInFrames} = useVideoConfig();
  const f = useCurrentFrame();
  const n = p.scenes.length;
  const tail = durationInFrames - (p.scenes[n - 1].from + p.scenes[n - 1].duration);
  const tintAt = p.scenes.find((s) => f >= s.from && f < s.from + s.duration);
  const tint = tintAt?.type === 'wicket' || /WICKET/i.test(tintAt?.kicker ?? '') ? RED : tintAt?.type === 'situation' ? '#22d3ee' : GOLD;
  const speaking = (x: number) => p.narration.some((nn) => x >= nn.from - 6 && x < nn.from + nn.duration + 6);
  return (
    <AbsoluteFill style={{background: '#05060d'}}>
      <Backdrop p={p} tint={tint} />
      {p.scenes.map((s, i) => {
        const last = i === n - 1;
        const dur = s.duration + (last ? tail : XF);
        return (
          <Sequence key={i} from={s.from} durationInFrames={Math.max(1, dur)} name={`${i}-${s.type}`}>
            <Whip first={i === 0} last={last} dur={dur} dir={i % 2 ? -1 : 1}>
              <Body s={s} p={p} i={i} tail={tail} />
            </Whip>
          </Sequence>
        );
      })}
      {p.scenes.slice(1).map((s, i) => (
        <Sequence key={`w${i}`} from={Math.max(0, s.from - 2)} durationInFrames={XF + 4}>
          <WhipLines dir={(i + 1) % 2 ? -1 : 1} />
          <Audio src={staticFile('sfx/whoosh.wav')} volume={0.4} />
        </Sequence>
      ))}
      <Header p={p} />
      {p.showCaptions ? <Captions p={p} /> : null}
      <ProgressBar p={p} />
      <Finish />
      {p.narration.map((nn, i) => (
        <Sequence key={`n${i}`} from={nn.from} durationInFrames={nn.duration + 2}>
          <Audio src={staticFile(nn.src)} />
        </Sequence>
      ))}
      {/* stadium bed under everything, lower while the voice speaks */}
      <Audio src={staticFile('sfx/crowd.mp3')} loop volume={(x) => (speaking(x) ? 0.05 : 0.12) * interpolate(x, [0, fps, durationInFrames - fps, durationInFrames], [0, 1, 1, 0], clamp)} />
      {p.music ? <Audio src={staticFile(p.music.src)} volume={(x) => (speaking(x) ? p.music!.duck : p.music!.volume)} loop /> : null}
    </AbsoluteFill>
  );
};
