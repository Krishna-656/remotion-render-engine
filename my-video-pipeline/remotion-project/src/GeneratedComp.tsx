import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Easing,
  interpolate,
  random,
  Sequence,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {ArchitectureDiagram} from './components/ArchitectureDiagram';
import {CodeBlock} from './components/CodeBlock';
import {ComparisonCard} from './components/ComparisonCard';
import {DynamicSceneHost} from './components/DynamicSceneHost';
import {FilmGrain} from './components/FilmGrain';
import {HackerTerminalScene} from './components/HackerTerminalScene';
import {Hologram3DScene} from './components/Hologram3DScene';
import {HookScene} from './components/HookScene';
import {IsometricCircuitScene} from './components/IsometricCircuitScene';
import {KenBurnsImage} from './components/KenBurnsImage';
import {KineticSubtitles} from './components/KineticSubtitles';
import {NeuralSynapseScene} from './components/NeuralSynapseScene';
import {QuizScene} from './components/QuizScene';
import {StatCallout} from './components/StatCallout';
import {SceneType, SceneVisualData} from './components/types';
import {notoSansTeluguFont} from './fonts';
import {entranceSpringConfig, VISUAL_THEMES, VisualStyle} from './theme';

type VisualType = 'hook' | 'comparison' | 'flow' | 'chart' | 'network' | 'closing';
type SceneMotion = 'rise' | 'slide-left' | 'slide-right' | 'zoom' | 'float' | '3d-swoop' | 'tilt-down';
type SceneEffect = 'glow' | 'orbit' | 'ripple' | 'particles' | 'bokeh';
const SCENE_MOTIONS: SceneMotion[] = ['rise', 'slide-left', 'slide-right', 'zoom', 'float', '3d-swoop', 'tilt-down'];
const SCENE_EFFECTS: SceneEffect[] = ['glow', 'orbit', 'ripple', 'particles', 'bokeh'];

const hashString = (value: string): number => {
  let hash = 2166136261;
  for (let index = 0; index < value.length; index += 1) {
    hash = Math.imul(hash ^ value.charCodeAt(index), 16777619);
  }
  return hash >>> 0;
};

const hslToHex = (hue: number, lightness: number, saturation: number): string => {
  const chroma = (1 - Math.abs(2 * lightness - 1)) * saturation;
  const section = hue * 6;
  const secondary = chroma * (1 - Math.abs((section % 2) - 1));
  const [red, green, blue] =
    section < 1 ? [chroma, secondary, 0]
      : section < 2 ? [secondary, chroma, 0]
        : section < 3 ? [0, chroma, secondary]
          : section < 4 ? [0, secondary, chroma]
            : section < 5 ? [secondary, 0, chroma]
              : [chroma, 0, secondary];
  const offset = lightness - chroma / 2;
  return `#${[red, green, blue]
    .map((channel) => Math.round((channel + offset) * 255).toString(16).padStart(2, '0'))
    .join('')}`;
};

const shadeHex = (color: string, factor: number): string => {
  const channels = color.match(/[0-9a-f]{2}/gi);
  if (!channels || channels.length < 3) {
    return '#080914';
  }
  return `#${channels.slice(0, 3)
    .map((channel) => Math.round(parseInt(channel, 16) * factor).toString(16).padStart(2, '0'))
    .join('')}`;
};

const paletteForTitle = (title: string): string[] => {
  const hash = hashString(title.toLocaleLowerCase());
  const hue = hash / 0x100000000;
  return [0, 0.11, 0.48, 0.69].map((offset, index) =>
    hslToHex((hue + offset) % 1, [0.68, 0.74, 0.7, 0.76][index], 0.78),
  );
};

