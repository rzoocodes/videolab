// Sample C — "Kinetic neon": big moving type, spring physics, lines that draw themselves, glow.
import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {evolvePath} from '@remotion/paths';
import {noise2D} from '@remotion/noise';
import {loadFont as loadOutfit} from '@remotion/google-fonts/Outfit';
import {loadFont as loadMono} from '@remotion/google-fonts/JetBrainsMono';
import {BEAT, ByTime, Cue, SoundTrack, WordCaptions, clamp, ramp, useSpring} from './common';

const HEAD = loadOutfit('normal', {weights: ['600', '800', '900'], subsets: ['latin']}).fontFamily;
const MONO = loadMono('normal', {weights: ['500', '700'], subsets: ['latin']}).fontFamily;
const CY = '#22d3ee', VI = '#a78bfa', YE = '#facc15', GR = '#4ade80', RE = '#f87171', BG = '#070b18';

const Background: React.FC = () => {
  const f = useCurrentFrame();
  const dots = Array.from({length: 40}, (_, i) => {
    const x = (noise2D('x', i, f / 400) * 0.5 + 0.5) * 1920;
    const y = (noise2D('y', i, f / 400) * 0.5 + 0.5) * 1080;
    return <circle key={i} cx={x} cy={y} r={2 + (i % 3)} fill={i % 2 ? CY : VI} opacity={0.25} />;
  });
  return (
    <AbsoluteFill style={{background: `radial-gradient(1200px 700px at 30% 20%, #12224a 0%, ${BG} 60%)`}}>
      <AbsoluteFill style={{backgroundImage: 'linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)',
        backgroundSize: '80px 80px', backgroundPosition: `0 ${(f * 0.6) % 80}px`}} />
      <svg width={1920} height={1080} style={{position: 'absolute'}}>{dots}</svg>
    </AbsoluteFill>
  );
};

const Glow: React.CSSProperties = {textShadow: `0 0 24px ${CY}88, 0 0 60px ${CY}44`};

/** Scene wrapper: zoom-blur in, slide out. */
const Shot: React.FC<{from: number; to: number; children: React.ReactNode}> = ({from, to, children}) => {
  const f = useCurrentFrame() - from;
  const len = to - from;
  const inP = ramp(f, 0, 10), outP = ramp(f, len - 10, len);
  return (
    <AbsoluteFill style={{opacity: inP * (1 - outP), transform: `scale(${1.08 - 0.08 * inP + 0.06 * outP})`, filter: `blur(${(1 - inP) * 12 + outP * 10}px)`}}>
      {children}
    </AbsoluteFill>
  );
};

const Center: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => (
  <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', ...style}}>{children}</AbsoluteFill>
);

const Pop: React.FC<{at: number; children: React.ReactNode; style?: React.CSSProperties; from?: 'up' | 'down' | 'left' | 'right' | 'zoom'}> = ({at, children, style, from = 'zoom'}) => {
  const p = useSpring(at, 12, 140);
  const d = (1 - p) * 120;
  const t = {up: `translateY(${d}px)`, down: `translateY(${-d}px)`, left: `translateX(${-d}px)`, right: `translateX(${d}px)`, zoom: `scale(${0.3 + 0.7 * p})`}[from];
  return <div style={{opacity: Math.min(1, p * 1.5), transform: t, ...style}}>{children}</div>;
};

// ---------- 1. hook + title
const Laptop: React.FC<{ok: boolean; label: string; at: number; color: string}> = ({ok, label, at, color}) => {
  const p = useSpring(at, 10, 160);
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 18, transform: `scale(${p})`}}>
      <svg width={300} height={210} viewBox="0 0 300 210">
        <rect x={40} y={10} width={220} height={140} rx={12} fill="#0f1830" stroke={color} strokeWidth={5} />
        <rect x={10} y={160} width={280} height={22} rx={8} fill={color} opacity={0.85} />
        {ok ? <path d="M110 80 l25 25 l50 -50" stroke={GR} strokeWidth={12} fill="none" strokeLinecap="round" />
          : <path d="M115 45 l70 70 M185 45 l-70 70" stroke={RE} strokeWidth={12} strokeLinecap="round" />}
      </svg>
      <div style={{fontFamily: HEAD, fontWeight: 800, fontSize: 44, color}}>{label}</div>
    </div>
  );
};

