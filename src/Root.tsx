import { Composition } from "remotion";
import { MyComposition } from "./Composition"; // Make sure this matches your component name in Composition.tsx

export const Root = () => {
  return (
    <Composition
      id="MyShort"
      component={MyComposition}
      durationInFrames={900} // Adjust based on your video length (e.g., 30fps * 30 seconds = 900 frames)
      fps={30}
      width={1080}
      height={1920}
    />
  );
};