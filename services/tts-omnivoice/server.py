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
from fastapi.responses import Response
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
        "endpoints": ["/health", "/synthesize", "/docs"],
    }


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
                wav = np.asarray(audio[0], dtype=np.float32).squeeze()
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
