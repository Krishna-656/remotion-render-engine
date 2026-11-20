import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {SceneComponentProps} from './types';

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
}) => {
  const frame = useCurrentFrame();
  const width = portrait ? 900 : 1450;
  const height = portrait ? 1120 : 700;
  const centerX = width / 2;
  const count = Math.max(1, data.nodes.length);
  const positions = new Map(
    data.nodes.map((node, index) => {
      const progress = (index + 0.5) / count;
      return [
        node.id,
        portrait
          ? {x: centerX, y: 80 + progress * (height - 160)}
          : {x: 100 + progress * (width - 200), y: height / 2},
      ];
    }),
  );
  const nodeWidth = portrait ? 590 : Math.min(280, width / Math.max(3, count + 1));
  const nodeHeight = portrait ? 118 : 128;
  const edgeLength = Math.max(1, 1500 / Math.max(1, data.edges.length));

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="xMidYMid meet"
      style={{width: '100%', maxWidth: width, maxHeight: '100%', overflow: 'visible'}}
    >
      <defs>
        <marker
          id="architecture-arrow"
          markerWidth="12"
          markerHeight="12"
          refX="10"
          refY="6"
          orient="auto"
        >
          <path d="M1 1L11 6L1 11Z" fill={palette[1]} />
        </marker>
      </defs>
      {data.edges.map((edge, index) => {
        const from = positions.get(edge.from);
        const to = positions.get(edge.to);
        if (!from || !to) return null;
        const reveal = interpolate(frame, [index * 8, index * 8 + 22], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        });
        const startX = from.x + (portrait ? 0 : nodeWidth / 2 - 18);
        const startY = from.y + (portrait ? nodeHeight / 2 - 12 : 0);
        const endX = to.x - (portrait ? 0 : nodeWidth / 2 - 22);
        const endY = to.y - (portrait ? nodeHeight / 2 - 12 : 0);
        const midX = (startX + endX) / 2;
        const midY = (startY + endY) / 2;
        const packetProgress = (frame / 54 + index * 0.37) % 1;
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
              strokeDashoffset={edgeLength * (1 - reveal)}
            />
            <circle
              cx={packetX}
              cy={packetY}
              r="9"
              fill={palette[0]}
              opacity={reveal}
            />
            {edge.label && (
              <text
                x={midX}
                y={midY - 18}
                textAnchor="middle"
                fill="#cbd5e1"
                fontSize={portrait ? 22 : 20}
              >
                {edge.label}
              </text>
            )}
          </g>
        );
      })}
      {data.nodes.map((node, index) => {
        const point = positions.get(node.id)!;
        const reveal = interpolate(frame, [index * 8 + 4, index * 8 + 19], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        });
        return (
          <g
            key={node.id}
            opacity={reveal}
            transform={`translate(${point.x} ${point.y}) scale(${0.82 + 0.18 * reveal})`}
          >
            <rect
              x={-nodeWidth / 2}
              y={-nodeHeight / 2}
              width={nodeWidth}
              height={nodeHeight}
              rx={cardRadius}
              fill={`${panelColor}e8`}
              stroke={palette[index % palette.length]}
              strokeWidth="4"
            />
            <circle cx={-nodeWidth / 2 + 34} cy="0" r="11" fill={palette[index % palette.length]} />
            <text
              x="10"
              y="8"
              textAnchor="middle"
              fill="white"
              fontSize={portrait ? 24 : 21}
              fontWeight="700"
            >
              {node.label}
            </text>
          </g>
        );
      })}
    </svg>
  );
};
