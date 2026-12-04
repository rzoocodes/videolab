import type {CricketProps, CricketThumbProps, Team} from './types';

const teams: Record<string, Team> = {
  NZ: {short: 'NZ', name: 'New Zealand', color: '#111111', accent: '#d1d5db'},
  IND: {short: 'IND', name: 'India', color: '#1d4ed8', accent: '#ff9933'},
};

/** Studio preview only; real props come from videolab/cricket.py. */
export const cricketDemo: CricketProps = {
  lang: 'hi',
  vertical: false,
  durationInFrames: 30 * 30,
  header: 'NZ vs IND · 2nd Test · Day 3',
  handle: '@yourchannel',
  accent: '#facc15',
  teams,
  narration: [],
  sfx: [],
  music: null,
  showCaptions: true,
  captions: [{text: 'क्राइस्टचर्च टेस्ट का तीसरा दिन', from: 0, to: 90}],
  scenes: [
    {type: 'intro', from: 0, duration: 120, kicker: 'Day 3 · Stumps', headline: '2nd Test', sub: 'Hagley Oval, Christchurch'},
    {
      type: 'scoreboard', from: 120, duration: 180, kicker: 'Scorecard',
      innings: [
        {team: 'NZ', label: '1st innings', score: '356', overs: '116.3'},
        {team: 'IND', label: '1st innings', score: '246'},
        {team: 'NZ', label: '2nd innings', score: '133/3', overs: '46'},
      ],
      footer: 'NZ lead by 243',
    },
    {
      type: 'wicket', from: 300, duration: 180, kicker: 'Wicket',
      wicket: {batter: 'Anshul Kamboj', runs: '0', how: 'caught', fielder: 'Nicholls', position: 'third slip', bowler: 'Henry', at: '117/7', batting: 'IND', bowling: 'NZ', detail: 'Edge to third slip'},
    },
    {
      type: 'progress', from: 480, duration: 240, kicker: 'Day 3', headline: 'India 116/6 → 246',
      progress: {team: 'IND', startScore: 116, startWkts: 6, endScore: 246, marks: [
        {score: 117, kind: 'wicket', label: 'Kamboj 0', sub: '117/7'},
        {score: 160, kind: 'milestone', label: 'Follow-on saved', sub: '160/7'},
        {score: 163, kind: 'wicket', label: 'Akash Deep 29', sub: '163/8'},
        {score: 227, kind: 'wicket', label: 'Brar 10', sub: '227/9'},
        {score: 246, kind: 'wicket', label: 'Jurel 88', sub: '246 all out'},
      ]},
    },
    {type: 'situation', from: 720, duration: 180, kicker: 'Stumps', big: {value: 243, label: 'NZ LEAD'}, tiles: [{value: '7', label: 'wickets in hand', icon: '🏏'}, {value: '2', label: 'days left', icon: '⏳'}], question: 'Can India save it?'},
  ],
};

export const cricketThumbDemo: CricketThumbProps = {
  lang: 'hi',
  accent: '#facc15',
  teams,
  left: 'NZ',
  right: 'IND',
  kicker: 'DAY 3',
  lines: ['Jurel fights', 'NZ lead 243'],
  big: '88',
  bigLabel: 'JUREL',
  bigTeam: 'IND',
};
