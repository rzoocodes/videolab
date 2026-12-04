import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig, Easing} from 'remotion';
import {serif, sans} from '../fonts';

const useUnit = () => {
  const {width, height} = useVideoConfig();
  return Math.min(width, height) / 100; // 1 unit = 1% of the short side
};

/** Thin accent line that grows from the centre. */
const Rule: React.FC<{accent: string; delay: number; width: number}> = ({accent, delay, width}) => {
  const frame = useCurrentFrame();
  const w = interpolate(frame - delay, [0, 25], [0, width], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  return <div style={{height: 3, width: w, backgroundColor: accent, margin: '0 auto', boxShadow: `0 0 12px ${accent}`}} />;
};

const fadeUp = (frame: number, fps: number, delay: number) => {
  const s = spring({frame: frame - delay, fps, config: {damping: 200}, durationInFrames: 30});
  return {opacity: s, transform: `translateY(${(1 - s) * 30}px)`};
};

/** Chapter / opening title: letter-spaced serif title that tightens while it fades in. */
export const TitleCard: React.FC<{headline: string; subtitle?: string | null; lang: string; accent: string}> = ({
  headline,
  subtitle,
  lang,
  accent,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const u = useUnit();
  const spacing = interpolate(frame, [0, 45], [0.35, 0.04], {extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const op = interpolate(frame, [0, 20], [0, 1], {extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', padding: `0 ${8 * u}px`}}>
      <div style={{textAlign: 'center'}}>
        <div
          style={{
            fontFamily: serif(lang),
            fontWeight: 800,
            fontSize: 9 * u,
            lineHeight: 1.1,
            color: '#f4efe6',
            letterSpacing: `${spacing}em`,
            opacity: op,
            textShadow: '0 4px 30px rgba(0,0,0,0.6)',
          }}
        >
          {headline}
        </div>
        <div style={{margin: `${2.5 * u}px 0`}}>
          <Rule accent={accent} delay={12} width={22 * u} />
        </div>
        {subtitle ? (
          <div
            style={{
              fontFamily: sans(lang),
              fontWeight: 600,
              fontSize: 2.6 * u,
              color: '#d9cfbf',
              letterSpacing: '0.25em',
              textTransform: 'uppercase',
              ...fadeUp(frame, fps, 20),
            }}
          >
            {subtitle}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

/** Big date / year reveal with a place line under it. */
export const DateCard: React.FC<{headline: string; subtitle?: string | null; lang: string; accent: string}> = ({
  headline,
  subtitle,
  lang,
  accent,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const u = useUnit();
  const s = spring({frame, fps, config: {damping: 18, mass: 0.8}});
  const blur = interpolate(frame, [0, 18], [12, 0], {extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center'}}>
      <div style={{textAlign: 'center'}}>
        <div
          style={{
            fontFamily: serif(lang),
            fontWeight: 800,
            fontSize: 20 * u,
            color: '#f4efe6',
            transform: `scale(${0.85 + 0.15 * s})`,
            opacity: s,
            filter: `blur(${blur}px)`,
            textShadow: `0 0 60px ${accent}55`,
          }}
        >
          {headline}
        </div>
        <Rule accent={accent} delay={10} width={18 * u} />
        {subtitle ? (
          <div
            style={{
              fontFamily: sans(lang),
              fontWeight: 600,
              fontSize: 3 * u,
              color: accent,
              marginTop: 2 * u,
              letterSpacing: '0.3em',
              textTransform: 'uppercase',
              ...fadeUp(frame, fps, 16),
            }}
          >
            {subtitle}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

/** Quote with large marks; words fade in one after another. */
export const QuoteCard: React.FC<{text: string; by?: string | null; lang: string; accent: string; duration: number}> = ({
  text,
  by,
  lang,
  accent,
  duration,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const u = useUnit();
  const words = text.split(/\s+/);
  const span = Math.max(20, Math.min(duration * 0.6, words.length * 4));
  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', padding: `0 ${10 * u}px`}}>
      <div style={{maxWidth: 140 * u, textAlign: 'center'}}>
        <div style={{fontFamily: serif(lang), fontSize: 18 * u, color: accent, lineHeight: 0.6, opacity: 0.9}}>“</div>
        <div style={{fontFamily: serif(lang), fontWeight: 600, fontSize: 5.2 * u, lineHeight: 1.35, color: '#f4efe6'}}>
          {words.map((w, i) => {
            const o = interpolate(frame, [(i / words.length) * span, (i / words.length) * span + 8], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            });
            return (
              <span key={i} style={{opacity: o}}>
                {w}{' '}
              </span>
            );
          })}
        </div>
        {by ? (
          <div
            style={{
              fontFamily: sans(lang),
              fontWeight: 600,
              fontSize: 2.6 * u,
              color: '#cfc6b8',
              marginTop: 3 * u,
              letterSpacing: '0.2em',
              textTransform: 'uppercase',
              ...fadeUp(frame, fps, span),
            }}
          >
            — {by}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

/** Number that counts up, with a label. */
export const StatCard: React.FC<{value: number; prefix?: string | null; suffix?: string | null; label: string; lang: string; accent: string}> = ({
  value,
  prefix,
  suffix,
  label,
  lang,
  accent,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const u = useUnit();
  const p = interpolate(frame, [0, 40], [0, 1], {extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const shown = value * p;
  const decimals = Number.isInteger(value) ? 0 : 1;
  const formatted = shown.toLocaleString('en-US', {minimumFractionDigits: decimals, maximumFractionDigits: decimals});
  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', padding: `0 ${8 * u}px`}}>
      <div style={{textAlign: 'center'}}>
        <div style={{fontFamily: serif(lang), fontWeight: 800, fontSize: 17 * u, color: '#f4efe6', textShadow: `0 0 50px ${accent}55`}}>
          {prefix ?? ''}
          {formatted}
          {suffix ?? ''}
        </div>
        <Rule accent={accent} delay={8} width={16 * u} />
        <div
          style={{
            fontFamily: sans(lang),
            fontWeight: 600,
            fontSize: 3.2 * u,
            color: '#e5dccd',
            marginTop: 2 * u,
            maxWidth: 120 * u,
            ...fadeUp(frame, fps, 14),
          }}
        >
          {label}
        </div>
      </div>
    </AbsoluteFill>
  );
};
