import React from 'react';
import {Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';

export interface RollingMetricTickerProps {
  value: string | number;
  label: string;
  subtext?: string;
  palette: string[];
  portrait: boolean;
  durationInFrames?: number;
}

interface ParsedMetric {
  prefix: string;
  targetNumber: number;
  suffix: string;
  decimals: number;
  hasCommas: boolean;
  isNumeric: boolean;
}

export const parseMetricValue = (raw: string | number): ParsedMetric => {
  const str = String(raw).trim();
  // Match prefix (like $, €), number with optional decimals and commas, and suffix (like M, B, ms, %, etc.)
  const regex = /^([^0-9.-]*?)([-+]?[0-9,]+(?:\.[0-9]+)?)(.*)$/;
  const match = str.match(regex);

  if (!match) {
    return {
      prefix: '',
      targetNumber: 0,
      suffix: '',
      decimals: 0,
      hasCommas: false,
      isNumeric: false,
    };
  }

  const prefix = match[1] || '';
  const numStr = match[2].replace(/,/g, '');
  const suffix = match[3] || '';
  const targetNumber = parseFloat(numStr);
  const hasCommas = match[2].includes(',');

  const decimalPart = numStr.split('.')[1];
  const decimals = decimalPart ? decimalPart.length : 0;

  return {
    prefix,
    targetNumber: isNaN(targetNumber) ? 0 : targetNumber,
    suffix,
    decimals,
    hasCommas,
    isNumeric: !isNaN(targetNumber),
  };
};

export const RollingMetricTicker: React.FC<RollingMetricTickerProps> = ({
  value,
  label,
  subtext,
  palette,
  portrait,
  durationInFrames = 90,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const primaryColor = palette[0] || '#38bdf8';
  const secondaryColor = palette[1] || '#818cf8';
  const accentColor = palette[2] || '#f59e0b';

  const parsed = parseMetricValue(value);

  // Entrance spring animation
  const entrance = spring({
    frame,
    fps,
    config: {damping: 14, stiffness: 140, mass: 0.8},
  });

  // Roll duration: ~1.2s to 1.5s
  const rollDuration = Math.min(Math.max(30, Math.floor(durationInFrames * 0.55)), 55);
  const rollProgress = interpolate(frame, [6, rollDuration], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  // End impact snap
  const impactFrame = Math.max(0, frame - rollDuration);
  const impactPop = spring({
    frame: impactFrame,
    fps,
    config: {damping: 12, stiffness: 220, mass: 0.4},
  });

  // Compute displayed number
  let displayValueStr = String(value);
  if (parsed.isNumeric) {
    const currentNum = parsed.targetNumber * rollProgress;
    const formattedNum = parsed.decimals > 0
      ? currentNum.toFixed(parsed.decimals)
      : Math.floor(currentNum).toLocaleString(parsed.hasCommas ? 'en-US' : undefined);

    displayValueStr = `${parsed.prefix}${formattedNum}${parsed.suffix}`;
  }

  const containerScale = 0.85 + entrance * 0.15 + (frame >= rollDuration ? impactPop * 0.05 : 0);

  return (
    <div
      style={{
        width: '100%',
        maxWidth: portrait ? 880 : 1300,
        padding: portrait ? '40px 24px' : '50px 48px',
        textAlign: 'center',
        transform: `scale(${containerScale})`,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      {/* Dynamic Digital Metric Display */}
      <div
        style={{
          display: 'inline-flex',
          alignItems: 'baseline',
          justifyContent: 'center',
          color: primaryColor,
          fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "JetBrains Mono", sans-serif',
          fontWeight: 900,
          fontSize: portrait ? 96 : 140,
          lineHeight: 1,
          letterSpacing: -2,
          textShadow: `0 0 35px ${primaryColor}77, 0 10px 40px rgba(0,0,0,0.85)`,
          fontVariantNumeric: 'tabular-nums',
        }}
      >
        <span>{displayValueStr}</span>
      </div>

      {/* Animated Glowing Laser Divider */}
      <div
        style={{
          width: interpolate(frame, [4, rollDuration], [0, portrait ? 260 : 360], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.out(Easing.quad),
          }),
          height: 6,
          margin: '22px auto 0',
          borderRadius: 4,
          background: `linear-gradient(90deg, transparent, ${primaryColor}, ${secondaryColor}, transparent)`,
          boxShadow: `0 0 28px ${primaryColor}, 0 0 10px ${secondaryColor}`,
        }}
      />

      {/* Label Heading */}
      <div
        style={{
          marginTop: 24,
          fontWeight: 800,
          fontSize: portrait ? 36 : 46,
          color: '#ffffff',
          textTransform: 'uppercase',
          letterSpacing: 1.5,
          textShadow: '0 4px 20px rgba(0,0,0,0.9)',
          opacity: interpolate(frame, [8, 22], [0, 1], {extrapolateRight: 'clamp'}),
        }}
      >
        {label}
      </div>

      {/* Subtext description */}
      {subtext && (
        <div
          style={{
            marginTop: 14,
            maxWidth: 820,
            color: '#cbd5e1',
            fontSize: portrait ? 22 : 28,
            fontWeight: 500,
            lineHeight: 1.4,
            textShadow: '0 3px 15px rgba(0,0,0,0.95)',
            opacity: interpolate(frame, [14, 30], [0, 1], {extrapolateRight: 'clamp'}),
          }}
        >
          {subtext}
        </div>
      )}
    </div>
  );
};
