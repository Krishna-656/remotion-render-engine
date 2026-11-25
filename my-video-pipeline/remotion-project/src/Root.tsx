import React from 'react';
import {CalculateMetadataFunction, Composition} from 'remotion';
import {GeneratedComp, GeneratedVideoProps, defaultProps} from './GeneratedComp';
import {generatedProps} from './generatedProps';

export const calculateMetadata: CalculateMetadataFunction<GeneratedVideoProps> = async ({
  props,
}) => {
  const audioDurationInFrames = props.audioDurationInFrames;
  const scenes = props.scenes || [];
  const scenesDuration = scenes.reduce(
    (acc, scene) => acc + (scene.durationInFrames || 0),
    0,
  );

  const durationInFrames = Math.max(
    1,
    audioDurationInFrames || scenesDuration || 900,
  );

  return {
    durationInFrames,
    props,
  };
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="GeneratedVideo9x16"
        component={GeneratedComp}
        calculateMetadata={calculateMetadata}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{
          ...(generatedProps as unknown as GeneratedVideoProps),
          aspectRatio: '9:16',
        }}
      />
      <Composition
        id="GeneratedVideo16x9"
        component={GeneratedComp}
        calculateMetadata={calculateMetadata}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          ...(generatedProps as unknown as GeneratedVideoProps),
          aspectRatio: '16:9',
        }}
      />
    </>
  );
};