const HookScene: React.FC = () => {
  const f = useCurrentFrame();
  const shake = f > 67 && f < 82 ? Math.sin(f * 2.2) * 10 : 0;
  const titleP = useSpring(BEAT.title, 11, 130);
  const line = ramp(f, BEAT.title + 8, BEAT.title + 26);
  return (
    <>
      {f < BEAT.title ? (
        <Center style={{transform: `translateX(${shake}px)`}}>
          <div style={{display: 'flex', gap: 140, alignItems: 'center'}}>
            <Laptop ok label="Mera laptop" at={4} color={CY} />
            <Pop at={60}><div style={{fontFamily: HEAD, fontWeight: 900, fontSize: 90, color: '#fff'}}>vs</div></Pop>
            <Laptop ok={false} label="Server" at={67} color={VI} />
          </div>
        </Center>
      ) : (
        <Center>
          <div style={{transform: `scale(${0.6 + 0.4 * titleP})`, opacity: titleP, textAlign: 'center'}}>
            <div style={{fontFamily: HEAD, fontWeight: 900, fontSize: 190, color: '#fff', letterSpacing: -4, lineHeight: 1}}>
              Docker <span style={{color: CY, ...Glow}}>kya hai?</span>
            </div>
            <div style={{height: 12, background: `linear-gradient(90deg, ${CY}, ${VI})`, borderRadius: 6, width: `${line * 100}%`, margin: '26px auto 0'}} />
          </div>
        </Center>
      )}
    </>
  );
};

// ---------- 2. app + dependencies -> container
const DEPS = ['Node 22', 'express', 'libssl', '.env', 'Python 3', 'npm packages'];
const ContainerScene: React.FC = () => {
  const f = useCurrentFrame();
  const pack = useSpring(BEAT.pack, 16, 120);
  const label = useSpring(BEAT.container, 9, 180);
  return (
    <Center>
      <div style={{position: 'relative', width: 1000, height: 640}}>
        {/* box behind */}
        <div style={{position: 'absolute', left: 500 - 300 * pack, top: 320 - 230 * pack, width: 600 * pack, height: 460 * pack,
          border: `6px solid ${CY}`, borderRadius: 28, background: `${CY}14`, boxShadow: `0 0 60px ${CY}55, inset 0 0 40px ${CY}22`, opacity: pack}} />
        {/* the app */}
        <Pop at={BEAT.app} style={{position: 'absolute', left: 380, top: 230}}>
          <div style={{width: 240, height: 180, borderRadius: 24, background: 'linear-gradient(135deg,#1e3a8a,#0e7490)', display: 'flex',
            alignItems: 'center', justifyContent: 'center', fontFamily: MONO, fontWeight: 700, fontSize: 46, color: '#fff', boxShadow: '0 20px 50px #0009'}}>app.js</div>
        </Pop>
        {/* dependencies orbit, then get pulled in */}
        {DEPS.map((d, i) => {
          const at = BEAT.deps + i * 12;
          const p = useSpring(at, 13, 120);
          const ang = (i / DEPS.length) * Math.PI * 2 + f / 90;
          const r = interpolate(pack, [0, 1], [420, 175]);
          const x = 500 + Math.cos(ang) * r * (pack > 0.5 ? 1 : 1.05), y = 320 + Math.sin(ang) * r * 0.62;
          return (
            <div key={d} style={{position: 'absolute', left: x, top: y, transform: `translate(-50%,-50%) scale(${p * (1 - 0.25 * pack)})`, opacity: p,
              padding: '12px 24px', borderRadius: 999, background: '#111a33', border: `3px solid ${i % 2 ? VI : YE}`, color: '#fff',
              fontFamily: MONO, fontSize: 30, fontWeight: 700, whiteSpace: 'nowrap'}}>{d}</div>
          );
        })}
        <div style={{position: 'absolute', left: 0, right: 0, top: 590, textAlign: 'center', transform: `scale(${label})`, opacity: label,
          fontFamily: HEAD, fontWeight: 900, fontSize: 110, color: CY, letterSpacing: 6, ...Glow}}>CONTAINER</div>
      </div>
    </Center>
  );
};

