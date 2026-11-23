"""Unit tests for the in-house Meta Instagram webhook and cheat sheet generator."""

import asyncio
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from dashboard.instagram_webhook import (
    get_latest_cheat_sheet_slug,
    list_interactions,
    receive_webhook_event,
    send_private_reply_dm,
    verify_meta_signature,
    verify_webhook,
)
from orchestrator.cheat_sheet_generator import (
    build_fallback_cheat_sheet,
    extract_topic_keyword,
    render_cheat_sheet_html,
    slugify,
)


class MockFastAPIRequest:
    def __init__(self, data: dict):
        self._data = data

    async def body(self) -> bytes:
        return json.dumps(self._data).encode("utf-8")


class CheatSheetGeneratorTests(unittest.TestCase):
    def test_slugify(self) -> None:
        self.assertEqual(slugify("Kafka vs RabbitMQ: Which to Choose?"), "kafka-vs-rabbitmq-which-to-choose")
        self.assertEqual(slugify("3nm Microchip Lithography!"), "3nm-microchip-lithography")
        self.assertEqual(slugify("   "), "topic-guide")

    def test_extract_topic_keyword(self) -> None:
        self.assertEqual(extract_topic_keyword("Why Apache Kafka is Fast"), "APACHE")
        self.assertEqual(extract_topic_keyword("Docker Container Networking"), "DOCKER")
        self.assertEqual(extract_topic_keyword("How and why the"), "DOCS")

    def test_build_fallback_cheat_sheet(self) -> None:
        data = build_fallback_cheat_sheet("Event-Driven Architecture")
        self.assertEqual(data["slug"], "event-driven-architecture")
        self.assertIn("Architecture", data["title"])
        self.assertTrue(len(data["key_concepts"]) >= 3)
        self.assertTrue(len(data["best_practices"]) >= 3)
        self.assertTrue(len(data["code_cheatsheet"]) >= 1)

    def test_render_cheat_sheet_html(self) -> None:
        data = build_fallback_cheat_sheet("Kubernetes Pod Lifecycle")
        html = render_cheat_sheet_html(data)
        self.assertIn("Kubernetes Pod Lifecycle", html)
        self.assertIn("Save as PDF / Print", html)
        self.assertIn("@media print", html)


class InstagramWebhookTests(unittest.TestCase):
    def test_verify_webhook_handshake_success(self) -> None:
        res = verify_webhook(
            hub_mode="subscribe",
            hub_challenge="115599",
            hub_verify_token="remotion_instagram_verify_token",
        )
        self.assertEqual(res.body.decode("utf-8"), "115599")
        self.assertEqual(res.status_code, 200)

    def test_verify_webhook_handshake_failure(self) -> None:
        with self.assertRaises(HTTPException) as ctx:
            verify_webhook(
                hub_mode="subscribe",
                hub_challenge="115599",
                hub_verify_token="wrong_token",
            )
        self.assertEqual(ctx.exception.status_code, 403)

    def test_comment_processing_and_deduplication(self) -> None:
        import uuid
        comment_id = f"test_comment_{uuid.uuid4().hex[:12]}"
        payload = {
            "object": "instagram",
            "entry": [
                {
                    "id": "ig_account_1",
                    "time": 1700000000,
                    "changes": [
                        {
                            "field": "comments",
                            "value": {
                                "id": comment_id,
                                "text": "🔥 Need this guide!",
                                "from": {"id": "user_456", "username": "dev_lead"},
                                "media": {"id": "reel_789"},
                            },
                        }
                    ],
                }
            ],
        }

        # 1. First event processes cleanly
        req = MockFastAPIRequest(payload)
        res = asyncio.run(receive_webhook_event(req))
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["processed"], 1)
        self.assertEqual(res["events"][0]["comment_id"], comment_id)
        self.assertEqual(res["events"][0]["username"], "dev_lead")

        # 2. Duplicate event is safely ignored
        dup_res = asyncio.run(receive_webhook_event(req))
        self.assertEqual(dup_res["status"], "ok")
        self.assertEqual(dup_res["processed"], 0)

    def test_send_private_reply_dm_mock_mode(self) -> None:
        res = send_private_reply_dm("comm_123", "Hello dev!")
        self.assertIn(res["status"], ("mocked", "sent", "meta_business_suite"))


if __name__ == "__main__":
    unittest.main()
