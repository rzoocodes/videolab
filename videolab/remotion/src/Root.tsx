import React from 'react';
import {Composition, Folder} from 'remotion';
import {CricketMotion} from './cricket/Motion';
import {Samples} from './samples/Samples';
import {Deck} from './deck/Deck';
import {deckDemo} from './deck/demo';
import type {DeckProps} from './deck/types';
import {DeckThumb, thumbDemo} from './deck/thumbs';
import {Documentary} from './Documentary';
import {Thumbnail} from './Thumbnail';
import {Tech} from './tech/Tech';
import {TechThumb} from './tech/TechThumb';
import type {TechProps} from './tech/types';
import {STUDIOS} from './tech/custom';
import {Cricket, CricketThumb} from './cricket/Cricket';
import {CricketMoments} from './cricket/Moments';
import {cricketDemo, cricketThumbDemo} from './cricket/demo';

const techDemo: TechProps = {
  title: 'Docker kya hai?',
  accent: '#22d3ee',
  accent2: '#a78bfa',
  durationInFrames: 30 * 40,
  voice: null,
  speaking: [],
  music: null,
  showCaptions: true,
  handle: '@yourchannel',
  vertical: false,
  captions: [{text: 'Docker ek box jaisa hai jisme aapka app chalta hai', from: 0, to: 90}],
  scenes: [
    {type: 'title', from: 0, duration: 120, headline: 'Docker kya hai?', subtitle: '5 minute mein samjho'},
    {type: 'keyword', from: 120, duration: 120, keyword: {text: 'Container', sub: 'App + uski saari dependencies, ek box mein', emoji: '📦'}},
    {type: 'diagram', from: 240, duration: 150, headline: 'Kaise kaam karta hai', diagram: {nodes: [{label: 'Dockerfile', icon: '📄'}, {label: 'Image', icon: '💿'}, {label: 'Container', icon: '📦'}]}},
    {type: 'code', from: 390, duration: 180, headline: 'Dockerfile', code: {lang: 'dockerfile', file: 'Dockerfile', text: 'FROM node:22-alpine\nWORKDIR /app\nCOPY package*.json ./\nRUN npm install\nCOPY . .\nCMD ["node", "server.js"]', highlight: [4]}},
    {type: 'terminal', from: 570, duration: 150, headline: 'Build aur run', terminal: {lines: [{cmd: 'docker build -t myapp .', output: 'Successfully built 3f2a9c1'}, {cmd: 'docker run -p 3000:3000 myapp', output: 'Server running on port 3000'}]}},
    {type: 'compare', from: 720, duration: 180, headline: 'VM vs Container', compare: {left: 'Virtual Machine', right: 'Container', rows: [{left: 'Poora OS', right: 'Sirf app'}, {left: 'GBs', right: 'MBs'}, {left: 'Minutes mein start', right: 'Seconds mein start'}]}},
    {type: 'bullets', from: 900, duration: 150, headline: 'Kyun use karein', bullets: ['Har machine pe same chalega', 'Setup 1 command mein', 'Scale karna easy']},
    {type: 'stat', from: 1050, duration: 150, headline: null, stat: {value: 13, suffix: ' million+', label: 'developers Docker use karte hain'}},
  ],
};
import type {DocProps} from './types';

const demo: DocProps = {
  title: 'The Night Before Freedom',
  lang: 'en',
  grade: 'warm',
  accent: '#d6aa5a',
  durationInFrames: 30 * 24,
  narration: [],
  music: null,
  captions: [],
  showCaptions: true,
  grain: null,
  vertical: false,
  scenes: [
    {type: 'title', from: 0, duration: 120, asset: null, headline: 'The Night Before Freedom', subtitle: 'India · August 1947'},
    {type: 'map', from: 120, duration: 150, asset: null, map: {place: 'New Delhi', lat: 28.61, lon: 77.21, zoom: 5}},
    {type: 'date', from: 270, duration: 120, asset: null, headline: '1947', subtitle: '15 August · Delhi'},
    {
      type: 'timeline',
      from: 390,
      duration: 150,
      asset: null,
      timeline: {events: [{year: '1857', label: 'First revolt'}, {year: '1919', label: 'Jallianwala Bagh'}, {year: '1942', label: 'Quit India'}, {year: '1947', label: 'Independence'}], highlight: 3},
    },
    {type: 'quote', from: 540, duration: 120, asset: null, quote: {text: 'At the stroke of the midnight hour, when the world sleeps, India will awake to life and freedom.', by: 'Jawaharlal Nehru'}},
    {type: 'stat', from: 660, duration: 60, asset: null, stat: {value: 345, suffix: ' million', label: 'people in the new nation'}},
  ],
};

