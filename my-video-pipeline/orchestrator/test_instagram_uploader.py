import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from instagram_uploader import _response_json, build_caption, upload_carousel, upload_reel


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
                patch.dict(os.environ, {"GH_PAT": ""}),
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
                patch.dict(os.environ, {"GH_PAT": ""}),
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
                patch.dict(os.environ, {"GH_PAT": ""}),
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

    def test_ensure_faststart_clamps_over_60s(self) -> None:
        from instagram_uploader import ensure_faststart
        with tempfile.TemporaryDirectory() as temporary_directory:
            video_path = Path(temporary_directory) / "video.mp4"
            video_path.write_bytes(b"mp4 test content")

            with (
                patch("instagram_uploader.shutil.which", side_effect=lambda x: f"/fake/{x}"),
                patch("instagram_uploader.subprocess.check_output", return_value="65.4\n"),
                patch("instagram_uploader.subprocess.run") as mock_run,
            ):
                mock_run.return_value.returncode = 0
                # simulate output file created
                faststart_file = Path(temporary_directory) / "video_faststart.mp4"
                faststart_file.write_bytes(b"faststart content")

                out = ensure_faststart(video_path)
                self.assertEqual(out, faststart_file)
                cmd = mock_run.call_args[0][0]
                self.assertIn("-t", cmd)
                self.assertIn("59.9", cmd)
                self.assertIn("-video_track_timescale", cmd)
                self.assertIn("90000", cmd)

    def test_upload_prefers_github_pages_video_url_and_cleans_up(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            video_path = Path(temporary_directory) / "video.mp4"
            video_path.write_bytes(b"mp4 test content")
            with (
                patch.dict(os.environ, {"GH_PAT": "ghp_test_token"}),
                patch(
                    "instagram_uploader.requests.put",
                    return_value=FakeResponse({"content": {"sha": "sha-abc"}}),
                ) as put,
                patch(
                    "instagram_uploader.requests.head",
                    return_value=FakeResponse({}, status_code=200),
                ) as head,
                patch(
                    "instagram_uploader.requests.delete",
                    return_value=FakeResponse({}, status_code=200),
                ) as delete,
                patch(
                    "instagram_uploader.requests.post",
                    side_effect=[
                        FakeResponse({"id": "container-url-1"}),
                        FakeResponse({"id": "media-url-1"}),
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
                    "Pages URL test #Shorts",
                    access_token="test-token",
                    instagram_user_id="123456789",
                )

        self.assertEqual(result["mediaId"], "media-url-1")
        self.assertEqual(result["containerId"], "container-url-1")
        self.assertEqual(put.call_count, 1)
        self.assertEqual(head.call_count, 1)
        self.assertEqual(delete.call_count, 1)
        self.assertEqual(post.call_count, 2)
        container_data = post.call_args_list[0].kwargs["data"]
        self.assertTrue(container_data["video_url"].startswith("https://krishna-656.github.io/buildwithme-guides/tmp-reels/"))
        self.assertNotIn("upload_type", container_data)

    def test_upload_falls_back_to_resumable_when_pages_staging_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            video_path = Path(temporary_directory) / "video.mp4"
            video_path.write_bytes(b"mp4 test content")
            with (
                patch.dict(os.environ, {"GH_PAT": "ghp_test_token"}),
                patch(
                    "instagram_uploader.requests.put",
                    return_value=FakeResponse({"message": "Forbidden"}, status_code=403),
                ),
                patch(
                    "instagram_uploader.requests.post",
                    side_effect=[
                        FakeResponse({"id": "container-fb"}),
                        FakeResponse({"success": True}),
                        FakeResponse({"id": "media-fb"}),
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
                    "Fallback test #Shorts",
                    access_token="test-token",
                    instagram_user_id="123456789",
                )

        self.assertEqual(result["mediaId"], "media-fb")
        self.assertEqual(post.call_count, 3)
        self.assertEqual(post.call_args_list[0].kwargs["data"]["upload_type"], "resumable")

    def test_upload_carousel_stages_and_publishes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            slides = []
            for i in range(1, 4):
                p = Path(temporary_directory) / f"slide_{i}.jpg"
                p.write_bytes(b"fake-jpeg")
                slides.append(p)

            with (
                patch.dict(os.environ, {"GH_PAT": "ghp_test_token"}),
                patch(
                    "instagram_uploader.requests.put",
                    side_effect=[
                        FakeResponse({"content": {"sha": "sha-1"}}),
                        FakeResponse({"content": {"sha": "sha-2"}}),
                        FakeResponse({"content": {"sha": "sha-3"}}),
                    ],
                ) as put,
                patch(
                    "instagram_uploader.requests.head",
                    return_value=FakeResponse({}, status_code=200),
                ),
                patch(
                    "instagram_uploader.requests.delete",
                    return_value=FakeResponse({}, status_code=200),
                ) as delete,
                patch(
                    "instagram_uploader.requests.post",
                    side_effect=[
                        FakeResponse({"id": "child-1"}),
                        FakeResponse({"id": "child-2"}),
                        FakeResponse({"id": "child-3"}),
                        FakeResponse({"id": "parent-carousel"}),
                        FakeResponse({"id": "media-carousel"}),
                    ],
                ) as post,
                patch(
                    "instagram_uploader.requests.get",
                    side_effect=[FakeResponse({"status_code": "FINISHED"})],
                ),
                patch("instagram_uploader.time.sleep"),
            ):
                result = upload_carousel(
                    slides,
                    "Carousel caption #TechTips",
                    access_token="test-token",
                    instagram_user_id="123456789",
                )

        self.assertEqual(result["mediaId"], "media-carousel")
        self.assertEqual(result["childrenCount"], 3)
        self.assertEqual(put.call_count, 3)
        self.assertEqual(delete.call_count, 3)
        self.assertEqual(post.call_args_list[3].kwargs["data"]["media_type"], "CAROUSEL")
        self.assertEqual(post.call_args_list[3].kwargs["data"]["children"], "child-1,child-2,child-3")


if __name__ == "__main__":
    unittest.main()
