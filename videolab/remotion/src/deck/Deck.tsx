// Deck: a whole tech video from ready-made scenes. Style per video (props.style) or per part (scene.style).
import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import type {DeckProps, DeckScene, StyleName, Word} from './types';
import {LAYOUTS, Pastel, Screen} from './layouts';
import {Theme, clamp, neon, sketch} from './themes';
import {Stage3D, glass} from './three';
import {fontFamily} from './fonts';

const cache = new Map<string, Theme>();
export const themeFor = (style: StyleName, colors: DeckProps['colors'], font?: string | null): Theme => {
  const key = style + JSON.stringify(colors ?? {}) + (font ?? '');
  const fam = fontFamily(font);
  if (!cache.has(key)) cache.set(key, style === 'sketch' ? sketch(colors, fam) : style === '3d' ? glass(colors, fam) : neon(colors, fam));
  return cache.get(key)!;
};

/** 1920x1080 stage; on a vertical Short it is scaled to the width and sits above the captions. */
const Stage: React.FC<{children: React.ReactNode}> = ({children}) => {
  const {width, height} = useVideoConfig();
  const vertical = height > width;
  const k = vertical ? width / 1500 : width / 1920; // Shorts: zoom in (the scene's middle 1500 px fill the width)
  const left = vertical ? (width - 1920 * k) / 2 : 0;
  const top = vertical ? height * 0.47 - 540 * k : (height - 1080 * k) / 2;
  return <div style={{position: 'absolute', left, top, width: 1920, height: 1080, transform: `scale(${k})`, transformOrigin: '0 0'}}>{children}</div>;
};

