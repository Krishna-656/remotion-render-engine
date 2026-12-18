# OmniVoice TTS Service (`services/tts-omnivoice`)

Self-hosted FastAPI wrapper around [`k2-fsa/OmniVoice`](https://github.com/k2-fsa/OmniVoice) for zero-shot voice cloning (including Telugu/Tenglish) and Voice Design, designed to run on a free **Google Colab T4 GPU** (or Kaggle / Lightning AI / any CUDA VM) and serve the Remotion orchestrator.

## Quick Start on Google Colab (Free T4 GPU)

1. Open [Google Colab](https://colab.research.google.com/) and switch runtime to **T4 GPU** (`Runtime -> Change runtime type -> T4 GPU`).
2. Upload or open `colab_runner.ipynb` from this folder (or run the cells below):
   - Clones your `feat/omnivoice-tts` branch.
   - Installs `omnivoice` + FastAPI dependencies.
   - Starts `uvicorn server:app --host 0.0.0.0 --port 8000` in the background.
   - Starts a free `cloudflared` tunnel and prints a public `https://....trycloudflare.com` URL.
3. Copy that URL into `my-video-pipeline/.env`:
   ```env
   OMNIVOICE_API_URL=https://your-tunnel-url.trycloudflare.com
   OMNIVOICE_API_TOKEN=your-optional-secret
   ```
4. In `my-video-pipeline/orchestrator`, pass `--voice omnivoice` (or `omnivoice:<voice_id>` / `omnivoice:instruct:<description>`) when generating content.

## Speaker Bank (`voices/`)

For best zero-shot voice cloning results:
* Place a **clean 3–10 second** `.wav` file at `services/tts-omnivoice/voices/<voice_id>.wav`.
* Place its exact transcript at `services/tts-omnivoice/voices/<voice_id>.txt`.
  Providing the `.txt` transcript avoids loading Whisper (`OMNIVOICE_LOAD_ASR=false`), saving VRAM and preventing regional transcription errors.

## Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `OMNIVOICE_MODEL_ID` | `k2-fsa/OmniVoice` | Hugging Face model ID |
| `OMNIVOICE_DEVICE` | `cuda:0` (or `cpu`) | Torch device map |
| `OMNIVOICE_DTYPE` | `float16` | `float16`, `bfloat16`, or `float32` |
| `OMNIVOICE_LOAD_ASR` | `false` | Load Whisper to auto-transcribe `ref_audio` when `ref_text` is omitted |
| `OMNIVOICE_VOICES_DIR` | `voices` | Folder containing `<voice_id>.wav` and `<voice_id>.txt` |
| `OMNIVOICE_API_TOKEN` | *(empty)* | Optional Bearer token required on `POST /synthesize` |
