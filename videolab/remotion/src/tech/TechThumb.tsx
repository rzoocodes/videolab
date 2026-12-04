import React from 'react';
import {AbsoluteFill} from 'remotion';
import {HEAD, TechBackground} from './theme';

export type TechThumbProps = {text: string; emoji: string | null; accent: string; accent2: string; tag: string | null};

/** 1280x720 tech thumbnail: 2-4 huge words (last word in accent), a big emoji/icon, optional corner tag. */
export const TechThumb: React.FC<TechThumbProps> = ({text, emoji, accent, accent2, tag}) => {
  // greedy lines of ~9 characters, so short words share a line ("5 MIN")
  const lines: string[] = [];
  for (const w of text.split(/\s+/)) {
    const last = lines[lines.length - 1];
    if (last && (last + ' ' + w).length <= 9) lines[lines.length - 1] = last + ' ' + w;
    else lines.push(w);
  }
  const words = lines;
  const long = lines.length > 3 || Math.max(...lines.map((l) => l.length)) > 9;
  return (
    <AbsoluteFill>
      <TechBackground accent={accent} accent2={accent2} />
      <AbsoluteFill style={{justifyContent: 'center', padding: '0 64px'}}>
        <div style={{maxWidth: emoji ? 780 : 1150}}>
          {words.map((w, i) => (
            <div
              key={i}
              style={{
                fontFamily: HEAD,
                fontWeight: 700,
                fontSize: long ? 118 : 150,
                lineHeight: 0.98,
                textTransform: 'uppercase',
                color: i === words.length - 1 ? accent : '#ffffff',
                textShadow: `0 8px 0 rgba(0,0,0,0.35), 0 0 40px ${i === words.length - 1 ? accent + '88' : 'rgba(0,0,0,0.6)'}`,
              }}
            >
              {w}
            </div>
          ))}
        </div>
      </AbsoluteFill>
      {emoji ? (
        <div style={{position: 'absolute', right: 70, top: '50%', transform: 'translateY(-50%) rotate(-6deg)', fontSize: 330, filter: `drop-shadow(0 0 50px ${accent}88)`}}>{emoji}</div>
      ) : null}
      {tag ? (
        <div style={{position: 'absolute', left: 64, top: 48, background: accent, color: '#071019', fontFamily: HEAD, fontWeight: 700, fontSize: 40, padding: '8px 22px', borderRadius: 12}}>{tag}</div>
      ) : null}
    </AbsoluteFill>
  );
};
