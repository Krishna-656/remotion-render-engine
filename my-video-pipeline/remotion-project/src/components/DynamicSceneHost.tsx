import React from 'react';
import {DYNAMIC_SCENES} from './generated';
import type {SceneComponentProps} from './types';

type DynamicSceneHostProps = SceneComponentProps & {
  componentId?: string;
  fallback: React.ReactNode;
};

type ErrorBoundaryState = {
  hasError: boolean;
};

class DynamicSceneErrorBoundary extends React.Component<
  {fallback: React.ReactNode; children: React.ReactNode},
  ErrorBoundaryState
> {
  constructor(props: {fallback: React.ReactNode; children: React.ReactNode}) {
    super(props);
    this.state = {hasError: false};
  }

  static getDerivedStateFromError(): ErrorBoundaryState {
    return {hasError: true};
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

export const DynamicSceneHost: React.FC<DynamicSceneHostProps> = ({
  componentId,
  fallback,
  ...sceneProps
}) => {
  const Component = componentId ? DYNAMIC_SCENES[componentId] : undefined;
  if (!Component) {
    return <>{fallback}</>;
  }
  return (
    <DynamicSceneErrorBoundary fallback={fallback}>
      <Component {...sceneProps} />
    </DynamicSceneErrorBoundary>
  );
};
