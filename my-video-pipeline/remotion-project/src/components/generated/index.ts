import type React from 'react';
import type {SceneComponentProps} from '../types';

export type DynamicSceneComponent = React.FC<SceneComponentProps>;

export const DYNAMIC_SCENES: Record<string, DynamicSceneComponent> = {};
