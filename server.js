const express = require('express');
const { bundle } = require('@remotion/bundler');
const { renderMedia, selectComposition } = require('@remotion/renderer');
const path = require('path');
const fs = require('fs');

const app = express();
app.use(express.json({ limit: '50mb' }));

const PORT = process.env.PORT || 10000;

app.post('/render', async (req, res) => {
    const { videoTitle } = req.body; // Data passed from n8n
    const outputFileName = `video_${Date.now()}.mp4`;
    const outputPath = path.join('/tmp', outputFileName);

    try {
        console.log('Starting Remotion bundle process...');
        
        // 1. Bundle the Remotion project
        const bundled = await bundle({
            entryPoint: path.join(__dirname, 'src/Root.tsx'),
        });

        // 2. Select the target composition registered in Root.tsx
        const composition = await selectComposition({
            serveUrl: bundled,
            id: 'TechExplainer',
            inputProps: { videoTitle: videoTitle || 'Automated Video' },
        });

        console.log('Rendering video frame-by-frame...');

        // 3. Render the video using Remotion Renderer
        await renderMedia({
            composition,
            serveUrl: bundled,
            codec: 'h264',
            outputLocation: outputPath,
        });

        console.log('Render complete! Sending file back...');

        // 4. Send the file back to n8n
        res.download(outputPath, outputFileName, (err) => {
            if (err) {
                console.error('Error sending file:', err);
            }
            
            // 5. Automatic cleanup: delete the local temporary file instantly
            if (fs.existsSync(outputPath)) {
                fs.unlinkSync(outputPath);
                console.log('Temporary video file cleaned up successfully.');
            }
        });

    } catch (error) {
        console.error('Rendering failed:', error);
        res.status(500).json({ success: false, error: error.message });
    }
});

app.get('/', (req, res) => {
    res.send('Remotion Node.js Render Engine is online!');
});

app.listen(PORT, () => {
    console.log(`Server listening on port ${PORT}`);
});