import React from 'react';
import {SceneComponentProps} from './types';
import {RollingMetricTicker} from './RollingMetricTicker';

type Props = SceneComponentProps & {
  data: {value: string; label: string; subtext?: string};
};

export const StatCallout: React.FC<Props> = ({
  data,
  palette,
  portrait,
  durationInFrames,
  captions,
  keywords,
}) => {
  return (
    <RollingMetricTicker
      value={data.value}
      label={data.label}
      subtext={data.subtext}
      palette={palette}
      portrait={portrait}
      durationInFrames={durationInFrames}
      captions={captions}
      keywords={keywords}
    />
  );
};
