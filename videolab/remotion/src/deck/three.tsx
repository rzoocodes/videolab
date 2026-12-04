// 3D style: a Three.js stage behind the same scene layouts. The layouts draw text/arrows with a "glass" neon
// theme (cards invisible); real 3D objects sit exactly where the cards would be (fixed camera, unproject()).
import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {ThreeCanvas} from '@remotion/three';
import type {DeckScene} from './types';
import {Theme, neon, ramp, useSpring} from './themes';
import {analogyX} from './layouts';

const D = 12, FOV = 40;
const H = 2 * Math.tan((FOV / 2) * (Math.PI / 180)) * D;
/** stage pixel (1920x1080) -> world point on the z=0 plane */
const un = (x: number, y: number): [number, number, number] => [((x - 960) / 1080) * H, (-(y - 540) / 1080) * H, 0];
const PX = H / 1080;

type V3 = [number, number, number];
const Mat: React.FC<{c: string; e?: number; m?: number; r?: number; o?: number}> = ({c, e = 0.08, m = 0.35, r = 0.4, o = 1}) => (
  <meshStandardMaterial color={c} emissive={c} emissiveIntensity={e} metalness={m} roughness={r} transparent={o < 1} opacity={o} />
);

const ShipContainer: React.FC<{color: string; pos: V3; s: number; rot?: number; o?: number}> = ({color, pos, s, rot = 0, o = 1}) => (
  <group position={pos} scale={s} rotation={[0.18, rot, 0]}>
    <mesh><boxGeometry args={[3, 1.3, 1.3]} /><Mat c={color} m={0.5} r={0.35} o={o} /></mesh>
    {Array.from({length: 13}, (_, i) => (
      <mesh key={i} position={[-1.38 + i * 0.23, 0, 0]}><boxGeometry args={[0.08, 1.24, 1.36]} /><Mat c={color} m={0.6} r={0.3} o={o} /></mesh>
    ))}
  </group>
);

const Laptop: React.FC<{pos: V3; s: number; screen: string}> = ({pos, s, screen}) => (
  <group position={pos} scale={s} rotation={[0.35, -0.25, 0]}>
    <mesh position={[0, -0.55, 0.45]}><boxGeometry args={[2.2, 0.1, 1.3]} /><Mat c="#cbd5e1" m={0.8} r={0.25} /></mesh>
    <mesh position={[0, 0.15, -0.2]}><boxGeometry args={[2.2, 1.4, 0.08]} /><Mat c="#334155" m={0.7} r={0.3} /></mesh>
    <mesh position={[0, 0.15, -0.15]}><planeGeometry args={[2, 1.2]} /><meshStandardMaterial color={screen} emissive={screen} emissiveIntensity={0.9} /></mesh>
  </group>
);

const Server: React.FC<{pos: V3; s: number; blink: boolean}> = ({pos, s, blink}) => (
  <group position={pos} scale={s} rotation={[0.3, 0.3, 0]}>
    {[0, 1, 2].map((i) => (
      <group key={i} position={[0, -0.62 + i * 0.62, 0]}>
        <mesh><boxGeometry args={[1.7, 0.55, 1.2]} /><Mat c="#475569" m={0.6} r={0.35} /></mesh>
        <mesh position={[0.6, 0, 0.61]}><circleGeometry args={[0.08, 20]} /><meshStandardMaterial color="#f87171" emissive="#f87171" emissiveIntensity={blink ? 3 : 0.2} /></mesh>
      </group>
    ))}
  </group>
);

