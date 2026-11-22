import React from 'react';
import {
  Easing,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {IsometricCircuitData, SceneComponentProps} from './types';

interface IsometricCircuitSceneProps extends SceneComponentProps {
  data: IsometricCircuitData;
}

export const IsometricCircuitScene: React.FC<IsometricCircuitSceneProps> = ({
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
    config: {damping: 15, mass: 0.9, stiffness: 85},
  });

  const primary = palette[0] || '#38bdf8';
  const secondary = palette[1] || '#a855f7';
  const accent = palette[2] || '#f59e0b';
  const neonGreen = '#10b981';
  const neonCyan = '#06b6d4';

  // Smooth camera pan & isometric tilt drift
  const cameraZoom = interpolate(frame, [0, durationInFrames], [1.02, 1.14], {
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.quad),
  });
  const cameraPanX = Math.sin(frame / 60) * 18;
  const cameraPanY = Math.cos(frame / 80) * 14;

  // Traveling packet phases along bus channels
  const p1 = (frame % 36) / 36;
  const p2 = ((frame + 18) % 36) / 36;
  const p3 = (frame % 28) / 28;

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
            border: `1.5px solid ${primary}66`,
            color: primary,
            fontSize: 13,
            fontWeight: 800,
            letterSpacing: '0.16em',
            textTransform: 'uppercase',
            boxShadow: '0 8px 30px rgba(0, 0, 0, 0.7)',
          }}
        >
          <span style={{width: 8, height: 8, borderRadius: '50%', background: neonGreen, boxShadow: `0 0 12px ${neonGreen}`}} />
          {data.title || 'Silicon Interconnect & Bus Flow'}
        </div>
      </div>

      {/* 2.5D Isometric Motherboard Viewport */}
      <div
        style={{
          position: 'relative',
          width: portrait ? 920 : 1150,
          height: portrait ? 880 : 720,
          transform: `scale(${entrance * cameraZoom}) perspective(1200px) rotateX(54deg) rotateZ(-26deg) translate(${cameraPanX}px, ${cameraPanY}px)`,
          transformStyle: 'preserve-3d',
        }}
      >
        <svg
          viewBox="0 0 900 900"
          style={{
            width: '100%',
            height: '100%',
            overflow: 'visible',
            filter: 'drop-shadow(0 45px 65px rgba(0, 0, 0, 0.95))',
          }}
        >
          <defs>
            {/* PCB Multi-Layer Gradient */}
            <linearGradient id="pcbBase" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#0a1128" />
              <stop offset="50%" stopColor="#050915" />
              <stop offset="100%" stopColor="#02040a" />
            </linearGradient>

            {/* Central CPU Die Gradient */}
            <linearGradient id="cpuDieGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#0284c7" />
              <stop offset="50%" stopColor="#0f172a" />
              <stop offset="100%" stopColor="#0369a1" />
            </linearGradient>

            {/* Glowing Bus Channel Filter */}
            <filter id="neonGlow" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="5" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* 1. Main PCB Motherboard Base Substrate */}
          <rect
            x="40"
            y="40"
            width="820"
            height="820"
            rx="36"
            fill="url(#pcbBase)"
            stroke={primary}
            strokeWidth="3"
            strokeOpacity="0.45"
          />

          {/* PCB Grid Texture Lines */}
          {Array.from({length: 13}).map((_, i) => (
            <React.Fragment key={i}>
              <line
                x1={80 + i * 60}
                y1="60"
                x2={80 + i * 60}
                y2="840"
                stroke={primary}
                strokeWidth="1"
                strokeOpacity="0.08"
              />
              <line
                x1="60"
                y1={80 + i * 60}
                x2="840"
                y2={80 + i * 60}
                stroke={primary}
                strokeWidth="1"
                strokeOpacity="0.08"
              />
            </React.Fragment>
          ))}

          {/* Ground Plane Copper Vias (Periphery Matrix Dots) */}
          {Array.from({length: 16}).map((_, i) => (
            <React.Fragment key={`via-${i}`}>
              <circle cx={80 + i * 48} cy="70" r="3" fill="#ffd700" fillOpacity="0.7" />
              <circle cx={80 + i * 48} cy="830" r="3" fill="#ffd700" fillOpacity="0.7" />
              <circle cx="70" cy={80 + i * 48} r="3" fill="#ffd700" fillOpacity="0.7" />
              <circle cx="830" cy={80 + i * 48} r="3" fill="#ffd700" fillOpacity="0.7" />
            </React.Fragment>
          ))}

          {/* 2. Central High-End Silicon Package (TSMC 3nm EUV Core) */}
          <g transform="translate(320, 320)">
            {/* Heat Spreader Substrate Base */}
            <rect
              x="-20"
              y="-20"
              width="300"
              height="300"
              rx="20"
              fill="#0f172a"
              stroke="#334155"
              strokeWidth="4"
            />
            {/* Inner Silicon Die with metallic mirror gloss */}
            <rect
              x="15"
              y="15"
              width="230"
              height="230"
              rx="14"
              fill="url(#cpuDieGrad)"
              stroke={neonCyan}
              strokeWidth="3"
              filter="url(#neonGlow)"
            />

            {/* Core Die Partition Grids */}
            <rect x="35" y="35" width="85" height="85" rx="6" fill="#1e293b" stroke={accent} strokeWidth="1.5" />
            <text x="77" y="82" fill="#ffd700" fontSize="13" fontWeight="900" textAnchor="middle" fontFamily="monospace">
              CPU: 8C
            </text>

            <rect x="140" y="35" width="85" height="85" rx="6" fill="#1e293b" stroke={secondary} strokeWidth="1.5" />
            <text x="182" y="82" fill={secondary} fontSize="13" fontWeight="900" textAnchor="middle" fontFamily="monospace">
              NPU 38T
            </text>

            <rect x="35" y="140" width="85" height="85" rx="6" fill="#1e293b" stroke={primary} strokeWidth="1.5" />
            <text x="77" y="187" fill={primary} fontSize="13" fontWeight="900" textAnchor="middle" fontFamily="monospace">
              GPU: 16C
            </text>

            <rect x="140" y="140" width="85" height="85" rx="6" fill="#1e293b" stroke={neonGreen} strokeWidth="1.5" />
            <text x="182" y="187" fill={neonGreen} fontSize="13" fontWeight="900" textAnchor="middle" fontFamily="monospace">
              CACHE
            </text>

            {/* Engraved Silicon Die Markings */}
            <text x="130" y="24" fill="#94a3b8" fontSize="10" fontWeight="700" textAnchor="middle" letterSpacing="1" fontFamily="monospace">
              TSMC N3E • 19.2B TRANSISTORS
            </text>
          </g>

          {/* 3. Memory Module Array (Left: Dual LPDDR5X RAM) */}
          <g transform="translate(80, 240)">
            <rect x="0" y="0" width="130" height="420" rx="14" fill="#0b1329" stroke={primary} strokeWidth="2.5" />
            <text x="65" y="36" fill={primary} fontSize="13" fontWeight="800" textAnchor="middle" fontFamily="monospace">
              LPDDR5X
            </text>
            <text x="65" y="54" fill="#64748b" fontSize="10" textAnchor="middle" fontFamily="monospace">
              8533 Mbps
            </text>
            {/* RAM BGA Chips */}
            {[0, 1, 2, 3].map((chip) => (
              <rect
                key={chip}
                x="18"
                y={80 + chip * 80}
                width="94"
                height="65"
                rx="6"
                fill="#1e293b"
                stroke={accent}
                strokeWidth="1.5"
              />
            ))}
          </g>

          {/* 4. High-Speed Neural Co-Processor (Right: Tensor Engine) */}
          <g transform="translate(690, 280)">
            <rect x="0" y="0" width="130" height="340" rx="14" fill="#0b1329" stroke={secondary} strokeWidth="2.5" />
            <text x="65" y="36" fill={secondary} fontSize="13" fontWeight="800" textAnchor="middle" fontFamily="monospace">
              NEURAL NPU
            </text>
            <text x="65" y="54" fill="#64748b" fontSize="10" textAnchor="middle" fontFamily="monospace">
              MATRIX CORE
            </text>
            {[0, 1, 2].map((chip) => (
              <rect
                key={chip}
                x="18"
                y={80 + chip * 80}
                width="94"
                height="65"
                rx="6"
                fill="#1e293b"
                stroke={neonGreen}
                strokeWidth="1.5"
              />
            ))}
          </g>

          {/* 5. Glowing Bus Channel Traces (Connecting RAM to CPU) */}
          {/* Channel 1 */}
          <path
            d="M 210 360 L 260 360 L 320 400"
            fill="none"
            stroke={primary}
            strokeWidth="5"
            strokeOpacity="0.4"
          />
          <circle
            cx={210 + (320 - 210) * p1}
            cy={360 + (400 - 360) * p1}
            r="7"
            fill="#38bdf8"
            filter="url(#neonGlow)"
          />

          {/* Channel 2 */}
          <path
            d="M 210 440 L 270 440 L 320 460"
            fill="none"
            stroke={neonGreen}
            strokeWidth="5"
            strokeOpacity="0.4"
          />
          <circle
            cx={210 + (320 - 210) * p2}
            cy={440 + (460 - 440) * p2}
            r="7"
            fill="#10b981"
            filter="url(#neonGlow)"
          />

          {/* Channel 3 (CPU to Neural NPU) */}
          <path
            d="M 580 440 L 630 440 L 690 410"
            fill="none"
            stroke={secondary}
            strokeWidth="5"
            strokeOpacity="0.4"
          />
          <circle
            cx={580 + (690 - 580) * p3}
            cy={440 + (410 - 440) * p3}
            r="8"
            fill="#c084fc"
            filter="url(#neonGlow)"
          />
        </svg>
      </div>

      {/* Floating Telemetry Bandwidth Card (Bottom) */}
      <div
        style={{
          position: 'absolute',
          bottom: portrait ? 130 : 50,
          background: 'rgba(15, 23, 42, 0.88)',
          border: `1.5px solid ${primary}66`,
          backdropFilter: 'blur(14px)',
          borderRadius: 14,
          padding: '12px 28px',
          display: 'flex',
          alignItems: 'center',
          gap: 24,
          boxShadow: '0 12px 40px rgba(0, 0, 0, 0.8)',
          zIndex: 25,
        }}
      >
        <div>
          <div style={{color: '#94a3b8', fontSize: 11, fontFamily: 'monospace', letterSpacing: 1.5}}>
            INTERCONNECT BANDWIDTH
          </div>
          <div style={{color: primary, fontSize: 22, fontWeight: 900, fontFamily: 'monospace'}}>
            128.4 GB/s
          </div>
        </div>
        <div style={{width: 1, height: 36, background: 'rgba(255,255,255,0.15)'}} />
        <div>
          <div style={{color: '#94a3b8', fontSize: 11, fontFamily: 'monospace', letterSpacing: 1.5}}>
            BUS LATENCY
          </div>
          <div style={{color: neonGreen, fontSize: 22, fontWeight: 900, fontFamily: 'monospace'}}>
            0.18 ns
          </div>
        </div>
      </div>
    </div>
  );
};
