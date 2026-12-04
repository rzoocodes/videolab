import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {BODY, Heading, TechBackground, useU} from './theme';
import {BulletsScene, ClipScene, CodeScene, CompareScene, DiagramScene, KeywordScene, StatScene, TerminalScene, TitleScene} from './scenes';
import type {TechProps, TechScene} from './types';
import {CUSTOM} from './custom';

const BODIES = {
  title: TitleScene,
  code: CodeScene,
  terminal: TerminalScene,
  diagram: DiagramScene,
  bullets: BulletsScene,
  compare: CompareScene,
  stat: StatScene,
  keyword: KeywordScene,
  clip: ClipScene,
} as const;

const Scene: React.FC<{scene: TechScene; accent: string; accent2: string; length: number}> = ({scene, accent, accent2, length}) => {
  const frame = useCurrentFrame();
  const {vertical, height} = useU();
  const Body = BODIES[scene.type];
  const o = interpolate(frame, [0, 8, length - 6, length], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const z = interpolate(frame, [0, length], [1, 1.03]); // slow push-in keeps static visuals alive
  const showHeading = !['title', 'keyword', 'clip'].includes(scene.type);
  return (
    <AbsoluteFill
      style={{
        justifyContent: 'center',
        alignItems: 'center',
        flexDirection: 'column',
        opacity: o,
        transform: `scale(${z})`,
        paddingBottom: vertical ? height * 0.12 : height * 0.06,
      }}
    >
      {showHeading ? <Heading text={scene.headline} accent={accent} /> : null}
      <Body scene={scene} accent={accent} accent2={accent2} duration={length} />
    </AbsoluteFill>
  );
};

const Captions: React.FC<{captions: TechProps['captions']; accent: string}> = ({captions, accent}) => {
  const frame = useCurrentFrame();
  const {u, vertical, height, width} = useU();
  const cur = captions.find((c) => frame >= c.from && frame < c.to);
  if (!cur) return null;
  const words = cur.text.split(' ');
  const p = (frame - cur.from) / Math.max(1, cur.to - cur.from);
  const active = Math.min(words.length - 1, Math.floor(p * words.length));
  return (
    <AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', paddingBottom: vertical ? height * 0.14 : 4.5 * u}}>
      <div
        style={{
          maxWidth: vertical ? width * 0.88 : width * 0.72,
          textAlign: 'center',
          fontFamily: BODY,
          fontWeight: 800,
          fontSize: (vertical ? 5 : 3) * u,
          lineHeight: 1.3,
          color: '#fff',
          textShadow: '0 0 10px rgba(0,0,0,0.95), 0 3px 4px rgba(0,0,0,0.9)',
        }}
      >
        {words.map((w, i) => (
          <span key={i} style={{color: i === active ? accent : '#fff'}}>
            {w}{' '}
          </span>
        ))}
      </div>
    </AbsoluteFill>
  );
};

/** Shorts hook: bold banner at the top for the first ~3 s, then it shrinks into a small title. */
const Hook: React.FC<{text: string; accent: string}> = ({text, accent}) => {
  const frame = useCurrentFrame();
  const {u, height} = useU();
  const pop = interpolate(frame, [0, 8], [0.6, 1], {extrapolateRight: 'clamp'});
  const shrink = interpolate(frame, [80, 95], [1, 0.55], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{alignItems: 'center', paddingTop: height * 0.07}}>
      <div
        style={{
          transform: `scale(${pop * shrink})`,
          transformOrigin: 'top center',
          background: accent,
          color: '#071019',
          fontFamily: BODY,
          fontWeight: 800,
          fontSize: 6.5 * u,
          lineHeight: 1.1,
          padding: `${1.6 * u}px ${3.4 * u}px`,
          borderRadius: 2 * u,
          maxWidth: '88%',
          textAlign: 'center',
          boxShadow: `0 ${u}px ${5 * u}px rgba(0,0,0,0.5)`,
        }}
      >
        {text}
      </div>
    </AbsoluteFill>
  );
};

export const Tech: React.FC<TechProps> = (props) => {
  const {fps, durationInFrames} = useVideoConfig();
  const frame = useCurrentFrame();
  const {u, vertical} = useU();
  const {scenes, music, speaking, accent, accent2} = props;
  const Custom = props.animation ? CUSTOM[props.animation] : undefined;
  const musicVolume = (f: number) => {
    if (!music) return 0;
    const talking = speaking.some(([a, b]) => f >= a - 8 && f < b + 8);
    const inOut = Math.min(
      interpolate(f, [0, fps], [0, 1], {extrapolateRight: 'clamp'}),
      interpolate(f, [durationInFrames - 2 * fps, durationInFrames], [1, 0], {extrapolateLeft: 'clamp'}),
    );
    return (talking ? music.duck : music.volume) * inOut;
  };
  const end = interpolate(frame, [durationInFrames - 15, durationInFrames], [1, 0], {extrapolateLeft: 'clamp'});
  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#070b16',
        scale: 0.549
      }}
    >
      <AbsoluteFill style={{opacity: end}}>
        <TechBackground accent={accent} accent2={accent2} />
        {Custom ? <Custom {...props} /> : null}
        {Custom ? null : scenes.map((s, i) => {
          const next = i + 1 < scenes.length ? scenes[i + 1].from : durationInFrames;
          const length = Math.max(1, next - s.from + 6);
          return (
            <Sequence key={i} from={s.from} durationInFrames={length} name={`${i}-${s.type}`}>
              <Scene scene={s} accent={accent} accent2={accent2} length={length} />
            </Sequence>
          );
        })}
        {props.hook ? <Hook text={props.hook} accent={accent} /> : null}
        {props.showCaptions ? <Captions captions={props.captions} accent={accent} /> : null}
        {props.handle ? (
          <div style={{position: 'absolute', top: (vertical ? 6 : 3) * u, right: 3 * u, fontFamily: BODY, fontWeight: 700, fontSize: (vertical ? 2.6 : 1.8) * u, color: 'rgba(255,255,255,0.45)'}}>
            {props.handle}
          </div>
        ) : null}
      </AbsoluteFill>
      {props.voice ? <Audio src={staticFile(props.voice)} /> : null}
      {music ? <Audio src={staticFile(music.src)} volume={musicVolume} loop /> : null}
    </AbsoluteFill>
  );
};
