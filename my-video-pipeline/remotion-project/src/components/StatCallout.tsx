import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {SceneComponentProps} from './types';

type Props = SceneComponentProps & {
  data: {value: string; label: string; subtext?: string};
};

export const StatCallout: React.FC<Props> = ({
  data,
  palette,
  portrait,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const scale = spring({
    frame,
    fps,
    config: {damping: 14, stiffness: 150, mass: 0.75},
  });
  const opacity = interpolate(frame, [0, 12], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        width: '100%',
        maxWidth: portrait ? 820 : 1200,
        padding: portrait ? '44px 24px' : '54px 48px',
        textAlign: 'center',
        opacity,
        transform: `scale(${0.82 + scale * 0.18})`,
      }}
    >
      <div
        style={{
          color: palette[0],
          fontWeight: 900,
          fontSize: portrait ? 100 : 140,
          lineHeight: 1,
          letterSpacing: -3,
          textShadow: `0 4px 38px ${palette[0]}88, 0 8px 30px rgba(0,0,0,.75)`,
        }}
      >
        {data.value}
      </div>
      <div
        style={{
          width: interpolate(frame, [3, 24], [0, portrait ? 180 : 240], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          }),
          height: 5,
          margin: '18px auto 0',
          borderRadius: 5,
          background: palette[0],
          boxShadow: `0 0 24px ${palette[0]}99`,
        }}
      />
      <div
        style={{
          marginTop: 20,
          fontWeight: 800,
          fontSize: portrait ? 34 : 43,
          color: '#ffffff',
          textShadow: '0 4px 24px rgba(0,0,0,.9)',
        }}
      >
        {data.label}
      </div>
      {data.subtext && (
        <div
          style={{
            margin: '18px auto 0',
            maxWidth: 850,
            color: '#cbd5e1',
            fontSize: portrait ? 23 : 27,
            lineHeight: 1.35,
            textShadow: '0 3px 18px rgba(0,0,0,.95)',
          }}
        >
          {data.subtext}
        </div>
      )}
    </div>
  );
};
