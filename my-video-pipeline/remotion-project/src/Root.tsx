import React from 'react';
import {Composition} from 'remotion';
import {GeneratedComp, defaultProps} from './GeneratedComp';
import {generatedDurationInFrames, generatedProps} from './generatedProps';

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="GeneratedVideo9x16"
        component={GeneratedComp}
        durationInFrames={generatedDurationInFrames}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{
          ...(generatedProps as typeof defaultProps),
          aspectRatio: '9:16',
        }}
      />
      <Composition
        id="GeneratedVideo16x9"
        component={GeneratedComp}
        durationInFrames={generatedDurationInFrames}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          ...(generatedProps as typeof defaultProps),
          aspectRatio: '16:9',
        }}
      />
    </>
  );
};
