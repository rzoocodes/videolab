// Shared by the 3 sample styles: the "Docker kya hai" voice (first 45 s), its captions, beat times,
// sound effects and the music bed that ducks under the voice.
import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';

export const FPS = 30;
export const DURATION = 1360;

export const CAPTIONS: {text: string; from: number; to: number}[] = [
  {text: 'Mere laptop pe toh chal', from: 0, to: 48}, {text: 'raha tha!', from: 48, to: 67},
  {text: 'Ye line har developer ne', from: 67, to: 123}, {text: 'kabhi na kabhi boli hai.', from: 123, to: 180},
  {text: 'Aaj iska permanent solution samjhte', from: 180, to: 253}, {text: 'hain.', from: 253, to: 264},
  {text: 'Docker ek tool hai jo', from: 277, to: 322}, {text: 'aapke app ko,', from: 322, to: 350},
  {text: 'uski saari dependencies ke saath,', from: 350, to: 435}, {text: 'ek box mein pack kar', from: 435, to: 477},
  {text: 'deta hai.', from: 477, to: 503}, {text: 'Is box ko container kehte', from: 503, to: 556},
  {text: 'hain.', from: 556, to: 567}, {text: 'Samjho aise,', from: 580, to: 607},
  {text: 'jaise maa tiffin pack karti', from: 607, to: 672}, {text: 'hai. Khana kahin bhi le', from: 672, to: 730},
  {text: 'jao, taste same rehta hai.', from: 730, to: 793}, {text: 'Flow simple hai.', from: 807, to: 847},
  {text: 'Pehle Dockerfile likhte hain,', from: 847, to: 907}, {text: 'usse image banti hai,', from: 907, to: 956},
  {text: 'aur image ko run karo', from: 956, to: 1005}, {text: 'toh container milta hai.', from: 1005, to: 1055},
  {text: 'Ye dekho ek Node app', from: 1068, to: 1116}, {text: 'ki Dockerfile.', from: 1116, to: 1156},
  {text: 'Base image lo,', from: 1156, to: 1197}, {text: 'files copy karo,', from: 1197, to: 1241},
  {text: 'npm install chalao,', from: 1241, to: 1287}, {text: 'aur server start karo.', from: 1287, to: 1345},
];

const SPEAKING: [number, number][] = [
  [0, 72], [78, 172], [178, 264], [277, 352], [357, 423], [432, 496], [502, 567], [580, 611], [616, 684], [691, 740],
  [746, 793], [807, 840], [847, 908], [913, 959], [965, 1055], [1068, 1142], [1149, 1186], [1193, 1231], [1236, 1294], [1300, 1345],
];

/** The moments the animation reacts to (frame where the word is said). */
export const BEAT = {
  hook: 0, title: 180,
  s2: 277, app: 322, deps: 350, pack: 435, container: 503,
  s3: 580, tiffin: 607, travel: 672, same: 730,
  s4: 807, dockerfile: 847, image: 907, run: 956, box: 1005,
  s5: 1068, base: 1156, copy: 1197, npm: 1241, start: 1287,
} as const;

export const SCENES = [
  {from: 0, to: BEAT.s2}, {from: BEAT.s2, to: BEAT.s3}, {from: BEAT.s3, to: BEAT.s4}, {from: BEAT.s4, to: BEAT.s5}, {from: BEAT.s5, to: DURATION},
];

/** Words with their own start frame (spread inside each caption by length). */
export const WORDS = CAPTIONS.flatMap((c) => {
  const ws = c.text.split(' ');
  const total = ws.reduce((a, w) => a + w.length + 1, 0);
  let acc = 0;
  return ws.map((w) => {
    const from = c.from + ((c.to - c.from) * acc) / total;
    acc += w.length + 1;
    return {w, from, to: c.from + ((c.to - c.from) * acc) / total};
  });
});

/** 0..1 spring that starts at frame `at`. */
export const useSpring = (at: number, damping = 14, stiffness = 120) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return spring({frame: frame - at, fps, config: {damping, stiffness}});
};

export const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
export const ramp = (f: number, a: number, b: number) => interpolate(f, [a, b], [0, 1], clamp);

type Sfx = 'whoosh' | 'pop' | 'click' | 'type' | 'ding' | 'scratch';
export type Cue = [number, Sfx, number?];

/** Voice + music (ducks while talking) + sound effects at the given frames. */
export const SoundTrack: React.FC<{cues: Cue[]; music?: number; sfx?: number}> = ({cues, music = 0.16, sfx = 0.55}) => (
  <>
    <Audio src={staticFile('samples/voice.wav')} />
    <Audio
      src={staticFile('samples/music.m4a')}
      volume={(f) => {
        const talking = SPEAKING.some(([a, b]) => f >= a - 6 && f <= b + 10);
        const fadeOut = interpolate(f, [DURATION - 40, DURATION], [1, 0], clamp);
        return (talking ? music * 0.4 : music) * fadeOut;
      }}
    />
    {cues.map(([at, name, v], i) => (
      <Sequence key={i} from={Math.max(0, Math.round(at))} durationInFrames={40} layout="none">
        <Audio src={staticFile(`samples/${name}.wav`)} volume={(v ?? 1) * sfx} />
      </Sequence>
    ))}
  </>
);

/** Big word-by-word captions: 3-word groups, the spoken word pops in the highlight colour. */
export const WordCaptions: React.FC<{
  font: string; color?: string; highlight: string; size?: number; bottom?: number; stroke?: string; upper?: boolean; box?: string;
}> = ({font, color = '#fff', highlight, size = 58, bottom = 70, stroke = 'rgba(0,0,0,0.9)', upper = false, box}) => {
  const frame = useCurrentFrame();
  const i = WORDS.findIndex((w, k) => frame >= w.from && frame < (WORDS[k + 1]?.from ?? w.to + 8) && frame < w.to + 12);
  if (i < 0) return null;
  const g = Math.floor(i / 3) * 3;
  const group = WORDS.slice(g, g + 3);
  return (
    <AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', paddingBottom: bottom}}>
      <div style={{fontFamily: font, fontSize: size, fontWeight: 800, display: 'flex', gap: size * 0.42, padding: box ? '10px 26px' : 0,
        background: box, borderRadius: 16}}>
        {group.map((w, k) => {
          const on = g + k === i;
          const p = interpolate(frame, [w.from, w.from + 5], [0, 1], clamp);
          return (
            <span key={k} style={{
              color: on ? highlight : color,
              transform: `scale(${on ? 1 + 0.12 * p : 1})`, display: 'inline-block',
              textTransform: upper ? 'uppercase' : 'none',
              WebkitTextStroke: stroke === 'none' ? undefined : `${size * 0.1}px ${stroke}`, paintOrder: 'stroke fill',
              textShadow: stroke === 'none' ? undefined : '0 6px 14px rgba(0,0,0,0.6)',
              opacity: frame >= w.from - 2 ? 1 : 0.55,
            }}>{w.w}</span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

/** Scenes use the voice's absolute frame (BEAT), so they are mounted by time instead of in <Sequence>. */
export const ByTime: React.FC<{bodies: React.FC[]; Wrap: React.FC<{from: number; to: number; children: React.ReactNode}>}> = ({bodies, Wrap}) => {
  const f = useCurrentFrame();
  return (
    <>
      {SCENES.map((s, i) => {
        if (f < s.from || f >= s.to) return null;
        const Body = bodies[i];
        return <Wrap key={i} from={s.from} to={s.to}><Body /></Wrap>;
      })}
    </>
  );
};

