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

  // Chunk size: 2-3 words for punchy viral short-form delivery
  const chunkSize = portrait ? 3 : 4;
  const chunkIndex = Math.floor(activeWordIndex / chunkSize);
  const chunkStartIndex = chunkIndex * chunkSize;
  const currentChunk = rawWords.slice(chunkStartIndex, chunkStartIndex + chunkSize);

  const activeColor = '#FACC15'; // Electric viral yellow (Hormozi / MrBeast style)
  const secondaryHighlight = palette[0] || '#38BDF8';

  return (
    <div
      style={{
        position: 'absolute',
        bottom: portrait ? 280 : 80,
        left: 0,
        right: 0,
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        zIndex: 80,
        pointerEvents: 'none',
        padding: portrait ? '0 48px' : '0 120px',
      }}
    >
      <div
        style={{
          display: 'inline-flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          alignItems: 'center',
          gap: portrait ? '14px 18px' : '18px 24px',
          maxWidth: '100%',
        }}
      >
        {currentChunk.map((word, localIdx) => {
          const globalIdx = chunkStartIndex + localIdx;
          const isActive = globalIdx === activeWordIndex;
          const wordStartFrame = Math.floor(globalIdx * framesPerWord);
          const timeSinceWordStart = Math.max(0, currentSceneFrame - wordStartFrame);

          // Punchy spring bounce on the active word
          const springBounce = spring({
            frame: timeSinceWordStart,
            fps,
            config: {
              damping: 11,
              mass: 0.35,
              stiffness: 280,
            },
          });

          const scale = isActive ? 1 + springBounce * 0.22 : 0.95;
          const cleanWord = word.toUpperCase().replace(/[.,/#!$%^&*;:{}=\-_`~()]/g, '');

          // Highlight color: alternate between viral yellow and cyan/accent
          const wordColor = isActive
            ? (globalIdx % 2 === 0 ? activeColor : secondaryHighlight)
            : '#FFFFFF';

          return (
            <span
              key={`${globalIdx}-${cleanWord}`}
              style={{
                fontFamily: '"Montserrat", "Impact", "Arial Black", "Noto Sans Telugu", "Gautami", "Nirmala UI", -apple-system, sans-serif',
                fontWeight: 900,
                fontSize: portrait ? 54 : 60,
                letterSpacing: 2,
                lineHeight: 1.05,
                transform: `scale(${scale})`,
                transformOrigin: 'center bottom',
                color: wordColor,
                textShadow: isActive
                  ? `0 0 35px ${wordColor}CC, 0 6px 18px rgba(0, 0, 0, 0.95)`
                  : '0 4px 16px rgba(0, 0, 0, 0.95)',
                WebkitTextStroke: isActive ? '4px #000000' : '3px #000000',
                paintOrder: 'stroke fill',
                display: 'inline-block',
                filter: isActive ? 'drop-shadow(0 4px 12px rgba(0,0,0,0.9))' : 'none',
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
