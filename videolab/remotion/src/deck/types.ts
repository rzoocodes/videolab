// Deck = the tech video made from ready-made scenes (no code per video). VideoLab (tech.py) builds these props
// from plan.json + the voice recording: every scene item gets the frame where its word is spoken (`at`).
export type StyleName = 'neon' | 'sketch' | '3d';

export type Kind =
  | 'screen' | 'title' | 'versus' | 'analogy' | 'pack' | 'flow' | 'code' | 'terminal' | 'compare' | 'stat' | 'bullets' | 'keyword' | 'clip';

export type DeckScene = {
  kind: Kind;
  from: number;
  duration: number;
  style?: StyleName | null;      // this part's own style (else the video's)
  headline?: string | null;
  subtitle?: string | null;
  // versus
  left?: string | null; right?: string | null;
  // analogy: "<concept> = <like>", optional places it travels through, result line
  concept?: string | null; like?: string | null; places?: string[] | null; result?: string | null;
  // pack: center thing, items that get packed, label of the box
  center?: string | null; items?: string[] | null; box?: string | null;
  // flow
  nodes?: {label: string; sub?: string | null}[] | null;
  // code
  code?: {lines: string[]; file?: string | null; notes?: (string | null)[]} | null;
  // terminal
  terminal?: {cmd: string; output?: string | null}[] | null;
  // compare
  compare?: {left: string; right: string; rows: {left: string; right: string}[]} | null;
  // stat
  stat?: {value: number; prefix?: string | null; suffix?: string | null; label: string} | null;
  // bullets
  bullets?: string[] | null;
  // keyword
  keyword?: {text: string; sub?: string | null} | null;
  clip?: {src: string; rate: number} | null;
  // screen: your screen video (Filmora export) in a rounded window. start/len in seconds of the source, rate = speed
  screen?: {src: string | null; start?: number; len?: number; rate?: number; w?: number; h?: number; bg?: string | null; volume?: number} | null;
  // chapter this part belongs to (top-right part card): frames are absolute
  chapter?: {n: number; of: number; title: string; from: number; to: number} | null;
  /** frame (absolute) at which item i appears — see tech.py scene_items() for the item order per kind */
  at: number[];
};

export type Word = {w: string; from: number; to: number};

export type DeckProps = {
  title: string;
  style: StyleName;
  durationInFrames: number;
  scenes: DeckScene[];
  words: Word[];
  cues?: {text: string; from: number; to: number}[] | null; // long-video subtitle sentences (tech.py sentence_cues)
  voice: string | null;
  voiceCuts?: [number, number, number][] | null; // [video frame, voice from, voice to]: pieces of voice.wav (pauses between)
  speaking: [number, number][];
  music: {src: string; volume: number} | null;
  sfx: boolean;
  sfxVolume: number;
  showCaptions: boolean;
  handle: string | null;
  vertical: boolean;
  hook?: string | null;
  offset?: number;
  colors?: {a?: string; b?: string; c?: string} | null;
  partCard?: boolean; // show the top-right "PART 2 OF 6" card
  font?: string | null; // Studio font id (deck/fonts.ts); null = the style's own fonts
};
