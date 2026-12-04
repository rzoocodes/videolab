// Sample B — "Whiteboard": Rough.js hand-drawn shapes drawn stroke by stroke on paper, marker handwriting.
import React, {useMemo} from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import rough from 'roughjs';
import type {Drawable, Options} from 'roughjs/bin/core';
import {getLength} from '@remotion/paths';
import {loadFont as loadKalam} from '@remotion/google-fonts/Kalam';
import {loadFont as loadMarker} from '@remotion/google-fonts/PermanentMarker';
import {BEAT, ByTime, Cue, SoundTrack, WordCaptions, clamp, ramp, useSpring} from './common';

const HAND = loadKalam('normal', {weights: ['400', '700'], subsets: ['latin']}).fontFamily;
const MARK = loadMarker('normal', {weights: ['400'], subsets: ['latin']}).fontFamily;
const INK = '#1f2937', BLUE = '#2563eb', RED = '#dc2626', GREEN = '#16a34a', ORANGE = '#ea580c', PAPER = '#fbf8f1';
const gen = rough.generator();

type Shape = (o: Options) => Drawable;
/** Draws rough shapes stroke by stroke between frames `at` and `at + dur`. */
const Draw: React.FC<{at: number; dur?: number; shapes: Shape[]; color?: string; width?: number; fill?: string; seed?: number}> = ({
  at, dur = 18, shapes, color = INK, width = 4, fill, seed = 3,
}) => {
  const f = useCurrentFrame();
  const paths = useMemo(() => shapes.flatMap((s, i) => gen.toPaths(s({seed: seed + i, stroke: color, strokeWidth: width, roughness: 1.6, bowing: 1.2,
    fill, fillStyle: 'hachure', hachureGap: 14, fillWeight: 2.5}))).map((p) => ({...p, len: getLength(p.d)})), [shapes, color, width, fill, seed]);
  const total = paths.reduce((a, p) => a + p.len, 0);
  const drawn = interpolate(f, [at, at + dur], [0, total], clamp);
  let acc = 0;
  return (
    <svg width={1920} height={1080} style={{position: 'absolute', inset: 0}}>
      {paths.map((p, i) => {
        const show = Math.max(0, Math.min(p.len, drawn - acc));
        acc += p.len;
        if (show <= 0) return null;
        return <path key={i} d={p.d} stroke={p.stroke} strokeWidth={p.strokeWidth} fill="none" strokeLinecap="round" strokeDasharray={`${show} ${p.len + 1}`} />;
      })}
    </svg>
  );
};

/** Handwriting that writes itself left to right. */
const Write: React.FC<{at: number; x: number; y: number; size?: number; color?: string; font?: string; dur?: number; center?: boolean; children: string}> = ({
  at, x, y, size = 56, color = INK, font = HAND, dur, center, children,
}) => {
  const f = useCurrentFrame();
  const p = ramp(f, at, at + (dur ?? Math.max(8, children.length * 1.4)));
  return (
    <div style={{position: 'absolute', left: x, top: y, transform: center ? 'translateX(-50%)' : undefined, fontFamily: font, fontSize: size, fontWeight: 700,
      color, whiteSpace: 'nowrap', clipPath: `inset(-20% ${100 - p * 100}% -20% -5%)`}}>{children}</div>
  );
};

const Paper: React.FC = () => (
  <AbsoluteFill style={{background: PAPER}}>
    <AbsoluteFill style={{backgroundImage: 'radial-gradient(#d6d0c2 1.4px, transparent 1.4px)', backgroundSize: '36px 36px', opacity: 0.8}} />
    <AbsoluteFill style={{boxShadow: 'inset 0 0 160px rgba(120,100,60,0.18)'}} />
  </AbsoluteFill>
);

/** Whole-board camera: gentle drift + wipe between scenes. */
const Board: React.FC<{from: number; to: number; children: React.ReactNode}> = ({from, to, children}) => {
  const f = useCurrentFrame() - from;
  const len = to - from;
  const out = ramp(f, len - 12, len);
  const s = 1 + f * 0.00012;
  return <AbsoluteFill style={{transform: `scale(${s}) translateX(${-out * 1920}px)`}}>{children}</AbsoluteFill>;
};

// ---------- shapes
const rect = (x: number, y: number, w: number, h: number): Shape => (o) => gen.rectangle(x, y, w, h, o);
const line = (x1: number, y1: number, x2: number, y2: number): Shape => (o) => gen.line(x1, y1, x2, y2, o);
const ell = (x: number, y: number, w: number, h: number): Shape => (o) => gen.ellipse(x, y, w, h, o);
const arrow = (x1: number, y1: number, x2: number, y2: number): Shape[] => {
  const a = Math.atan2(y2 - y1, x2 - x1);
  return [line(x1, y1, x2, y2), line(x2, y2, x2 - 30 * Math.cos(a - 0.45), y2 - 30 * Math.sin(a - 0.45)), line(x2, y2, x2 - 30 * Math.cos(a + 0.45), y2 - 30 * Math.sin(a + 0.45))];
};
const laptop = (x: number, y: number): Shape[] => [rect(x, y, 300, 190), line(x - 40, y + 215, x + 340, y + 215), line(x - 40, y + 215, x, y + 190), line(x + 340, y + 215, x + 300, y + 190)];
const tick = (x: number, y: number): Shape => (o) => gen.linearPath([[x, y], [x + 35, y + 40], [x + 110, y - 50]], o);
const cross = (x: number, y: number): Shape[] => [line(x, y, x + 100, y + 100), line(x + 100, y, x, y + 100)];

