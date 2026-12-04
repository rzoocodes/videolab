// The scene library: one layout per scene kind, drawn with a Theme (neon / sketch). Frames are relative to the
// scene start; s.at[i] = frame where item i appears (its word is spoken). Stage = 1920x1080.
import React from 'react';
import {AbsoluteFill, Freeze, OffthreadVideo, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import type {DeckScene} from './types';
import {Theme, clamp, ramp} from './themes';

export type LP = {s: DeckScene; T: Theme};
const at = (s: DeckScene, i: number, fallback: number) => s.at[i] ?? fallback;
const ease = (p: number) => (1 - Math.cos(Math.min(1, Math.max(0, p)) * Math.PI)) / 2;

const Headline: React.FC<LP & {y?: number}> = ({s, T, y = 150}) =>
  s.headline ? <T.Text at={4} x={960} y={y} size={78} font="title">{s.headline}</T.Text> : null;

const Inner: React.FC<{T: Theme; title: string; sub?: string | null; color?: string; size?: number}> = ({T, title, sub, color, size = 54}) => (
  <>
    <div style={{fontFamily: T.font.head, fontWeight: 900, fontSize: size, color: T.colors.ink, textAlign: 'center', lineHeight: 1.05, padding: '0 14px'}}>{title}</div>
    {sub ? <div style={{fontFamily: T.font.mono, fontWeight: 600, fontSize: size * 0.52, color: color ?? T.colors.muted, textAlign: 'center'}}>{sub}</div> : null}
  </>
);

// ------------------------------------------------------------------ title
export const Title: React.FC<LP> = ({s, T}) => {
  const t = s.headline ?? '';
  const size = t.length > 22 ? 120 : 170;
  const half = Math.min(820, t.length * size * 0.27);
  return (
    <>
      <T.Text at={at(s, 0, 4)} x={960} y={460} size={size} font="title" color={T.colors.ink}>{t}</T.Text>
      <T.Underline at={at(s, 0, 4) + 14} x1={960 - half} x2={960 + half} y={575} />
      {s.subtitle ? <T.Text at={at(s, 1, 30)} x={960} y={670} size={56} color={T.colors.a} font="body">{s.subtitle}</T.Text> : null}
    </>
  );
};

// ------------------------------------------------------------------ versus: works here ✓ / fails there ✗
export const Versus: React.FC<LP> = ({s, T}) => {
  const f = useCurrentFrame();
  const a0 = at(s, 0, 6), a1 = at(s, 1, 40);
  const shake = f > a1 + 4 && f < a1 + 18 ? Math.sin(f * 2.2) * 9 : 0;
  return (
    <AbsoluteFill style={{transform: `translateX(${shake}px)`}}>
      <Headline s={s} T={T} />
      <T.Box at={a0} x={560} y={500} w={420} h={290} color={T.colors.a}><div style={{height: 130}} /></T.Box>
      <T.Mark at={a0 + 10} x={560} y={470} ok size={150} />
      <T.Text at={a0 + 4} x={560} y={720} size={58} color={T.colors.a}>{s.left ?? 'Mera laptop'}</T.Text>
      <T.Text at={a1 - 8} x={960} y={500} size={100} font="title" color={T.colors.c}>vs</T.Text>
      <T.Box at={a1} x={1360} y={500} w={420} h={290} color={T.colors.b}><div style={{height: 130}} /></T.Box>
      <T.Mark at={a1 + 10} x={1360} y={470} ok={false} size={150} />
      <T.Text at={a1 + 4} x={1360} y={720} size={58} color={T.colors.b}>{s.right ?? 'Server'}</T.Text>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ analogy: concept = like (travels through places)
/** where the analogy object is (stage x + hop height): it hops from place to place as each place is said */
export const analogyX = (s: DeckScene, f: number) => {
  const n = Math.min(3, (s.places ?? []).length);
  const a0 = at(s, 0, 6);
  const pAt = Array.from({length: n}, (_, i) => at(s, 1 + i, a0 + 30 + i * 30));
  const xs = pAt.map((_, i) => (n === 1 ? 960 : 360 + (i * 1200) / (n - 1)));
  let x = xs[0] ?? 960, hop = 0;
  for (let i = 1; i < n; i++) {
    const p = ramp(f, pAt[i] - 16, pAt[i] + 6);
    if (p > 0) { x = xs[i - 1] + (xs[i] - xs[i - 1]) * ease(p); hop = Math.sin(p * Math.PI) * 80; }
  }
  return {x, hop, xs, pAt, a0};
};

export const Analogy: React.FC<LP> = ({s, T}) => {
  const f = useCurrentFrame();
  const places = (s.places ?? []).slice(0, 3);
  const n = places.length;
  const {x, hop, xs, pAt, a0} = analogyX(s, f);
  const resAt = at(s, 1 + n, (pAt[n - 1] ?? a0) + 30);
  return (
    <>
      <T.Text at={a0} x={960} y={170} size={92} font="title">{`${s.concept ?? ''} = ${s.like ?? ''}`}</T.Text>
      {n ? (
        <>
          {places.map((p, i) => (
            <React.Fragment key={p}>
              <T.Box at={pAt[i] - 10} x={xs[i]} y={760} w={320} h={26} color={T.colors.muted} fill />
              <T.Text at={pAt[i] - 6} x={xs[i]} y={830} size={50} color={T.colors.a}>{p}</T.Text>
            </React.Fragment>
          ))}
          <div style={{position: 'absolute', inset: 0, transform: `translate(${x - (xs[0] ?? 960)}px, ${-hop}px)`}}>
            <T.Box at={a0 + 10} x={xs[0] ?? 960} y={600} w={260} h={220} color={T.colors.c} fill>
              <Inner T={T} title={s.like ?? ''} size={44} />
            </T.Box>
          </div>
        </>
      ) : (
        <T.Box at={a0 + 10} x={960} y={540} w={620} h={360} color={T.colors.c} fill><Inner T={T} title={s.like ?? ''} size={90} /></T.Box>
      )}
      {s.result ? (
        <>
          <T.Mark at={resAt} x={n ? 1660 : 1380} y={n ? 420 : 380} ok size={130} />
          <T.Text at={resAt + 4} x={960} y={n ? 300 : 860} size={58} color={T.colors.good}>{s.result}</T.Text>
        </>
      ) : null}
    </>
  );
};

// ------------------------------------------------------------------ pack: center + items get packed into a box
export const Pack: React.FC<LP> = ({s, T}) => {
  const f = useCurrentFrame();
  const items = (s.items ?? []).slice(0, 8);
  const a0 = at(s, 0, 6);
  const boxAt = at(s, 1 + items.length, s.duration * 0.7);
  const packP = T.name === 'neon' ? ease(ramp(f, boxAt - 10, boxAt + 14)) : 0;
  return (
    <>
      <T.Box at={boxAt} x={960} y={520} w={1180 - 260 * packP} h={600 - 120 * packP} color={T.colors.a} fill={T.name === 'neon'} />
      <T.Box at={a0} x={960} y={520} w={300} h={170} color={T.colors.b} fill><Inner T={T} title={s.center ?? 'app'} size={56} /></T.Box>
      {items.map((it, i) => {
        const ang = (i / items.length) * Math.PI * 2 - Math.PI / 2 + (T.name === 'neon' ? f / 120 : 0);
        const rx = 440 - 150 * packP, ry = 210 - 60 * packP;
        return <T.Pill key={it} at={at(s, 1 + i, a0 + 20 + i * 12)} x={960 + Math.cos(ang) * rx} y={520 + Math.sin(ang) * ry} color={i % 2 ? T.colors.b : T.colors.c} size={34}>{it}</T.Pill>;
      })}
      {s.box ? <T.Text at={boxAt + 10} x={960} y={140} size={110} font="title" color={T.colors.a}>{s.box}</T.Text> : null}
    </>
  );
};

// ------------------------------------------------------------------ flow: A -> B -> C
export const Flow: React.FC<LP> = ({s, T}) => {
  const nodes = (s.nodes ?? []).slice(0, 5);
  const n = nodes.length;
  const w = Math.min(380, 1560 / n - 70);
  const xs = nodes.map((_, i) => 180 + w / 2 + (i * (1560 - w)) / Math.max(1, n - 1));
  const cols = [T.colors.c, T.colors.b, T.colors.a, T.colors.good, T.colors.bad];
  return (
    <>
      <Headline s={s} T={T} y={200} />
      {nodes.map((nd, i) => {
        const a = at(s, i, 10 + i * 30);
        return (
          <React.Fragment key={i}>
            {i ? <T.Arrow at={a} x1={xs[i - 1] + w / 2 + 14} y1={560} x2={xs[i] - w / 2 - 14} y2={560} color={cols[i % 5]} /> : null}
            <T.Box at={a} x={xs[i]} y={560} w={w} h={250} color={cols[i % 5]} round={T.name === 'sketch' && i % 2 === 1}>
              <Inner T={T} title={nd.label} sub={nd.sub} color={cols[i % 5]} size={n > 3 ? 44 : 54} />
            </T.Box>
          </React.Fragment>
        );
      })}
    </>
  );
};

// ------------------------------------------------------------------ code: typed line by line, notes on the right
const tokColor = (T: Theme, w: string, k: number) => (T.name === 'sketch' ? T.colors.ink : k === 0 ? T.colors.b : /^["'[]/.test(w) ? T.colors.good : /\d/.test(w) ? T.colors.c : '#e2e8f0');
export const Code: React.FC<LP> = ({s, T}) => {
  const f = useCurrentFrame();
  const lines = (s.code?.lines ?? []).slice(0, 10);
  const notes = s.code?.notes ?? [];
  const lh = lines.length > 7 ? 70 : 86, size = lines.length > 7 ? 34 : 40;
  const top = 540 - (lines.length * lh) / 2 + 30;
  const ats = lines.map((_, i) => at(s, i, 12 + (i * s.duration * 0.7) / lines.length));
  const cur = ats.reduce((a, t, i) => (f >= t ? i : a), -1);
  const neon = T.name === 'neon';
  const win = ramp(f, 0, 14);
  return (
    <>
      <div style={{position: 'absolute', left: 150, top: top - 140, width: 1150, height: lines.length * lh + 190, borderRadius: neon ? 26 : 2,
        background: neon ? '#0b1224' : '#fef9c3', border: neon ? '2px solid #1e293b' : 'none', boxShadow: neon ? `0 40px 90px #000a, 0 0 80px ${T.colors.a}22` : '0 18px 40px rgba(0,0,0,0.18)',
        transform: neon ? `perspective(1600px) rotateX(${(1 - win) * 25}deg)` : `rotate(-1.2deg) translateY(${(1 - win) * 900}px)`, opacity: neon ? win : 1}}>
        <div style={{display: 'flex', gap: 12, alignItems: 'center', padding: '22px 28px'}}>
          {neon ? ['#f87171', '#facc15', '#4ade80'].map((c) => <div key={c} style={{width: 18, height: 18, borderRadius: 9, background: c}} />) : null}
          <div style={{fontFamily: T.font[neon ? 'mono' : 'title'], fontSize: neon ? 26 : 44, color: neon ? T.colors.muted : T.colors.a, marginLeft: 12}}>{s.code?.file ?? s.headline ?? 'code'}</div>
        </div>
      </div>
      {lines.map((l, i) => {
        const typed = Math.floor(interpolate(f, [ats[i], ats[i] + Math.min(20, l.length)], [0, l.length], clamp));
        const y = top + i * lh;
        return (
          <React.Fragment key={i}>
            {neon && i === cur ? <div style={{position: 'absolute', left: 150, top: y - lh / 2, width: 1150, height: lh, background: `${T.colors.a}18`, borderLeft: `6px solid ${T.colors.a}`}} /> : null}
            {f >= ats[i] ? (
              <div style={{position: 'absolute', left: 190, top: y, transform: 'translateY(-50%)', fontFamily: neon ? T.font.mono : T.font.head, fontWeight: 700, fontSize: neon ? size : size + 6, whiteSpace: 'pre'}}>
                {neon ? <span style={{color: '#475569', fontSize: size * 0.6, marginRight: 26}}>{i + 1}</span> : null}
                {l.slice(0, typed).split(' ').map((w, k) => <span key={k} style={{color: tokColor(T, w, k)}}>{w} </span>)}
              </div>
            ) : null}
            {notes[i] ? (
              <>
                <T.Arrow at={ats[i] + 12} x1={1560} y1={y} x2={1330} y2={y} color={T.colors.c} />
                <T.Text at={ats[i] + 14} x={1580} y={y} size={46} center={false} color={T.colors.c}>{notes[i] as string}</T.Text>
              </>
            ) : null}
          </React.Fragment>
        );
      })}
    </>
  );
};

// ------------------------------------------------------------------ terminal
export const Terminal: React.FC<LP> = ({s, T}) => {
  const f = useCurrentFrame();
  const lines = (s.terminal ?? []).slice(0, 5);
  const neon = T.name === 'neon';
  let y = 300;
  return (
    <>
      <Headline s={s} T={T} y={140} />
      <div style={{position: 'absolute', left: 260, top: 230, width: 1400, height: 640, borderRadius: neon ? 24 : 4, background: neon ? '#05080f' : '#1f2937',
        border: neon ? `2px solid ${T.colors.a}55` : 'none', boxShadow: neon ? `0 0 70px ${T.colors.a}22` : '0 18px 40px rgba(0,0,0,0.25)', opacity: ramp(f, 0, 10)}} />
      {lines.map((l, i) => {
        const a = at(s, i, 14 + i * 40);
        const typed = Math.floor(interpolate(f, [a, a + Math.min(24, l.cmd.length)], [0, l.cmd.length], clamp));
        const y0 = y;
        y += l.output ? 150 : 90;
        return f >= a ? (
          <div key={i} style={{position: 'absolute', left: 310, top: y0, fontFamily: neon ? T.font.mono : 'monospace', fontWeight: 700, fontSize: 40, whiteSpace: 'pre'}}>
            <span style={{color: '#4ade80'}}>$ </span><span style={{color: '#f8fafc'}}>{l.cmd.slice(0, typed)}</span>
            {l.output && f > a + l.cmd.length * 0.8 + 6 ? <div style={{color: '#94a3b8', fontWeight: 500, fontSize: 34, marginTop: 12}}>{l.output}</div> : null}
          </div>
        ) : null;
      })}
    </>
  );
};

// ------------------------------------------------------------------ compare
export const Compare: React.FC<LP> = ({s, T}) => {
  const c = s.compare;
  if (!c) return null;
  const rows = c.rows.slice(0, 4);
  return (
    <>
      <Headline s={s} T={T} y={130} />
      <T.Box at={at(s, 0, 6)} x={560} y={290} w={620} h={120} color={T.colors.b} fill><Inner T={T} title={c.left} size={56} /></T.Box>
      <T.Box at={at(s, 1, 20)} x={1360} y={290} w={620} h={120} color={T.colors.a} fill><Inner T={T} title={c.right} size={56} /></T.Box>
      <T.Text at={at(s, 1, 20) - 4} x={960} y={290} size={60} font="title" color={T.colors.c}>vs</T.Text>
      {rows.map((r, i) => {
        const a = at(s, 2 + i, 40 + i * 30);
        return (
          <React.Fragment key={i}>
            <T.Text at={a} x={560} y={460 + i * 115} size={52} color={T.colors.ink}>{r.left}</T.Text>
            <T.Text at={a + 6} x={1360} y={460 + i * 115} size={52} color={T.colors.ink}>{r.right}</T.Text>
          </React.Fragment>
        );
      })}
    </>
  );
};

// ------------------------------------------------------------------ stat (counts up)
export const Stat: React.FC<LP> = ({s, T}) => {
  const f = useCurrentFrame();
  const st = s.stat;
  if (!st) return null;
  const a = at(s, 0, 6);
  const v = st.value * ease(ramp(f, a, a + 36));
  const txt = `${st.prefix ?? ''}${Number.isInteger(st.value) ? Math.round(v).toLocaleString('en-IN') : v.toFixed(1)}${st.suffix ?? ''}`;
  return (
    <>
      <Headline s={s} T={T} y={170} />
      <div style={{position: 'absolute', left: 0, right: 0, top: 360, textAlign: 'center', fontFamily: T.font.title, fontWeight: 900, fontSize: 240, color: T.colors.a,
        opacity: ramp(f, a - 2, a + 6), textShadow: T.name === 'neon' ? `0 0 50px ${T.colors.a}66` : 'none'}}>{txt}</div>
      <T.Text at={a + 18} x={960} y={720} size={64}>{st.label}</T.Text>
    </>
  );
};

// ------------------------------------------------------------------ bullets / recap
export const Bullets: React.FC<LP> = ({s, T}) => {
  const items = (s.bullets ?? []).slice(0, 5);
  return (
    <>
      <Headline s={s} T={T} y={180} />
      {items.map((b, i) => {
        const a = at(s, i, 14 + i * 30);
        const y = 540 - ((items.length - 1) * 125) / 2 + i * 125;
        return (
          <React.Fragment key={i}>
            <T.Box at={a} x={520} y={y} w={84} h={84} color={[T.colors.a, T.colors.b, T.colors.c][i % 3]} fill round>
              <div style={{fontFamily: T.font.head, fontWeight: 900, fontSize: 44, color: T.colors.ink}}>{i + 1}</div>
            </T.Box>
            <T.Text at={a + 4} x={600} y={y} size={64} center={false}>{b}</T.Text>
          </React.Fragment>
        );
      })}
    </>
  );
};

// ------------------------------------------------------------------ keyword
export const Keyword: React.FC<LP> = ({s, T}) => {
  const k = s.keyword?.text ?? s.headline ?? '';
  const half = Math.min(700, k.length * 42);
  return (
    <>
      <T.Text at={at(s, 0, 6)} x={960} y={470} size={k.length > 16 ? 120 : 160} font="title" color={T.colors.a}>{k}</T.Text>
      <T.Underline at={at(s, 0, 6) + 12} x1={960 - half} x2={960 + half} y={580} color={T.colors.b} />
      {s.keyword?.sub ? <T.Text at={at(s, 1, 30)} x={960} y={680} size={56} color={T.colors.muted} font="body" maxW={1500}>{s.keyword.sub}</T.Text> : null}
    </>
  );
};

// ------------------------------------------------------------------ your screen recording
export const Clip: React.FC<LP> = ({s, T}) => (
  <>
    <Headline s={s} T={T} y={110} />
    {s.clip ? (
      <div style={{position: 'absolute', left: 210, top: 200, width: 1500, height: 844, borderRadius: 20, overflow: 'hidden', boxShadow: '0 30px 80px rgba(0,0,0,0.5)'}}>
        <OffthreadVideo src={staticFile(s.clip.src)} playbackRate={s.clip.rate} muted style={{width: '100%', height: '100%', objectFit: 'cover'}} />
      </div>
    ) : null}
  </>
);

// ------------------------------------------------------------------ screen: your screen video, wrapped in a floating window
/** where the window goes: centred, or on the left when the part card takes the top-right corner */
export const screenBox = (s: DeckScene, card: boolean) => {
  const head = s.headline ? 120 : 0;
  const area = card ? {x: 56, y: 70 + head, w: 1380, h: 940 - head} : {x: 140, y: 80 + head, w: 1640, h: 900 - head};
  const bar = 44;
  const ar = (s.screen?.w && s.screen?.h) ? s.screen.w / s.screen.h : 16 / 10;
  let w = area.w, h = w / ar + bar;
  if (h > area.h) { h = area.h; w = (h - bar) * ar; }
  return {x: area.x + (area.w - w) / 2, y: area.y + (area.h - h) / 2, w, h, bar};
};

export const Screen: React.FC<LP & {card?: boolean}> = ({s, T, card = false}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const light = T.name === 'sketch' || s.screen?.bg === 'pastel';
  const box = screenBox(s, card);
  const inP = spring({frame: f - 2, fps, config: {damping: 16, stiffness: 120}});
  const sc = s.screen;
  const rate = sc?.rate ?? 1;
  const playFrames = sc?.len ? Math.floor((sc.len / rate) * fps) : Infinity;
  const drift = interpolate(f, [0, s.duration], [1, 1.012], clamp);
  const frameBg = light ? '#ffffff' : '#161c2c';
  return (
    <>
      {s.headline ? (
        <div style={{position: 'absolute', left: box.x, width: box.w, top: box.y - 104, textAlign: 'center', fontFamily: T.font.head, fontWeight: 800, fontSize: 60,
          color: light ? '#1f2937' : T.colors.ink, opacity: interpolate(f, [at(s, 0, 4), at(s, 0, 4) + 10], [0, 1], clamp)}}>{s.headline}</div>
      ) : null}
      <div style={{position: 'absolute', left: box.x, top: box.y, width: box.w, height: box.h, borderRadius: 18, overflow: 'hidden', background: frameBg,
        boxShadow: light ? '0 40px 90px rgba(30,40,80,0.22), 0 8px 24px rgba(30,40,80,0.12)' : '0 40px 100px rgba(0,0,0,0.6)',
        border: light ? '1px solid rgba(0,0,0,0.06)' : '1px solid rgba(255,255,255,0.10)',
        opacity: inP, transform: `translateY(${(1 - inP) * 50}px) scale(${(0.94 + 0.06 * inP) * drift})`, transformOrigin: '50% 50%'}}>
        <div style={{height: box.bar, display: 'flex', alignItems: 'center', gap: 9, padding: '0 18px', background: light ? '#f4f5f7' : '#1d2436',
          borderBottom: light ? '1px solid rgba(0,0,0,0.06)' : '1px solid rgba(255,255,255,0.06)'}}>
          {['#ff5f57', '#febc2e', '#28c840'].map((c) => <span key={c} style={{width: 14, height: 14, borderRadius: 7, background: c}} />)}
        </div>
        <div style={{position: 'absolute', left: 0, top: box.bar, right: 0, bottom: 0, background: light ? '#fff' : '#0b0f1a'}}>
          {sc?.src ? (
            <Freeze frame={Math.max(0, playFrames - 1)} active={f >= playFrames}>
              <OffthreadVideo src={staticFile(sc.src)} trimBefore={Math.round((sc.start ?? 0) * fps)} playbackRate={rate}
                muted={!sc.volume || f >= playFrames} volume={sc.volume || 0} style={{width: '100%', height: '100%', objectFit: 'contain'}} />
            </Freeze>
          ) : (
            <div style={{position: 'absolute', inset: 24, border: `3px dashed ${light ? '#cbd5e1' : 'rgba(255,255,255,0.25)'}`, borderRadius: 12, display: 'flex',
              alignItems: 'center', justifyContent: 'center', fontFamily: T.font.head, fontSize: 44, fontWeight: 700, color: light ? '#94a3b8' : 'rgba(255,255,255,0.5)'}}>
              Your screen video goes here
            </div>
          )}
        </div>
      </div>
    </>
  );
};

/** soft pastel gradient (mint / peach / lavender) behind a screen part */
export const Pastel: React.FC = () => {
  const f = useCurrentFrame();
  const m = Math.sin(f / 90) * 4;
  return (
    <AbsoluteFill style={{background: '#f6f5f2'}}>
      <AbsoluteFill style={{filter: 'blur(90px)'}}>
        <div style={{position: 'absolute', left: `${-8 + m}%`, top: '-15%', width: '60%', height: '70%', borderRadius: '50%', background: '#cdeedd'}} />
        <div style={{position: 'absolute', right: `${-10 - m}%`, top: '-10%', width: '55%', height: '60%', borderRadius: '50%', background: '#dcdcf7'}} />
        <div style={{position: 'absolute', left: '-5%', bottom: `${-20 + m}%`, width: '55%', height: '60%', borderRadius: '50%', background: '#fbe7c6'}} />
        <div style={{position: 'absolute', right: '-5%', bottom: '-25%', width: '60%', height: '65%', borderRadius: '50%', background: '#f8d6d6'}} />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export const LAYOUTS: Record<DeckScene['kind'], React.FC<LP>> = {
  screen: Screen, title: Title, versus: Versus, analogy: Analogy, pack: Pack, flow: Flow, code: Code, terminal: Terminal,
  compare: Compare, stat: Stat, bullets: Bullets, keyword: Keyword, clip: Clip,
};
