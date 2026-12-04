import {Config} from '@remotion/cli/config';

// src/tech/custom/*.tsx are symlinks to projects/<p>/inbox/<video>/animation.tsx. Resolve them at the link
// path (not the real path) so their imports ('../kit', 'remotion', 'react') resolve inside this folder.
Config.overrideWebpackConfig((c) => ({...c, resolve: {...c.resolve, symlinks: false}}));
