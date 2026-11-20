import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {SceneComponentProps} from './types';

type Props = SceneComponentProps & {
  data: {language: string; code: string; highlightLines: number[]};
};

const renderCodeLine = (line: string, palette: string[]): React.ReactNode => {
  const parts = line.split(
    /(\/\/.*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b(?:const|let|var|return|function|class|if|else|await|async|import|from|export|true|false|null)\b|\b\d+(?:\.\d+)?\b)/g,
  );
  return parts.map((part, index) => {
    let color = '#cbd5e1';
    if (part.startsWith('//')) color = '#64748b';
    else if (/^["'`]/.test(part)) color = palette[2];
    else if (/^\d/.test(part)) color = palette[3];
    else if (/^(const|let|var|return|function|class|if|else|await|async|import|from|export|true|false|null)$/.test(part)) {
      color = palette[1];
    }
    return <span key={index} style={{color}}>{part}</span>;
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
  const lines = data.code.split('\n').slice(0, 32);
  const currentLine = Math.min(
    lines.length - 1,
    Math.floor((frame / Math.max(1, durationInFrames)) * lines.length),
  );
  const highlights = new Set(data.highlightLines);

  return (
    <div
      style={{
        width: '100%',
        maxWidth: portrait ? 900 : 1500,
        overflow: 'hidden',
        borderRadius: cardRadius,
        border: `1px solid ${palette[0]}88`,
        background: `${panelColor}e8`,
        boxShadow: `0 24px 80px ${palette[0]}22`,
        fontFamily: 'Consolas, "Courier New", monospace',
      }}
    >
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          padding: '16px 24px',
          color: palette[0],
          borderBottom: `1px solid ${palette[0]}44`,
          fontSize: portrait ? 19 : 21,
          textTransform: 'uppercase',
          letterSpacing: 2,
        }}
      >
        <span>{data.language}</span>
        <span style={{color: '#94a3b8'}}>Example</span>
      </div>
      <div
        style={{
          padding: portrait ? '22px 18px 26px 8px' : '30px 32px',
          overflow: 'hidden',
        }}
      >
        {lines.map((line, index) => {
          const lineNumber = index + 1;
          const emphasized = highlights.has(lineNumber) && currentLine >= index;
          const opacity = interpolate(frame, [index * 4, index * 4 + 12], [0.45, 1], {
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
                padding: '5px 8px',
                borderRadius: 6,
                background: emphasized ? `${palette[1]}26` : 'transparent',
                opacity,
                fontSize: portrait ? 17 : 22,
                lineHeight: 1.45,
              }}
            >
              <span style={{color: '#64748b', textAlign: 'right'}}>{lineNumber}</span>
              <span
                style={{
                  color: emphasized ? '#ffffff' : '#cbd5e1',
                  whiteSpace: 'pre-wrap',
                  overflowWrap: 'anywhere',
                }}
              >
                {line ? renderCodeLine(line, palette) : ' '}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
