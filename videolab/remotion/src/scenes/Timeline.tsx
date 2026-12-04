import React from 'react';
import {AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {sans, serif} from '../fonts';
import type {TimelineEvent} from '../types';

/** Horizontal (or vertical, for Shorts) timeline that draws itself, then highlights the current event. */
export const Timeline: React.FC<{events: TimelineEvent[]; highlight: number; lang: string; accent: string; duration: number}> = ({
  events,
  highlight,
  lang,
  accent,
  duration,
}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const u = Math.min(width, height) / 100;
  const vertical = height > width;
  const n = Math.max(1, events.length);
  const draw = interpolate(frame, [0, Math.min(45, duration * 0.4)], [0, 1], {
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const pad = vertical ? 14 * u : 20 * u;
  const len = (vertical ? height : width) - 2 * pad;
  const hiIn = spring({frame: frame - Math.min(50, duration * 0.45), fps, config: {damping: 14}});

  return (
    <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(8,10,14,0.55), rgba(8,10,14,0.85))'}}>
      <div
        style={{
          position: 'absolute',
          backgroundColor: '#8a7f6e',
          ...(vertical
            ? {left: width * 0.28, top: pad, width: 3, height: len * draw}
            : {top: height * 0.55, left: pad, height: 3, width: len * draw}),
        }}
      />
      {events.map((e, i) => {
        const pos = n === 1 ? 0.5 : i / (n - 1);
        const at = pad + pos * len;
        const appear = spring({frame: frame - pos * Math.min(45, duration * 0.4), fps, config: {damping: 200}});
        const isHi = i === highlight;
        const r = (isHi ? 1.3 + 0.5 * hiIn : 0.9) * u;
        const dot: React.CSSProperties = {
          position: 'absolute',
          width: 2 * r,
          height: 2 * r,
          borderRadius: '50%',
          backgroundColor: isHi ? accent : '#cfc6b8',
          boxShadow: isHi ? `0 0 ${3 * u * hiIn}px ${accent}` : 'none',
          opacity: appear,
          ...(vertical ? {left: width * 0.28 - r + 1.5, top: at - r} : {left: at - r, top: height * 0.55 - r + 1.5}),
        };
        const label: React.CSSProperties = {
          position: 'absolute',
          opacity: appear * (isHi ? 1 : 0.7),
          color: isHi ? '#f4efe6' : '#bdb4a6',
          textAlign: vertical ? 'left' : 'center',
          width: vertical ? width * 0.6 : Math.min(34 * u, len / n + 8 * u),
          ...(vertical
            ? {left: width * 0.28 + 4 * u, top: at - 3 * u}
            : {left: at - Math.min(17 * u, (len / n + 8 * u) / 2), top: i % 2 === 0 ? height * 0.55 - 19 * u : height * 0.55 + 4 * u}),
        };
        return (
          <React.Fragment key={i}>
            <div style={dot} />
            <div style={label}>
              <div style={{fontFamily: serif(lang), fontWeight: 800, fontSize: (isHi ? 7 : 5) * u, color: isHi ? accent : undefined}}>{e.year}</div>
              <div style={{fontFamily: sans(lang), fontWeight: 600, fontSize: (isHi ? 3 : 2.5) * u, lineHeight: 1.25}}>{e.label}</div>
            </div>
          </React.Fragment>
        );
      })}
    </AbsoluteFill>
  );
};
