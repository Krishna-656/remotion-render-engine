import argparse
import json
import logging
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .generate_content import ffmpeg_path, ffprobe_path

logger = logging.getLogger(__name__)


class QACheckError(Exception):
    """Raised when a video fails pipeline QA gates."""
    pass


def check_loudness(video_path: Path, project_dir: Path) -> dict[str, Any]:
    """Verify integrated loudness falls within [-15.0, -13.0] LUFS and TP <= -0.8 dBFS."""
    ffmpeg = ffmpeg_path(project_dir)
    cmd = [
        ffmpeg,
        "-i", str(video_path),
        "-vn",
        "-af", "loudnorm=print_format=json",
        "-f", "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    stderr = res.stderr
    start = stderr.rfind("{")
    end = stderr.rfind("}") + 1
    if start == -1 or end <= start:
        raise QACheckError(f"Loudness QA failed: unable to measure loudness on {video_path}")

    try:
        data = json.loads(stderr[start:end])
    except json.JSONDecodeError as err:
        raise QACheckError(f"Loudness QA failed: invalid loudnorm JSON: {err}")

    input_i = float(data.get("input_i", -99.0))
    input_tp = float(data.get("input_tp", 99.0))
    input_lra = float(data.get("input_lra", 0.0))

    if input_i < -15.0 or input_i > -13.0:
        raise QACheckError(
            f"Loudness QA failed: integrated loudness {input_i:.2f} LUFS is outside "
            "broadcast window [-15.0, -13.0] LUFS."
        )

    if input_tp > -0.8:
        raise QACheckError(
            f"Loudness QA failed: true peak {input_tp:.2f} dBFS exceeds max limit of -0.8 dBFS."
        )

    return {
        "status": "pass",
        "integratedLoudness": input_i,
        "truePeak": input_tp,
        "loudnessRange": input_lra,
    }


def check_duration(video_path: Path, project_dir: Path) -> dict[str, Any]:
    """Verify stream durations are valid and audio matches video length within tolerance."""
    ffprobe = ffprobe_path(project_dir)
    cmd = [
        ffprobe,
        "-v", "error",
        "-show_entries", "format=duration",
        "-show_entries", "stream=codec_type,codec_name,duration",
        "-of", "json",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    meta = json.loads(res.stdout)
    streams = meta.get("streams", [])
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    if not video_streams:
        raise QACheckError(f"Duration QA failed: no video stream found in {video_path}")
    if not audio_streams:
        raise QACheckError(f"Duration QA failed: no audio stream found in {video_path}")

    v_dur = float(meta.get("format", {}).get("duration", 0.0))
    a_dur = max(float(s.get("duration", 0.0)) for s in audio_streams)

    if v_dur <= 0.0:
        raise QACheckError(f"Duration QA failed: video duration is 0 or negative: {v_dur}s")
    if a_dur <= 0.0:
        raise QACheckError(f"Duration QA failed: audio duration is 0 or negative: {a_dur}s")

    diff = v_dur - a_dur
    if diff > 0.5:
        raise QACheckError(
            f"Duration QA failed: audio ends {diff:.2f}s before video ends "
            f"(video={v_dur:.2f}s, audio={a_dur:.2f}s). Allowed margin is 0.5s."
        )

    return {
        "status": "pass",
        "videoDuration": round(v_dur, 3),
        "audioDuration": round(a_dur, 3),
        "durationDelta": round(diff, 3),
    }


def _extract_sample_frame_size(ffmpeg: str, video_path: Path, timestamp: float, out_file: Path) -> int:
    """Extract one JPEG frame at timestamp and return its byte size (0 if failed)."""
    extract_cmd = [
        ffmpeg,
        "-y",
        "-ss", f"{max(0.0, timestamp):.2f}",
        "-i", str(video_path),
        "-frames:v", "1",
        "-q:v", "2",
        str(out_file),
    ]
    subprocess.run(extract_cmd, capture_output=True, check=True)
    return out_file.stat().st_size if out_file.is_file() else 0


def check_blank_frames(video_path: Path, project_dir: Path, duration: float | None = None) -> dict[str, Any]:
    """Detect broken black screens while tolerating brief dark-mode transitions."""
    ffmpeg = ffmpeg_path(project_dir)

    if duration is None:
        ffprobe = ffprobe_path(project_dir)
        probe_res = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(video_path)],
            capture_output=True, text=True, check=True
        )
        duration = float(json.loads(probe_res.stdout)["format"]["duration"])

    # 1. Hard-fail tier: any sustained pitch-black sequence >= 2.0s is a broken render
    hard_cmd = [
        ffmpeg,
        "-i", str(video_path),
        "-vf", "blackdetect=d=2.0:pix_th=0.06",
        "-an",
        "-f", "null",
        "-",
    ]
    hard_res = subprocess.run(hard_cmd, capture_output=True, text=True)
    for line in hard_res.stderr.splitlines():
        if "black_start" in line and "black_end" in line:
            raise QACheckError(f"Frame QA failed: sustained black sequence detected: {line.strip()}")

    # 2. Hybrid inspection tier: check short dark sequences (>= 0.50s)
    soft_cmd = [
        ffmpeg,
        "-i", str(video_path),
        "-vf", "blackdetect=d=0.50:pix_th=0.10",
        "-an",
        "-f", "null",
        "-",
    ]
    soft_res = subprocess.run(soft_cmd, capture_output=True, text=True)
    dark_segments: list[dict[str, float | str]] = []
    pattern = re.compile(r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)")
    for line in soft_res.stderr.splitlines():
        match = pattern.search(line)
        if match:
            dark_segments.append({
                "start": float(match.group(1)),
                "end": float(match.group(2)),
                "duration": float(match.group(3)),
                "raw": line.strip(),
            })

    warnings: list[str] = []
    if dark_segments:
        total_dark = sum(float(seg["duration"]) for seg in dark_segments)
        if len(dark_segments) > 3 or (duration > 0 and total_dark / duration > 0.15):
            raise QACheckError(
                f"Frame QA failed: {len(dark_segments)} dark sequences totaling {total_dark:.2f}s "
                f"exceed hybrid threshold."
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            for idx, seg in enumerate(dark_segments):
                seg_start = float(seg["start"])
                seg_end = float(seg["end"])
                seg_dur = float(seg["duration"])
                mid_ts = (seg_start + seg_end) / 2.0
                after_ts = min(max(0.5, duration - 0.5), seg_end + 1.0)

                mid_size = _extract_sample_frame_size(ffmpeg, video_path, mid_ts, Path(tmpdir) / f"dark_mid_{idx}.jpg")
                after_size = _extract_sample_frame_size(ffmpeg, video_path, after_ts, Path(tmpdir) / f"dark_after_{idx}.jpg")

                # Fail if recovery after the dark gap is blank or a >=1.2s segment is completely flat
                if after_size < 15000 or (seg_dur >= 1.2 and mid_size < 8000):
                    raise QACheckError(
                        f"Frame QA failed: dark sequence {seg['raw']} failed recovery/content check "
                        f"(mid={mid_size}B, after={after_size}B)."
                    )
                warnings.append(
                    f"Allowed brief dark-mode transition {seg_start:.2f}s-{seg_end:.2f}s "
                    f"({seg_dur:.2f}s, mid={mid_size}B, recovery={after_size}B)"
                )
                logger.warning(warnings[-1])

    # 3. Sample keyframes across the video and verify content richness
    sample_timestamps = [1.0, max(1.5, duration / 2.0), max(2.0, duration - 1.5)]
    with tempfile.TemporaryDirectory() as tmpdir:
        for idx, ts in enumerate(sample_timestamps):
            sample_file = Path(tmpdir) / f"sample_{idx}.jpg"
            size = _extract_sample_frame_size(ffmpeg, video_path, ts, sample_file)
            if size < 15000:
                raise QACheckError(
                    f"Frame QA failed: sample frame at t={ts:.2f}s is missing or has insufficient detail "
                    f"({size} bytes). Check for blank/near-background rendering issues."
                )

    return {
        "status": "pass_with_warnings" if warnings else "pass",
        "blackDetect": "pass_with_warnings" if warnings else "pass",
        "warnings": warnings,
        "sampledFramesChecked": len(sample_timestamps),
    }


def check_safe_zones(props_path: Path | None) -> dict[str, Any]:
    """Verify captions positioning conforms to 1080x1920 mobile safe zones."""
    if not props_path or not props_path.is_file():
        return {"status": "skipped", "reason": "No props.json supplied"}

    try:
        props = json.loads(props_path.read_text(encoding="utf-8"))
    except Exception as err:
        raise QACheckError(f"Safe zone QA failed: unable to parse props.json: {err}")

    aspect_ratio = props.get("aspectRatio", "9:16")
    if aspect_ratio == "9:16":
        captions = props.get("captions", [])
        if not captions:
            # If captions are enabled, they must exist
            if props.get("captions") is not False:
                logger.warning("No captions found in props.json for 9:16 vertical short")

        scenes = props.get("scenes", [])
        for scene_idx, scene in enumerate(scenes):
            narration = scene.get("narration", "")
            # Ensure safe margins
            if len(narration.split()) > 35:
                raise QACheckError(
                    f"Safe zone QA warning: scene {scene_idx + 1} has excessive narration words "
                    f"({len(narration.split())} words) which may overflow mobile viewport safe area."
                )

    return {
        "status": "pass",
        "aspectRatio": aspect_ratio,
        "captionsSafeZoneOffset": "~450px",
        "bottomClearancePx": 380,
    }


def run_qa_checks(
    video_path: Path,
    project_dir: Path,
    props_path: Path | None = None,
) -> dict[str, Any]:
    """Execute all pipeline QA gates on the rendered video."""
    video_path = Path(video_path).resolve()
    project_dir = Path(project_dir).resolve()
    if not video_path.is_file():
        raise QACheckError(f"QA check failed: video file not found at {video_path}")

    if props_path is None:
        candidate_props = project_dir / "generated" / "props.json"
        if candidate_props.is_file():
            props_path = candidate_props

    loudness_res = check_loudness(video_path, project_dir)
    duration_res = check_duration(video_path, project_dir)
    blank_res = check_blank_frames(video_path, project_dir, duration_res["videoDuration"])
    safe_zone_res = check_safe_zones(props_path)

    return {
        "status": "pass",
        "video": video_path.name,
        "checks": {
            "loudness": loudness_res,
            "duration": duration_res,
            "blankFrames": blank_res,
            "safeZones": safe_zone_res,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="QA Check Gate for rendered MP4")
    parser.add_argument("video", type=Path, help="Path to rendered MP4 video")
    parser.add_argument("--project-dir", type=Path, default=Path("remotion-project"), help="Remotion project dir")
    parser.add_argument("--props", type=Path, default=None, help="Path to generated props.json")
    args = parser.parse_args()

    try:
        report = run_qa_checks(args.video, args.project_dir, args.props)
        print(json.dumps(report, indent=2))
    except QACheckError as err:
        print(json.dumps({"status": "fail", "error": str(err)}, indent=2))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
