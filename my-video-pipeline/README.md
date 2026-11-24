# My Video Pipeline

An orchestrated Remotion video rendering pipeline. Python triggers a GitHub Actions workflow, and Remotion renders the video in the workflow runner.

## Structure

- `remotion-project/`: Remotion composition and TypeScript configuration
- `orchestrator/`: Python GitHub Actions dispatcher
- `../.github/workflows/render-video.yml`: Repository-level video render workflow

## Run locally

```powershell
cd my-video-pipeline/remotion-project
npm install
npm run dev
npm run render
```

## Trigger from GitHub Actions

Open **Actions** > **Render video** > **Run workflow**.

The finished MP4 is available as a workflow artifact named `rendered-video`.

## Scheduled video queue

Create one issue per topic with **New issue** > **Queue a video topic**; use the
topic as the issue title. Select Short (9:16) or Long (16:9). The oldest pending
topic is processed at each scheduled slot; an empty queue does not generate a
video. Scheduled runs upload to YouTube as **public** and publish an Instagram
Reel. For safety, only queue issues opened by a repository owner, member, or
collaborator are processed.

The initial schedule is every 8 hours starting at 6:00 AM IST: 6:00 AM, 2:00 PM,
and 10:00 PM. To change it from GitHub's UI, open **Actions** >
**Configure video schedule** > **Run workflow**, choose a start time in IST and
an interval, then run it. The workflow validates the selection and commits the
updated cron to `render-video.yml`. Supported intervals are 1, 2, 3, 4, 6, 8,
12, or 24 hours. GitHub stores cron in UTC, so the configuration workflow
converts the selected IST schedule. Before using the form, add a fine-grained
personal access token as the repository Actions secret `WORKFLOW_UPDATE_TOKEN`.
Limit it to this repository and grant **Contents: read/write** and
**Workflows: read/write**; the built-in `GITHUB_TOKEN` cannot update workflow
files.

Each topic issue becomes its status page. After a run, it shows render, YouTube,
and Instagram results, the latest failure reason, and a link to the Actions run.
For an upload-only retry, check **Retry YouTube** and/or **Retry Instagram** in
that issue. The edit starts a retry immediately and only the selected uploader
runs; the workflow reuses the rendered MP4 when its artifact is still available.
If rendering failed or the artifact expired, it renders again before retrying.
Previous attempts remain in the issue's comments. Keep the issue open while it
is pending or if you may want to retry it.

Scheduled runs are serialized and process at most one new topic each time.
GitHub may delay scheduled starts during busy periods. The manual **Render
video** workflow remains available for one-off runs.

## Trigger with Python

```powershell
cd my-video-pipeline
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r orchestrator/requirements.txt
Copy-Item .env.example .env
python -m orchestrator.main --topic "Monolithic vs microservices architecture"
```

Set `GITHUB_TOKEN`, `GITHUB_REPOSITORY`, and optionally `WORKFLOW_FILE` and `GITHUB_REF` in `.env`.
The token needs permission to dispatch GitHub Actions workflows (`Actions: Read and write`).
The dispatcher sends the same topic, format, voice, and optional-audio inputs exposed by the workflow.
The workflow file itself lives at the repository root in `.github/workflows/`, as required by GitHub Actions.
To upload from this dispatcher, add `--upload-to-youtube`; set
`--youtube-privacy-status` to `private`, `unlisted`, or `public` (default:
private). The same YouTube secrets used by the workflow are required.
Add `--upload-to-instagram` to publish a Reel; `--instagram-caption` optionally
overrides the generated caption.
Use `--video-mode long --aspect-ratio 16:9` to dispatch a long-form render.

To queue a series of independent render workflows, supply a JSON array with
one topic object per run. Each item requires `topic` and may override `format`
(`9:16` or `16:9`), `video_mode` (`short` or `long`), and `voice`:

