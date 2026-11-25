import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {SceneComponentProps} from './types';
import {entranceSpringConfig, shadows, typography} from '../theme';

type Props = SceneComponentProps & {
  data: {
    leftTitle: string;
    leftPoints: string[];
    rightTitle: string;
    rightPoints: string[];
  };
};

export const ComparisonCard: React.FC<Props> = ({
  data,
  palette,
  portrait,
  durationInFrames,
  captions,
  keywords,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const columns = portrait ? '1fr' : '1fr 1fr';
  const cards = [
    {title: data.leftTitle, points: data.leftPoints, color: palette[0]},
    {title: data.rightTitle, points: data.rightPoints, color: palette[1]},
  ];

  // Helper to get word-driven reveal frame
  const getRevealFrame = (cardIndex: number, pointIndex: number): number => {
    if (captions && captions.length > 1) {
      const sceneStartMs = captions[0].startMs;
      const targetIdx = Math.min(captions.length - 1, cardIndex * 3 + pointIndex * 2 + 1);
      const cap = captions[targetIdx];
      if (cap) {
        return Math.max(0, Math.round(((cap.startMs - sceneStartMs) / 1000) * fps));
      }
    }
    return 6 + cardIndex * 14 + pointIndex * 8;
  };

  // Highlight sweep position (moves continuously across cards)
  const sweepPos = interpolate(frame % 70, [0, 70], [-50, 150]);

  // Subtle slow continuous drift
  const drift = 1 + (frame / Math.max(1, durationInFrames)) * 0.025;

  return (
    <div
      style={{
        width: '100%',
        maxWidth: portrait ? 940 : 1540,
        display: 'grid',
        gridTemplateColumns: columns,
        gap: portrait ? 30 : 48,
        alignContent: 'center',
        transform: `scale(${drift})`,
      }}
    >
      {cards.map((card, cardIndex) => {
        const cardRevealFrame = getRevealFrame(cardIndex, 0);
        const cardSpring = spring({
          frame: Math.max(0, frame - cardRevealFrame),
          fps,
          config: entranceSpringConfig,
        });

        return (
          <div
            key={card.title}
            style={{
              position: 'relative',
              overflow: 'hidden',
              padding: portrait ? '28px 32px' : '36px 42px',
              borderRadius: 24,
              borderLeft: `6px solid ${card.color}`,
              borderTop: `1px solid ${card.color}44`,
              borderRight: `1px solid ${card.color}22`,
              borderBottom: `1px solid ${card.color}22`,
              background: `linear-gradient(135deg, ${card.color}1f 0%, rgba(15,23,42,0.85) 60%, rgba(11,17,36,0.95) 100%)`,
              boxShadow: shadows.card,
              opacity: interpolate(cardSpring, [0, 0.2, 1], [0, 0.8, 1]),
              transform: `translateY(${(1 - cardSpring) * 35}px) scale(${0.96 + cardSpring * 0.04})`,
            }}
          >
            {/* Highlight sweep effect */}
            <div
              style={{
                position: 'absolute',
                top: 0,
                bottom: 0,
                left: `${sweepPos}%`,
                width: '35%',
                background: `linear-gradient(90deg, transparent 0%, ${card.color}1a 50%, transparent 100%)`,
                transform: 'skewX(-20deg)',
                pointerEvents: 'none',
              }}
            />

            <div
              style={{
                fontSize: portrait ? 44 : 48,
                fontWeight: typography.fontWeight.extrabold,
                color: card.color,
                marginBottom: 20,
                fontFamily: typography.fontHero,
                letterSpacing: -1,
                textShadow: shadows.text(card.color),
              }}
            >
              {card.title}
            </div>

            {card.points.map((point, pointIndex) => {
              const pointRevealFrame = getRevealFrame(cardIndex, pointIndex + 1);
              const pointSpring = spring({
                frame: Math.max(0, frame - pointRevealFrame),
                fps,
                config: entranceSpringConfig,
              });

              return (
                <div
                  key={`${point}-${pointIndex}`}
                  style={{
                    display: 'flex',
                    gap: 18,
                    alignItems: 'center',
                    marginTop: 18,
                    color: '#f8fafc',
                    fontFamily: typography.fontHero,
                    fontSize: portrait ? typography.fontSize.bodyPortrait : typography.fontSize.bodyLandscape,
                    fontWeight: typography.fontWeight.semibold,
                    lineHeight: typography.lineHeight.snug,
                    opacity: interpolate(pointSpring, [0, 0.2, 1], [0, 0.7, 1]),
                    transform: `translateX(${(1 - pointSpring) * 25}px)`,
                  }}
                >
                  <span
                    style={{
                      width: 14,
                      height: 14,
                      flexShrink: 0,
                      borderRadius: '50%',
                      background: card.color,
                      boxShadow: `0 0 18px ${card.color}`,
                    }}
                  />
                  <span>{point}</span>
                </div>
              );
            })}

            {/* Continuous bottom laser line */}
            <div
              style={{
                height: 4,
                width: `${Math.min(100, (frame / Math.max(1, durationInFrames)) * 100)}%`,
                background: `linear-gradient(90deg, ${card.color}, ${palette[2] || card.color})`,
                marginTop: 26,
                borderRadius: 4,
                boxShadow: `0 0 12px ${card.color}88`,
              }}
            />
          </div>
        );
      })}
    </div>
  );
};
