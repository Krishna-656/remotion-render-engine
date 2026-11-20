import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {SceneComponentProps} from './types';

type Props = SceneComponentProps & {
  data: {
    leftTitle: string;
    leftPoints: string[];
    rightTitle: string;
    rightPoints: string[];
  };
};

const reveal = (frame: number, start: number): number =>
  interpolate(frame, [start, start + 18], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

export const ComparisonCard: React.FC<Props> = ({
  data,
  palette,
  portrait,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const columns = portrait ? '1fr' : '1fr 1fr';
  const cards = [
    {title: data.leftTitle, points: data.leftPoints, color: palette[0]},
    {title: data.rightTitle, points: data.rightPoints, color: palette[1]},
  ];

  return (
    <div
      style={{
        width: '100%',
        maxWidth: portrait ? 820 : 1500,
        display: 'grid',
        gridTemplateColumns: columns,
        gap: portrait ? 22 : 42,
        alignContent: 'center',
      }}
    >
      {cards.map((card, cardIndex) => (
        <div
          key={card.title}
          style={{
            padding: portrait ? '20px 24px' : '28px 34px',
            borderLeft: `4px solid ${card.color}`,
            background: `linear-gradient(90deg, ${card.color}22, transparent 82%)`,
            opacity: reveal(frame, cardIndex * 12),
            transform: `translateY(${(1 - reveal(frame, cardIndex * 12)) * 28}px)`,
          }}
        >
          <div
            style={{
              fontSize: portrait ? 30 : 36,
              fontWeight: 800,
              color: card.color,
              marginBottom: 22,
            }}
          >
            {card.title}
          </div>
          {card.points.map((point, pointIndex) => (
            <div
              key={`${point}-${pointIndex}`}
              style={{
                display: 'flex',
                gap: 16,
                alignItems: 'flex-start',
                marginTop: 16,
                color: '#f8fafc',
                fontSize: portrait ? 23 : 26,
                lineHeight: 1.3,
                opacity: reveal(frame, 12 + cardIndex * 12 + pointIndex * 8),
                transform: `translateX(${(1 - reveal(frame, 12 + cardIndex * 12 + pointIndex * 8)) * 18}px)`,
              }}
            >
              <span
                style={{
                  width: 10,
                  height: 10,
                  flexShrink: 0,
                  marginTop: 9,
                  borderRadius: '50%',
                  background: card.color,
                  boxShadow: `0 0 16px ${card.color}88`,
                }}
              />
              <span>{point}</span>
            </div>
          ))}
          <div
            style={{
              height: 3,
              width: `${Math.min(100, (frame / Math.max(1, durationInFrames)) * 100)}%`,
              background: card.color,
              marginTop: 26,
              borderRadius: 3,
            }}
          />
        </div>
      ))}
    </div>
  );
};
