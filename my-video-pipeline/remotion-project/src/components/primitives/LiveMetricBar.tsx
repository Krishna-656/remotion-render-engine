import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';

export type LiveMetricBarProps = {
  label: string;
  value: number;
  maxValue?: number;
  unit?: string;
  color?: string;
  delayFrames?: number;
  surfaceColor?: string;
};

/**
 * Animated progress/comparison bar with a live counting metric readout.
 */
export const LiveMetricBar: React.FC<LiveMetricBarProps> = ({
  label,
  value,
  maxValue = 100,
  unit = '',
  color = '#38bdf8',
  delayFrames = 0,
  surfaceColor = 'rgba(24, 32, 54, 0.9)',
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const progress = spring({
    frame: Math.max(0, frame - delayFrames),
    fps,
    config: {damping: 16, stiffness: 110},
  });
  const safeMax = Math.max(1, maxValue);
  const ratio = Math.max(0, Math.min(1, value / safeMax));
  const animatedPct = interpolate(progress, [0, 1], [6, ratio * 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const displayedVal = Math.round(value * progress);

  return (
    <div style={{width: '100%'}}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'baseline',
          marginBottom: 8,
        }}
      >
        <span style={{color: '#e2e8f0', fontSize: 22, fontWeight: 700}}>{label}</span>
        <span style={{color, fontSize: 24, fontWeight: 900, fontVariantNumeric: 'tabular-nums'}}>
          {displayedVal}
          {unit}
        </span>
      </div>
      <div
        style={{
          width: '100%',
          height: 18,
          borderRadius: 999,
          backgroundColor: surfaceColor,
          border: `1px solid ${color}44`,
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            width: `${animatedPct}%`,
            height: '100%',
            borderRadius: 999,
            backgroundColor: color,
          }}
        />
      </div>
    </div>
  );
};
