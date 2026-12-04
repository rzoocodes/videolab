/** Cricket recap videos: every visual is drawn from match facts (no broadcast footage, no logos). */

export type Team = {
  short: string; // "IND"
  name: string; // "India"
  color: string; // primary (jersey) colour
  accent: string; // secondary colour (badge ring, highlights)
};

export type Innings = {team: string; label: string; score: string; overs?: string | null; note?: string | null};

export type ProgressMark = {
  score: number;
  kind: 'wicket' | 'milestone';
  label: string; // "Kamboj 0"
  sub?: string | null; // "117/7"
};

export type FieldPos =
  | 'keeper' | 'first slip' | 'second slip' | 'third slip' | 'gully' | 'point' | 'cover' | 'mid-off'
  | 'mid-on' | 'midwicket' | 'square leg' | 'fine leg' | 'third man' | 'bowler';

export type BowlRow = {name: string; o: string; m: number; r: number; w: number; highlight?: boolean};

export type Tile = {value: string; label: string; icon?: string | null};

export type CricketScene = {
  type: 'intro' | 'scoreboard' | 'wicket' | 'progress' | 'player' | 'note' | 'bowling' | 'situation' | 'toss' | 'xi' | 'worm' | 'stats';
  from: number;
  duration: number;
  kicker?: string | null; // small label above the headline
  headline?: string | null;
  sub?: string | null;
  // scoreboard
  innings?: Innings[] | null;
  footer?: string | null;
  // wicket
  wicket?: {
    batter: string;
    runs: string; // "0" or "88 (14 x 4s/6s)"
    how: 'caught' | 'bowled' | 'caught and bowled' | 'lbw' | 'stumped' | 'run out';
    fielder?: string | null;
    position?: FieldPos | null;
    bowler: string;
    at: string; // "117/7"
    batting: string; // team short
    bowling: string; // team short
    detail?: string | null; // "edge to third slip"
  } | null;
  // progress
  progress?: {team: string; startScore: number; startWkts: number; endScore: number; marks: ProgressMark[]} | null;
  // player
  player?: {name: string; team: string; value: number; unit: string; facts: string[]; bars: {label: string; value: number}[]} | null;
  // note
  icon?: string | null;
  // bowling
  bowling?: {team: string; rows: BowlRow[]} | null;
  // situation
  big?: {value: number; prefix?: string | null; label: string} | null;
  tiles?: Tile[] | null;
  question?: string | null;
  // toss (Shorts builder, 2026-12-03)
  toss?: {won: string; chose: string} | null;
  // xi: both playing XIs
  xi?: {team: string; players: string[]}[] | null;
  // worm: runs after each over, one line per innings
  worm?: {lines: {team: string; points: number[]}[]} | null;
  // stats: big numbers that count up in a grid
  stats?: {value: number; label: string; suffix?: string | null}[] | null;
};

export type Caption = {text: string; from: number; to: number};

export type CricketProps = {
  look?: string; // navy | neon | paper | team | electric
  lang: string;
  vertical: boolean;
  durationInFrames: number;
  header: string; // "NZ vs IND · 2nd Test · Day 3"
  handle: string | null;
  accent: string;
  teams: Record<string, Team>;
  scenes: CricketScene[];
  narration: {src: string; from: number; duration: number}[];
  sfx: {src: string; from: number; volume: number}[];
  music: {src: string; volume: number; duck: number} | null;
  captions: Caption[];
  showCaptions: boolean;
};

export type CricketThumbProps = {
  lang: string;
  accent: string;
  teams: Record<string, Team>;
  left: string; // team short
  right: string;
  kicker: string;
  lines: string[];
  big: string;
  bigLabel: string;
  bigTeam: string;
};
