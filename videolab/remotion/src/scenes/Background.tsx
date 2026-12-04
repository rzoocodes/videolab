import React from 'react';
import {AbsoluteFill, Img, OffthreadVideo, interpolate, random, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Asset} from '../types';

const GRADES: Record<string, string> = {
  warm: 'contrast(1.08) saturate(0.9) sepia(0.18) brightness(0.95)',
  cool: 'contrast(1.1) saturate(0.85) hue-rotate(-8deg) brightness(0.93)',
  neutral: 'contrast(1.06) saturate(0.95)',
  sepia: 'contrast(1.1) sepia(0.6) saturate(0.7) brightness(0.92)',
  bw: 'grayscale(1) contrast(1.2) brightness(0.95)',
};

export const gradeFilter = (grade: string) => GRADES[grade] ?? GRADES.neutral;

/**
 * Full-frame footage or photo with a slow documentary camera move (Ken Burns), colour grade and
 * optional blur (used behind title / date / quote cards). Without an asset it draws an animated
 * dark backdrop with drifting light, so text cards never sit on flat black.
 */
export const Background: React.FC<{asset: Asset; seed: number; grade: string; blur?: number; dim?: number; duration: number}> = ({
  asset,
  seed,
  grade,
  blur = 0,
  dim = 0,
  duration,
}) => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const p = interpolate(frame, [0, Math.max(1, duration)], [0, 1], {extrapolateRight: 'clamp'});
  // camera move direction varies per scene
  const dir = random(`dir-${seed}`);
  const zoomIn = dir > 0.35;
  const scale = zoomIn ? 1.06 + 0.1 * p : 1.16 - 0.1 * p;
  const dx = (random(`dx-${seed}`) - 0.5) * 6 * (zoomIn ? p : 1 - p);
  const dy = (random(`dy-${seed}`) - 0.5) * 4 * (zoomIn ? p : 1 - p);
  const style: React.CSSProperties = {
    width: '100%',
    height: '100%',
    objectFit: 'cover',
    transform: `scale(${scale}) translate(${dx}%, ${dy}%)`,
    filter: `${gradeFilter(grade)}${blur ? ` blur(${blur}px)` : ''}`,
  };
  let body: React.ReactNode;
  if (asset && asset.kind === 'video') {
    body = <OffthreadVideo src={staticFile(asset.src)} muted style={style} />;
  } else if (asset && asset.kind === 'image') {
    body = <Img src={staticFile(asset.src)} style={style} />;
  } else {
    const t = frame / 30;
    const x1 = 30 + 20 * Math.sin(t * 0.3 + seed);
    const y1 = 40 + 15 * Math.cos(t * 0.25 + seed);
    body = (
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse at ${x1}% ${y1}%, rgba(196,150,80,0.28), transparent 55%),
                       radial-gradient(ellipse at ${100 - x1}% ${100 - y1}%, rgba(60,90,140,0.25), transparent 60%),
                       linear-gradient(160deg, #0d0f14 0%, #171a22 50%, #0b0c10 100%)`,
        }}
      />
    );
  }
  return (
    <AbsoluteFill style={{backgroundColor: '#000', overflow: 'hidden'}}>
      {body}
      {dim > 0 ? <AbsoluteFill style={{backgroundColor: `rgba(0,0,0,${dim})`}} /> : null}
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse at center, transparent ${width > height ? 55 : 45}%, rgba(0,0,0,0.55) 100%)`,
        }}
      />
    </AbsoluteFill>
  );
};
