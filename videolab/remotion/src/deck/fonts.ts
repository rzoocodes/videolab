// Fonts the Studio offers (Look > Font). The user chose (2026-11-29): Montserrat (the DEFAULT for every video)
// + the fonts from the rocketium.ai "best fonts for videos" list they shared. Nothing else.
// Code keeps its monospace font; captions keep the GTA caption fonts (Deck.tsx).
import {continueRender, delayRender, staticFile} from 'remotion';
import {loadFont as montserrat} from '@remotion/google-fonts/Montserrat';
import {loadFont as bebas} from '@remotion/google-fonts/BebasNeue';
import {loadFont as roboto} from '@remotion/google-fonts/Roboto';
import {loadFont as lato} from '@remotion/google-fonts/Lato';
import {loadFont as quicksand} from '@remotion/google-fonts/Quicksand';
import {loadFont as cutivemono} from '@remotion/google-fonts/CutiveMono';

type Loader = () => {fontFamily: string};

/** A font file of the user's (public/fonts/<id>-<weight>.<ext>, copied there by tech.py). */
const local = (id: string, ext: string, weights: number[]): Loader => () => {
  const fam = `vl-${id}`;
  if (typeof FontFace !== 'undefined') {
    for (const w of weights) {
      const face = new FontFace(fam, `url('${staticFile(`fonts/${id}-${w}.${ext}`)}')`, {weight: String(w)});
      const h = delayRender(`font ${id} ${w}`);
      face.load().then(() => document.fonts.add(face)).catch((e) => console.warn('font', id, w, e)).finally(() => continueRender(h));
    }
  }
  return {fontFamily: `'${fam}'`};
};

export const DEFAULT_FONT = 'montserrat';

// id -> loader (only weights each font really has). Keep in sync with tech.py FONTS and studio.html FONT_LIST.
const L: Record<string, Loader> = {
  montserrat: () => montserrat('normal', {weights: ['600', '800', '900'], subsets: ['latin']}),
  bebas: () => bebas('normal', {weights: ['400'], subsets: ['latin']}),
  helvetica: () => ({fontFamily: '"Helvetica Neue", Helvetica'}),  // built into macOS (renders run on this Mac)
  roboto: () => roboto('normal', {weights: ['500', '700', '900'], subsets: ['latin']}),
  lato: () => lato('normal', {weights: ['700', '900'], subsets: ['latin']}),
  quicksand: () => quicksand('normal', {weights: ['600', '700'], subsets: ['latin']}),
  cutivemono: () => cutivemono('normal', {weights: ['400'], subsets: ['latin']}),
  proxima: local('proxima', 'otf', [300, 400, 700, 900]),  // the user's own Proxima Nova files
};

const loaded = new Map<string, string>();
/** CSS font-family for a Studio font id; no choice (or an old, removed one) = Montserrat. */
export const fontFamily = (id?: string | null): string => {
  const k = id && L[id] ? id : DEFAULT_FONT;
  if (!loaded.has(k)) loaded.set(k, `${L[k]().fontFamily}, sans-serif`);
  return loaded.get(k)!;
};
