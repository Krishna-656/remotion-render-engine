import React, {useMemo} from 'react';
import {AbsoluteFill, random, useCurrentFrame} from 'remotion';

const TILE_SIZE = 256;

const createNoiseTileDataUrl = (): string => {
  if (typeof document === 'undefined') {
    return '';
  }
  const canvas = document.createElement('canvas');
  canvas.width = TILE_SIZE;
  canvas.height = TILE_SIZE;
  const ctx = canvas.getContext('2d');
  if (!ctx) {
    return '';
  }
  const imageData = ctx.createImageData(TILE_SIZE, TILE_SIZE);
  const data = imageData.data;

  // Deterministic Mulberry32 PRNG for reproducible cinema grain
  let state = 0x9e3779b9;
  for (let i = 0; i < data.length; i += 4) {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    const v = ((t ^ (t >>> 14)) >>> 0) & 0xff;
    data[i] = v;
    data[i + 1] = v;
    data[i + 2] = v;
    data[i + 3] = 255;
  }
  ctx.putImageData(imageData, 0, 0);
  return canvas.toDataURL('image/png');
};

export const FilmGrain: React.FC<{opacity?: number}> = ({opacity = 0.055}) => {
  const frame = useCurrentFrame();
  const tileUrl = useMemo(() => createNoiseTileDataUrl(), []);
  const offsetX = Math.round((random(`grain-x-${frame}`) - 0.5) * TILE_SIZE);
  const offsetY = Math.round((random(`grain-y-${frame}`) - 0.5) * TILE_SIZE);

  if (!tileUrl) {
    return null;
  }

  return (
    <AbsoluteFill
      style={{
        pointerEvents: 'none',
        zIndex: 8,
        mixBlendMode: 'overlay',
        opacity,
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: -TILE_SIZE,
          backgroundImage: `url(${tileUrl})`,
          backgroundRepeat: 'repeat',
          backgroundSize: `${TILE_SIZE}px ${TILE_SIZE}px`,
          transform: `translate3d(${offsetX}px, ${offsetY}px, 0)`,
        }}
      />
    </AbsoluteFill>
  );
};
