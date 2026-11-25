import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from .config import Config
from .github_client import GitHubClient


def load_batch_topics(batch_path: Path) -> list[dict[str, Any]]:
    if not batch_path.is_file():
        raise FileNotFoundError(f"Batch file not found: {batch_path}")
    try:
        batch = json.loads(batch_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Batch file is not valid JSON: {batch_path}") from error
    if not isinstance(batch, list) or not batch:
        raise ValueError("Batch file must contain a non-empty JSON array of topic objects")
    for index, item in enumerate(batch):
        if not isinstance(item, dict):
            raise ValueError(f"Batch item {index + 1} must be an object")
        if not isinstance(item.get("topic"), str) or not item["topic"].strip():
            raise ValueError(f"Batch item {index + 1} must include a non-empty topic")
    return batch


def build_workflow_inputs(args: argparse.Namespace, batch_item: dict[str, Any] | None = None) -> dict[str, str]:
    overrides = batch_item or {}
    aspect_ratio = overrides.get("format", overrides.get("aspect_ratio", args.aspect_ratio))
    if aspect_ratio not in {"9:16", "16:9"}:
        raise ValueError(
            f"Unsupported batch format {aspect_ratio!r}; expected '9:16' or '16:9'"
        )
    video_mode = overrides.get("video_mode", getattr(args, "video_mode", "short"))
    if video_mode not in {"short", "long"}:
        raise ValueError(
            f"Unsupported video mode {video_mode!r}; expected 'short' or 'long'"
        )
    if video_mode == "long" and aspect_ratio != "16:9":
        raise ValueError("Long-form videos require the 16:9 landscape aspect ratio")
    sfx_whoosh = getattr(args, "sfx_whoosh_path", "")
    sfx_pop = getattr(args, "sfx_pop_path", "")
    sfx_riser = getattr(args, "sfx_riser_path", "")
    if any((sfx_whoosh, sfx_pop, sfx_riser)):
        sfx_payload: dict[str, str] = {}
        if args.sfx_path:
            sfx_payload["sfx"] = args.sfx_path
        if sfx_whoosh:
            sfx_payload["whoosh"] = sfx_whoosh
        if sfx_pop:
            sfx_payload["pop"] = sfx_pop
        if sfx_riser:
            sfx_payload["riser"] = sfx_riser
        sfx_input = json.dumps(sfx_payload)
    else:
        sfx_input = args.sfx_path

    return {
        "topic": str(overrides.get("topic", args.topic)),
        "aspect_ratio": aspect_ratio,
        "video_mode": video_mode,
        "hook_style": overrides.get("hook_style", getattr(args, "hook_style", "curiosity")),
        "voice": str(overrides.get("voice", args.voice)),
        "speech_rate": args.speech_rate,
        "speech_pitch": args.speech_pitch,
        "voiceover_path": args.voiceover_path,
        "bgm_path": args.bgm_path,
        "sfx_path": sfx_input,
        "bgm_volume": args.bgm_volume,
        "sfx_volume": args.sfx_volume,
        "upload_to_youtube": str(args.upload_to_youtube).lower(),
        "youtube_privacy_status": args.youtube_privacy_status,
        "youtube_title": args.youtube_title,
        "youtube_description": args.youtube_description,
        "youtube_tags": args.youtube_tags,
        "upload_to_instagram": str(args.upload_to_instagram).lower(),
        "instagram_caption": args.instagram_caption,
        "language": overrides.get("language", getattr(args, "language", "english")),
        "elevenlabs_voice": overrides.get("elevenlabs_voice", getattr(args, "elevenlabs_voice", "JBFqnCBsd6RMkjVDRZzb")),
    }


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Trigger a Remotion video render")
    parser.add_argument("--topic", default="Monolithic vs microservices architecture")
    parser.add_argument("--batch-file", type=Path, help="JSON array of topics to dispatch sequentially")
    parser.add_argument(
        "--dispatch-interval",
        type=float,
        default=float(os.getenv("DISPATCH_INTERVAL", "30")),
        help="Seconds to wait between batch workflow dispatches (default: 30)",
    )
    parser.add_argument("--aspect-ratio", choices=("9:16", "16:9"), default="9:16")
    parser.add_argument(
        "--video-mode",
        choices=("short", "long"),
        default="short",
        help="Generate the existing short or a 6–8 minute long-form video",
    )
    parser.add_argument(
        "--hook-style",
        choices=("curiosity", "contrarian", "secret", "story", "fomo"),
        default="curiosity",
        help="Psychological hook framework for the opening scene",
    )
    parser.add_argument("--voice", default="Sadaltager")
    parser.add_argument("--speech-rate", default="+12%")
    parser.add_argument("--speech-pitch", default="+2Hz")
    parser.add_argument("--voiceover-path", default="")
    parser.add_argument("--bgm-path", default="")
    parser.add_argument("--sfx-path", default="")
    parser.add_argument("--sfx-whoosh-path", default="")
    parser.add_argument("--sfx-pop-path", default="")
    parser.add_argument("--sfx-riser-path", default="")
    parser.add_argument("--bgm-volume", default="0.12")
    parser.add_argument("--sfx-volume", default="0.35")
    parser.add_argument(
        "--upload-to-youtube",
        action="store_true",
        help="Upload the rendered video to YouTube after rendering",
    )
    parser.add_argument(
        "--upload-to-instagram",
        action="store_true",
        help="Publish the rendered video as an Instagram Reel after rendering",
    )
    parser.add_argument(
        "--youtube-privacy-status",
        choices=("private", "unlisted", "public"),
        default="private",
    )
    parser.add_argument("--youtube-title", default="")
    parser.add_argument("--youtube-description", default="")
    parser.add_argument("--youtube-tags", default="")
    parser.add_argument("--instagram-caption", default="")
    parser.add_argument(
        "--language",
        choices=("english", "telugish", "telugu"),
        default="english",
        help="Narration language (default: english)",
    )
    parser.add_argument(
        "--elevenlabs-voice",
        default="JBFqnCBsd6RMkjVDRZzb",
        help="ElevenLabs voice ID (default: JBFqnCBsd6RMkjVDRZzb)",
    )
    args = parser.parse_args()

    if args.dispatch_interval < 0:
        raise ValueError("--dispatch-interval must not be negative")
    batch = load_batch_topics(args.batch_file.resolve()) if args.batch_file else None
    dispatch_items = batch or [None]
    config = Config.from_env()
    client = GitHubClient(config.github_token, config.repository)
    dispatched = []
    for index, batch_item in enumerate(dispatch_items):
        inputs = build_workflow_inputs(args, batch_item)
        client.dispatch_workflow(
            workflow=config.workflow,
            ref=config.ref,
            inputs=inputs,
        )
        dispatched.append(
            {
                "status": "workflow_dispatch_sent",
                "repository": config.repository,
                "workflow": config.workflow,
                "ref": config.ref,
                "topic": inputs["topic"],
            }
        )
        if batch_item is not None:
            print(f"Dispatched {index + 1}/{len(dispatch_items)}: {inputs['topic']}")
        if index + 1 < len(dispatch_items):
            time.sleep(args.dispatch_interval)
    if batch is None:
        dispatched[0].pop("topic")
        print(json.dumps(dispatched[0]))
    else:
        print(json.dumps({"status": "batch_dispatch_sent", "dispatches": dispatched}))


if __name__ == "__main__":
    main()
