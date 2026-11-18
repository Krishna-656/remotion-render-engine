import React from 'react';
import {
  AbsoluteFill,
  Audio,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';

type VisualType = 'hook' | 'comparison' | 'flow' | 'chart' | 'network' | 'closing';
type VisualStyle = 'cyber' | 'ember' | 'forest' | 'violet';
type MotionStyle = 'rise' | 'slide' | 'pulse' | 'zoom';
const MOTION_STYLES: MotionStyle[] = ['rise', 'slide', 'pulse', 'zoom'];

const VISUAL_THEMES: Record<
  VisualStyle,
  {
    accentColor: string;
    background: string;
    surface: string;
    panel: string;
    mutedSurface: string;
    track: string;
    palette: string[];
    cardRadius: number;
    motion: MotionStyle;
  }
> = {
  cyber: {
    accentColor: '#38bdf8',
    background: 'radial-gradient(ellipse at 50% 45%, #1e293b 0%, #0b1120 66%, #070b14 100%)',
    surface: '#172554',
    panel: '#111c31',
    mutedSurface: '#0f172a',
    track: '#1e293b',
    palette: ['#7dd3fc', '#c4b5fd', '#fbbf24', '#5eead4'],
    cardRadius: 28,
    motion: 'rise',
  },
  ember: {
    accentColor: '#fb923c',
    background: 'radial-gradient(ellipse at 50% 45%, #422526 0%, #21171c 66%, #120f15 100%)',
    surface: '#452a27',
    panel: '#302027',
    mutedSurface: '#25191d',
    track: '#3a2527',
    palette: ['#fdba74', '#fda4af', '#fcd34d', '#fb7185'],
    cardRadius: 14,
    motion: 'slide',
  },
  forest: {
    accentColor: '#34d399',
    background: 'radial-gradient(ellipse at 50% 45%, #173b36 0%, #0b211f 66%, #071412 100%)',
    surface: '#17433d',
    panel: '#102d29',
    mutedSurface: '#0b2420',
    track: '#1c3933',
    palette: ['#86efac', '#a3e635', '#5eead4', '#fcd34d'],
    cardRadius: 36,
    motion: 'pulse',
  },
  violet: {
    accentColor: '#c084fc',
    background: 'radial-gradient(ellipse at 50% 45%, #35244b 0%, #1b142c 66%, #100d1c 100%)',
    surface: '#38264f',
    panel: '#271d3a',
    mutedSurface: '#20182f',
    track: '#332443',
    palette: ['#d8b4fe', '#f0abfc', '#a5b4fc', '#fda4af'],
    cardRadius: 42,
    motion: 'zoom',
  },
};

export type VideoScene = {
  title: string;
  narration: string;
  visualType: VisualType;
  labels: string[];
  values: number[];
  hookText: string;
  visualCue: string;
  audioFile?: string;
  fromFrame: number;
  durationInFrames: number;
};

export type GeneratedVideoProps = {
  title: string;
  subtitle: string;
  accentColor: string;
  visualPalette: string[];
  visualSeed: number;
  visualStyle: VisualStyle;
  aspectRatio: '9:16' | '16:9';
  scenes: VideoScene[];
  audio: {
    voiceoverFile?: string;
    bgmFile?: string;
    sfxFile?: string;
    bgmVolume: number;
    sfxVolume: number;
  };
};

export const defaultProps: GeneratedVideoProps = {
  title: 'Monolithic vs Microservices',
  subtitle: '',
  accentColor: '#6366f1',
  visualPalette: ['#7dd3fc', '#c4b5fd', '#fbbf24', '#5eead4'],
  visualSeed: 0,
  visualStyle: 'cyber',
  aspectRatio: '9:16',
  scenes: [],
  audio: {bgmVolume: 0.12, sfxVolume: 0.35},
};

const VisualScene: React.FC<{
  scene: VideoScene;
  visualStyle: VisualStyle;
  visualPalette: string[];
  visualSeed: number;
}> = ({scene, visualStyle, visualPalette, visualSeed}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const portrait = height > width;
  const theme = VISUAL_THEMES[visualStyle] ?? VISUAL_THEMES.cyber;
  const palette = visualPalette.length >= 4 ? visualPalette : theme.palette;
  const accentColor = palette[0];
  const motion = MOTION_STYLES[visualSeed % MOTION_STYLES.length] ?? theme.motion;
  const motionDuration = 12 + (visualSeed % 15);
  const enter = interpolate(frame, [0, fps * 0.65], [0, 1], {
    extrapolateRight: 'clamp',
  });
  const exit = interpolate(
    frame,
    [scene.durationInFrames - 16, scene.durationInFrames],
    [1, 0],
    {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
  );
  const travel = interpolate(frame, [0, motionDuration], [48, 0], {
    extrapolateRight: 'clamp',
  });
  const pulse = motion === 'pulse'
    ? 1 + Math.sin(frame / 8) * 0.06
    : 1 + Math.sin(frame / 10) * 0.025;
  const entryTransform =
    motion === 'slide'
      ? `translateX(${travel}px) scale(${1 + enter * 0.012})`
      : motion === 'zoom'
        ? `scale(${interpolate(frame, [0, motionDuration], [0.78, 1], {extrapolateRight: 'clamp'})})`
        : `translateY(${motion === 'pulse' ? travel * 0.45 : travel}px) scale(${1 + enter * 0.012})`;
  const labels = scene.labels;

  return (
    <AbsoluteFill
      style={{
        alignItems: 'center',
        justifyContent: 'center',
        opacity: enter * exit,
        transform: entryTransform,
        padding: portrait ? '135px 54px 170px' : 100,
      }}
    >
      <div
        style={{
          position: 'absolute',
          top: portrait ? 95 : 76,
          left: portrait ? 0 : 110,
          right: portrait ? 0 : undefined,
          justifyContent: portrait ? 'center' : 'flex-start',
          padding: portrait ? '0 54px' : 0,
          textAlign: portrait ? 'center' : 'left',
          display: 'flex',
          alignItems: 'center',
          gap: 18,
          color: '#cbd5e1',
          fontSize: portrait ? 22 : 24,
          letterSpacing: portrait ? 2 : 4,
          textTransform: 'uppercase',
        }}
      >
        <span style={{width: 14, height: 14, borderRadius: 20, background: accentColor}} />
        {scene.visualType === 'hook' ? 'THE BIG QUESTION' : scene.title}
      </div>

      {scene.visualType === 'hook' && (
        <div
          style={{
            width: '100%',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: portrait ? 38 : 14,
            transform: `scale(${interpolate(frame, [0, 12], [0.92, 1], {
              extrapolateRight: 'clamp',
            })})`,
          }}
        >
          <div
            style={{
              fontSize: portrait ? 58 : 78,
              fontWeight: 900,
              lineHeight: 1.02,
              letterSpacing: portrait ? -1 : -2,
              textTransform: 'uppercase',
              maxWidth: portrait ? 900 : 1450,
              padding: '0 20px',
              background: `linear-gradient(90deg, #ffffff 10%, ${palette[0]} 48%, ${palette[1]} 90%)`,
              backgroundClip: 'text',
              WebkitBackgroundClip: 'text',
              color: 'transparent',
              textShadow: `0 14px 70px ${accentColor}66`,
            }}
          >
            {scene.hookText || scene.title}
          </div>

          {portrait ? (
            <svg width="900" height="900" viewBox="0 0 900 900" style={{width: '100%', maxWidth: 900}}>
              <defs>
                <radialGradient id="hookCorePortrait">
                  <stop offset="0%" stopColor="#ffffff" stopOpacity=".9" />
                  <stop offset="35%" stopColor={accentColor} stopOpacity=".8" />
                  <stop offset="100%" stopColor={accentColor} stopOpacity="0" />
                </radialGradient>
              </defs>
              <circle
                cx="450"
                cy="280"
                r={interpolate(frame, [0, 10], [10, 170], {extrapolateRight: 'clamp'})}
                fill="url(#hookCorePortrait)"
                opacity=".34"
              />
              <rect
                x="260"
                y="170"
                width="380"
                height="190"
                rx="38"
                fill={theme.surface}
                stroke={palette[0]}
                strokeWidth="4"
                transform={`translate(0 ${interpolate(frame, [0, 12], [-70, 0], {
                  extrapolateRight: 'clamp',
                })})`}
              />
              <text x="450" y="278" textAnchor="middle" fill="#ffffff" fontSize="29" fontWeight="700">
                {scene.labels[0] ?? 'One system'}
              </text>
              <text x="450" y="322" textAnchor="middle" fill="#7dd3fc" fontSize="18" letterSpacing="3">
                ONE RELEASE
              </text>
              {(scene.labels.slice(1, 4).length
                ? scene.labels.slice(1, 4)
                : ['Service one', 'Service two', 'Service three']
              ).map((label, index) => {
                const x = 70 + index * 270;
                const reveal = interpolate(frame, [10 + index * 5, 24 + index * 5], [0, 1], {
                  extrapolateRight: 'clamp',
                });
                const dash = interpolate(frame, [8 + index * 4, 25 + index * 4], [135, 0], {
                  extrapolateRight: 'clamp',
                });
                return (
                  <g key={label} opacity={reveal}>
                    <path
                      d={`M450 360 C450 450 ${x + 110} 420 ${x + 110} 520`}
                      fill="none"
                      stroke={palette[index]}
                      strokeWidth="4"
                      strokeDasharray="135"
                      strokeDashoffset={dash}
                    />
                    <rect
                      x={x}
                      y="520"
                      width="220"
                      height="132"
                      rx={theme.cardRadius}
                      fill={theme.panel}
                      stroke={palette[index]}
                      strokeWidth="3"
                    />
                    <circle cx={x + 110} cy="560" r={12 + Math.sin(frame / 5 + index) * 3} fill={palette[index]} />
                    <text x={x + 110} y="612" textAnchor="middle" fill="white" fontSize="18">
                      {label}
                    </text>
                  </g>
                );
              })}
              <path
                d="M170 710H730"
                stroke="url(#hookCorePortrait)"
                strokeWidth="2"
                strokeDasharray="8 14"
                opacity=".8"
              />
            </svg>
          ) : (
            <svg width="1450" height="680" viewBox="0 0 1450 680" style={{width: '100%', maxWidth: 1450}}>
              <circle
                cx="360"
                cy="340"
                r={interpolate(frame, [0, 10], [10, 170], {extrapolateRight: 'clamp'})}
                fill={accentColor}
                opacity=".18"
              />
              <rect x="150" y="230" width="420" height="220" rx={theme.cardRadius} fill={theme.surface} stroke={palette[0]} strokeWidth="4" />
              <text x="360" y="332" textAnchor="middle" fill="white" fontSize="34" fontWeight="700">
                {scene.labels[0] ?? 'One system'}
              </text>
              <text x="360" y="383" textAnchor="middle" fill="#7dd3fc" fontSize="20" letterSpacing="4">
                ONE RELEASE
              </text>
              {(scene.labels.slice(1, 4).length
                ? scene.labels.slice(1, 4)
                : ['Service one', 'Service two', 'Service three']
              ).map((label, index) => {
                const y = 110 + index * 220;
                const reveal = interpolate(frame, [8 + index * 5, 25 + index * 5], [0, 1], {
                  extrapolateRight: 'clamp',
                });
                return (
                  <g key={label} opacity={reveal}>
                    <path d={`M570 340 C700 340 690 ${y + 60} 825 ${y + 60}`} fill="none" stroke={palette[index]} strokeWidth="4" />
                    <rect x="825" y={y} width="440" height="120" rx={theme.cardRadius} fill={theme.panel} stroke={palette[index]} strokeWidth="3" />
                    <circle cx="880" cy={y + 60} r={13 + Math.sin(frame / 5 + index) * 3} fill={palette[index]} />
                    <text x="1065" y={y + 68} textAnchor="middle" fill="white" fontSize="25">{label}</text>
                  </g>
                );
              })}
            </svg>
          )}
        </div>
      )}

      {!portrait && scene.visualType === 'comparison' && (
        <svg
          width={portrait ? 900 : 1450}
          height={portrait ? 700 : 700}
          viewBox="0 0 1450 700"
          style={{width: '100%', maxWidth: portrait ? 900 : 1450, height: 'auto'}}
        >
          <defs>
            <linearGradient id="compareGlow" x1="0" x2="1">
              <stop offset="0%" stopColor={palette[0]} stopOpacity=".9" />
              <stop offset="100%" stopColor={palette[1]} stopOpacity=".9" />
            </linearGradient>
          </defs>
          {[0, 1].map((side) => {
            const x = side === 0 ? 145 : 785;
            const color = palette[side];
            const heading = labels[side] ?? (side === 0 ? 'Option A' : 'Option B');
            const item = labels[side + 2] ?? '';
            return (
              <g key={heading}>
                <rect
                  x={x}
                  y="125"
                  width="520"
                  height="390"
                  rx={theme.cardRadius}
                  fill="rgba(15,23,42,.65)"
                  stroke={color}
                  strokeWidth="3"
                  opacity={interpolate(frame, [8 + side * 10, 28 + side * 10], [0, 1], {
                    extrapolateRight: 'clamp',
                  })}
                />
                <text x={x + 260} y="190" fill={color} fontSize="34" textAnchor="middle" fontWeight="700">
                  {heading}
                </text>
                {item && (
                  <>
                    <rect x={x + 104} y="235" width="312" height="86" rx="18" fill={color} opacity=".2" />
                    <text x={x + 260} y="290" fill="white" fontSize="26" textAnchor="middle">
                      {item}
                    </text>
                  </>
                )}
                <circle cx={x + 260} cy="400" r={48 * pulse} fill={color} opacity=".22" />
                <circle cx={x + 260} cy="400" r="13" fill={color} />
              </g>
            );
          })}
          <path d="M665 320h120" stroke="url(#compareGlow)" strokeWidth="5" strokeDasharray="10 14" />
          <path d="m772 304 18 16-18 16" fill="none" stroke="#c4b5fd" strokeWidth="5" />
        </svg>
      )}

      {!portrait && scene.visualType === 'flow' && (
        <svg
          width={portrait ? 900 : 1550}
          height={portrait ? 560 : 560}
          viewBox="0 0 1550 560"
          style={{width: '100%', maxWidth: portrait ? 900 : 1550, height: 'auto'}}
        >
          {labels.slice(0, 4).map((label, index) => {
            const x = 70 + index * 380;
            const opacity = interpolate(frame, [index * 9, index * 9 + 18], [0, 1], {
              extrapolateRight: 'clamp',
            });
            return (
              <g key={label} opacity={opacity}>
                {index < Math.min(labels.length, 4) - 1 && (
                  <>
                    <path d={`M${x + 290} 270h72`} stroke="#64748b" strokeWidth="4" />
                    <path d={`m${x + 348} 259 14 11-14 11`} fill="none" stroke="#94a3b8" strokeWidth="4" />
                  </>
                )}
                <rect
                  x={x}
                  y="195"
                  width="290"
                  height="150"
                  rx={theme.cardRadius}
                  fill="rgba(255,255,255,.07)"
                  stroke={palette[index % palette.length]}
                  strokeWidth="3"
                />
                <circle cx={x + 42} cy="238" r="14" fill={palette[index % palette.length]} />
                <text x={x + 145} y="290" fill="white" fontSize="25" textAnchor="middle">
                  {label}
                </text>
              </g>
            );
          })}
        </svg>
      )}

      {!portrait && scene.visualType === 'chart' && (
        <svg
          width={portrait ? 900 : 1350}
          height={portrait ? 720 : 720}
          viewBox="0 0 1350 720"
          style={{width: '100%', maxWidth: portrait ? 900 : 1350, height: 'auto'}}
        >
          <path d="M200 560H1190" stroke="#64748b" strokeWidth="2" />
          {(labels.length ? labels.slice(0, 4) : ['Measure A', 'Measure B']).map((label, index) => {
            const value = scene.values[index] ?? Math.max(28, 80 - index * 18);
            const height = value * 4.2;
            const x = 270 + index * 240;
            const barHeight = interpolate(frame, [index * 8, index * 8 + 34], [0, height], {
              extrapolateRight: 'clamp',
            });
            return (
              <g key={label}>
                <rect
                  x={x}
                  y={560 - barHeight}
                  width="112"
                  height={barHeight}
                  rx="18"
                  fill={palette[index % palette.length]}
                  opacity=".88"
                />
                <text x={x + 56} y="606" fill="#e2e8f0" fontSize="20" textAnchor="middle">
                  {label}
                </text>
              </g>
            );
          })}
          <path d="M200 560V155" stroke="#64748b" strokeWidth="2" />
        </svg>
      )}

      {!portrait && scene.visualType === 'network' && (
        <svg
          width={portrait ? 900 : 1300}
          height={portrait ? 700 : 700}
          viewBox="0 0 1300 700"
          style={{width: '100%', maxWidth: portrait ? 900 : 1300, height: 'auto'}}
        >
          {[0, 1, 2, 3].map((index) => {
            const angle = (Math.PI * 2 * index) / 4 - Math.PI / 2;
            const x = 650 + Math.cos(angle) * 360;
            const y = 340 + Math.sin(angle) * 205;
            return (
              <g key={labels[index] ?? index}>
                <path d={`M650 340L${x} ${y}`} stroke={palette[index]} strokeWidth="3" opacity=".7" />
                <rect x={x - 110} y={y - 38} width="220" height="76" rx={theme.cardRadius} fill={theme.surface} stroke={palette[index]} strokeWidth="2" />
                <text x={x} y={y + 7} fill="white" fontSize="20" textAnchor="middle">
                  {labels[index] ?? `Node ${index + 1}`}
                </text>
              </g>
            );
          })}
          <circle cx="650" cy="340" r={78 * pulse} fill={accentColor} opacity=".2" />
          <circle cx="650" cy="340" r="46" fill={accentColor} />
          <circle cx="650" cy="340" r="12" fill="white" />
        </svg>
      )}

      {!portrait && scene.visualType === 'closing' && (
        <div style={{position: 'relative', width: 900, height: 620}}>
          <div
            style={{
              position: 'absolute',
              inset: 100,
              borderRadius: '50%',
              border: `2px solid ${accentColor}88`,
              transform: `scale(${pulse})`,
            }}
          />
          <div
            style={{
              position: 'absolute',
              inset: 175,
              borderRadius: '50%',
              background: `radial-gradient(circle, ${accentColor}66, transparent 70%)`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: 38,
              fontWeight: 700,
            }}
          >
            {labels[0] ?? 'The right choice'}
          </div>
          {labels.slice(1, 4).map((label, index) => (
            <div
              key={label}
              style={{
                position: 'absolute',
                left: index === 0 ? 0 : index === 1 ? 600 : 270,
                top: index === 0 ? 265 : index === 1 ? 265 : 510,
                padding: '16px 24px',
                borderRadius: theme.cardRadius,
                border: `1px solid ${palette[index]}`,
                background: theme.mutedSurface,
                fontSize: 22,
              }}
            >
              {label}
            </div>
          ))}
        </div>
      )}

      {portrait && scene.visualType === 'comparison' && (
        <svg width="900" height="1080" viewBox="0 0 900 1080" style={{width: '100%', maxWidth: 900}}>
          {labels.slice(0, 2).map((label, index) => {
            const y = 110 + index * 510;
            const color = palette[index];
            const detail = labels[index + 2] ?? '';
            const reveal = interpolate(frame, [index * 12, index * 12 + 24], [0, 1], {
              extrapolateRight: 'clamp',
            });
            return (
              <g key={label} opacity={reveal}>
                <rect x="76" y={y} width="748" height="410" rx={theme.cardRadius} fill={theme.panel} stroke={color} strokeWidth="4" />
                <circle cx="450" cy={y + 90} r={38 * pulse} fill={color} opacity=".2" />
                <circle cx="450" cy={y + 90} r="12" fill={color} />
                <text x="450" y={y + 180} fill={color} fontSize="40" fontWeight="700" textAnchor="middle">{label}</text>
                {detail && <text x="450" y={y + 245} fill="#e2e8f0" fontSize="27" textAnchor="middle">{detail}</text>}
                <path d={`M260 ${y + 320}h380`} stroke={color} strokeOpacity=".35" strokeWidth="3" />
              </g>
            );
          })}
          <path d="M450 535v30m-16-12 16 16 16-16" fill="none" stroke="#cbd5e1" strokeWidth="5" />
        </svg>
      )}

      {portrait && scene.visualType === 'flow' && (
        <svg width="900" height="1120" viewBox="0 0 900 1120" style={{width: '100%', maxWidth: 900}}>
          {labels.slice(0, 4).map((label, index) => {
            const y = 65 + index * 265;
            const color = palette[index % palette.length];
            const reveal = interpolate(frame, [index * 8, index * 8 + 18], [0, 1], {
              extrapolateRight: 'clamp',
            });
            return (
              <g key={label} opacity={reveal}>
                {index < Math.min(labels.length, 4) - 1 && <path d={`M450 ${y + 155}v82m-14-16 14 16 14-16`} fill="none" stroke="#94a3b8" strokeWidth="4" />}
                <rect x="105" y={y} width="690" height="155" rx={theme.cardRadius} fill={theme.panel} stroke={color} strokeWidth="3" />
                <circle cx="170" cy={y + 78} r="17" fill={color} />
                <text x="485" y={y + 88} fill="white" fontSize="27" textAnchor="middle">{label}</text>
              </g>
            );
          })}
        </svg>
      )}

      {portrait && scene.visualType === 'chart' && (
        <svg width="900" height="1120" viewBox="0 0 900 1120" style={{width: '100%', maxWidth: 900}}>
          {labels.slice(0, 4).map((label, index) => {
            const value = scene.values[index] ?? Math.max(28, 80 - index * 18);
            const barWidth = interpolate(frame, [index * 8, index * 8 + 30], [0, value * 5.4], {
              extrapolateRight: 'clamp',
            });
            const y = 130 + index * 230;
            return (
              <g key={label}>
                <text x="105" y={y} fill="#cbd5e1" fontSize="23">{label}</text>
                <rect x="105" y={y + 32} width="690" height="42" rx="21" fill={theme.track} />
                <rect x="105" y={y + 32} width={barWidth} height="42" rx="21" fill={palette[index % palette.length]} />
                <circle cx={105 + barWidth} cy={y + 53} r="9" fill="white" />
              </g>
            );
          })}
        </svg>
      )}

      {portrait && scene.visualType === 'network' && (
        <svg width="900" height="1120" viewBox="0 0 900 1120" style={{width: '100%', maxWidth: 900}}>
          {[0, 1, 2, 3].map((index) => {
            const x = index % 2 === 0 ? 230 : 670;
            const y = index < 2 ? 300 : 820;
            const reveal = interpolate(frame, [index * 7, index * 7 + 20], [0, 1], {
              extrapolateRight: 'clamp',
            });
            return (
              <g key={labels[index] ?? index} opacity={reveal}>
                <path d={`M450 560L${x} ${y}`} stroke={palette[index]} strokeWidth="4" strokeDasharray="12 12" />
                <rect x={x - 145} y={y - 55} width="290" height="110" rx={theme.cardRadius} fill={theme.panel} stroke={palette[index]} strokeWidth="3" />
                <text x={x} y={y + 8} fill="white" fontSize="22" textAnchor="middle">{labels[index] ?? `Node ${index + 1}`}</text>
              </g>
            );
          })}
          <circle cx="450" cy="560" r={90 * pulse} fill={accentColor} opacity=".17" />
          <circle cx="450" cy="560" r="52" fill={accentColor} />
          <circle cx="450" cy="560" r="13" fill="white" />
        </svg>
      )}

      {portrait && scene.visualType === 'closing' && (
        <div style={{position: 'relative', width: '100%', height: 900, maxWidth: 900}}>
          {[0, 1, 2].map((index) => (
            <div
              key={index}
              style={{
                position: 'absolute',
                left: 450 - (160 + index * 100),
                top: 450 - (160 + index * 100),
                width: 320 + index * 200,
                height: 320 + index * 200,
                borderRadius: '50%',
                border: `2px solid ${palette[index]}66`,
                transform: `scale(${1 + Math.sin(frame / (12 + index * 5)) * 0.025})`,
              }}
            />
          ))}
          {labels.slice(0, 3).map((label, index) => (
            <div
              key={label}
              style={{
                position: 'absolute',
                left: index === 0 ? 240 : index === 1 ? 80 : 520,
                top: index === 0 ? 390 : index === 1 ? 610 : 610,
                width: 300,
                textAlign: 'center',
                padding: '22px 18px',
                borderRadius: theme.cardRadius,
                background: theme.mutedSurface,
                border: `1px solid ${palette[index]}`,
                fontSize: 24,
                boxShadow: `0 0 28px ${palette[index]}35`,
              }}
            >
              {label}
            </div>
          ))}
        </div>
      )}
    </AbsoluteFill>
  );
};

export const GeneratedComp: React.FC<GeneratedVideoProps> = ({
  visualStyle,
  visualPalette,
  visualSeed,
  scenes,
  audio,
}) => {
  const frame = useCurrentFrame();
  const {durationInFrames, width, height} = useVideoConfig();
  const theme = VISUAL_THEMES[visualStyle] ?? VISUAL_THEMES.cyber;
  const palette = visualPalette?.length >= 4 ? visualPalette : theme.palette;
  const accentColor = palette[0];
  const activeSceneIndex = Math.max(
    0,
    scenes.findIndex((scene) => frame >= scene.fromFrame && frame < scene.fromFrame + scene.durationInFrames),
  );

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(ellipse at 50% 45%, ${accentColor}35 0%, transparent 62%), ${theme.background}`,
        color: 'white',
        fontFamily: 'Arial, sans-serif',
        overflow: 'hidden',
      }}
    >
      {!audio.voiceoverFile &&
        scenes.map(
          (scene) =>
            scene.audioFile && (
              <Sequence
                key={`voice-${scene.fromFrame}`}
                from={scene.fromFrame}
                durationInFrames={scene.durationInFrames}
              >
                <Audio src={staticFile(scene.audioFile)} />
              </Sequence>
            ),
        )}
      {audio.voiceoverFile && <Audio src={staticFile(audio.voiceoverFile)} />}
      {audio.bgmFile && (
        <Sequence from={0} durationInFrames={durationInFrames}>
          <Audio
            src={staticFile(audio.bgmFile)}
            volume={(audioFrame) =>
              interpolate(
                audioFrame,
                [0, 45, durationInFrames - 45, durationInFrames],
                [0, audio.bgmVolume, audio.bgmVolume, 0],
                {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
              )
            }
            loop
          />
        </Sequence>
      )}
      {audio.sfxFile &&
        scenes.map((scene) => (
          <Sequence
            key={`sfx-${scene.fromFrame}`}
            from={scene.fromFrame}
            durationInFrames={scene.durationInFrames}
          >
            <Audio
              src={staticFile(audio.sfxFile!)}
              volume={(audioFrame) =>
                interpolate(audioFrame, [0, 3, 18], [0, audio.sfxVolume, 0], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                })
              }
            />
          </Sequence>
        ))}

      <div
        style={{
          position: 'absolute',
          width: width > height ? 800 : 1100,
          height: width > height ? 800 : 1100,
          borderRadius: '50%',
          background: accentColor,
          opacity: 0.08,
          filter: 'blur(50px)',
          top: height > width ? -650 : -550,
          right: height > width ? -520 : -260,
        }}
      />
      <svg
        viewBox="0 0 1000 1000"
        preserveAspectRatio="none"
        style={{position: 'absolute', inset: 0, width: '100%', height: '100%', opacity: 0.2, pointerEvents: 'none'}}
      >
        {visualStyle === 'cyber' && (
          <g fill="none" stroke={palette[0]} strokeWidth="2">
            {Array.from({length: 11}, (_, index) => (
              <React.Fragment key={index}>
                <path d={`M${index * 100} 0V1000`} opacity=".22" />
                <path d={`M0 ${index * 100}H1000`} opacity=".22" />
              </React.Fragment>
            ))}
            <path
              d="M0 250H1000"
              stroke={palette[1]}
              strokeWidth="5"
              opacity=".36"
              transform={`translate(0 ${((frame * 4) % 1200) - 200})`}
            />
          </g>
        )}
        {visualStyle === 'ember' && (
          <g fill="none" stroke={palette[0]} strokeWidth="5">
            <path d="M-80 850C180 710 20 540 310 420S450 140 620 -40" opacity=".45" />
            <path d="M310 1020C570 820 390 670 730 510S850 180 1080 80" opacity=".3" />
            {[0, 1, 2, 3, 4].map((index) => (
              <circle
                key={index}
                cx={120 + index * 190}
                cy={((frame * (1.4 + index * 0.18) + index * 173) % 1100) - 50}
                r={4 + (index % 3) * 3}
                fill={palette[index % palette.length]}
                stroke="none"
              />
            ))}
          </g>
        )}
        {visualStyle === 'forest' && (
          <g fill={palette[1]} stroke={palette[0]} strokeWidth="4" opacity=".7">
            <path d="M-80 1030C160 790 40 550 300 340S410 90 560 -40" fill="none" strokeWidth="12" />
            {[
              'M95 760C20 690 35 630 130 650C150 700 135 735 95 760Z',
              'M198 565C270 485 325 500 295 585C250 610 220 600 198 565Z',
              'M330 380C250 320 270 255 360 285C385 330 370 360 330 380Z',
              'M430 205C500 120 555 145 525 230C480 255 450 240 430 205Z',
            ].map((path) => <path key={path} d={path} />)}
            <path d="M1080 -30C820 220 960 470 700 670S600 920 470 1060" fill="none" strokeWidth="9" />
          </g>
        )}
        {visualStyle === 'violet' && (
          <g fill="none" stroke={palette[0]} strokeWidth="4">
            <circle cx="500" cy="500" r="290" opacity=".35" />
            <circle cx="500" cy="500" r="410" opacity=".2" strokeDasharray="8 22" />
            <ellipse
              cx="500"
              cy="500"
              rx="460"
              ry="180"
              opacity=".45"
              transform={`rotate(${(frame * 0.35) % 360} 500 500)`}
            />
            <path d="M140 160 185 70 230 160 320 205 230 250 185 340 140 250 50 205Z" opacity=".5" />
            <path d="M820 830 850 770 880 830 940 860 880 890 850 950 820 890 760 860Z" opacity=".5" />
          </g>
        )}
      </svg>
      {scenes.map((scene) => (
        <Sequence
          key={`scene-${scene.fromFrame}`}
          from={scene.fromFrame}
          durationInFrames={scene.durationInFrames}
        >
          <VisualScene
            scene={scene}
            visualStyle={visualStyle}
            visualPalette={palette}
            visualSeed={visualSeed}
          />
        </Sequence>
      ))}
      {[0, 1, 2, 3, 4, 5, 6, 7].map((index) => {
        const x = (index * 37 + 11) % 100;
        const y = (index * 61 + 17) % 100;
        const drift = Math.sin(frame / (17 + index * 2) + index) * 14;
        return (
          <div
            key={`particle-${index}`}
            style={{
              position: 'absolute',
              left: `${x}%`,
              top: `${y}%`,
              width: index % 3 === 0 ? 5 : 3,
              height: index % 3 === 0 ? 5 : 3,
              borderRadius: '50%',
              background: palette[index % palette.length],
              opacity: 0.3,
              transform: `translateY(${drift}px)`,
              boxShadow: `0 0 18px ${palette[index % palette.length]}`,
            }}
          />
        );
      })}
      <div
        style={{
          position: 'absolute',
          left: 0,
          bottom: 0,
          width: `${((frame + 1) / durationInFrames) * 100}%`,
          height: 5,
          background: `linear-gradient(90deg, ${palette[0]}, ${palette[1]})`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          right: 56,
          bottom: 36,
          fontSize: 16,
          letterSpacing: 3,
          color: `${palette[0]}aa`,
        }}
      >
        {String(activeSceneIndex + 1).padStart(2, '0')} / {String(scenes.length).padStart(2, '0')}
      </div>
    </AbsoluteFill>
  );
};
