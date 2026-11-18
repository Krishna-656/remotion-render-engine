import { Composition, registerRoot } from "remotion";
import { MyComposition } from "./Composition";

export const Root = () => {
  return (
    <Composition
      id="MyShort"
      component={MyComposition}
      durationInFrames={900}
      fps={30}
      width={1080}
      height={1920}
    />
  );
};

// Register the root component for Remotion
registerRoot(Root);