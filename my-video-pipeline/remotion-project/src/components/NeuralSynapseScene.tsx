import React from 'react';
import {
  Easing,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {NeuralSynapseData, SceneComponentProps} from './types';

interface NeuralSynapseSceneProps extends SceneComponentProps {
  data: NeuralSynapseData;
}

export const NeuralSynapseScene: React.FC<NeuralSynapseSceneProps> = ({
  data,
  palette,
  portrait,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const entrance = spring({
    frame,
    fps,
    config: {damping: 14, mass: 0.85, stiffness: 90},
  });

  const primary = palette[0] || '#38bdf8';
  const secondary = palette[1] || '#c084fc';
  const accent = palette[2] || '#f59e0b';
  const neonCyan = '#06b6d4';
  const neonPink = '#ec4899';

  // Layer configuration: 4 architectural layers
  const layerCounts = [3, 4, 4, 3];
  const layerLabels = ['INPUT X', 'QUERY (Q)', 'KEY (K)', 'OUTPUT V'];
  const layerXPositions = [110, 310, 510, 710];

  const layers = layerCounts.map((count, layerIdx) => {
    const x = layerXPositions[layerIdx];
    const totalHeight = 440;
    const startY = 180 + (totalHeight - (count - 1) * 90) / 2;
    return Array.from({length: count}).map((_, nodeIdx) => ({
      x,
      y: startY + nodeIdx * 90 + Math.sin(frame / 20 + layerIdx + nodeIdx) * 5,
      layerIdx,
      nodeIdx,
    }));
  });

  // Signal propagation cycle (35 frames per wave)
  const propagationCycle = 35;
  const signalPhase = (frame % propagationCycle) / propagationCycle;

  // Active layer determined by signal phase
  const activeLayer = Math.min(3, Math.floor(signalPhase * 4));

  return (
    <div
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        overflow: 'hidden',
      }}
    >
      {/* Top Header Badge */}
      <div
        style={{
          position: 'absolute',
          top: portrait ? 130 : 50,
          textAlign: 'center',
          zIndex: 10,
          opacity: interpolate(frame, [0, 15], [0, 1], {extrapolateRight: 'clamp'}),
          transform: `translateY(${interpolate(frame, [0, 15], [-20, 0], {extrapolateRight: 'clamp'})}px)`,
        }}
      >
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 10,
            padding: '8px 22px',
            borderRadius: 9999,
            backgroundColor: 'rgba(15, 23, 42, 0.88)',
            border: `1.5px solid ${secondary}66`,
            color: secondary,
            fontSize: 13,
            fontWeight: 800,
            letterSpacing: '0.16em',
            textTransform: 'uppercase',
            boxShadow: '0 8px 30px rgba(0, 0, 0, 0.7)',
          }}
        >
          <span style={{width: 8, height: 8, borderRadius: '50%', background: secondary, boxShadow: `0 0 12px ${secondary}`}} />
          {data.title || 'Synaptic Neural Architecture'}
        </div>
      </div>

      {/* 3Blue1Brown Style Synapse Canvas */}
      <div
        style={{
          position: 'relative',
          width: portrait ? 920 : 1100,
          height: portrait ? 820 : 680,
          transform: `scale(${entrance})`,
        }}
      >
        <svg
          viewBox="0 0 820 740"
          style={{
            width: '100%',
            height: '100%',
            overflow: 'visible',
            filter: 'drop-shadow(0 25px 40px rgba(0, 0, 0, 0.8))',
          }}
        >
          <defs>
            <filter id="synapseGlow" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="4" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Layer Headers */}
          {layerLabels.map((lbl, idx) => (
            <text
              key={lbl}
              x={layerXPositions[idx]}
              y="110"
              fill={idx === activeLayer ? '#facc15' : '#94a3b8'}
              fontSize="12"
              fontWeight="900"
              textAnchor="middle"
              fontFamily="monospace"
              letterSpacing="1.5"
            >
              {lbl}
            </text>
          ))}

          {/* Synaptic Curved Connections (Bézier Splines between layers) */}
          {layers.slice(0, -1).map((srcLayer, lIdx) => {
            const nextLayer = layers[lIdx + 1];
            return srcLayer.map((srcNode) =>
              nextLayer.map((dstNode) => {
                const isConnectionActive = lIdx === activeLayer;
                const pathD = `M ${srcNode.x} ${srcNode.y} C ${srcNode.x + 90} ${srcNode.y}, ${dstNode.x - 90} ${dstNode.y}, ${dstNode.x} ${dstNode.y}`;

                return (
                  <path
                    key={`conn-${srcNode.layerIdx}-${srcNode.nodeIdx}-${dstNode.nodeIdx}`}
                    d={pathD}
                    fill="none"
                    stroke={isConnectionActive ? secondary : '#334155'}
                    strokeWidth={isConnectionActive ? 2.5 : 1.2}
                    strokeOpacity={isConnectionActive ? 0.85 : 0.25}
                  />
                );
              }),
            );
          })}

          {/* Traveling Action Potential Pulses */}
          {layers.slice(0, -1).map((srcLayer, lIdx) => {
            if (lIdx !== activeLayer) return null;
            const nextLayer = layers[lIdx + 1];
            const t = (signalPhase * 4) % 1;

            return srcLayer.map((srcNode) =>
              nextLayer.map((dstNode, dIdx) => {
                // Cubic Bezier interpolation at t
                const p0x = srcNode.x;
                const p0y = srcNode.y;
                const p1x = srcNode.x + 90;
                const p1y = srcNode.y;
                const p2x = dstNode.x - 90;
                const p2y = dstNode.y;
                const p3x = dstNode.x;
                const p3y = dstNode.y;

                const cx =
                  Math.pow(1 - t, 3) * p0x +
                  3 * Math.pow(1 - t, 2) * t * p1x +
                  3 * (1 - t) * Math.pow(t, 2) * p2x +
                  Math.pow(t, 3) * p3x;
                const cy =
                  Math.pow(1 - t, 3) * p0y +
                  3 * Math.pow(1 - t, 2) * t * p1y +
                  3 * (1 - t) * Math.pow(t, 2) * p2y +
                  Math.pow(t, 3) * p3y;

                return (
                  <circle
                    key={`pulse-${srcNode.nodeIdx}-${dIdx}`}
                    cx={cx}
                    cy={cy}
                    r="4.5"
                    fill={dIdx % 2 === 0 ? neonCyan : neonPink}
                    filter="url(#synapseGlow)"
                  />
                );
              }),
            );
          })}

          {/* Neuron Nodes with Core Flash & Ripple Rings */}
          {layers.map((layer) =>
            layer.map((node) => {
              const isNodeActive = node.layerIdx === activeLayer;
              const flashScale = isNodeActive ? 1.25 : 1.0;

              return (
                <g key={`node-${node.layerIdx}-${node.nodeIdx}`} transform={`translate(${node.x}, ${node.y})`}>
                  {/* Expanding Activation Ripple Ring */}
                  {isNodeActive && (
                    <circle
                      r="28"
                      fill="none"
                      stroke={secondary}
                      strokeWidth="2"
                      opacity="0.6"
                      strokeDasharray="4 4"
                    />
                  )}

                  {/* Outer Glass Ring */}
                  <circle
                    r="18"
                    fill="#0f172a"
                    stroke={isNodeActive ? '#facc15' : secondary}
                    strokeWidth="2.5"
                    filter="url(#synapseGlow)"
                  />

                  {/* Inner Glowing Synaptic Core */}
                  <circle
                    r={8 * flashScale}
                    fill={isNodeActive ? '#facc15' : primary}
                  />
                </g>
              );
            }),
          )}
        </svg>
      </div>

      {/* Floating Mathematical Formula Card (KaTeX Style) */}
      <div
        style={{
          position: 'absolute',
          bottom: portrait ? 130 : 50,
          background: 'rgba(15, 23, 42, 0.88)',
          border: `1.5px solid ${secondary}66`,
          backdropFilter: 'blur(14px)',
          borderRadius: 14,
          padding: '12px 28px',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          gap: 6,
          boxShadow: '0 12px 40px rgba(0, 0, 0, 0.8)',
          zIndex: 25,
        }}
      >
        <div style={{color: '#94a3b8', fontSize: 11, fontFamily: 'monospace', letterSpacing: 1.5}}>
          TRANSFORMER ATTENTION MECHANISM
        </div>
        <div
          style={{
            color: '#FFFFFF',
            fontSize: portrait ? 18 : 22,
            fontWeight: 800,
            fontFamily: '"JetBrains Mono", monospace',
            letterSpacing: 1,
            textShadow: `0 0 16px ${secondary}88`,
          }}
        >
          {data.activeEquation || 'Attention(Q,K,V) = softmax(Q·Kᵀ / √d) · V'}
        </div>
      </div>
    </div>
  );
};
