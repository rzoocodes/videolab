/**
 * Per-video Studio compositions for custom tech animations.
 *
 * Each video folder has `studio.tsx` (made once by VideoLab) with a <Composition defaultProps={{…}}> literal:
 * the video's editable settings (colours, handle, captions, on-screen texts). Remotion Studio's props editor
 * can SAVE into that literal. The timing (voice, captions, part starts) is not stored there: VideoLab passes
 * it as input props when rendering, and the Studio loads it from public/timing.json.
 */
import React from 'react';
import {staticFile} from 'remotion';
import type {CalculateMetadataFunction} from 'remotion';
import {z} from 'zod';
import {zColor} from '@remotion/zod-types';
import {Tech} from './Tech';
import type {TechProps} from './types';

export const techStyleSchema = z.object({
  animation: z.string(),
  accent: zColor(),
  accent2: zColor(),
  handle: z.string(),
  showCaptions: z.boolean(),
  text: z.record(z.string(), z.string()),
});

export type TechStyle = z.infer<typeof techStyleSchema>;

export const TechStudio: React.FC<TechStyle> = (props) => <Tech {...(props as unknown as TechProps)} />;

export const calcTech: CalculateMetadataFunction<TechStyle> = async ({props}) => {
  let full = props as unknown as TechProps & TechStyle;
  if (!(full as Partial<TechProps>).scenes) {
    const timing = await (await fetch(staticFile('timing.json'))).json();
    full = {...timing, ...props};
  }
  return {
    props: full as unknown as TechStyle,
    durationInFrames: full.durationInFrames,
    width: full.vertical ? 1080 : 1920,
    height: full.vertical ? 1920 : 1080,
  };
};
