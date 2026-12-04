import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Background} from './scenes/Background';
import {DateCard, QuoteCard, StatCard, TitleCard} from './scenes/Cards';
import {MapScene} from './scenes/MapScene';
import {Timeline} from './scenes/Timeline';
import {Captions, Grain, LowerThirdBox} from './Overlays';
import type {DocProps, Scene} from './types';

const XFADE = 14; // frames each scene overlaps the previous one (crossfade)

const SceneBody: React.FC<{scene: Scene; index: number; props: DocProps; length: number}> = ({scene, index, props, length}) => {
  const {lang, accent, grade} = props;
  const card = ['title', 'date', 'quote', 'stat'].includes(scene.type);
  return (
    <AbsoluteFill>
      {scene.type === 'map' && scene.map ? (
        <MapScene {...scene.map} lang={lang} accent={accent} duration={length} />
      ) : (
        <Background asset={scene.asset} seed={index} grade={grade} blur={card ? 14 : 0} dim={card ? 0.55 : scene.type === 'timeline' ? 0.35 : 0.08} duration={length} />
      )}
      {scene.type === 'title' ? <TitleCard headline={scene.headline ?? props.title} subtitle={scene.subtitle} lang={lang} accent={accent} /> : null}
      {scene.type === 'date' ? <DateCard headline={scene.headline ?? ''} subtitle={scene.subtitle} lang={lang} accent={accent} /> : null}
      {scene.type === 'quote' && scene.quote ? <QuoteCard {...scene.quote} lang={lang} accent={accent} duration={length} /> : null}
      {scene.type === 'stat' && scene.stat ? <StatCard {...scene.stat} lang={lang} accent={accent} /> : null}
      {scene.type === 'timeline' && scene.timeline ? (
        <Timeline events={scene.timeline.events} highlight={scene.timeline.highlight} lang={lang} accent={accent} duration={length} />
      ) : null}
      {scene.lowerThird && (scene.type === 'footage' || scene.type === 'photo') ? (
        <LowerThirdBox title={scene.lowerThird.title} subtitle={scene.lowerThird.subtitle} lang={lang} accent={accent} duration={length} />
      ) : null}
    </AbsoluteFill>
  );
};

const FadeIn: React.FC<{children: React.ReactNode; first: boolean}> = ({children, first}) => {
  const frame = useCurrentFrame();
  const o = first ? interpolate(frame, [0, 20], [0, 1], {extrapolateRight: 'clamp'}) : interpolate(frame, [0, XFADE], [0, 1], {extrapolateRight: 'clamp'});
  return <AbsoluteFill style={{opacity: o}}>{children}</AbsoluteFill>;
};

export const Documentary: React.FC<DocProps> = (props) => {
  const {fps, durationInFrames} = useVideoConfig();
  const frame = useCurrentFrame();
  const {scenes, narration, music} = props;

  // music ducks under narration (with short ramps so it breathes between sentences)
  const speaking = (f: number) => narration.some((n) => f >= n.from - 6 && f < n.from + n.duration + 6);
  const musicVolume = (f: number) => {
    if (!music) return 0;
    const fadeIn = interpolate(f, [0, fps * 1.5], [0, 1], {extrapolateRight: 'clamp'});
    const fadeOut = interpolate(f, [durationInFrames - fps * 3, durationInFrames], [1, 0], {extrapolateLeft: 'clamp'});
    return (speaking(f) ? music.duck : music.volume) * fadeIn * fadeOut;
  };
  // the end fades to black
  const endFade = interpolate(frame, [durationInFrames - 20, durationInFrames], [1, 0], {extrapolateLeft: 'clamp'});

  return (
    <AbsoluteFill style={{backgroundColor: '#000'}}>
      <AbsoluteFill style={{opacity: endFade}}>
        {scenes.map((s, i) => {
          const start = i === 0 ? 0 : Math.max(0, s.from - XFADE);
          const next = i + 1 < scenes.length ? scenes[i + 1].from : durationInFrames;
          const length = Math.max(1, next - start);
          return (
            <Sequence key={i} from={start} durationInFrames={length} name={`${i}-${s.type}`}>
              <FadeIn first={i === 0}>
                <SceneBody scene={s} index={i} props={props} length={length} />
              </FadeIn>
            </Sequence>
          );
        })}
        {props.grain ? <Grain src={props.grain} /> : null}
        {props.showCaptions ? <Captions captions={props.captions} lang={props.lang} /> : null}
      </AbsoluteFill>
      {narration.map((n, i) => (
        <Sequence key={`n${i}`} from={n.from} durationInFrames={n.duration + 2}>
          <Audio src={staticFile(n.src)} />
        </Sequence>
      ))}
      {music ? <Audio src={staticFile(music.src)} volume={musicVolume} loop /> : null}
    </AbsoluteFill>
  );
};
