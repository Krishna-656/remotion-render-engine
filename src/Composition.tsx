import { useCurrentFrame, useVideoConfig, interpolate, spring } from 'remotion';

export const TechScene = ({ videoTitle }: { videoTitle: string }) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();

    const scale = spring({
        frame,
        fps,
        config: { damping: 12 },
    });

    const opacity = interpolate(frame, [0, 30], [0, 1], {
        extrapolateRight: 'clamp',
    });

    return (
        <div style={{
            flex: 1,
            backgroundColor: '#0f172a',
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
            flexDirection: 'column',
            fontFamily: 'Helvetica, Arial, sans-serif',
        }}>
            <h1 style={{
                color: '#38bdf8',
                fontSize: '64px',
                textAlign: 'center',
                opacity,
                transform: `scale(${scale})`,
                padding: '0 40px',
            }}>
                {videoTitle}
            </h1>
        </div>
    );
};