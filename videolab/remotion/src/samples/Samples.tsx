// The 3 sample styles as Studio compositions (folder "Samples").
import React from 'react';
import {Composition, Folder} from 'remotion';
import {DURATION, FPS} from './common';
import {Style3D} from './Style3D';
import {StyleSketch} from './StyleSketch';
import {StyleNeon} from './StyleNeon';

export const Samples: React.FC = () => (
  <Folder name="Samples">
    <Composition id="A-3D" component={Style3D} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} />
    <Composition id="B-Whiteboard" component={StyleSketch} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} />
    <Composition id="C-Neon" component={StyleNeon} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} />
  </Folder>
);
