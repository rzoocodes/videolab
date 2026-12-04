// Drawing primitives for the 2D styles. Every scene layout (layouts.tsx) is written once with these, and looks
// "neon" (glow cards, springs) or "sketch" (Rough.js lines drawn stroke by stroke, handwriting) by theme.
import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import rough from 'roughjs';
import type {Options} from 'roughjs/bin/core';
import {getLength} from '@remotion/paths';
import {noise2D} from '@remotion/noise';
import {loadFont as loadOutfit} from '@remotion/google-fonts/Outfit';
import {loadFont as loadMono} from '@remotion/google-fonts/JetBrainsMono';
import {loadFont as loadKalam} from '@remotion/google-fonts/Kalam';
import {loadFont as loadMarker} from '@remotion/google-fonts/PermanentMarker';

const OUTFIT = loadOutfit('normal', {weights: ['600', '800', '900'], subsets: ['latin']}).fontFamily;
const MONO = loadMono('normal', {weights: ['500', '700'], subsets: ['latin']}).fontFamily;
const KALAM = loadKalam('normal', {weights: ['400', '700'], subsets: ['latin']}).fontFamily;
const MARKER = loadMarker('normal', {weights: ['400'], subsets: ['latin']}).fontFamily;

export const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
export const ramp = (f: number, a: number, b: number) => interpolate(f, [a, b], [0, 1], clamp);
export const useSpring = (at: number, damping = 13, stiffness = 140) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return spring({frame: frame - at, fps, config: {damping, stiffness}});
};

type Font = 'head' | 'body' | 'mono' | 'title';
export type Colors = {ink: string; muted: string; a: string; b: string; c: string; good: string; bad: string; panel: string; bg: string};
type At = {at: number};
export type Theme = {
  name: 'neon' | 'sketch';
  colors: Colors;
  font: Record<Font, string>;
  caption: {font: string; color: string; highlight: string; stroke: string; box?: string};
  Background: React.FC;
  Text: React.FC<At & {x: number; y: number; size?: number; color?: string; font?: Font; center?: boolean; children: string; maxW?: number}>;
  Box: React.FC<At & {x: number; y: number; w: number; h: number; color?: string; fill?: boolean; round?: boolean; children?: React.ReactNode}>;
  Pill: React.FC<At & {x: number; y: number; color?: string; size?: number; children: string}>;
  Arrow: React.FC<At & {x1: number; y1: number; x2: number; y2: number; color?: string}>;
  Mark: React.FC<At & {x: number; y: number; ok: boolean; size?: number}>;
  Underline: React.FC<At & {x1: number; x2: number; y: number; color?: string}>;
  /** scene enter/exit wrapper */
  Shot: React.FC<{len: number; children: React.ReactNode}>;
  sfx: {item: string; draw: string; type: string};
};

export const palette = (base: Colors, c?: {a?: string; b?: string; c?: string} | null): Colors => ({...base, ...(c?.a ? {a: c.a} : {}), ...(c?.b ? {b: c.b} : {}), ...(c?.c ? {c: c.c} : {})});

// ======================================================================= NEON
const NEON_COLORS: Colors = {ink: '#ffffff', muted: '#94a3b8', a: '#22d3ee', b: '#a78bfa', c: '#facc15', good: '#4ade80', bad: '#f87171', panel: '#0f1830', bg: '#070b18'};

