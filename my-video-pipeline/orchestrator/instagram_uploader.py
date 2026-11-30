import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests
from dotenv import load_dotenv


DEFAULT_GRAPH_API_VERSION = "v27.0"
CAPTION_MAX_LENGTH = 2200
PROCESSING_POLL_INTERVAL_SECONDS = 15
MAX_PROCESSING_POLLS = 20
GRAPH_API_BASE_URL = "https://graph.facebook.com"
RESUMABLE_UPLOAD_BASE_URL = "https://rupload.facebook.com/ig-api-upload"
GUIDES_REPO = "Krishna-656/buildwithme-guides"
GUIDES_PAGES_BASE_URL = "https://krishna-656.github.io/buildwithme-guides"
PAGES_DEPLOY_TIMEOUT_SECONDS = 120
PAGES_POLL_INTERVAL_SECONDS = 4


def load_video_metadata(metadata_path: Path | None) -> dict[str, Any]:
    if metadata_path is None:
        return {}
    if not metadata_path.is_file():
        raise FileNotFoundError(f"Instagram metadata file not found: {metadata_path}")
    props = json.loads(metadata_path.read_text(encoding="utf-8"))
    if not isinstance(props, dict):
        raise ValueError(f"Instagram metadata file has an invalid format: {metadata_path}")
    metadata = props.get("youtubeMetadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("youtubeMetadata must be an object")
    return metadata


def build_caption(
    metadata: dict[str, Any],
    caption_override: str = "",
    cta_keyword: str = "",
) -> str:
    if caption_override.strip():
        caption = caption_override.strip()
        if len(caption) > CAPTION_MAX_LENGTH:
            raise ValueError(
                f"Instagram caption must be {CAPTION_MAX_LENGTH} characters or fewer"
            )
        return caption

    title = metadata.get("title")
    description = metadata.get("description")
    title = title.strip() if isinstance(title, str) else ""
    description = description.strip() if isinstance(description, str) else ""
    raw_hashtags = metadata.get("hashtags", [])
    if not isinstance(raw_hashtags, list):
        raw_hashtags = []

    hashtags: list[str] = []
    description_hashtags = re.findall(r"(?<!\w)#([\w]+)", description, flags=re.UNICODE)
    for raw_hashtag in [*raw_hashtags, *description_hashtags]:
        if not isinstance(raw_hashtag, str):
            continue
        hashtag = re.sub(
            r"[^\w]",
            "",
            raw_hashtag.strip().lstrip("#"),
            flags=re.UNICODE,
        )
        if hashtag and hashtag.casefold() not in {tag.casefold() for tag in hashtags}:
            hashtags.append(hashtag)
        if len(hashtags) == 5:
            break

    description = re.sub(r"(?<!\w)#[\w]+", "", description).strip()
    body = "\n\n".join(part for part in (title, description) if part)

    # Optional Comment-to-DM Call to Action
    keyword = (
        cta_keyword.strip()
        or (metadata.get("cheatSheet", {}).get("keyword", "") if isinstance(metadata.get("cheatSheet"), dict) else "")
        or str(metadata.get("cta_keyword", "")).strip()
    )
    if keyword:
        cta_text = (
            f"💬 Want the complete architecture cheat sheet?\n"
            f"Comment \"{keyword}\" or drop any emoji below and I'll DM it straight to your inbox! 🚀\n"
            f"(Make sure to follow so the DM lands in your primary inbox!)"
        )
        body = f"{body}\n\n{cta_text}".strip() if body else cta_text

    hashtag_line = " ".join(f"#{hashtag}" for hashtag in hashtags)
    if not body and not hashtag_line:
        raise ValueError("Instagram caption needs generated metadata or a caption override")

    suffix = f"\n\n{hashtag_line}" if hashtag_line else ""
    body_limit = CAPTION_MAX_LENGTH - len(suffix)
    if body_limit < 1:
        raise ValueError("Generated Instagram hashtags exceed the caption length limit")
    if len(body) > body_limit:
        body = body[:body_limit].rsplit(" ", 1)[0].rstrip()
        if not body:
            body = title[:body_limit].rstrip()
    caption = f"{body}{suffix}".strip()
    if len(caption) > CAPTION_MAX_LENGTH:
        raise ValueError("Generated Instagram caption exceeds the caption length limit")
    return caption


def _response_json(response: requests.Response, operation: str) -> dict[str, Any]:
    try:
        payload = response.json()
    except ValueError as error:
        raise RuntimeError(
            f"Instagram {operation} returned invalid JSON (HTTP {response.status_code})"
        ) from error

    if not isinstance(payload, dict):
        raise RuntimeError(f"Instagram {operation} returned an invalid response")
    if not response.ok:
        error = payload.get("error")
        message = None
        diagnostics = []
        if isinstance(error, dict):
            message = error.get("message")
            diagnostic_fields = (
                ("code", "code"),
                ("subcode", "error_subcode"),
                ("type", "type"),
                ("trace", "fbtrace_id"),
                ("user_title", "error_user_title"),
                ("user_msg", "error_user_msg"),
            )
            diagnostics = [
                f"{label}={error[key]}"
                for label, key in diagnostic_fields
                if isinstance(error.get(key), (int, str)) and str(error[key]).strip()
            ]
        elif isinstance(error, str):
            message = error

        if not message:
            message = (
                payload.get("message")
                or payload.get("debug_info")
                or payload.get("error_message")
                or payload.get("title")
            )
            if not message and getattr(response, "text", None):
                message = response.text[:400].strip()

        detail = f": {message}" if message else ""
        if diagnostics:
            detail += f" ({', '.join(diagnostics)})"
        raise RuntimeError(
            f"Instagram {operation} failed with HTTP {response.status_code}{detail}"
        )
    return payload


def ensure_faststart(video_path: Path) -> Path:
    """Ensure MP4 has moov atom at the front (+faststart) and fits Meta Reels ingestion limits."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        for candidate_root in [
            video_path.parent.parent,
            Path("my-video-pipeline/remotion-project"),
            Path("remotion-project"),
            Path("."),
        ]:
            potential = list(candidate_root.glob("**/@remotion/**/ffmpeg*"))
            exe = [p for p in potential if p.is_file() and not p.name.endswith((".js", ".ts", ".d.ts", ".json"))]
            if exe:
                ffmpeg = str(exe[0])
                break
    if not ffmpeg:
        return video_path

    faststart_path = video_path.with_name(f"{video_path.stem}_faststart.mp4")

    # Probe duration to ensure video fits Instagram Reels' 60.0s API threshold
    duration = 0.0
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        for candidate_root in [
            video_path.parent.parent,
            Path("my-video-pipeline/remotion-project"),
            Path("remotion-project"),
            Path("."),
        ]:
            potential = list(candidate_root.glob("**/@remotion/**/ffprobe*"))
            exe = [p for p in potential if p.is_file() and not p.name.endswith((".js", ".ts", ".d.ts", ".json"))]
            if exe:
                ffprobe = str(exe[0])
                break
    if ffprobe:
        try:
            probe_cmd = [
                ffprobe,
                "-v", "quiet",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ]
            dur_str = subprocess.check_output(probe_cmd, text=True, timeout=10).strip()
            duration = float(dur_str)
        except Exception:
            duration = 0.0

    cmd = [
        ffmpeg,
        "-y",
        "-v", "error",
        "-i", str(video_path),
    ]
    if duration > 60.0:
        print(f"Notice: Video duration {duration:.1f}s exceeds Instagram Reels 60s limit; clamping to 59.9s.")
        cmd.extend([
            "-t", "59.9",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "18",
            "-r", "30",
            "-pix_fmt", "yuv420p",
            "-profile:v", "high",
            "-level", "4.0",
            "-video_track_timescale", "90000",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "48000",
            "-ac", "2",
            "-shortest",
            "-movflags", "+faststart",
            str(faststart_path),
        ])
    else:
        cmd.extend([
            "-c", "copy",
            "-shortest",
            "-movflags", "+faststart",
            str(faststart_path),
        ])
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if res.returncode == 0 and faststart_path.is_file() and faststart_path.stat().st_size > 0:
            new_size_mb = faststart_path.stat().st_size / (1024 * 1024)
            print(f"Faststart video prepared: {faststart_path.name} ({new_size_mb:.1f} MB)")
            return faststart_path
        print(f"Notice: FFmpeg returned code {res.returncode}: {res.stderr}")
    except Exception as exc:
        print(f"Notice: Faststart processing failed ({exc}); falling back to original video.")
    return video_path


def _git_push_temp_file_to_pages(
    video_path: Path,
    repo_file_path: str,
    gh_pat: str,
) -> str:
    """Stage a file on GUIDES_REPO using a shallow git clone+push (bypasses REST 422 size limit)."""
    remote_url = f"https://x-access-token:{gh_pat}@github.com/{GUIDES_REPO}.git"
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_dir = Path(tmpdir) / "guides"
        try:
            subprocess.run(
                ["git", "clone", "--depth=1", remote_url, str(repo_dir)],
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
            )
            dest = repo_dir / repo_file_path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(video_path, dest)
            subprocess.run(
                ["git", "config", "user.name", "github-actions[bot]"],
                cwd=str(repo_dir),
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"],
                cwd=str(repo_dir),
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "add", repo_file_path],
                cwd=str(repo_dir),
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "commit", "-m", f"chore(tmp-reels): stage {video_path.name} [skip ci]"],
                cwd=str(repo_dir),
                check=True,
                capture_output=True,
            )
            for push_attempt in range(1, 3):
                push_res = subprocess.run(
                    ["git", "push", "origin", "HEAD"],
                    cwd=str(repo_dir),
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                if push_res.returncode == 0:
                    break
                if push_attempt == 1:
                    subprocess.run(
                        ["git", "pull", "--rebase", "origin", "HEAD"],
                        cwd=str(repo_dir),
                        capture_output=True,
                        timeout=60,
                    )
                else:
                    err_msg = (push_res.stderr or push_res.stdout or "").replace(gh_pat, "***")
                    raise RuntimeError(f"git push to {GUIDES_REPO} failed: {err_msg[:300]}")
            sha_res = subprocess.run(
                ["git", "rev-parse", f"HEAD:{repo_file_path}"],
                cwd=str(repo_dir),
                check=True,
                capture_output=True,
                text=True,
            )
            return sha_res.stdout.strip()
        except subprocess.CalledProcessError as exc:
            err_msg = ((exc.stderr or "") + (exc.stdout or "")).replace(gh_pat, "***")
            raise RuntimeError(f"GitHub Pages shallow git staging failed: {err_msg[:300]}") from exc


def _upload_temp_video_to_pages(
    video_path: Path,
    gh_pat: str,
    *,
    repo_prefix: str = "tmp-reels",
) -> tuple[str, str, str]:
    """Stage a temporary media file on GitHub Pages for asynchronous Meta URL ingestion."""
    ext = video_path.suffix.lstrip(".") or "mp4"
    repo_file_path = f"{repo_prefix}/{uuid.uuid4().hex}.{ext}"
    file_size = video_path.stat().st_size

    # GitHub Contents REST API rejects large base64 payloads with HTTP 422; use shallow git push > 20 MB.
    if file_size > 20 * 1024 * 1024:
        print(
            f"Video size is {file_size / (1024 * 1024):.1f} MB (>20 MB); "
            "staging to GitHub Pages via shallow git push..."
        )
        file_sha = _git_push_temp_file_to_pages(video_path, repo_file_path, gh_pat)
    else:
        api_url = f"https://api.github.com/repos/{GUIDES_REPO}/contents/{repo_file_path}"
        gh_headers = {
            "Authorization": f"Bearer {gh_pat}",
            "Accept": "application/vnd.github+json",
        }
        encoded = base64.b64encode(video_path.read_bytes()).decode("ascii")
        put_response: requests.Response | None = None
        for attempt in range(1, 4):
            try:
                put_response = requests.put(
                    api_url,
                    headers=gh_headers,
                    json={
                        "message": f"chore(tmp-reels): stage {video_path.name} [skip ci]",
                        "content": encoded,
                    },
                    timeout=120,
                )
                if put_response.ok or put_response.status_code < 500:
                    break
                print(f"Notice: GitHub Pages staging attempt {attempt} returned HTTP {put_response.status_code}; retrying...")
            except requests.RequestException as exc:
                print(f"Notice: GitHub Pages staging attempt {attempt} failed ({exc}); retrying...")
            if attempt < 3:
                time.sleep(attempt * 2)
        if put_response is not None and put_response.status_code == 422:
            print("Notice: GitHub Contents API returned HTTP 422; falling back to shallow git push...")
            file_sha = _git_push_temp_file_to_pages(video_path, repo_file_path, gh_pat)
        elif put_response is None or not put_response.ok:
            status_code = put_response.status_code if put_response is not None else "network_error"
            body = put_response.text[:300] if put_response is not None else ""
            raise RuntimeError(
                f"GitHub Pages staging failed with HTTP {status_code}: {body}"
            )
        else:
            file_sha = put_response.json()["content"]["sha"]
    public_url = f"{GUIDES_PAGES_BASE_URL}/{repo_file_path}"

    deadline = time.monotonic() + PAGES_DEPLOY_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            head_resp = requests.head(public_url, allow_redirects=False, timeout=10)
            if head_resp.status_code == 200:
                content_len = getattr(head_resp, "headers", {}).get("Content-Length")
                if content_len is None or int(content_len or 0) > 0:
                    print(f"Staged Reel on GitHub Pages: {public_url}")
                    return public_url, repo_file_path, file_sha
        except (requests.RequestException, ValueError):
            pass
        time.sleep(PAGES_POLL_INTERVAL_SECONDS)

    _delete_temp_video_from_pages(repo_file_path, file_sha, gh_pat)
    raise TimeoutError(f"Timed out waiting for GitHub Pages to serve {public_url}")


def _delete_temp_video_from_pages(repo_file_path: str, file_sha: str, gh_pat: str) -> None:
    """Best-effort cleanup of the temporary MP4 staged on GitHub Pages."""
    for attempt in range(1, 3):
        try:
            resp = requests.delete(
                f"https://api.github.com/repos/{GUIDES_REPO}/contents/{repo_file_path}",
                headers={
                    "Authorization": f"Bearer {gh_pat}",
                    "Accept": "application/vnd.github+json",
                },
                json={
                    "message": "chore(tmp-reels): cleanup staged reel [skip ci]",
                    "sha": file_sha,
                },
                timeout=30,
            )
            if resp.ok or resp.status_code in (404, 422):
                return
        except Exception as exc:
            if attempt == 2:
                print(f"Notice: Failed to clean up temporary staged reel ({exc})")
        if attempt < 2:
            time.sleep(2)


def _create_and_upload_resumable_container(
    graph_url: str,
    instagram_user_id: str,
    access_token: str,
    api_version: str,
    authorization: dict[str, str],
    container_data: dict[str, str],
    upload_video_path: Path,
) -> str:
    """Create a resumable container and upload MP4 bytes to rupload.facebook.com."""
    last_upload_error: Exception | None = None
    container_id: str | None = None
    data = dict(container_data)
    data["upload_type"] = "resumable"

    for upload_attempt in range(1, 4):
        try:
            container_response = requests.post(
                f"{graph_url}/{instagram_user_id}/media",
                headers=authorization,
                data=dict(data),
                timeout=60,
            )
            container_payload = _response_json(container_response, "container creation")
            container_id = container_payload.get("id")
            if not isinstance(container_id, str) or not container_id:
                raise RuntimeError("Instagram container creation returned no container ID")

            upload_url = container_payload.get("uri") or (
                f"{RESUMABLE_UPLOAD_BASE_URL}/{api_version}/{quote(container_id, safe='')}"
            )

            video_bytes = upload_video_path.read_bytes()
            file_size = len(video_bytes)
            upload_response = requests.post(
                upload_url,
                headers={
                    "Authorization": f"OAuth {access_token}",
                    "offset": "0",
                    "file_size": str(file_size),
                    "Content-Length": str(file_size),
                    "Content-Type": "application/octet-stream",
                },
                data=video_bytes,
                timeout=(30, 300),
            )
            if not upload_response.ok:
                resp_text = getattr(upload_response, "text", "")[:500]
                print(f"Notice: Meta rupload response status={upload_response.status_code}, body={resp_text}")
            upload_payload = _response_json(upload_response, "video upload")
            if upload_payload.get("success") is True:
                return container_id
            detail = upload_payload.get("message") or upload_payload.get("debug_info")
            raise RuntimeError(f"Instagram video upload was not accepted: {detail or 'unknown error'}")
        except Exception as upload_err:
            last_upload_error = upload_err
            if "thumb_offset" in data:
                print(f"Instagram upload failed ({upload_err}); dropping thumb_offset for retry...")
                data.pop("thumb_offset", None)
            if upload_attempt < 3:
                wait_time = upload_attempt * 5
                print(f"Instagram byte upload attempt {upload_attempt} failed ({upload_err}); retrying with fresh container in {wait_time}s...")
                time.sleep(wait_time)
            else:
                raise last_upload_error

    raise last_upload_error or RuntimeError("Instagram upload failed with no container ID")


def _verify_recent_publish(
    graph_url: str,
    instagram_user_id: str,
    authorization: dict[str, str],
    expected_caption: str,
    *,
    max_age_seconds: int = 180,
) -> str | None:
    """Check recent IG media to see if a post with expected_caption actually went live."""
    if not expected_caption.strip():
        return None
    time.sleep(5)
    try:
        resp = requests.get(
            f"{graph_url}/{instagram_user_id}/media",
            headers=authorization,
            params={"fields": "id,caption,timestamp", "limit": 5},
            timeout=30,
        )
        if not resp.ok:
            return None
        items = resp.json().get("data", [])
        target_norm = " ".join(expected_caption.split())
        now = datetime.now(timezone.utc)
        for item in items:
            if not isinstance(item, dict):
                continue
            item_caption = " ".join(str(item.get("caption") or "").split())
            if item_caption != target_norm:
                continue
            ts_raw = str(item.get("timestamp") or "")
            if ts_raw:
                try:
                    # Meta ISO-8601 format e.g. 2026-11-29T05:19:30+0000
                    ts_fixed = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", ts_raw.replace("Z", "+00:00"))
                    created_at = datetime.fromisoformat(ts_fixed)
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=timezone.utc)
                    if (now - created_at).total_seconds() <= max_age_seconds:
                        media_id = item.get("id")
                        if isinstance(media_id, str) and media_id:
                            return media_id
                except Exception:
                    pass
    except Exception:
        return None
    return None


def _wait_and_publish_container(
    graph_url: str,
    instagram_user_id: str,
    authorization: dict[str, str],
    container_id: str,
    *,
    expected_caption: str = "",
) -> dict[str, str]:
    """Poll container processing until FINISHED, then publish the Reel."""
    for attempt in range(MAX_PROCESSING_POLLS):
        status_response = requests.get(
            f"{graph_url}/{quote(container_id, safe='')}",
            headers=authorization,
            params={"fields": "status_code,status"},
            timeout=60,
        )
        status_payload = _response_json(status_response, "processing status check")
        status = status_payload.get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            detail = status_payload.get("status")
            raise RuntimeError(
                f"Instagram video processing ended with {status}: {detail or 'no details'}"
            )
        if status != "IN_PROGRESS":
            raise RuntimeError(f"Instagram returned unexpected processing status: {status!r}")
        if attempt + 1 < MAX_PROCESSING_POLLS:
            time.sleep(PROCESSING_POLL_INTERVAL_SECONDS)
    else:
        raise TimeoutError("Instagram did not finish processing the Reel within 5 minutes")

    # Brief pause before media_publish to avoid Meta Graph API burst rate-limiting
    time.sleep(2.5)
    publish_response = requests.post(
        f"{graph_url}/{instagram_user_id}/media_publish",
        headers=authorization,
        data={"creation_id": container_id},
        timeout=60,
    )
    try:
        publish_payload = _response_json(publish_response, "publishing")
    except RuntimeError as pub_err:
        err_str = str(pub_err)
        if ("subcode=2207051" in err_str or "code=4" in err_str or "HTTP 5" in err_str) and expected_caption:
            verified_id = _verify_recent_publish(
                graph_url, instagram_user_id, authorization, expected_caption
            )
            if verified_id:
                print(
                    f"Notice: Instagram returned '{err_str}', but media {verified_id} "
                    "was verified live on the account."
                )
                return {
                    "mediaId": verified_id,
                    "containerId": container_id,
                    "status": "published_verified_after_rate_limit",
                }
        raise
    media_id = publish_payload.get("id")
    if not isinstance(media_id, str) or not media_id:
        raise RuntimeError("Instagram publishing returned no media ID")
    return {"mediaId": media_id, "containerId": container_id, "status": "published"}


def upload_reel(
    video_path: Path,
    caption: str,
    *,
    access_token: str | None = None,
    instagram_user_id: str | None = None,
    api_version: str | None = None,
    thumb_offset: int | None = None,
) -> dict[str, str]:
    if not video_path.is_file() or video_path.stat().st_size == 0:
        raise FileNotFoundError(f"Rendered video is missing or empty: {video_path}")
    if not caption.strip():
        raise ValueError("Instagram caption must not be empty")
    if len(caption) > CAPTION_MAX_LENGTH:
        raise ValueError(
            f"Instagram caption must be {CAPTION_MAX_LENGTH} characters or fewer"
        )

    access_token = (access_token or os.getenv("INSTAGRAM_ACCESS_TOKEN") or "").strip()
    instagram_user_id = (instagram_user_id or os.getenv("INSTAGRAM_USER_ID") or "").strip()
    api_version = api_version or os.getenv("INSTAGRAM_GRAPH_API_VERSION")
    api_version = api_version or DEFAULT_GRAPH_API_VERSION
    if not access_token:
        raise ValueError("INSTAGRAM_ACCESS_TOKEN is required")
    if not instagram_user_id or not instagram_user_id.isdigit():
        raise ValueError("INSTAGRAM_USER_ID must be the numeric ID of a professional account")
    if not re.fullmatch(r"v\d+\.\d+", api_version):
        raise ValueError("INSTAGRAM_GRAPH_API_VERSION must look like v27.0")

    graph_url = f"{GRAPH_API_BASE_URL}/{api_version}"
    authorization = {"Authorization": f"Bearer {access_token}"}
    upload_video_path = ensure_faststart(video_path)

    base_container_data: dict[str, str] = {
        "media_type": "REELS",
        "caption": caption,
        "share_to_feed": "true",
    }
    if thumb_offset is not None and thumb_offset > 0:
        base_container_data["thumb_offset"] = str(thumb_offset)

    # Prefer asynchronous video_url ingestion via temporary GitHub Pages hosting when GH_PAT is available.
    # This avoids rupload.facebook.com's synchronous ~45s processing timeout on 50-60s Reels.
    gh_pat = (os.getenv("GH_PAT") or "").strip()
    if gh_pat and "replace" not in gh_pat and upload_video_path.stat().st_size <= 95 * 1024 * 1024:
        repo_file_path = ""
        file_sha = ""
        try:
            public_url, repo_file_path, file_sha = _upload_temp_video_to_pages(upload_video_path, gh_pat)
            url_container_data = dict(base_container_data)
            url_container_data["video_url"] = public_url
            container_response = requests.post(
                f"{graph_url}/{instagram_user_id}/media",
                headers=authorization,
                data=url_container_data,
                timeout=60,
            )
            container_payload = _response_json(container_response, "container creation")
            container_id = container_payload.get("id")
            if not isinstance(container_id, str) or not container_id:
                raise RuntimeError("Instagram container creation returned no container ID")
            return _wait_and_publish_container(
                graph_url, instagram_user_id, authorization, container_id, expected_caption=caption
            )
        except Exception as pages_err:
            print(f"Notice: GitHub Pages video_url upload failed ({pages_err}); falling back to resumable upload...")
        finally:
            if repo_file_path and file_sha:
                _delete_temp_video_from_pages(repo_file_path, file_sha, gh_pat)

    container_id = _create_and_upload_resumable_container(
        graph_url,
        instagram_user_id,
        access_token,
        api_version,
        authorization,
        base_container_data,
        upload_video_path,
    )
    return _wait_and_publish_container(graph_url, instagram_user_id, authorization, container_id)


def upload_carousel(
    slide_paths: list[Path],
    caption: str,
    *,
    access_token: str | None = None,
    instagram_user_id: str | None = None,
    api_version: str | None = None,
) -> dict[str, Any]:
    """Publish a 2-10 image Instagram Carousel via temporary GitHub Pages staging."""
    if not (2 <= len(slide_paths) <= 10):
        raise ValueError("Instagram Carousel requires between 2 and 10 image slides")
    for p in slide_paths:
        if not p.is_file() or p.stat().st_size == 0:
            raise FileNotFoundError(f"Carousel slide missing or empty: {p}")
    if not caption.strip():
        raise ValueError("Instagram caption must not be empty")
    if len(caption) > CAPTION_MAX_LENGTH:
        raise ValueError(f"Instagram caption must be {CAPTION_MAX_LENGTH} characters or fewer")

    access_token = (access_token or os.getenv("INSTAGRAM_ACCESS_TOKEN") or "").strip()
    instagram_user_id = (instagram_user_id or os.getenv("INSTAGRAM_USER_ID") or "").strip()
    api_version = api_version or os.getenv("INSTAGRAM_GRAPH_API_VERSION") or DEFAULT_GRAPH_API_VERSION
    gh_pat = (os.getenv("GH_PAT") or "").strip()
    if not access_token:
        raise ValueError("INSTAGRAM_ACCESS_TOKEN is required")
    if not instagram_user_id or not instagram_user_id.isdigit():
        raise ValueError("INSTAGRAM_USER_ID must be the numeric ID of a professional account")
    if not re.fullmatch(r"v\d+\.\d+", api_version):
        raise ValueError("INSTAGRAM_GRAPH_API_VERSION must look like v27.0")
    if not gh_pat or "replace" in gh_pat:
        raise ValueError("GH_PAT is required to stage carousel slide URLs on GitHub Pages")

    graph_url = f"{GRAPH_API_BASE_URL}/{api_version}"
    authorization = {"Authorization": f"Bearer {access_token}"}
    staged_items: list[tuple[str, str]] = []
    batch_prefix = f"tmp-carousel/{uuid.uuid4().hex[:12]}"

    try:
        child_ids: list[str] = []
        for idx, slide_path in enumerate(slide_paths):
            if idx > 0:
                time.sleep(1.5)
            public_url, repo_file_path, file_sha = _upload_temp_video_to_pages(
                slide_path, gh_pat, repo_prefix=batch_prefix
            )
            staged_items.append((repo_file_path, file_sha))
            child_resp = requests.post(
                f"{graph_url}/{instagram_user_id}/media",
                headers=authorization,
                data={
                    "image_url": public_url,
                    "is_carousel_item": "true",
                },
                timeout=60,
            )
            child_payload = _response_json(child_resp, "carousel child container creation")
            child_id = child_payload.get("id")
            if not isinstance(child_id, str) or not child_id:
                raise RuntimeError("Carousel child container creation returned no ID")
            child_ids.append(child_id)

        parent_resp = requests.post(
            f"{graph_url}/{instagram_user_id}/media",
            headers=authorization,
            data={
                "media_type": "CAROUSEL",
                "children": ",".join(child_ids),
                "caption": caption,
            },
            timeout=60,
        )
        parent_payload = _response_json(parent_resp, "carousel parent container creation")
        parent_id = parent_payload.get("id")
        if not isinstance(parent_id, str) or not parent_id:
            raise RuntimeError("Carousel parent container creation returned no ID")

        result = _wait_and_publish_container(
            graph_url, instagram_user_id, authorization, parent_id, expected_caption=caption
        )
        result["childrenCount"] = len(child_ids)
        return result
    finally:
        for repo_file_path, file_sha in staged_items:
            _delete_temp_video_from_pages(repo_file_path, file_sha, gh_pat)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Publish a rendered MP4 Reel or image Carousel to Instagram")
    parser.add_argument("video", type=Path, nargs="?", default=None, help="Path to the rendered MP4")
    parser.add_argument(
        "--carousel-dir",
        type=Path,
        default=None,
        help="Directory containing slide_*.jpg files to publish as an Instagram Carousel",
    )
    parser.add_argument("--caption-file", type=Path, default=None, help="Path to text file containing caption")
    parser.add_argument(
        "--metadata-file",
        type=Path,
        help="Generated props JSON containing YouTube title, description, and hashtags",
    )
    parser.add_argument("--caption", default="", help="Override the generated Instagram caption")
    parser.add_argument("--thumb-offset", type=int, default=None, help="Cover frame offset in milliseconds (default: None)")
    return parser.parse_args()


def main() -> None:
    load_dotenv()
    args = parse_args()
    caption_text = args.caption
    if not caption_text and args.caption_file and args.caption_file.is_file():
        caption_text = args.caption_file.read_text(encoding="utf-8").strip()

    if args.carousel_dir:
        slides = sorted(args.carousel_dir.resolve().glob("slide_*.jpg"), key=lambda p: int(p.stem.split("_")[1]))
        result = upload_carousel(slides, caption_text)
        print(json.dumps(result))
        return

    if not args.video:
        raise ValueError("Either a video MP4 path or --carousel-dir is required")
    metadata = load_video_metadata(args.metadata_file.resolve() if args.metadata_file else None)
    caption = build_caption(metadata, caption_text)
    result = upload_reel(args.video.resolve(), caption, thumb_offset=args.thumb_offset)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
