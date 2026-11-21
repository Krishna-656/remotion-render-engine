import array
import argparse
import json
import math
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

from .generate_content import ffmpeg_path, ffprobe_path


def validate_render(video_path: Path, project_dir: Path) -> dict[str, Any]:
    if not video_path.is_file() or video_path.stat().st_size == 0:
        raise FileNotFoundError(f"Rendered video is missing or empty: {video_path}")

    result = subprocess.run(
        [
            ffprobe_path(project_dir),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-show_entries",
            "stream=codec_type,codec_name,duration,sample_rate,channels",
            "-of",
            "json",
            str(video_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    metadata = json.loads(result.stdout)
    streams = metadata.get("streams", [])
    video_streams = [stream for stream in streams if stream.get("codec_type") == "video"]
    audio_streams = [stream for stream in streams if stream.get("codec_type") == "audio"]
    if not video_streams:
        raise ValueError(f"No video stream found in {video_path}")
    if not audio_streams:
        raise ValueError(f"No audio stream found in {video_path}")

    video_duration = float(metadata["format"]["duration"])
    audio_duration = max(float(stream.get("duration", 0)) for stream in audio_streams)
    if audio_duration <= 0:
        raise ValueError("Rendered audio stream has no duration")
    if audio_duration < video_duration - 1.5:
        raise ValueError(
            f"Audio ends {video_duration - audio_duration:.2f}s before the video. "
            "Check scene timing and supplied voiceover length."
        )

    with tempfile.TemporaryDirectory() as temp_dir:
        decoded_audio = Path(temp_dir) / "audio-check.wav"
        subprocess.run(
            [
                ffmpeg_path(project_dir),
                "-y",
                "-v",
                "error",
                "-i",
                str(video_path),
                "-map",
                "0:a:0",
                "-c:a",
                "pcm_s16le",
                str(decoded_audio),
            ],
            check=True,
            capture_output=True,
        )
        with wave.open(str(decoded_audio), "rb") as audio_file:
            sample_count = audio_file.getnframes() * audio_file.getnchannels()
            samples = array.array("h")
            samples.frombytes(audio_file.readframes(audio_file.getnframes()))
            peak = max((abs(sample) for sample in samples), default=0)
            rms = math.sqrt(sum(sample * sample for sample in samples) / max(1, sample_count))
    if peak < 100 or rms < 20:
        raise ValueError("Rendered audio stream is silent or nearly silent")

    thumbnail_path = video_path.parent / "thumbnail.jpg"
    try:
        subprocess.run(
            [
                ffmpeg_path(project_dir),
                "-y",
                "-ss",
                "0.6",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(thumbnail_path),
            ],
            check=True,
            capture_output=True,
        )
    except Exception:
        pass

    return {
        "video": video_streams[0].get("codec_name"),
        "audio": audio_streams[0].get("codec_name"),
        "audioSampleRate": audio_streams[0].get("sample_rate"),
        "audioChannels": audio_streams[0].get("channels"),
        "audioPeak": peak,
        "audioRms": round(rms, 2),
        "videoDurationSeconds": round(video_duration, 2),
        "audioDurationSeconds": round(audio_duration, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate rendered MP4 audio/video streams")
    parser.add_argument("video", type=Path)
    parser.add_argument("--project-dir", type=Path, default=Path("remotion-project"))
    args = parser.parse_args()
    report = validate_render(args.video.resolve(), args.project_dir.resolve())
    print(json.dumps({"status": "ok", **report}))


if __name__ == "__main__":
    main()
