// Sample A — "3D cinematic": real 3D objects (Three.js via @remotion/three), lights, shadows, moving camera.
import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {ThreeCanvas} from '@remotion/three';
import {useThree} from '@react-three/fiber';
import {loadFont as loadOutfit} from '@remotion/google-fonts/Outfit';
import {loadFont as loadMono} from '@remotion/google-fonts/JetBrainsMono';
import {BEAT, Cue, SoundTrack, WordCaptions, clamp, ramp, useSpring} from './common';

const HEAD = loadOutfit('normal', {weights: ['600', '800', '900'], subsets: ['latin']}).fontFamily;
const MONO = loadMono('normal', {weights: ['500', '700'], subsets: ['latin']}).fontFamily;
const CY = '#22d3ee', VI = '#a78bfa', YE = '#facc15', GR = '#4ade80', RE = '#f87171', OR = '#fb923c';

type V3 = [number, number, number];
const mix = (a: V3, b: V3, p: number): V3 => [a[0] + (b[0] - a[0]) * p, a[1] + (b[1] - a[1]) * p, a[2] + (b[2] - a[2]) * p];
const smooth = (p: number) => p * p * (3 - 2 * p);

/** Camera path: key positions per beat, eased between. */
const SHOTS: {at: number; pos: V3; look: V3}[] = [
  {at: 0, pos: [0, 2.2, 9], look: [0, 0.6, 0]},
  {at: 170, pos: [0, 1.6, 7.5], look: [0, 0.6, 0]},
  {at: 277, pos: [-1.5, 3, 7], look: [0, 0.4, 0]},
  {at: 560, pos: [2, 2.5, 6.5], look: [0, 0.4, 0]},
  {at: 580, pos: [0, 4.5, 10], look: [0, 0, 0]},
  {at: 800, pos: [0, 4, 10.5], look: [0, 0, 0]},
  {at: 807, pos: [0, 2.2, 11], look: [0, 0.5, 0]},
  {at: 1060, pos: [0, 2.6, 10], look: [0, 0.5, 0]},
  {at: 1068, pos: [1.4, 2.8, 8], look: [0.9, 1.2, 0]},
  {at: 1360, pos: [1.6, 3.4, 9], look: [0.9, 1.6, 0]},
];
const Camera: React.FC = () => {
  const f = useCurrentFrame();
  const {camera} = useThree();
  let i = SHOTS.findIndex((s, k) => f >= s.at && f < (SHOTS[k + 1]?.at ?? 1e9));
  if (i < 0) i = SHOTS.length - 1;
  const a = SHOTS[i], b = SHOTS[i + 1] ?? a;
  const p = b === a ? 0 : smooth(interpolate(f, [a.at, b.at], [0, 1], clamp));
  camera.position.set(...mix(a.pos, b.pos, p));
  camera.lookAt(...mix(a.look, b.look, p));
  return null;
};

const Mat: React.FC<{c: string; e?: number; m?: number; r?: number; o?: number}> = ({c, e = 0, m = 0.3, r = 0.45, o = 1}) => (
  <meshStandardMaterial color={c} emissive={c} emissiveIntensity={e} metalness={m} roughness={r} transparent={o < 1} opacity={o} />
);

/** Corrugated shipping container. */
const ShipContainer: React.FC<{color: string; s?: number; pos?: V3; rot?: number; open?: number}> = ({color, s = 1, pos = [0, 0, 0], rot = 0, open = 1}) => (
  <group position={pos} scale={s} rotation={[0, rot, 0]}>
    <mesh castShadow receiveShadow><boxGeometry args={[3, 1.3, 1.3]} /><Mat c={color} m={0.5} r={0.35} o={open} /></mesh>
    {Array.from({length: 13}, (_, i) => (
      <mesh key={i} position={[-1.38 + i * 0.23, 0, 0]} castShadow><boxGeometry args={[0.08, 1.24, 1.36]} /><Mat c={color} m={0.6} r={0.3} o={open} /></mesh>
    ))}
    <mesh position={[0, 0.68, 0]}><boxGeometry args={[3.06, 0.06, 1.36]} /><Mat c="#0f172a" o={open} /></mesh>
  </group>
);

const Laptop: React.FC<{pos: V3; screen: string; s: number; rot?: number}> = ({pos, screen, s, rot = 0}) => (
  <group position={pos} scale={s} rotation={[0, rot, 0]}>
    <mesh castShadow position={[0, 0.05, 0.4]}><boxGeometry args={[2, 0.1, 1.3]} /><Mat c="#cbd5e1" m={0.8} r={0.25} /></mesh>
    <group position={[0, 0.1, -0.25]} rotation={[-0.25, 0, 0]}>
      <mesh castShadow position={[0, 0.65, 0]}><boxGeometry args={[2, 1.3, 0.08]} /><Mat c="#334155" m={0.7} r={0.3} /></mesh>
      <mesh position={[0, 0.65, 0.045]}><planeGeometry args={[1.8, 1.1]} /><meshStandardMaterial color={screen} emissive={screen} emissiveIntensity={1.4} /></mesh>
    </group>
  </group>
);