export const RemotionRoot: React.FC = () => (
  <>
    <Samples />
    {/* one composition per custom tech video (projects/<p>/inbox/<video>/studio.tsx) — props can be saved */}
    <Folder name="tech-videos">
      {STUDIOS.map((S, i) => <S key={i} />)}
    </Folder>
    <Composition
      id="Documentary"
      component={Documentary}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={demo.durationInFrames}
      defaultProps={demo}
      calculateMetadata={({props}) => ({
        durationInFrames: props.durationInFrames,
        width: props.vertical ? 1080 : 1920,
        height: props.vertical ? 1920 : 1080,
      })}
    />
    <Composition
      id="Thumbnail"
      component={Thumbnail}
      width={1280}
      height={720}
      fps={30}
      durationInFrames={1}
      defaultProps={{headline: 'Night Before Freedom', subtitle: 'India, August 1947', asset: null, grade: 'warm', accent: '#d6aa5a', lang: 'en'}}
    />
    <Composition
      id="Tech"
      component={Tech}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={techDemo.durationInFrames}
      defaultProps={techDemo}
      calculateMetadata={({props}) => ({
        durationInFrames: props.durationInFrames,
        width: props.vertical ? 1080 : 1920,
        height: props.vertical ? 1920 : 1080,
      })}
    />
    <Composition
      id="Deck"
      component={Deck}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={deckDemo.durationInFrames}
      defaultProps={deckDemo}
      calculateMetadata={({props}: {props: DeckProps}) => ({
        durationInFrames: props.durationInFrames,
        width: props.vertical ? 1080 : 1920,
        height: props.vertical ? 1920 : 1080,
      })}
    />
    <Composition
      id="DeckThumb"
      component={DeckThumb}
      width={1280}
      height={720}
      fps={30}
      durationInFrames={1}
      defaultProps={thumbDemo}
    />
    <Composition
      id="TechThumb"
      component={TechThumb}
      width={1280}
      height={720}
      fps={30}
      durationInFrames={1}
      defaultProps={{text: 'Docker 5 min mein', emoji: '🐳', accent: '#22d3ee', accent2: '#a78bfa', tag: 'HINDI'}}
    />
    <Composition
      id="Cricket"
      component={Cricket}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={cricketDemo.durationInFrames}
      defaultProps={cricketDemo}
      calculateMetadata={({props}) => ({
        durationInFrames: props.durationInFrames,
        width: props.vertical ? 1080 : 1920,
        height: props.vertical ? 1920 : 1080,
      })}
    />
    <Composition
      id="CricketMotion"
      component={CricketMotion}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={cricketDemo.durationInFrames}
      defaultProps={cricketDemo}
      calculateMetadata={({props}) => ({
        durationInFrames: props.durationInFrames,
        width: props.vertical ? 1080 : 1920,
        height: props.vertical ? 1920 : 1080,
      })}
    />
    <Composition
      id="CricketMoments"
      component={CricketMoments}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={300}
      defaultProps={{durationInFrames: 300, teams: {}, headline: '', event: '', channel: 'RZOO LIVE', handle: '', intro: {a: '', b: '', ev: '', duration: 60}, outro: {result: '', ask: '', from: 240}, moments: []}}
      calculateMetadata={({props}) => ({durationInFrames: props.durationInFrames})}
    />
    <Composition id="CricketThumb" component={CricketThumb} width={1280} height={720} fps={30} durationInFrames={1} defaultProps={cricketThumbDemo} />
  </>
);
