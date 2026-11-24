import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {SceneComponentProps} from './types';

type Props = SceneComponentProps & {
  hookText: string;
};

export const HookScene: React.FC<Props> = ({
  hookText,
  palette,
  portrait,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const scale = spring({
    frame,
    fps,
    config: {damping: 12, stiffness: 220, mass: 0.8},
  });
  const flashOpacity = interpolate(frame, [0, 2, 7, 18], [0, 0.82, 0.08, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        overflow: 'hidden',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        textAlign: 'center',
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: `radial-gradient(ellipse at center, ${palette[0]}22, transparent 70%)`,
        }}
      />
      <div
        style={{
          position: 'relative',
          zIndex: 1,
          maxWidth: portrait ? '92%' : '86%',
          color: 'white',
          fontSize: portrait ? 82 : 108,
          fontWeight: 900,
          lineHeight: 0.98,
          letterSpacing: portrait ? -2 : -4,
          textTransform: 'uppercase',
          textShadow: `0 14px 60px ${palette[0]}99`,
          transform: `scale(${0.74 + scale * 0.26})`,
        }}
      >
        {hookText}
      </div>
      <div
        style={{
          position: 'absolute',
          inset: 0,
          zIndex: 2,
          background: 'white',
          opacity: flashOpacity,
          pointerEvents: 'none',
        }}
      />
    </div>
  );
};