```json
[
  {"topic": "How solar panels work", "format": "9:16"},
  {
    "topic": "Ocean currents",
    "format": "16:9",
    "video_mode": "long",
    "voice": "en-US-AvaNeural"
  }
]
```

```powershell
python -m orchestrator.main --batch-file topics.json --dispatch-interval 30
```

Batch items dispatch sequentially; the default delay is 30 seconds. Set
`DISPATCH_INTERVAL` in `.env` to change the default, or pass
`--dispatch-interval` to override it. Existing single-topic command-line flags
continue to work and supply defaults for batch item fields that are omitted.

The workflow caches the Remotion browser and installed project dependencies
using the Remotion version and lockfile, and uses the runner's available vCPUs
for rendering.

## Generate script and voiceover

The GitHub Actions workflow generates a Gemini script and one narration track
for the complete video.
For local use, copy `.env.example` to `.env` and set `GEMINI_API_KEY` there;
for GitHub Actions, set it as a repository Actions secret. Keep real keys out of
`.env.example` and source control. The default Indian English
male Edge voice is `en-IN-PrabhatNeural`; `en-IN-MohanNeural` is not in the
available Edge voice list. Set `EDGE_TTS_VOICE` locally or pass `--voice` to use
another available Edge voice. Speech defaults to a livelier `+12%` rate and
`+2Hz` pitch; override with `EDGE_TTS_RATE`, `EDGE_TTS_PITCH`, and
`EDGE_TTS_VOLUME` or the matching CLI options.
Gemini script generation allows a 120-second response timeout and retries
transient network errors and HTTP 429/5xx responses up to five attempts, with
exponential backoff capped at 30 seconds.
If Edge TTS is blocked on a non-Windows runner, narration falls back to Gemini
TTS using the same `GEMINI_API_KEY`. Models are tried in the comma-separated
`GEMINI_TTS_MODELS` order (default:
`gemini-3.1-flash-tts-preview,gemini-3.8-flash-lite-tts`). A Gemini voice is
randomly selected from `GEMINI_TTS_VOICES` for each video (defaults to
`Sadaltager,Algieba,Zubenelgenubi`). Set `GEMINI_TTS_VOICE` or pass
`--gemini-tts-voice` to pin a specific voice; use `--gemini-tts-voices` to
override the random-selection list. The model adapters handle each model's API
request and audio format. This makes model switching a configuration change;
the first available model is tried first, with later models used only if it
fails. Gemini TTS availability and quota depend on the API key's project and
model access. On Windows, the existing installed speech voice remains the local
Edge TTS fallback.

The default video format is vertical 9:16 (1080×1920), suitable for Shorts,
Reels, and TikTok. Render landscape with `npm run render:landscape`, or set the
GitHub Actions aspect ratio to `16:9`. Both compositions remain available in
Remotion Studio.

### Long-form landscape videos

Select **Long-form video** and `16:9` in the GitHub Actions workflow, or run the
generator locally with:

```powershell
cd my-video-pipeline
python -m orchestrator.generate_content "How AI agents plan and use tools" `
  --project-dir remotion-project `
  --aspect-ratio 16:9 `
  --video-mode long
