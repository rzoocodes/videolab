export type TechScene = {
  type: 'title' | 'code' | 'terminal' | 'diagram' | 'bullets' | 'compare' | 'stat' | 'keyword' | 'clip';
  from: number;
  duration: number;
  headline?: string | null; // small heading shown above most visuals
  subtitle?: string | null;
  code?: {text: string; lang: string; file?: string | null; highlight: number[]} | null;
  terminal?: {lines: {cmd: string; output?: string | null}[]} | null;
  diagram?: {nodes: {label: string; icon?: string | null}[]} | null;
  bullets?: string[] | null;
  compare?: {left: string; right: string; rows: {left: string; right: string}[]} | null;
  stat?: {value: number; prefix?: string | null; suffix?: string | null; label: string} | null;
  keyword?: {text: string; sub?: string | null; emoji?: string | null} | null;
  clip?: {src: string; rate: number} | null;
};

export type TechProps = {
  title: string;
  accent: string;
  accent2: string;
  durationInFrames: number;
  scenes: TechScene[];
  voice: string | null;
  speaking: [number, number][]; // frame ranges where the narrator talks (music ducks)
  music: {src: string; volume: number; duck: number} | null;
  captions: {text: string; from: number; to: number}[];
  showCaptions: boolean;
  handle: string | null; // channel handle, small watermark
  vertical: boolean;
  hook?: string | null; // Shorts: big hook text on top for the first seconds
  animation?: string | null; // "<project>/<video>": custom animation.tsx (see kit.tsx) instead of template scenes
  partStarts?: number[]; // frame where each narration part starts (long-video timeline)
  offset?: number; // Shorts: long-video frame where this clip starts (custom animations use global time)
  language?: string | null;
  text?: Record<string, string>; // on-screen texts of a custom animation (editable in the Studio)
};
