import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {SceneComponentProps} from './types';
import {entranceSpringConfig, shadows, typography} from '../theme';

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

  // Entrance spring with overshoot (starts at 0.94 on frame 0, snappily overshoots to 1.0)
  const scale = spring({
    frame,
    fps,
    config: entranceSpringConfig,
  });

  // Snappy punch zoom on impact around frame 8-14
  const punch = spring({
    frame: Math.max(0, frame - 10),
    fps,
    config: {damping: 10, stiffness: 200, mass: 0.5},
  });

  // White flash reduced to max 0.28 (strictly <= 0.3 opacity)
  const flashOpacity = interpolate(frame, [0, 2, 6, 14], [0.28, 0.28, 0.04, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Continuous camera drift (scale 1.00 to 1.03)
  const drift = 1 + (frame / 120) * 0.03;
  const currentScale = (0.94 + scale * 0.06 + punch * 0.03) * drift;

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
          background: `radial-gradient(ellipse at center, ${palette[0]}33 0%, transparent 70%)`,
        }}
      />
      <div
        style={{
          position: 'relative',
          zIndex: 1,
          maxWidth: portrait ? '92%' : '86%',
          color: '#ffffff',
          fontFamily: typography.fontHero,
          fontSize: portrait ? typography.fontSize.heroPortrait : typography.fontSize.heroLandscape,
          fontWeight: typography.fontWeight.black,
          lineHeight: typography.lineHeight.tight,
          letterSpacing: portrait ? -2 : -4,
          textTransform: 'uppercase',
          textShadow: shadows.heroText(palette[0]),
          transform: `scale(${currentScale})`,
          opacity: 1, // Visible from frame 0!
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
