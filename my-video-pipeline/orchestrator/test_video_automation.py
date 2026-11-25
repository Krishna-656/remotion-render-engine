import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orchestrator.schedule_config import build_cron, update_schedule_files
from orchestrator.video_queue import (
    QUEUE_MARKER,
    STATUS_END,
    STATUS_START,
    _issue_details,
    _set_status,
    finalize_request,
    parse_status_block,
    resolve_request,
)


class ScheduleConfigTests(unittest.TestCase):
    def test_builds_eight_hour_ist_schedule_as_utc_cron(self) -> None:
        self.assertEqual(build_cron("06:00", 8), "30 0,8,16 * * *")

    def test_builds_schedule_for_start_times_crossing_utc_midnight(self) -> None:
        self.assertEqual(build_cron("00:00", 8), "30 2,10,18 * * *")

    def test_rejects_invalid_time_and_interval(self) -> None:
        with self.assertRaises(ValueError):
            build_cron("6:00", 8)
        with self.assertRaises(ValueError):
            build_cron("06:00", 5)

    def test_updates_only_marked_cron_and_form_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            render_workflow = root / "render-video.yml"
            configure_workflow = root / "configure-video-schedule.yml"
            render_workflow.write_text(
                "schedule:\n  - cron: '30 0,8,16 * * *' # VIDEO_SCHEDULE\n",
                encoding="utf-8",
            )
            configure_workflow.write_text(
                "start:\n  default: '06:00' # VIDEO_SCHEDULE_START_TIME\n"
                "interval:\n  default: '8' # VIDEO_SCHEDULE_INTERVAL_HOURS\n",
                encoding="utf-8",
            )

            cron = update_schedule_files(
                render_workflow,
                configure_workflow,
                "07:15",
                6,
            )

            self.assertEqual(cron, "45 1,7,13,19 * * *")
            self.assertIn("'45 1,7,13,19 * * *'", render_workflow.read_text(encoding="utf-8"))
            self.assertIn("'07:15' # VIDEO_SCHEDULE_START_TIME", configure_workflow.read_text(encoding="utf-8"))
            self.assertIn("'6' # VIDEO_SCHEDULE_INTERVAL_HOURS", configure_workflow.read_text(encoding="utf-8"))


