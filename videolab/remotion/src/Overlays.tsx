import React from 'react';
import {AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig, Easing} from 'remotion';
import {sans, serif} from './fonts';
import type {Caption} from './types';

/** Lower-third: accent bar slides in, then title and subtitle; slides out before the scene ends. */
export const LowerThirdBox: React.FC<{title: string; subtitle?: string | null; lang: string; accent: string; duration: number}> = ({
  title,
  subtitle,
  lang,
  accent,
  duration,
}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const u = Math.min(width, height) / 100;
  const vertical = height > width;
  const inS = spring({frame: frame - 12, fps, config: {damping: 200}, durationInFrames: 25});
  const out = interpolate(frame, [duration - 20, duration - 5], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const show = inS * (1 - out);
  const bar = interpolate(show, [0, 1], [0, 1], {easing: Easing.out(Easing.cubic)});
  return (
    <div
      style={{
        position: 'absolute',
        left: vertical ? 6 * u : 5 * u,
        bottom: vertical ? height * 0.3 : 15 * u,
        display: 'flex',
        alignItems: 'stretch',
        opacity: show,
      }}
    >
      <div style={{width: 0.6 * u, backgroundColor: accent, transform: `scaleY(${bar})`, transformOrigin: 'bottom'}} />
      <div
        style={{
          padding: `${1.2 * u}px ${2.2 * u}px`,
          background: 'linear-gradient(90deg, rgba(10,12,16,0.85), rgba(10,12,16,0.0))',
          transform: `translateX(${(1 - bar) * -30}px)`,
        }}
      >
        <div style={{fontFamily: serif(lang), fontWeight: 800, fontSize: 4 * u, color: '#f4efe6', lineHeight: 1.1}}>{title}</div>
        {subtitle ? (
          <div style={{fontFamily: sans(lang), fontWeight: 600, fontSize: 2 * u, color: accent, letterSpacing: '0.18em', textTransform: 'uppercase', marginTop: 0.6 * u}}>
            {subtitle}
          </div>
        ) : null}
      </div>
    </div>
  );
};

/** Narration captions, one line at a time. */
export const Captions: React.FC<{captions: Caption[]; lang: string}> = ({captions, lang}) => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const u = Math.min(width, height) / 100;
  const vertical = height > width;
  const cur = captions.find((c) => frame >= c.from && frame < c.to);
  if (!cur) return null;
  const o = interpolate(frame, [cur.from, cur.from + 4, cur.to - 4, cur.to], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', paddingBottom: vertical ? height * 0.18 : 5.5 * u}}>
      <div
        style={{
          opacity: o,
          maxWidth: vertical ? width * 0.86 : width * 0.7,
          textAlign: 'center',
          fontFamily: sans(lang),
          fontWeight: vertical ? 800 : 600,
          fontSize: (vertical ? 4.6 : 2.7) * u,
          lineHeight: 1.3,
          color: '#fff',
          padding: `${0.5 * u}px ${1.4 * u}px`,
          backgroundColor: vertical ? 'transparent' : 'rgba(0,0,0,0.45)',
          borderRadius: 0.6 * u,
          textShadow: vertical ? '0 0 12px rgba(0,0,0,0.95), 0 3px 4px rgba(0,0,0,0.9)' : '0 2px 6px rgba(0,0,0,0.7)',
        }}
      >
        {cur.text}
      </div>
    </AbsoluteFill>
  );
};

/** Moving film grain from a tiled noise texture. */
export const Grain: React.FC<{src: string}> = ({src}) => {
  const frame = useCurrentFrame();
  const x = (frame * 37) % 256;
  const y = (frame * 91) % 256;
  return (
    <AbsoluteFill style={{mixBlendMode: 'overlay', opacity: 0.22, pointerEvents: 'none', overflow: 'hidden'}}>
      <Img src={staticFile(src)} style={{position: 'absolute', left: -x, top: -y, width: 'calc(100% + 512px)', height: 'calc(100% + 512px)', objectFit: 'none', imageRendering: 'pixelated'}} />
    </AbsoluteFill>
  );
};
