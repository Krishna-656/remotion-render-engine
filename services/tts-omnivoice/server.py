"""FastAPI wrapper for k2-fsa/OmniVoice TTS & zero-shot voice cloning."""

from __future__ import annotations

import base64
import io
import os
import re
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
import torch
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

SAMPLE_RATE = 24000
VOICES_DIR = Path(os.getenv("OMNIVOICE_VOICES_DIR", "voices"))
API_TOKEN = os.getenv("OMNIVOICE_API_TOKEN", "").strip()

_model: Any = None


def _get_dtype(name: str) -> torch.dtype:
    mapping = {
        "float16": torch.float16,
        "fp16": torch.float16,
        "bfloat16": torch.bfloat16,
        "bf16": torch.bfloat16,
        "float32": torch.float32,
        "fp32": torch.float32,
    }
    return mapping.get(name.lower(), torch.float16)


def _split_sentences(text: str, max_chars: int = 240) -> list[str]:
    """Split long scripts on sentence boundaries to avoid tail clipping."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?।\n])\s+", cleaned)
    chunks: list[str] = []
    current = ""
    for part in parts:
        if not part:
            continue
        if len(current) + len(part) + 1 <= max_chars:
            current = f"{current} {part}".strip() if current else part
        else:
            if current:
                chunks.append(current)
            current = part
    if current:
        chunks.append(current)
    return chunks


def _resolve_voice_reference(
    voice_id: str | None,
    ref_audio_b64: str | None,
    ref_text: str | None,
) -> tuple[str | None, str | None, Path | None]:
    """Resolve reference audio path and optional transcript; returns (ref_path, ref_text, temp_path)."""
    if ref_audio_b64:
        raw = base64.b64decode(ref_audio_b64)
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp.write(raw)
        tmp.close()
        return tmp.name, ref_text, Path(tmp.name)

    if voice_id:
        safe_id = Path(voice_id).name
        wav_path = VOICES_DIR / f"{safe_id}.wav"
        txt_path = VOICES_DIR / f"{safe_id}.txt"
        if not wav_path.exists():
            raise HTTPException(
                status_code=404,
                detail=f"Voice '{safe_id}' not found in {VOICES_DIR}",
            )
        resolved_text = ref_text
        if resolved_text is None and txt_path.exists():
            resolved_text = txt_path.read_text(encoding="utf-8").strip() or None
        return str(wav_path), resolved_text, None

    return None, ref_text, None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _model
    from omnivoice import OmniVoice

    model_id = os.getenv("OMNIVOICE_MODEL_ID", "k2-fsa/OmniVoice")
    device_map = os.getenv("OMNIVOICE_DEVICE", "cuda:0" if torch.cuda.is_available() else "cpu")
    dtype = _get_dtype(os.getenv("OMNIVOICE_DTYPE", "float16" if "cuda" in device_map else "float32"))
    load_asr = os.getenv("OMNIVOICE_LOAD_ASR", "false").lower() in ("1", "true", "yes")

    _model = OmniVoice.from_pretrained(
        model_id,
        device_map=device_map,
        dtype=dtype,
        load_asr=load_asr,
    )
    yield
    _model = None


app = FastAPI(title="OmniVoice TTS Service", version="0.1.0", lifespan=lifespan)


def _verify_auth(authorization: str | None = Header(default=None)) -> None:
    if not API_TOKEN:
        return
    expected = f"Bearer {API_TOKEN}"
    if authorization != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing Bearer token")


class SynthesizeRequest(BaseModel):
    text: str = Field(..., min_length=1, description="Target script to synthesize")
    language: str | None = Field(default=None, description="Optional language hint, e.g. Telugu")
    voice_id: str | None = Field(default=None, description="Speaker ID in voices/<id>.wav")
    ref_audio_b64: str | None = Field(default=None, description="Base64-encoded 3-10s WAV clip")
    ref_text: str | None = Field(default=None, description="Transcript of the reference audio")
    instruct: str | None = Field(default=None, description="Voice Design prompt if no ref_audio")
    num_step: int = Field(default=24, ge=4, le=64)
    tail_silence_ms: int = Field(default=150, ge=0, le=1000)


@app.get("/")
def root() -> dict[str, Any]:
    return {
        "service": "OmniVoice TTS",
        "status": "ok" if _model is not None else "loading",
        "endpoints": ["/ui", "/health", "/synthesize", "/docs"],
    }


@app.get("/ui", response_class=HTMLResponse)
def test_ui() -> str:
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>OmniVoice TTS Test UI</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 720px; margin: 2rem auto; padding: 0 1rem; background: #0f172a; color: #e2e8f0; }
    h1 { font-size: 1.4rem; margin-bottom: 1rem; }
    label { display: block; margin-top: 0.9rem; font-size: 0.9rem; color: #94a3b8; }
    textarea, input, select { width: 100%; box-sizing: border-box; margin-top: 0.35rem; padding: 0.6rem; border-radius: 8px; border: 1px solid #334155; background: #1e293b; color: #f8fafc; font-size: 0.95rem; }
    button { margin-top: 1.2rem; padding: 0.75rem 1.4rem; border: 0; border-radius: 8px; background: #3b82f6; color: white; font-weight: 600; cursor: pointer; font-size: 1rem; }
    button:disabled { opacity: 0.5; cursor: wait; }
    audio { width: 100%; margin-top: 1.2rem; }
    #status { margin-top: 0.8rem; font-size: 0.9rem; color: #38bdf8; }
  </style>
</head>
<body>
  <h1>OmniVoice Live Test UI</h1>
  <label>Script (Telugu / Tenglish / English)
    <textarea id="text" rows="4" placeholder="నమస్కారం, ఇది ఆమ్ని వాయిస్ టెస్ట్.">నమస్కారం, ఇది ఆమ్ని వాయిస్ టెస్ట్.</textarea>
  </label>
  <label>Language Hint (optional, e.g. Telugu, English)
    <input id="language" value="Telugu" />
  </label>
  <label>Sample Reference Audio (3-10s WAV/MP3 for Voice Cloning)
    <input id="refFile" type="file" accept="audio/*" />
  </label>
  <label>Reference Transcript (optional, recommended for Telugu)
    <input id="refText" placeholder="Exact words spoken in the sample audio" />
  </label>
  <label>OR Voice Design Instruct (used if no sample audio uploaded)
    <input id="instruct" placeholder="e.g. warm male voice, clear pace" />
  </label>
  <label>Diffusion Steps (num_step: 16 = fast, 32 = best quality)
    <input id="steps" type="number" min="4" max="64" value="32" />
  </label>
  <button id="btn" onclick="generate()">Generate Speech</button>
  <div id="status"></div>
  <audio id="player" controls></audio>
  <script>
    async function fileToBase64(file) {
      const buf = await file.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = '';
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      return btoa(bin);
    }
    async function generate() {
      const btn = document.getElementById('btn');
      const status = document.getElementById('status');
      const player = document.getElementById('player');
      btn.disabled = true;
      status.textContent = 'Generating audio on GPU...';
      try {
        const payload = {
          text: document.getElementById('text').value,
          language: document.getElementById('language').value.trim() || null,
          ref_text: document.getElementById('refText').value.trim() || null,
          instruct: document.getElementById('instruct').value.trim() || null,
          num_step: parseInt(document.getElementById('steps').value || '32', 10)
        };
        const file = document.getElementById('refFile').files[0];
        if (file) payload.ref_audio_b64 = await fileToBase64(file);
        const t0 = performance.now();
        const res = await fetch('/synthesize', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
        if (!res.ok) throw new Error(await res.text());
        const blob = await res.blob();
        const dur = res.headers.get('X-Audio-Duration') || '?';
        player.src = URL.createObjectURL(blob);
        player.play();
        status.textContent = `Done in ${((performance.now() - t0)/1000).toFixed(2)}s (audio duration: ${dur}s)`;
      } catch (err) {
        status.textContent = 'Error: ' + err.message;
      } finally {
        btn.disabled = false;
      }
    }
  </script>
</body>
</html>"""


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok" if _model is not None else "loading",
        "cuda_available": torch.cuda.is_available(),
        "voices_dir": str(VOICES_DIR),
    }