cd remotion-project
npm run render:landscape
```

Long mode is selected separately from aspect ratio but requires `16:9`. It asks
Gemini for a 6-chapter, 24-beat script targeting 1,150–1,300 spoken words.
The generator checks the completed narration is 6–8 minutes before writing the
render props, so a short or overlong result fails with an actionable message
instead of producing a mislabeled long video. Each chapter shares one image
query/background across its four visual beats; scene-specific diagrams, code,
charts, and overlays continue to change in the foreground. Chapter labels stay
visible during the section. Full spoken narration stays in the voiceover; each
long-form scene uses only a 3–7 word on-screen phrase instead of a paragraph.
Short mode remains the default and keeps its existing five-scene behavior.

Each generated script chooses one topic-appropriate visual direction (cyber,
ember, forest, or violet) for the entire video. Within that shared theme,
Gemini assigns each scene its own entrance motion and visual effect (rise,
slide, zoom, float, glow, orbit, ripple, particles, or bokeh). The exact palette
is derived from the topic and generated script, so it changes between video
outputs while remaining consistent across that video's scenes. The orchestrator
normalizes repeated or missing choices so scenes still get varied motion and
effects.

Gemini also returns a normalized, structured visual plan and a distinct
topic-relevant background image query for every scene:

- `hook`: a fast kinetic opening with a topic-matched image
- `comparison`: animated side-by-side or stacked cards and progressive points
- `code`: a syntax-styled code panel with highlighted lines
- `stat`: an animated metric and supporting context
- `diagram`: a node-and-arrow architecture or process diagram
- `visual`: a topic image with a dark scrim and readable scene copy

Malformed or omitted visual data is normalized to safe scene-specific defaults.
The generator searches Pexels for each scene when `PEXELS_API_KEY` is configured
(add it as a repository Actions secret for cloud runs), then falls back to
Pollinations.ai without a key. Downloaded images sit behind the scene's
animated diagram, code, comparison, or stat component, with a dark scrim to
preserve readability. Images are saved into `remotion-project/public/generated/scenes/`
and referenced from the generated props; if both services fail, the themed
procedural background remains in use. The image orientation follows the selected
aspect ratio.
Scene photos use a deterministic, eased push-and-pan. Diagrams animate data
packets along their connections; comparison and stat scenes use lighter
overlays, while code keeps a readable code panel.

The topic also supplies a deterministic numeric seed for Remotion's particle
and bokeh placement, preventing frame-to-frame or concurrent-render flicker.
The first scene uses a dedicated three-second hook treatment, and a thin
theme-colored progress bar tracks render progress.

Optional local audio inputs:

```powershell
cd my-video-pipeline
python -m orchestrator.generate_content "Monolithic vs microservices architecture" `
  --project-dir remotion-project `
  --voiceover "C:\path\to\voiceover.wav" `
  --bgm "C:\path\to\music.mp3" `
  --sfx "C:\path\to\transition.wav"
cd remotion-project
npm run render
```

`--voiceover`, `--bgm`, and `--sfx` are optional. Without a supplied voiceover,
the generator synthesizes the complete narration in one TTS call (Gemini Neural TTS,
Edge TTS, or ElevenLabs). Silence is cleanly trimmed (`ffmpeg silenceremove`), and
`faster-whisper` generates exact word timestamps on CPU int8 (`base.en` for English,
multilingual model for Telugu/Telugish). A fuzzy sequence matcher (`difflib`) aligns
the speech timestamps directly to the script words, preserving exact script spelling
and punctuation. Scene boundaries and total durations are computed directly from
the spoken word timestamps—eliminating artificial timing drift. If alignment fails,
the pipeline automatically falls back to proportional estimation with a warning.

**Captions**:
Subtitles are rendered via `KineticSubtitles` using real word timestamps with active
karaoke-style highlighting and natural chunking at pauses (>250ms) or punctuation.
Captions are **always enabled by default** (`captions: true`), calibrated for mobile
safe zones (1080x1920: bottom offset ~560px, strictly avoiding the bottom 380px and
right 150px UI chrome).

**Audio Assets & Mastering**:
- **BGM**: Drop licensed music files into `remotion-project/public/audio/bgm/`. If absent,
  a rich, layered 48 kHz ambient tech fallback (sub-bass, detuned pads, gentle pulse)
  is synthesized procedurally. Background music uses smooth cosine S-curve ducking
  during narration and swells smoothly between scenes.
- **SFX**: Drop licensed transition effects into `remotion-project/public/sfx/`. If absent,
  upgraded 48 kHz layered, filtered `whoosh`, `pop`, and `riser` effects are synthesized.
  Sound effects trigger on scene transitions as well as on key emphasis words.
- **Mastering & QA Gate**: After rendering, two-pass EBU R128 audio mastering
  (`orchestrator/audio_master.py`) normalizes the mix to broadcast standard
  (-14 LUFS, True Peak <= -1.5 dBFS, 48 kHz AAC stereo). Before publishing,
  `orchestrator/qa_check.py` enforces a mandatory QA gate verifying loudness
  within [-15.0, -13.0] LUFS, duration matching, absence of black/frozen frames,
  and safe-zone compliance.
For GitHub Actions, supplied audio files must be committed to the repository;
provide their repository-relative paths in the workflow inputs.

## Optional YouTube upload

The workflow saves the validated MP4 artifact whether or not YouTube upload is
enabled. To upload, open **Actions** > **Render video** > **Run workflow**, set
**Upload to YouTube** to true, and choose a visibility. Upload is off by default
and visibility defaults to **private** so you can review the video before
publishing it.

The uploader uses YouTube Data API v3 OAuth credentials. Gemini generates the
title, description, hashtags, and search tags from the video topic and script;
optional workflow title/description/tag inputs override those generated values.
The description includes the generated hashtags.

The client ID and client secret identify your OAuth application but do not by
themselves authorize access to your YouTube channel. The workflow also needs
user authorization. If your old `token.json` is available and contains a
`refresh_token`, add its complete JSON contents as the repository Actions secret
`YOUTUBE_TOKEN_JSON`; the uploader reads that JSON directly without saving it
to disk. Alternatively, obtain a refresh token authorized for
`https://www.googleapis.com/auth/youtube.upload` and add it as
`YOUTUBE_REFRESH_TOKEN`. Add the client secrets as well; never commit any of
these values:

- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- Either `YOUTUBE_TOKEN_JSON` or `YOUTUBE_REFRESH_TOKEN`

Check that your old token JSON has a `refresh_token` before using it. If it
contains only a short-lived access token, it will not be sufficient for
unattended future workflow runs; obtain a refresh token instead. Uploading
consumes the YouTube API quota for the Google Cloud project. For local uploads,
set the same variables in `.env`, install `orchestrator/requirements.txt`, and
run:

```powershell
cd my-video-pipeline
python -m orchestrator.youtube_uploader remotion-project/out/video.mp4 `
  --metadata-file remotion-project/generated/props.json `
  --privacy-status private
```

## Optional Instagram Reels upload

The workflow can also publish the rendered MP4 as an Instagram Reel. Open
**Actions** > **Render video** > **Run workflow**, enable **Publish the rendered
MP4 as an Instagram Reel**, and optionally enter a caption override. Upload is
off by default. Without an override, the uploader builds a caption from the
generated title, description, and hashtags, keeping it within Instagram's
caption length limit.

Instagram publishing requires an Instagram **Creator or Business** account
connected to a Facebook Page, plus a Meta app configured for Facebook Login for
Business and the `instagram_basic`, `instagram_content_publish`, and
`pages_read_engagement` permissions. Add these repository Actions secrets:

- `INSTAGRAM_ACCESS_TOKEN`: a Meta access token authorized to publish to the account
- `INSTAGRAM_USER_ID`: the numeric ID of the Instagram professional account

Optionally set the repository Actions variable `INSTAGRAM_GRAPH_API_VERSION`;
the default is `v27.0`. For local uploads, put the same values in `.env` and run:

```powershell
cd my-video-pipeline
python -m orchestrator.instagram_uploader remotion-project/out/video.mp4 `
  --metadata-file remotion-project/generated/props.json
```

The uploader uses Meta's resumable Reels upload API to send the local MP4
directly from the workflow runner, so no public video-hosting service is needed.
Meta processes the Reel before publishing; the workflow waits for processing
and reports API errors rather than treating an incomplete upload as success.
The published Reel follows the Instagram account's visibility settings. Meta
access tokens can expire or be revoked, so update the repository secret when
needed. See the [Meta Content Publishing documentation](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/content-publishing/)
for account and app requirements.