export const neon = (colors?: {a?: string; b?: string; c?: string} | null, fam?: string | null): Theme => {
  const C = palette(NEON_COLORS, colors);
  const F = fam ?? OUTFIT;
  const font = {head: F, body: F, mono: MONO, title: F};
  const pop = (p: number) => ({opacity: Math.min(1, p * 1.6), transform: `scale(${0.4 + 0.6 * p})`});
  return {
    name: 'neon', colors: C, font,
    caption: {font: F, color: '#fff', highlight: C.c, stroke: 'rgba(0,0,0,0.9)'},
    sfx: {item: 'pop', draw: 'whoosh', type: 'type'},
    Background: () => {
      const f = useCurrentFrame();
      return (
        <AbsoluteFill style={{background: `radial-gradient(1200px 700px at 30% 20%, #12224a 0%, ${C.bg} 60%)`}}>
          <AbsoluteFill style={{backgroundImage: 'linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)',
            backgroundSize: '80px 80px', backgroundPosition: `0 ${(f * 0.6) % 80}px`}} />
          <svg width="100%" height="100%" viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice" style={{position: 'absolute'}}>
            {Array.from({length: 36}, (_, i) => (
              <circle key={i} cx={(noise2D('x', i, f / 400) * 0.5 + 0.5) * 1920} cy={(noise2D('y', i, f / 400) * 0.5 + 0.5) * 1080} r={2 + (i % 3)} fill={i % 2 ? C.a : C.b} opacity={0.22} />
            ))}
          </svg>
        </AbsoluteFill>
      );
    },
    Text: ({at, x, y, size = 64, color = C.ink, font: fo = 'head', center = true, children, maxW}) => {
      const p = useSpring(at, 12, 150);
      return (
        <div style={{position: 'absolute', left: x, top: y, transform: `translate(${center ? '-50%' : '0'}, -50%) scale(${0.6 + 0.4 * p})`, transformOrigin: center ? 'center' : 'left',
          opacity: Math.min(1, p * 1.6), fontFamily: font[fo], fontWeight: fo === 'mono' ? 700 : 900, fontSize: size, color, whiteSpace: maxW ? 'normal' : 'nowrap',
          maxWidth: maxW, textAlign: center ? 'center' : 'left', lineHeight: 1.1, letterSpacing: fo === 'title' ? -3 : 0,
          textShadow: color === C.ink ? '0 6px 30px rgba(0,0,0,0.6)' : `0 0 28px ${color}66`}}>{children}</div>
      );
    },
    Box: ({at, x, y, w, h, color = C.a, fill, round, children}) => {
      const p = useSpring(at, 12, 140);
      return (
        <div style={{position: 'absolute', left: x - w / 2, top: y - h / 2, width: w, height: h, borderRadius: round ? h / 2 : 30, border: `5px solid ${color}`,
          background: fill ? `${color}26` : C.panel, boxShadow: `0 0 50px ${color}55, inset 0 0 30px ${color}18`, display: 'flex', flexDirection: 'column',
          alignItems: 'center', justifyContent: 'center', gap: 10, ...pop(p)}}>{children}</div>
      );
    },
    Pill: ({at, x, y, color = C.c, size = 34, children}) => {
      const p = useSpring(at, 12, 160);
      return (
        <div style={{position: 'absolute', left: x, top: y, transform: `translate(-50%,-50%) scale(${0.3 + 0.7 * p})`, opacity: Math.min(1, p * 1.6), padding: `${size * 0.35}px ${size * 0.8}px`,
          borderRadius: 999, background: '#111a33', border: `3px solid ${color}`, color: '#fff', fontFamily: MONO, fontWeight: 700, fontSize: size, whiteSpace: 'nowrap'}}>{children}</div>
      );
    },
    Arrow: ({at, x1, y1, x2, y2, color = C.muted}) => {
      const f = useCurrentFrame();
      const p = ramp(f, at - 14, at + 4);
      const ex = x1 + (x2 - x1) * p, ey = y1 + (y2 - y1) * p;
      const a = Math.atan2(y2 - y1, x2 - x1);
      const run = p >= 1 ? ((f - at) / 26) % 1 : -1;
      if (p <= 0) return null;
      return (
        <svg width={1920} height={1080} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
          <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#1f2a44" strokeWidth={9} strokeLinecap="round" />
          <line x1={x1} y1={y1} x2={ex} y2={ey} stroke={color} strokeWidth={9} strokeLinecap="round" style={{filter: `drop-shadow(0 0 8px ${color})`}} />
          {p > 0.95 ? <path d={`M ${x2} ${y2} l ${-26 * Math.cos(a - 0.5)} ${-26 * Math.sin(a - 0.5)} M ${x2} ${y2} l ${-26 * Math.cos(a + 0.5)} ${-26 * Math.sin(a + 0.5)}`} stroke={color} strokeWidth={9} strokeLinecap="round" /> : null}
          {run >= 0 ? <circle cx={x1 + (x2 - x1) * run} cy={y1 + (y2 - y1) * run} r={10} fill="#fff" /> : null}
        </svg>
      );
    },
    Mark: ({at, x, y, ok, size = 120}) => {
      const p = useSpring(at, 9, 170);
      const s = size;
      return (
        <svg width={s} height={s} viewBox="0 0 100 100" style={{position: 'absolute', left: x - s / 2, top: y - s / 2, transform: `scale(${p})`}}>
          {ok ? <path d="M18 52 l22 22 l44 -48" stroke={C.good} strokeWidth={13} fill="none" strokeLinecap="round" strokeLinejoin="round" />
            : <path d="M22 22 l56 56 M78 22 l-56 56" stroke={C.bad} strokeWidth={13} strokeLinecap="round" />}
        </svg>
      );
    },
    Underline: ({at, x1, x2, y, color = C.a}) => {
      const f = useCurrentFrame();
      const p = ramp(f, at, at + 16);
      return <div style={{position: 'absolute', left: x1, top: y, width: (x2 - x1) * p, height: 12, borderRadius: 6, background: `linear-gradient(90deg, ${color}, ${C.b})`}} />;
    },
    Shot: ({len, children}) => {
      const f = useCurrentFrame();
      const i = ramp(f, 0, 10), o = ramp(f, len - 10, len);
      return <AbsoluteFill style={{opacity: i * (1 - o), transform: `scale(${1.08 - 0.08 * i + 0.06 * o + f * 0.00006})`, filter: `blur(${(1 - i) * 12 + o * 10}px)`}}>{children}</AbsoluteFill>;
    },
  };
};

