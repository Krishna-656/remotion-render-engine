import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from orchestrator.youtube_uploader import upload_video


class YouTubeUploaderTests(unittest.TestCase):

    def test_short_form_does_not_upload_custom_thumbnail(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = Path(tmpdir) / "video.mp4"
            video_path.write_bytes(b"dummy video")
            props_path = Path(tmpdir) / "props.json"
            props_path.write_text(json.dumps({"videoMode": "short"}), encoding="utf-8")

            mock_youtube = MagicMock()
            mock_insert = MagicMock()
            mock_insert.next_chunk.return_value = (None, {"id": "yt-video-123"})
            mock_youtube.videos().insert.return_value = mock_insert

            with (
                patch.dict("os.environ", {
                    "YOUTUBE_CLIENT_ID": "cid",
                    "YOUTUBE_CLIENT_SECRET": "sec",
                    "YOUTUBE_REFRESH_TOKEN": "ref",
                }),
                patch("googleapiclient.discovery.build", return_value=mock_youtube),
                patch("google.oauth2.credentials.Credentials"),
                patch("googleapiclient.http.MediaFileUpload"),
            ):
                result = upload_video(
                    video_path,
                    "Title",
                    "Description",
                    "private",
                    ["tag1"],
                    metadata_path=props_path,
                )

            self.assertEqual(result["videoId"], "yt-video-123")
            self.assertFalse(result.get("thumbnailUploaded"))
            mock_youtube.thumbnails().set.assert_not_called()

    def test_long_form_uploads_custom_thumbnail_and_guards_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = Path(tmpdir) / "video.mp4"
            video_path.write_bytes(b"dummy video")
            thumb_path = Path(tmpdir) / "thumbnail.jpg"
            thumb_path.write_bytes(b"dummy thumbnail")
            props_path = Path(tmpdir) / "props.json"
            props_path.write_text(json.dumps({"videoMode": "long"}), encoding="utf-8")

            mock_youtube = MagicMock()
            mock_insert = MagicMock()
            mock_insert.next_chunk.return_value = (None, {"id": "yt-video-456"})
            mock_youtube.videos().insert.return_value = mock_insert

            # Case A: Thumbnail set succeeds
            mock_thumb_set = MagicMock()
            mock_youtube.thumbnails().set.return_value = mock_thumb_set

            with (
                patch.dict("os.environ", {
                    "YOUTUBE_CLIENT_ID": "cid",
                    "YOUTUBE_CLIENT_SECRET": "sec",
                    "YOUTUBE_REFRESH_TOKEN": "ref",
                }),
                patch("googleapiclient.discovery.build", return_value=mock_youtube),
                patch("google.oauth2.credentials.Credentials"),
                patch("googleapiclient.http.MediaFileUpload"),
            ):
                result = upload_video(
                    video_path,
                    "Long Explainer",
                    "Description",
                    "private",
                    ["tag1"],
                    metadata_path=props_path,
                )

            self.assertEqual(result["videoId"], "yt-video-456")
            self.assertTrue(result["thumbnailUploaded"])
            mock_youtube.thumbnails().set.assert_called_once()

            # Case B: Thumbnail set raises an API error (e.g. 403 Forbidden or network error) -> must be guarded!
            mock_youtube.thumbnails().set.side_effect = RuntimeError("403 Forbidden: custom thumbnails not permitted")
            with (
                patch.dict("os.environ", {
                    "YOUTUBE_CLIENT_ID": "cid",
                    "YOUTUBE_CLIENT_SECRET": "sec",
                    "YOUTUBE_REFRESH_TOKEN": "ref",
                }),
                patch("googleapiclient.discovery.build", return_value=mock_youtube),
                patch("google.oauth2.credentials.Credentials"),
                patch("googleapiclient.http.MediaFileUpload"),
            ):
                result2 = upload_video(
                    video_path,
                    "Long Explainer 2",
                    "Description",
                    "private",
                    ["tag1"],
                    metadata_path=props_path,
                )

            self.assertEqual(result2["videoId"], "yt-video-456")
            self.assertFalse(result2["thumbnailUploaded"])


if __name__ == "__main__":
    unittest.main()
