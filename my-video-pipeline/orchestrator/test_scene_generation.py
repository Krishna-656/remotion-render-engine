import contextlib
import importlib
import io
import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, call, patch

import requests

from orchestrator.generate_content import (
    DEFAULT_GEMINI_TTS_VOICES,
    FALLBACK_SCRIPT,
    fetch_scene_image,
    generate_procedural_sfx,
    generate_script,
    normalize_scene,
    select_gemini_tts_voice,
)
from orchestrator.main import build_workflow_inputs, load_batch_topics

main_module = importlib.import_module("orchestrator.main")


class FakeImageResponse:
    def __init__(
        self,
        content: bytes = b"\xff\xd8\xfftest",
        payload: dict[str, object] | None = None,
    ) -> None:
        self.content = content
        self._payload = payload or {}
        self.headers = {"Content-Type": "image/jpeg"}

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return self._payload


class SceneGenerationTests(unittest.TestCase):
    def test_gemini_tts_voice_is_randomly_selected_unless_explicitly_configured(self) -> None:
        with patch(
            "orchestrator.generate_content.random.choice",
            return_value="Algieba",
        ) as choose_voice:
            self.assertEqual(select_gemini_tts_voice(None, DEFAULT_GEMINI_TTS_VOICES), "Algieba")
        choose_voice.assert_called_once_with(DEFAULT_GEMINI_TTS_VOICES)

        with patch("orchestrator.generate_content.random.choice") as choose_voice:
            self.assertEqual(select_gemini_tts_voice("Puck", DEFAULT_GEMINI_TTS_VOICES), "Puck")
        choose_voice.assert_not_called()

    def test_gemini_tts_voice_requires_a_non_empty_random_choice_list(self) -> None:
        with self.assertRaisesRegex(ValueError, "At least one Gemini TTS voice"):
            select_gemini_tts_voice(None, ())

    def test_script_generation_retries_transient_responses_with_exponential_backoff(self) -> None:
        generated = {
            "scenes": FALLBACK_SCRIPT,
            "youtubeMetadata": {},
            "visualStyle": "cyber",
        }
        unavailable = SimpleNamespace(
            ok=False,
            status_code=503,
            json=lambda: {"error": {"message": "temporarily unavailable"}},
        )
        success = SimpleNamespace(
            ok=True,
            json=lambda: {
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(generated)}]}}
                ]
            },
        )
        with (
            patch(
                "orchestrator.generate_content.requests.post",
                side_effect=[unavailable, unavailable, unavailable, unavailable, success],
            ) as post,
            patch("orchestrator.generate_content.time.sleep") as sleep,
        ):
            scenes, _, _ = generate_script("A transient API error", "test-key")

        self.assertEqual(len(scenes), 5)
        self.assertEqual(post.call_count, 5)
        self.assertEqual(
            [call.args[0] for call in sleep.call_args_list],
            [2, 4, 8, 16],
        )
        self.assertEqual(post.call_args.kwargs["timeout"], (10, 120))

    def test_script_generation_retries_request_timeouts(self) -> None:
        generated = {
            "scenes": FALLBACK_SCRIPT,
            "youtubeMetadata": {},
            "visualStyle": "cyber",
        }
        success = SimpleNamespace(
            ok=True,
            json=lambda: {
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(generated)}]}}
                ]
            },
        )
        with (
            patch(
                "orchestrator.generate_content.requests.post",
                side_effect=[requests.Timeout("read timed out"), success],
            ) as post,
            patch("orchestrator.generate_content.time.sleep") as sleep,
        ):
            scenes, _, _ = generate_script("A temporary timeout", "test-key")

        self.assertEqual(len(scenes), 5)
        self.assertEqual(post.call_count, 2)
        sleep.assert_called_once_with(2)
        self.assertEqual(post.call_args.kwargs["timeout"], (10, 120))

    def test_script_prompt_formats_json_examples_before_requesting_gemini(self) -> None:
        generated = {
            "scenes": FALLBACK_SCRIPT,
            "youtubeMetadata": {},
            "visualStyle": "cyber",
        }
        response = SimpleNamespace(
            ok=True,
            json=lambda: {
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(generated)}]}}
                ]
            },
        )
        with patch(
            "orchestrator.generate_content.requests.post", return_value=response
        ) as post:
            scenes, visual_style, _ = generate_script(
                "What happens when you type a URL?", "test-key"
            )

        prompt = post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
        self.assertIn('{"leftTitle": string', prompt)
        self.assertIn("What happens when you type a URL?", prompt)
        self.assertEqual(len(scenes), 5)
        self.assertEqual(visual_style, "cyber")

    def test_scene_normalization_forces_first_hook_and_builds_visual_data_fallbacks(self) -> None:
        hook = normalize_scene(
            {
                "title": "A surprising opening",
                "narration": "A short hook sentence starts the video.",
                "sceneType": "stat",
                "visualData": None,
                "hookText": "LOOK CLOSER",
            },
            0,
        )
        code = normalize_scene(
            {
                "title": "Code example",
                "narration": "This shows a small example.",
                "sceneType": "code",
                "visualData": {"code": "const ready = true;", "highlightLines": [1, -3, 900]},
            },
            1,
        )
        diagram = normalize_scene(
            {
                "title": "Data flow",
                "narration": "Values move through these steps.",
                "sceneType": "diagram",
                "labels": ["Input", "Output"],
                "visualData": {
                    "nodes": [{"id": "a", "label": "Input"}, {"id": "b", "label": "Output"}],
                    "edges": [{"from": "a", "to": "missing"}],
                },
            },
            2,
        )

        self.assertEqual(hook["sceneType"], "hook")
        self.assertEqual(hook["visualData"]["imageQuery"], "LOOK CLOSER A surprising opening A short hook sentence starts the video.")
        self.assertEqual(code["imageQuery"], "Code example")
        self.assertEqual(code["visualData"]["highlightLines"], [1])
        self.assertEqual(diagram["imageQuery"], "Data flow Input Output")
        self.assertEqual(diagram["visualData"]["edges"], [{"from": "a", "to": "b"}])

    def test_pexels_fetch_respects_portrait_orientation_and_saves_public_relative_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            project = Path(temporary_directory)
            scene = {"imageQuery": "wind turbines at sunrise"}
            with (
                patch.dict("os.environ", {"PEXELS_API_KEY": "test-key"}),
                patch(
                    "orchestrator.generate_content.requests.get",
                    side_effect=[
                        FakeImageResponse(
                            payload={
                                "photos": [
                                    {
                                        "src": {
                                            "large2x": "https://images.pexels.test/relevant.jpg"
                                        }
                                    },
                                    {
                                        "src": {
                                            "large2x": "https://images.pexels.test/alternate.jpg"
                                        }
                                    }
                                ]
                            }
                        ),
                        FakeImageResponse(content=b"\xff\xd8\xfffirst-result"),
                    ],
                ) as get,
            ):
                image_path = fetch_scene_image(
                    "renewable energy", scene, 1, project, "9:16"
                )

            self.assertEqual(image_path, "generated/scenes/scene_2.jpg")
            self.assertTrue((project / "public" / image_path).is_file())
            self.assertEqual(
                (project / "public" / image_path).read_bytes(),
                b"\xff\xd8\xfffirst-result",
            )
            self.assertEqual(get.call_args_list[0].kwargs["params"]["orientation"], "portrait")

    def test_poller_fallback_is_used_when_pexels_fails_and_sfx_wav_is_written(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            project = Path(temporary_directory)
            scene = {"visualData": {"imageQuery": "forest canopy"}}
            with (
                patch.dict("os.environ", {"PEXELS_API_KEY": "test-key"}),
                patch(
                    "orchestrator.generate_content.requests.get",
                    side_effect=[requests.Timeout("Pexels timeout"), FakeImageResponse()],
                ) as get,
            ):
                image_path = fetch_scene_image("rainforest", scene, 1, project, "16:9")

            self.assertEqual(image_path, "generated/scenes/scene_2.jpg")
            fallback_call = get.call_args_list[1]
            self.assertIn("image.pollinations.ai/prompt/", fallback_call.args[0])
            self.assertEqual(fallback_call.kwargs["params"]["width"], 1920)
            self.assertEqual(fallback_call.kwargs["params"]["height"], 1080)

            sfx_path = project / "public" / "sfx" / "pop.wav"
            generate_procedural_sfx("pop", sfx_path, 42)
            with wave.open(str(sfx_path), "rb") as wav_file:
                self.assertEqual(wav_file.getnchannels(), 1)
                self.assertEqual(wav_file.getframerate(), 22050)
                self.assertGreater(wav_file.getnframes(), 0)

    def test_batch_topics_accept_format_alias_and_per_topic_voice(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            batch_path = Path(temporary_directory) / "topics.json"
            batch_path.write_text(
                json.dumps(
                    [
                        {"topic": "Climate systems", "format": "16:9", "voice": "en-US-AvaNeural"},
                        {"topic": "Ocean currents", "aspect_ratio": "9:16"},
                    ]
                ),
                encoding="utf-8",
            )
            topics = load_batch_topics(batch_path)

        args = SimpleNamespace(
            topic="Default",
            aspect_ratio="9:16",
            voice="en-IN-PrabhatNeural",
            speech_rate="+12%",
            speech_pitch="+2Hz",
            voiceover_path="",
            bgm_path="",
            sfx_path="",
            sfx_whoosh_path="",
            sfx_pop_path="",
            sfx_riser_path="",
            bgm_volume="0.12",
            sfx_volume="0.35",
            upload_to_youtube=False,
            youtube_privacy_status="private",
            youtube_title="",
            youtube_description="",
            youtube_tags="",
            upload_to_instagram=False,
            instagram_caption="",
        )
        first_inputs = build_workflow_inputs(args, topics[0])
        second_inputs = build_workflow_inputs(args, topics[1])

        self.assertEqual(first_inputs["aspect_ratio"], "16:9")
        self.assertEqual(first_inputs["voice"], "en-US-AvaNeural")
        self.assertEqual(second_inputs["aspect_ratio"], "9:16")
        self.assertEqual(second_inputs["voice"], "en-IN-PrabhatNeural")

    def test_batch_dispatches_sequentially_with_configured_delay(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            batch_path = Path(temporary_directory) / "topics.json"
            batch_path.write_text(
                json.dumps([{"topic": "First"}, {"topic": "Second"}]),
                encoding="utf-8",
            )
            config = SimpleNamespace(
                github_token="test-token",
                repository="owner/repository",
                workflow="render-video.yml",
                ref="main",
            )
            with (
                patch.object(sys, "argv", ["main.py", "--batch-file", str(batch_path), "--dispatch-interval", "4"]),
                patch("orchestrator.main.load_dotenv"),
                patch("orchestrator.main.Config.from_env", return_value=config),
                patch("orchestrator.main.GitHubClient") as github_client,
                patch("orchestrator.main.time.sleep") as sleep,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                main_module.main()

        github_client.return_value.dispatch_workflow.assert_any_call(
            workflow="render-video.yml",
            ref="main",
            inputs=ANY,
        )
        self.assertEqual(github_client.return_value.dispatch_workflow.call_count, 2)
        self.assertEqual(sleep.call_args_list, [call(4.0)])


if __name__ == "__main__":
    unittest.main()