const SceneView: React.FC<{s: DeckScene; style: StyleName; colors: DeckProps['colors']; font?: string | null; card: boolean}> = ({s, style, colors, font, card}) => {
  const T = themeFor(style, colors, font);
  const L = LAYOUTS[s.kind] ?? LAYOUTS.keyword;
  if (s.kind === 'screen') {  // your screen video: no camera moves, the window itself animates
    return (
      <AbsoluteFill>
        {s.screen?.bg === 'pastel' ? <Pastel /> : <T.Background />}
        <Stage><Screen s={s} T={T} card={card} /></Stage>
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill>
      {style === '3d' ? <Stage3D s={s} T={T} /> : <T.Background />}
      <Stage><T.Shot len={s.duration}><L s={s} T={T} /></T.Shot></Stage>
    </AbsoluteFill>
  );
};

/** top-right "PART 2 OF 6" card with the chapter title and a bar that fills during the chapter */
const PartCard: React.FC<{scenes: DeckScene[]; T: Theme; colors: DeckProps['colors']; font?: string | null; style: StyleName}> = ({scenes, colors, font, style}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const sc = scenes.find((x) => f >= x.from && f < x.from + x.duration);
  const ch = sc?.chapter;
  if (!sc || !ch) return null;
  const T = themeFor(sc.style ?? style, colors, font);
  const light = T.name === 'sketch' || (sc.kind === 'screen' && sc.screen?.bg === 'pastel');
  const inP = spring({frame: f - ch.from - 6, fps, config: {damping: 18, stiffness: 110}});
  const out = interpolate(f, [ch.to - 10, ch.to], [1, 0], clamp);
  const prog = interpolate(f, [ch.from, ch.to], [0, 1], clamp);
  const C = T.colors;
  return (
    <div style={{position: 'absolute', right: 40, top: 34, width: 380, display: 'flex', gap: 14, alignItems: 'center', padding: '14px 16px 18px', borderRadius: 16,
      background: light ? 'rgba(255,255,255,0.92)' : 'rgba(15,22,42,0.86)', border: light ? '1px solid rgba(0,0,0,0.06)' : '1px solid rgba(255,255,255,0.12)',
      boxShadow: light ? '0 14px 40px rgba(30,40,80,0.16)' : '0 14px 40px rgba(0,0,0,0.45)',
      opacity: inP * out, transform: `translateX(${(1 - inP) * 60}px)`}}>
      <div style={{width: 64, height: 64, borderRadius: 14, flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center',
        background: `linear-gradient(135deg, ${C.a}, ${C.b})`, color: '#fff', fontFamily: T.font.head, fontWeight: 900, fontSize: 34}}>{ch.n}</div>
      <div style={{minWidth: 0, flex: 1}}>
        <div style={{fontFamily: 'Helvetica Neue, Arial, sans-serif', fontSize: 13, letterSpacing: 2, fontWeight: 600, color: light ? '#6b7280' : 'rgba(255,255,255,0.6)'}}>
          PART <b style={{color: light ? '#111827' : '#fff'}}>{ch.n}</b> OF {ch.of}</div>
        <div style={{fontFamily: T.font.head, fontWeight: 800, fontSize: 24, lineHeight: 1.15, color: light ? '#111827' : '#fff', marginTop: 2,
          display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden'}}>{ch.title}</div>
        <div style={{marginTop: 9, height: 4, borderRadius: 2, background: light ? 'rgba(0,0,0,0.08)' : 'rgba(255,255,255,0.12)', overflow: 'hidden'}}>
          <div style={{width: `${prog * 100}%`, height: '100%', borderRadius: 2, background: `linear-gradient(90deg, ${C.a}, ${C.b}, ${C.c})`}} />
        </div>
      </div>
    </div>
  );
};

// Captions = the GTA channel's caption look, the same in every style and font (user: "keep it like i have in gta").
const GTA_YELLOW = '#FFE100';

/** Shorts: Impact, UPPERCASE, 1-3 words at a time, the spoken word yellow, others white, black outline. */
const ShortCaptions: React.FC<{words: Word[]}> = ({words}) => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const i = words.findIndex((w, k) => frame >= w.from && frame < Math.min(words[k + 1]?.from ?? w.to + 10, w.to + 14));
  if (i < 0) return null;
  const g = Math.floor(i / 3) * 3;
  const size = width * 0.095;
  return (
    <AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', paddingBottom: height * 0.2}}>
      <div style={{fontFamily: 'Impact, "Haettenschweiler", "Arial Narrow Bold", sans-serif', fontSize: size, textTransform: 'uppercase', lineHeight: 1.05,
        display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: `0 ${size * 0.3}px`, maxWidth: width * 0.9}}>
        {words.slice(g, g + 3).map((w, k) => (
          <span key={k} style={{color: g + k === i ? GTA_YELLOW : '#fff', WebkitTextStroke: `${size * 0.12}px #000`, paintOrder: 'stroke fill',
            textShadow: '0 4px 10px rgba(0,0,0,0.55)'}}>{w.w}</span>
        ))}
      </div>
    </AbsoluteFill>
  );
};

/** Long video: GTA "style C" - full sentence, at most 2 lines, in ONE rounded dark box, Helvetica Neue, 3.1% of height, 7% from the bottom. */
const BoxCaptions: React.FC<{cues: Cue2[]}> = ({cues}) => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const c = cues.find((x) => frame >= x.from && frame < x.to);
  if (!c) return null;
  const size = height * 0.031;
  return (
    <AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', paddingBottom: height * 0.07}}>
      <div style={{fontFamily: '"Helvetica Neue", Helvetica, Arial, sans-serif', fontWeight: 400, fontSize: size, lineHeight: 1.3, color: '#fff', textAlign: 'center',
        background: 'rgba(0,0,0,0.55)', borderRadius: size * 0.45, padding: `${size * 0.28}px ${size * 0.6}px`, maxWidth: width * 0.62}}>{c.text}</div>
    </AbsoluteFill>
  );
};

type Cue2 = {text: string; from: number; to: number};
/** fallback when props have no cues: sentences from the words (same rules as tech.py sentence_cues) */
const cuesFromWords = (words: Word[]): Cue2[] => {
  const out: Word[][] = [];
  let cur: Word[] = [];
  words.forEach((w, i) => {
    if (cur.length && ([...cur, w].map((x) => x.w).join(' ').length > 84 || w.to - cur[0].from > 105)) { out.push(cur); cur = []; }
    cur.push(w);
    const n = words[i + 1];
    if (!n || /[.!?]$/.test(w.w) || n.from - w.to >= 15) { out.push(cur); cur = []; }
  });
  return out.map((c, k) => {
    const last = c[c.length - 1];
    const next = out[k + 1]?.[0].from ?? last.to + 12;
    return {text: c.map((x) => x.w).join(' '), from: c[0].from, to: Math.max(last.to + 2, Math.min(next, last.to + 12))};
  });
};

const Hook: React.FC<{text: string; T: Theme}> = ({text, T}) => {
  const f = useCurrentFrame();
  const {width} = useVideoConfig();
  const p = interpolate(f, [0, 8], [0.6, 1], clamp);
  return (
    <AbsoluteFill style={{alignItems: 'center', paddingTop: width * 0.14}}>
      <div style={{fontFamily: T.font.title, fontWeight: 900, fontSize: width * 0.085, color: T.name === 'sketch' ? T.colors.ink : '#fff', textAlign: 'center', maxWidth: width * 0.9,
        lineHeight: 1.05, transform: `scale(${p})`, textShadow: T.name === 'sketch' ? 'none' : '0 6px 30px rgba(0,0,0,0.8)'}}>{text}</div>
    </AbsoluteFill>
  );
};

type Cue = {at: number; name: string; v: number};
const cuesFor = (s: DeckScene, T: Theme): Cue[] => {
  const out: Cue[] = [{at: s.from, name: 'whoosh', v: T.name === 'sketch' ? 0.35 : 0.5}];
  const typing = s.kind === 'code' || s.kind === 'terminal';
  s.at.forEach((t, i) => out.push({at: s.from + t, name: typing ? T.sfx.type : T.sfx.item, v: typing ? 0.7 : 0.8}));
  if (['pack', 'analogy', 'flow', 'versus'].includes(s.kind) && s.at.length) out.push({at: s.from + s.at[s.at.length - 1] + 8, name: 'ding', v: 0.45});
  return out;
};

export const Deck: React.FC<DeckProps> = (p) => {
  const T = themeFor(p.style, p.colors, p.font);
  const cues = p.sfx ? p.scenes.flatMap((s) => cuesFor(s, themeFor(s.style ?? p.style, p.colors, p.font))) : [];
  return (
    <AbsoluteFill style={{background: '#070b18', fontSynthesis: 'none'}}>
      {p.scenes.map((s, i) => (
        <Sequence key={i} from={s.from} durationInFrames={Math.max(1, s.duration)} name={`${i + 1} ${s.kind}`}>
          <SceneView s={s} style={s.style ?? p.style} colors={p.colors} font={p.font} card={p.partCard !== false && !!s.chapter && !p.vertical} />
        </Sequence>
      ))}
      {p.partCard !== false && !p.vertical ? <PartCard scenes={p.scenes} T={T} colors={p.colors} font={p.font} style={p.style} /> : null}
      {p.showCaptions ? (p.vertical ? <ShortCaptions words={p.words} /> : <BoxCaptions cues={p.cues?.length ? p.cues : cuesFromWords(p.words)} />) : null}
      {p.hook ? <Sequence durationInFrames={p.durationInFrames}><Hook text={p.hook} T={T} /></Sequence> : null}
      {p.handle ? <div style={{position: 'absolute', right: 34, top: 26, fontFamily: T.font.mono, fontSize: 22, color: T.name === 'sketch' ? '#6b7280' : 'rgba(255,255,255,0.5)'}}>{p.handle}</div> : null}
      {p.voice ? (p.voiceCuts?.length
        // the voice in pieces: a screen part that runs longer than what you say gets a pause in the voice
        ? p.voiceCuts.map(([v, a0, a1], i) => (
          <Sequence key={`v${i}`} from={v} durationInFrames={Math.max(1, a1 - a0)} layout="none">
            <Audio src={staticFile(p.voice!)} trimBefore={a0} trimAfter={a1} />
          </Sequence>
        ))
        : <Audio src={staticFile(p.voice)} />) : null}
      {p.music ? (
        <Audio src={staticFile(p.music.src)} loop volume={(f) => {
          const talk = p.speaking.some(([a, b]) => f >= a - 6 && f <= b + 10);
          return p.music!.volume * (talk ? 0.4 : 1) * interpolate(f, [p.durationInFrames - 45, p.durationInFrames], [1, 0], clamp);
        }} />
      ) : null}
      {cues.map((c, i) => (
        <Sequence key={`s${i}`} from={Math.max(0, Math.round(c.at))} durationInFrames={45} layout="none">
          <Audio src={staticFile(`sfx/${c.name}.wav`)} volume={c.v * p.sfxVolume} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