// ---------- scenes
const HookScene: React.FC = () => (
  <>
    <Draw at={2} dur={22} shapes={laptop(330, 300)} />
    <Draw at={20} dur={10} shapes={[tick(420, 400)]} color={GREEN} width={9} />
    <Write at={8} x={480} y={560} center size={54}>Mera laptop</Write>
    <Draw at={60} dur={22} shapes={[rect(1300, 260, 260, 300), line(1300, 360, 1560, 360), line(1300, 460, 1560, 460)]} />
    <Draw at={75} dur={10} shapes={cross(1380, 360)} color={RED} width={9} />
    <Write at={70} x={1430} y={580} center size={54}>Server</Write>
    <Write at={56} x={960} y={360} center size={110} font={MARK} color={ORANGE}>vs</Write>
    {/* title over a white-out */}
    <TitleCard />
  </>
);
const TitleCard: React.FC = () => {
  const f = useCurrentFrame();
  if (f < BEAT.title) return null;
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{background: PAPER, opacity: ramp(f, BEAT.title, BEAT.title + 6)}} />
      <Write at={BEAT.title + 4} x={960} y={330} center size={170} font={MARK} dur={22}>Docker kya hai?</Write>
      <Draw at={BEAT.title + 28} dur={14} shapes={[(o) => gen.curve([[520, 600], [800, 580], [1100, 610], [1400, 585]], o)]} color={BLUE} width={10} />
      <Write at={BEAT.title + 40} x={960} y={650} center size={56} color={BLUE}>5 minute mein samjho</Write>
    </AbsoluteFill>
  );
};

const DEPS = [['Node 22', 430, 260], ['express', 1300, 250], ['libssl', 380, 640], ['.env', 1380, 640], ['npm packages', 860, 760]] as const;
const ContainerScene: React.FC = () => (
  <>
    <Draw at={BEAT.app} dur={14} shapes={[rect(820, 410, 280, 170)]} color={BLUE} width={6} fill="#93c5fd" />
    <Write at={BEAT.app + 8} x={960} y={455} center size={64} color={INK}>app.js</Write>
    {DEPS.map(([t, x, y], i) => (
      <React.Fragment key={t}>
        <Draw at={BEAT.deps + i * 15} dur={10} shapes={[ell(x + 60, y + 30, 260, 100)]} color={ORANGE} seed={20 + i} />
        <Write at={BEAT.deps + i * 15 + 6} x={x + 60} y={y} center size={44}>{t}</Write>
      </React.Fragment>
    ))}
    <Draw at={BEAT.pack} dur={26} shapes={[rect(230, 190, 1460, 690)]} color={INK} width={8} />
    <Draw at={BEAT.container - 6} dur={10} shapes={arrow(1500, 120, 1600, 200)} color={RED} width={6} />
    <Write at={BEAT.container} x={1060} y={40} size={84} font={MARK} color={RED}>Container!</Write>
  </>
);

const tiffin = (x: number, y: number): Shape[] => [rect(x, y, 150, 50), rect(x, y + 55, 150, 50), rect(x, y + 110, 150, 50), (o) => gen.arc(x + 75, y, 90, 70, Math.PI, Math.PI * 2, false, o)];
const TiffinScene: React.FC = () => {
  const f = useCurrentFrame();
  const t = interpolate(f, [BEAT.travel, BEAT.same + 10], [0, 2], clamp);
  const pos = Math.floor(t) + (1 - Math.cos((t % 1) * Math.PI)) / 2;
  const hop = Math.abs(Math.sin(t * Math.PI)) * 70;
  return (
    <>
      <Write at={BEAT.s3 + 6} x={960} y={90} center size={92} font={MARK}>Container = Tiffin box</Write>
      {['Laptop', 'Server', 'Cloud'].map((p, i) => (
        <React.Fragment key={p}>
          <Draw at={BEAT.travel + i * 14} dur={10} shapes={[line(250 + i * 600, 760, 550 + i * 600, 760)]} width={7} seed={40 + i} />
          <Write at={BEAT.travel + i * 14 + 4} x={400 + i * 600} y={790} center size={56} color={BLUE}>{p}</Write>
        </React.Fragment>
      ))}
      <div style={{position: 'absolute', inset: 0, transform: `translate(${pos * 600}px, ${-hop}px)`}}>
        <Draw at={BEAT.tiffin} dur={20} shapes={tiffin(325, 560)} color={INK} width={5} fill="#fde68a" seed={7} />
      </div>
      <Draw at={BEAT.same + 12} dur={10} shapes={[tick(1530, 360)]} color={GREEN} width={10} />
      <Write at={BEAT.same + 16} x={960} y={230} center size={60} color={GREEN}>Taste har jagah same</Write>
    </>
  );
};

