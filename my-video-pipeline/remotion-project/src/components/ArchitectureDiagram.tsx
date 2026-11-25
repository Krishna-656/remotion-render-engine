import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {SceneComponentProps} from './types';
import {entranceSpringConfig, shadows, typography} from '../theme';

type Props = SceneComponentProps & {
  data: {
    nodes: Array<{id: string; label: string}>;
    edges: Array<{from: string; to: string; label?: string}>;
  };
};

export const ArchitectureDiagram: React.FC<Props> = ({
  data,
  palette,
  panelColor,
  cardRadius,
  portrait,
  durationInFrames,
  captions,
  keywords,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const width = portrait ? 940 : 1500;
  const height = portrait ? 1160 : 720;
  const centerX = width / 2;
  const count = Math.max(1, data.nodes.length);
  const positions = new Map(
    data.nodes.map((node, index) => {
      const progress = (index + 0.5) / count;
      return [
        node.id,
        portrait
          ? {x: centerX, y: 120 + progress * (height - 240)}
          : {x: 140 + progress * (width - 280), y: height / 2},
      ];
    }),
  );
  const nodeWidth = portrait ? 640 : Math.min(300, width / Math.max(3, count + 1));
  const nodeHeight = portrait ? 128 : 138;
  const edgeLength = Math.max(1, 1500 / Math.max(1, data.edges.length));

  // Determine reveal timing from captions if available
  const getNodeRevealFrame = (index: number): number => {
    if (captions && captions.length > 1) {
      const sceneStartMs = captions[0].startMs;
      const targetIdx = Math.min(captions.length - 1, index * 2 + 1);
      const cap = captions[targetIdx];
      if (cap) {
        return Math.max(0, Math.round(((cap.startMs - sceneStartMs) / 1000) * fps));
      }
    }
    return 6 + index * 8;
  };

  // Continuous subtle camera drift
  const drift = 1 + (frame / Math.max(1, durationInFrames)) * 0.025;

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="xMidYMid meet"
      style={{
        width: '100%',
        maxWidth: width,
        maxHeight: '100%',
        overflow: 'visible',
        transform: `scale(${drift})`,
      }}
    >
      <defs>
        <marker
          id="architecture-arrow"
          markerWidth="14"
          markerHeight="14"
          refX="11"
          refY="7"
          orient="auto"
        >
          <path d="M1 1L12 7L1 13Z" fill={palette[1]} />
        </marker>
      </defs>

      {/* Render Edges */}
      {data.edges.map((edge, index) => {
        const from = positions.get(edge.from);
        const to = positions.get(edge.to);
        if (!from || !to) return null;
        const edgeRevealFrame = getNodeRevealFrame(index) + 4;
        const edgeSpring = spring({
          frame: Math.max(0, frame - edgeRevealFrame),
          fps,
          config: entranceSpringConfig,
        });

        const startX = from.x + (portrait ? 0 : nodeWidth / 2 - 18);
        const startY = from.y + (portrait ? nodeHeight / 2 - 12 : 0);
        const endX = to.x - (portrait ? 0 : nodeWidth / 2 - 22);
        const endY = to.y - (portrait ? nodeHeight / 2 - 12 : 0);
        const midX = (startX + endX) / 2;
        const midY = (startY + endY) / 2;
        const packetProgress = (frame / 48 + index * 0.33) % 1;
        const packetX = startX + (endX - startX) * packetProgress;
        const packetY = startY + (endY - startY) * packetProgress;

        return (
          <g key={`${edge.from}-${edge.to}-${index}`}>
            <path
              d={`M${startX} ${startY}L${endX} ${endY}`}
              fill="none"
              stroke={palette[1]}
              strokeWidth="5"
              markerEnd="url(#architecture-arrow)"
              strokeDasharray={edgeLength}
              strokeDashoffset={edgeLength * (1 - edgeSpring)}
              opacity={edgeSpring}
            />
            <circle
              cx={packetX}
              cy={packetY}
              r="10"
              fill={palette[0]}
              opacity={edgeSpring}
              filter={`drop-shadow(0 0 10px ${palette[0]})`}
            />
            {edge.label && (
              <text
                x={midX + (portrait ? 36 : 0)}
                y={midY - (portrait ? 0 : 18)}
                textAnchor={portrait ? 'start' : 'middle'}
                fill="#cbd5e1"
                fontFamily={typography.fontHero}
                fontSize={portrait ? 28 : 24}
                fontWeight="700"
                opacity={edgeSpring}
              >
                {edge.label}
              </text>
            )}
          </g>
        );
      })}

      {/* Render Nodes */}
      {data.nodes.map((node, index) => {
        const point = positions.get(node.id)!;
        const nodeRevealFrame = getNodeRevealFrame(index);
        const nodeSpring = spring({
          frame: Math.max(0, frame - nodeRevealFrame),
          fps,
          config: entranceSpringConfig,
        });

        const isKeyword = keywords?.some(kw => node.label.toLowerCase().includes(kw.toLowerCase()));
        const highlightColor = isKeyword ? palette[2] || palette[0] : palette[index % palette.length];

        return (
          <g
            key={node.id}
            opacity={nodeSpring}
            transform={`translate(${point.x} ${point.y}) scale(${0.86 + 0.14 * nodeSpring})`}
          >
            <rect
              x={-nodeWidth / 2}
              y={-nodeHeight / 2}
              width={nodeWidth}
              height={nodeHeight}
              rx={cardRadius || 24}
              fill={`${panelColor}f0`}
              stroke={highlightColor}
              strokeWidth="4"
              filter="drop-shadow(0 16px 36px rgba(0,0,0,0.7))"
            />
            <circle
              cx={-nodeWidth / 2 + 38}
              cy="0"
              r="12"
              fill={highlightColor}
              filter={`drop-shadow(0 0 8px ${highlightColor})`}
            />
            <text
              x="16"
              y="11"
              textAnchor="middle"
              fill="#ffffff"
              fontFamily={typography.fontHero}
              fontSize={portrait ? 40 : 32} // Body text at least 40px in portrait!
              fontWeight="800"
            >
              {node.label}
            </text>
          </g>
        );
      })}
    </svg>
  );
};
