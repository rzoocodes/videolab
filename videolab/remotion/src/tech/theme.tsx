import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {loadFont as loadMono} from '@remotion/google-fonts/JetBrainsMono';
import {loadFont as loadGrotesk} from '@remotion/google-fonts/SpaceGrotesk';
import {loadFont as loadInter} from '@remotion/google-fonts/Inter';

export const MONO = `${loadMono('normal', {weights: ['400', '700'], subsets: ['latin']}).fontFamily}, monospace`;
export const HEAD = `${loadGrotesk('normal', {weights: ['500', '700'], subsets: ['latin']}).fontFamily}, sans-serif`;
export const BODY = `${loadInter('normal', {weights: ['500', '700', '800'], subsets: ['latin']}).fontFamily}, sans-serif`;

export const useU = () => {
  const {width, height} = useVideoConfig();
  return {u: Math.min(width, height) / 100, vertical: height > width, width, height};
};

/** Spring 0..1 starting at `delay` frames. */
export const useIn = (delay = 0, damping = 200) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return spring({frame: frame - delay, fps, config: {damping}, durationInFrames: 28});
};

/** When item i of n should appear inside a scene of `duration` frames (spread over the first 75%). */
export const revealAt = (i: number, n: number, duration: number) => 10 + (i * Math.max(0, duration * 0.75 - 10)) / Math.max(1, n);

/** Dark tech backdrop: moving grid, two drifting glows. */
export const TechBackground: React.FC<{accent: string; accent2: string}> = ({accent, accent2}) => {
  const frame = useCurrentFrame();
  const {u} = useU();
  const t = frame / 30;
  const g = 6 * u;
  return (
    <AbsoluteFill style={{backgroundColor: '#070b16', overflow: 'hidden'}}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at ${30 + 12 * Math.sin(t * 0.2)}% ${30 + 10 * Math.cos(t * 0.17)}%, ${accent}33, transparent 45%),
                       radial-gradient(circle at ${72 + 10 * Math.cos(t * 0.15)}% ${70 + 8 * Math.sin(t * 0.21)}%, ${accent2}2e, transparent 50%)`,
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage: `linear-gradient(rgba(255,255,255,0.045) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.045) 1px, transparent 1px)`,
          backgroundSize: `${g}px ${g}px`,
          backgroundPosition: `0 ${(frame * 0.4) % g}px`,
          maskImage: 'radial-gradient(ellipse at center, black 30%, transparent 80%)',
          WebkitMaskImage: 'radial-gradient(ellipse at center, black 30%, transparent 80%)',
        }}
      />
    </AbsoluteFill>
  );
};

/** Glassy card used by code, terminal and clip scenes. */
export const Window: React.FC<{title?: string | null; children: React.ReactNode; width: number; height?: number; accent: string}> = ({
  title,
  children,
  width,
  height,
  accent,
}) => {
  const {u} = useU();
  return (
    <div
      style={{
        width,
        height,
        borderRadius: 1.6 * u,
        background: 'rgba(13,18,32,0.92)',
        border: '1px solid rgba(255,255,255,0.09)',
        boxShadow: `0 ${3 * u}px ${8 * u}px rgba(0,0,0,0.55), 0 0 ${6 * u}px ${accent}22`,
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      <div style={{display: 'flex', alignItems: 'center', gap: 0.8 * u, padding: `${1.1 * u}px ${1.6 * u}px`, background: 'rgba(255,255,255,0.035)'}}>
        {['#ff5f57', '#febc2e', '#28c840'].map((c) => (
          <div key={c} style={{width: 1.2 * u, height: 1.2 * u, borderRadius: '50%', backgroundColor: c}} />
        ))}
        {title ? <div style={{marginLeft: 1.5 * u, fontFamily: MONO, fontSize: 1.7 * u, color: '#8b95ad'}}>{title}</div> : null}
      </div>
      <div style={{flex: 1, position: 'relative'}}>{children}</div>
    </div>
  );
};

/** Small heading above a visual. */
export const Heading: React.FC<{text?: string | null; accent: string}> = ({text, accent}) => {
  const {u, vertical} = useU();
  const s = useIn(0);
  if (!text) return null;
  return (
    <div
      style={{
        fontFamily: HEAD,
        fontWeight: 700,
        fontSize: (vertical ? 6 : 5.2) * u,
        color: '#eef2ff',
        marginBottom: 3 * u,
        opacity: s,
        transform: `translateY(${(1 - s) * 20}px)`,
        textAlign: 'center',
        lineHeight: 1.15,
      }}
    >
      {text}
      <div style={{height: 0.5 * u, width: 8 * u * s, background: accent, margin: `${1.2 * u}px auto 0`, borderRadius: u}} />
    </div>
  );
};

export const fade = (frame: number, duration: number) =>
  interpolate(frame, [0, 10, duration - 8, duration], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
