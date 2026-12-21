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
    DEFAULT_VOICE,
    FALLBACK_SCRIPT,
    LONG_FORM_SCENE_COUNT,
    SHORT_FORM_SCENE_COUNT,
    add_scene_images,
    create_voiceover,
    fetch_scene_image,
    generate_procedural_sfx,
    generate_script,
    get_gemini_api_keys,
    is_gemini_voice,
    mask_key,
    normalize_scene,
    normalize_long_form_overlay_text,
    scene_sfx_intent,
    select_gemini_tts_voice,
    validate_long_form_scenes,
    validate_video_duration,
    validate_video_mode,
)
from orchestrator.main import build_workflow_inputs, load_batch_topics

main_module = importlib.import_module("orchestrator.main")


def make_long_form_scenes(words_per_scene: int = 50) -> list[dict[str, object]]:
    scenes = []
    for index in range(LONG_FORM_SCENE_COUNT):
        chapter_number = index // 4 + 1
        scene = {
            "title": f"Visual beat {index + 1}",
            "narration": " ".join(
                f"detail{word_index}" for word_index in range(words_per_scene)
            ),
            "sceneType": "hook" if index == 0 else "visual",
            "overlayText": f"Key point {index + 1}",
            "chapterNumber": chapter_number,
            "chapterTitle": f"Chapter {chapter_number}",
            "imageQuery": f"Chapter {chapter_number} subject",
        }
        if index == 0:
            scene["hookText"] = "SEE THE SYSTEM"
            scene["visualCue"] = "A system unfolds into connected parts."
        scenes.append(scene)
    return scenes