const FlowScene: React.FC = () => (
  <>
    <Write at={BEAT.s4 + 4} x={960} y={110} center size={92} font={MARK}>Flow simple hai</Write>
    <Draw at={BEAT.dockerfile} dur={16} shapes={[rect(180, 420, 360, 220)]} color={ORANGE} width={6} />
    <Write at={BEAT.dockerfile + 10} x={360} y={490} center size={60}>Dockerfile</Write>
    <Draw at={BEAT.image - 18} dur={14} shapes={arrow(570, 530, 760, 530)} width={6} />
    <Draw at={BEAT.image} dur={16} shapes={[ell(960, 530, 340, 240)]} color={BLUE} width={6} />
    <Write at={BEAT.image + 10} x={960} y={490} center size={60}>Image</Write>
    <Draw at={BEAT.box - 18} dur={14} shapes={arrow(1160, 530, 1350, 530)} width={6} />
    <Draw at={BEAT.box} dur={16} shapes={[rect(1380, 420, 380, 220)]} color={GREEN} width={6} fill="#bbf7d0" />
    <Write at={BEAT.box + 10} x={1570} y={490} center size={60}>Container</Write>
    <Write at={BEAT.run} x={1255} y={420} center size={40} color={RED}>run!</Write>
  </>
);

const CODE = [
  ['FROM node:22-alpine', BEAT.base, 'base image'], ['WORKDIR /app', BEAT.base + 18, ''], ['COPY package*.json ./', BEAT.copy, 'files copy'],
  ['RUN npm install', BEAT.npm, 'install'], ['COPY . .', BEAT.npm + 22, ''], ['CMD ["node", "server.js"]', BEAT.start, 'start!'],
] as const;
const CodeScene: React.FC = () => {
  const note = useSpring(BEAT.s5 + 2, 14, 100);
  return (
    <>
      <div style={{position: 'absolute', left: 260, top: 130, width: 1000, height: 780, background: '#fef9c3', transform: `rotate(-1.5deg) translateY(${(1 - note) * 900}px)`,
        boxShadow: '0 18px 40px rgba(0,0,0,0.18)'}} />
      <Write at={BEAT.s5 + 14} x={320} y={160} size={56} font={MARK} color={BLUE}>Dockerfile</Write>
      {CODE.map(([t, at, n], i) => (
        <React.Fragment key={t}>
          <Write at={at} x={320} y={290 + i * 95} size={50} dur={14}>{t}</Write>
          {n ? <>
            <Draw at={at + 10} dur={8} shapes={arrow(1440, 320 + i * 95, 1250, 320 + i * 95)} color={RED} width={5} seed={60 + i} />
            <Write at={at + 14} x={1460} y={285 + i * 95} size={52} color={RED}>{n}</Write>
          </> : null}
        </React.Fragment>
      ))}
    </>
  );
};

export const CUES_SKETCH: Cue[] = [
  [2, 'scratch'], [20, 'scratch', 0.6], [60, 'scratch'], [75, 'scratch', 0.6], [BEAT.title, 'whoosh', 0.5], [BEAT.title + 4, 'scratch'], [BEAT.title + 28, 'scratch'],
  [BEAT.app, 'scratch'], ...DEPS.map((_, i): Cue => [BEAT.deps + i * 15, 'scratch', 0.5]), [BEAT.pack, 'scratch'], [BEAT.container, 'pop'],
  [BEAT.s3, 'whoosh', 0.5], [BEAT.tiffin, 'scratch'], [BEAT.travel, 'whoosh', 0.5], [BEAT.same + 12, 'ding', 0.7],
  [BEAT.s4, 'whoosh', 0.5], [BEAT.dockerfile, 'scratch'], [BEAT.image, 'scratch'], [BEAT.box, 'scratch'], [BEAT.box + 8, 'ding', 0.5],
  [BEAT.s5, 'whoosh', 0.5], ...CODE.map(([, at]): Cue => [at, 'scratch', 0.5]),
];

export const StyleSketch: React.FC = () => (
  <AbsoluteFill>
    <Paper />
    <ByTime bodies={[HookScene, ContainerScene, TiffinScene, FlowScene, CodeScene]} Wrap={Board} />
    <WordCaptions font={HAND} highlight={RED} color={INK} stroke="none" size={58} bottom={30} box="rgba(255,255,255,0.85)" />
    <SoundTrack cues={CUES_SKETCH} music={0.12} />
  </AbsoluteFill>
);