/** One shape per flow step, cycling: document, disc, container, cube, sphere. */
const StepObject: React.FC<{i: number; pos: V3; s: number; color: string; f: number}> = ({i, pos, s, color, f}) => {
  const k = i % 5;
  if (k === 2) return <ShipContainer color={color} pos={pos} s={s * 0.75} rot={0.4 + f / 200} />;
  return (
    <mesh position={pos} scale={s} rotation={k === 1 ? [Math.PI / 2.4, 0, f / 15] : [0.3, f / 60, 0]}>
      {k === 0 ? <boxGeometry args={[1.6, 2.1, 0.08]} /> : k === 1 ? <cylinderGeometry args={[1.05, 1.05, 0.14, 64]} /> : k === 3 ? <boxGeometry args={[1.6, 1.6, 1.6]} /> : <sphereGeometry args={[1, 48, 48]} />}
      <Mat c={color} m={k === 1 ? 0.9 : 0.4} r={k === 1 ? 0.15 : 0.4} />
    </mesh>
  );
};

const Floater: React.FC<{f: number; seed: number; pos: V3; color: string}> = ({f, seed, pos, color}) => (
  <mesh position={[pos[0], pos[1] + Math.sin(f / 40 + seed) * 0.3, pos[2]]} rotation={[f / 90 + seed, f / 70 + seed, 0]}>
    {seed % 2 ? <boxGeometry args={[1, 1, 1]} /> : <octahedronGeometry args={[0.8]} />}
    <Mat c={color} e={0.15} o={0.85} />
  </mesh>
);

const Objects: React.FC<{s: DeckScene; T: Theme}> = ({s, T}) => {
  const f = useCurrentFrame();
  const C = T.colors;
  const sp = (a: number) => useSpring(a, 12, 120);
  const a = (i: number, fb: number) => s.at[i] ?? fb;
  // springs are always created in the same order (hooks rule)
  const p0 = sp(a(0, 6)), p1 = sp(a(1, 40));
  const n = Math.max(1, (s.nodes ?? []).length);
  const nodeP = [0, 1, 2, 3, 4].map((i) => sp(a(i, 10 + i * 30)));
  const items = (s.items ?? []).slice(0, 8);
  const boxAt = a(1 + items.length, s.duration * 0.7);
  const boxP = sp(boxAt);
  const lines = (s.code?.lines ?? []).slice(0, 10);
  const lineP = Array.from({length: 10}, (_, i) => sp(a(i, 12 + i * 20)));
  switch (s.kind) {
    case 'versus':
      return (
        <>
          <Laptop pos={un(560, 470)} s={1.25 * p0} screen="#16a34a" />
          <Server pos={un(1360, 470)} s={1.15 * p1} blink={f > a(1, 40) && Math.floor(f / 6) % 2 === 0} />
        </>
      );
    case 'pack':
      return (
        <>
          <mesh position={un(960, 520)} scale={1.3 * p0 * (1 - 0.3 * boxP)} rotation={[0.4, f / 40, 0.2]}><boxGeometry args={[1, 1, 1]} /><Mat c={C.b} e={0.2} /></mesh>
          {boxP > 0.01 ? <ShipContainer color="#0891b2" pos={un(960, 540)} s={1.9 * boxP} o={0.25 + 0.5 * boxP} /> : null}
        </>
      );
    case 'analogy': {
      const places = (s.places ?? []).slice(0, 3);
      const {x, hop, xs} = analogyX(s, f);
      return (
        <>
          {places.map((_, i) => (
            <mesh key={i} position={un(xs[i], 770)} scale={ramp(f, a(1 + i, 40) - 10, a(1 + i, 40))}><cylinderGeometry args={[1.4, 1.5, 0.35, 48]} /><Mat c={[C.a, C.b, '#0e7490'][i]} m={0.5} /></mesh>
          ))}
          <ShipContainer color={C.c} pos={un(places.length ? x : 960, (places.length ? 600 : 540) - hop)} s={(places.length ? 0.85 : 1.5) * p0} rot={0.3 + f / 160} />
        </>
      );
    }
    case 'flow': {
      const w = Math.min(380, 1560 / n - 70);
      const cols = [C.c, C.b, C.a, C.good, C.bad];
      return (
        <>
          {(s.nodes ?? []).slice(0, 5).map((_, i) => (
            <StepObject key={i} i={i} pos={[un(180 + w / 2 + (i * (1560 - w)) / Math.max(1, n - 1), 560)[0], un(0, 470)[1], -0.6]} s={1.25 * (w / 380) * nodeP[i]} color={cols[i % 5]} f={f} />
          ))}
        </>
      );
    }
    case 'compare':
      return (
        <>
          <mesh position={[un(560, 290)[0], un(0, 290)[1], -0.4]} scale={p0} rotation={[0.25, 0.12, 0]}><boxGeometry args={[5.1, 1.05, 0.3]} /><Mat c={C.b} e={0.25} o={0.85} /></mesh>
          <mesh position={[un(1360, 290)[0], un(0, 290)[1], -0.4]} scale={p1} rotation={[0.25, -0.12, 0]}><boxGeometry args={[5.1, 1.05, 0.3]} /><Mat c={C.a} e={0.25} o={0.85} /></mesh>
        </>
      );
    case 'code':
      return s.code?.notes?.some(Boolean) ? null : (
        <group position={un(1610, 640)} rotation={[0.35, f / 90, 0]}>
          {lines.map((_, i) => lineP[i] > 0.02 ? (
            <mesh key={i} position={[0, i * 0.5 + (1 - lineP[i]) * 3, 0]} scale={[1, lineP[i], 1]}>
              <boxGeometry args={[2.4, 0.42, 2.4]} /><Mat c={[C.b, '#fb923c', C.c, C.good, C.a][i % 5]} e={0.2} />
            </mesh>
          ) : null)}
        </group>
      );
    default:
      return (
        <>
          <Floater f={f} seed={1} pos={[-12, 4, -9]} color={C.a} />
          <Floater f={f} seed={2} pos={[12.5, -3.5, -9]} color={C.b} />
          <Floater f={f} seed={3} pos={[10, 5.5, -15]} color={C.c} />
          <Floater f={f} seed={4} pos={[-10, -4, -13]} color={C.b} />
        </>
      );
  }
};