// ---------- 3. tiffin analogy
const Tiffin: React.FC<{s?: number}> = ({s = 1}) => (
  <svg width={170 * s} height={230 * s} viewBox="0 0 170 230">
    <path d="M50 30 Q85 -5 120 30" stroke="#cbd5e1" strokeWidth={8} fill="none" />
    {[0, 1, 2].map((i) => <rect key={i} x={15} y={40 + i * 62} width={140} height={56} rx={14} fill={['#38bdf8', '#a78bfa', '#facc15'][i]} />)}
    <rect x={78} y={30} width={14} height={195} rx={6} fill="#e2e8f0" />
  </svg>
);
const PLACES = ['Laptop', 'Server', 'Cloud'];
const TiffinScene: React.FC = () => {
  const f = useCurrentFrame();
  const travelP = interpolate(f, [BEAT.travel, BEAT.same + 10], [0, 2], clamp);
  const eased = Math.floor(travelP) + (1 - Math.cos((travelP % 1) * Math.PI)) / 2;
  return (
    <AbsoluteFill>
      <Center style={{justifyContent: 'flex-start', paddingTop: 110}}>
        <Pop at={BEAT.tiffin}><div style={{fontFamily: HEAD, fontWeight: 900, fontSize: 96, color: '#fff'}}>
          Container = <span style={{color: YE}}>Tiffin box</span></div></Pop>
      </Center>
      {PLACES.map((p, i) => (
        <div key={p} style={{position: 'absolute', left: 360 + i * 600 - 160, top: 600, width: 320, textAlign: 'center'}}>
          <Pop at={BEAT.travel + i * 18} from="up">
            <div style={{height: 14, borderRadius: 7, background: '#1f2a4a', marginBottom: 20}} />
            <div style={{fontFamily: HEAD, fontWeight: 800, fontSize: 48, color: '#94a3b8'}}>{p}</div>
          </Pop>
        </div>
      ))}
      <div style={{position: 'absolute', left: 360 + eased * 600 - 85, top: 365 - Math.abs(Math.sin(travelP * Math.PI)) * 60}}>
        <Pop at={BEAT.tiffin + 6}><Tiffin /></Pop>
      </div>
      <div style={{position: 'absolute', left: 0, right: 0, top: 820, textAlign: 'center'}}>
        <Pop at={BEAT.same + 12}><span style={{fontFamily: HEAD, fontWeight: 900, fontSize: 70, color: GR}}>✓ Har jagah same taste</span></Pop>
      </div>
    </AbsoluteFill>
  );
};

// ---------- 4. flow
const CARDS = [
  {t: 'Dockerfile', s: 'recipe', at: BEAT.dockerfile, c: YE},
  {t: 'Image', s: 'packed tiffin', at: BEAT.image, c: VI},
  {t: 'Container', s: 'running app', at: BEAT.box, c: CY},
];
const FlowScene: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill>
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        {[0, 1].map((i) => {
          const d = `M ${520 + i * 560} 540 L ${840 + i * 560} 540`;
          const p = ramp(f, CARDS[i + 1].at - 22, CARDS[i + 1].at);
          const ev = evolvePath(p, d);
          const dot = 520 + i * 560 + 320 * ((f / 30) % 1);
          return (
            <g key={i}>
              <path d={d} stroke="#334155" strokeWidth={10} strokeLinecap="round" />
              <path d={d} stroke={CARDS[i + 1].c} strokeWidth={10} strokeLinecap="round" strokeDasharray={ev.strokeDasharray} strokeDashoffset={ev.strokeDashoffset} />
              {p >= 1 ? <circle cx={dot} cy={540} r={12} fill="#fff" /> : null}
            </g>
          );
        })}
      </svg>
      {CARDS.map((c, i) => {
        const p = useSpring(c.at, 11, 150);
        const run = i === 2 && f > BEAT.box ? 1 + 0.03 * Math.sin(f / 4) : 1;
        return (
          <div key={c.t} style={{position: 'absolute', left: 240 + i * 560 - 200 + 80, top: 390, width: 280, height: 300, borderRadius: 32, background: '#0f1830',
            border: `5px solid ${c.c}`, boxShadow: `0 0 50px ${c.c}55`, transform: `scale(${p * run}) rotate(${(1 - p) * -12}deg)`, opacity: p,
            display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', gap: 16}}>
            <div style={{fontFamily: HEAD, fontWeight: 900, fontSize: 52, color: '#fff'}}>{c.t}</div>
            <div style={{fontFamily: MONO, fontSize: 28, color: c.c}}>{c.s}</div>
          </div>
        );
      })}
      <Center style={{justifyContent: 'flex-start', paddingTop: 140}}>
        <Pop at={BEAT.s4 + 4} from="down"><div style={{fontFamily: HEAD, fontWeight: 900, fontSize: 84, color: '#fff'}}>Flow <span style={{color: CY}}>simple</span> hai</div></Pop>
      </Center>
    </AbsoluteFill>
  );
};

