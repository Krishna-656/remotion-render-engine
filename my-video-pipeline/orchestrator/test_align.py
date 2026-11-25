import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from orchestrator.align import (
    align_script_to_audio,
    align_tokens_to_whisper_words,
    compute_fallback_timings,
    normalize_token,
    trim_silence,
)


class TestAlign(unittest.TestCase):
    def test_normalize_token(self):
        self.assertEqual(normalize_token("Kafka,"), "kafka")
        self.assertEqual(normalize_token("RabbitMQ's"), "rabbitmqs")
        self.assertEqual(normalize_token("100%"), "100")
        self.assertEqual(normalize_token("Hello-World!"), "helloworld")

    def test_align_tokens_preserves_script_spelling_and_interpolates(self):
        script_tokens = [
            {"raw": "Apache", "clean": "apache", "sceneIndex": 0},
            {"raw": "Kafka,", "clean": "kafka", "sceneIndex": 0},
            {"raw": "is", "clean": "is", "sceneIndex": 0},
            {"raw": "blazing", "clean": "blazing", "sceneIndex": 0},
            {"raw": "fast!", "clean": "fast", "sceneIndex": 0},
        ]
        whisper_words = [
            {"word": " Apache", "start": 0.1, "end": 0.4},
            {"word": " Kafka", "start": 0.45, "end": 0.8},
            # "is" missed by whisper
            {"word": " blazing", "start": 1.1, "end": 1.5},
            {"word": " fast", "start": 1.55, "end": 1.9},
        ]
        aligned = align_tokens_to_whisper_words(script_tokens, whisper_words)
        self.assertEqual(len(aligned), 5)
        # Verify script spelling preserved
        self.assertEqual(aligned[0]["text"], "Apache")
        self.assertEqual(aligned[1]["text"], "Kafka,")
        self.assertEqual(aligned[2]["text"], "is")
        self.assertEqual(aligned[3]["text"], "blazing")
        self.assertEqual(aligned[4]["text"], "fast!")

        # Verify timestamps are populated and monotonically increasing
        for i in range(len(aligned) - 1):
            self.assertLessEqual(aligned[i]["startMs"], aligned[i]["endMs"])
            self.assertLessEqual(aligned[i]["startMs"], aligned[i + 1]["startMs"])

    def test_compute_fallback_timings(self):
        scenes = [
            {"title": "Scene 1", "narration": "One two three four"},
            {"title": "Scene 2", "narration": "Five six"},
        ]
        captions, updated_scenes, total_frames = compute_fallback_timings(scenes, 6.0, fps=30)
        self.assertEqual(len(updated_scenes), 2)
        self.assertEqual(len(captions), 6)
        # Word counts: 4 and 2. Ratio: 4/6 = 4.0s (120 frames), 2/6 = 2.0s (60 frames)
        self.assertEqual(updated_scenes[0]["durationInFrames"], 120)
        self.assertEqual(updated_scenes[1]["durationInFrames"], 60)
        self.assertEqual(total_frames, 180)

    @patch("faster_whisper.WhisperModel")
    def test_align_script_to_audio_rules(self, mock_model_cls):
        mock_model = MagicMock()
        mock_model_cls.return_value = mock_model

        # Mock segment with word timestamps
        w1 = MagicMock(word="Hello", start=0.0, end=0.5)
        w2 = MagicMock(word="world", start=0.6, end=1.0)
        w3 = MagicMock(word="Next", start=2.0, end=2.4)
        w4 = MagicMock(word="scene", start=2.5, end=3.0)

        seg1 = MagicMock(words=[w1, w2])
        seg2 = MagicMock(words=[w3, w4])
        mock_model.transcribe.return_value = ([seg1, seg2], MagicMock())

        scenes = [
            {"title": "Hook", "narration": "Hello world"},
            {"title": "Next", "narration": "Next scene"},
        ]

        dummy_audio = Path("dummy.mp3")
        with patch.object(Path, "is_file", return_value=True):
            captions, updated_scenes, total_frames = align_script_to_audio(dummy_audio, scenes, fps=30)

        self.assertEqual(len(updated_scenes), 2)
        # Scene 0 starts at 0, scene 1 starts at w3 start (2.0s -> frame 60)
        self.assertEqual(updated_scenes[0]["fromFrame"], 0)
        self.assertEqual(updated_scenes[0]["durationInFrames"], 60)  # 2.0s * 30fps

        # Scene 1 starts at frame 60, ends ~0.3s after w4 end (3.0s + 0.3s = 3.3s -> duration = 1.3s = 39 frames)
        self.assertEqual(updated_scenes[1]["fromFrame"], 60)
        self.assertEqual(updated_scenes[1]["durationInFrames"], 39)
        self.assertEqual(total_frames, 99)

    @patch("faster_whisper.WhisperModel")
    def test_align_script_to_audio_uses_decoded_numpy_array_bypassing_pyav(self, mock_model_cls):
        import numpy as np

        mock_model = MagicMock()
        mock_model_cls.return_value = mock_model
        w1 = MagicMock(word="Hello", start=0.0, end=0.5)
        mock_model.transcribe.return_value = ([MagicMock(words=[w1])], MagicMock())

        fake_samples = np.zeros(16000, dtype=np.float32)
        with (
            patch.object(Path, "is_file", return_value=True),
            patch("orchestrator.align._decode_audio_to_float32", return_value=fake_samples),
        ):
            align_script_to_audio(
                Path("dummy.mp3"),
                [{"title": "Hook", "narration": "Hello"}],
                fps=30,
            )

        transcribe_arg = mock_model.transcribe.call_args.args[0]
        self.assertIsInstance(transcribe_arg, np.ndarray)
        self.assertEqual(transcribe_arg.dtype, np.float32)


if __name__ == "__main__":
    unittest.main()