export const Stage3D: React.FC<{s: DeckScene; T: Theme}> = ({s, T}) => {
  const {width, height} = useVideoConfig();
  const f = useCurrentFrame();
  return (
    <ThreeCanvas width={width} height={height} camera={{fov: FOV, position: [0, 0, D]}}>
      <color attach="background" args={['#070b18']} />
      <fog attach="fog" args={['#070b18', 14, 34]} />
      <ambientLight intensity={0.45} />
      <directionalLight position={[5, 8, 8]} intensity={2.2} />
      <pointLight position={[-6, 3, 4]} intensity={40} color={T.colors.a} />
      <pointLight position={[6, 3, 2]} intensity={40} color={T.colors.b} />
      <group rotation={[0, Math.sin(f / 200) * 0.02, 0]}>
        <gridHelper args={[90, 90, '#1e3a5f', '#13223f']} position={[0, -5, 0]} />
        <Objects s={s} T={T} />
      </group>
    </ThreeCanvas>
  );
};

/** neon theme whose cards are invisible (the 3D objects are the cards); text, arrows, marks stay. */
export const glass = (colors?: {a?: string; b?: string; c?: string} | null, fam?: string | null): Theme => {
  const N = neon(colors, fam);
  const Box: Theme['Box'] = ({at, x, y, w, h, children}) => {
    const p = useSpring(at, 12, 140);
    return (
      <div style={{position: 'absolute', left: x - w / 2, top: y - h / 2, width: w, height: h, display: 'flex', flexDirection: 'column', alignItems: 'center',
        justifyContent: 'center', gap: 10, opacity: Math.min(1, p * 1.6), textShadow: '0 4px 18px rgba(0,0,0,0.95)'}}>{children}</div>
    );
  };
  return {...N, Box, Background: () => null};
};
export const PX_PER_WORLD = 1 / PX;