// ======================================================================= SKETCH
const SKETCH_COLORS: Colors = {ink: '#1f2937', muted: '#6b7280', a: '#2563eb', b: '#ea580c', c: '#dc2626', good: '#16a34a', bad: '#dc2626', panel: '#fbf8f1', bg: '#fbf8f1'};
const gen = rough.generator();
type Shape = (o: Options) => ReturnType<typeof gen.rectangle>;

/** Rough.js shapes drawn stroke by stroke between `at` and `at + dur`. Seeded by `at` so lines never jitter. */
const Rough: React.FC<{at: number; dur?: number; shapes: Shape[]; color: string; width?: number; fill?: string}> = ({at, dur = 16, shapes, color, width = 5, fill}) => {
  const f = useCurrentFrame();
  const seed = (Math.round(at) * 31 + shapes.length * 7 + width) % 9973 + 1;
  const paths = shapes.flatMap((s, i) => gen.toPaths(s({seed: seed + i, stroke: color, strokeWidth: width, roughness: 1.5, bowing: 1.1, fill, fillStyle: 'hachure',
    hachureGap: 14, fillWeight: 2.5}))).map((p) => ({...p, len: getLength(p.d)}));
  const total = paths.reduce((a, p) => a + p.len, 0);
  const drawn = interpolate(f, [at, at + dur], [0, total], clamp);
  let acc = 0;
  return (
    <svg width={1920} height={1080} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
      {paths.map((p, i) => {
        const show = Math.max(0, Math.min(p.len, drawn - acc));
        acc += p.len;
        return show > 0 ? <path key={i} d={p.d} stroke={p.stroke} strokeWidth={p.strokeWidth} fill="none" strokeLinecap="round" strokeDasharray={`${show} ${p.len + 1}`} /> : null;
      })}
    </svg>
  );
};

