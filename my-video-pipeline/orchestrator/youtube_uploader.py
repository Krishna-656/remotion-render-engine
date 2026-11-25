import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv


YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
YOUTUBE_TOKEN_URI = "https://oauth2.googleapis.com/token"
YOUTUBE_CATEGORY_ID = "27"


def load_video_metadata(metadata_path: Path | None) -> dict[str, object]:
    if metadata_path is None:
        return {}
    if not metadata_path.is_file():
        raise FileNotFoundError(f"YouTube metadata file not found: {metadata_path}")
    props = json.loads(metadata_path.read_text(encoding="utf-8"))
    if not isinstance(props, dict):
        raise ValueError(f"YouTube metadata file has an invalid format: {metadata_path}")
    metadata = props.get("youtubeMetadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("youtubeMetadata must be an object")
    return metadata


def upload_video(
    video_path: Path,
    title: str,
    description: str,
    privacy_status: str,
    tags: list[str],
    metadata_path: Path | None = None,
) -> dict[str, str]:
    if not video_path.is_file():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if privacy_status not in {"private", "unlisted", "public"}:
        raise ValueError("Privacy status must be private, unlisted, or public")

    metadata = load_video_metadata(metadata_path)
    title = title.strip() or str(metadata.get("title", "")).strip()
    description = description.strip() or str(metadata.get("description", "")).strip()
    if not tags:
        metadata_tags = metadata.get("tags", [])
        if isinstance(metadata_tags, list):
            tags = [tag for tag in metadata_tags if isinstance(tag, str)]
    if not title:
        raise ValueError("YouTube title must be supplied or present in generated metadata")
    if not description:
        raise ValueError("YouTube description must be supplied or present in generated metadata")
    if len(title) > 100:
        raise ValueError("YouTube title must be 100 characters or fewer")
    if len(description) > 5000:
        raise ValueError("YouTube description must be 5000 characters or fewer")

    token_json_text = os.getenv("YOUTUBE_TOKEN_JSON")
    token_data: dict[str, object] = {}
    if token_json_text:
        try:
            parsed_token_data = json.loads(token_json_text)
        except json.JSONDecodeError as error:
            raise ValueError("YOUTUBE_TOKEN_JSON must contain valid OAuth token JSON") from error
        if not isinstance(parsed_token_data, dict):
            raise ValueError("YOUTUBE_TOKEN_JSON must contain a JSON object")
        token_data = parsed_token_data

    oauth_app = token_data.get("installed", token_data.get("web", {}))
    if not isinstance(oauth_app, dict):
        oauth_app = {}
    client_id = (
        os.getenv("YOUTUBE_CLIENT_ID")
        or token_data.get("client_id")
        or oauth_app.get("client_id")
    )
    client_secret = (
        os.getenv("YOUTUBE_CLIENT_SECRET")
        or token_data.get("client_secret")
        or oauth_app.get("client_secret")
    )
    refresh_token = os.getenv("YOUTUBE_REFRESH_TOKEN") or token_data.get("refresh_token")
    missing = [
        name
        for name, value in (
            ("YOUTUBE_CLIENT_ID", client_id),
            ("YOUTUBE_CLIENT_SECRET", client_secret),
            ("YOUTUBE_REFRESH_TOKEN", refresh_token),
        )
        if not isinstance(value, str) or not value
    ]
    if missing:
        detail = ", ".join(missing)
        if "YOUTUBE_REFRESH_TOKEN" in missing:
            detail += (
                "; provide YOUTUBE_REFRESH_TOKEN or add your old token.json contents "
                "as the YOUTUBE_TOKEN_JSON secret if it contains a refresh_token"
            )
        raise ValueError(f"Missing YouTube OAuth credential(s): {detail}")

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

    # Upload custom thumbnail ONLY for long-form video, guarded so failure never fails the upload
    props_dict: dict[str, object] = {}
    if metadata_path and metadata_path.is_file():
        try:
            props_dict = json.loads(metadata_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    video_mode = str(props_dict.get("videoMode") or metadata.get("videoMode") or "short").lower()
    thumbnail_uploaded = False
    if video_mode == "long":
        thumb_file = video_path.parent / "thumbnail.jpg"
        if thumb_file.is_file():
            try:
                youtube.thumbnails().set(
                    videoId=video_id,
                    media_body=MediaFileUpload(str(thumb_file), mimetype="image/jpeg"),
                ).execute()
                thumbnail_uploaded = True
            except Exception as thumb_err:
                # Guarded: Never fail the upload if custom thumbnail setting fails
                print(f"Notice: YouTube custom thumbnail upload failed (guarded): {thumb_err}")

    return {
        "videoId": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "privacyStatus": privacy_status,
        "thumbnailUploaded": thumbnail_uploaded,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Upload a rendered MP4 to YouTube")
    parser.add_argument("video", type=Path, help="Path to the rendered MP4")
    parser.add_argument("--title", default="", help="Override the title in generated metadata")
    parser.add_argument("--description", default="", help="Optional video description")
    parser.add_argument(
        "--metadata-file",
        type=Path,
        help="Generated props JSON containing youtubeMetadata",
    )
    parser.add_argument(
        "--privacy-status",
        choices=("private", "unlisted", "public"),
        default="private",
    )
    parser.add_argument("--tags", default="", help="Override generated tags with comma-separated tags")
    return parser.parse_args()


def main() -> None:
    load_dotenv()
    args = parse_args()
    tags = [tag.strip() for tag in args.tags.split(",") if tag.strip()]
    result = upload_video(
        args.video.resolve(),
        args.title,
        args.description,
        args.privacy_status,
        tags,
        args.metadata_file.resolve() if args.metadata_file else None,
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
