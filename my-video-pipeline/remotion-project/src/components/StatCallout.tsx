import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {SceneComponentProps} from './types';

type Props = SceneComponentProps & {
  data: {value: string; label: string; subtext?: string};
};

export const StatCallout: React.FC<Props> = ({
  data,
  palette,
  panelColor,
  cardRadius,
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
        padding: portrait ? '54px 34px' : '64px 72px',
        borderRadius: cardRadius,
        border: `2px solid ${palette[0]}88`,
        background: `radial-gradient(ellipse at 50% 0%, ${palette[0]}25, transparent 70%), ${panelColor}`,
        textAlign: 'center',
        opacity,
        transform: `scale(${0.82 + scale * 0.18})`,
        boxShadow: `0 24px 80px ${palette[0]}22`,
      }}
    >
      <div
        style={{
          color: palette[0],
          fontWeight: 900,
          fontSize: portrait ? 100 : 140,
          lineHeight: 1,
          letterSpacing: -3,
          textShadow: `0 0 42px ${palette[0]}55`,
        }}
      >
        {data.value}
      </div>
      <div
        style={{
          marginTop: 24,
          fontWeight: 800,
          fontSize: portrait ? 34 : 43,
          color: '#ffffff',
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
          }}
        >
          {data.subtext}
        </div>
      )}
    </div>
  );
};