const Server: React.FC<{pos: V3; s: number; blink: boolean}> = ({pos, s, blink}) => (
  <group position={pos} scale={s}>
    {[0, 1, 2].map((i) => (
      <group key={i} position={[0, 0.35 + i * 0.62, 0]}>
        <mesh castShadow><boxGeometry args={[1.6, 0.55, 1.2]} /><Mat c="#475569" m={0.6} r={0.35} /></mesh>
        <mesh position={[0.55, 0, 0.61]}><circleGeometry args={[0.07, 20]} /><meshStandardMaterial color={RE} emissive={RE} emissiveIntensity={blink ? 3 : 0.2} /></mesh>
      </group>
    ))}
  </group>
);

const Floor: React.FC = () => (
  <>
    <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow position={[0, -0.66, 0]}><planeGeometry args={[80, 80]} /><meshStandardMaterial color="#0b1224" roughness={0.9} /></mesh>
    <gridHelper args={[80, 80, '#1e3a5f', '#13223f']} position={[0, -0.65, 0]} />
  </>
);

const DEP_COLORS = [YE, VI, OR, GR, '#f472b6', '#60a5fa'];
const World: React.FC = () => {
  const f = useCurrentFrame();
  const sIn = (at: number) => useSpring(at, 12, 120);
  // scene 1
  const lap = sIn(4), srv = sIn(67);
  const s1 = f < BEAT.s2;
  // scene 2
  const app = sIn(BEAT.app), pack = sIn(BEAT.pack), shut = ramp(f, BEAT.pack, BEAT.container);
  const s2 = f >= BEAT.s2 && f < BEAT.s3;
  // scene 3
  const s3 = f >= BEAT.s3 && f < BEAT.s4;
  const tr = interpolate(f, [BEAT.travel, BEAT.same + 10], [0, 2], clamp);
  const trE = Math.floor(tr) + smooth(tr % 1);
  const tif = sIn(BEAT.tiffin);
  // scene 4
  const s4 = f >= BEAT.s4 && f < BEAT.s5;
  const d1 = sIn(BEAT.dockerfile), d2 = sIn(BEAT.image), d3 = sIn(BEAT.box);
  // scene 5
  const s5 = f >= BEAT.s5;
  const layers = [BEAT.base, BEAT.copy, BEAT.npm, BEAT.start];
  const layerP = layers.map((at) => sIn(at));
  const depP = DEP_COLORS.map((_, i) => sIn(BEAT.deps + i * 12));
  return (
    <>
      <color attach="background" args={['#070b18']} />
      <fog attach="fog" args={['#070b18', 9, 26]} />
      <ambientLight intensity={0.35} />
      <directionalLight position={[5, 8, 5]} intensity={2.2} castShadow shadow-mapSize={[2048, 2048]} />
      <pointLight position={[-4, 3, 2]} intensity={25} color={CY} />
      <pointLight position={[4, 3, -2]} intensity={25} color={VI} />
      <Camera />
      <Floor />

      {s1 ? (
        <>
          <Laptop pos={[-2.2, -0.65, 0]} screen={f < BEAT.title ? '#16a34a' : '#0ea5e9'} s={lap} rot={0.35} />
          <Server pos={[2.4, -0.65, 0]} s={srv} blink={f > 67 && Math.floor(f / 6) % 2 === 0} />
        </>
      ) : null}

      {s2 ? (
        <group>
          <mesh castShadow position={[0, 0.1 + Math.sin(f / 12) * 0.05, 0]} scale={app * (1 - 0.45 * pack)} rotation={[0.3, f / 40, 0]}>
            <boxGeometry args={[1, 1, 1]} /><Mat c="#2563eb" e={0.3} m={0.4} r={0.3} />
          </mesh>
          {DEP_COLORS.map((c, i) => {
            const p = depP[i];
            const ang = (i / 6) * Math.PI * 2 + f / 30;
            const r = 2.4 * (1 - pack) + 0.55 * pack;
            return (
              <mesh key={i} castShadow position={[Math.cos(ang) * r, 0.1 + Math.sin(ang * 2) * 0.4 * (1 - pack), Math.sin(ang) * r * 0.6]} scale={p * 0.42 * (1 - 0.5 * pack)}>
                {i % 2 ? <sphereGeometry args={[0.5, 32, 32]} /> : <boxGeometry args={[0.8, 0.8, 0.8]} />}<Mat c={c} e={0.25} />
              </mesh>
            );
          })}
          {pack > 0.01 ? <ShipContainer color="#0891b2" s={0.4 + 0.75 * pack} pos={[0, 0.1, 0]} open={0.15 + 0.85 * shut} /> : null}
        </group>
      ) : null}

      {s3 ? (
        <>
          {[-4, 0, 4].map((x, i) => (
            <mesh key={i} receiveShadow position={[x, -0.45, 0]} scale={ramp(f, BEAT.travel + i * 12, BEAT.travel + i * 12 + 10)}>
              <cylinderGeometry args={[1.5, 1.6, 0.4, 48]} /><Mat c={['#1d4ed8', '#7c3aed', '#0e7490'][i]} m={0.5} r={0.4} />
            </mesh>
          ))}
          <ShipContainer color={YE} s={0.75 * tif} pos={[-4 + trE * 4, 0.55 + Math.abs(Math.sin(tr * Math.PI)) * 1.1, 0]} rot={tr * 0.3} />
        </>
      ) : null}

      {s4 ? (
        <>
          <group position={[-3.4, 0.4 + (1 - d1) * -2, 0]} scale={d1} rotation={[0, 0.3, 0]}>
            <mesh castShadow><boxGeometry args={[1.5, 2, 0.05]} /><Mat c="#fef3c7" r={0.8} /></mesh>
            {[0, 1, 2, 3, 4].map((i) => <mesh key={i} position={[-0.1, 0.7 - i * 0.3, 0.03]}><boxGeometry args={[1 - (i % 2) * 0.3, 0.07, 0.01]} /><Mat c="#92400e" /></mesh>)}
          </group>
          <mesh castShadow position={[0, 0.4 + (1 - d2) * -2, 0]} scale={d2} rotation={[Math.PI / 2.4, 0, f / 15]}>
            <cylinderGeometry args={[1, 1, 0.12, 64]} /><Mat c={VI} m={0.9} r={0.15} e={0.15} />
          </mesh>
          <ShipContainer color="#0891b2" s={0.8 * d3} pos={[3.4, 0.1 + (1 - d3) * -2, 0]} rot={-0.3} />
          <Beam from={[-2.5, 0.4, 0]} to={[-1.1, 0.4, 0]} on={ramp(f, BEAT.image - 20, BEAT.image)} color={YE} />
          <Beam from={[1.1, 0.4, 0]} to={[2.3, 0.4, 0]} on={ramp(f, BEAT.box - 20, BEAT.box)} color={CY} />
        </>
      ) : null}

      {s5 ? (
        <group position={[2.6, -0.6, 0]} rotation={[0, f / 90, 0]}>
          {layers.map((_, i) => {
            const p = layerP[i];
            if (p < 0.02) return null;
            return (
              <mesh key={i} castShadow position={[0, 0.25 + i * 0.52 + (1 - p) * 3, 0]} scale={[1, p, 1]}>
                <boxGeometry args={[2.2, 0.44, 2.2]} /><Mat c={[VI, OR, YE, GR][i]} e={0.2} m={0.4} r={0.35} />
              </mesh>
            );
          })}
        </group>
      ) : null}
    </>
  );
};