class VideoQueueTests(unittest.TestCase):
    def setUp(self) -> None:
        self.issue_body = "\n".join(
            (
                QUEUE_MARKER,
                "### Video mode",
                "Long (16:9)",
                STATUS_START,
                "### Automation status",
                "Pending",
                "### Render",
                "Pending",
                "### YouTube",
                "Pending",
                "### Instagram",
                "Pending",
                "### Last successful render run",
                "None",
                "### Latest error",
                "None",
                "- [ ] Retry YouTube",
                "- [ ] Retry Instagram",
                STATUS_END,
            )
        )

    def test_parses_queue_topic_and_video_mode(self) -> None:
        self.assertEqual(
            _issue_details(
                {"title": "How do heat pumps work?", "body": self.issue_body}
            ),
            ("How do heat pumps work?", "long", "16:9"),
        )

    def test_updates_status_block_and_clears_retry_checkboxes(self) -> None:
        updated = _set_status(
            self.issue_body.replace("- [ ] Retry Instagram", "- [x] Retry Instagram"),
            overall="Partially failed",
            render="Succeeded",
            youtube="Published",
            instagram="Failed",
            render_run_id="123456",
            latest_error="Instagram: API access blocked.",
        )
        status = parse_status_block(updated)

        self.assertEqual(status["Automation status"], "Partially failed")
        self.assertEqual(status["Instagram"], "Failed")
        self.assertEqual(status["Last successful render run"], "123456")
        self.assertIn("- [ ] Retry Instagram", updated)
        self.assertNotIn("- [x] Retry Instagram", updated)

    def test_scheduled_run_selects_oldest_pending_topic_and_both_uploaders(self) -> None:
        older_issue = {
            "number": 12,
            "title": "How do heat pumps work?",
            "author_association": "OWNER",
            "created_at": "2026-01-01T00:00:00Z",
            "body": self.issue_body,
        }
        newer_issue = {
            "number": 13,
            "title": "How do solar panels work?",
            "author_association": "COLLABORATOR",
            "created_at": "2026-01-02T00:00:00Z",
            "body": self.issue_body,
        }

        class FakeGitHub:
            def __init__(self) -> None:
                self.updated: list[tuple[int, str]] = []

            def list_open_issues(self) -> list[dict[str, object]]:
                return [newer_issue, older_issue]

            def update_issue(self, issue_number: int, body: str) -> None:
                self.updated.append((issue_number, body))

        fake_github = FakeGitHub()
        outputs: list[dict[str, str]] = []
        with (
            patch.dict(
                os.environ,
                {"GITHUB_EVENT_NAME": "schedule"},
                clear=True,
            ),
            patch("orchestrator.video_queue._get_github", return_value=fake_github),
            patch("orchestrator.video_queue._write_outputs", side_effect=outputs.append),
        ):
            resolve_request()

        self.assertEqual(outputs[0]["topic"], "How do heat pumps work?")
        self.assertEqual(outputs[0]["issue_number"], "12")
        self.assertEqual(outputs[0]["upload_to_youtube"], "true")
        self.assertEqual(outputs[0]["upload_to_instagram"], "true")
        self.assertEqual(fake_github.updated[0][0], 12)

    def test_scheduled_run_picks_up_fresh_issue_from_web_form(self) -> None:
        web_form_issue = {
            "number": 1,
            "title": "The Invisible Laser",
            "author_association": "OWNER",
            "created_at": "2026-01-01T00:00:00Z",
            "body": "### Video mode\n\nShort (9:16)",
        }

        class FakeGitHub:
            def __init__(self) -> None:
                self.updated: list[tuple[int, str]] = []

            def list_open_issues(self) -> list[dict[str, object]]:
                return [web_form_issue]

            def update_issue(self, issue_number: int, body: str) -> None:
                self.updated.append((issue_number, body))

        fake_github = FakeGitHub()
        outputs: list[dict[str, str]] = []
        with (
            patch.dict(
                os.environ,
                {"GITHUB_EVENT_NAME": "schedule"},
                clear=True,
            ),
            patch("orchestrator.video_queue._get_github", return_value=fake_github),
            patch("orchestrator.video_queue._write_outputs", side_effect=outputs.append),
        ):
            resolve_request()

        self.assertEqual(outputs[0]["topic"], "The Invisible Laser")
        self.assertEqual(outputs[0]["aspect_ratio"], "9:16")
        self.assertEqual(outputs[0]["video_mode"], "short")
        self.assertEqual(outputs[0]["upload_to_youtube"], "true")
        self.assertEqual(outputs[0]["upload_to_instagram"], "true")
        self.assertIn(QUEUE_MARKER, fake_github.updated[0][1])
        self.assertIn("### Automation status\nProcessing", fake_github.updated[0][1])

    def test_retry_uses_only_checked_uploader_and_existing_render(self) -> None:
        body = self.issue_body.replace("None\n### Latest error", "987654\n### Latest error")
        body = body.replace("- [ ] Retry Instagram", "- [x] Retry Instagram")
        event = {"issue": {"number": 42}}

        class FakeGitHub:
            def __init__(self) -> None:
                self.updated: list[tuple[int, str]] = []

            def get_issue(self, issue_number: int) -> dict[str, object]:
                return {
                    "number": issue_number,
                    "title": "How do heat pumps work?",
                    "author_association": "OWNER",
                    "body": body,
                }

            def update_issue(self, issue_number: int, updated_body: str) -> None:
                self.updated.append((issue_number, updated_body))

        fake_github = FakeGitHub()
        outputs: list[dict[str, str]] = []
        with tempfile.TemporaryDirectory() as temporary_directory:
            event_path = Path(temporary_directory) / "event.json"
            event_path.write_text(json.dumps(event), encoding="utf-8")
            with (
                patch.dict(
                    os.environ,
                    {
                        "GITHUB_EVENT_NAME": "issues",
                        "GITHUB_EVENT_PATH": str(event_path),
                    },
                    clear=True,
                ),
                patch("orchestrator.video_queue._get_github", return_value=fake_github),
                patch("orchestrator.video_queue._write_outputs", side_effect=outputs.append),
            ):
                resolve_request()

        self.assertEqual(outputs[0]["upload_to_youtube"], "false")
        self.assertEqual(outputs[0]["upload_to_instagram"], "true")
        self.assertEqual(outputs[0]["render_required"], "false")
        self.assertEqual(outputs[0]["last_render_run_id"], "987654")
        self.assertIn("- [ ] Retry Instagram", fake_github.updated[0][1])

    def test_workflow_dispatch_with_retry_run_id_skips_render(self) -> None:
        outputs: list[dict[str, str]] = []
        with (
            patch.dict(
                os.environ,
                {
                    "GITHUB_EVENT_NAME": "workflow_dispatch",
                    "INPUT_RETRY_RUN_ID": "45039740670",
                    "INPUT_UPLOAD_TO_YOUTUBE": "true",
                    "INPUT_UPLOAD_TO_INSTAGRAM": "false",
                    "INPUT_YOUTUBE_PRIVACY_STATUS": "public",
                },
                clear=True,
            ),
            patch("orchestrator.video_queue._write_outputs", side_effect=outputs.append),
        ):
            resolve_request()

        self.assertEqual(outputs[0]["is_retry"], "true")
        self.assertEqual(outputs[0]["render_required"], "false")
        self.assertEqual(outputs[0]["last_render_run_id"], "45039740670")
        self.assertEqual(outputs[0]["upload_to_youtube"], "true")
        self.assertEqual(outputs[0]["upload_to_instagram"], "false")
        self.assertEqual(outputs[0]["youtube_privacy_status"], "public")

    def test_finalizer_records_partial_upload_error_and_successful_youtube_link(self) -> None:
        body = _set_status(
            self.issue_body,
            overall="Processing",
            render="Succeeded",
            youtube="Pending",
            instagram="Pending",
            render_run_id="",
            latest_error="",
        )

        class FakeGitHub:
            def __init__(self) -> None:
                self.updated_body = ""
                self.comment = ""

            def get_issue(self, issue_number: int) -> dict[str, object]:
                return {"number": issue_number, "body": body}

            def update_issue(self, issue_number: int, updated_body: str) -> None:
                self.updated_body = updated_body

            def add_comment(self, issue_number: int, comment: str) -> None:
                self.comment = comment

        fake_github = FakeGitHub()
        with tempfile.TemporaryDirectory() as temporary_directory:
            runner_temp = Path(temporary_directory)
            (runner_temp / "youtube.log").write_text(
                '{"videoId":"video-1","url":"https://youtube.com/watch?v=video-1"}\n',
                encoding="utf-8",
            )
            (runner_temp / "instagram.log").write_text(
                "RuntimeError: Instagram container creation failed with HTTP 400: "
                "API access blocked. (code=10, subcode=200)\n",
                encoding="utf-8",
            )
            environment = {
                "GITHUB_TOKEN": "test-token",
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_RUN_ID": "999",
                "GITHUB_RUN_NUMBER": "25",
                "RUNNER_TEMP": str(runner_temp),
                "ISSUE_NUMBER": "42",
                "NEED_RENDER": "true",
                "VIDEO_READY": "true",
                "GENERATE_OUTCOME": "success",
                "RENDER_OUTCOME": "success",
                "VALIDATE_OUTCOME": "success",
                "UPLOAD_TO_YOUTUBE": "true",
                "YOUTUBE_OUTCOME": "success",
                "UPLOAD_TO_INSTAGRAM": "true",
                "INSTAGRAM_OUTCOME": "failure",
            }
            with (
                patch.dict(os.environ, environment, clear=True),
                patch("orchestrator.video_queue._get_github", return_value=fake_github),
            ):
                finalize_request()

        status = parse_status_block(fake_github.updated_body)
        self.assertEqual(status["Automation status"], "Partially failed")
        self.assertEqual(status["YouTube"], "Published")
        self.assertEqual(status["Instagram"], "Failed")
        self.assertIn("API access blocked", status["Latest error"])
        self.assertIn("https://youtube.com/watch?v=video-1", fake_github.comment)
        self.assertIn("https://github.com/owner/repo/actions/runs/999", fake_github.comment)

    def test_resolve_request_auto_detects_retry_from_topic(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_file = Path(temporary_directory) / "github_output.txt"
            environment = {
                "GITHUB_EVENT_NAME": "workflow_dispatch",
                "GITHUB_OUTPUT": str(output_file),
                "INPUT_TOPIC": "Re-upload from run #45217240872: Distributed Caching Deep Dive",
                "INPUT_RETRY_RUN_ID": "",
                "INPUT_UPLOAD_TO_YOUTUBE": "true",
            }
            with patch.dict(os.environ, environment, clear=True):
                resolve_request()

            content = output_file.read_text(encoding="utf-8")
            self.assertIn("is_retry<<", content)
            self.assertIn("true", content)
            self.assertIn("render_required<<", content)
            self.assertIn("false", content)
            self.assertIn("last_render_run_id<<", content)
            self.assertIn("45217240872", content)

    def test_render_workflow_inputs_within_github_25_limit_and_match_dispatcher(self) -> None:
        import re
        from types import SimpleNamespace
        from orchestrator.main import build_workflow_inputs

        workflow_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "render-video.yml"
        text = workflow_path.read_text(encoding="utf-8")
        lines = text.splitlines()

        in_dispatch = False
        in_inputs = False
        declared_inputs: list[str] = []
        for line in lines:
            if re.match(r"^  workflow_dispatch:\s*$", line):
                in_dispatch = True
                continue
            if in_dispatch and re.match(r"^  \w", line):
                break
            if in_dispatch and re.match(r"^    inputs:\s*$", line):
                in_inputs = True
                continue
            if in_inputs:
                match = re.match(r"^      ([a-zA-Z0-9_]+):\s*$", line)
                if match:
                    declared_inputs.append(match.group(1))

        self.assertGreater(len(declared_inputs), 0)
        self.assertLessEqual(len(declared_inputs), 25)
        self.assertIn("skip_cheat_sheet_deploy", declared_inputs)
        self.assertIn("retry_run_id", declared_inputs)

        args = SimpleNamespace(
            topic="Test topic",
            aspect_ratio="9:16",
            video_mode="short",
            hook_style="curiosity",
            voice="Sadaltager",
            speech_rate="+12%",
            speech_pitch="+2Hz",
            voiceover_path="",
            bgm_path="",
            sfx_path="sfx/base.wav",
            sfx_whoosh_path="sfx/whoosh.wav",
            sfx_pop_path="sfx/pop.wav",
            sfx_riser_path="sfx/riser.wav",
            bgm_volume="0.12",
            sfx_volume="0.35",
            upload_to_youtube=False,
            youtube_privacy_status="private",
            youtube_title="",
            youtube_description="",
            youtube_tags="",
            upload_to_instagram=False,
            instagram_caption="",
            language="english",
            elevenlabs_voice="JBFqnCBsd6RMkjVDRZzb",
        )
        dispatched = build_workflow_inputs(args)
        for key in dispatched:
            self.assertIn(key, declared_inputs, f"Dispatcher key {key!r} is not in workflow_dispatch.inputs")

        outputs: list[dict[str, str]] = []
        with (
            patch.dict(
                os.environ,
                {
                    "GITHUB_EVENT_NAME": "workflow_dispatch",
                    "INPUT_TOPIC": dispatched["topic"],
                    "INPUT_SFX_PATH": dispatched["sfx_path"],
                },
                clear=True,
            ),
            patch("orchestrator.video_queue._write_outputs", side_effect=outputs.append),
        ):
            resolve_request()

        self.assertEqual(outputs[0]["sfx_path"], "sfx/base.wav")
        self.assertEqual(outputs[0]["sfx_whoosh_path"], "sfx/whoosh.wav")
        self.assertEqual(outputs[0]["sfx_pop_path"], "sfx/pop.wav")
        self.assertEqual(outputs[0]["sfx_riser_path"], "sfx/riser.wav")


if __name__ == "__main__":
    unittest.main()
