import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';

export const FilmGrain: React.FC<{opacity?: number}> = ({opacity = 0.055}) => {
  const frame = useCurrentFrame();
  const seed = (frame * 17) % 100;

  return (
    <AbsoluteFill
      style={{
        pointerEvents: 'none',
        zIndex: 8,
        mixBlendMode: 'overlay',
        opacity,
      }}
    >
      <svg width="100%" height="100%">
        <filter id="film-grain-filter">
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.8"
            numOctaves="3"
            stitchTiles="stitch"
            seed={seed}
          />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="100%" height="100%" filter="url(#film-grain-filter)" />
      </svg>
    </AbsoluteFill>
  );
};
