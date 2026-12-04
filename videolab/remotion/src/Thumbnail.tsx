import React from 'react';
import {AbsoluteFill} from 'remotion';
import {Background} from './scenes/Background';
import {serif, sans} from './fonts';
import type {Asset} from './types';

export type ThumbProps = {headline: string; subtitle: string | null; asset: Asset; grade: string; accent: string; lang: string};

/** 1280x720 documentary thumbnail: graded photo, heavy vignette from the left, huge serif words, accent rule. */
export const Thumbnail: React.FC<ThumbProps> = ({headline, subtitle, asset, grade, accent, lang}) => {
  const words = headline.split(/\s+/);
  const size = words.join(' ').length > 14 ? 118 : 150;
  return (
    <AbsoluteFill>
      <Background asset={asset} seed={3} grade={grade} duration={1} dim={0.1} />
      <AbsoluteFill style={{background: 'linear-gradient(90deg, rgba(0,0,0,0.88) 0%, rgba(0,0,0,0.55) 45%, rgba(0,0,0,0) 75%)'}} />
      <AbsoluteFill style={{justifyContent: 'center', padding: '0 70px'}}>
        <div style={{maxWidth: 760}}>
          <div style={{width: 120, height: 8, backgroundColor: accent, marginBottom: 28, boxShadow: `0 0 18px ${accent}`}} />
          <div
            style={{
              fontFamily: serif(lang),
              fontWeight: 800,
              fontSize: size,
              lineHeight: 0.98,
              color: '#f7f1e6',
              textTransform: lang === 'en' ? 'uppercase' : 'none',
              textShadow: '0 6px 30px rgba(0,0,0,0.8)',
            }}
          >
            {words.map((w, i) => (
              <span key={i} style={{color: i === words.length - 1 ? accent : undefined}}>
                {w}{' '}
              </span>
            ))}
          </div>
          {subtitle ? (
            <div style={{fontFamily: sans(lang), fontWeight: 600, fontSize: 34, color: '#e8dfcf', marginTop: 26, letterSpacing: '0.06em'}}>{subtitle}</div>
          ) : null}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
