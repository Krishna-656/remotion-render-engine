import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';

export type CaptionScene = {
  fromFrame: number;
  durationInFrames: number;
  narration: string;
};

export type KineticSubtitlesProps = {
  scenes: CaptionScene[];
  palette: string[];
  portrait: boolean;
};

export const KineticSubtitles: React.FC<KineticSubtitlesProps> = ({
  scenes,
  palette,
  portrait,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  // Find active scene
  const activeScene = scenes.find(
    (s) => frame >= s.fromFrame && frame < s.fromFrame + s.durationInFrames,
  );

  if (!activeScene || !activeScene.narration) {
    return null;
  }

  const rawWords = activeScene.narration.trim().split(/\s+/).filter(Boolean);
  if (rawWords.length === 0) {
    return null;
  }

  const sceneDuration = activeScene.durationInFrames;
  const framesPerWord = sceneDuration / rawWords.length;
  const currentSceneFrame = frame - activeScene.fromFrame;

  // Active word index
  const activeWordIndex = Math.min(
    rawWords.length - 1,
    Math.max(0, Math.floor(currentSceneFrame / framesPerWord)),
  );

  // Chunk size: 3 words for portrait (Shorts/Reels), 4 words for landscape
  const chunkSize = portrait ? 3 : 4;
  const chunkIndex = Math.floor(activeWordIndex / chunkSize);
  const chunkStartIndex = chunkIndex * chunkSize;
  const currentChunk = rawWords.slice(chunkStartIndex, chunkStartIndex + chunkSize);

  const activeColor = '#FACC15'; // Electric viral yellow (Hormozi style)
  const accentBorder = palette && palette[0] ? palette[0] : '#6366f1';

  return (
    <div
      style={{
        position: 'absolute',
        bottom: portrait ? 360 : 110,
        left: 0,
        right: 0,
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        zIndex: 60,
        pointerEvents: 'none',
        padding: portrait ? '0 40px' : '0 100px',
      }}
    >
      <div
        style={{
          display: 'inline-flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          alignItems: 'center',
          gap: portrait ? '12px 14px' : '16px 20px',
          background: 'rgba(10, 15, 29, 0.72)',
          backdropFilter: 'blur(12px)',
          padding: portrait ? '14px 28px' : '16px 36px',
          borderRadius: portrait ? 28 : 22,
          border: `2px solid ${accentBorder}55`,
          boxShadow: '0 12px 40px rgba(0, 0, 0, 0.8), 0 0 24px rgba(0, 0, 0, 0.5)',
          maxWidth: portrait ? '92%' : '80%',
        }}
      >
        {currentChunk.map((word, localIdx) => {
          const globalIdx = chunkStartIndex + localIdx;
          const isActive = globalIdx === activeWordIndex;
          const wordStartFrame = Math.floor(globalIdx * framesPerWord);
          const timeSinceWordStart = Math.max(0, currentSceneFrame - wordStartFrame);

          // Spring punch when word starts
          const springBounce = spring({
            frame: timeSinceWordStart,
            fps,
            config: {
              damping: 10,
              mass: 0.4,
              stiffness: 240,
            },
          });

          const scale = isActive ? 1 + springBounce * 0.18 : 0.96;
          const cleanWord = word.toUpperCase();

          return (
            <span
              key={`${globalIdx}-${cleanWord}`}
              style={{
                fontFamily: 'Impact, "Montserrat", "Arial Black", sans-serif',
                fontWeight: 900,
                fontSize: portrait ? 46 : 52,
                letterSpacing: 1.5,
                lineHeight: 1.1,
                transform: `scale(${scale})`,
                transformOrigin: 'center bottom',
                color: isActive ? activeColor : '#FFFFFF',
                textShadow: isActive
                  ? '0 0 25px rgba(250, 204, 21, 0.9), 0 5px 15px rgba(0,0,0,0.95)'
                  : '0 4px 14px rgba(0, 0, 0, 0.9)',
                WebkitTextStroke: isActive ? '3.5px #000000' : '2.5px #000000',
                transition: 'color 0.1s ease',
                display: 'inline-block',
              }}
            >
              {cleanWord}
            </span>
          );
        })}
      </div>
    </div>
  );
};
