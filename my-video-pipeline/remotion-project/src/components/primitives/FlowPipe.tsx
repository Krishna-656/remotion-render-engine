import React from 'react';
import {useCurrentFrame} from 'remotion';

export type FlowPipeProps = {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  color?: string;
  packetColor?: string;
  packets?: number;
  speed?: number;
  curved?: boolean;
  strokeWidth?: number;
};

/**
 * Animated SVG data pipe with moving glowing packets between (x1, y1) and (x2, y2).
 * Designed to be rendered inside an <svg> element.
 */
export const FlowPipe: React.FC<FlowPipeProps> = ({
  x1,
  y1,
  x2,
  y2,
  color = '#38bdf8',
  packetColor = '#f8fafc',
  packets = 3,
  speed = 0.028,
  curved = true,
  strokeWidth = 3,
}) => {
  const frame = useCurrentFrame();
  const mx = (x1 + x2) / 2;
  const my = (y1 + y2) / 2;
  const cx = curved ? mx : mx;
  const cy = curved ? my - Math.max(24, Math.abs(x2 - x1) * 0.16) : my;
  const d = curved ? `M ${x1} ${y1} Q ${cx} ${cy} ${x2} ${y2}` : `M ${x1} ${y1} L ${x2} ${y2}`;

  const count = Math.max(1, Math.min(6, packets));
  return (
    <g>
      <path d={d} fill="none" stroke={color} strokeOpacity={0.28} strokeWidth={strokeWidth * 2.2} />
      <path
        d={d}
        fill="none"
        stroke={color}
        strokeWidth={strokeWidth}
        strokeDasharray="8 6"
        strokeDashoffset={-frame * 1.6}
      />
      {Array.from({length: count}, (_, i) => {
        const t = ((frame * speed + i / count) % 1 + 1) % 1;
        const oneMinusT = 1 - t;
        const px = curved
          ? oneMinusT * oneMinusT * x1 + 2 * oneMinusT * t * cx + t * t * x2
          : x1 + (x2 - x1) * t;
        const py = curved
          ? oneMinusT * oneMinusT * y1 + 2 * oneMinusT * t * cy + t * t * y2
          : y1 + (y2 - y1) * t;
        return (
          <g key={i}>
            <circle cx={px} cy={py} r={strokeWidth * 2.4} fill={color} fillOpacity={0.35} />
            <circle cx={px} cy={py} r={strokeWidth * 1.25} fill={packetColor} />
          </g>
        );
      })}
    </g>
  );
};
