import React from 'react';
import {Easing, interpolate, Img, OffthreadVideo, random, staticFile, useCurrentFrame} from 'remotion';

type Props = {
  imagePath: string;
  seed: number;
  durationInFrames: number;
};

export const KenBurnsImage: React.FC<Props> = ({imagePath, seed, durationInFrames}) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [0, Math.max(1, durationInFrames)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });
  const panX = (random(`${seed}-kenburns-x`) - 0.5) * 7;
  const panY = (random(`${seed}-kenburns-y`) - 0.5) * 7;
  const isVideo = imagePath.toLowerCase().endsWith('.mp4') || imagePath.toLowerCase().endsWith('.webm');

  return (
    <div style={{position: 'absolute', inset: 0, overflow: 'hidden'}}>
      {isVideo ? (
        <OffthreadVideo
          src={staticFile(imagePath)}
          muted
          style={{
            position: 'absolute',
            inset: '-4%',
            width: '108%',
            height: '108%',
            objectFit: 'cover',
            transform: `scale(${1 + progress * 0.12}) translate(${panX * progress}%, ${panY * progress}%)`,
          }}
        />
      ) : (
        <Img
          src={staticFile(imagePath)}
          alt=""
          style={{
            position: 'absolute',
            inset: '-4%',
            width: '108%',
            height: '108%',
            objectFit: 'cover',
            transform: `scale(${1 + progress * 0.18}) translate(${panX * progress}%, ${panY * progress}%)`,
          }}
        />
      )}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: isVideo
            ? 'linear-gradient(180deg, rgba(5,8,18,.35) 0%, rgba(5,8,18,.62) 52%, rgba(5,8,18,.92) 100%), radial-gradient(ellipse at center, rgba(5,8,18,.2) 0%, rgba(5,8,18,.65) 100%)'
            : 'linear-gradient(180deg, rgba(5,8,18,.25) 0%, rgba(5,8,18,.55) 54%, rgba(5,8,18,.9) 100%), radial-gradient(ellipse at center, transparent 10%, rgba(5,8,18,.4) 100%)',
        }}
      />
    </div>
  );
};
