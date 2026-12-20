import {Easing, SpringConfig} from 'remotion';

export type VisualStyle = 'cyber' | 'ember' | 'forest' | 'violet';

export interface ThemeDefinition {
  surface: string;
  panel: string;
  mutedSurface: string;
  track: string;
  palette: string[];
  cardRadius: number;
  glow: string;
}

export const VISUAL_THEMES: Record<VisualStyle, ThemeDefinition> = {
  cyber: {
    surface: '#0f172a',
    panel: '#111c38',
    mutedSurface: '#0b1124',
    track: '#1e293b',
    palette: ['#38bdf8', '#818cf8', '#f59e0b', '#34d399'],
    cardRadius: 28,
    glow: 'rgba(56, 189, 248, 0.45)',
  },
  ember: {
    surface: '#291415',
    panel: '#3b1c1e',
    mutedSurface: '#1f0d0e',
    track: '#4c2225',
    palette: ['#fb923c', '#f87171', '#fbbf24', '#f43f5e'],
    cardRadius: 18,
    glow: 'rgba(251, 146, 60, 0.45)',
  },
  forest: {
    surface: '#0c221e',
    panel: '#11332c',
    mutedSurface: '#071815',
    track: '#16433a',
    palette: ['#4ade80', '#a3e635', '#2dd4bf', '#facc15'],
    cardRadius: 32,
    glow: 'rgba(74, 222, 128, 0.45)',
  },
  violet: {
    surface: '#1e1433',
    panel: '#2c1a4d',
    mutedSurface: '#140c24',
    track: '#3b2268',
    palette: ['#c084fc', '#e879f9', '#818cf8', '#f472b6'],
    cardRadius: 36,
    glow: 'rgba(192, 132, 252, 0.45)',
  },
};

export const typography = {
  fontHero: '"Montserrat", "Noto Sans Telugu", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  fontCode: '"JetBrains Mono", "Noto Sans Telugu", monospace',
  fontTelugu: '"Noto Sans Telugu", sans-serif',
  fontSize: {
    heroPortrait: 86,
    heroLandscape: 108,
    titlePortrait: 52,
    titleLandscape: 64,
    bodyPortrait: 42, // Strict rule: body text at least 40px
    bodyLandscape: 46,
    metricPortrait: 110,
    metricLandscape: 140,
    captionPortrait: 40,
    captionLandscape: 38,
    labelPortrait: 26,
    labelLandscape: 24,
  },
  fontWeight: {
    regular: 400,
    semibold: 600,
    bold: 700,
    extrabold: 800,
    black: 900,
  },
  lineHeight: {
    tight: 1.04,
    snug: 1.22,
    normal: 1.38,
  },
};

export const spacing = {
  xs: 8,
  sm: 16,
  md: 24,
  lg: 36,
  xl: 54,
  xxl: 80,
};

export const shadows = {
  card: '0 24px 60px rgba(0, 0, 0, 0.7)',
  glow: (color: string) => `0 0 40px ${color}55, 0 12px 44px rgba(0, 0, 0, 0.85)`,
  text: (color: string) => `0 4px 24px rgba(0, 0, 0, 0.9), 0 0 35px ${color}44`,
  heroText: (color: string) => `0 12px 48px rgba(0, 0, 0, 0.95), 0 0 65px ${color}77`,
};

// MOTION LANGUAGE SPECIFICATIONS:
// Entrances: spring with overshoot (damping 12, stiffness 140, mass 0.7)
export const entranceSpringConfig: Partial<SpringConfig> = {
  damping: 12,
  stiffness: 140,
  mass: 0.7,
  overshootClamping: false,
};

// Exits: fast with Easing.bezier(0.7, 0, 0.3, 1)
export const exitEasing = Easing.bezier(0.7, 0, 0.3, 1);

// Stagger: 3-4 frames per element/word
export const STAGGER_FRAMES = 4;
