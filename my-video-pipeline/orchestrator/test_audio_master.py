import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from orchestrator.audio_master import master_video_audio, measure_loudness
from orchestrator.validate_render import validate_render


class TestAudioMaster(unittest.TestCase):
    @patch("subprocess.run")
    def test_measure_loudness_parses_json(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0,
            stderr="""
[Parsed_loudnorm_0 @ 000002]
{
    "input_i" : "-14.20",
    "input_tp" : "-1.50",
    "input_lra" : "8.50",
    "input_thresh" : "-24.50",
    "target_offset" : "0.20"
}
            """,
        )
        dummy_video = Path("dummy.mp4")
        with patch.object(Path, "is_file", return_value=True):
            res = measure_loudness(dummy_video)
        self.assertEqual(res["input_i"], "-14.20")
        self.assertEqual(res["input_tp"], "-1.50")

    @patch("shutil.move")
    @patch("subprocess.run")
    @patch("orchestrator.audio_master.measure_loudness")
    def test_master_video_audio_passes(self, mock_measure, mock_run, mock_move):
        mock_measure.return_value = {
            "input_i": "-20.0",
            "input_tp": "-4.0",
            "input_lra": "6.0",
            "input_thresh": "-30.0",
            "target_offset": "1.0",
        }
        mock_run.return_value = MagicMock(returncode=0)

        dummy_video = Path("dummy.mp4")
        with patch.object(Path, "is_file", return_value=True):
            out = master_video_audio(dummy_video)

        self.assertEqual(out, dummy_video.resolve())
        # Verify pass 2 arguments include -c:v copy and aac 192k 48000
        cmd = mock_run.call_args[0][0]
        self.assertIn("-c:v", cmd)
        self.assertIn("copy", cmd)
        self.assertIn("-c:a", cmd)
        self.assertIn("aac", cmd)
        self.assertIn("192k", cmd)
        self.assertIn("48000", cmd)

    @patch("wave.open")
    @patch("subprocess.run")
    def test_validate_render_fails_outside_loudness_range(self, mock_run, mock_wave):
        # ffprobe metadata
        ffprobe_meta = json.dumps({
            "streams": [
                {"codec_type": "video", "codec_name": "h264"},
                {"codec_type": "audio", "codec_name": "aac", "duration": "10.0", "sample_rate": "48000", "channels": 2},
            ],
            "format": {"duration": "10.0"},
        })

        # Mock ffprobe, loudnorm check, and wave check
        def fake_run(cmd, *args, **kwargs):
            cmd_str = " ".join(str(c) for c in cmd)
            if "ffprobe" in cmd_str:
                return MagicMock(returncode=0, stdout=ffprobe_meta)
            elif "loudnorm" in cmd_str:
                # Outside acceptable range (-20 LUFS)
                return MagicMock(
                    returncode=0,
                    stderr=json.dumps({"input_i": "-20.50"}),
                )
            return MagicMock(returncode=0, stderr="")

        mock_run.side_effect = fake_run

        # Mock wave file samples with healthy volume (peak > 100, rms > 20)
        mock_audio_file = MagicMock()
        mock_audio_file.getnframes.return_value = 100
        mock_audio_file.getnchannels.return_value = 1
        mock_audio_file.readframes.return_value = (int(5000).to_bytes(2, "little", signed=True)) * 100
        mock_wave.return_value.__enter__.return_value = mock_audio_file

        dummy_video = Path("dummy.mp4")
        with patch.object(Path, "is_file", return_value=True), patch.object(Path, "stat") as mock_stat:
            mock_stat.return_value.st_size = 1000
            with self.assertRaises(ValueError) as ctx:
                validate_render(dummy_video, Path("remotion-project"))
            self.assertIn("acceptable [-15.0, -13.0] LUFS", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
