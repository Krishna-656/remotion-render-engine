import React from 'react';
import {
  Easing,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {CodeTerminalData, SceneComponentProps} from './types';

interface HackerTerminalSceneProps extends SceneComponentProps {
  data: CodeTerminalData;
}

export const HackerTerminalScene: React.FC<HackerTerminalSceneProps> = ({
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
    config: {damping: 15, mass: 0.85, stiffness: 95},
  });

  const primary = palette[0] || '#38bdf8';
  const secondary = palette[1] || '#818cf8';
  const accent = palette[2] || '#f59e0b';
  const neonGreen = '#10b981';

  const filename = data.filename || 'euv_scheduler.rs';
  const codeLines = (data.code || `fn dispatch_euv_pulse(droplet_id: u64) -> Result<PlasmaEmission, LaserError> {
    let laser = Co2Laser::target_molten_tin(droplet_id)?;
    let emission = laser.fire_pulse(13.5 /* nm */);
    Ok(emission)
}`).split('\n');

  const memoryDump = data.memoryDump || [
    {address: '0x7FFF0010', hex: '0x3F800000', desc: 'LASER_PWR'},
    {address: '0x7FFF0018', hex: '0x000034AF', desc: 'TIN_FREQ'},
    {address: '0x7FFF0020', hex: '0x00000001', desc: 'VACUUM_OK'},
  ];

  // Typing animation across duration
  const fullText = codeLines.join('\n');
  const typedCount = Math.floor(
    interpolate(frame, [8, Math.min(65, durationInFrames - 20)], [0, fullText.length], {
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.quad),
    }),
  );
  const visibleText = fullText.slice(0, typedCount);
  const visibleLines = visibleText.split('\n');

  // Syntax highlighting token helper
  const renderHighlightedLine = (line: string) => {
    // Basic regex tokenizer for keywords, types, and strings
    const tokens = line.split(/(\b(?:fn|let|pub|mut|Result|Ok|return)\b|".*?"|\/\*.*?\*\/|\b\d+(?:\.\d+)?\b)/g);
    return tokens.map((token, idx) => {
      if (/^(fn|let|pub|mut|return)$/.test(token)) {
        return <span key={idx} style={{color: '#f43f5e', fontWeight: 800}}>{token}</span>;
      }
      if (/^(Result|Ok|PlasmaEmission|LaserError|Co2Laser)$/.test(token)) {
        return <span key={idx} style={{color: '#38bdf8', fontWeight: 700}}>{token}</span>;
      }
      if (/^".*?"$/.test(token)) {
        return <span key={idx} style={{color: '#facc15'}}>{token}</span>;
      }
      if (/^\/\*.*?\*\/$/.test(token)) {
        return <span key={idx} style={{color: '#64748b'}}>{token}</span>;
      }
      if (/^\b\d+(?:\.\d+)?\b$/.test(token)) {
        return <span key={idx} style={{color: '#a855f7'}}>{token}</span>;
      }
      return <span key={idx} style={{color: '#e2e8f0'}}>{token}</span>;
    });
  };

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
          Real-Time Microcode Execution
        </div>
      </div>

      {/* Fireship Cyberpunk Glassmorphic Terminal Window */}
      <div
        style={{
          position: 'relative',
          width: portrait ? '92%' : '84%',
          maxWidth: portrait ? 880 : 1100,
          borderRadius: 22,
          backgroundColor: 'rgba(10, 15, 29, 0.92)',
          border: `1.5px solid ${primary}66`,
          boxShadow: `0 35px 70px rgba(0, 0, 0, 0.95), 0 0 45px ${primary}33`,
          backdropFilter: 'blur(20px)',
          overflow: 'hidden',
          transform: `scale(${entrance})`,
          fontFamily: '"JetBrains Mono", "Fira Code", monospace',
        }}
      >
        {/* Terminal Title Bar */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '14px 22px',
            backgroundColor: 'rgba(15, 23, 42, 0.95)',
            borderBottom: '1px solid rgba(255, 255, 255, 0.08)',
          }}
        >
          <div style={{display: 'flex', alignItems: 'center', gap: 9}}>
            <span style={{width: 13, height: 13, borderRadius: '50%', background: '#ef4444', display: 'inline-block'}} />
            <span style={{width: 13, height: 13, borderRadius: '50%', background: '#f59e0b', display: 'inline-block'}} />
            <span style={{width: 13, height: 13, borderRadius: '50%', background: '#10b981', display: 'inline-block'}} />
          </div>
          <div
            style={{
              color: '#cbd5e1',
              fontSize: 13,
              fontWeight: 700,
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              letterSpacing: 1,
            }}
          >
            <span style={{color: '#f97316'}}>🦀</span>
            {filename}
          </div>
          <div style={{color: neonGreen, fontSize: 11, fontWeight: 700, letterSpacing: 1.5}}>
            STATUS: 200 OK
          </div>
        </div>

        {/* Code Content & Line Numbers */}
        <div style={{display: 'flex', padding: '24px 20px', minHeight: 220}}>
          {/* Line Numbers */}
          <div
            style={{
              paddingRight: 18,
              borderRight: '1px solid rgba(255, 255, 255, 0.1)',
              color: '#475569',
              fontSize: 16,
              lineHeight: 1.6,
              userSelect: 'none',
              textAlign: 'right',
            }}
          >
            {codeLines.map((_, i) => (
              <div key={i}>{String(i + 1).padStart(2, '0')}</div>
            ))}
          </div>

          {/* Code Text with Typing Cursor */}
          <div
            style={{
              paddingLeft: 20,
              fontSize: portrait ? 16 : 18,
              lineHeight: 1.6,
              whiteSpace: 'pre-wrap',
              wordBreak: 'break-word',
              flex: 1,
            }}
          >
            {visibleLines.map((line, idx) => (
              <div key={idx}>
                {renderHighlightedLine(line)}
                {idx === visibleLines.length - 1 && (
                  <span
                    style={{
                      display: 'inline-block',
                      width: 10,
                      height: 18,
                      background: primary,
                      marginLeft: 4,
                      verticalAlign: 'middle',
                      opacity: Math.sin(frame / 4) > 0 ? 1 : 0,
                    }}
                  />
                )}
              </div>
            ))}
          </div>
        </div>

        {/* Live Hex Memory Dump & Telemetry Drawer */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(3, 1fr)',
            gap: 12,
            padding: '14px 22px',
            backgroundColor: 'rgba(5, 9, 20, 0.95)',
            borderTop: '1px solid rgba(255, 255, 255, 0.08)',
          }}
        >
          {memoryDump.map((item, idx) => (
            <div
              key={idx}
              style={{
                background: 'rgba(15, 23, 42, 0.65)',
                border: '1px solid rgba(255, 255, 255, 0.08)',
                borderRadius: 8,
                padding: '8px 12px',
              }}
            >
              <div style={{color: '#64748b', fontSize: 10, letterSpacing: 1}}>{item.address}</div>
              <div style={{color: '#ffd700', fontSize: 13, fontWeight: 800, marginTop: 2}}>{item.hex}</div>
              <div style={{color: neonGreen, fontSize: 10, marginTop: 1}}>{item.desc}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Benchmark Throughput Footer Badge */}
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
          gap: 16,
          boxShadow: '0 12px 40px rgba(0, 0, 0, 0.8)',
          zIndex: 25,
        }}
      >
        <span style={{color: '#94a3b8', fontSize: 12, fontFamily: 'monospace', letterSpacing: 1.5}}>
          EUV LASER DISPATCH BENCHMARK:
        </span>
        <span style={{color: primary, fontSize: 18, fontWeight: 900, fontFamily: 'monospace'}}>
          50,000 PULSES / SEC
        </span>
      </div>
    </div>
  );
};