class FakeImageResponse:
    def __init__(
        self,
        content: bytes = b"\xff\xd8\xfftest",
        payload: dict[str, object] | None = None,
        ok: bool = True,
    ) -> None:
        self.content = content
        self._payload = payload or {}
        self.headers = {"Content-Type": "image/jpeg"}
        self.ok = ok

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

        self.assertEqual(len(scenes), SHORT_FORM_SCENE_COUNT)
        self.assertEqual(post.call_count, 5)
        self.assertEqual(
            [call.args[0] for call in sleep.call_args_list],
            [2, 2],
        )
        self.assertEqual(post.call_args.kwargs["timeout"], (10, 45))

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

        self.assertEqual(len(scenes), SHORT_FORM_SCENE_COUNT)
        self.assertEqual(post.call_count, 2)
        sleep.assert_called_once_with(2)
        self.assertEqual(post.call_args.kwargs["timeout"], (10, 45))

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
        self.assertEqual(len(scenes), SHORT_FORM_SCENE_COUNT)
        self.assertEqual(visual_style, "cyber")

    def test_long_form_script_requires_chapters_and_targets_eight_minutes(self) -> None:
        generated = {
            "scenes": make_long_form_scenes(),
            "youtubeMetadata": {},
            "visualStyle": "forest",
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
            "orchestrator.generate_content.requests.post",
            return_value=response,
        ) as post:
            scenes, visual_style, _ = generate_script(
                "How AI agents plan and use tools",
                "test-key",
                video_mode="long",
            )

        prompt = post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
        self.assertIn("6 consecutive chapters", prompt)
        self.assertIn("1150 to 1300 spoken words", prompt)
        self.assertIn("Never display full narration", prompt)
        self.assertIn("concrete, searchable real-world photo", prompt)
        self.assertEqual(len(scenes), LONG_FORM_SCENE_COUNT)
        self.assertEqual(scenes[0]["chapterNumber"], 1)
        self.assertEqual(scenes[-1]["chapterNumber"], 6)
        self.assertEqual(visual_style, "forest")

    def test_long_form_script_rejects_missing_chapter_structure_or_short_narration(self) -> None:
        short_scenes = [
            normalize_scene(scene, index)
            for index, scene in enumerate(make_long_form_scenes(words_per_scene=2))
        ]
        with self.assertRaisesRegex(ValueError, "must contain 1100-1400 words"):
            validate_long_form_scenes(short_scenes)

        scenes = [
            normalize_scene(scene, index)
            for index, scene in enumerate(make_long_form_scenes())
        ]
        scenes[4]["chapterNumber"] = 1
        with self.assertRaisesRegex(ValueError, "must share chapterNumber 2"):
            validate_long_form_scenes(scenes)

        scenes = [
            normalize_scene(scene, index)
            for index, scene in enumerate(make_long_form_scenes())
        ]
        for scene in scenes[4:8]:
            scene["chapterTitle"] = "Chapter 1"
        with self.assertRaisesRegex(ValueError, "chapter titles must be distinct"):
            validate_long_form_scenes(scenes)

        scenes = [
            normalize_scene(scene, index)
            for index, scene in enumerate(make_long_form_scenes())
        ]
        scenes[0].pop("overlayText")
        normalize_long_form_overlay_text(scenes)
        validate_long_form_scenes(scenes)
        self.assertEqual(scenes[0]["overlayText"], scenes[0]["title"])

    def test_long_form_duration_and_landscape_requirements_are_enforced(self) -> None:
        validate_video_mode("long", "16:9")
        validate_video_duration(360, "long")
        validate_video_duration(480, "long")
        validate_video_duration(20, "short")
        with self.assertRaisesRegex(ValueError, "require the 16:9"):
            validate_video_mode("long", "9:16")
        with self.assertRaisesRegex(ValueError, "expected 6-8 minutes"):
            validate_video_duration(359.9, "long")
        with self.assertRaisesRegex(ValueError, "expected 6-8 minutes"):
            validate_video_duration(480.1, "long")

    def test_long_form_uses_sfx_for_hook_chapter_changes_and_ending_only(self) -> None:
        scenes = [
            normalize_scene(scene, index)
            for index, scene in enumerate(make_long_form_scenes())
        ]
        intents = [
            scene_sfx_intent(scenes, index, "long")
            for index in range(len(scenes))
        ]

        self.assertEqual(intents[0], "pop")
        self.assertEqual(intents[4], "whoosh")
        self.assertEqual(intents[5], "none")
        self.assertEqual(intents[-1], "riser")
        self.assertEqual(intents.count("none"), 17)

    def test_long_form_reuses_one_contextual_image_per_chapter(self) -> None:
        scenes = [
            {
                "chapterNumber": index // 4 + 1,
                "imageQuery": f"Chapter {index // 4 + 1} scene {index + 1}",
            }
            for index in range(LONG_FORM_SCENE_COUNT)
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "orchestrator.generate_content.fetch_scene_image",
                side_effect=[
                    f"generated/scenes/scene_{index + 1}.jpg"
                    for index in range(0, LONG_FORM_SCENE_COUNT, 4)
                ],
            ) as fetch:
                image_count = add_scene_images(
                    "AI agents",
                    scenes,
                    Path(temporary_directory),
                    "16:9",
                    "long",
                )

        self.assertEqual(fetch.call_count, 6)
        self.assertEqual([call.args[2] for call in fetch.call_args_list], [0, 4, 8, 12, 16, 20])
        self.assertEqual(image_count, 6)
        for chapter_index in range(6):
            chapter_scenes = scenes[chapter_index * 4:(chapter_index + 1) * 4]
            self.assertEqual(len({scene["imagePath"] for scene in chapter_scenes}), 1)
            self.assertEqual(
                len({scene["imageQuery"] for scene in chapter_scenes}),
                1,
            )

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
                "overlayText": "  A concise on-screen phrase  ",
                "sceneType": "code",
                "motion": "3d-swoop",
                "visualData": {
                    "code": "const ready = true;\nconst bug = 1 / 0;",
                    "highlightLines": [2, -3, 900],
                    "fatalLine": 2,
                    "errorBadge": "⚠️ LINE OF DEATH",
                },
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
        self.assertEqual(code["overlayText"], "A concise on-screen phrase")
        self.assertEqual(code["motion"], "3d-swoop")
        self.assertEqual(code["visualData"]["highlightLines"], [2])
        self.assertEqual(code["visualData"]["fatalLine"], 2)
        self.assertEqual(code["visualData"]["errorBadge"], "⚠️ LINE OF DEATH")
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

    def test_pexels_video_search_downloads_and_saves_mp4(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            project = Path(temporary_directory)
            scene = {"imageQuery": "cyber server racks"}
            video_payload = {
                "videos": [
                    {
                        "id": 999123,
                        "video_files": [
                            {
                                "file_type": "video/mp4",
                                "width": 720,
                                "height": 1280,
                                "link": "https://videos.pexels.test/sample_720.mp4",
                            }
                        ],
                    }
                ]
            }
            fake_mp4_bytes = b"ftypmp42" + b"\x00" * 60000
            with (
                patch.dict("os.environ", {"PEXELS_API_KEY": "test-key"}),
                patch(
                    "orchestrator.generate_content.requests.get",
                    side_effect=[
                        FakeImageResponse(payload=video_payload),
                        FakeImageResponse(content=fake_mp4_bytes),
                    ],
                ) as get,
            ):
                image_path = fetch_scene_image(
                    "cyber tech", scene, 0, project, "9:16", prefer_video=True
                )

            self.assertEqual(image_path, "generated/scenes/scene_1.mp4")
            self.assertTrue((project / "public" / image_path).is_file())
            self.assertEqual((project / "public" / image_path).read_bytes(), fake_mp4_bytes)
            self.assertIn("https://api.pexels.com/videos/search", get.call_args_list[0].args[0])

    def test_add_scene_images_short_mode_all_b_roll(self) -> None:
        scenes = [
            {"title": f"Scene {i}", "narration": f"Narration {i}", "imageQuery": f"query {i}"}
            for i in range(5)
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            project = Path(temporary_directory)
            with patch(
                "orchestrator.generate_content.fetch_scene_image",
                side_effect=[f"generated/scenes/scene_{i+1}.mp4" for i in range(5)],
            ) as mock_fetch:
                count = add_scene_images("topic", scenes, project, "9:16", "short", b_roll="all")
            self.assertEqual(mock_fetch.call_count, 5)
            self.assertEqual(count, 5)
            for scene in scenes:
                self.assertIsNotNone(scene.get("imagePath"))

    def test_add_scene_images_short_mode_alternating_b_roll(self) -> None:
        scenes = [
            {"title": f"Scene {i}", "narration": f"Narration {i}", "imageQuery": f"query {i}"}
            for i in range(5)
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            project = Path(temporary_directory)
            with patch(
                "orchestrator.generate_content.fetch_scene_image",
                return_value="generated/scenes/scene_x.mp4",
            ) as mock_fetch:
                count = add_scene_images("topic", scenes, project, "9:16", "short", b_roll="alternating")
            # alternating targets indices 0, 2, 4 (and CTA if last)
            self.assertEqual(mock_fetch.call_count, 3)
            self.assertIsNotNone(scenes[0]["imagePath"])
            self.assertIsNone(scenes[1]["imagePath"])
            self.assertIsNotNone(scenes[2]["imagePath"])
            self.assertIsNone(scenes[3]["imagePath"])
            self.assertIsNotNone(scenes[4]["imagePath"])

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
                self.assertEqual(wav_file.getframerate(), 48000)
                self.assertGreater(wav_file.getnframes(), 0)

    def test_generate_procedural_bgm_and_sfx_produce_48khz_layered_wav(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            bgm_path = temp_path / "ambient_bgm.wav"
            from orchestrator.generate_content import generate_procedural_bgm
            generate_procedural_bgm(bgm_path, 6.0, 42)
            with wave.open(str(bgm_path), "rb") as wav_file:
                self.assertEqual(wav_file.getnchannels(), 1)
                self.assertEqual(wav_file.getframerate(), 48000)
                self.assertGreater(wav_file.getnframes(), 48000 * 5)

            for kind in ("whoosh", "riser"):
                sfx_file = temp_path / f"{kind}.wav"
                generate_procedural_sfx(kind, sfx_file, 123)
                with wave.open(str(sfx_file), "rb") as wav_file:
                    self.assertEqual(wav_file.getframerate(), 48000)
                    self.assertGreater(wav_file.getnframes(), 0)

    def test_batch_topics_accept_format_alias_and_per_topic_voice(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            batch_path = Path(temporary_directory) / "topics.json"
            batch_path.write_text(
                json.dumps(
                    [
                        {
                            "topic": "Climate systems",
                            "format": "16:9",
                            "video_mode": "long",
                            "voice": "en-US-AvaNeural",
                        },
                        {"topic": "Ocean currents", "aspect_ratio": "9:16"},
                    ]
                ),
                encoding="utf-8",
            )
            topics = load_batch_topics(batch_path)

        args = SimpleNamespace(
            topic="Default",
            aspect_ratio="9:16",
            video_mode="short",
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
        self.assertEqual(first_inputs["video_mode"], "long")
        self.assertEqual(first_inputs["voice"], "en-US-AvaNeural")
        self.assertEqual(second_inputs["aspect_ratio"], "9:16")
        self.assertEqual(second_inputs["video_mode"], "short")
        self.assertEqual(second_inputs["voice"], "en-IN-PrabhatNeural")

    def test_long_form_dispatch_requires_landscape(self) -> None:
        args = SimpleNamespace(
            topic="Default",
            aspect_ratio="9:16",
            video_mode="short",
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
        with self.assertRaisesRegex(ValueError, "require the 16:9"):
            build_workflow_inputs(
                args,
                {"topic": "Long lesson", "video_mode": "long", "format": "9:16"},
            )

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

    def test_default_voice_is_gemini_sadaltager(self) -> None:
        self.assertEqual(DEFAULT_VOICE, "Sadaltager")

    def test_is_gemini_voice_identifies_gemini_vs_edge_voices(self) -> None:
        self.assertTrue(is_gemini_voice("Sadaltager"))
        self.assertTrue(is_gemini_voice("Algieba"))
        self.assertTrue(is_gemini_voice("Zubenelgenubi"))
        self.assertFalse(is_gemini_voice("en-IN-PrabhatNeural"))
        self.assertFalse(is_gemini_voice("en-US-AvaNeural"))
        self.assertFalse(is_gemini_voice(None))

    def test_mask_key_masks_sensibly(self) -> None:
        self.assertEqual(mask_key("AIzaSyB1234567"), "...4567")
        self.assertEqual(mask_key("key"), "***")
        self.assertEqual(mask_key(""), "***")

    def test_get_gemini_api_keys_supports_pool_and_fallback(self) -> None:
        with patch.dict("os.environ", {"GEMINI_API_KEYS": "key1, key2\nkey3", "GEMINI_API_KEY": "key1"}):
            keys = get_gemini_api_keys()
            self.assertEqual(keys, ["key1", "key2", "key3"])

        with patch.dict("os.environ", {"GEMINI_API_KEYS": "", "GEMINI_API_KEY": "single-key"}, clear=True):
            keys = get_gemini_api_keys()
            self.assertEqual(keys, ["single-key"])

    def test_script_generation_fails_over_to_next_key_on_429(self) -> None:
        generated = {
            "scenes": FALLBACK_SCRIPT,
            "youtubeMetadata": {},
            "visualStyle": "cyber",
        }
        quota_exceeded = SimpleNamespace(
            ok=False,
            status_code=429,
            json=lambda: {"error": {"message": "Resource has been exhausted (e.g. check quota)."}},
        )
        success = SimpleNamespace(
            ok=True,
            status_code=200,
            json=lambda: {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(generated),
                                }
                            ]
                        }
                    }
                ]
            },
        )
        with patch("orchestrator.generate_content.requests.post", side_effect=[quota_exceeded, success]) as post_mock:
            with contextlib.redirect_stdout(io.StringIO()):
                scenes, style, meta = generate_script(
                    topic="Test Topic",
                    api_keys=["exhausted-key", "fresh-key"],
                )
            self.assertEqual(len(scenes), len(FALLBACK_SCRIPT))
            self.assertEqual(post_mock.call_count, 2)
            self.assertEqual(post_mock.call_args_list[0].kwargs["headers"]["x-goog-api-key"], "exhausted-key")
            self.assertEqual(post_mock.call_args_list[1].kwargs["headers"]["x-goog-api-key"], "fresh-key")

    def test_create_voiceover_fails_over_to_next_key_on_429(self) -> None:
        import asyncio
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            out_file = temp_path / "voiceover.mp3"
            
            with (
                patch(
                    "orchestrator.generate_content.generate_gemini_speech",
                    side_effect=[
                        RuntimeError("Gemini TTS request failed with HTTP 429 ResourceExhausted"),
                        b"RIFFmockwavdata",
                    ],
                ) as speech_mock,
                patch("orchestrator.generate_content.convert_audio") as convert_mock,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                # Simulate the wav write and converted mp3
                def fake_convert(src, dst, pdir):
                    dst.write_bytes(b"mockmp3")
                convert_mock.side_effect = fake_convert

                provider = asyncio.run(
                    create_voiceover(
                        text="Hello world",
                        output_path=out_file,
                        voice="Sadaltager",
                        project_dir=temp_path,
                        rate="+0%",
                        pitch="+0Hz",
                        volume="+0%",
                        api_key=None,
                        gemini_tts_models=("gemini-3.1-flash-tts-preview",),
                        gemini_tts_voice="Sadaltager",
                        api_keys=["key-one-exhausted", "key-two-fresh"],
                    )
                )
                self.assertIn("key-two-fresh", speech_mock.call_args_list[1].kwargs["api_key"])
                self.assertIn("Gemini TTS", provider)
                self.assertTrue(out_file.exists())

    def test_normalize_next_gen_scene_types(self) -> None:
        raw_3d = {
            "title": "3D Silicon Die",
            "narration": "Inside every phone is a 3nm silicon wafer.",
            "sceneType": "3d-hologram",
            "labels": ["Wafer", "ASML", "Optics"],
            "values": [3, 10],
            "visualData": {
                "modelType": "microchip",
                "badge": "3nm Process",
                "specs": [{"label": "Gate Pitch", "value": "45nm"}]
            }
        }
        norm_3d = normalize_scene(raw_3d, 1)
        self.assertEqual(norm_3d["sceneType"], "3d-hologram")
        self.assertEqual(norm_3d["visualData"]["modelType"], "microchip")
        self.assertEqual(norm_3d["visualData"]["specs"][0]["value"], "45nm")

        raw_circuit = {
            "title": "Isometric Bus Routing",
            "narration": "Data flows at 8533 megabits per second across the bus.",
            "sceneType": "isometric-circuit",
            "labels": ["DRAM", "NPU", "PCIe"],
            "visualData": {
                "coreLabel": "N3E Node",
                "components": [{"name": "LPDDR5X", "status": "ACTIVE"}],
                "dataFlowText": "Sub-nanosecond interconnect"
            }
        }
        norm_circuit = normalize_scene(raw_circuit, 2)
        self.assertEqual(norm_circuit["sceneType"], "isometric-circuit")
        self.assertEqual(norm_circuit["visualData"]["coreLabel"], "N3E Node")

        raw_neural = {
            "title": "Neural Attention Head",
            "narration": "The transformer computes self-attention vectors across all tokens.",
            "sceneType": "neural-synapse",
            "labels": ["Weights", "Attention"],
            "visualData": {
                "architecture": "Multi-Head Attention",
                "activeEquation": "Attention(Q,K,V) = softmax(QK^T / sqrt(d)) V"
            }
        }
        norm_neural = normalize_scene(raw_neural, 3)
        self.assertEqual(norm_neural["sceneType"], "neural-synapse")
        self.assertEqual(norm_neural["visualData"]["architecture"], "Multi-Head Attention")

        raw_terminal = {
            "title": "Zero-Day Exploit",
            "narration": "A buffer overflow overwrites the instruction pointer.",
            "sceneType": "code-terminal",
            "labels": ["Exploit", "Memory"],
            "visualData": {
                "filename": "overflow.c",
                "language": "c",
                "code": "char buf[64]; gets(buf);",
                "command": "./exploit --target x86_64"
            }
        }
        norm_terminal = normalize_scene(raw_terminal, 4)
        self.assertEqual(norm_terminal["sceneType"], "code-terminal")
        self.assertEqual(norm_terminal["visualData"]["filename"], "overflow.c")

    def test_normalize_scene_preserves_or_extracts_keywords(self) -> None:
        scene_with_kw = normalize_scene(
            {
                "title": "Throughput benchmark",
                "narration": "Kafka hits one million events per second with persistent replay.",
                "keywords": ["one million", "persistent replay"],
            },
            1,
        )
        self.assertEqual(scene_with_kw["keywords"], ["one million", "persistent replay"])

        scene_auto_kw = normalize_scene(
            {
                "title": "Delivery guarantees",
                "narration": "RabbitMQ acknowledges delivery immediately.",
            },
            2,
        )
        self.assertTrue(len(scene_auto_kw["keywords"]) >= 1)
        self.assertTrue(all(isinstance(k, str) for k in scene_auto_kw["keywords"]))

    def test_is_elevenlabs_voice(self) -> None:
        from orchestrator.generate_content import is_elevenlabs_voice, is_gemini_voice
        self.assertTrue(is_elevenlabs_voice("JBFqnCBsd6RMkjVDRZzb"))
        self.assertTrue(is_elevenlabs_voice("EXAVITQu4vr4xnSDxMaL"))
        self.assertTrue(is_elevenlabs_voice("XbJsWNHKtG2BgaDeeCX3"))
        self.assertTrue(is_elevenlabs_voice("pNInz6obpgDQGcFmaJgB"))
        self.assertTrue(is_elevenlabs_voice("elevenlabs"))
        self.assertTrue(is_elevenlabs_voice("eleven:custom_voice_id"))
        self.assertFalse(is_elevenlabs_voice("Sadaltager"))
        self.assertFalse(is_elevenlabs_voice("en-US-ChristopherNeural"))

    def test_normalize_narration_numbers_converts_years_and_numbers_without_touching_tech_tokens(self) -> None:
        from orchestrator.generate_content import normalize_narration_numbers

        self.assertEqual(
            normalize_narration_numbers("In 2023, latency dropped by 99.9% for 1,000,000 users."),
            "In two thousand twenty-three, latency dropped by ninety-nine point nine percent for one million users.",
        )
        self.assertEqual(
            normalize_narration_numbers("2004 lo HTTP/2 and S3 v2 handled 500 requests in 1.25 seconds."),
            "two thousand four lo HTTP/2 and S3 v2 handled five hundred requests in one point two five seconds.",
        )
        self.assertEqual(
            normalize_narration_numbers("Since 1995 and 2000, 42 nodes ran fine."),
            "Since nineteen ninety-five and two thousand, forty-two nodes ran fine.",
        )
        self.assertFalse(is_gemini_voice("XbJsWNHKtG2BgaDeeCX3"))

    def test_get_elevenlabs_api_keys(self) -> None:
        import os
        from orchestrator.generate_content import get_elevenlabs_api_keys
        with patch.dict(os.environ, {"ELEVENLABS_API_KEYS": "key1,key2", "ELEVENLABS_API_KEY": "key3"}):
            keys = get_elevenlabs_api_keys()
            self.assertEqual(keys, ["key1", "key2", "key3"])

    def test_generate_elevenlabs_speech_model_validation(self) -> None:
        from orchestrator.generate_content import (
            generate_elevenlabs_speech,
            ELEVENLABS_TELUGU_MODELS,
        )
        # Non-Telugu models must be rejected
        for non_te in ("eleven_multilingual_v2", "eleven_flash_v2_5", "eleven_turbo_v2_5"):
            with self.assertRaises(ValueError) as ctx:
                generate_elevenlabs_speech(
                    text="నమస్కారం",
                    api_key="test-key",
                    model_id=non_te,
                )
            self.assertIn("Unsupported or non-Telugu ElevenLabs model", str(ctx.exception))

        # Allowed models must pass validation
        with patch("requests.post") as mock_post:
            mock_post.return_value.status_code = 200
            mock_post.return_value.content = b"fake-audio"
            for te_model in ELEVENLABS_TELUGU_MODELS:
                audio = generate_elevenlabs_speech(
                    text="నమస్కారం",
                    api_key="test-key",
                    model_id=te_model,
                )
                self.assertEqual(audio, b"fake-audio")

    def test_generate_elevenlabs_speech_utf8_and_headers(self) -> None:
        from orchestrator.generate_content import generate_elevenlabs_speech
        with patch("requests.post") as mock_post:
            mock_post.return_value.status_code = 200
            mock_post.return_value.content = b"fake-audio-bytes"

            telugu_text = "మైక్రోచిప్స్ ఎలా పని చేస్తాయి?"
            audio = generate_elevenlabs_speech(
                text=telugu_text,
                api_key="sk-test-1234",
                voice_id="JBFqnCBsd6RMkjVDRZzb",
                model_id="eleven_v4_turbo",
            )
            self.assertEqual(audio, b"fake-audio-bytes")
            self.assertTrue(mock_post.called)
            call_args = mock_post.call_args
            url = call_args[0][0]
            self.assertIn("output_format=mp3_44100_128", url)
            self.assertIn("JBFqnCBsd6RMkjVDRZzb", url)

            headers = call_args[1]["headers"]
            self.assertEqual(headers["xi-api-key"], "sk-test-1234")
            self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")

            # Verify UTF-8 payload preserved Telugu script
            sent_data = json.loads(call_args[1]["data"].decode("utf-8"))
            self.assertEqual(sent_data["text"], telugu_text)
            self.assertEqual(sent_data["model_id"], "eleven_v4_turbo")

    def test_generate_elevenlabs_speech_402_free_tier_fallback(self) -> None:
        from orchestrator.generate_content import generate_elevenlabs_speech, ELEVENLABS_DEFAULT_VOICE
        with patch("requests.post") as mock_post:
            resp_402 = unittest.mock.MagicMock()
            resp_402.status_code = 402
            resp_402.json.return_value = {
                "detail": {
                    "status": "payment_required",
                    "message": "Free users cannot use library voices via the API",
                }
            }
            resp_402.text = json.dumps(resp_402.json.return_value)

            resp_200 = unittest.mock.MagicMock()
            resp_200.status_code = 200
            resp_200.content = b"fallback-premade-audio"

            mock_post.side_effect = [resp_402, resp_200]

            with contextlib.redirect_stdout(io.StringIO()):
                audio = generate_elevenlabs_speech(
                    text="నమస్కారం",
                    api_key="sk-test",
                    voice_id="XbJsWNHKtG2BgaDeeCX3",
                )
            self.assertEqual(audio, b"fallback-premade-audio")
            self.assertEqual(mock_post.call_count, 2)
            # Second call should use premade voice
            second_url = mock_post.call_args_list[1][0][0]
            self.assertIn(ELEVENLABS_DEFAULT_VOICE, second_url)

    def test_create_voiceover_elevenlabs_failover(self) -> None:
        import asyncio
        from orchestrator.generate_content import create_voiceover, QuotaExceededError
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            out_file = temp_path / "voiceover.mp3"
            with (
                patch(
                    "orchestrator.generate_content.generate_elevenlabs_speech",
                    side_effect=[
                        QuotaExceededError("ElevenLabs quota exceeded"),
                        b"mockelevenlabsaudio",
                    ],
                ) as speech_mock,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                provider = asyncio.run(
                    create_voiceover(
                        text="Me phone lo unde chip",
                        output_path=out_file,
                        voice="XbJsWNHKtG2BgaDeeCX3",
                        project_dir=temp_path,
                        rate="+0%",
                        pitch="+0Hz",
                        volume="+0%",
                        api_key=None,
                        gemini_tts_models=("gemini-3.1-flash-tts-preview",),
                        gemini_tts_voice="Sadaltager",
                        elevenlabs_api_keys=["key-one-exhausted", "key-two-fresh"],
                        language="telugish",
                    )
                )
                self.assertIn("ElevenLabs TTS", provider)
                self.assertEqual(speech_mock.call_count, 2)
                self.assertEqual(speech_mock.call_args_list[1].kwargs["api_key"], "key-two-fresh")
                self.assertTrue(out_file.exists())

    def test_script_generation_retries_fallback_model_on_scene_count_mismatch(self) -> None:
        wrong_count = {
            "scenes": FALLBACK_SCRIPT[:8],
            "youtubeMetadata": {},
            "visualStyle": "cyber",
        }
        right_count = {
            "scenes": FALLBACK_SCRIPT,
            "youtubeMetadata": {},
            "visualStyle": "cyber",
        }
        resp_wrong = SimpleNamespace(
            ok=True,
            json=lambda: {"candidates": [{"content": {"parts": [{"text": json.dumps(wrong_count)}]}}]},
        )
        resp_right = SimpleNamespace(
            ok=True,
            json=lambda: {"candidates": [{"content": {"parts": [{"text": json.dumps(right_count)}]}}]},
        )
        with (
            patch(
                "orchestrator.generate_content.requests.post",
                side_effect=[resp_wrong, resp_right],
            ) as post,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            scenes, _, _ = generate_script("Scene count retry", "test-key")

        self.assertEqual(len(scenes), SHORT_FORM_SCENE_COUNT)
        self.assertEqual(post.call_count, 2)
        self.assertNotIn("gemini-3.8-flash", post.call_args_list[1].args[0])


if __name__ == "__main__":
    unittest.main()
