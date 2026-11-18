import argparse
import json

from dotenv import load_dotenv

from .config import Config
from .github_client import GitHubClient


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Trigger a Remotion video render")
    parser.add_argument("--topic", default="Monolithic vs microservices architecture")
    parser.add_argument("--aspect-ratio", choices=("9:16", "16:9"), default="9:16")
    parser.add_argument("--voice", default="en-IN-PrabhatNeural")
    parser.add_argument("--speech-rate", default="+12%")
    parser.add_argument("--speech-pitch", default="+2Hz")
    parser.add_argument("--voiceover-path", default="")
    parser.add_argument("--bgm-path", default="")
    parser.add_argument("--sfx-path", default="")
    parser.add_argument("--bgm-volume", default="0.12")
    parser.add_argument("--sfx-volume", default="0.35")
    args = parser.parse_args()

    config = Config.from_env()
    client = GitHubClient(config.github_token, config.repository)
    client.dispatch_workflow(
        workflow=config.workflow,
        ref=config.ref,
        inputs={
            "topic": args.topic,
            "aspect_ratio": args.aspect_ratio,
            "voice": args.voice,
            "speech_rate": args.speech_rate,
            "speech_pitch": args.speech_pitch,
            "voiceover_path": args.voiceover_path,
            "bgm_path": args.bgm_path,
            "sfx_path": args.sfx_path,
            "bgm_volume": args.bgm_volume,
            "sfx_volume": args.sfx_volume,
        },
    )
    print(
        json.dumps(
            {
                "status": "workflow_dispatch_sent",
                "repository": config.repository,
                "workflow": config.workflow,
                "ref": config.ref,
            }
        )
    )


if __name__ == "__main__":
    main()