export const sketch = (colors?: {a?: string; b?: string; c?: string} | null, fam?: string | null): Theme => {
  const C = palette(SKETCH_COLORS, colors);
  const font = {head: fam ?? KALAM, body: fam ?? KALAM, mono: KALAM, title: fam ?? MARKER};
  const Write: React.FC<{at: number; dur: number; children: React.ReactNode; style: React.CSSProperties}> = ({at, dur, children, style}) => {
    const f = useCurrentFrame();
    const p = ramp(f, at, at + dur);
    return <div style={{...style, clipPath: `inset(-30% ${100 - p * 100}% -30% -5%)`}}>{children}</div>;
  };
  return {
    name: 'sketch', colors: C, font,
    caption: {font: fam ?? KALAM, color: C.ink, highlight: C.c, stroke: 'none', box: 'rgba(255,255,255,0.88)'},
    sfx: {item: 'scratch', draw: 'scratch', type: 'scratch'},
    Background: () => (
      <AbsoluteFill style={{background: C.bg}}>
        <AbsoluteFill style={{backgroundImage: 'radial-gradient(#d6d0c2 1.4px, transparent 1.4px)', backgroundSize: '36px 36px', opacity: 0.8}} />
        <AbsoluteFill style={{boxShadow: 'inset 0 0 160px rgba(120,100,60,0.18)'}} />
      </AbsoluteFill>
    ),
    Text: ({at, x, y, size = 64, color = C.ink, font: fo = 'head', center = true, children, maxW}) => (
      <Write at={at} dur={Math.max(8, Math.min(30, children.length * 1.3))} style={{position: 'absolute', left: x, top: y, transform: `translate(${center ? '-50%' : '0'}, -50%)`,
        fontFamily: font[fo], fontWeight: 700, fontSize: fo === 'title' ? size * 0.92 : size, color, whiteSpace: maxW ? 'normal' : 'nowrap', maxWidth: maxW,
        textAlign: center ? 'center' : 'left', lineHeight: 1.15}}>{children}</Write>
    ),
    Box: ({at, x, y, w, h, color = C.a, fill, round, children}) => (
      <>
        <Rough at={at} dur={14} color={color} width={6} fill={fill ? `${color}55` : undefined}
          shapes={[round ? (o) => gen.ellipse(x, y, w, h, o) : (o) => gen.rectangle(x - w / 2, y - h / 2, w, h, o)]} />
        <Write at={at + 8} dur={12} style={{position: 'absolute', left: x - w / 2, top: y - h / 2, width: w, height: h, display: 'flex', flexDirection: 'column',
          alignItems: 'center', justifyContent: 'center', gap: 6}}>{children}</Write>
      </>
    ),
    Pill: ({at, x, y, color = C.b, size = 34, children}) => {
      const w = children.length * size * 0.55 + size * 1.6, h = size * 2;
      return (
        <>
          <Rough at={at} dur={10} color={color} width={4} shapes={[(o) => gen.ellipse(x, y, w, h, o)]} />
          <Write at={at + 5} dur={8} style={{position: 'absolute', left: x, top: y, transform: 'translate(-50%,-50%)', fontFamily: fam ?? KALAM, fontWeight: 700, fontSize: size, color: C.ink, whiteSpace: 'nowrap'}}>{children}</Write>
        </>
      );
    },
    Arrow: ({at, x1, y1, x2, y2, color = C.ink}) => {
      const a = Math.atan2(y2 - y1, x2 - x1);
      return <Rough at={at - 12} dur={12} color={color} width={6} shapes={[
        (o) => gen.line(x1, y1, x2, y2, o),
        (o) => gen.line(x2, y2, x2 - 30 * Math.cos(a - 0.45), y2 - 30 * Math.sin(a - 0.45), o),
        (o) => gen.line(x2, y2, x2 - 30 * Math.cos(a + 0.45), y2 - 30 * Math.sin(a + 0.45), o)]} />;
    },
    Mark: ({at, x, y, ok, size = 120}) => {
      const s = size / 2;
      return ok ? <Rough at={at} dur={10} color={C.good} width={10} shapes={[(o) => gen.linearPath([[x - s * 0.8, y], [x - s * 0.2, y + s * 0.6], [x + s, y - s * 0.7]], o)]} />
        : <Rough at={at} dur={10} color={C.bad} width={10} shapes={[(o) => gen.line(x - s * 0.7, y - s * 0.7, x + s * 0.7, y + s * 0.7, o), (o) => gen.line(x + s * 0.7, y - s * 0.7, x - s * 0.7, y + s * 0.7, o)]} />;
    },
    Underline: ({at, x1, x2, y, color = C.a}) => (
      <Rough at={at} dur={14} color={color} width={10} shapes={[(o) => gen.curve([[x1, y], [x1 + (x2 - x1) * 0.35, y - 14], [x1 + (x2 - x1) * 0.7, y + 10], [x2, y - 8]], o)]} />
    ),
    Shot: ({len, children}) => {
      const f = useCurrentFrame();
      const o = ramp(f, len - 12, len);
      return <AbsoluteFill style={{transform: `scale(${1 + f * 0.00012}) translateX(${-o * 1920}px)`}}>{children}</AbsoluteFill>;
    },
  };
};
