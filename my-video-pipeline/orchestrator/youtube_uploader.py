import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv


YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
YOUTUBE_TOKEN_URI = "https://oauth2.googleapis.com/token"
YOUTUBE_CATEGORY_ID = "27"


def upload_video(
    video_path: Path,
    title: str,
    description: str,
    privacy_status: str,
    tags: list[str],
) -> dict[str, str]:
    if not video_path.is_file():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if privacy_status not in {"private", "unlisted", "public"}:
        raise ValueError("Privacy status must be private, unlisted, or public")
    if not title.strip():
        raise ValueError("YouTube title must not be empty")
    if len(title) > 100:
        raise ValueError("YouTube title must be 100 characters or fewer")
    if len(description) > 5000:
        raise ValueError("YouTube description must be 5000 characters or fewer")

    client_id = os.getenv("YOUTUBE_CLIENT_ID")
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET")
    refresh_token = os.getenv("YOUTUBE_REFRESH_TOKEN")
    missing = [
        name
        for name, value in (
            ("YOUTUBE_CLIENT_ID", client_id),
            ("YOUTUBE_CLIENT_SECRET", client_secret),
            ("YOUTUBE_REFRESH_TOKEN", refresh_token),
        )
        if not value
    ]
    if missing:
        raise ValueError(f"Missing YouTube OAuth environment variable(s): {', '.join(missing)}")

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri=YOUTUBE_TOKEN_URI,
        client_id=client_id,
        client_secret=client_secret,
        scopes=[YOUTUBE_UPLOAD_SCOPE],
    )
    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    request = youtube.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": title.strip(),
                "description": description,
                "categoryId": YOUTUBE_CATEGORY_ID,
                "tags": tags,
            },
            "status": {"privacyStatus": privacy_status},
        },
        media_body=MediaFileUpload(
            str(video_path),
            mimetype="video/mp4",
            chunksize=8 * 1024 * 1024,
            resumable=True,
        ),
    )
    response = None
    while response is None:
        _, response = request.next_chunk()
    video_id = response["id"]
    return {
        "videoId": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "privacyStatus": privacy_status,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Upload a rendered MP4 to YouTube")
    parser.add_argument("video", type=Path, help="Path to the rendered MP4")
    parser.add_argument("--title", required=True, help="YouTube video title (up to 100 characters)")
    parser.add_argument("--description", default="", help="Optional video description")
    parser.add_argument(
        "--privacy-status",
        choices=("private", "unlisted", "public"),
        default="private",
    )
    parser.add_argument("--tags", default="", help="Optional comma-separated video tags")
    return parser.parse_args()


def main() -> None:
    load_dotenv()
    args = parse_args()
    description = args.description or f"An AI-generated explainer video about {args.title}."
    tags = [tag.strip() for tag in args.tags.split(",") if tag.strip()]
    result = upload_video(
        args.video.resolve(),
        args.title,
        description,
        args.privacy_status,
        tags,
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
