import React from 'react';
import {Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {SceneComponentProps} from './types';

type Props = SceneComponentProps & {
  data: {
    language: string;
    code: string;
    highlightLines: number[];
    fatalLine?: number;
    errorBadge?: string;
  };
};

const renderCodeLine = (line: string, palette: string[], isFatal: boolean): React.ReactNode => {
  const parts = line.split(
    /(\/\/.*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b(?:const|let|var|return|function|class|if|else|await|async|import|from|export|true|false|null|fn|pub|mut|Result|Ok|panic)\b|\b\d+(?:\.\d+)?\b)/g,
  );
  return parts.map((part, index) => {
    let color = '#cbd5e1';
    if (part.startsWith('//')) color = '#64748b';
    else if (/^["'`]/.test(part)) color = isFatal ? '#f87171' : (palette[2] || '#fcd34d');
    else if (/^\d/.test(part)) color = isFatal ? '#fbbf24' : (palette[3] || '#a78bfa');
    else if (
      /^(const|let|var|return|function|class|if|else|await|async|import|from|export|true|false|null|fn|pub|mut|Result|Ok|panic)$/.test(
        part,
      )
    ) {
      color = isFatal ? '#f43f5e' : (palette[1] || '#818cf8');
    }
    return (
      <span
        key={index}
        style={{
          color,
          fontWeight: isFatal ? 700 : 500,
          textShadow: isFatal ? '0 0 12px rgba(244,63,94,0.6)' : undefined,
        }}
      >
        {part}
      </span>
    );
  });
};

export const CodeBlock: React.FC<Props> = ({
  data,
  palette,
  panelColor,
  cardRadius,
  portrait,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const lines = data.code.split('\n').slice(0, 32);
  const highlights = new Set(data.highlightLines);
  const fatalLineNumber = data.fatalLine || (data.highlightLines.length > 0 ? data.highlightLines[0] : null);
  const fatalLineIndex = fatalLineNumber ? fatalLineNumber - 1 : -1;

  // Frame timing for punch-in zoom
  const zoomStartFrame = Math.min(22, Math.floor(durationInFrames * 0.25));
  const zoomSpring = spring({
    frame: Math.max(0, frame - zoomStartFrame),
    fps,
    config: {damping: 13, stiffness: 180, mass: 0.6},
  });

  const isZoomActive = fatalLineIndex >= 0 && frame >= zoomStartFrame;
  const zoomProgress = fatalLineIndex >= 0 ? zoomSpring : 0;

  // Zoom scale: 1.0 -> 1.35x centered on fatal line
  const zoomScale = 1 + zoomProgress * 0.35;

  // Vertical offset to center the fatal line inside the container when zoomed
  const lineHeightPx = portrait ? 36 : 42;
  const targetOffsetY = fatalLineIndex >= 0
    ? (fatalLineIndex - (lines.length / 2)) * lineHeightPx * zoomProgress * -0.7
    : 0;

  // Pulse animation for fatal line
  const bugPulse = isZoomActive ? Math.sin((frame - zoomStartFrame) / 4) * 0.5 + 0.5 : 0;

  return (
    <div
      style={{
        width: '100%',
        maxWidth: portrait ? 920 : 1500,
        overflow: 'hidden',
        borderRadius: cardRadius,
        border: `1px solid ${isZoomActive ? `rgba(244,63,94,${0.6 + bugPulse * 0.4})` : `${palette[0]}88`}`,
        background: `${panelColor}e8`,
        boxShadow: isZoomActive
          ? `0 0 45px rgba(244,63,94,${0.35 + bugPulse * 0.25}), 0 24px 80px rgba(0,0,0,0.8)`
          : `0 24px 80px ${palette[0]}22`,
        fontFamily: 'Consolas, "JetBrains Mono", "Courier New", monospace',
        transition: 'border 0.2s ease, box-shadow 0.2s ease',
      }}
    >
      {/* Code Header Bar */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          padding: '16px 24px',
          color: isZoomActive ? '#f43f5e' : palette[0],
          borderBottom: `1px solid ${isZoomActive ? 'rgba(244,63,94,0.4)' : `${palette[0]}44`}`,
          fontSize: portrait ? 19 : 21,
          textTransform: 'uppercase',
          letterSpacing: 2,
        }}
      >
        <div style={{display: 'flex', alignItems: 'center', gap: 10}}>
          <span
            style={{
              width: 12,
              height: 12,
              borderRadius: '50%',
              background: isZoomActive ? '#f43f5e' : '#10b981',
              boxShadow: isZoomActive ? '0 0 12px #f43f5e' : '0 0 8px #10b981',
            }}
          />
          <span>{data.language || 'code'}</span>
        </div>
        {isZoomActive && (
          <span
            style={{
              color: '#f43f5e',
              fontSize: portrait ? 15 : 17,
              fontWeight: 800,
              background: 'rgba(244,63,94,0.18)',
              padding: '3px 10px',
              borderRadius: 6,
              border: '1px solid rgba(244,63,94,0.5)',
              letterSpacing: 1,
            }}
          >
            {data.errorBadge || '⚠️ LINE OF DEATH'}
          </span>
        )}
      </div>

      {/* Code Lines with Camera Punch-Zoom */}
      <div
        style={{
          padding: portrait ? '22px 18px 26px 8px' : '30px 32px',
          overflow: 'hidden',
          transform: `scale(${zoomScale}) translateY(${targetOffsetY}px)`,
          transformOrigin: 'center center',
          transition: 'transform 0.1s ease-out',
        }}
      >
        {lines.map((line, index) => {
          const lineNumber = index + 1;
          const isFatal = fatalLineNumber === lineNumber;
          const isHighlighted = highlights.has(lineNumber);

          // Dim other lines when zoom is focused on the fatal bug
          const dimOpacity = isZoomActive && !isFatal ? 0.3 : 1;

          const entranceOpacity = interpolate(frame, [index * 3, index * 3 + 12], [0.4, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          });

          return (
            <div
              key={lineNumber}
              style={{
                display: 'grid',
                gridTemplateColumns: '48px minmax(0, 1fr)',
                gap: 12,
                padding: '6px 10px',
                borderRadius: 8,
                background: isFatal
                  ? `rgba(244,63,94,${0.22 + bugPulse * 0.16})`
                  : isHighlighted
                    ? `${palette[1]}26`
                    : 'transparent',
                borderLeft: isFatal
                  ? `4px solid #f43f5e`
                  : isHighlighted
                    ? `3px solid ${palette[0]}`
                    : '4px solid transparent',
                opacity: entranceOpacity * dimOpacity,
                fontSize: portrait ? 18 : 23,
                lineHeight: 1.5,
                boxShadow: isFatal
                  ? `inset 0 0 20px rgba(244,63,94,${0.3 + bugPulse * 0.2})`
                  : undefined,
              }}
            >
              <span
                style={{
                  color: isFatal ? '#f43f5e' : '#64748b',
                  fontWeight: isFatal ? 800 : 400,
                  textAlign: 'right',
                }}
              >
                {lineNumber}
              </span>
              <span
                style={{
                  color: isFatal ? '#ffffff' : '#cbd5e1',
                  whiteSpace: 'pre-wrap',
                  overflowWrap: 'anywhere',
                }}
              >
                {line ? renderCodeLine(line, palette, isFatal) : ' '}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
