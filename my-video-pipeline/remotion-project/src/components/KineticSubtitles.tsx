import React, {useMemo} from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';

export type CaptionWord = {
  text: string;
  startMs: number;
  endMs: number;
  sceneIndex?: number;
};

export type CaptionScene = {
  fromFrame: number;
  durationInFrames: number;
  narration: string;
  captionNarration?: string;
  captions?: CaptionWord[];
};

export type KineticSubtitlesProps = {
  scenes: CaptionScene[];
  palette: string[];
  portrait: boolean;
  captions?: boolean;
  allCaptions?: CaptionWord[];
};

type CaptionChunk = {
  words: CaptionWord[];
  startMs: number;
  endMs: number;
  sceneIndex?: number;
};

export const KineticSubtitles: React.FC<KineticSubtitlesProps> = ({
  scenes,
  palette,
  portrait,
  captions = true,
  allCaptions,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  // If captions prop is false, do not render subtitles
  if (captions === false) {
    return null;
  }

  const currentTimeMs = Math.round((frame / fps) * 1000);

  // Find active scene
  const activeSceneIndex = scenes.findIndex(
    (s) => frame >= s.fromFrame && frame < s.fromFrame + s.durationInFrames,
  );
  const activeScene = activeSceneIndex >= 0 ? scenes[activeSceneIndex] : null;

  // Build words list: prefer real timestamps from activeScene.captions or allCaptions
  const wordsForScene = useMemo<CaptionWord[]>(() => {
    if (!activeScene) return [];

    if (activeScene.captions && activeScene.captions.length > 0) {
      return activeScene.captions;
    }

    if (allCaptions && allCaptions.length > 0 && activeSceneIndex >= 0) {
      const filtered = allCaptions.filter((w) => w.sceneIndex === activeSceneIndex);
      if (filtered.length > 0) {
        return filtered;
      }
    }

    // Fallback: estimate timestamps if real captions are absent
    const rawTokens = (activeScene.captionNarration || activeScene.narration || '').trim().split(/\s+/).filter(Boolean);
    if (rawTokens.length === 0) return [];

    const sceneStartMs = Math.round((activeScene.fromFrame / fps) * 1000);
    const sceneDurationMs = Math.round((activeScene.durationInFrames / fps) * 1000);
    const msPerWord = Math.max(50, Math.floor(sceneDurationMs / rawTokens.length));

    return rawTokens.map((token, idx) => ({
      text: token,
      startMs: sceneStartMs + idx * msPerWord,
      endMs: sceneStartMs + (idx + 1) * msPerWord,
      sceneIndex: activeSceneIndex,
    }));
  }, [activeScene, activeSceneIndex, allCaptions, fps]);

  // Break words into chunks at punctuation, pauses > 250ms, or max 3-4 words
  const chunks = useMemo<CaptionChunk[]>(() => {
    if (wordsForScene.length === 0) return [];

    const maxChunkWords = portrait ? 3 : 4;
    const result: CaptionChunk[] = [];
    let currentWords: CaptionWord[] = [];

    const punctRegex = /[.,!?;:—\-]$/;

    for (let i = 0; i < wordsForScene.length; i++) {
      const word = wordsForScene[i];
      currentWords.push(word);

      const hasPunctuation = punctRegex.test(word.text.trim());
      const nextWord = i + 1 < wordsForScene.length ? wordsForScene[i + 1] : null;
      const isPauseOver250ms = nextWord ? nextWord.startMs - word.endMs > 250 : false;
      const isMaxWords = currentWords.length >= maxChunkWords;

      if (hasPunctuation || isPauseOver250ms || isMaxWords || !nextWord) {
        result.push({
          words: currentWords,
          startMs: currentWords[0].startMs,
          endMs: currentWords[currentWords.length - 1].endMs,
          sceneIndex: activeSceneIndex,
        });
        currentWords = [];
      }
    }

    return result;
  }, [wordsForScene, portrait, activeSceneIndex]);

  // Find the active chunk for the current timestamp
  const activeChunk = useMemo<CaptionChunk | null>(() => {
    if (chunks.length === 0) return null;

    // Direct hit with hold buffer
    const hit = chunks.find(
      (c) => currentTimeMs >= c.startMs && currentTimeMs <= c.endMs + 180,
    );
    if (hit) return hit;

    // If between chunks inside active scene, hold the most recent chunk briefly
    const pastChunks = chunks.filter((c) => currentTimeMs >= c.endMs);
    if (pastChunks.length > 0) {
      const last = pastChunks[pastChunks.length - 1];
      if (currentTimeMs - last.endMs < 250) {
        return last;
      }
    }

    return null;
  }, [chunks, currentTimeMs]);

  if (!activeChunk || activeChunk.words.length === 0) {
    return null;
  }

  // Find active word inside activeChunk
  const activeWordIndex = Math.max(
    0,
    activeChunk.words.findIndex(
      (w) => currentTimeMs >= w.startMs && currentTimeMs <= w.endMs + 80,
    ),
  );

  const activeColor = '#FACC15'; // Viral electric yellow
  const secondaryHighlight = palette[0] || '#38BDF8';

  return (
    <div
      style={{
        position: 'absolute',
        // Safe zone offset: ~450px from bottom for 1080x1920 portrait shorts (comfortably above 380px platform UI)
        bottom: portrait ? 450 : 70,
        left: 0,
        right: 0,
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        zIndex: 80,
        pointerEvents: 'none',
        padding: portrait ? '0 56px' : '0 120px',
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
        {activeChunk.words.map((wordObj, localIdx) => {
          const isActive =
            localIdx === activeWordIndex ||
            (activeWordIndex === -1 && localIdx === activeChunk.words.length - 1);

          const wordStartFrame = Math.round((wordObj.startMs / 1000) * fps);
          const timeSinceWordStart = Math.max(0, frame - wordStartFrame);

          // Punchy spring bounce on active word
          const springBounce = spring({
            frame: timeSinceWordStart,
            fps,
            config: {
              damping: 12,
              mass: 0.35,
              stiffness: 260,
            },
          });

          const scale = isActive ? 1 + springBounce * 0.18 : 0.95;
          const cleanWord = wordObj.text
            .toUpperCase()
            .replace(/[.,/#!$%^&*;:{}=\-_`~()]/g, '');

          const wordColor = isActive
            ? localIdx % 2 === 0
              ? activeColor
              : secondaryHighlight
            : '#FFFFFF';

          return (
            <span
              key={`${localIdx}-${cleanWord}-${wordObj.startMs}`}
              style={{
                fontFamily:
                  '"Montserrat", "JetBrains Mono", "Noto Sans Telugu", -apple-system, sans-serif',
                fontWeight: 900,
                fontSize: portrait ? 52 : 58,
                letterSpacing: 2,
                lineHeight: 1.05,
                transform: `scale(${scale})`,
                transformOrigin: 'center bottom',
                color: wordColor,
                textShadow: isActive
                  ? `0 0 32px ${wordColor}CC, 0 6px 18px rgba(0, 0, 0, 0.95)`
                  : '0 4px 16px rgba(0, 0, 0, 0.95)',
                WebkitTextStroke: isActive ? '4px #000000' : '3px #000000',
                paintOrder: 'stroke fill',
                display: 'inline-block',
                filter: isActive
                  ? 'drop-shadow(0 4px 12px rgba(0,0,0,0.9))'
                  : 'none',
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
