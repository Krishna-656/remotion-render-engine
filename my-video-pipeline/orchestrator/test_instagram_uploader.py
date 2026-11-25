import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from instagram_uploader import _response_json, build_caption, upload_reel


class FakeResponse:
    def __init__(self, payload: dict[str, object], status_code: int = 200) -> None:
        self.payload = payload
        self.status_code = status_code
        self.ok = status_code < 400
        self.text = json.dumps(payload)

    def json(self) -> dict[str, object]:
        return self.payload


class InstagramUploaderTests(unittest.TestCase):
    def test_api_error_includes_meta_diagnostic_codes(self) -> None:
        response = FakeResponse(
            {
                "error": {
                    "message": "API access blocked.",
                    "code": 10,
                    "error_subcode": 200,
                    "type": "OAuthException",
                    "fbtrace_id": "trace-123",
                }
            },
            status_code=400,
        )

        with self.assertRaisesRegex(
            RuntimeError,
            r"API access blocked.*code=10, subcode=200, type=OAuthException, trace=trace-123",
        ):
            _response_json(response, "container creation")

    def test_caption_uses_video_metadata_and_preserves_hashtags_within_limit(self) -> None:
        caption = build_caption(
            {
                "title": "A useful topic",
                "description": ("Relevant explanation " * 180) + "\n#Shorts #Science",
                "hashtags": ["Shorts", "#Science"],
            }
        )

        self.assertLessEqual(len(caption), 2200)
        self.assertTrue(caption.startswith("A useful topic"))
        self.assertTrue(caption.endswith("#Shorts #Science"))

    def test_upload_uses_resumable_meta_upload_then_publishes_reel(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            video_path = Path(temporary_directory) / "video.mp4"
            video_path.write_bytes(b"mp4 test content")
            with (
                patch(
                    "instagram_uploader.requests.post",
                    side_effect=[
                        FakeResponse({"id": "container-123"}),
                        FakeResponse({"success": True}),
                        FakeResponse({"id": "media-456"}),
                    ],
                ) as post,
                patch(
                    "instagram_uploader.requests.get",
                    side_effect=[
                        FakeResponse({"status_code": "IN_PROGRESS"}),
                        FakeResponse({"status_code": "FINISHED"}),
                    ],
                ) as get,
                patch("instagram_uploader.time.sleep"),
            ):
                result = upload_reel(
                    video_path,
                    "Test caption #Shorts",
                    access_token="test-token",
                    instagram_user_id="123456789",
                )

        self.assertEqual(result["mediaId"], "media-456")
        self.assertEqual(result["containerId"], "container-123")
        self.assertEqual(result["status"], "published")
        self.assertEqual(post.call_count, 3)
        self.assertEqual(get.call_count, 2)

        container_request = post.call_args_list[0]
        self.assertEqual(
            container_request.args[0],
            "https://graph.facebook.com/v27.0/123456789/media",
        )
        self.assertEqual(container_request.kwargs["data"]["media_type"], "REELS")
        self.assertEqual(container_request.kwargs["data"]["upload_type"], "resumable")
        self.assertNotIn("thumb_offset", container_request.kwargs["data"])

        upload_request = post.call_args_list[1]
        self.assertIn("rupload.facebook.com/ig-api-upload/v27.0/container-123", upload_request.args[0])
        self.assertEqual(upload_request.kwargs["headers"]["Authorization"], "OAuth test-token")
        self.assertEqual(upload_request.kwargs["headers"]["file_size"], str(len(b"mp4 test content")))
        self.assertNotIn("video_url", container_request.kwargs["data"])

        publish_request = post.call_args_list[2]
        self.assertEqual(
            publish_request.kwargs["data"]["creation_id"],
            "container-123",
        )

    def test_upload_passes_custom_thumb_offset_to_container_creation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            video_path = Path(temporary_directory) / "video.mp4"
            video_path.write_bytes(b"mp4 test content")
            with (
                patch(
                    "instagram_uploader.requests.post",
                    side_effect=[
                        FakeResponse({"id": "container-custom"}),
                        FakeResponse({"success": True}),
                        FakeResponse({"id": "media-custom"}),
                    ],
                ) as post,
                patch(
                    "instagram_uploader.requests.get",
                    side_effect=[FakeResponse({"status_code": "FINISHED"})],
                ),
                patch("instagram_uploader.time.sleep"),
            ):
                result = upload_reel(
                    video_path,
                    "Custom thumb offset test",
                    access_token="test-token",
                    instagram_user_id="123456789",
                    thumb_offset=2400,
                )

        self.assertEqual(result["mediaId"], "media-custom")
        container_request = post.call_args_list[0]
        self.assertEqual(container_request.kwargs["data"]["thumb_offset"], "2400")

    def test_upload_retries_with_fresh_container_and_drops_thumb_offset(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            video_path = Path(temporary_directory) / "video.mp4"
            video_path.write_bytes(b"mp4 test content")
            with (
                patch(
                    "instagram_uploader.requests.post",
                    side_effect=[
                        FakeResponse({"id": "container-1"}),
                        FakeResponse({"error": {"message": "ProcessingFailedError"}}, status_code=400),
                        FakeResponse({"id": "container-2"}),
                        FakeResponse({"success": True}),
                        FakeResponse({"id": "media-final"}),
                    ],
                ) as post,
                patch(
                    "instagram_uploader.requests.get",
                    side_effect=[FakeResponse({"status_code": "FINISHED"})],
                ),
                patch("instagram_uploader.time.sleep"),
            ):
                result = upload_reel(
                    video_path,
                    "Retry thumb offset drop test",
                    access_token="test-token",
                    instagram_user_id="123456789",
                    thumb_offset=1500,
                )

        self.assertEqual(result["mediaId"], "media-final")
        self.assertEqual(result["containerId"], "container-2")
        # First container request had thumb_offset
        self.assertEqual(post.call_args_list[0].kwargs["data"]["thumb_offset"], "1500")
        # Second container request dropped thumb_offset
        self.assertNotIn("thumb_offset", post.call_args_list[2].kwargs["data"])


if __name__ == "__main__":
    unittest.main()
