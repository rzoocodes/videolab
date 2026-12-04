import React from 'react';
import {Easing, OffthreadVideo, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {BODY, HEAD, MONO, Window, revealAt, useIn, useU} from './theme';
import type {TechScene} from './types';

type P = {scene: TechScene; accent: string; accent2: string; duration: number};

// ------------------------------------------------------------------ code
const KEYWORDS = new Set(
  ('const let var function return if else for while class import from export default async await new try catch ' +
    'def print in not and or None True False self lambda yield with as pass raise elif public private static void int ' +
    'string bool true false null undefined this extends implements interface type struct func go package fn mut use ' +
    'FROM RUN COPY CMD WORKDIR EXPOSE ENV ENTRYPOINT SELECT WHERE INSERT UPDATE DELETE JOIN ON GROUP BY ORDER LIMIT')
    .split(' '),
);
const TOKEN = /(\/\/.*$|#.*$|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`[^`]*`|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b|\s+|.)/gm;

const colorFor = (tok: string, next: string, lang: string) => {
  if (/^(\/\/|#)/.test(tok) && !(lang === 'dockerfile' && /^#\s*syntax/.test(tok))) return '#6b7896';
  if (/^["'`]/.test(tok)) return '#a5e3a0';
  if (/^\d/.test(tok)) return '#f7b267';
  if (KEYWORDS.has(tok)) return '#c792ea';
  if (/^[A-Za-z_]/.test(tok) && next.trimStart().startsWith('(')) return '#82aaff';
  if (/^[A-Z]/.test(tok)) return '#ffcb6b';
  return '#d6deeb';
};

const Highlighted: React.FC<{line: string; lang: string}> = ({line, lang}) => {
  const toks = line.match(TOKEN) ?? [];
  return (
    <>
      {toks.map((t, i) => (
        <span key={i} style={{color: colorFor(t, toks.slice(i + 1).join(''), lang)}}>
          {t}
        </span>
      ))}
    </>
  );
};

export const CodeScene: React.FC<P> = ({scene, accent, duration}) => {
  const frame = useCurrentFrame();
  const {u, vertical, width, height} = useU();
  const code = scene.code!;
  const lines = code.text.replace(/\t/g, '  ').split('\n');
  const total = code.text.length;
  const typeEnd = Math.min(duration * 0.55, 12 + total * 0.9);
  const shown = Math.floor(interpolate(frame, [8, typeEnd], [0, total], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}));
  const longest = Math.max(...lines.map((l) => l.length), 20);
  const boxW = vertical ? width * 0.92 : width * 0.7;
  const fs = Math.min(3 * u, (boxW - 8 * u) / (longest * 0.62), (height * (vertical ? 0.42 : 0.6)) / (lines.length * 1.55));
  const hl = interpolate(frame, [typeEnd, typeEnd + 12], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  let used = 0;
  const s = useIn(0);
  return (
    <div style={{transform: `scale(${0.94 + 0.06 * s})`, opacity: s}}>
      <Window title={code.file ?? code.lang} width={boxW} accent={accent}>
        <div style={{padding: `${2 * u}px ${2.4 * u}px`, fontFamily: MONO, fontSize: fs, lineHeight: 1.55, whiteSpace: 'pre'}}>
          {lines.map((l, i) => {
            const start = used;
            used += l.length + 1;
            const visible = l.slice(0, Math.max(0, shown - start));
            const isHl = code.highlight.includes(i + 1);
            const typing = shown >= start && shown < start + l.length + 1;
            return (
              <div
                key={i}
                style={{
                  display: 'flex',
                  background: isHl ? `rgba(255,255,255,${0.07 * hl})` : 'transparent',
                  boxShadow: isHl ? `inset ${0.4 * u * hl}px 0 0 ${accent}` : 'none',
                  opacity: isHl || hl === 0 ? 1 : 1 - 0.45 * hl * (code.highlight.length ? 1 : 0),
                }}
              >
                <span style={{color: '#3d4763', width: 3 * fs, textAlign: 'right', marginRight: 1.4 * fs, flexShrink: 0}}>{i + 1}</span>
                <span>
                  <Highlighted line={visible} lang={code.lang} />
                  {typing && Math.floor(frame / 8) % 2 === 0 ? <span style={{background: accent, color: accent}}>▍</span> : null}
                </span>
              </div>
            );
          })}
        </div>
      </Window>
    </div>
  );
};

// ------------------------------------------------------------------ terminal
export const TerminalScene: React.FC<P> = ({scene, accent, duration}) => {
  const frame = useCurrentFrame();
  const {u, vertical, width} = useU();
  const lines = scene.terminal!.lines;
  const per = Math.max(20, (duration * 0.8) / Math.max(1, lines.length));
  const s = useIn(0);
  return (
    <div style={{opacity: s, transform: `translateY(${(1 - s) * 30}px)`}}>
      <Window title="terminal" width={vertical ? width * 0.92 : width * 0.72} accent={accent}>
        <div style={{padding: `${2 * u}px ${2.4 * u}px`, fontFamily: MONO, fontSize: (vertical ? 3.4 : 3.1) * u, lineHeight: 1.6, color: '#d6deeb', minHeight: 20 * u}}>
          {lines.map((l, i) => {
            const t0 = 6 + i * per;
            if (frame < t0) return null;
            const typed = Math.floor(interpolate(frame, [t0, t0 + Math.min(per * 0.5, l.cmd.length * 1.3 + 4)], [0, l.cmd.length], {extrapolateRight: 'clamp'}));
            const outAt = t0 + Math.min(per * 0.5, l.cmd.length * 1.3 + 4) + 6;
            return (
              <div key={i} style={{marginBottom: 1 * u}}>
                <span style={{color: accent}}>❯ </span>
                <span>{l.cmd.slice(0, typed)}</span>
                {typed < l.cmd.length && Math.floor(frame / 8) % 2 === 0 ? <span style={{color: accent}}>▍</span> : null}
                {l.output && frame >= outAt ? (
                  <div style={{color: '#8b95ad', whiteSpace: 'pre-wrap', opacity: interpolate(frame, [outAt, outAt + 8], [0, 1], {extrapolateRight: 'clamp'})}}>{l.output}</div>
                ) : null}
              </div>
            );
          })}
        </div>
      </Window>
    </div>
  );
};

// ------------------------------------------------------------------ diagram
export const DiagramScene: React.FC<P> = ({scene, accent, accent2, duration}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {u, vertical} = useU();
  const nodes = scene.diagram!.nodes;
  const n = nodes.length;
  const box = vertical ? 30 * u : Math.min(32 * u, (160 * u) / n);
  const gap = vertical ? 5 * u : Math.max(3 * u, Math.min(9 * u, (175 * u - n * box) / Math.max(1, n - 1)));
  return (
    <div style={{display: 'flex', flexDirection: vertical ? 'column' : 'row', alignItems: 'center'}}>
      {nodes.map((node, i) => {
        const at = revealAt(i, n, duration);
        const s = spring({frame: frame - at, fps, config: {damping: 13}});
        const arrow = interpolate(frame, [at - 10, at], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
        const active = frame >= at && (i === n - 1 || frame < revealAt(i + 1, n, duration));
        return (
          <React.Fragment key={i}>
            {i > 0 ? (
              <div style={{width: vertical ? 0.5 * u : gap, height: vertical ? gap : 0.5 * u, position: 'relative'}}>
                <div
                  style={{
                    position: 'absolute',
                    left: 0,
                    top: 0,
                    width: vertical ? '100%' : `${arrow * 100}%`,
                    height: vertical ? `${arrow * 100}%` : '100%',
                    background: `linear-gradient(${vertical ? '180deg' : '90deg'}, ${accent}, ${accent2})`,
                    borderRadius: u,
                  }}
                />
              </div>
            ) : null}
            <div
              style={{
                width: box,
                padding: `${2.2 * u}px ${1.2 * u}px`,
                borderRadius: 2 * u,
                background: 'rgba(16,22,40,0.92)',
                border: `2px solid ${active ? accent : 'rgba(255,255,255,0.1)'}`,
                boxShadow: active ? `0 0 ${4 * u}px ${accent}66` : `0 ${2 * u}px ${5 * u}px rgba(0,0,0,0.5)`,
                textAlign: 'center',
                transform: `scale(${s})`,
                opacity: s,
              }}
            >
              {node.icon ? <div style={{fontSize: (vertical ? 9 : 9.5) * u, lineHeight: 1.1}}>{node.icon}</div> : null}
              <div style={{fontFamily: HEAD, fontWeight: 700, fontSize: (vertical ? 4.4 : 3.6) * u, color: '#eef2ff', marginTop: u, lineHeight: 1.15}}>{node.label}</div>
            </div>
          </React.Fragment>
        );
      })}
    </div>
  );
};

// ------------------------------------------------------------------ bullets
export const BulletsScene: React.FC<P> = ({scene, accent, duration}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {u, vertical, width} = useU();
  const items = scene.bullets!;
  return (
    <div style={{width: vertical ? width * 0.86 : width * 0.7}}>
      {items.map((b, i) => {
        const at = revealAt(i, items.length, duration);
        const s = spring({frame: frame - at, fps, config: {damping: 200}, durationInFrames: 20});
        const current = frame >= at && (i === items.length - 1 || frame < revealAt(i + 1, items.length, duration));
        return (
          <div
            key={i}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 2.2 * u,
              marginBottom: 2.2 * u,
              opacity: s * (current ? 1 : 0.6),
              transform: `translateX(${(1 - s) * -40}px)`,
            }}
          >
            <div
              style={{
                width: 6.5 * u,
                height: 6.5 * u,
                borderRadius: 1.2 * u,
                flexShrink: 0,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                background: current ? accent : 'rgba(255,255,255,0.08)',
                color: current ? '#071019' : '#aab4cc',
                fontFamily: HEAD,
                fontWeight: 700,
                fontSize: 3.2 * u,
              }}
            >
              {i + 1}
            </div>
            <div style={{fontFamily: BODY, fontWeight: 700, fontSize: (vertical ? 4.4 : 4.4) * u, color: '#eef2ff', lineHeight: 1.25}}>{b}</div>
          </div>
        );
      })}
    </div>
  );
};

// ------------------------------------------------------------------ compare
export const CompareScene: React.FC<P> = ({scene, accent, accent2, duration}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {u, vertical, width} = useU();
  const c = scene.compare!;
  const col = (title: string, rows: string[], color: string, side: number) => {
    const s = spring({frame: frame - 4 - side * 8, fps, config: {damping: 200}});
    return (
      <div
        style={{
          flex: 1,
          borderRadius: 2 * u,
          background: 'rgba(16,22,40,0.92)',
          border: `2px solid ${color}55`,
          padding: `${2.4 * u}px ${2.4 * u}px`,
          opacity: s,
          transform: `translateY(${(1 - s) * 40}px)`,
        }}
      >
        <div style={{fontFamily: HEAD, fontWeight: 700, fontSize: (vertical ? 5 : 5) * u, color, marginBottom: 2 * u, textAlign: 'center'}}>{title}</div>
        {rows.map((r, i) => {
          const at = revealAt(i, rows.length, duration) + 10;
          const o = interpolate(frame, [at, at + 10], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
          return (
            <div key={i} style={{fontFamily: BODY, fontWeight: 700, fontSize: (vertical ? 3.6 : 3.4) * u, color: '#dfe6f5', padding: `${1.4 * u}px 0`, borderTop: i ? '1px solid rgba(255,255,255,0.07)' : 'none', opacity: o, textAlign: 'center'}}>
              {r}
            </div>
          );
        })}
      </div>
    );
  };
  return (
    <div style={{display: 'flex', flexDirection: vertical ? 'column' : 'row', gap: 3 * u, width: vertical ? width * 0.88 : width * 0.8, alignItems: 'stretch'}}>
      {col(c.left, c.rows.map((r) => r.left), accent, 0)}
      <div style={{alignSelf: 'center', fontFamily: HEAD, fontWeight: 700, fontSize: 4 * u, color: '#5d6886'}}>vs</div>
      {col(c.right, c.rows.map((r) => r.right), accent2, 1)}
    </div>
  );
};

// ------------------------------------------------------------------ stat / keyword / title / clip
export const StatScene: React.FC<P> = ({scene, accent}) => {
  const frame = useCurrentFrame();
  const {u, vertical} = useU();
  const st = scene.stat!;
  const p = interpolate(frame, [6, 40], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const dec = Number.isInteger(st.value) ? 0 : 1;
  const s = useIn(30);
  return (
    <div style={{textAlign: 'center'}}>
      <div style={{fontFamily: HEAD, fontWeight: 700, fontSize: (vertical ? 22 : 16) * u, color: accent, textShadow: `0 0 ${5 * u}px ${accent}66`, lineHeight: 1}}>
        {st.prefix ?? ''}
        {(st.value * p).toLocaleString('en-IN', {minimumFractionDigits: dec, maximumFractionDigits: dec})}
        {st.suffix ?? ''}
      </div>
      <div style={{fontFamily: BODY, fontWeight: 700, fontSize: (vertical ? 4.6 : 3.4) * u, color: '#dfe6f5', marginTop: 2 * u, opacity: s}}>{st.label}</div>
    </div>
  );
};

export const KeywordScene: React.FC<P> = ({scene, accent, accent2}) => {
  const {u, vertical} = useU();
  const k = scene.keyword!;
  const e = useIn(0, 10);
  const t = useIn(8);
  const sub = useIn(20);
  return (
    <div style={{textAlign: 'center', padding: `0 ${6 * u}px`}}>
      {k.emoji ? <div style={{fontSize: (vertical ? 20 : 15) * u, transform: `scale(${e}) rotate(${(1 - e) * -20}deg)`, lineHeight: 1.1}}>{k.emoji}</div> : null}
      <div
        style={{
          fontFamily: HEAD,
          fontWeight: 700,
          fontSize: (vertical ? 10 : 8.5) * u,
          lineHeight: 1.05,
          backgroundImage: `linear-gradient(90deg, ${accent}, ${accent2})`,
          WebkitBackgroundClip: 'text',
          color: 'transparent',
          opacity: t,
          transform: `translateY(${(1 - t) * 30}px)`,
          marginTop: 2 * u,
        }}
      >
        {k.text}
      </div>
      {k.sub ? <div style={{fontFamily: BODY, fontWeight: 700, fontSize: (vertical ? 4.4 : 3.2) * u, color: '#c9d2e6', marginTop: 2.4 * u, opacity: sub}}>{k.sub}</div> : null}
    </div>
  );
};

export const TitleScene: React.FC<P> = ({scene, accent, accent2}) => {
  const frame = useCurrentFrame();
  const {u, vertical} = useU();
  const words = (scene.headline ?? '').split(/\s+/);
  const sub = useIn(10 + words.length * 3);
  return (
    <div style={{textAlign: 'center', padding: `0 ${7 * u}px`}}>
      <div style={{fontFamily: HEAD, fontWeight: 700, fontSize: (vertical ? 9.5 : 8) * u, lineHeight: 1.08, color: '#f4f7ff'}}>
        {words.map((w, i) => {
          const s = spring({frame: frame - i * 3, fps: 30, config: {damping: 14}});
          return (
            <span key={i} style={{display: 'inline-block', marginRight: '0.25em', opacity: s, transform: `translateY(${(1 - s) * 40}px)`, color: i === words.length - 1 ? accent : undefined}}>
              {w}
            </span>
          );
        })}
      </div>
      <div style={{height: 0.7 * u, width: 14 * u * sub, margin: `${2.4 * u}px auto`, borderRadius: u, background: `linear-gradient(90deg, ${accent}, ${accent2})`}} />
      {scene.subtitle ? <div style={{fontFamily: BODY, fontWeight: 700, fontSize: (vertical ? 4.4 : 3.2) * u, color: '#aab4cc', opacity: sub}}>{scene.subtitle}</div> : null}
    </div>
  );
};

export const ClipScene: React.FC<P> = ({scene, accent}) => {
  const {u, vertical, width, height} = useU();
  const s = useIn(0);
  const w = vertical ? width * 0.94 : width * 0.78;
  return (
    <div style={{opacity: s, transform: `scale(${0.95 + 0.05 * s})`}}>
      <Window title={scene.headline ?? null} width={w} accent={accent}>
        <OffthreadVideo src={staticFile(scene.clip!.src)} muted playbackRate={scene.clip!.rate} style={{width: '100%', display: 'block', maxHeight: height * (vertical ? 0.5 : 0.7), objectFit: 'contain', background: '#000'}} />
      </Window>
      <div style={{height: u}} />
    </div>
  );
};
