// Scene gallery: one of every scene kind with sample words (Studio > "Deck" and the VideoLab Studio gallery).
import type {DeckProps, DeckScene} from './types';

const L = 150;
const sc = (i: number, s: Omit<DeckScene, 'from' | 'duration' | 'at'>, n: number): DeckScene => ({
  ...s, from: i * L, duration: L, at: Array.from({length: n}, (_, k) => 8 + Math.round((k * (L * 0.7)) / Math.max(1, n))),
});

const SCENES: DeckScene[] = [
  sc(0, {kind: 'title', headline: 'Docker kya hai?', subtitle: '5 minute mein samjho'}, 2),
  sc(1, {kind: 'versus', left: 'Mera laptop', right: 'Server'}, 2),
  sc(2, {kind: 'analogy', concept: 'Container', like: 'Tiffin box', places: ['Laptop', 'Server', 'Cloud'], result: 'Har jagah same'}, 5),
  sc(3, {kind: 'pack', center: 'app.js', items: ['Node 22', 'express', 'libssl', '.env', 'npm packages'], box: 'CONTAINER'}, 7),
  sc(4, {kind: 'flow', headline: 'Flow simple hai', nodes: [{label: 'Dockerfile', sub: 'recipe'}, {label: 'Image', sub: 'packed tiffin'}, {label: 'Container', sub: 'running app'}]}, 3),
  sc(5, {kind: 'code', code: {file: 'Dockerfile', lines: ['FROM node:22-alpine', 'WORKDIR /app', 'COPY package*.json ./', 'RUN npm install', 'COPY . .', 'CMD ["node", "server.js"]'],
    notes: ['base image', null, 'files copy', 'install', null, 'start']}}, 6),
  sc(6, {kind: 'terminal', headline: 'Build aur run', terminal: [{cmd: 'docker build -t myapp .', output: 'Successfully built 3f2a9c1'}, {cmd: 'docker run -p 3000:3000 myapp', output: 'Server running on port 3000'}]}, 2),
  sc(7, {kind: 'compare', headline: 'VM vs Container', compare: {left: 'Virtual Machine', right: 'Container', rows: [{left: 'Poora OS', right: 'Sirf app'}, {left: 'GBs', right: 'MBs'}, {left: 'Minutes', right: 'Seconds'}]}}, 5),
  sc(8, {kind: 'stat', headline: 'Docker Hub', stat: {value: 20, suffix: ' million+', label: 'developers use Docker'}}, 1),
  sc(9, {kind: 'bullets', headline: 'Recap', bullets: ['Har machine pe same', 'Setup ek command mein', 'Scale karna easy']}, 3),
  sc(10, {kind: 'keyword', keyword: {text: 'Container', sub: 'App aur uski dependencies, ek box mein'}}, 2),
  sc(11, {kind: 'screen', screen: {src: 'samples/screen-demo.mp4', start: 0, len: 6, rate: 1, w: 1600, h: 1000},
    chapter: {n: 2, of: 6, title: 'Docker install karo', from: 11 * L, to: 12 * L}}, 1),
];

export const deckDemo: DeckProps = {
  title: 'Scene gallery', style: 'neon', durationInFrames: SCENES.length * L, scenes: SCENES, words: [], voice: null, speaking: [], music: null,
  sfx: false, sfxVolume: 0.6, showCaptions: false, handle: null, vertical: false, hook: null, colors: null, partCard: true,
};
