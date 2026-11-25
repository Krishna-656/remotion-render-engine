import argparse
import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .generate_content import ffmpeg_path

logger = logging.getLogger(__name__)


def measure_loudness(video_path: Path, project_dir: Path | None = None) -> dict[str, Any]:
    """Run ffmpeg loudnorm pass 1 measurement on video audio."""
    video_path = Path(video_path).resolve()
    p_dir = Path(project_dir).resolve() if project_dir else video_path.parent
    ffmpeg = ffmpeg_path(p_dir)

    cmd = [
        ffmpeg,
        "-i", str(video_path),
        "-vn",
        "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
        "-f", "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    stderr = res.stderr
    start = stderr.rfind("{")
    end = stderr.rfind("}") + 1
    if start == -1 or end <= start:
        raise ValueError(f"Failed to parse loudnorm JSON from ffmpeg output on {video_path}")
    return json.loads(stderr[start:end])


def master_video_audio(
    video_path: Path,
    output_path: Path | None = None,
    project_dir: Path | None = None,
) -> Path:
    """
    Two-pass ffmpeg loudnorm mastering (I=-14, TP=-1.5, LRA=11, linear=true)
    with -c:v copy, AAC 192k at 48 kHz.
    """
    video_path = Path(video_path).resolve()
    if not video_path.is_file():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    p_dir = Path(project_dir).resolve() if project_dir else video_path.parent
    ffmpeg = ffmpeg_path(p_dir)

    # Pass 1: Measure loudness parameters
    measured = measure_loudness(video_path, p_dir)
    mi = measured.get("input_i", "-14")
    mtp = measured.get("input_tp", "-1.5")
    mlra = measured.get("input_lra", "11")
    mthresh = measured.get("input_thresh", "-24")
    moffset = measured.get("target_offset", "0.0")

    # Pass 2: Normalize audio with linear=true and copy video stream
    filter_opts = (
        f"loudnorm=I=-14:TP=-1.5:LRA=11:"
        f"measured_I={mi}:measured_TP={mtp}:measured_LRA={mlra}:"
        f"measured_thresh={mthresh}:offset={moffset}:linear=true"
    )

    dest = Path(output_path).resolve() if output_path else video_path
    dest_dir = dest.parent
    dest_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(suffix=".mp4", dir=str(dest_dir), delete=False) as tmp_file:
        tmp_path = Path(tmp_file.name)

    try:
        cmd_pass2 = [
            ffmpeg,
            "-y",
            "-i", str(video_path),
            "-c:v", "copy",
            "-af", filter_opts,
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "48000",
            "-shortest",
            "-movflags", "+faststart",
            str(tmp_path),
        ]
        subprocess.run(cmd_pass2, capture_output=True, text=True, check=True)
        shutil.move(str(tmp_path), str(dest))
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass

    return dest


def main() -> None:
    parser = argparse.ArgumentParser(description="Master video audio to -14 LUFS using two-pass loudnorm")
    parser.add_argument("video", type=Path, help="Input video MP4 path")
    parser.add_argument("--output", type=Path, default=None, help="Output MP4 path (default: overwrite input)")
    parser.add_argument("--project-dir", type=Path, default=None, help="Remotion project directory")
    args = parser.parse_args()

    result = master_video_audio(args.video, args.output, args.project_dir)
    print(f"Mastered video saved to: {result}")


if __name__ == "__main__":
    main()
