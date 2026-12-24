import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';

export type TimelineStep = {
  title: string;
  detail?: string;
  badge?: string;
};

export type TimelineSequenceProps = {
  steps: TimelineStep[];
  accentColor?: string;
  surfaceColor?: string;
  durationInFrames: number;
};

/**
 * Animated request/execution timeline with an active step highlight pulse.
 */
export const TimelineSequence: React.FC<TimelineSequenceProps> = ({
  steps,
  accentColor = '#38bdf8',
  surfaceColor = 'rgba(20, 28, 48, 0.92)',
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const safeSteps = steps.slice(0, 5);
  const stepSpan = Math.max(12, Math.floor(durationInFrames / Math.max(1, safeSteps.length)));
  const activeIndex = Math.min(safeSteps.length - 1, Math.floor(frame / stepSpan));

  return (
    <div style={{display: 'flex', flexDirection: 'column', gap: 14, width: '100%'}}>
      {safeSteps.map((step, idx) => {
        const enter = spring({
          frame: Math.max(0, frame - idx * 5),
          fps,
          config: {damping: 15, stiffness: 130},
        });
        const isActive = idx === activeIndex;
        return (
          <div
            key={`${step.title}-${idx}`}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 16,
              padding: '14px 18px',
              borderRadius: 14,
              backgroundColor: surfaceColor,
              border: `1.5px solid ${isActive ? accentColor : `${accentColor}33`}`,
              transform: `translateX(${(1 - enter) * 22}px)`,
              opacity: Math.max(0.45, enter),
            }}
          >
            <div
              style={{
                width: 36,
                height: 36,
                borderRadius: 999,
                backgroundColor: isActive ? accentColor : `${accentColor}26`,
                color: isActive ? '#050814' : accentColor,
                fontWeight: 900,
                fontSize: 18,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              {idx + 1}
            </div>
            <div style={{flex: 1}}>
              <div style={{color: '#f8fafc', fontSize: 22, fontWeight: 700}}>{step.title}</div>
              {step.detail && (
                <div style={{color: '#94a3b8', fontSize: 17, marginTop: 2}}>{step.detail}</div>
              )}
            </div>
            {step.badge && (
              <span
                style={{
                  padding: '4px 10px',
                  borderRadius: 8,
                  backgroundColor: `${accentColor}22`,
                  color: accentColor,
                  fontSize: 15,
                  fontWeight: 700,
                }}
              >
                {step.badge}
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
};
