export type SceneType = 'hook' | 'comparison' | 'code' | 'stat' | 'diagram' | 'visual';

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
    }
  | {
      value: string;
      label: string;
      subtext?: string;
    }
  | {
      nodes: Array<{id: string; label: string}>;
      edges: Array<{from: string; to: string; label?: string}>;
    };

export type SceneComponentProps = {
  palette: string[];
  panelColor: string;
  surfaceColor: string;
  cardRadius: number;
  portrait: boolean;
  durationInFrames: number;
};