const Beam: React.FC<{from: V3; to: V3; on: number; color: string}> = ({from, to, on, color}) => {
  const len = (to[0] - from[0]) * on;
  return (
    <mesh position={[from[0] + len / 2, from[1], from[2]]}>
      <boxGeometry args={[Math.max(0.001, len), 0.08, 0.08]} />
      <meshStandardMaterial color={color} emissive={color} emissiveIntensity={2.5} />
    </mesh>
  );
};

const Label: React.FC<{at: number; x: number | string; y: number | string; size?: number; color?: string; children: React.ReactNode; until?: number; mono?: boolean}> = ({
  at, x, y, size = 56, color = '#fff', children, until = 1e9, mono,
}) => {
  const f = useCurrentFrame();
  const p = useSpring(at, 13, 140);
  if (f < at || f >= until) return null;
  return (
    <div style={{position: 'absolute', left: x, top: y, transform: `translate(-50%,-50%) scale(${0.5 + 0.5 * p})`, opacity: p * ramp(until - f, 0, 8),
      fontFamily: mono ? MONO : HEAD, fontWeight: 900, fontSize: size, color, whiteSpace: 'nowrap', textShadow: '0 6px 30px rgba(0,0,0,0.8)'}}>{children}</div>
  );
};

const CODE = [['FROM node:22-alpine', BEAT.base, VI], ['COPY package*.json ./', BEAT.copy, OR], ['RUN npm install', BEAT.npm, YE], ['CMD ["node","server.js"]', BEAT.start, GR]] as const;
const Overlay: React.FC = () => {
  const f = useCurrentFrame();
  const titleP = useSpring(BEAT.title, 11, 120);
  return (
    <AbsoluteFill>
      <Label at={10} x="22%" y="18%" color={GR} size={54} until={BEAT.title}>✓ Mera laptop</Label>
      <Label at={72} x="76%" y="18%" color={RE} size={54} until={BEAT.title}>✗ Server</Label>
      {f >= BEAT.title && f < BEAT.s2 ? (
        <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', backdropFilter: `blur(${titleP * 10}px)`, background: `rgba(7,11,24,${titleP * 0.45})`}}>
          <div style={{fontFamily: HEAD, fontWeight: 900, fontSize: 200, color: '#fff', transform: `scale(${0.7 + 0.3 * titleP}) translateZ(0)`, opacity: titleP, letterSpacing: -4}}>
            Docker <span style={{color: CY}}>kya hai?</span>
          </div>
        </AbsoluteFill>
      ) : null}
      <Label at={BEAT.app + 6} x="50%" y="14%" size={60} until={BEAT.pack}>app.js + dependencies</Label>
      <Label at={BEAT.container} x="50%" y="16%" size={120} color={CY} until={BEAT.s3}>CONTAINER</Label>
      <Label at={BEAT.tiffin} x="50%" y="12%" size={84} until={BEAT.s4}>Container = <span style={{color: YE}}>Tiffin box</span></Label>
      {['Laptop', 'Server', 'Cloud'].map((t, i) => <Label key={t} at={BEAT.travel + i * 12} x={`${24 + i * 26}%`} y="80%" size={50} color="#94a3b8" until={BEAT.s4}>{t}</Label>)}
      <Label at={BEAT.dockerfile + 4} x="25%" y="24%" size={64} color={YE} until={BEAT.s5}>Dockerfile</Label>
      <Label at={BEAT.image + 4} x="50%" y="24%" size={64} color={VI} until={BEAT.s5}>Image</Label>
      <Label at={BEAT.box + 4} x="75%" y="24%" size={64} color={CY} until={BEAT.s5}>Container</Label>
      {f >= BEAT.s5 ? (
        <div style={{position: 'absolute', left: 110, top: 230, width: 820, padding: 36, borderRadius: 24, background: 'rgba(11,18,36,0.82)', border: '2px solid #1e293b',
          backdropFilter: 'blur(8px)', opacity: ramp(f, BEAT.s5, BEAT.s5 + 12)}}>
          <div style={{fontFamily: MONO, fontSize: 28, color: '#94a3b8', marginBottom: 20}}>Dockerfile · har line = ek layer</div>
          {CODE.map(([t, at, c]) => (
            <div key={t} style={{fontFamily: MONO, fontWeight: 700, fontSize: 38, color: f >= at ? c : 'transparent', height: 64,
              clipPath: `inset(0 ${100 - ramp(f, at, at + 14) * 100}% 0 0)`}}>{t}</div>
          ))}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

export const CUES_3D: Cue[] = [
  [4, 'whoosh', 0.6], [67, 'pop'], [BEAT.title, 'whoosh'], [BEAT.title + 6, 'ding', 0.5],
  [BEAT.s2, 'whoosh', 0.6], [BEAT.app, 'pop'], ...DEP_COLORS.map((_, i): Cue => [BEAT.deps + i * 12, 'click']), [BEAT.pack, 'whoosh'], [BEAT.container, 'ding'],
  [BEAT.s3, 'whoosh', 0.6], [BEAT.tiffin, 'pop'], [BEAT.travel, 'whoosh', 0.6], [BEAT.travel + 30, 'whoosh', 0.5], [BEAT.same + 10, 'ding'],
  [BEAT.s4, 'whoosh', 0.6], [BEAT.dockerfile, 'pop'], [BEAT.image, 'pop'], [BEAT.box, 'pop'],
  [BEAT.s5, 'whoosh', 0.6], ...CODE.map(([, at]): Cue => [at, 'type', 0.8]),
];

export const Style3D: React.FC = () => {
  const {width, height} = useVideoConfig();
  return (
    <AbsoluteFill style={{background: '#070b18'}}>
      <ThreeCanvas width={width} height={height} shadows camera={{fov: 40, position: [0, 2, 9]}}>
        <World />
      </ThreeCanvas>
      <Overlay />
      <WordCaptions font={HEAD} highlight={YE} size={60} bottom={56} />
      <SoundTrack cues={CUES_3D} />
    </AbsoluteFill>
  );
};