const smoothInterpolate = (
  frame: number,
  inputRange: number[],
  outputRange: number[],
): number =>
  interpolate(frame, inputRange, outputRange, {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

export type CaptionWord = {
  text: string;
  startMs: number;
  endMs: number;
  sceneIndex?: number;
};

export type VideoScene = {
  title: string;
  narration: string;
  captionNarration?: string;
  visualType: VisualType;
  sceneType?: SceneType;
  visualData?: SceneVisualData;
  overlayText?: string;
  chapterNumber?: number;
  chapterTitle?: string;
  imageQuery?: string;
  imagePath?: string;
  sfxIntent?: 'whoosh' | 'pop' | 'riser' | 'none';
  labels: string[];
  values: number[];
  hookText: string;
  visualCue: string;
  motion?: SceneMotion;
  effect?: SceneEffect;
  audioFile?: string | null;
  fromFrame: number;
  durationInFrames: number;
  captions?: CaptionWord[];
  keywords?: string[];
};

export type GeneratedVideoProps = {
  title: string;
  subtitle: string;
  accentColor: string;
  visualPalette: string[];
  visualSeed: number;
  seed?: number;
  visualStyle: VisualStyle;
  aspectRatio: '9:16' | '16:9';
  videoMode?: 'short' | 'long';
  scenes: VideoScene[];
  audioDurationInFrames?: number;
  captions?: boolean | CaptionWord[];
  audio: {
    voiceoverFile?: string | null;
    bgmFile?: string | null;
    sfxFile?: string | null;
    sfxFiles?: Partial<Record<'whoosh' | 'pop' | 'riser', string>>;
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
  seed: 0,
  visualStyle: 'cyber',
  aspectRatio: '9:16',
  videoMode: 'short',
  scenes: [],
  audio: {bgmVolume: 0.12, sfxVolume: 0.35},
};

const SceneEffectLayer: React.FC<{
  effect: SceneEffect;
  frame: number;
  palette: string[];
  sceneIndex: number;
  seed: number;
}> = ({effect, frame, palette, sceneIndex, seed}) => {
  const phase = (frame % 90) / 90;
  const glowId = `scene-glow-${sceneIndex}`;

  return (
    <svg
      viewBox="0 0 1000 1000"
      preserveAspectRatio="none"
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        zIndex: 0,
        opacity: 0.62,
        pointerEvents: 'none',
      }}
    >
      {effect === 'glow' && (
        <>
          <defs>
            <radialGradient id={glowId}>
              <stop offset="0%" stopColor={palette[0]} stopOpacity=".42" />
              <stop offset="55%" stopColor={palette[1]} stopOpacity=".16" />
              <stop offset="100%" stopColor={palette[1]} stopOpacity="0" />
            </radialGradient>
          </defs>
          <circle
            cx={220 + Math.sin(frame / 38) * 55}
            cy={500 + Math.cos(frame / 52) * 75}
            r={330 + Math.sin(frame / 46) * 24}
            fill={`url(#${glowId})`}
          />
          <circle
            cx={800 + Math.cos(frame / 44) * 45}
            cy={320 + Math.sin(frame / 57) * 65}
            r="240"
            fill={`url(#${glowId})`}
          />
        </>
      )}
      {effect === 'orbit' && (
        <g
          fill="none"
          stroke={palette[1]}
          transform={`rotate(${frame * 0.3} 500 500)`}
        >
          <ellipse cx="500" cy="500" rx="430" ry="180" strokeWidth="3" opacity=".34" />
          <ellipse cx="500" cy="500" rx="350" ry="470" strokeWidth="2" opacity=".25" />
          <circle cx="930" cy="500" r="13" fill={palette[0]} stroke="none" />
          <circle cx="500" cy="30" r="9" fill={palette[2]} stroke="none" />
        </g>
      )}
      {effect === 'ripple' && (
        <g fill="none" stroke={palette[0]} strokeWidth="4">
          {[0, 1, 2].map((index) => {
            const ringPhase = (phase + index / 3) % 1;
            return (
              <circle
                key={index}
                cx="500"
                cy="500"
                r={90 + ringPhase * 480}
                opacity={Math.sin(Math.PI * ringPhase) * 0.34}
              />
            );
          })}
        </g>
      )}
      {effect === 'particles' && (
        <g fill={palette[1]}>
          {[0, 1, 2, 3, 4, 5, 6].map((index) => (
            <circle
              key={index}
              cx={50 + random(`${seed}-${sceneIndex}-${index}-particle-x`) * 900 + Math.sin(frame / (32 + index * 3) + index) * 22}
              cy={((frame * (0.9 + index * 0.12) + random(`${seed}-${sceneIndex}-${index}-particle-y`) * 1100) % 1100) - 50}
              r={5 + (index % 3) * 3}
              opacity=".44"
            />
          ))}
        </g>
      )}
      {effect === 'bokeh' && (
        <g fill={palette[0]}>
          {[0, 1, 2, 3, 4, 5].map((index) => {
            const x = 80 + random(`${seed}-${sceneIndex}-${index}-bokeh-x`) * 840 + Math.sin(frame / (36 + index * 3) + index) * 24;
            const y = 100 + random(`${seed}-${sceneIndex}-${index}-bokeh-y`) * 800 + Math.cos(frame / (44 + index * 2) + index) * 32;
            return (
              <circle
                key={index}
                cx={x}
                cy={y}
                r={18 + (index % 3) * 12}
                opacity={0.08 + (Math.sin(frame / 35 + index) + 1) * 0.07}
              />
            );
          })}
        </g>
      )}
    </svg>
  );
};

const StructuredSceneContent: React.FC<{
  scene: VideoScene;
  sceneIndex: number;
  seed: number;
  palette: string[];
  theme: (typeof VISUAL_THEMES)[VisualStyle];
  portrait: boolean;
}> = ({scene, sceneIndex, seed, palette, theme, portrait}) => {
  const componentProps = {
    palette,
    panelColor: theme.panel,
    surfaceColor: theme.surface,
    cardRadius: theme.cardRadius,
    portrait,
    durationInFrames: scene.durationInFrames,
    captions: scene.captions,
    keywords: scene.keywords,
  };
  const visualData = scene.visualData;
  const frame = useCurrentFrame();

  if (scene.sceneType === 'hook') {
    return (
      <HookScene
        {...componentProps}
        hookText={scene.hookText || scene.title}
      />
    );
  }
  if (scene.sceneType === 'comparison') {
    const data =
      visualData && 'leftTitle' in visualData
        ? visualData
        : {
            leftTitle: scene.labels[0] ?? 'Option A',
            leftPoints: scene.labels.slice(2, 3),
            rightTitle: scene.labels[1] ?? 'Option B',
            rightPoints: scene.labels.slice(3, 4),
          };
    return <ComparisonCard {...componentProps} data={data} />;
  }
  if (scene.sceneType === 'code') {
    const data =
      visualData && 'code' in visualData && 'highlightLines' in visualData
        ? visualData
        : {language: 'text', code: scene.narration, highlightLines: [1]};
    return <CodeBlock {...componentProps} data={data} />;
  }
  if (scene.sceneType === 'stat') {
    const data =
      visualData && 'value' in visualData
        ? visualData
        : {
            value: String(scene.values[0] ?? '01'),
            label: scene.title,
            subtext: scene.narration,
          };
    return <StatCallout {...componentProps} data={data} />;
  }
  if (scene.sceneType === 'diagram') {
    const data =
      visualData && 'nodes' in visualData
        ? visualData
        : {
            nodes: scene.labels.slice(0, 4).map((label, index) => ({
              id: `fallback-${index}`,
              label,
            })),
            edges: scene.labels.slice(0, 3).map((_, index) => ({
              from: `fallback-${index}`,
              to: `fallback-${index + 1}`,
            })),
          };
    return <ArchitectureDiagram {...componentProps} data={data} />;
  }
  if (scene.sceneType === '3d-hologram') {
    const data =
      visualData && 'modelType' in visualData
        ? visualData
        : {
            modelType: 'microchip' as const,
            title: scene.title,
            badge: scene.labels[0] || '3D Real-Time Render',
            specs: scene.labels.slice(1, 4).map((l, i) => ({
              label: l,
              value: String(scene.values[i] ?? `${(i + 1) * 3}nm`),
            })),
          };
    return <Hologram3DScene {...componentProps} data={data} />;
  }
  if (scene.sceneType === 'isometric-circuit') {
    const data =
      visualData && 'coreLabel' in visualData
        ? visualData
        : {
            title: scene.title,
            coreLabel: scene.labels[0] || '3nm Silicon Core',
            components: scene.labels.slice(1, 4).map((label, idx) => ({
              id: `comp-${idx}`,
              name: label,
              status: 'ACTIVE',
            })),
            dataFlowText: scene.narration.slice(0, 70),
          };
    return <IsometricCircuitScene {...componentProps} data={data} />;
  }
  if (scene.sceneType === 'neural-synapse') {
    const data =
      visualData && 'architecture' in visualData
        ? visualData
        : {
            title: scene.title,
            architecture: scene.labels[0] || 'Synaptic Layer Net',
            activeEquation: 'Attention(Q,K,V) = softmax(Q·Kᵀ / √d) · V',
            metrics: scene.labels.slice(1, 4).map((label, idx) => ({
              label,
              value: String(scene.values[idx] ?? `${(idx + 1) * 12}B`),
            })),
          };
    return <NeuralSynapseScene {...componentProps} data={data} />;
  }
  if (scene.sceneType === 'code-terminal') {
    const data =
      visualData && 'code' in visualData
        ? visualData
        : {
            filename: `${scene.labels[0]?.toLowerCase().replace(/\s+/g, '_') || 'compiler'}.py`,
            language: 'python',
            code: scene.narration.slice(0, 180),
            command: 'sysctl -w vm.max_map_count=262144',
            output: 'STATUS 200 OK',
            memoryDump: [
              {address: '0x7FFF0010', hex: '0x4A6F686E', desc: 'ALLOC_OK'},
              {address: '0x7FFF0018', hex: '0xDEADBEEF', desc: 'CANARY_HASH'},
              {address: '0x7FFF0020', hex: '0x00000001', desc: 'FLAG_ACTIVE'},
            ],
          };
    return <HackerTerminalScene {...componentProps} data={data} />;
  }
  if (scene.sceneType === 'quiz') {
    const qData =
      visualData && 'question' in visualData && 'options' in visualData
        ? visualData
        : {
            question: scene.title,
            options: scene.labels.slice(0, 3),
            ctaText: 'Comment A, B, or C for the answer + guide',
          };
    return <QuizScene {...componentProps} data={qData} />;
  }
  if (scene.sceneType === 'dynamic') {
    const dynData =
      visualData && 'componentId' in visualData ? visualData : undefined;
    const fallbackDiagram = (
      <ArchitectureDiagram
        {...componentProps}
        data={{
          nodes: (scene.labels.length > 0 ? scene.labels.slice(0, 4) : [scene.title]).map(
            (label, index) => ({
              id: `dyn-fallback-${index}`,
              label,
            }),
          ),
          edges: scene.labels.slice(0, 3).map((_, index) => ({
            from: `dyn-fallback-${index}`,
            to: `dyn-fallback-${index + 1}`,
          })),
        }}
      />
    );
    return (
      <DynamicSceneHost
        {...componentProps}
        componentId={dynData?.componentId}
        fallback={fallbackDiagram}
      />
    );
  }
  if (scene.sceneType === 'visual') {
    return (
      <div
        style={{
            position: 'absolute',
            inset: 0,
          display: 'flex',
          flexDirection: 'column',
            justifyContent: 'flex-end',
            alignItems: 'flex-start',
            padding: portrait ? '0 72px 220px' : '0 120px 190px',
            background:
              'linear-gradient(180deg, transparent 38%, rgba(5,8,18,.28) 60%, rgba(5,8,18,.82) 100%)',
        }}
      >
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            gap: portrait ? 20 : 28,
            marginBottom: 22,
          }}
        >
          {scene.labels.slice(0, 4).map((label, index) => {
            const reveal = interpolate(frame, [index * 8, index * 8 + 14], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.cubic),
            });
            return (
              <span
                key={`${label}-${index}`}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 10,
                  color: palette[index % palette.length],
                  fontSize: portrait ? 18 : 21,
                  fontWeight: 800,
                  letterSpacing: 1.5,
                  textTransform: 'uppercase',
                  opacity: reveal,
                  transform: `translateX(${(1 - reveal) * 18}px)`,
                  textShadow: '0 3px 18px rgba(0,0,0,.9)',
                }}
              >
                <span style={{width: 8, height: 8, borderRadius: '50%', background: 'currentColor'}} />
                {label}
              </span>
            );
          })}
        </div>
        <div
          style={{
            maxWidth: portrait ? 920 : 1280,
            color: '#f8fafc',
            fontSize: portrait ? 38 : 48,
            fontWeight: 800,
            lineHeight: 1.2,
            textShadow: '0 5px 30px rgba(0,0,0,.95)',
          }}
        >
          {scene.overlayText || scene.captionNarration || scene.narration}
        </div>
      </div>
    );
  }

  return (
    <div
      style={{
        position: 'relative',
        width: '100%',
        height: portrait ? '72%' : '78%',
        minHeight: portrait ? 640 : 460,
        maxWidth: portrait ? 900 : 1500,
        overflow: 'hidden',
        borderRadius: theme.cardRadius,
        border: `1px solid ${palette[0]}66`,
        background: `radial-gradient(ellipse at center, ${palette[0]}22, ${theme.panel})`,
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'flex-end',
          padding: portrait ? 34 : 48,
          background:
            'linear-gradient(180deg, transparent 30%, rgba(5,8,18,.55) 60%, rgba(5,8,18,.9))',
        }}
      >
        <div
          style={{
            color: palette[0],
            fontSize: portrait ? 20 : 23,
            letterSpacing: 2,
            textTransform: 'uppercase',
          }}
        >
          {scene.title}
        </div>
        {scene.overlayText && (
          <div
            style={{
              marginTop: 12,
              color: '#e2e8f0',
              fontSize: portrait ? 22 : 25,
              lineHeight: 1.35,
            }}
          >
            {scene.overlayText}
          </div>
        )}
      </div>
    </div>
  );
};

