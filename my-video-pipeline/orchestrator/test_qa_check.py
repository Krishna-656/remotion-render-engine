import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from orchestrator.qa_check import (
    QACheckError,
    check_blank_frames,
    check_duration,
    check_loudness,
    check_safe_zones,
    run_qa_checks,
)


class TestQACheck(unittest.TestCase):

    def test_check_loudness_passes_within_window(self) -> None:
        loudnorm_output = json.dumps({
            "input_i": "-14.10",
            "input_tp": "-1.50",
            "input_lra": "3.20",
        })
        mock_res = MagicMock()
        mock_res.stderr = f"Prefix info... \n {loudnorm_output} \n Postfix"
        with patch("subprocess.run", return_value=mock_res):
            res = check_loudness(Path("dummy.mp4"), Path("remotion-project"))
            self.assertEqual(res["status"], "pass")
            self.assertEqual(res["integratedLoudness"], -14.10)
            self.assertEqual(res["truePeak"], -1.50)

    def test_check_loudness_fails_outside_window(self) -> None:
        loudnorm_output = json.dumps({
            "input_i": "-18.50",
            "input_tp": "-3.00",
            "input_lra": "4.00",
        })
        mock_res = MagicMock()
        mock_res.stderr = loudnorm_output
        with patch("subprocess.run", return_value=mock_res):
            with self.assertRaises(QACheckError) as ctx:
                check_loudness(Path("dummy.mp4"), Path("remotion-project"))
            self.assertIn("integrated loudness -18.50 LUFS is outside", str(ctx.exception))

    def test_check_duration_passes_when_matched(self) -> None:
        ffprobe_output = json.dumps({
            "format": {"duration": "30.00"},
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "duration": "30.00"},
                {"codec_type": "audio", "codec_name": "aac", "duration": "29.80"},
            ],
        })
        mock_res = MagicMock()
        mock_res.stdout = ffprobe_output
        with patch("subprocess.run", return_value=mock_res):
            res = check_duration(Path("dummy.mp4"), Path("remotion-project"))
            self.assertEqual(res["status"], "pass")
            self.assertEqual(res["videoDuration"], 30.0)
            self.assertEqual(res["audioDuration"], 29.8)

    def test_check_duration_fails_when_audio_ends_early(self) -> None:
        ffprobe_output = json.dumps({
            "format": {"duration": "30.00"},
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "duration": "30.00"},
                {"codec_type": "audio", "codec_name": "aac", "duration": "28.50"},
            ],
        })
        mock_res = MagicMock()
        mock_res.stdout = ffprobe_output
        with patch("subprocess.run", return_value=mock_res):
            with self.assertRaises(QACheckError) as ctx:
                check_duration(Path("dummy.mp4"), Path("remotion-project"))
            self.assertIn("audio ends 1.50s before video ends", str(ctx.exception))

    def test_check_blank_frames_detects_black(self) -> None:
        mock_res = MagicMock()
        mock_res.stderr = "[blackdetect @ 0000] black_start:1.200 black_end:2.100 black_duration:0.900"
        with patch("subprocess.run", return_value=mock_res):
            with self.assertRaises(QACheckError) as ctx:
                check_blank_frames(Path("dummy.mp4"), Path("remotion-project"), duration=10.0)
            self.assertIn("sustained black sequence detected", str(ctx.exception))

    def test_check_safe_zones_validates_props(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            props_file = Path(tmpdir) / "props.json"
            props_file.write_text(
                json.dumps({
                    "aspectRatio": "9:16",
                    "captions": [{"text": "Hello", "startMs": 0, "endMs": 200}],
                    "scenes": [{"narration": "Short text here"}],
                }),
                encoding="utf-8",
            )
            res = check_safe_zones(props_file)
            self.assertEqual(res["status"], "pass")
            self.assertEqual(res["aspectRatio"], "9:16")


if __name__ == "__main__":
    unittest.main()
