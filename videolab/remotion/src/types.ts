export type Asset = {kind: 'video' | 'image'; src: string; credit?: string} | null;

export type LowerThird = {title: string; subtitle?: string | null} | null;

export type TimelineEvent = {year: string; label: string};

export type Scene = {
  type: 'footage' | 'photo' | 'map' | 'timeline' | 'title' | 'date' | 'quote' | 'stat';
  from: number; // frame where the scene's narration starts
  duration: number; // frames
  asset: Asset; // background footage / photo (also used blurred behind cards)
  lowerThird?: LowerThird;
  headline?: string | null; // big text for title / date / stat cards
  subtitle?: string | null;
  map?: {place: string; lat: number; lon: number; zoom: number} | null;
  timeline?: {events: TimelineEvent[]; highlight: number} | null;
  quote?: {text: string; by?: string | null} | null;
  stat?: {value: number; prefix?: string | null; suffix?: string | null; label: string} | null;
};

export type Caption = {text: string; from: number; to: number};

export type DocProps = {
  title: string;
  lang: string; // ISO code, e.g. 'en', 'hi'
  grade: 'warm' | 'cool' | 'neutral' | 'sepia' | 'bw';
  accent: string;
  durationInFrames: number;
  scenes: Scene[];
  narration: {src: string; from: number; duration: number}[];
  music: {src: string; volume: number; duck: number} | null;
  captions: Caption[];
  showCaptions: boolean;
  grain: string | null; // noise texture in the public dir
  vertical: boolean;
};