const VisualScene: React.FC<{
  scene: VideoScene;
  sceneIndex: number;
  visualStyle: VisualStyle;
  visualPalette: string[];
  visualSeed: number;
  seed: number;
}> = ({scene, sceneIndex, visualStyle, visualPalette, visualSeed, seed}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const portrait = height > width;
  const theme = VISUAL_THEMES[visualStyle] ?? VISUAL_THEMES.cyber;
  const palette = visualPalette.length >= 4 ? visualPalette : theme.palette;
  const accentColor = palette[0];
  const sceneOffset = Math.abs(visualSeed) % SCENE_MOTIONS.length;
  const motion = scene.motion ?? SCENE_MOTIONS[(sceneIndex + sceneOffset) % SCENE_MOTIONS.length];
  const effect = scene.effect ?? SCENE_EFFECTS[(sceneIndex + sceneOffset) % SCENE_EFFECTS.length];
  const hasStructuredScene = Boolean(scene.sceneType);
  const entry = spring({
    frame,
    fps,
    config: entranceSpringConfig,
  });
  const enter = interpolate(entry, [0, 1], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Continuous slow camera drift (1.00 to 1.04)
  const cameraDrift = interpolate(frame, [0, Math.max(1, scene.durationInFrames)], [1.00, 1.04], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Keyword zoom punch (1.00 to 1.06) on spoken beat
  const punchFrame = Math.max(0, frame - 10);
  const keywordPunch = spring({
    frame: punchFrame,
    fps,
    config: {damping: 10, stiffness: 220, mass: 0.4},
  });
  const punchScale = 1 + (frame >= 10 && frame < 28 ? keywordPunch * 0.055 : 0);
  const totalScale = cameraDrift * punchScale;

  const travel = (1 - enter) * 58;
  const pulse = motion === 'float'
    ? 1 + Math.sin(frame / 30) * 0.035
    : 1 + Math.sin(frame / 42) * 0.012;
  const entryTransform =
    motion === '3d-swoop'
      ? `perspective(1200px) translateZ(${(1 - enter) * -220}px) rotateX(${(1 - enter) * 16 + Math.sin(frame / 36) * 1.5}deg) rotateY(${(1 - enter) * -18 + Math.cos(frame / 42) * 1.2}deg) scale(${(0.92 + enter * 0.08) * totalScale})`
      : motion === 'tilt-down'
        ? `perspective(1200px) translateZ(${(1 - enter) * -160}px) translateY(${travel * 0.7}px) rotateX(${(1 - enter) * -22 + Math.sin(frame / 40) * 1.2}deg) scale(${(0.93 + enter * 0.07) * totalScale})`
        : motion === 'slide-left'
          ? `translateX(${travel}px) scale(${(0.985 + enter * 0.015) * totalScale})`
          : motion === 'slide-right'
            ? `translateX(${-travel}px) scale(${(0.985 + enter * 0.015) * totalScale})`
            : motion === 'zoom'
              ? `scale(${(0.94 + enter * 0.06) * totalScale})`
              : motion === 'float'
                ? `translateY(${(1 - enter) * 28 + Math.sin(frame / 30) * 5}px) rotate(${(1 - enter) * -1.5}deg) scale(${totalScale})`
                : `translateY(${travel}px) scale(${(0.985 + enter * 0.015) * totalScale})`;
  const labels = scene.labels;

  return (
    <AbsoluteFill
      style={{
        opacity: Math.max(0.28, enter), // Prevent 0-opacity black dips at scene transitions
        transform: entryTransform,
        transformStyle: 'preserve-3d',
      }}
    >
      {scene.imagePath && (
        <KenBurnsImage
          imagePath={scene.imagePath}
          seed={seed + sceneIndex}
          durationInFrames={scene.durationInFrames}
        />
      )}
      <SceneEffectLayer
        effect={effect}
        frame={frame}
        palette={palette}
        sceneIndex={sceneIndex}
        seed={seed}
      />
      <div
        style={{
          position: 'relative',
          zIndex: 1,
          width: '100%',
          height: '100%',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: portrait ? '135px 54px 170px' : 100,
        }}
      >
        {scene.chapterTitle ? (
          <div
            style={{
              position: 'absolute',
              top: portrait ? 62 : 54,
              left: portrait ? 0 : 110,
              right: portrait ? 0 : undefined,
              display: 'flex',
              flexDirection: 'column',
              alignItems: portrait ? 'center' : 'flex-start',
              gap: 10,
              padding: portrait ? '0 54px' : 0,
              textAlign: portrait ? 'center' : 'left',
            }}
          >
            <div
              style={{
                color: `${accentColor}dd`,
                fontSize: portrait ? 14 : 16,
                fontWeight: 700,
                letterSpacing: 2,
                textTransform: 'uppercase',
              }}
            >
              Chapter {scene.chapterNumber} · {scene.chapterTitle}
            </div>
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: portrait ? 'center' : 'flex-start',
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
          </div>
        ) : (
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
        )}

      {hasStructuredScene ? (
        <div
          style={{
            position: 'relative',
            zIndex: 1,
            width: '100%',
            height: '100%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <StructuredSceneContent
            scene={scene}
            sceneIndex={sceneIndex}
            seed={seed}
            palette={palette}
            theme={theme}
            portrait={portrait}
          />
        </div>
      ) : (
      <div style={{display: 'contents'}}>
      {scene.visualType === 'hook' && (
        <div
          style={{
            width: '100%',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: portrait ? 38 : 14,
            transform: `scale(${smoothInterpolate(frame, [0, 18], [0.92, 1])})`,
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
                r={smoothInterpolate(frame, [0, 18], [10, 170])}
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
                transform={`translate(0 ${smoothInterpolate(frame, [0, 20], [-70, 0])})`}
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
                const reveal = smoothInterpolate(frame, [10 + index * 7, 30 + index * 7], [0, 1]);
                const dash = smoothInterpolate(frame, [8 + index * 5, 28 + index * 5], [135, 0]);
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
                    <circle cx={x + 110} cy="560" r={12 + Math.sin(frame / 24 + index) * 2} fill={palette[index]} />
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
                r={smoothInterpolate(frame, [0, 18], [10, 170])}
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
                const reveal = smoothInterpolate(frame, [8 + index * 7, 30 + index * 7], [0, 1]);
                return (
                  <g key={label} opacity={reveal}>
                    <path d={`M570 340 C700 340 690 ${y + 60} 825 ${y + 60}`} fill="none" stroke={palette[index]} strokeWidth="4" />
                    <rect x="825" y={y} width="440" height="120" rx={theme.cardRadius} fill={theme.panel} stroke={palette[index]} strokeWidth="3" />
                    <circle cx="880" cy={y + 60} r={13 + Math.sin(frame / 24 + index) * 2} fill={palette[index]} />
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
                  opacity={smoothInterpolate(frame, [8 + side * 12, 32 + side * 12], [0, 1])}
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
            const opacity = smoothInterpolate(frame, [index * 12, index * 12 + 24], [0, 1]);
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
            const barHeight = smoothInterpolate(frame, [index * 10, index * 10 + 42], [0, height]);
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
            const reveal = smoothInterpolate(frame, [index * 14, index * 14 + 28], [0, 1]);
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
            const reveal = smoothInterpolate(frame, [index * 10, index * 10 + 24], [0, 1]);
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
            const barWidth = smoothInterpolate(frame, [index * 10, index * 10 + 38], [0, value * 5.4]);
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
            const reveal = smoothInterpolate(frame, [index * 9, index * 9 + 26], [0, 1]);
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
                transform: `scale(${1 + Math.sin(frame / (42 + index * 8)) * 0.018})`,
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
      </div>
      )}
      </div>
    </AbsoluteFill>
  );
};

export const GeneratedComp: React.FC<GeneratedVideoProps> = ({
  title = '',
  visualStyle = 'cyber',
  visualPalette,
  visualSeed,
  seed = visualSeed,
  scenes,
  audio,
  captions = true,
}) => {
  const frame = useCurrentFrame();
  const {durationInFrames, width, height} = useVideoConfig();
  const theme = VISUAL_THEMES[visualStyle] ?? VISUAL_THEMES.cyber;
  const palette = visualPalette?.length >= 4 ? visualPalette : paletteForTitle(title);
  const renderSeed = Number.isFinite(visualSeed) && visualSeed !== 0 ? Math.abs(visualSeed!) : hashString(title);
  const deterministicSeed = Number.isFinite(seed) ? Math.abs(seed!) : renderSeed;
  const accentColor = palette[0];
  const ambientX = Math.sin(frame / 110) * 7;
  const ambientY = Math.cos(frame / 145) * 6;
  const ambientScale = 1 + Math.sin(frame / 95) * 0.08;
  const activeSceneIndex = Math.max(
    0,
    scenes.findIndex((scene) => frame >= scene.fromFrame && frame < scene.fromFrame + scene.durationInFrames),
  );
  const musicVolumeScale = Math.max(0, audio.bgmVolume / 0.12);
  const duckedBgmVolume = Math.min(1, 0.05 * musicVolumeScale);
  const transitionBgmVolume = Math.min(1, 0.16 * musicVolumeScale);
  const bgmVolumeAt = (audioFrame: number): number => {
    // Smooth S-curve (cosine) initial fade-in
    let volume =
      audioFrame >= 45
        ? duckedBgmVolume
        : duckedBgmVolume * 0.5 * (1 - Math.cos((Math.PI * audioFrame) / 45));

    const halfSpan = 15; // 15 frames (~500ms) smooth transition swell window
    for (const scene of scenes.slice(0, -1)) {
      const boundary = scene.fromFrame + scene.durationInFrames;
      const dist = Math.abs(audioFrame - boundary);
      if (dist <= halfSpan) {
        // Cosine bell curve for seamless swell without abrupt volume corners
        const factor = 0.5 * (1 + Math.cos((Math.PI * dist) / halfSpan));
        const swellVolume = duckedBgmVolume + (transitionBgmVolume - duckedBgmVolume) * factor;
        volume = Math.max(volume, swellVolume);
      }
    }
    return volume;
  };

  // Keyword SFX Triggers (plays subtle sound accents on keyword timestamps)
  const keywordSfxTriggers = React.useMemo(() => {
    const triggers: {frame: number; key: string}[] = [];
    if (!audio.sfxFiles) return triggers;
    const allWords: CaptionWord[] = Array.isArray(captions) ? captions : [];

    for (const scene of scenes) {
      const sceneKeywords = scene.keywords ?? [];
      if (sceneKeywords.length === 0) continue;
      const cleanKeywords = sceneKeywords.map((k) => k.toLowerCase().replace(/[^a-z0-9]/g, ''));
      const sceneWords = scene.captions && scene.captions.length > 0 ? scene.captions : allWords;

      for (const w of sceneWords) {
        const cleanWord = w.text.toLowerCase().replace(/[^a-z0-9]/g, '');
        if (cleanKeywords.includes(cleanWord)) {
          const kwFrame = Math.round((w.startMs / 1000) * 30);
          if (
            kwFrame >= scene.fromFrame + 12 &&
            kwFrame < scene.fromFrame + scene.durationInFrames - 8 &&
            !triggers.some((t) => Math.abs(t.frame - kwFrame) < 18)
          ) {
            triggers.push({frame: kwFrame, key: `kw-${scene.fromFrame}-${kwFrame}`});
          }
        }
      }
    }
    return triggers;
  }, [scenes, captions, audio.sfxFiles]);

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(ellipse at 18% 18%, ${palette[0]}38 0%, transparent 44%), radial-gradient(ellipse at 82% 78%, ${palette[1]}30 0%, transparent 48%), linear-gradient(145deg, ${shadeHex(palette[0], 0.28)} 0%, ${shadeHex(palette[1], 0.22)} 52%, ${shadeHex(palette[2], 0.14)} 100%)`,
        color: 'white',
        fontFamily: `"Montserrat", ${notoSansTeluguFont.fontFamily}, "Noto Sans Telugu", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Inter", sans-serif`,
        overflow: 'hidden',
      }}
    >
      {/* Cinematic Cyber Grid Backdrop */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          backgroundImage: `linear-gradient(to right, ${palette[0]}15 1px, transparent 1px), linear-gradient(to bottom, ${palette[0]}15 1px, transparent 1px)`,
          backgroundSize: '48px 48px',
          opacity: 0.5,
          maskImage: 'radial-gradient(ellipse at center, black 45%, transparent 85%)',
          WebkitMaskImage: 'radial-gradient(ellipse at center, black 45%, transparent 85%)',
          pointerEvents: 'none',
          zIndex: 1,
        }}
      />
      {/* Cinematic Edge Vignette */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: 'radial-gradient(ellipse at center, transparent 52%, rgba(2, 6, 23, 0.8) 100%)',
          pointerEvents: 'none',
          zIndex: 4,
        }}
      />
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
            volume={bgmVolumeAt}
            loop
          />
        </Sequence>
      )}
      {scenes.map((scene, sceneIndex) => {
        const intent =
          scene.sfxIntent ??
          (sceneIndex === scenes.length - 1
            ? 'riser'
            : scene.sceneType === 'hook' || scene.sceneType === 'stat' || scene.visualType === 'hook' || scene.visualType === 'chart'
              ? 'pop'
              : 'whoosh');
        if (intent === 'none') return null;
        const sfxPath = audio.sfxFiles?.[intent] ?? audio.sfxFile;
        if (!sfxPath) return null;
        return (
          <Sequence
            key={`sfx-${scene.fromFrame}`}
            from={scene.fromFrame}
            durationInFrames={30}
          >
            <Audio
              src={staticFile(sfxPath)}
              volume={(audioFrame) =>
                interpolate(audioFrame, [0, 5, 24, 30], [0, audio.sfxVolume, audio.sfxVolume * 0.2, 0], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                })
              }
            />
          </Sequence>
        );
      })}
      {keywordSfxTriggers.map((t) => {
        const popPath = audio.sfxFiles?.pop ?? audio.sfxFiles?.whoosh ?? audio.sfxFile;
        if (!popPath) return null;
        return (
          <Sequence key={t.key} from={t.frame} durationInFrames={20}>
            <Audio
              src={staticFile(popPath)}
              volume={(audioFrame) =>
                interpolate(audioFrame, [0, 2, 12, 20], [0, audio.sfxVolume * 0.35, audio.sfxVolume * 0.08, 0], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                })
              }
            />
          </Sequence>
        );
      })}

      <div
        style={{
          position: 'absolute',
          width: width > height ? 1050 : 1250,
          height: width > height ? 1050 : 1250,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${palette[0]}55 0%, ${palette[0]}1f 38%, transparent 72%)`,
          opacity: 0.62,
          top: height > width ? -720 : -650,
          right: height > width ? -540 : -350,
          transform: `translate(${ambientX}%, ${ambientY}%) scale(${ambientScale})`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          width: width > height ? 900 : 1050,
          height: width > height ? 900 : 1050,
          left: height > width ? -650 : -380,
          bottom: height > width ? -640 : -540,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${palette[1]}48 0%, ${palette[1]}18 40%, transparent 72%)`,
          opacity: 0.58,
          transform: `translate(${-ambientY}%, ${-ambientX}%) scale(${2 - ambientScale})`,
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
      {scenes.map((scene, sceneIndex) => {
        // J-cut: cut visuals ~6 frames before the first spoken word of the next scene
        const jCutOffset = sceneIndex > 0 ? 6 : 0;
        return (
          <Sequence
            key={`scene-${scene.fromFrame}`}
            from={Math.max(0, scene.fromFrame - jCutOffset)}
            durationInFrames={scene.durationInFrames + jCutOffset}
          >
            <VisualScene
              scene={scene}
              sceneIndex={sceneIndex}
              visualStyle={visualStyle}
              visualPalette={palette}
              visualSeed={renderSeed}
              seed={deterministicSeed}
            />
          </Sequence>
        );
      })}
      {[0, 1, 2, 3, 4, 5, 6, 7].map((index) => {
        const x = random(`${renderSeed}-${index}-ambient-x`) * 100;
        const y = random(`${renderSeed}-${index}-ambient-y`) * 100;
        const drift = Math.sin(frame / (48 + index * 4) + index) * 18;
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
          top: 0,
          width: `${Math.min(1, (frame + 1) / durationInFrames) * 100}%`,
          height: 4,
          background: palette[0],
          boxShadow: `0 0 14px ${palette[0]}88`,
          zIndex: 5,
        }}
      />
      {/* Scene counter relocated to top-right in portrait to preserve bottom-right safe zone */}
      <div
        style={{
          position: 'absolute',
          right: height > width ? 48 : 56,
          top: height > width ? 36 : undefined,
          bottom: height > width ? undefined : 36,
          fontSize: 16,
          letterSpacing: 3,
          color: `${palette[0]}aa`,
          zIndex: 10,
        }}
      >
        {String(activeSceneIndex + 1).padStart(2, '0')} / {String(scenes.length).padStart(2, '0')}
      </div>
      {/* Subtle organic film grain texture */}
      <FilmGrain opacity={0.045} />
      <KineticSubtitles
        scenes={scenes}
        palette={palette}
        portrait={height > width}
        captions={captions !== false}
        allCaptions={Array.isArray(captions) ? captions : undefined}
      />
    </AbsoluteFill>
  );
};
