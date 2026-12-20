import difflib
import json
import logging
import re
import subprocess
import tempfile
import warnings
import wave
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def ffmpeg_bin_path(project_dir: Path | None = None) -> str:
    """Resolve ffmpeg binary from Remotion node_modules or system PATH."""
    if project_dir is not None:
        p = Path(project_dir).resolve()
        candidates = [
            p / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffmpeg.exe",
            p.parent / "remotion-project" / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffmpeg.exe",
            Path(__file__).resolve().parent.parent / "remotion-project" / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffmpeg.exe",
        ]
        for c in candidates:
            if c.is_file():
                return str(c)
    return "ffmpeg"


def trim_silence(audio_path: Path, output_path: Path, project_dir: Path | None = None) -> Path:
    """
    Trim leading and trailing silence from audio using ffmpeg.
    Attempts silenceremove filter first; if unavailable, falls back to
    silencedetect + atrim. If both fail, returns audio_path unchanged.
    """
    audio_path = Path(audio_path)
    output_path = Path(output_path)
    ffmpeg = ffmpeg_bin_path(project_dir)

    # 1. Try silenceremove with areverse (full ffmpeg)
    try:
        cmd_silenceremove = [
            ffmpeg,
            "-y",
            "-v", "error",
            "-i", str(audio_path),
            "-af", (
                "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB,"
                "areverse,"
                "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB,"
                "areverse"
            ),
            str(output_path),
        ]
        res = subprocess.run(cmd_silenceremove, capture_output=True, text=True)
        if res.returncode == 0 and output_path.is_file() and output_path.stat().st_size > 0:
            return output_path
    except Exception as exc:
        logger.debug("silenceremove filter attempt failed: %s", exc)

    # 2. Fallback: silencedetect + atrim
    try:
        cmd_detect = [
            ffmpeg,
            "-i", str(audio_path),
            "-af", "silencedetect=noise=-50dB:d=0.08",
            "-f", "null",
            "-",
        ]
        res_detect = subprocess.run(cmd_detect, capture_output=True, text=True)
        start_trim = 0.0
        end_trim: float | None = None

        for line in res_detect.stderr.splitlines():
            m_start = re.search(r"silence_start:\s*([0-9.]+)", line)
            m_end = re.search(r"silence_end:\s*([0-9.]+)", line)
            # Detect leading silence
            if "silence_start: 0" in line or (m_end and float(m_end.group(1)) < 1.0 and start_trim == 0.0):
                if m_end:
                    start_trim = float(m_end.group(1))
            # Detect trailing silence
            if m_start and float(m_start.group(1)) > 5.0:
                end_trim = float(m_start.group(1))

        if start_trim > 0.05 or end_trim is not None:
            # Leave ~120ms leading silence buffer so speech starts punchily within ~150ms
            effective_start = max(0.0, start_trim - 0.12) if start_trim > 0.12 else 0.0
            filter_str = f"atrim=start={effective_start}"
            if end_trim:
                filter_str += f":end={end_trim}"
            filter_str += ",asetpts=PTS-STARTPTS"

            cmd_atrim = [
                ffmpeg,
                "-y",
                "-v", "error",
                "-i", str(audio_path),
                "-af", filter_str,
                str(output_path),
            ]
            res_atrim = subprocess.run(cmd_atrim, capture_output=True, text=True)
            if res_atrim.returncode == 0 and output_path.is_file() and output_path.stat().st_size > 0:
                return output_path
    except Exception as exc:
        logger.debug("silencedetect + atrim fallback failed: %s", exc)

    return audio_path


def normalize_token(token: str) -> str:
    """Normalize word token for fuzzy alignment: lowercase without punctuation."""
    return re.sub(r"[^\w]", "", token).lower()


