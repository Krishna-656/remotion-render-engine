export type SceneType =
  | 'hook'
  | 'comparison'
  | 'code'
  | 'stat'
  | 'diagram'
  | 'visual'
  | '3d-hologram'
  | 'isometric-circuit'
  | 'neural-synapse'
  | 'code-terminal'
  | 'quiz'
  | 'dynamic';

export type QuizSceneData = {
  question: string;
  options: string[];
  ctaText?: string;
};

export type DynamicSceneData = {
  componentId: string;
  title?: string;
  fallbackType?: 'diagram' | 'stat' | 'comparison' | 'visual';
  fallbackData?: Record<string, unknown>;
};

export type Hologram3DData = {
  modelType: 'microchip' | 'globe' | 'cube';
  title?: string;
  badge?: string;
  specs?: Array<{label: string; value: string}>;
};

export type IsometricCircuitData = {
  title?: string;
  coreLabel?: string;
  components?: Array<{id: string; name: string; status?: string}>;
  dataFlowText?: string;
};

export type NeuralSynapseData = {
  title?: string;
  architecture?: string;
  activeEquation?: string;
  metrics?: Array<{label: string; value: string}>;
};

export type CodeTerminalData = {
  filename?: string;
  language?: string;
  code?: string;
  command?: string;
  output?: string;
  memoryDump?: Array<{address: string; hex: string; desc: string}>;
};

export type SceneVisualData =
  | {
      imageQuery: string;
    }
  | {
      leftTitle: string;
      leftPoints: string[];
      rightTitle: string;
      rightPoints: string[];
    }
  | {
      language: string;
      code: string;
      highlightLines: number[];
      fatalLine?: number;
      errorBadge?: string;
    }
  | {
      value: string;
      label: string;
      subtext?: string;
    }
  | {
      nodes: Array<{id: string; label: string}>;
      edges: Array<{from: string; to: string; label?: string}>;
    }
  | Hologram3DData
  | IsometricCircuitData
  | NeuralSynapseData
  | CodeTerminalData
  | QuizSceneData
  | DynamicSceneData;

export type SceneComponentProps = {
  palette: string[];
  panelColor: string;
  surfaceColor: string;
  cardRadius: number;
  portrait: boolean;
  durationInFrames: number;
  keywords?: string[];
  captions?: Array<{text: string; startMs: number; endMs: number}>;
};