@app.post("/synthesize", dependencies=[Depends(_verify_auth)])
def synthesize(req: SynthesizeRequest) -> Response:
    if _model is None:
        raise HTTPException(status_code=503, detail="Model is still loading")

    chunks = _split_sentences(req.text)
    if not chunks:
        raise HTTPException(status_code=400, detail="Text is empty after normalization")

    ref_path, ref_text, temp_path = _resolve_voice_reference(
        req.voice_id, req.ref_audio_b64, req.ref_text
    )

    try:
        segments: list[np.ndarray] = []
        pause_samples = int(SAMPLE_RATE * 0.12)
        pause = np.zeros(pause_samples, dtype=np.float32)

        with torch.inference_mode():
            for idx, chunk in enumerate(chunks):
                kwargs: dict[str, Any] = {
                    "text": chunk,
                    "num_step": req.num_step,
                }
                if req.language:
                    kwargs["language"] = req.language
                if ref_path:
                    kwargs["ref_audio"] = ref_path
                    if ref_text:
                        kwargs["ref_text"] = ref_text
                elif req.instruct:
                    kwargs["instruct"] = req.instruct

                audio = _model.generate(**kwargs)
                raw_wav = audio[0]
                if hasattr(raw_wav, "detach"):
                    raw_wav = raw_wav.detach().cpu().numpy()
                wav = np.asarray(raw_wav, dtype=np.float32).squeeze()
                segments.append(wav)
                if idx + 1 < len(chunks):
                    segments.append(pause)

        if req.tail_silence_ms > 0:
            tail = np.zeros(int(SAMPLE_RATE * (req.tail_silence_ms / 1000.0)), dtype=np.float32)
            segments.append(tail)

        combined = np.concatenate(segments) if len(segments) > 1 else segments[0]
        buf = io.BytesIO()
        sf.write(buf, combined, SAMPLE_RATE, format="WAV")
        duration_sec = len(combined) / SAMPLE_RATE

        return Response(
            content=buf.getvalue(),
            media_type="audio/wav",
            headers={"X-Audio-Duration": f"{duration_sec:.3f}"},
        )
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
