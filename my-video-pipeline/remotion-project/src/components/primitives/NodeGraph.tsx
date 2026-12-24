import React from 'react';
import {useCurrentFrame} from 'remotion';
import {FlowPipe} from './FlowPipe';

export type GraphNode = {
  id: string;
  label: string;
};

export type NodeGraphProps = {
  nodes: GraphNode[];
  accentColor?: string;
  secondaryColor?: string;
  width?: number;
  height?: number;
};

/**
 * Auto-arranged SVG cluster topology with animated FlowPipe edges and pulse rings.
 */
export const NodeGraph: React.FC<NodeGraphProps> = ({
  nodes,
  accentColor = '#38bdf8',
  secondaryColor = '#818cf8',
  width = 760,
  height = 420,
}) => {
  const frame = useCurrentFrame();
  const safeNodes = nodes.slice(0, 6);
  if (safeNodes.length === 0) {
    return null;
  }

  const cx = width / 2;
  const cy = height / 2;
  const rx = width * 0.34;
  const ry = height * 0.32;

  const positions = safeNodes.map((_, idx) => {
    if (safeNodes.length === 1) {
      return {x: cx, y: cy};
    }
    const angle = (idx / safeNodes.length) * Math.PI * 2 - Math.PI / 2;
    return {
      x: cx + Math.cos(angle) * rx,
      y: cy + Math.sin(angle) * ry,
    };
  });

  const activeIdx = Math.floor(frame / 18) % safeNodes.length;

  return (
    <svg viewBox={`0 0 ${width} ${height}`} style={{width: '100%', height: 'auto', overflow: 'visible'}}>
      {positions.map((pos, idx) => {
        const next = positions[(idx + 1) % positions.length];
        if (positions.length <= 1) return null;
        return (
          <FlowPipe
            key={`edge-${idx}`}
            x1={pos.x}
            y1={pos.y}
            x2={next.x}
            y2={next.y}
            color={idx % 2 === 0 ? accentColor : secondaryColor}
            packets={2}
            curved={true}
          />
        );
      })}

      {safeNodes.map((node, idx) => {
        const pos = positions[idx];
        const isActive = idx === activeIdx;
        const pulse = isActive ? 1 + (Math.sin(frame / 4) + 1) * 0.08 : 1;
        return (
          <g key={node.id} transform={`translate(${pos.x}, ${pos.y}) scale(${pulse})`}>
            <circle
              r={46}
              fill="#0f172a"
              stroke={isActive ? accentColor : secondaryColor}
              strokeWidth={isActive ? 3.5 : 2}
            />
            <text
              textAnchor="middle"
              dominantBaseline="central"
              fill="#f8fafc"
              fontSize={16}
              fontWeight={700}
            >
              {node.label.slice(0, 14)}
            </text>
          </g>
        );
      })}
    </svg>
  );
};
