import {loadFont as loadPlayfair} from '@remotion/google-fonts/PlayfairDisplay';
import {loadFont as loadInter} from '@remotion/google-fonts/Inter';
import {loadFont as loadNotoSerifDeva} from '@remotion/google-fonts/NotoSerifDevanagari';
import {loadFont as loadNotoSansDeva} from '@remotion/google-fonts/NotoSansDevanagari';

const playfair = loadPlayfair('normal', {weights: ['600', '800'], subsets: ['latin']});
const inter = loadInter('normal', {weights: ['400', '600', '800'], subsets: ['latin']});
const serifDeva = loadNotoSerifDeva('normal', {weights: ['600', '800'], subsets: ['devanagari']});
const sansDeva = loadNotoSansDeva('normal', {weights: ['400', '600', '800'], subsets: ['devanagari']});

/** Serif display font for titles; falls back to a Devanagari serif for Hindi text. */
export const serif = (lang: string) =>
  lang === 'hi' ? `${serifDeva.fontFamily}, ${playfair.fontFamily}, serif` : `${playfair.fontFamily}, serif`;

/** Sans font for captions, labels and lower-thirds. */
export const sans = (lang: string) =>
  lang === 'hi' ? `${sansDeva.fontFamily}, ${inter.fontFamily}, sans-serif` : `${inter.fontFamily}, sans-serif`;
