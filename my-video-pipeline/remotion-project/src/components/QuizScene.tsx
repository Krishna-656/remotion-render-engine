import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {QuizSceneData, SceneComponentProps} from './types';

type QuizSceneProps = SceneComponentProps & {
  data: QuizSceneData;
};

const OPTION_LETTERS = ['A', 'B', 'C'] as const;

export const QuizScene: React.FC<QuizSceneProps> = ({
  data,
  palette,
  panelColor,
  surfaceColor,
  cardRadius,
  portrait,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const accent = palette[0] ?? '#38bdf8';
  const secondary = palette[1] ?? '#818cf8';
  const options = (data.options ?? []).slice(0, 3);
  const progress = interpolate(frame, [0, Math.max(1, durationInFrames - 1)], [100, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill
      style={{
        justifyContent: 'center',
        alignItems: 'center',
        paddingTop: portrait ? 180 : 80,
        paddingBottom: portrait ? 420 : 160,
        paddingLeft: portrait ? 56 : 110,
        paddingRight: portrait ? 56 : 110,
      }}
    >
      <div
        style={{
          width: '100%',
          maxWidth: portrait ? 920 : 1080,
          backgroundColor: panelColor || 'rgba(13, 18, 32, 0.94)',
          border: `2px solid ${accent}55`,
          borderRadius: Math.max(18, cardRadius),
          padding: portrait ? '34px 32px' : '38px 46px',
          boxShadow: `0 22px 60px rgba(0, 0, 0, 0.55), 0 0 28px ${accent}22`,
        }}
      >
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            marginBottom: 18,
          }}
        >
          <span
            style={{
              display: 'inline-block',
              padding: '6px 14px',
              borderRadius: 999,
              backgroundColor: `${accent}22`,
              border: `1px solid ${accent}66`,
              color: accent,
              fontSize: portrait ? 20 : 18,
              fontWeight: 800,
              letterSpacing: 1.5,
              textTransform: 'uppercase',
            }}
          >
            QUICK CHECK
          </span>
          <span
            style={{
              color: secondary,
              fontSize: portrait ? 20 : 18,
              fontWeight: 700,
            }}
          >
            COMMENT A / B / C
          </span>
        </div>

        <div
          style={{
            color: '#f8fafc',
            fontSize: portrait ? 38 : 36,
            fontWeight: 800,
            lineHeight: 1.25,
            marginBottom: 24,
          }}
        >
          {data.question}
        </div>

        <div style={{display: 'flex', flexDirection: 'column', gap: portrait ? 14 : 12}}>
          {options.map((opt, idx) => {
            const enter = spring({
              frame: Math.max(0, frame - idx * 4),
              fps,
              config: {damping: 14, stiffness: 150},
            });
            const letter = OPTION_LETTERS[idx] ?? 'A';
            return (
              <div
                key={`${letter}-${idx}`}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 18,
                  padding: portrait ? '16px 20px' : '14px 20px',
                  borderRadius: 14,
                  backgroundColor: surfaceColor || 'rgba(24, 32, 54, 0.92)',
                  border: `1.5px solid ${accent}44`,
                  transform: `translateY(${(1 - enter) * 18}px) scale(${0.96 + enter * 0.04})`,
                  opacity: Math.max(0.5, enter),
                }}
              >
                <span
                  style={{
                    width: portrait ? 46 : 42,
                    height: portrait ? 46 : 42,
                    borderRadius: 10,
                    backgroundColor: accent,
                    color: '#060913',
                    fontSize: portrait ? 24 : 22,
                    fontWeight: 900,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexShrink: 0,
                  }}
                >
                  {letter}
                </span>
                <span
                  style={{
                    color: '#e2e8f0',
                    fontSize: portrait ? 26 : 24,
                    fontWeight: 600,
                    lineHeight: 1.25,
                  }}
                >
                  {opt}
                </span>
              </div>
            );
          })}
        </div>

        <div
          style={{
            marginTop: 22,
            height: 6,
            borderRadius: 999,
            backgroundColor: 'rgba(148, 163, 184, 0.2)',
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              width: `${progress}%`,
              height: '100%',
              background: `linear-gradient(90deg, ${accent}, ${secondary})`,
            }}
          />
        </div>

        <div
          style={{
            marginTop: 14,
            color: '#cbd5e1',
            fontSize: portrait ? 22 : 20,
            fontWeight: 600,
            textAlign: 'center',
          }}
        >
          {data.ctaText || 'Comment A, B, or C for the answer + guide'}
        </div>
      </div>
    </AbsoluteFill>
  );
};
