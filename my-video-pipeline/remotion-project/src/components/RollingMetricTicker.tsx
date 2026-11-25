import React from 'react';
import {Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {entranceSpringConfig, shadows, typography} from '../theme';

export interface RollingMetricTickerProps {
  value: string | number;
  label: string;
  subtext?: string;
  palette: string[];
  portrait: boolean;
  durationInFrames?: number;
  captions?: Array<{text: string; startMs: number; endMs: number}>;
  keywords?: string[];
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
  captions,
  keywords,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const primaryColor = palette[0] || '#38bdf8';
  const secondaryColor = palette[1] || '#818cf8';

  const parsed = parseMetricValue(value);

  // Entrance spring animation with overshoot
  const entrance = spring({
    frame,
    fps,
    config: entranceSpringConfig,
  });

  // Calculate roll duration from word timestamps if available
  let targetRollFrames = Math.min(Math.max(26, Math.floor(durationInFrames * 0.45)), 48);
  if (captions && captions.length > 2) {
    const sceneStartMs = captions[0].startMs;
    // Find caption representing the number or metric
    const numCap = captions.find(c => /\d/.test(c.text) || /million|thousand|billion|percent/i.test(c.text)) || captions[Math.min(3, captions.length - 1)];
    if (numCap) {
      targetRollFrames = Math.max(20, Math.min(durationInFrames - 15, Math.round(((numCap.endMs - sceneStartMs) / 1000) * fps)));
    }
  }

  const rollProgress = interpolate(frame, [4, targetRollFrames], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  // Zoom punch (1.00 to 1.06) on metric snap impact
  const impactFrame = Math.max(0, frame - targetRollFrames);
  const impactPop = spring({
    frame: impactFrame,
    fps,
    config: {damping: 10, stiffness: 220, mass: 0.5},
  });

  // Camera drift
  const drift = 1 + (frame / Math.max(1, durationInFrames)) * 0.03;

  // Compute displayed number
  let displayValueStr = String(value);
  if (parsed.isNumeric) {
    const currentNum = parsed.targetNumber * rollProgress;
    const formattedNum = parsed.decimals > 0
      ? currentNum.toFixed(parsed.decimals)
      : Math.floor(currentNum).toLocaleString(parsed.hasCommas ? 'en-US' : undefined);

    displayValueStr = `${parsed.prefix}${formattedNum}${parsed.suffix}`;
  }

  const containerScale = (0.88 + entrance * 0.12 + (frame >= targetRollFrames ? impactPop * 0.06 : 0)) * drift;

  return (
    <div
      style={{
        width: '100%',
        maxWidth: portrait ? 920 : 1380,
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
          fontFamily: typography.fontCode,
          fontWeight: typography.fontWeight.black,
          fontSize: portrait ? typography.fontSize.metricPortrait : typography.fontSize.metricLandscape,
          lineHeight: 1,
          letterSpacing: -2,
          textShadow: shadows.heroText(primaryColor),
          fontVariantNumeric: 'tabular-nums',
        }}
      >
        <span>{displayValueStr}</span>
      </div>

      {/* Animated Glowing Laser Divider */}
      <div
        style={{
          width: interpolate(frame, [4, targetRollFrames], [0, portrait ? 300 : 420], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.out(Easing.quad),
          }),
          height: 6,
          margin: '24px auto 0',
          borderRadius: 4,
          background: `linear-gradient(90deg, transparent, ${primaryColor}, ${secondaryColor}, transparent)`,
          boxShadow: `0 0 32px ${primaryColor}, 0 0 12px ${secondaryColor}`,
        }}
      />

      {/* Label Heading */}
      <div
        style={{
          marginTop: 26,
          fontWeight: typography.fontWeight.extrabold,
          fontSize: portrait ? typography.fontSize.titlePortrait : typography.fontSize.titleLandscape,
          color: '#ffffff',
          fontFamily: typography.fontHero,
          textTransform: 'uppercase',
          letterSpacing: 0,
          textShadow: shadows.text(primaryColor),
          opacity: interpolate(frame, [6, 18], [0, 1], {extrapolateRight: 'clamp'}),
        }}
      >
        {label}
      </div>

      {/* Subtext description (Body text strictly >= 40px) */}
      {subtext && (
        <div
          style={{
            marginTop: 18,
            maxWidth: 880,
            color: '#e2e8f0',
            fontFamily: typography.fontHero,
            fontSize: portrait ? typography.fontSize.bodyPortrait : typography.fontSize.bodyLandscape,
            fontWeight: typography.fontWeight.semibold,
            lineHeight: typography.lineHeight.snug,
            textShadow: '0 3px 20px rgba(0,0,0,0.95)',
            opacity: interpolate(frame, [12, 26], [0, 1], {extrapolateRight: 'clamp'}),
          }}
        >
          {subtext}
        </div>
      )}
    </div>
  );
};