def align_tokens_to_whisper_words(
    script_tokens: list[dict[str, Any]],
    whisper_words: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Match recognized Whisper words to script tokens using difflib SequenceMatcher.
    Guarantees that every script token receives a startMs and endMs, preserving
    the script's exact original spelling and punctuation.
    """
    clean_script = [t["clean"] for t in script_tokens]
    clean_whisper = [normalize_token(w["word"]) for w in whisper_words]

    matcher = difflib.SequenceMatcher(None, clean_script, clean_whisper)
    matches = matcher.get_matching_blocks()

    aligned: list[dict[str, Any] | None] = [None] * len(script_tokens)

    for match in matches:
        for k in range(match.size):
            s_i = match.a + k
            w_j = match.b + k
            aligned[s_i] = {
                "text": script_tokens[s_i]["raw"],
                "startMs": int(round(whisper_words[w_j]["start"] * 1000)),
                "endMs": int(round(whisper_words[w_j]["end"] * 1000)),
                "sceneIndex": script_tokens[s_i]["sceneIndex"],
            }

    # Interpolate unmatched tokens between matched anchors
    total_tokens = len(aligned)
    for i in range(total_tokens):
        if aligned[i] is None:
            prev_i = i - 1
            while prev_i >= 0 and aligned[prev_i] is None:
                prev_i -= 1
            next_i = i + 1
            while next_i < total_tokens and aligned[next_i] is None:
                next_i += 1

            prev_time = aligned[prev_i]["endMs"] if prev_i >= 0 and aligned[prev_i] is not None else 0
            if next_i < total_tokens and aligned[next_i] is not None:
                next_time = aligned[next_i]["startMs"]
            else:
                next_time = prev_time + 400 * (total_tokens - i)

            gap = max(0, next_time - prev_time)
            steps = max(1, next_i - prev_i)
            step_duration = max(80, gap // steps)

            offset = (i - prev_i) * step_duration
            start_ms = max(0, prev_time + offset - step_duration)
            end_ms = start_ms + step_duration

            aligned[i] = {
                "text": script_tokens[i]["raw"],
                "startMs": start_ms,
                "endMs": end_ms,
                "sceneIndex": script_tokens[i]["sceneIndex"],
            }

    # Enforce strict monotonicity
    final_aligned: list[dict[str, Any]] = []
    current_ms = 0
    for item in aligned:
        assert item is not None
        s_ms = max(current_ms, item["startMs"])
        e_ms = max(s_ms + 50, item["endMs"])
        current_ms = s_ms
        final_aligned.append({
            "text": item["text"],
            "startMs": s_ms,
            "endMs": e_ms,
            "sceneIndex": item["sceneIndex"],
        })

    return final_aligned


def _decode_audio_to_float32(audio_path: Path, project_dir: Path | None = None) -> Any | None:
    """Decode audio to a 16 kHz mono float32 numpy array via ffmpeg, bypassing PyAV."""
    try:
        import numpy as np
    except ImportError:
        return None

    ffmpeg = ffmpeg_bin_path(project_dir)
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            wav_path = Path(tmpdir) / "whisper_16k.wav"
            res = subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-v", "error",
                    "-i", str(audio_path),
                    "-ar", "16000",
                    "-ac", "1",
                    "-acodec", "pcm_s16le",
                    str(wav_path),
                ],
                capture_output=True,
            )
            if res.returncode != 0 or not wav_path.is_file() or wav_path.stat().st_size <= 44:
                return None
            with wave.open(str(wav_path), "rb") as wf:
                raw = wf.readframes(wf.getnframes())
            return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    except Exception as exc:
        logger.debug("ffmpeg audio decode failed (%s); falling back to path-based transcribe", exc)
        return None


def align_script_to_audio(
    audio_path: Path,
    scenes: list[dict[str, Any]],
    language: str = "english",
    project_dir: Path | None = None,
    fps: int = 30,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """
    Transcribe audio with faster-whisper and compute audio-driven scene timings.

    Rules:
    - Model: base.en for English, base for Telugu or other languages.
    - Scene start = first word of that scene.
    - Last scene ends ~0.3s after its final word.
    - Hard 3.0s hook clamp is removed.
    - Returns (captions, updated_scenes, audioDurationInFrames).
    """
    audio_path = Path(audio_path)
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    # Build script tokens per scene
    script_tokens: list[dict[str, Any]] = []
    for s_idx, scene in enumerate(scenes):
        narration = (scene.get("captionNarration") or scene.get("narration", "")).strip()
        words = narration.split()
        for w in words:
            script_tokens.append({
                "raw": w,
                "clean": normalize_token(w),
                "sceneIndex": s_idx,
            })

    if not script_tokens:
        raise ValueError("No script tokens available to align")

    # Import faster-whisper
    from faster_whisper import WhisperModel

    model_name = "base.en" if language.lower() == "english" else "base"
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    decoded_audio = _decode_audio_to_float32(audio_path, project_dir)
    transcribe_input = decoded_audio if decoded_audio is not None else str(audio_path)
    segments, info = model.transcribe(transcribe_input, word_timestamps=True)

    whisper_words: list[dict[str, Any]] = []
    for segment in segments:
        if segment.words:
            for w in segment.words:
                whisper_words.append({
                    "word": w.word.strip(),
                    "start": float(w.start),
                    "end": float(w.end),
                })

    if not whisper_words:
        raise RuntimeError("faster-whisper recognized no words from audio")

    all_captions = align_tokens_to_whisper_words(script_tokens, whisper_words)

    # Determine scene boundaries from first and last words
    scene_words: dict[int, list[dict[str, Any]]] = {i: [] for i in range(len(scenes))}
    for c in all_captions:
        scene_words[c["sceneIndex"]].append(c)

    # Scene start = first word of that scene
    scene_starts_ms: list[int] = []
    for i in range(len(scenes)):
        if scene_words[i]:
            scene_starts_ms.append(scene_words[i][0]["startMs"])
        else:
            prev_start = scene_starts_ms[-1] if scene_starts_ms else 0
            scene_starts_ms.append(prev_start + 1000)

    # First scene always starts at frame 0 (time 0)
    scene_starts_ms[0] = 0

    # Last scene ends ~0.3s after its final word
    last_idx = len(scenes) - 1
    if scene_words[last_idx]:
        last_word_end_ms = scene_words[last_idx][-1]["endMs"]
    else:
        last_word_end_ms = scene_starts_ms[last_idx] + 2000
    last_scene_end_ms = last_word_end_ms + 300  # ~0.3s after final word

    # Compute scene durations in frames
    updated_scenes: list[dict[str, Any]] = []
    cursor_frames = 0

    for i in range(len(scenes)):
        scene_copy = dict(scenes[i])
        scene_copy["captions"] = scene_words[i]

        start_sec = scene_starts_ms[i] / 1000.0
        if i < last_idx:
            next_start_sec = scene_starts_ms[i + 1] / 1000.0
            duration_sec = max(0.5, next_start_sec - start_sec)
        else:
            end_sec = last_scene_end_ms / 1000.0
            duration_sec = max(0.5, end_sec - start_sec)

        duration_frames = max(1, round(duration_sec * fps))
        scene_copy["fromFrame"] = cursor_frames
        scene_copy["durationInFrames"] = duration_frames
        cursor_frames += duration_frames
        updated_scenes.append(scene_copy)

    audio_duration_in_frames = cursor_frames
    return all_captions, updated_scenes, audio_duration_in_frames


def compute_fallback_timings(
    scenes: list[dict[str, Any]],
    total_duration_sec: float,
    fps: int = 30,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """
    Fallback timing logic using proportional word-count estimates when alignment fails.
    """
    word_counts = [max(1, len(scene.get("narration", "").split())) for scene in scenes]
    total_words = sum(word_counts)
    durations = [total_duration_sec * count / max(1, total_words) for count in word_counts]

    updated_scenes: list[dict[str, Any]] = []
    cursor_frames = 0
    captions: list[dict[str, Any]] = []

    current_ms = 0
    for idx, (scene, duration) in enumerate(zip(scenes, durations)):
        duration_frames = max(1, round(duration * fps))
        scene_copy = dict(scene)
        scene_copy["fromFrame"] = cursor_frames
        scene_copy["durationInFrames"] = duration_frames

        # Create basic estimated captions for scene
        scene_captions: list[dict[str, Any]] = []
        words = (scene.get("captionNarration") or scene.get("narration", "")).split()
        if words:
            ms_per_word = int((duration * 1000) / len(words))
            for w in words:
                word_cap = {
                    "text": w,
                    "startMs": current_ms,
                    "endMs": current_ms + ms_per_word,
                    "sceneIndex": idx,
                }
                scene_captions.append(word_cap)
                captions.append(word_cap)
                current_ms += ms_per_word
        else:
            current_ms += int(duration * 1000)

        scene_copy["captions"] = scene_captions
        cursor_frames += duration_frames
        updated_scenes.append(scene_copy)

    return captions, updated_scenes, cursor_frames
