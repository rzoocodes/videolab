// Live preview for VideoLab's Studio page: the same Deck composition the final render uses, in a <Player>.
// Built by `npm run player` into videolab/ui_static/player/player.js. The page calls window.deck.set(props).
import React, {useEffect, useImperativeHandle, useRef, useState, forwardRef} from 'react';
import {createRoot} from 'react-dom/client';
import {Player, PlayerRef} from '@remotion/player';
import {Deck} from '../deck/Deck';
import type {DeckProps} from '../deck/types';
import {DeckThumb, ThumbProps} from '../deck/thumbs';

declare global {
  interface Window {
    remotion_staticBase?: string;
    thumb: {mount: (el: HTMLElement) => void; set: (props: ThumbProps, base: string) => void};
    deck: {mount: (el: HTMLElement) => void; set: (props: DeckProps, base: string) => void; seek: (frame: number) => void; play: () => void; pause: () => void; frame: () => number};
  }
}

type Handle = {set: (p: DeckProps) => void; seek: (f: number) => void; play: () => void; pause: () => void; frame: () => number};
const App = forwardRef<Handle>((_, ref) => {
  const [props, setProps] = useState<DeckProps | null>(null);
  const player = useRef<PlayerRef>(null);
  useImperativeHandle(ref, () => ({
    set: (p) => setProps(p),
    seek: (f) => player.current?.seekTo(f),
    play: () => player.current?.play(),
    pause: () => player.current?.pause(),
    frame: () => player.current?.getCurrentFrame() ?? 0,
  }));
  useEffect(() => undefined, []);
  if (!props) return <div style={{color: '#888', font: '13px sans-serif', padding: 20}}>Loading preview…</div>;
  return (
    <Player
      ref={player}
      component={Deck as unknown as React.FC<Record<string, unknown>>}
      inputProps={props as unknown as Record<string, unknown>}
      durationInFrames={Math.max(1, props.durationInFrames)}
      fps={30}
      compositionWidth={props.vertical ? 1080 : 1920}
      compositionHeight={props.vertical ? 1920 : 1080}
      style={{width: '100%', aspectRatio: props.vertical ? '9 / 16' : '16 / 9', borderRadius: 6, overflow: 'hidden'}}
      controls
      clickToPlay
      doubleClickToFullscreen
      allowFullscreen
      acknowledgeRemotionLicense
      numberOfSharedAudioTags={0} // voice + music + many overlapping sound effects: no fixed pool (it crashed at 5)
    />
  );
});

// Studio > Thumbnail: the same DeckThumb still the final render uses
const ThumbApp = forwardRef<{set: (p: ThumbProps) => void}>((_, ref) => {
  const [props, setProps] = useState<ThumbProps | null>(null);
  useImperativeHandle(ref, () => ({set: (p) => setProps(p)}));
  if (!props) return null;
  return (
    <Player component={DeckThumb as unknown as React.FC<Record<string, unknown>>} inputProps={props as unknown as Record<string, unknown>}
      durationInFrames={1} fps={30} compositionWidth={1280} compositionHeight={720}
      style={{width: '100%', aspectRatio: '16 / 9', borderRadius: 6, overflow: 'hidden'}} acknowledgeRemotionLicense />
  );
});
const thumbHandle = {current: null as {set: (p: ThumbProps) => void} | null};
window.thumb = {
  mount: (el) => createRoot(el).render(<ThumbApp ref={(h) => { thumbHandle.current = h; }} />),
  set: (p, base) => { window.remotion_staticBase = base; thumbHandle.current?.set(p); },
};

const handle = {current: null as Handle | null};
window.deck = {
  mount: (el) => createRoot(el).render(<App ref={(h) => { handle.current = h; }} />),
  set: (p, base) => { window.remotion_staticBase = base; handle.current?.set(p); },
  seek: (f) => handle.current?.seek(f),
  play: () => handle.current?.play(),
  pause: () => handle.current?.pause(),
  frame: () => handle.current?.frame() ?? 0,
};