// ---------- 5. code
const CODE = [
  {t: 'FROM node:22-alpine', at: BEAT.base, note: 'Base image'},
  {t: 'WORKDIR /app', at: BEAT.base + 18, note: ''},
  {t: 'COPY package*.json ./', at: BEAT.copy, note: 'Files copy'},
  {t: 'RUN npm install', at: BEAT.npm, note: 'Install'},
  {t: 'COPY . .', at: BEAT.npm + 22, note: ''},
  {t: 'CMD ["node", "server.js"]', at: BEAT.start, note: 'Start'},
];
const tokenColor = (w: string, i: number) => (i === 0 ? VI : w.startsWith('"') || w.startsWith('[') ? GR : /\d/.test(w) ? YE : '#e2e8f0');
const CodeScene: React.FC = () => {
  const f = useCurrentFrame();
  const win = useSpring(BEAT.s5 + 2, 15, 120);
  const cur = CODE.reduce((a, l, i) => (f >= l.at ? i : a), -1);
  return (
    <Center>
      <div style={{width: 1300, borderRadius: 26, background: '#0b1224', border: '2px solid #1e293b', boxShadow: `0 40px 90px #000a, 0 0 80px ${CY}22`,
        transform: `perspective(1600px) rotateX(${(1 - win) * 25}deg) translateY(${(1 - win) * 200}px)`, opacity: win, overflow: 'hidden'}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 12, padding: '20px 26px', background: '#111a30'}}>
          {[RE, YE, GR].map((c) => <div key={c} style={{width: 18, height: 18, borderRadius: 9, background: c}} />)}
          <div style={{fontFamily: MONO, fontSize: 26, color: '#94a3b8', marginLeft: 16}}>Dockerfile</div>
        </div>
        <div style={{padding: '30px 0'}}>
          {CODE.map((l, i) => {
            const typed = Math.floor(interpolate(f, [l.at, l.at + 16], [0, l.t.length], clamp));
            if (f < l.at) return <div key={i} style={{height: 66}} />;
            const on = i === cur;
            return (
              <div key={i} style={{display: 'flex', alignItems: 'center', height: 66, padding: '0 34px', background: on ? `${CY}18` : 'transparent',
                borderLeft: `6px solid ${on ? CY : 'transparent'}`}}>
                <span style={{fontFamily: MONO, fontSize: 24, color: '#475569', width: 50}}>{i + 1}</span>
                <span style={{fontFamily: MONO, fontSize: 40, fontWeight: 700}}>
                  {l.t.slice(0, typed).split(' ').map((w, k) => <span key={k} style={{color: tokenColor(w, k)}}>{w} </span>)}
                </span>
                {l.note && on ? <Pop at={l.at + 8} from="right" style={{marginLeft: 'auto'}}>
                  <span style={{fontFamily: HEAD, fontWeight: 800, fontSize: 32, color: BG, background: YE, padding: '8px 22px', borderRadius: 999}}>{l.note}</span>
                </Pop> : null}
              </div>
            );
          })}
        </div>
      </div>
    </Center>
  );
};

const BODIES = [HookScene, ContainerScene, TiffinScene, FlowScene, CodeScene];

export const CUES_NEON: Cue[] = [
  [4, 'pop'], [60, 'whoosh'], [67, 'pop'], [BEAT.title, 'whoosh'], [BEAT.title + 8, 'ding', 0.6],
  [BEAT.s2, 'whoosh', 0.6], [BEAT.app, 'pop'], ...DEPS.map((_, i): Cue => [BEAT.deps + i * 12, 'click']), [BEAT.pack, 'whoosh'], [BEAT.container, 'ding'],
  [BEAT.s3, 'whoosh', 0.6], [BEAT.tiffin, 'pop'], [BEAT.travel, 'whoosh', 0.7], [BEAT.travel + 30, 'whoosh', 0.5], [BEAT.same + 12, 'ding'],
  [BEAT.s4, 'whoosh', 0.6], [BEAT.dockerfile, 'pop'], [BEAT.image, 'pop'], [BEAT.box, 'pop'], [BEAT.box + 4, 'ding', 0.5],
  [BEAT.s5, 'whoosh', 0.6], ...CODE.map((l): Cue => [l.at, 'type', 0.8]),
];

export const StyleNeon: React.FC = () => (
  <AbsoluteFill style={{background: BG}}>
    <Background />
    <ByTime bodies={BODIES} Wrap={Shot} />
    <WordCaptions font={HEAD} highlight={YE} size={60} bottom={56} />
    <SoundTrack cues={CUES_NEON} />
  </AbsoluteFill>
);
